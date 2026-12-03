r"""Hi-TESS 게시판 알림 메일(2026-12-03). 새 글과 사용자 댓글을 Hi-TESS 공용 메일 계정으로 알린다.

왜 이렇게:
- 받는 사람은 코드에 두지 않는다. 늘 Hi-TESS 메일함 자신(hitess@hd.com)에게 보내고, 그 메일함의 받은 편지함 규칙
  ('보낸 사람 = Hi-TESS' 그리고 '제목에 [Hi-TESS 게시판] 포함' → 리디렉션)이 관리자들에게 넘긴다(사용자 결정).
  받는 사람을 바꿀 때 145 를 건드리지 않고 OWA 에서 바꾼다. 그래서 제목 머리 SUBJECT_TAG 를 바꾸면 규칙도 같이 고친다.
- 통로는 사내 Exchange 2019 EWS(HTTPS, NTLM/Negotiate). SMTP 25번은 STARTTLS 가 없어 암호가 거의 평문으로 가서 쓰지 않는다.
- 인증은 pywin32 의 sspi(Windows 내장 인증)로 직접 한다. requirements 에 이미 있는 pywin32 만 쓰므로 145 에서 pip 를 새로
  받을 필요가 없다. pywin32 가 없으면 알림만 꺼지고 안내 페이지는 그대로 돈다.
- 계정과 암호는 backend\.env 의 HITESS_MAIL_USER, HITESS_MAIL_PASSWORD 에서만 읽는다(git 밖, 145 에서 손으로 넣음).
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
import http.client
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
                    auth=auth if auth in ("Negotiate", "NTLM") else "Negotiate")


# ── EWS ────────────────────────────────────────────────────────────────
def _xml(text: str) -> str:
    return escape(_CTRL_RE.sub("", text or ""))


def soap_message(subject: str, body: str, to: list[str]) -> bytes:
    """CreateItem(보내고 보낸 편지함에 사본). 본문은 일반 텍스트 — 사용자가 쓴 내용이 HTML 로 해석되지 않게."""
    rcpt = "".join(f"<t:Mailbox><t:EmailAddress>{_xml(a)}</t:EmailAddress></t:Mailbox>" for a in to)
    xml = ('<?xml version="1.0" encoding="utf-8"?>'
           '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
           'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types" '
           'xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages">'
           '<soap:Header><t:RequestServerVersion Version="Exchange2016"/></soap:Header>'
           '<soap:Body><m:CreateItem MessageDisposition="SendAndSaveCopy">'
           '<m:SavedItemFolderId><t:DistinguishedFolderId Id="sentitems"/></m:SavedItemFolderId>'
           f'<m:Items><t:Message><t:Subject>{_xml(subject)}</t:Subject><t:Body BodyType="Text">{_xml(body)}</t:Body>'
           f'<t:ToRecipients>{rcpt}</t:ToRecipients></t:Message></m:Items>'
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


def send_ews(settings: Settings, subject: str, body: str, to: list[str]) -> None:
    """한 통 보낸다. 실패하면 MailError. 인증은 한 연결 안에서 주고받는다(NTLM 은 연결에 묶인다)."""
    if not settings.ready:
        raise MailError("setup", "HITESS_MAIL_USER 나 HITESS_MAIL_PASSWORD 가 없습니다")
    url = urlsplit(settings.ews)
    if url.scheme != "https" or not url.hostname:
        raise MailError("setup", "HITESS_MAIL_EWS 는 https 주소여야 합니다")
    data = soap_message(subject, body, to)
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
        check_response(payload)
    finally:
        conn.close()


# ── 알림 내용 ───────────────────────────────────────────────────────────
def _clip(text: str, n: int = BODY_MAX) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else text[:n].rstrip() + "\n...(뒷부분 생략, 게시판에서 전체를 보세요)"


def _who(name: str, department: str = "") -> str:
    name = (name or "").strip() or "(이름 없음)"
    return f"{name} ({department.strip()})" if (department or "").strip() else name


FOOTER = ("\n\n이 메일은 Hi-TESS 안내 페이지가 자동으로 보냈습니다. 이 메일에 회신하지 말고 게시판에서 답해 주세요."
          "\n받는 사람은 Hi-TESS 메일함의 받은 편지함 규칙에서 정합니다.")


def new_post_mail(post: dict, link: str) -> tuple[str, str]:
    subject = f"{SUBJECT_TAG} 새 글: {post.get('title', '')}"
    body = ("Hi-TESS 사용자 게시판에 새 글이 올라왔습니다.\n\n"
            f"제목: {post.get('title', '')}\n대상: {post.get('target', '')}\n"
            f"작성자: {_who(post.get('author_name', ''), post.get('author_department', ''))}\n"
            f"시각: {post.get('created_at', '')}\n\n내용:\n{_clip(post.get('content', ''))}\n\n글 보기: {link}" + FOOTER)
    return subject, body


def reply_mail(post: dict, author_name: str, content: str, link: str, when: str = "") -> tuple[str, str]:
    subject = f"{SUBJECT_TAG} 댓글: {post.get('title', '')}"
    body = ("Hi-TESS 사용자 게시판의 글에 댓글이 달렸습니다.\n\n"
            f"글 제목: {post.get('title', '')}\n대상: {post.get('target', '')}\n"
            f"댓글 작성자: {_who(author_name)}\n시각: {when or time.strftime('%Y-%m-%d %H:%M')}\n\n"
            f"댓글:\n{_clip(content)}\n\n글 보기: {link}" + FOOTER)
    return subject, body


# ── 뒤에서 보내기 ─────────────────────────────────────────────────────────
class Mailer:
    """notify() 는 큐에 넣고 바로 돌아온다. 예외를 밖으로 내지 않는다(글 저장을 막지 않게)."""

    def __init__(self, settings: Settings | None = None, send=send_ews, log_file: Path | None = LOG_FILE, out=None):
        self.settings = settings if settings is not None else load_settings()
        self._send = send
        self._log_file = log_file
        self._out = out if out is not None else sys.stdout
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.blocked = ""                  # 로그인이 거부된 뒤에는 보내지 않는다(계정 잠김 방지)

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

    def notify(self, subject: str, body: str) -> bool:
        try:
            if not self.enabled:
                return False
            if self.blocked:
                self.log("WARNING", f"보내지 않음(로그인 거부 뒤 멈춤): {subject}")
                return False
            self._queue.put_nowait((subject, body))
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

    def _run(self) -> None:
        while True:
            subject, body = self._queue.get()
            try:
                if self.blocked:
                    self.log("WARNING", f"보내지 않음(로그인 거부 뒤 멈춤): {subject}")
                    continue
                started = time.monotonic()
                self._send(self.settings, subject, body, [self.settings.sender])
                self.log("INFO", f"보냄({time.monotonic() - started:.1f}초): {subject}")
            except MailError as exc:
                if exc.kind == "auth":
                    self.blocked = str(exc)
                    self.log("WARNING", f"{exc} — 알림을 멈춥니다. backend\\.env 의 HITESS_MAIL_PASSWORD 를 고친 뒤 "
                                        f"Server Manager 에서 Portal 을 다시 시작하세요. 못 보낸 것: {subject}")
                else:
                    self.log("WARNING", f"못 보냄({exc.kind}) {exc}: {subject}")
            except Exception as exc:      # noqa: BLE001 — 스레드가 죽지 않게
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
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    subject = f"{SUBJECT_TAG} 시험 메일 {stamp}"
    body = (f"Hi-TESS 게시판 알림의 시험 메일입니다.\n\n보낸 곳: {os.environ.get('COMPUTERNAME', '?')}\n"
            f"받는 주소: {args.to}\n시각: {stamp}\n인증 방식: {settings.auth}" + FOOTER)
    print(f"보내는 중: {settings.ews} ({settings.auth}) → {args.to}", flush=True)
    started = time.monotonic()
    try:
        send_ews(settings, subject, body, [args.to])
    except MailError as exc:
        print(f"실패({exc.kind}): {exc}", flush=True)
        return 1
    print(f"보냄({time.monotonic() - started:.1f}초). 받은 편지함에서 '{subject}' 를 확인하세요.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
