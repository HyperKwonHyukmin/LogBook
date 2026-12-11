r"""Hi-TESS 게시판 알림 메일(2026-12-03). 새 글과 사용자 댓글을 Hi-TESS 공용 메일 계정으로 알린다.

왜 이렇게:
- 받는 사람은 코드에 두지 않는다. 늘 Hi-TESS 메일함 자신(hitess@hd.com)에게 보내고, 그 메일함의 받은 편지함 규칙
  ('보낸 사람 = Hi-TESS' 그리고 '제목에 [Hi-TESS 게시판] 포함' → 리디렉션)이 관리자들에게 넘긴다(사용자 결정).
  받는 사람을 바꿀 때 145 를 건드리지 않고 OWA 에서 바꾼다. 그래서 제목 머리 SUBJECT_TAG 를 바꾸면 규칙도 같이 고친다.
- 통로는 사내 Exchange 2019 EWS(HTTPS, NTLM/Negotiate). SMTP 25번은 STARTTLS 가 없어 암호가 거의 평문으로 가서 쓰지 않는다.
- 인증은 pywin32 의 sspi(Windows 내장 인증)로 직접 한다. requirements 에 이미 있는 pywin32 만 쓰므로 145 에서 pip 를 새로
  받을 필요가 없다. pywin32 가 없으면 알림만 꺼지고 안내 페이지는 그대로 돈다.
- 계정과 암호는 backend\.env 의 HITESS_MAIL_USER, HITESS_MAIL_PASSWORD 에서만 읽는다(git 밖, 145 에서 손으로 넣음).
- HITESS_MAIL_ANSWER_COPY(2026-12-09) = 답변 사본을 따로 받을 주소. 답변과 상태 변경 알림을 '[Hi-TESS 답변] 제목' 으로 그 주소에 한 통 더 보낸다.
  환경 변수가 있으면 그것이 먼저다. 암호는 화면, 로그, 예외 문구 어디에도 찍지 않는다.
- 발송은 뒤의 스레드 하나가 차례로 한다. 글 저장은 큐에 넣기만 하고 돌아가므로 메일이 느리거나 실패해도 막히지 않는다.
  서버를 다시 시작하는 순간 큐에 남은 메일은 사라진다(드문 일이라 감수).
- 로그인이 거부되면(401) 그 뒤로는 보내지 않는다. 암호가 만료된 채 글마다 다시 시도하면 공용 계정이 잠길 수 있어서다.
  .env 암호를 고친 뒤 Server Manager 에서 Portal 을 다시 시작하면 풀린다.
- 실패와 성공은 Server Manager 창(표준 출력)과 backend/logs/portal/mail.log 에 남는다.

시험: cd backend; .venv\Scripts\python.exe -m app.portal.mailer --test --to kwonhyukmin@hd.com
(.env 에 계정이 없으면 계정과 암호를 그 창에서 묻는다. 입력한 암호는 화면에 보이지 않는다.)
"""
from __future__ import annotations

import argparse
import base64
import html
import http.client
import json
import os
import queue
import re
import ssl
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

from .board import ANSWER_NAME, link_html

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE.parents[1]
ENV_FILE = BACKEND_DIR / ".env"
LOG_FILE = BACKEND_DIR / "logs" / "portal" / "mail.log"

DEFAULT_EWS = "https://exmail.hd.com/EWS/Exchange.asmx"
DEFAULT_SENDER = "hitess@hd.com"
SUBJECT_TAG = "[Hi-TESS 게시판]"      # ⚠ Hi-TESS 메일함 규칙의 조건. 바꾸면 규칙도 같이 고친다
TIMEOUT = 20.0                         # 메일 한 통(연결과 응답)에 기다리는 시간
BODY_MAX = 1000                        # 본문에 싣는 글 내용 길이
QUEUE_MAX = 100
CHECK_FIRST = 60.0                 # Portal 이 뜬 뒤 첫 점검까지(초)
CHECK_EVERY = 12 * 3600.0          # 정기 점검 간격(초). 로그인 실패가 잠김으로 번지지 않게 드물게

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")   # XML 1.0 에 넣을 수 없는 제어 문자
_M = "{http://schemas.microsoft.com/exchange/services/2006/messages}"


class MailError(Exception):
    """kind: auth(로그인 거부), net(연결 실패), http(EWS 가 오류 응답), ews(EWS 가 거절), setup(설정이나 모듈 없음)."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Settings:
    user: str = ""
    password: str = ""
    sender: str = DEFAULT_SENDER
    ews: str = DEFAULT_EWS
    auth: str = "Negotiate"            # PowerShell Invoke-WebRequest -Credential 과 같은 방식. 안 되면 .env 에 NTLM
    answer_copy: tuple = ()            # 답변 사본을 따로 받을 주소(HITESS_MAIL_ANSWER_COPY, 쉼표로 여럿, 2026-12-09)

    @property
    def ready(self) -> bool:
        return bool(self.user and self.password)


def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    r"""backend\.env 에서 HITESS_MAIL_* 만 읽는다(안내 페이지는 다른 설정을 읽지 않는다)."""
    out: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line.startswith("HITESS_MAIL_") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def load_settings(path: Path = ENV_FILE, environ: dict | None = None) -> Settings:
    env = read_env(path) | {k: v for k, v in (os.environ if environ is None else environ).items() if k.startswith("HITESS_MAIL_")}
    auth = env.get("HITESS_MAIL_AUTH", "").strip()
    return Settings(user=env.get("HITESS_MAIL_USER", "").strip(), password=env.get("HITESS_MAIL_PASSWORD", ""),
                    sender=env.get("HITESS_MAIL_ADDRESS", "").strip() or DEFAULT_SENDER,
                    ews=env.get("HITESS_MAIL_EWS", "").strip() or DEFAULT_EWS,
                    auth=auth if auth in ("Negotiate", "NTLM") else "Negotiate",
                    answer_copy=answer_copy_addresses(env.get("HITESS_MAIL_ANSWER_COPY", "")))


def answer_copy_addresses(raw: str) -> tuple:
    """HITESS_MAIL_ANSWER_COPY → 주소들(모양이 틀린 값은 뺀다). 주소는 공개 저장소에 두지 않으려고 145 .env 에만 적는다."""
    from .board import EMAIL_RE

    out = []
    for part in (raw or "").replace(";", ",").split(","):
        addr = part.strip().lower()
        if addr and len(addr) <= 254 and EMAIL_RE.fullmatch(addr) and addr not in out:
            out.append(addr)
    return tuple(out)


# ── EWS ────────────────────────────────────────────────────────────────
def _xml(text: str) -> str:
    return escape(_CTRL_RE.sub("", text or ""))


def soap_message(subject: str, body: str, to: list[str], attachments=(), html_body: bool = True, cc=()) -> bytes:
    """CreateItem(보내고 보낸 편지함에 사본). 본문은 HTML(사용자가 쓴 값은 html_page 가 이스케이프한다).
    attachments = [(이름, mime, 바이트, content_id)] — 본문의 <img src="cid:..."> 가 가리키는 그림(IsInline).
    그림이 아닌 것(게시판 PDF, CSV, 2026-12-11)은 보통 첨부로 붙는다(IsInline false)."""
    rcpt = "".join(f"<t:Mailbox><t:EmailAddress>{_xml(a)}</t:EmailAddress></t:Mailbox>" for a in to)
    # 참조(2026-12-09, 게시판 답변). EWS 스키마 순서상 ToRecipients 바로 뒤에 둔다
    ccs = "".join(f"<t:Mailbox><t:EmailAddress>{_xml(a)}</t:EmailAddress></t:Mailbox>" for a in cc)
    ccs = f"<t:CcRecipients>{ccs}</t:CcRecipients>" if ccs else ""
    files = "".join(f"<t:FileAttachment><t:Name>{_xml(name)}</t:Name><t:ContentType>{_xml(mime)}</t:ContentType>"
                    f"<t:ContentId>{_xml(cid)}</t:ContentId><t:IsInline>{'true' if mime.startswith('image/') else 'false'}</t:IsInline>"
                    f"<t:Content>{base64.b64encode(data).decode('ascii')}</t:Content></t:FileAttachment>"
                    for name, mime, data, cid in attachments)
    files = f"<t:Attachments>{files}</t:Attachments>" if files else ""
    xml = ('<?xml version="1.0" encoding="utf-8"?>'
           '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types" '
           'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages">'
           '<soap:Header><t:RequestServerVersion Version="Exchange2016"/></soap:Header>'
           '<soap:Body><m:CreateItem MessageDisposition="SendAndSaveCopy">'
           '<m:SavedItemFolderId><t:DistinguishedFolderId Id="sentitems"/></m:SavedItemFolderId>'
           f'<m:Items><t:Message><t:Subject>{_xml(subject)}</t:Subject>'
           f'<t:Body BodyType="{"HTML" if html_body else "Text"}">{_xml(body)}</t:Body>{files}'
           f'<t:ToRecipients>{rcpt}</t:ToRecipients>{ccs}</t:Message></m:Items>'
           '</m:CreateItem></soap:Body></soap:Envelope>')
    return xml.encode("utf-8")


def check_response(payload: bytes) -> None:
    """EWS 응답의 ResponseClass 가 Success 가 아니면 MailError(ews)."""
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        raise MailError("ews", "EWS 응답을 읽지 못했습니다")
    msgs = [el for el in root.iter() if el.tag.endswith("ResponseMessage")]
    if not msgs:
        raise MailError("ews", "EWS 응답에 결과가 없습니다")
    for el in msgs:
        if el.get("ResponseClass") != "Success":
            code = el.findtext(f"{_M}ResponseCode") or "?"
            text = el.findtext(f"{_M}MessageText") or ""
            raise MailError("ews", f"EWS 거절 {code} {text}".strip())


def _challenge(headers: list[str], pkg: str) -> bytes | None:
    for value in headers:
        name, _, token = value.strip().partition(" ")
        if name.lower() == pkg.lower() and token.strip():
            return base64.b64decode(token.strip())
    return None


def _client(settings: Settings, host: str):
    try:
        import sspi                               # pywin32 — Windows 인증(NTLM/Kerberos)
    except ImportError:
        raise MailError("setup", "pywin32(sspi)가 없어 보낼 수 없습니다")
    user, domain = settings.user, None
    if "\\" in user:                              # DOMAIN\user 도 받는다(UPN 이면 그대로)
        domain, user = user.split("\\", 1)
    return sspi.ClientAuth(settings.auth, auth_info=(user, domain, settings.password), targetspn=f"HTTP/{host}")


def send_ews(settings: Settings, subject: str, body: str, to: list[str], attachments=(), cc=()) -> None:
    """한 통 보낸다. 실패하면 MailError."""
    check_response(ews_call(settings, soap_message(subject, body, to, attachments, cc=cc)))


EMPLOYEE_RE = re.compile(r"^[A-Za-z0-9._-]{2,30}$")


def resolve_email(settings: Settings, employee_id: str) -> str | None:
    """사번(Windows 계정 이름) → 회사 메일 주소. 사내 주소록(EWS ResolveNames, 읽기만)에서 딱 하나 나올 때만 돌려준다.
    2026-12-03 실측: A476854 → 그 사람 주소 하나, 없는 사번 → ErrorNameResolutionNoResults."""
    if not EMPLOYEE_RE.fullmatch(employee_id or ""):
        return None
    xml = ('<?xml version="1.0" encoding="utf-8"?>'
           '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types" '
           'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages">'
           '<soap:Header><t:RequestServerVersion Version="Exchange2016"/></soap:Header><soap:Body>'
           '<m:ResolveNames ReturnFullContactData="false" SearchScope="ActiveDirectory">'
           f'<m:UnresolvedEntry>{_xml(employee_id)}</m:UnresolvedEntry></m:ResolveNames></soap:Body></soap:Envelope>')
    return parse_resolve(ews_call(settings, xml.encode("utf-8")))


def check_login(settings: Settings) -> None:
    """정기 점검(2026-12-03): 메일을 보내지 않고 로그인만 확인한다. 보내는 주소를 주소록에서 찾는 읽기 요청 하나.
    암호가 만료되면 다음 글이 올라오기 전에 알아채려고 둔다. 실패하면 MailError."""
    xml = ('<?xml version="1.0" encoding="utf-8"?>'
           '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types" '
           'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages">'
           '<soap:Header><t:RequestServerVersion Version="Exchange2016"/></soap:Header><soap:Body>'
           '<m:ResolveNames ReturnFullContactData="false" SearchScope="ActiveDirectory">'
           f'<m:UnresolvedEntry>{_xml(settings.sender)}</m:UnresolvedEntry></m:ResolveNames></soap:Body></soap:Envelope>')
    parse_resolve(ews_call(settings, xml.encode("utf-8")))


def parse_resolve(payload: bytes) -> str | None:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        raise MailError("ews", "주소록 응답을 읽지 못했습니다")
    msg = next((el for el in root.iter() if el.tag.endswith("ResolveNamesResponseMessage")), None)
    if msg is None:
        raise MailError("ews", "주소록 응답에 결과가 없습니다")
    code = msg.findtext(f"{_M}ResponseCode") or ""
    if code == "ErrorNameResolutionNoResults":
        return None
    if msg.get("ResponseClass") != "Success":
        raise MailError("ews", f"주소록 찾기 실패 {code}".strip())
    found = [el.text.strip() for el in msg.iter() if el.tag.endswith("}EmailAddress") and el.text and "@" in el.text]
    return found[0] if len(found) == 1 else None


def ews_call(settings: Settings, data: bytes) -> bytes:
    """EWS 에 SOAP 하나를 보내고 응답 본문을 돌려준다. 인증은 한 연결 안에서 주고받는다(NTLM 은 연결에 묶인다)."""
    if not settings.ready:
        raise MailError("setup", "HITESS_MAIL_USER 나 HITESS_MAIL_PASSWORD 가 없습니다")
    url = urlsplit(settings.ews)
    if url.scheme != "https" or not url.hostname:
        raise MailError("setup", "HITESS_MAIL_EWS 는 https 주소여야 합니다")
    conn = http.client.HTTPSConnection(url.hostname, url.port or 443, timeout=TIMEOUT, context=ssl.create_default_context())
    try:
        client = _client(settings, url.hostname)
        token_in = None
        for _ in range(4):
            try:
                _, out = client.authorize(token_in)
            except Exception as exc:              # pywintypes.error — 계정 형식, 도메인 문제 등
                raise MailError("auth", f"Windows 인증 준비 실패({type(exc).__name__})") from None
            token = base64.b64encode(out[0].Buffer).decode("ascii")   # type: ignore[arg-type] — pywin32 스텁이 str 로 적음
            try:
                conn.request("POST", url.path or "/EWS/Exchange.asmx", body=data,
                             headers={"Content-Type": "text/xml; charset=utf-8", "Authorization": f"{settings.auth} {token}"})
                resp = conn.getresponse()
                payload = resp.read()
            except (OSError, http.client.HTTPException) as exc:
                raise MailError("net", f"EWS 연결 실패({type(exc).__name__}: {exc})") from None
            if resp.status != 401:
                break
            token_in = _challenge(resp.headers.get_all("WWW-Authenticate") or [], settings.auth)
            if token_in is None:
                raise MailError("auth", "로그인 거부(401): 암호가 틀렸거나 만료됐거나 계정이 잠겼습니다")
        else:
            raise MailError("auth", "로그인 거부(401): 인증 주고받기가 끝나지 않았습니다")
        if resp.status != 200:
            raise MailError("http", f"EWS 응답 {resp.status} {resp.reason}")
        return payload
    finally:
        conn.close()


# ── 알림 내용 ───────────────────────────────────────────────────────────
# Outlook(데스크톱)은 Word 로 HTML 을 그려서 표와 인라인 스타일만 믿을 만하다. 그림은 width 속성으로 줄인다(max-width 무시).
MAIL_IMAGES_MAX = 8 * 1024 * 1024      # 한 통에 넣는 그림 합계. 넘는 그림은 '게시판에서 보세요'로 남긴다(사내 메일 크기 제한 대비)
IMG_WIDTH = 590                         # 본문 상자 안(680 - 여백)에 들어가는 폭(2026-12-11 그림을 상자 안으로)
WEEKDAYS = "월화수목금토일"
FONT = "'Malgun Gothic','맑은 고딕',sans-serif"


def image_size(data: bytes) -> tuple[int, int] | None:
    """PNG, GIF, JPEG, WEBP 의 가로세로(못 읽으면 None)."""
    try:
        if data.startswith(b"\x89PNG"):
            return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
        if data.startswith(b"\xff\xd8"):
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
            return None
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            kind = data[12:16]
            if kind == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
            if kind == b"VP8 ":
                return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
            if kind == b"VP8L":
                b = int.from_bytes(data[21:25], "little")
                return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    except (IndexError, ValueError):
        return None
    return None


def when_text(stamp: str) -> str:
    """'2026-12-03 12:46' → '12월 3일(수) 오후 12:46'."""
    try:
        t = time.strptime(stamp.strip()[:16], "%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return stamp or ""
    hour = t.tm_hour % 12 or 12
    return f"{t.tm_mon}월 {t.tm_mday}일({WEEKDAYS[t.tm_wday]}) {'오전' if t.tm_hour < 12 else '오후'} {hour}:{t.tm_min:02d}"


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def _clip(text: str, n: int = BODY_MAX) -> tuple[str, bool]:
    text = (text or "").strip()
    return (text, False) if len(text) <= n else (text[:n].rstrip(), True)


def _subject_about(target: str) -> str:
    return {"WorkBench": "WorkBench 관련 ", "LogBook": "LogBook 관련 ", "Hi-TESS 전체": "Hi-TESS 전체에 대한 "}.get(target or "", "")


def _size_text(n: int) -> str:
    return f"{n / 1048576:.1f}MB" if n >= 1048576 else f"{max(1, round(n / 1024))}KB"


def pick_images(images, budget: int = MAIL_IMAGES_MAX) -> tuple[list[tuple[str, str, bytes, str]], int]:
    """[(이름, mime, 바이트)] → 메일에 넣을 [(이름, mime, 바이트, cid)]와 크기 때문에 뺀 개수. PDF, CSV 도 같은 한도 안에서 싣는다(2026-12-11)."""
    picked, left, used = [], 0, 0
    for i, (name, mime, data) in enumerate(images or []):
        if used + len(data) > budget:
            left += 1
            continue
        used += len(data)
        picked.append((name, mime, data, f"board-{i + 1}-{int(time.time() * 1000) % 10_000_000}@hitess"))
    return picked, left


LOGO_FILE = BACKEND_DIR.parent / "frontend" / "src" / "assets" / "hitess-mark.png"
CONFIG_FILE = HERE / "portal.json"
LOGO_CID = "hitess-mark@hitess"            # 그림 없이 다시 보낼 때도 이 첨부는 남긴다(서명 로고가 깨지지 않게)
SITE = "http://hitess.hd.com"
TAGLINE = "구조 전문가의 해석을 현업이 직접 쓰는 플랫폼"     # 메인 페이지 첫 화면 문구와 같다(page.html)


def logo_attachment() -> tuple[str, str, bytes, str] | None:
    try:
        return ("hitess-mark.png", "image/png", LOGO_FILE.read_bytes(), LOGO_CID)
    except OSError:
        return None


def contact_info(path: Path = CONFIG_FILE) -> dict:
    """메인 페이지와 같은 portal.json contact(team, name, email, phone). 못 읽으면 빈 값. 서명은 이 중 team 만 쓴다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8")).get("contact") or {}
    except (OSError, ValueError, AttributeError):
        return {}
    return {k: str(data.get(k) or "").strip() for k in ("team", "name", "email", "phone")}


def signature_html(logo_cid: str = "", contact: dict | None = None) -> str:
    """메일 아래 서명: 로고 | Hi-TESS, 한 줄 소개, 소속, 바로 가기. 그 아래 자동 알림 안내.

    개인 이름, 메일 주소, 내선은 싣지 않는다(2026-12-03 사용자 결정 — 답변자를 Hi-TESS 로 통일했고 회신도 Hi-TESS 메일함으로 간다).
    """
    c = contact if contact is not None else contact_info()
    sep = '<span style="color:#BDC3CA">&nbsp;&nbsp;|&nbsp;&nbsp;</span>'
    link = 'style="color:#1B3E6E;text-decoration:none"'
    org = _esc(" ".join(x for x in ("HD현대중공업", c.get("team", "")) if x))
    goes = sep.join(f'<a href="{SITE}{p}" {link}>{t}</a>' for p, t in (("", "hitess.hd.com"), ("/wbdownload", "WorkBench 내려받기"),
                                                                    ("/logbook", "LogBook 열기")))
    logo = (f'<td valign="middle" style="padding:0 16px 0 0"><img src="cid:{_esc(logo_cid)}" width="46" height="45" alt="Hi-TESS" '
            f'style="display:block;border:0"></td>') if logo_cid else ""
    return f"""<tr><td style="padding:28px 22px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse">
<tr><td style="border-top:1px solid #E0E5EC;font-size:1px;line-height:1px;height:1px">&nbsp;</td></tr></table></td></tr>
<tr><td style="padding:18px 22px 4px"><table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse"><tr>
{logo}<td valign="middle" style="border-left:3px solid #6BE8C1;padding:2px 0 2px 16px;font-family:{FONT}">
<div style="font-size:17px;font-weight:bold;color:#002554;line-height:1.3">Hi-TESS</div>
<div style="font-size:12.5px;color:#4E5359;line-height:1.5">{TAGLINE}</div>
<div style="font-size:12px;color:#686D74;line-height:1.6;margin-top:6px">{org}</div>
<div style="font-size:12px;line-height:1.6">{goes}</div></td></tr></table></td></tr>
<tr><td style="padding:14px 22px 24px;font-family:{FONT};font-size:11.5px;line-height:1.6;color:#90959C">
Hi-TESS 게시판에서 자동으로 보내는 알림입니다. 이 메일에 회신하면 Hi-TESS 메일함({DEFAULT_SENDER})으로 갑니다. 다른 분도 볼 수 있게 답은 게시판에 남겨 주시면 좋습니다.</td></tr>"""


def notes_html(notes) -> str:
    """답변 칸 안 맨 아래의 '답변에서 안내한 업데이트'(2026-12-09, 2026-12-11 답변 칸 안으로 옮김: 따로 떨어진 칸이면 답변에 달린 단추로만
    보인다는 사용자 지적). 게시판 글에 연결된 안내마다 제목과 [○○ 업데이트 안내 보기 →] 링크. html_page 의 inside 로 답변 상자 안에 들어간다."""
    rows = ""
    for n in notes or []:
        path = str(n.get("path") or "")
        if not path:
            continue
        url = SITE + path if path.startswith("/") else path
        app = str(n.get("app") or "").strip()
        badge = (f'<span style="display:inline-block;background:#ffffff;border:1px solid #C9D6E8;color:#002554;font-size:12px;font-weight:bold;'
                 f'padding:0 6px;border-radius:4px;margin-right:6px">{_esc(app)}</span>' if app else "")
        date = f'<span style="color:#90959C;font-size:12.5px;margin-left:6px">{_esc(n.get("date") or "")}</span>' if n.get("date") else ""
        label = f"{app} 업데이트 안내 보기" if app else "업데이트 안내 보기"
        rows += (f'<tr><td style="padding:10px 0 0;font-family:{FONT};font-size:14px;line-height:1.6;color:#13171C">{badge}'
                 f'<b>{_esc(n.get("title") or "")}</b>{date}</td></tr>'
                 f'<tr><td style="padding:6px 0 0"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
                 f'<td style="border:1px solid #002554;border-radius:6px;background:#ffffff;padding:7px 14px">'
                 f'<a href="{_esc(url)}" style="font-family:{FONT};font-size:13px;font-weight:bold;color:#002554;text-decoration:none">'
                 f'{_esc(label)} &rarr;</a></td></tr></table></td></tr>')
    if not rows:
        return ""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin-top:18px">'
            f'<tr><td style="border-top:1px dashed #C9D6E8;font-size:1px;line-height:1px;height:1px">&nbsp;</td></tr>'
            f'<tr><td style="padding-top:14px;font-family:{FONT};font-size:14px;font-weight:bold;color:#002554">답변에서 안내한 업데이트</td></tr>'
            f'<tr><td style="padding-top:2px;font-family:{FONT};font-size:13px;line-height:1.6;color:#4E5359">'
            f'위 답변의 내용이 반영된 업데이트입니다. 바뀐 화면과 사용 방법을 업데이트 안내 글에서 그림과 함께 볼 수 있습니다.</td></tr>'
            f'{rows}</table>')


QUESTION_MAX = 1000                    # 답변 메일 아래에 싣는 원글 길이


def question_html(post: dict, files=()) -> str:
    """답변 메일의 '원래 요청 글' 칸(2026-12-11 사용자 요청, 같은 날 답변 위로 옮김: 요청 → 답변 순서로 읽히게). 무엇에 대한 답인지 메일만 보고 알 수 있게 원글 제목, 작성자, 날짜, 본문을 싣는다.
    원글 그림은 싣지 않는다(답변 그림과 합쳐 메일이 커지지 않게). 본문이 비면(그림만 붙인 글) 그렇다고 적는다.
    files = 원글에 붙은 그림과 파일 [{name, size}] — 이름과 크기만 적는다(2026-12-11, 파일은 게시판에서)."""
    text, clipped = _clip(post.get("content", ""), QUESTION_MAX)
    body = link_html(text.replace("\r\n", "\n"), style="color:#0B5CAD;text-decoration:underline").replace("\n", "<br>")
    name = (post.get("author_name") or "").strip()
    dept = (post.get("author_department") or "").strip()
    who = " ".join(x for x in (f"{name}님" if name else "", f"({dept})" if dept else "") if x)
    meta = ", ".join(x for x in (who, when_text(post.get("created_at", ""))) if x)
    empty = '<span style="color:#90959C">(그림만 붙인 글입니다. 게시판에서 보세요)</span>'
    more = ('<div style="margin-top:8px;color:#686D74;font-size:12.5px">원글이 길어 앞부분만 실었습니다. 전체는 게시판에서 보세요.</div>'
            if clipped else "")
    names = [f for f in files or [] if f.get("name")]
    if names:
        more += ('<div style="margin-top:8px;font-size:12.5px;color:#686D74">붙인 파일: '
                 + ", ".join(f'{_esc(f["name"])} ({_size_text(int(f.get("size") or 0))})' for f in names)
                 + '. 게시판에서 볼 수 있습니다.</div>')
    return (f'<tr><td style="padding:14px 22px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="border-collapse:collapse"><tr><td style="border-left:4px solid #BDC3CA;background:#F7F8FA;padding:14px 20px;'
            f'font-family:{FONT};font-size:13.5px;line-height:1.7;color:#4E5359">'
            f'<div style="font-size:12.5px;font-weight:bold;color:#686D74;margin-bottom:4px">원래 요청 글</div>'
            f'<div style="font-size:14.5px;font-weight:bold;color:#24282E">{_esc(post.get("title", ""))}</div>'
            f'<div style="font-size:12.5px;color:#90959C;margin-bottom:8px">{_esc(meta)}</div>'
            f'{body or empty}{more}</td></tr></table></td></tr>')


def html_page(lead: str, when: str, title: str, content: str, link: str, images, left: int = 0, clipped: bool = False,
              button: str = "게시판에서 보고 답하기", logo_cid: str = "", extra: str = "", before: str = "", inside: str = "") -> str:
    """메일 본문 HTML. lead 는 이미 이스케이프한 HTML, 나머지는 여기서 이스케이프한다. extra = 본문과 단추 사이에 넣는 행(이미 HTML).
    before = 본문 상자 위에 넣는 행(답변 메일의 원래 요청 글), inside = 본문 상자 안 맨 끝(답변에서 안내한 업데이트, 2026-12-11)."""
    body = link_html(content.replace("\r\n", "\n") if content else "", style="color:#0B5CAD;text-decoration:underline").replace("\n", "<br>")   # 주소는 링크로(2026-12-09)
    more = (f'<p style="margin:10px 0 0;color:#686D74;font-size:13px">내용이 길어 앞부분만 실었습니다. 전체는 게시판에서 보세요.</p>'
            if clipped else "")
    pics = ""
    docs = [(name, data) for name, mime, data, cid in images or [] if not mime.startswith("image/")]
    for name, mime, data, cid in images or []:
        if not mime.startswith("image/"):
            continue
        size = image_size(data)
        width = f' width="{min(size[0], IMG_WIDTH)}"' if size else ""
        pics += (f'<p style="margin:14px 0 0"><a href="{_esc(link)}"><img src="cid:{_esc(cid)}" alt="{_esc(name)}"{width} '
                 f'style="border:1px solid #D3D9E0;max-width:100%;height:auto"></a></p>')
    if docs:                     # PDF, CSV(2026-12-11): 메일에는 보통 첨부로 붙고 본문에는 이름만
        pics += (f'<p style="margin:14px 0 0;font-size:13px;color:#4E5359">첨부 파일: '
                 + ", ".join(f'<b>{_esc(n)}</b> ({_size_text(len(d))})' for n, d in docs) + '</p>')
    if left:
        pics += f'<p style="margin:12px 0 0;color:#686D74;font-size:13px">그림과 파일 {left}개는 크기 때문에 메일에 싣지 못했습니다. 게시판에서 보세요.</p>'
    return f"""<html><head><meta charset="utf-8"></head><body style="margin:0;padding:0;background:#ffffff">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse"><tr><td align="left" style="padding:8px 0">
<table role="presentation" width="680" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;font-family:{FONT};color:#13171C">
<tr><td style="background:#002554;padding:13px 22px;font-family:{FONT};font-size:14px;font-weight:bold;color:#ffffff">Hi-TESS 사용자 게시판</td></tr>
<tr><td style="padding:22px 22px 6px;font-family:{FONT};font-size:15px;line-height:1.6;color:#13171C">{lead}
<div style="margin-top:2px;font-size:13px;color:#686D74">{_esc(when)}</div></td></tr>
{before}<tr><td style="padding:14px 22px 4px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse">
<tr><td style="border-left:4px solid #002554;background:#F5F8FD;padding:16px 20px;font-family:{FONT};font-size:14px;line-height:1.75;color:#24282E">
<div style="font-size:16px;font-weight:bold;color:#13171C;margin-bottom:8px">{_esc(title)}</div>
{body or '<span style="color:#686D74">(그림만 붙였습니다)</span>'}{more}{pics}{inside}</td></tr></table></td></tr>
{extra}<tr><td style="padding:20px 22px 8px"><table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="background:#002554;border-radius:6px;padding:10px 20px"><a href="{_esc(link)}" style="font-family:{FONT};font-size:14px;font-weight:bold;color:#ffffff;text-decoration:none">{_esc(button)}</a></td>
</tr></table></td></tr>
{signature_html(logo_cid)}
</table></td></tr></table></body></html>"""


def new_post_mail(post: dict, link: str, images=()) -> tuple[str, str, list]:
    """새 요청 알림 → (제목, HTML, 첨부)."""
    name = (post.get("author_name") or "").strip() or "이름 없는 사용자"
    dept = (post.get("author_department") or "").strip()
    about = _subject_about(post.get("target", ""))
    subject = f"{SUBJECT_TAG} {name}님의 새 요청: {post.get('title', '')}"
    lead = (f'<b>{_esc(name)}</b>님{f"({_esc(dept)})" if dept else ""}이 {_esc(about)}요청을 남겼습니다.')
    text, clipped = _clip(post.get("content", ""))
    picked, left = pick_images(images)
    logo = logo_attachment()
    page = html_page(lead, when_text(post.get("created_at", "")), post.get("title", ""), text, link, picked, left, clipped,
                     logo_cid=logo[3] if logo else "")
    return subject, page, picked + ([logo] if logo else [])


def reply_mail(post: dict, author_name: str, content: str, link: str, images=(), when: str = "") -> tuple[str, str, list]:
    """작성자 덧붙임 알림 → (제목, HTML, 첨부)."""
    name = (author_name or "").strip() or "이름 없는 사용자"
    subject = f"{SUBJECT_TAG} {name}님의 덧붙임: {post.get('title', '')}"
    lead = f'<b>{_esc(name)}</b>님이 요청 <b>{_esc(post.get("title", ""))}</b>에 내용을 덧붙였습니다.'
    text, clipped = _clip(content)
    picked, left = pick_images(images)
    logo = logo_attachment()
    page = html_page(lead, when_text(when or time.strftime("%Y-%m-%d %H:%M")), "덧붙인 내용", text, link, picked, left, clipped,
                     logo_cid=logo[3] if logo else "")
    return subject, page, picked + ([logo] if logo else [])


COPY_TAG = "[Hi-TESS 답변]"          # 관리자가 따로 받는 답변 사본의 제목 머리(2026-12-09 사용자 지정)


def answer_mail(post: dict, dev_name: str, content: str, link: str, images=(), old_status: str = "", new_status: str = "",
                when: str = "", notes=(), copy_of: str | None = None, question_files=()) -> tuple[str, str, list]:
    """개발자 답변이나 상태 변경을 요청한 사람에게 알린다 → (제목, HTML, 첨부).
    notes = 글에 연결된 업데이트 안내(board.note_links). 있으면 본문 아래 '반영된 업데이트 안내' 칸을 넣는다(2026-12-09).
    답변 아래에 원글(question_html)을 늘 싣는다(2026-12-11) — post 에 content, created_at 이 있어야 한다(board.get 의 행)."""
    title = post.get("title", "")
    author = (post.get("author_name") or "").strip()
    dev = ANSWER_NAME                    # 누가 답했든 Hi-TESS 로(2026-12-03). dev_name 은 부르는 쪽 호환용으로만 받는다
    changed = bool(new_status) and new_status != old_status
    if content.strip() or images:
        subject = f"{SUBJECT_TAG} 요청하신 글에 답변이 달렸습니다: {title}"
        lead = f'{f"<b>{_esc(author)}</b>님, " if author else ""}요청하신 글에 <b>{_esc(dev)}</b>가 답변을 남겼습니다.'
    else:
        subject = f"{SUBJECT_TAG} 요청하신 글의 처리 상태가 '{new_status}'(으)로 바뀌었습니다: {title}"
        lead = f'{f"<b>{_esc(author)}</b>님, " if author else ""}요청하신 글의 처리 상태가 바뀌었습니다.'
    if copy_of is not None:              # 관리자 사본(2026-12-09): 보낸 편지함을 열지 않아도 무엇을 누구에게 보냈는지 보이게
        subject = f"{COPY_TAG} {title}"
        lead = f'{_esc(copy_of)} 보낸 답변입니다.'
    if changed:
        lead += (f'<div style="margin-top:8px;font-size:13.5px;color:#4E5359">처리 상태 '
                 f'<span style="color:#90959C">{_esc(old_status or "접수")}</span> &rarr; '
                 f'<b style="color:#002554">{_esc(new_status)}</b></div>')
    text, clipped = _clip(content)
    picked, left = pick_images(images)
    logo = logo_attachment()
    # 순서(2026-12-11 사용자 지시): 원래 요청 글 → Hi-TESS 답변(안에 답변에서 안내한 업데이트) → [답변 보기]
    page = html_page(lead, when_text(when or time.strftime("%Y-%m-%d %H:%M")), f"{dev} 답변",
                     text or (f"처리 상태를 '{new_status}'(으)로 바꿨습니다." if changed else ""),
                     link, picked, left, clipped, button="답변 보기", logo_cid=logo[3] if logo else "",
                     before=question_html(post, question_files), inside=notes_html(notes))
    return subject, page, picked + ([logo] if logo else [])


# ── 뒤에서 보내기 ─────────────────────────────────────────────────────────
def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Mailer:
    """notify() 는 큐에 넣고 바로 돌아온다. 예외를 밖으로 내지 않는다(글 저장을 막지 않게)."""

    def __init__(self, settings: Settings | None = None, send=send_ews, log_file: Path | None = LOG_FILE, out=None,
                 resolve=resolve_email, check=check_login):
        self.settings = settings if settings is not None else load_settings()
        self._send = send
        self._resolve = resolve
        self._emails: dict[str, str] = {}     # 사번 → 주소(프로세스가 도는 동안만)
        self._log_file = log_file
        self._out = out if out is not None else sys.stdout
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.blocked = ""                  # 로그인이 거부된 뒤에는 보내지 않는다(계정 잠김 방지)
        # 발송 상태(관리자 게시판 화면에 보인다, 2026-12-03). 끊겨도 아무도 모르는 일을 막으려고 mail-status.json 에 남긴다.
        self._check = check
        self._status_file = log_file.with_name("mail-status.json") if log_file is not None else None
        self.last_ok = ""                  # 마지막으로 보낸 때
        self.last_fail: dict = {}          # {at, kind, text, subject}
        self.last_check: dict = {}         # {at, ok}
        self.missed = 0                    # 마지막 실패 뒤 못 보낸 알림 수
        self._checker: threading.Thread | None = None
        self._load_status()

    @property
    def enabled(self) -> bool:
        return self.settings.ready

    def describe(self) -> str:
        if not self.enabled:
            return "게시판 메일 알림 꺼짐(backend\\.env 에 HITESS_MAIL_USER, HITESS_MAIL_PASSWORD 없음)"
        return f"게시판 메일 알림 켜짐({self.settings.sender} 로 보냄, 받는 사람은 그 메일함 규칙)"

    def log(self, level: str, text: str) -> None:
        line = f"{level}: [메일] {text}"
        try:
            print(line, file=self._out, flush=True)
        except Exception:
            pass
        if self._log_file is not None:
            try:
                self._log_file.parent.mkdir(parents=True, exist_ok=True)
                with self._log_file.open("a", encoding="utf-8") as fh:
                    fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
            except OSError:
                pass

    # ── 발송 상태 ──
    def _load_status(self) -> None:
        if self._status_file is None:
            return
        try:
            data = json.loads(self._status_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.last_ok = str(data.get("last_ok") or "")
        self.last_fail = data.get("last_fail") if isinstance(data.get("last_fail"), dict) else {}
        self.last_check = data.get("last_check") if isinstance(data.get("last_check"), dict) else {}
        self.missed = int(data.get("missed") or 0)

    def _save_status(self) -> None:
        if self._status_file is None:
            return
        try:
            self._status_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._status_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"last_ok": self.last_ok, "last_fail": self.last_fail, "last_check": self.last_check,
                                       "missed": self.missed}, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self._status_file)
        except OSError:
            pass

    def _mark_ok(self) -> None:
        self.last_ok = _now()
        self.missed = 0
        self._save_status()

    def _mark_fail(self, kind: str, text: str, subject: str) -> None:
        self.last_fail = {"at": _now(), "kind": kind, "text": text, "subject": subject}
        self.missed += 1 if subject else 0
        self._save_status()

    def _mark_missed(self) -> None:
        self.missed += 1
        self._save_status()

    def status(self) -> dict:
        """state: off(설정 없음) | ok | failing(마지막 시도가 실패) | blocked(로그인 거부로 멈춤)."""
        if not self.enabled:
            state = "off"
        elif self.blocked:
            state = "blocked"
        else:
            good = max(self.last_ok, str(self.last_check.get("at") or "") if self.last_check.get("ok") else "")
            fail = str(self.last_fail.get("at") or "")
            state = "failing" if fail and fail > good else "ok"
        return {"state": state, "last_ok": self.last_ok, "last_fail": dict(self.last_fail), "last_check": dict(self.last_check),
                "missed": self.missed if state in ("failing", "blocked") else 0, "sender": self.settings.sender}

    def check_now(self) -> bool:
        """로그인 점검 한 번. 멈춘 뒤에는 하지 않는다(잠김 방지 — 암호를 고치고 Portal 을 다시 시작하면 처음부터)."""
        if not self.enabled or self.blocked:
            return False
        try:
            self._check(self.settings)
        except MailError as exc:
            self.last_check = {"at": _now(), "ok": False}
            self._mark_fail(exc.kind, str(exc), "")
            if exc.kind == "auth":
                self.blocked = str(exc)
                self.log("WARNING", f"점검: {exc} — 알림을 멈춥니다. backend\\.env 의 HITESS_MAIL_PASSWORD 를 고친 뒤 "
                                    f"Server Manager 에서 Portal 을 다시 시작하세요.")
            else:
                self.log("WARNING", f"점검 실패({exc.kind}) {exc}")
            return False
        except Exception as exc:          # noqa: BLE001 — 점검 스레드가 죽지 않게
            self.last_check = {"at": _now(), "ok": False}
            self._mark_fail("error", type(exc).__name__, "")
            self.log("WARNING", f"점검 실패({type(exc).__name__})")
            return False
        self.last_check = {"at": _now(), "ok": True}
        self._save_status()
        self.log("INFO", "점검: 메일 계정 로그인 정상")
        return True

    def start_checks(self, first: float = CHECK_FIRST, every: float = CHECK_EVERY) -> None:
        if not self.enabled or self._checker is not None:
            return

        def loop() -> None:
            time.sleep(first)
            while True:
                self.check_now()
                time.sleep(every)

        self._checker = threading.Thread(target=loop, name="portal-mail-check", daemon=True)
        self._checker.start()

    def notify(self, subject: str, body: str, attachments=(), to_employee: str = "", cc_employees=()) -> bool:
        """to_employee 가 없으면 Hi-TESS 메일함 자신(→ 관리자 규칙), 있으면 그 사번의 회사 주소로 보낸다.
        cc_employees = 참조로 함께 받을 사번이나 메일 주소(2026-12-09, 게시판 답변). 주소록에서 못 찾은 사람은 빼고 로그만 남긴다."""
        try:
            if not self.enabled:
                return False
            if self.blocked:
                self._mark_missed()
                self.log("WARNING", f"보내지 않음(로그인 거부 뒤 멈춤): {subject}")
                return False
            self._queue.put_nowait((subject, body, list(attachments or []), to_employee, list(cc_employees or [])))
            with self._lock:
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._run, name="portal-mailer", daemon=True)
                    self._thread.start()
            return True
        except queue.Full:
            self.log("WARNING", f"큐가 가득 차 버림: {subject}")
        except Exception as exc:          # noqa: BLE001 — 알림 때문에 글 저장이 실패하면 안 된다
            self.log("WARNING", f"알림 준비 실패({type(exc).__name__}): {subject}")
        return False


    def _address(self, employee_id: str) -> str | None:
        """사번 → 회사 주소(사내 주소록, 프로세스가 도는 동안 기억). 못 찾으면 None.
        '@' 가 든 값은 관리자가 직접 적은 메일 주소(회원이 아닌 참조자, 2026-12-09)라 그대로 쓴다."""
        if "@" in employee_id:
            return employee_id
        address = self._emails.get(employee_id) or self._resolve(self.settings, employee_id)
        if address:
            self._emails[employee_id] = address
        return address

    def _run(self) -> None:
        while True:
            subject, body, attachments, to_employee, cc_employees = self._queue.get()
            try:
                if self.blocked:
                    self._mark_missed()
                    self.log("WARNING", f"보내지 않음(로그인 거부 뒤 멈춤): {subject}")
                    continue
                started = time.monotonic()
                to = [self.settings.sender]
                cc: list[str] = []
                for eid in cc_employees:
                    try:                            # 참조 한 사람 때문에 메일 전체가 취소되지 않게(로그인 거부는 아래 발송에서 다시 걸린다)
                        found = self._address(eid)
                    except MailError as exc:
                        if exc.kind == "auth":
                            raise
                        self.log("WARNING", f"참조 {eid} 의 주소를 찾다 실패해 참조에서 뺌({exc}): {subject}")
                        continue
                    if found and found not in cc:
                        cc.append(found)
                    elif not found:
                        self.log("WARNING", f"참조 {eid} 의 메일 주소를 사내 주소록에서 찾지 못해 참조에서 뺌: {subject}")
                if to_employee:
                    address = self._address(to_employee)
                    if not address and not cc:
                        self.log("WARNING", f"{to_employee} 의 메일 주소를 사내 주소록에서 찾지 못해 보내지 않음: {subject}")
                        continue
                    if address:
                        to = [address]
                        cc = [a for a in cc if a != address]
                    else:                           # 작성자 주소는 못 찾았지만 참조자에게는 보낸다
                        self.log("WARNING", f"{to_employee} 의 메일 주소를 찾지 못해 참조자에게만 보냄: {subject}")
                        to, cc = cc[:1], cc[1:]
                extra = {"cc": cc} if cc else {}    # 참조가 없으면 예전 모양 그대로 부른다(시험의 가짜 send 호환)
                try:
                    self._send(self.settings, subject, body, to, attachments, **extra)
                except MailError as exc:
                    keep = [a for a in attachments if a[3] == LOGO_CID]
                    if len(keep) == len(attachments) or exc.kind not in ("ews", "http"):
                        raise
                    # 그림이나 첨부 파일 때문에 거절됐을 수 있다(크기 제한 등) → 없이 한 번 더
                    self.log("WARNING", f"그림, 파일을 넣어 못 보냄({exc}), 빼고 다시 보냅니다: {subject}")
                    note = ('<p style="font-family:Malgun Gothic,sans-serif;font-size:13px;color:#A34A07">'
                            '붙인 그림과 파일을 메일에 싣지 못했습니다. 게시판에서 보세요.</p>')
                    body = body.replace("</body>", note + "</body>", 1)
                    self._send(self.settings, subject, body, to, keep, **extra)
                self._mark_ok()
                self.log("INFO", f"보냄({time.monotonic() - started:.1f}초, 그림 {len(attachments)}장"
                                 f"{', 작성자 ' + to_employee if to_employee else ''}{f', 참조 {len(cc)}명' if cc else ''}): {subject}")
            except MailError as exc:
                self._mark_fail(exc.kind, str(exc), subject)
                if exc.kind == "auth":
                    self.blocked = str(exc)
                    self.log("WARNING", f"{exc} — 알림을 멈춥니다. backend\\.env 의 HITESS_MAIL_PASSWORD 를 고친 뒤 "
                                        f"Server Manager 에서 Portal 을 다시 시작하세요. 못 보낸 것: {subject}")
                else:
                    self.log("WARNING", f"못 보냄({exc.kind}) {exc}: {subject}")
            except Exception as exc:      # noqa: BLE001 — 스레드가 죽지 않게
                self._mark_fail("error", type(exc).__name__, subject)
                self.log("WARNING", f"못 보냄({type(exc).__name__}): {subject}")
            finally:
                self._queue.task_done()

    def drain(self, timeout: float = 5.0) -> None:
        """큐가 빌 때까지 기다린다(시험용)."""
        end = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.02)


# ── 시험 ─────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.portal.mailer", description="Hi-TESS 게시판 알림 메일 시험")
    parser.add_argument("--test", action="store_true", help="시험 메일 한 통을 보낸다")
    parser.add_argument("--to", help="받는 주소(시험은 kwonhyukmin@hd.com 이나 hitess@hd.com 으로만)")
    args = parser.parse_args(argv)
    settings = load_settings()
    if not args.test:
        print(Mailer(settings, log_file=None).describe())
        return 0
    if not args.to:
        parser.error("--to 가 필요합니다")
    if not settings.ready:
        import getpass
        user = settings.user or input("로그인 ID(예: VA00866@bp.hd.com): ").strip()
        password = settings.password or getpass.getpass("암호(화면에 보이지 않음): ")
        settings = Settings(user=user, password=password, sender=settings.sender, ews=settings.ews, auth=settings.auth)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    images = []
    post = {"title": "알림 메일 시험", "target": "기타", "author_name": "Hi-TESS", "author_department": os.environ.get("COMPUTERNAME", ""),
            "created_at": stamp, "content": f"게시판 알림 메일이 이렇게 보입니다.\n받는 주소: {args.to}\n인증 방식: {settings.auth}"}
    subject, body, attachments = new_post_mail(post, "http://hitess.hd.com/board", images)
    print(f"보내는 중: {settings.ews} ({settings.auth}) → {args.to}, 그림 {len(attachments)}장", flush=True)
    started = time.monotonic()
    try:
        send_ews(settings, subject, body, [args.to], attachments)
    except MailError as exc:
        print(f"실패({exc.kind}): {exc}", flush=True)
        return 1
    print(f"보냄({time.monotonic() - started:.1f}초). 받은 편지함에서 '{subject}' 를 확인하세요.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
