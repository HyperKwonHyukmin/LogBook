"""Hi-TESS 안내 페이지(http://hitess.hd.com, 80번) — 2026-11-30.

왜: 사내 DNS 는 IP 하나에 이름 하나만 준다(hitess.hd.com = 10.14.42.145). 포트는 이름에 담을 수 없어서
80번은 이 작은 프로그램이 받는다.
- '/' 는 Hi-TESS 메인 페이지(page.html — WorkBench 내려받기와 LogBook 열기). 첫 화면의 3D 선체는 static/hero.js 가
  three.js(static/three-0.184.0/, npm 공식 배포본을 sha512 로 대조해 넣은 사본, MIT)로 그린다. WebGL 이 없으면 정적인 그림이 남는다.
- '/logbook' 같은 짧은 주소는 portal.json 의 redirects 에 적힌 포트나 주소로 넘긴다(302). '/logbook/e/12?x=1' 처럼
  뒤에 붙은 경로와 물음표 뒤 값도 그대로 붙여 넘긴다.
- 넘기기만 하고 내용을 나르지 않는다(역방향 프록시 아님). 브라우저가 그 포트에 직접 붙으므로 접속 PC 의 IP 와
  Windows 자동 로그인(NTLM, 연결 하나에 묶인 인증)이 그대로 유지된다. 중계로 바꾸지 말 것 — netsh 포트 전달 때
  모든 사용자가 127.0.0.1 로 보여 로그인 제한기와 감사 IP 가 망가졌다(README 맨 위).
- 표준 라이브러리만 쓰고 DB 와 .env 를 읽지 않는다. LogBook API 가 멈춰도 이 페이지는 열린다.
  예외: 게시판 메일 알림(mailer.py, 2026-12-03)은 .env 의 HITESS_MAIL_* 만 읽고 pywin32 sspi 를 쓴다. 없으면 알림만 꺼진다.
- ⚠ Windows 에서 SO_REUSEADDR 를 켜지 않는다(serve.py 와 같은 이유: 남이 듣는 포트에 겹쳐 열린다).
  http.server 는 기본으로 켜므로 끈다. 80번을 이미 누가 쓰면 RETRY_SEC 마다 다시 열어 본다.

Server Manager 가 'Portal' 로 띄운다(python -m app.portal). 개발 PC 에서 보려면 python -m app.portal --port 8088.
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import board as board_mod
from . import board_api
from . import cases as cases_mod
from . import events as events_mod
from . import focus as focus_mod
from . import insights as insights_mod
from . import lb_updates
from . import manual_notes
from . import mailer as mailer_mod
from . import videos as videos_mod
from . import views

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]                       # backend/app/portal → 저장소
CONFIG_FILE = HERE / "portal.json"
PAGE_FILE = HERE / "page.html"
STATIC_DIR = HERE / "static"                       # 첫 화면 3D(hero.js)와 three.js — 사내망이라 CDN 을 못 쓴다
DIST_ASSETS = REPO_ROOT / "frontend" / "dist" / "assets"
STATIC = {                                        # 주소 → (파일, 종류)
    "/mark.png": (REPO_ROOT / "frontend" / "src" / "assets" / "hitess-mark.png", "image/png"),
    "/favicon.ico": (REPO_ROOT / "frontend" / "public" / "favicon.ico", "image/x-icon"),
    "/favicon.png": (REPO_ROOT / "frontend" / "public" / "favicon.png", "image/png"),
}
DEFAULT_PORT = 80
RETRY_SEC = 15.0
REFRESH_SEC = 60.0                                 # WorkBench 버전과 업데이트 목록을 다시 읽는 간격
DEFAULT_HOSTS = ("hitess.hd.com", "10.14.42.145")   # 넘길 때 쓰는 이름. 첫째가 기본(portal.json hosts 로 바꿈)

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
# LogBook 화면이 쓰는 글꼴 파일(빌드 결과 frontend/dist/assets)만 내준다. 그 밖의 assets 는 404
FONT_FILE_RE = re.compile(r"^(PretendardVariable\.subset\.\d+|jetbrains-mono-[a-z-]+-\d00-normal)-[A-Za-z0-9_-]+\.woff2?$")
FONT_FAMILIES = ("Pretendard Variable", "JetBrains Mono")
RESERVED = {"assets", "healthz", "static", "stats", "lab", "council", "docs", "board", "join", "download", "wbdownload",
            "lbupdates", "cases", "events", "notes"}   # notes = 업데이트 안내 직접 쓰기(계획 88, WorkBench 관리자). events = Hi-TESS 일정(계획 86, 누구나). cases = 문제 해결 사례(계획 83, 관리자만). lbupdates = LogBook 업데이트 안내 공개 페이지(2026-12-07, 이 프로그램이 직접 그린다 — lb_updates.py)
# /static/ 아래에서 내주는 이름(폴더는 한 단까지). 점으로 시작하는 이름, 역슬래시, 상위 폴더(..)는 여기서 걸러진다
STATIC_RE = re.compile(r"(?:[a-z0-9][a-z0-9._-]*/)?[a-z0-9][A-Za-z0-9._-]*\.(js|css|svg|png|webp|woff2|bin)")
STATIC_TYPES = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "svg": "image/svg+xml",
                "png": "image/png", "webp": "image/webp", "woff2": "font/woff2",
                "bin": "application/octet-stream"}   # bin = 첫 화면 실제 선체(hull-lng.bin, 2026-12-01)


# ── 설정 ──────────────────────────────────────────────────────────────
def parse_redirects(raw: dict | None, hosts: bool = False) -> dict[str, dict]:
    """portal.json 의 redirects → {이름: {"port": n, "scheme": "http"} 또는 {"url": "..."}}. 잘못된 줄은 버리고 알린다.
    hosts=True 면 legacy_hosts — 이름 자리에 호스트 이름(logbook.hd.com)이 온다."""
    out: dict[str, dict] = {}
    for name, spec in (raw or {}).items():
        key = str(name).strip().lower()
        if hosts and not HOST_RE.fullmatch(key):
            print(f"WARNING: 예전 이름 '{name}' 은 호스트 이름이 아닙니다", flush=True)
            continue
        if not hosts and (not NAME_RE.fullmatch(key) or key in RESERVED):
            print(f"WARNING: 넘기기 이름 '{name}' 은 쓸 수 없습니다(영문 소문자, 숫자, 하이픈)", flush=True)
            continue
        if not isinstance(spec, dict):
            print(f"WARNING: 넘기기 '{key}' 의 값이 객체가 아닙니다", flush=True)
            continue
        port, url = spec.get("port"), spec.get("url")
        if isinstance(port, int) and 0 < port < 65536:
            scheme = spec.get("scheme", "http")
            prefix = str(spec.get("path") or "").strip("/")
            if scheme not in ("http", "https"):
                print(f"WARNING: 넘기기 '{key}' 의 scheme 은 http 나 https 여야 합니다", flush=True)
                continue
            if not re.fullmatch(r"[A-Za-z0-9._~/-]*", prefix):
                print(f"WARNING: 넘기기 '{key}' 의 path 에 쓸 수 없는 글자가 있습니다", flush=True)
                continue
            out[key] = {"port": port, "scheme": scheme, "path": prefix}
        elif isinstance(url, str) and re.fullmatch(r"https?://[^\s\"'<>?#]+", url.strip()):   # ? 와 # 는 뒤에 붙이는 값과 섞인다
            out[key] = {"url": url.strip()}
        else:
            print(f"WARNING: 넘기기 '{key}' 에 port(숫자)나 url(http:// 또는 https://, ? 와 # 없이)이 없습니다", flush=True)
    return out


class Config:
    """portal.json 을 고친 시각이 바뀌면 다시 읽는다(창을 다시 열지 않아도 넘기기 목록이 바뀐다). 못 읽으면 직전 값."""

    def __init__(self, path: Path = CONFIG_FILE):
        self.path = path
        self._mtime: tuple[int, int] | None = None   # (고친 시각 ns, 크기)
        self._lock = threading.Lock()
        self.redirects: dict[str, dict] = {}
        self.legacy: dict[str, dict] = {}         # 예전 호스트 이름 → 통째로 넘길 곳(logbook.hd.com → 9095)
        self.hosts: tuple[str, ...] = DEFAULT_HOSTS
        self.version_url: str = ""
        self.updates_url: str = ""               # WorkBench 업데이트 안내 목록(JSON)
        self.news_url: str = ""                  # WorkBench 웹 소식지 호 목록(JSON)
        self.status: dict[str, list[tuple[str, str]]] = {}   # 서비스 이름 → [(검사 종류, 주소)]
        self.contact: dict[str, str] = {}        # 처음 쓰는 분께 안내의 문의처(빈 값이면 줄을 숨긴다)
        self.lab: dict = parse_lab(None)         # 연구실 전용(/lab): 소속, 본인 확인 주소, 협의체 주소
        self.materials: list[dict] = []          # 프로그램 안내의 관련 자료(/docs/<file>)
        self.downloads: list[dict] = []          # Download(회원만): workbench, beam, serverip
        self.members: dict = {}                  # 회원 가입 신청을 보낼 WorkBench 주소(register_url)
        self.board_cfg: dict = parse_board(None)  # 게시판: 업데이트 안내를 연결할 수 있는 사번(계획 78)
        self.wb_notes_dir: Path | None = None    # WorkBench 업데이트 안내 직접 쓰기 폴더(계획 88, 145 WorkBench UpdateWeb/manual)

    def get(self) -> "Config":
        try:
            st = self.path.stat()
            mtime = (st.st_mtime_ns, st.st_size)   # 크기도 같이 본다: 같은 시각 눈금 안에 다시 쓰면 고친 시각이 같다(2026-12-11)
        except OSError:
            return self
        with self._lock:
            if mtime != self._mtime:
                try:
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                    if (not isinstance(data, dict) or not isinstance(data.get("redirects", {}), dict)
                            or not isinstance(data.get("legacy_hosts", {}), dict)):
                        raise ValueError("맨 위와 redirects, legacy_hosts 는 객체여야 합니다")
                    hosts = data.get("hosts", list(DEFAULT_HOSTS))
                    if not isinstance(hosts, list):
                        raise ValueError("hosts 는 목록이어야 합니다")
                    hosts = tuple(h.strip().lower() for h in hosts if isinstance(h, str) and HOST_RE.fullmatch(h.strip()))
                    url = str(data.get("workbench_version_url") or "").strip()
                    news = str(data.get("workbench_updates_url") or "").strip()
                    letter = str(data.get("workbench_news_url") or "").strip()
                    status = parse_status(data.get("status"))
                    contact = data.get("contact") if isinstance(data.get("contact"), dict) else {}
                    contact = {k: str(v).strip()[:80] for k, v in contact.items() if k in CONTACT_KEYS and str(v or "").strip()}
                    redirects = parse_redirects(data.get("redirects"))
                    legacy = parse_redirects(data.get("legacy_hosts"), hosts=True)
                    # 다 읽은 뒤 한꺼번에 바꾼다(반쯤 바뀐 설정을 요청이 보지 않게)
                    self.redirects, self.legacy, self.hosts = redirects, legacy, hosts or DEFAULT_HOSTS
                    self.version_url = url if re.match(r"https?://", url) else ""
                    self.updates_url = news if re.match(r"https?://", news) else ""
                    self.news_url = letter if re.match(r"https?://", letter) else ""
                    self.status, self.contact = status, contact
                    self.lab = parse_lab(data.get("lab"))
                    self.materials = parse_materials(data.get("materials"))
                    self.downloads = parse_downloads(data.get("downloads"))
                    members = data.get("members") if isinstance(data.get("members"), dict) else {}
                    url = str(members.get("register_url") or "").strip()
                    self.members = {"register_url": url if re.fullmatch(r"https?://[^\s\"'<>]+", url) else ""}
                    self.board_cfg = parse_board(data.get("board"))
                    wb_notes = str(data.get("workbench_notes_dir") or "").strip()
                    self.wb_notes_dir = Path(wb_notes) if wb_notes else None
                except (OSError, ValueError, TypeError, AttributeError) as exc:
                    print(f"WARNING: {self.path.name} 을 읽지 못했습니다({type(exc).__name__}: {exc}). 직전 설정을 씁니다", flush=True)
                self._mtime = mtime
        return self


HOST_RE = re.compile(r"[A-Za-z0-9.-]{1,253}")


def host_name(header: str | None) -> str:
    """Host 머리에서 포트를 뗀 소문자 이름(믿을 수 없는 값 — 목록과 견줄 때만 쓴다)."""
    host = (header or "").strip().lower()
    return host.rsplit(":", 1)[0] if ":" in host and not host.startswith("[") else host


def parse_board(raw) -> dict:
    """portal.json board → {"note_linkers": (사번, …)}. 사번은 대문자로 맞춘다(Windows 계정은 소문자로 올 수 있다)."""
    board = raw if isinstance(raw, dict) else {}
    linkers = board.get("note_linkers")
    ids = tuple(str(x).strip().upper() for x in linkers if re.fullmatch(r"[A-Za-z0-9]{1,20}", str(x or "").strip())) \
        if isinstance(linkers, list) else ()
    return {"note_linkers": ids}


STATUS_KINDS = ("ready", "health", "maintenance")
CONTACT_KEYS = ("name", "team", "email", "phone")


def parse_status(raw) -> dict[str, list[tuple[str, str]]]:
    """portal.json status → {"workbench": [("ready", url), ("maintenance", url)], "logbook": [("health", url)]}."""
    out: dict[str, list[tuple[str, str]]] = {}
    for name, checks in (raw if isinstance(raw, dict) else {}).items():
        if not isinstance(checks, dict):
            continue
        rows = [(kind, str(url).strip()) for kind, url in checks.items()
                if kind in STATUS_KINDS and re.match(r"https?://", str(url or "").strip())]
        if rows:
            out[str(name)] = rows
    return out


def request_host(header: str | None, allowed: tuple[str, ...] = DEFAULT_HOSTS) -> str:
    """Host 머리에서 포트를 뗀 이름. 허용 목록(hitess.hd.com, 145 IP)에 없으면 목록의 첫째 —
    남이 Host 를 바꿔 보내도 넘길 곳이 바깥 주소가 되지 않게(Codex 검토)."""
    host = host_name(header)
    return host if host in allowed else allowed[0]


def target_url(spec: dict, host: str, rest: str, query: str) -> str:
    """넘길 주소. rest = 이름 뒤 경로('e/12', 앞 / 없음), query = '?' 뒤 값."""
    if "port" in spec:
        scheme, port = spec["scheme"], spec["port"]
        default = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
        url = f"{scheme}://{host}/" if default else f"{scheme}://{host}:{port}/"
        url += "/".join(part for part in (spec.get("path", ""), rest) if part)
    else:
        url = spec["url"]
        if rest:
            url = url.rstrip("/") + "/" + rest
    return url + ("?" + query if query else "")


# ── 글꼴 ──────────────────────────────────────────────────────────────
def font_css(assets: Path = DIST_ASSETS) -> str:
    """LogBook 빌드 CSS 에서 Pretendard 와 JetBrains Mono 의 @font-face 만 뽑는다(사내망이라 글꼴 CDN 을 못 쓴다).
    빌드가 없으면 빈 값 — 페이지는 맑은 고딕으로 보인다."""
    blocks: list[str] = []
    try:
        css_files = sorted(assets.glob("*.css"))   # 80 부터 입구가 둘(index, lab-ops)이라 공통 CSS 이름이 바뀔 수 있다
    except OSError:
        return ""
    for css in css_files:
        try:
            text = css.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for block in re.findall(r"@font-face\{[^}]*\}", text):
            if any(f"font-family:{fam}" in block or f'font-family:"{fam}"' in block for fam in FONT_FAMILIES):
                blocks.append(block)
    return "\n".join(dict.fromkeys(blocks))


# ── HTTP ──────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    server_version = "HiTESS-Portal"
    timeout = 60          # 읽기와 쓰기가 60초 멈추면 연결을 끊는다(느린 연결이 스레드를 붙잡지 않게, Codex 검토)
    sys_version = ""
    config: Config
    page: Page
    board: "board_mod.Board"
    events: "events_mod.Events"                     # Hi-TESS 일정(계획 86)
    mailer: "mailer_mod.Mailer | None" = None      # 게시판 알림(없으면 보내지 않음)
    stats: Stats | None = None
    assets: Path = DIST_ASSETS
    static_dir: Path = STATIC_DIR
    cases_dir: Path = cases_mod.CASES_DIR           # 문제 해결 사례 내용(git 밖, 계획 83)
    notes_dir: Path = manual_notes.NOTES_DIR        # 직접 쓴 LogBook 업데이트 안내와 기록(git 밖, 계획 88)

    def do_GET(self):
        self._handle(send_body=True)

    def do_HEAD(self):
        self._handle(send_body=False)

    def _handle(self, send_body: bool):
        path, _, query = self.path.partition("?")
        path = path.split("#", 1)[0] or "/"
        # 예전 이름(logbook.hd.com)으로 온 요청은 무엇이든 LogBook 으로 넘긴다. 2026-11-30 사고: 80번을 이 프로그램이
        # 받으면서 즐겨찾기, 공유한 주소(/e/12, /update-notes/…), WorkBench 자동 로그인(/sso)이 모두 404 가 됐다
        host = host_name(self.headers.get("Host"))
        legacy = self.config.get().legacy.get(host)
        if legacy is not None and path != "/healthz":
            # /lbupdates 는 LogBook 앱이 접속한 이름 그대로 80번으로 보낸다(updateNotes.js noteUrl). 예전 이름이면 9095 가 아니라
            # 기본 이름(hosts[0])의 같은 안내로 보낸다 — 이 이름으로 그리면 로고, 게시판 링크, 링크 복사가 모두 9095 로 샌다
            if path == "/lbupdates" or path.startswith("/lbupdates/"):
                return self._redirect(f"http://{self.config.get().hosts[0]}{path}" + (f"?{query}" if query else ""))
            self._count(legacy=True)
            return self._redirect(target_url(legacy, host, path.lstrip("/"), query))
        if path in ("/", "/index.html"):
            if send_body:
                self._count(page=True)
            body = self.page.render(self.config.get(), self._nav_user(), events=self._home_events())
            return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-cache")
        if path.startswith("/docs/"):
            return self._doc(path[len("/docs/"):], send_body)
        if path in ("/lab", "/lab/", "/lab/council", "/lab/ops", "/lab/ops/", "/lab/strategy", "/lab/strategy/view", "/lab/logout", "/council",
                    "/lab/videos", "/lab/focus") or re.fullmatch(r"/lab/videos/file/[0-9a-f]{12}", path) or focus_mod.TASK_PATH.fullmatch(path):   # 영상(계획 87), 중점 과제(계획 90)
            return self._lab(path.rstrip("/") or "/lab", query, send_body)
        if path in ("/api/board/posts", "/api/board/notes") or re.fullmatch(r"/api/board/posts/\d+", path):   # 답변 초안 API(계획 85, 토큰)
            return self._board_api_get(path, query, send_body)
        if path == "/board/members":              # 답변 참조 고르기(관리자만, 2026-12-09)
            return self._board_members(query, send_body)
        if re.fullmatch(r"/board/files/\d+", path):
            return self._board_file(int(path.rsplit("/", 1)[1]), query, send_body)
        if path in ("/board", "/board/", "/board/new") or re.fullmatch(r"/board/\d+(/edit|/reply/\d+/edit)?", path):
            return self._board_get(path.rstrip("/") or "/board", query, send_body)
        if path == "/join":
            return self._join(query, send_body)
        if path.startswith("/download/"):
            return self._download(path, query, send_body)
        if path == "/wbdownload":                  # 먼저 알린 짧은 주소 → /download/workbench 와 같은 길
            return self._redirect("/download/workbench")
        if path == "/lbupdates" or path.startswith("/lbupdates/"):
            return self._lb_updates(path[len("/lbupdates"):].strip("/"), send_body)
        if path == "/notes" or path.startswith("/notes/"):       # 업데이트 안내 직접 쓰기(계획 88, WorkBench 관리자)
            return self._notes_get(path.rstrip("/") or "/notes", query, send_body)
        if path == "/events" or path.startswith("/events/"):     # Hi-TESS 일정(계획 86): 보기와 자료 받기는 누구나
            return self._events_get(path.rstrip("/") or "/events", query, send_body)
        if path == "/cases" or path.startswith("/cases/"):
            return self._cases(path[len("/cases"):].strip("/"), query, send_body)
        if path == "/insights":                     # 계획 84 — Hi-TESS 사용 통계(WorkBench 관리자만)
            return self._insights(query, send_body)
        if path == "/stats":
            body = self._stats_body(query)
            return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-store")
        if path == "/healthz":
            return self._send(HTTPStatus.OK, b"ok", "text/plain; charset=utf-8", send_body, "no-store")
        if path in STATIC:
            return self._send_file(*STATIC[path], send_body=send_body, cache="public, max-age=86400")
        if path.startswith("/assets/"):
            name = path[len("/assets/"):]
            if FONT_FILE_RE.match(name):
                kind = "font/woff2" if name.endswith(".woff2") else "font/woff"
                return self._send_file(self.assets / name, kind, send_body=send_body,
                                       cache="public, max-age=31536000, immutable")
            return self._not_found(send_body)

        if path.startswith("/static/"):
            name = path[len("/static/"):]
            match = STATIC_RE.fullmatch(name)
            if match is None or ".." in name:
                return self._not_found(send_body)
            # 주소에 판 표시(?v=…)가 붙었거나 판 번호가 든 폴더(three-0.184.0/)면 오래 캐시, 아니면 매번 확인
            pinned = query.startswith("v=") or "/" in name
            return self._send_file(self.static_dir / name, STATIC_TYPES[match.group(1)], send_body=send_body,
                                   cache="public, max-age=31536000, immutable" if pinned else "no-cache")

        name, _, rest = path.lstrip("/").partition("/")
        spec = self.config.get().redirects.get(name.lower())
        if spec is None:
            return self._not_found(send_body)
        self._count(go=name.lower())
        self._redirect(target_url(spec, request_host(self.headers.get("Host"), self.config.hosts), rest, query))

    # ── Hi-TESS 일정(계획 86): 보기와 자료 받기는 누구나, 등록과 고치기는 관리자(is_admin)만 ──────────
    def _home_events(self):
        """메인 페이지 일정 구역의 목록. 못 읽으면 None(메인 페이지는 그래도 열린다)."""
        try:
            return self.events.split(events_mod.today())
        except Exception as exc:  # noqa: BLE001 — 일정 때문에 메인 페이지가 깨지면 안 된다
            print(f"WARNING: 일정을 읽지 못했습니다({type(exc).__name__}: {exc})", flush=True)
            return None

    def _event_admin(self, path: str, query: str, send_body: bool):
        """관리자만 지나간다 → 사용자 또는 None(이미 응답을 보냄). 확인 전이면 Windows 계정 확인으로 보낸다."""
        user = self._identify(path, query, send_body)
        if user is None:
            return None
        if not user.get("is_admin"):
            self._page(HTTPStatus.FORBIDDEN, views.message("일정", "일정은 관리자만 등록하고 고칠 수 있습니다.", user, self.page.font), send_body)
            return None
        return user

    def _events_get(self, path: str, query: str, send_body: bool):
        """/events(목록), /events/<번호>(일정 하나), /events/files/<번호>(자료), /events/new, /events/<번호>/edit(관리자)."""
        from urllib.parse import parse_qs

        params = parse_qs(query)
        rest = path[len("/events"):].strip("/")
        font = self.page.font
        on = events_mod.today()
        m = re.fullmatch(r"files/(\d+)", rest)
        if m:
            return self._event_file(int(m.group(1)), (params.get("download") or [""])[0] == "1", send_body)
        if rest == "new" or re.fullmatch(r"\d+/edit", rest):
            user = self._event_admin(path, query, send_body)
            if user is None:
                return None
            if rest == "new":
                return self._page(HTTPStatus.OK, events_mod.form_page(user, font), send_body)
            ev = self.events.get(int(rest.split("/")[0]))
            if ev is None:
                return self._page(HTTPStatus.NOT_FOUND, views.message("일정", "없거나 지운 일정입니다.", user, font), send_body)
            return self._page(HTTPStatus.OK, events_mod.form_page(user, font, ev, event_id=ev["id"]), send_body)
        user = self._nav_user()
        note = events_mod.DONE_NOTES.get((params.get("done") or [""])[0], "")
        if not rest:
            if send_body:
                self._count(go="events")
            kind = (params.get("kind") or [""])[0]
            kind = kind if kind in events_mod.KINDS else ""
            upcoming, past = self.events.split(on, kind)
            return self._page(HTTPStatus.OK, events_mod.list_page(upcoming, past, user, font, kind, on, note), send_body)
        if rest.isdigit() and len(rest) < 10:
            ev = self.events.get(int(rest))
            if ev is None:
                return self._page(HTTPStatus.NOT_FOUND, views.message("일정", "없거나 지운 일정입니다.", user, font), send_body)
            return self._page(HTTPStatus.OK, events_mod.detail_page(ev, self.events.files(ev["id"]), user, font, on, note), send_body)
        return self._not_found(send_body)

    def _event_file(self, file_id: int, download: bool, send_body: bool):
        """일정 자료(누구나). PDF, 그림, 영상, 글은 바로 열고(inline) 나머지는 받기. HTML 은 /docs 와 같은 sandbox 로
        이 사이트와 다른 출처처럼 돌린다(쿠키, 다른 화면에 손대지 못하게). 영상 건너뛰기는 _send_media 의 Range."""
        item = self.events.file(file_id)
        if item is None:
            return self._not_found(send_body)
        mime, _, view = events_mod.FILE_KINDS[item["ext"]]
        if item["ext"] in events_mod.NO_DOWNLOAD_EXTS:   # HTML 은 보기만: 받기 요청도 sandbox 보기로(사용자 결정 2026-12-10)
            download = False
        attach = download or not view
        headers = {"Content-Disposition": events_mod.disposition(item["name"], attach)}
        if item["ext"] in ("html", "htm") and not attach:   # allow-downloads 를 빼서 페이지 스스로 내려받게 하는 길도 막는다
            headers["Content-Security-Policy"] = "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox"
        return self._send_media(item["path"], mime if not attach else "application/octet-stream", send_body,
                                headers=headers, cache="no-cache")

    def _events_post(self, path: str, form: dict):
        user = self._event_admin(path, "", True)
        if user is None:
            return None
        by = str(user.get("employee_id") or "")
        font = self.page.font
        if path == "/events/new":
            values, error = events_mod.validate(form)
            files, problem = events_mod.check_files(form.get("_images") or [])
            if error or problem:
                return self._page(HTTPStatus.BAD_REQUEST, events_mod.form_page(user, font, values, error or problem), True)
            event_id = self.events.create(values, by, files)
            return self._redirect(f"/events/{event_id}?done=new")
        m = re.fullmatch(r"/events/(\d+)/(edit|delete|files|files/(\d+)/delete)", path)
        ev = self.events.get(int(m.group(1))) if m else None
        if m is None or ev is None:
            return self._page(HTTPStatus.NOT_FOUND, views.message("일정", "없거나 지운 일정입니다.", user, font), True)
        action, event_id = m.group(2), ev["id"]
        if action == "edit":
            values, error = events_mod.validate(form)
            if error:
                return self._page(HTTPStatus.BAD_REQUEST, events_mod.form_page(user, font, values, error, event_id=event_id), True)
            self.events.update(event_id, values, by)
            return self._redirect(f"/events/{event_id}?done=edited")
        if action == "delete":
            self.events.delete(event_id, by)
            return self._redirect("/events?done=deleted")
        if action == "files":
            files, problem = events_mod.check_files(form.get("_images") or [])
            if problem or not files:
                return self._page(HTTPStatus.BAD_REQUEST, events_mod.detail_page(
                    ev, self.events.files(event_id), user, font, error=problem or "올릴 파일을 골라 주세요."), True)
            self.events.add_files(event_id, files, by)
            return self._redirect(f"/events/{event_id}?done=uploaded")
        self.events.remove_file(event_id, int(m.group(3)), by)
        return self._redirect(f"/events/{event_id}?done=removed")

    def _lb_updates(self, rest: str, send_body: bool):
        """LogBook 업데이트 안내 공개 페이지(로그인 없음). rest = '' | '<안내 id>' | 'img/<그림>'."""
        if rest.startswith("img/"):
            found = lb_updates.image_file(rest[len("img/"):])
            if found is None:
                return self._not_found(send_body)
            return self._send_file(found[0], found[1], send_body=send_body, cache="public, max-age=3600")
        if rest and not lb_updates.NOTE_ID.fullmatch(rest):
            return self._not_found(send_body)
        if send_body:
            self._count(go="lbupdates")
        body, _ = lb_updates.render(lb_updates.load_notes(), rest, self.page.font, user=self._nav_user())
        return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-cache")

    # ── 업데이트 안내 직접 쓰기(계획 88): WorkBench 관리자만. 글은 git 밖 폴더, 안내 페이지가 git 글과 합쳐 보인다 ──
    def _notes_folder(self, app: str) -> Path | None:
        return self.notes_dir if app == "lb" else self.config.get().wb_notes_dir

    def _notes_admin(self, path: str, query: str, send_body: bool):
        user = self._identify(path, query, send_body)
        if user is None:
            return None
        if not manual_notes.can_write(user):
            self._page(HTTPStatus.FORBIDDEN, views.message("업데이트 안내 쓰기", "업데이트 안내는 WorkBench 관리자만 쓰고 고칠 수 있습니다.",
                                                           user, self.page.font), send_body)
            return None
        return user

    def _notes_list(self, user: dict, note: str = "", status=HTTPStatus.OK, send_body: bool = True):
        mine = {app: manual_notes.load(self._notes_folder(app)) for app in manual_notes.APPS}
        problems = {app: manual_notes.writable(app, self._notes_folder(app)) for app in manual_notes.APPS}
        return self._page(status, manual_notes.list_page(user, self.page.font, mine, problems,
                                                         manual_notes.last_edits(self.notes_dir), note), send_body)

    def _notes_get(self, path: str, query: str, send_body: bool):
        """/notes(목록), /notes/new/<wb|lb>, /notes/<wb|lb>/<id>/edit, /notes/img/<wb|lb>/<그림>(누구나, 고치기 화면의 미리 보기)."""
        from urllib.parse import parse_qs

        m = re.fullmatch(r"/notes/img/(wb|lb)/([^/]+)", path)
        if m:
            found = manual_notes.image_path(self._notes_folder(m.group(1)), m.group(2))
            if found is None:
                return self._not_found(send_body)
            return self._send_file(found[0], found[1], send_body=send_body, cache="no-cache")
        user = self._notes_admin(path, query, send_body)
        if user is None:
            return None
        font = self.page.font
        if path == "/notes":
            done = (parse_qs(query).get("done") or [""])[0]
            return self._notes_list(user, manual_notes.DONE_NOTES.get(done, ""), send_body=send_body)
        m = re.fullmatch(r"/notes/new/(wb|lb)", path) or re.fullmatch(r"/notes/(wb|lb)/([0-9a-z][0-9a-z-]{0,63})/edit", path)
        if m is None:
            return self._not_found(send_body)
        app = m.group(1)
        folder = self._notes_folder(app)
        problem = manual_notes.writable(app, folder)
        if problem:
            return self._notes_list(user, status=HTTPStatus.SERVICE_UNAVAILABLE, send_body=send_body)
        wb = manual_notes.wb_git(folder) if app == "wb" else None
        if m.re.pattern.startswith("/notes/new"):
            return self._page(HTTPStatus.OK, manual_notes.form_page(app, user, font, wb=wb), send_body)
        item = manual_notes.get(folder, m.group(2))
        if item is None:
            return self._page(HTTPStatus.NOT_FOUND, views.message("업데이트 안내 쓰기", "직접 쓴 안내 중에 없는 안내입니다. "
                                                                 "git 으로 올린 안내는 여기서 고칠 수 없습니다.", user, font), send_body)
        values = manual_notes.to_form(item, (wb or {}).get("tags"))
        return self._page(HTTPStatus.OK, manual_notes.form_page(app, user, font, values, note_id=item["id"], wb=wb), send_body)

    def _notes_post(self, path: str, form: dict, files: dict):
        user = self._notes_admin(path, "", True)
        if user is None:
            return None
        font = self.page.font
        m = (re.fullmatch(r"/notes/new/(wb|lb)", path)
             or re.fullmatch(r"/notes/(wb|lb)/([0-9a-z][0-9a-z-]{0,63})/(edit|delete)", path))
        if m is None:
            return self._not_found(True)
        app = m.group(1)
        folder = self._notes_folder(app)
        if manual_notes.writable(app, folder) or folder is None:
            return self._notes_list(user, status=HTTPStatus.SERVICE_UNAVAILABLE)
        action = "new" if m.lastindex == 1 else m.group(3)
        old = None
        if action != "new":
            old = manual_notes.get(folder, m.group(2))
            if old is None:
                return self._page(HTTPStatus.NOT_FOUND, views.message("업데이트 안내 쓰기", "없거나 지운 안내입니다.", user, font), True)
        if action == "delete":
            try:
                gone = manual_notes.delete(folder, m.group(2), str(form.get("rev") or ""))
            except (manual_notes.NoteError, OSError) as exc:
                msg = str(exc) if isinstance(exc, manual_notes.NoteError) else f"지우지 못했습니다({type(exc).__name__})."
                return self._page(HTTPStatus.CONFLICT, views.message("업데이트 안내 쓰기", msg, user, font), True)
            if gone:
                manual_notes.log("delete", app, gone, user, self.notes_dir)
            return self._redirect("/notes?done=delete")
        wb = manual_notes.wb_git(folder) if app == "wb" else None
        try:
            item = manual_notes.build(app, form, files, old, (wb or {}).get("tags"))
            saved = manual_notes.save(app, folder, item, manual_notes.git_ids(app, folder), str(form.get("rev") or ""))
        except (manual_notes.NoteError, OSError) as exc:
            msg = str(exc) if isinstance(exc, manual_notes.NoteError) else f"저장하지 못했습니다({type(exc).__name__}). 잠시 뒤 다시 해 주세요."
            if any(data for _, data in files.values()):
                msg += " 고른 그림은 다시 골라 주세요."
            body = manual_notes.form_page(app, user, font, form, msg, note_id=old["id"] if old else "", wb=wb)
            return self._page(HTTPStatus.BAD_REQUEST, body, True)
        manual_notes.log(action, app, saved, user, self.notes_dir)
        return self._redirect(f"/notes?done={action}")

    def _cases(self, rest: str, query: str, send_body: bool):
        """문제 해결 사례(계획 83). rest = '' | '<사례 id>' | 'files/<사례 id>/<파일>'. 지금은 관리자만(2026-12-08 사용자 결정 —
        넓힐 때는 아래 is_admin 한 줄을 바꾼다). 그림과 영상도 같은 관문을 지난다(주소를 알아도 못 받게)."""
        is_file = rest.startswith("files/")
        user = self._identify("/cases" if is_file or not rest else f"/cases/{rest}", query, send_body)
        if user is None:
            return None
        if not user.get("is_admin"):
            return self._page(HTTPStatus.FORBIDDEN, views.message("문제 해결 사례", "지금은 관리자만 볼 수 있습니다.", user, self.page.font), send_body)
        if is_file:
            found = cases_mod.case_file(rest[len("files/"):], self.cases_dir)
            if found is None:
                return self._not_found(send_body)
            return self._send_media(found[0], found[1], send_body)
        if rest and not cases_mod.CASE_ID.fullmatch(rest):
            return self._not_found(send_body)
        if send_body:
            self._count(go="cases")
        body, _ = cases_mod.render(cases_mod.load_cases(self.cases_dir), rest, self.page.font, user)
        return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-store")

    def _insights(self, query: str, send_body: bool):
        """Hi-TESS 사용 통계(계획 84 3단계). WorkBench 관리자만(협의체와 같은 기준, 2026-12-08 사용자 결정).
        숫자는 WorkBench 와 LogBook 이 145 안에서만 내주는 합계 주소에서 받는다(insights.collect)."""
        from urllib.parse import parse_qs

        user = self._identify("/insights", query, send_body)
        if user is None:
            return None
        if not bool(user.get("wb_admin", user.get("is_admin"))):
            return self._page(HTTPStatus.FORBIDDEN, views.message("사용 통계", "WorkBench 관리자만 볼 수 있습니다.", user, self.page.font), send_body)
        raw = (parse_qs(query).get("days") or [""])[0]
        days = int(raw) if raw.isdigit() and int(raw) in insights_mod.PERIODS else 30
        data = insights_mod.collect(days) if send_body else {}
        portal = stats_model(self.stats, 30) if self.stats is not None else None
        body = insights_mod.render(data, days, self.page.font, user, portal)
        return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-store")

    def _send_media(self, path: Path, kind: str, send_body: bool, headers: dict | None = None, cache: str = "no-store"):
        """그림과 영상. 영상은 구간 요청(Range)을 받아야 브라우저에서 중간으로 건너뛸 수 있다.
        파일은 읽은 바이트 길이로 보낸다(DRM 이 크기를 바꿔 놓아도 어긋나지 않게, _send 와 같은 규칙).
        STREAM_MIN 보다 큰 파일(일정 자료는 100MB 까지, 로그인 없이 받음)은 통째로 읽지 않고 _send_video 로 구간만 보낸다(Codex 검토 2026-12-10)."""
        try:
            if path.stat().st_size > STREAM_MIN:
                return self._send_video(path, send_body, kind, headers, cache)
            data = path.read_bytes()
        except OSError:
            return self._not_found(send_body)
        size, start, end, status = len(data), 0, len(data) - 1, HTTPStatus.OK
        # HEAD 는 Range 를 무시한다(RFC 9110). 숫자는 15자리까지만 받는다(아주 긴 숫자는 int() 가 예외를 낸다, Codex 검토)
        m = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", (self.headers.get("Range") or "").strip()) if send_body else None
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:                                        # bytes=-N = 끝의 N 바이트
                start = max(0, size - int(m.group(2)))
            if start >= size or start > end:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            status = HTTPStatus.PARTIAL_CONTENT
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        # 사례는 브라우저에 남기지 않는다: 남으면 로그아웃이나 권한이 바뀐 뒤에도 관문을 거치지 않고 보인다(Codex 검토)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():      # 일정 자료: 받기 이름(Content-Disposition), HTML 의 sandbox
            self.send_header(key, value)
        self.end_headers()
        if send_body:
            try:
                self.wfile.write(memoryview(data)[start:end + 1])
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass                                     # 영상을 넘기면 브라우저가 앞 요청을 끊는다(정상)
        return None

    def _send_video(self, path: Path, send_body: bool, kind: str = "video/mp4", headers: dict | None = None, cache: str = "no-store"):
        """연구실 영상(계획 87)과 큰 파일. 수십 MB 라 _send_media 처럼 통째로 읽지 않고, 요청한 구간만 읽어 조금씩 보낸다."""
        try:
            f = path.open("rb")
        except OSError:
            return self._not_found(send_body)
        with f:
            size = f.seek(0, 2)                            # 파일 끝 위치 = 크기(실제로 읽을 수 있는 길이)
            rng = videos_mod.byte_range(self.headers.get("Range") if send_body else None, size)   # HEAD 는 Range 를 무시한다
            if rng is None:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            start, end, partial = rng
            self.send_response(HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(max(0, end - start + 1)))
            self.send_header("Accept-Ranges", "bytes")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", cache)            # 영상은 no-store: 관문을 거치지 않고 브라우저에 남지 않게(사례 영상과 같은 규칙)
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if not send_body:
                return None
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(videos_mod.CHUNK, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass                                     # 영상을 넘기면 브라우저가 앞 요청을 끊는다(정상)
        return None

    def _doc(self, name: str, send_body: bool):
        """관련 자료 한 건. portal.json materials 에 적힌 파일만 내준다(폴더에 있다고 다 내주지 않는다)."""
        item = next((m for m in self.config.get().materials if m["file"] == name), None)
        if item is None:
            return self._not_found(send_body)
        try:
            body = (self.page.docs_dir / name).read_bytes()
        except OSError:
            return self._not_found(send_body)
        if send_body:
            self._count(go="docs")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", DOC_TYPES[item["kind"]])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        if item["kind"] == "html":
            # 발표 HTML 은 이 페이지와 다른 출처처럼 돌게 한다(쿠키, 다른 화면에 손대지 못하게). 스크립트와 창 열기는 허용
            self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-downloads")
        self.end_headers()
        if send_body:
            self.wfile.write(body)
        return None

    # ── 회원 관문: 연구실 전용, 사용자 게시판, Download, 회원 가입이 함께 쓴다 ──────────────
    def _identify(self, path: str, query: str, send_body: bool, *, allow_new: bool = False):
        """→ 사용자(dict) 또는 None(이미 응답을 보냄). 누가 왔는지는 LogBook 의 Windows 계정 확인(쿠키)으로만 안다.
        쿠키가 없거나 무효면 확인하러 보내고, 미가입이면 회원 가입으로, 승인 대기면 안내로 끝낸다."""
        from urllib.parse import parse_qs

        cfg = self.config.get()
        lab = cfg.lab
        params = parse_qs(query)
        tried = "login" in params
        token = read_cookie(self.headers.get("Cookie"), LAB_COOKIE)
        host = request_host(self.headers.get("Host"), cfg.hosts)
        login_url = target_url(lab["login"], host, "", "next=" + path) if lab["login"] else ""
        if not lab["whoami_url"] or not login_url:
            self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("확인할 수 없음", "회원 확인이 아직 설정되지 않았습니다.", font=self.page.font), send_body)
            return None
        state, user = fetch_identity(lab["whoami_url"], token) if token else ("invalid", None)
        if state == "down":
            self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message(
                "확인할 수 없음", "LogBook 서버에 연결할 수 없어 회원 여부를 확인하지 못했습니다. 잠시 뒤 다시 열어 주세요.", font=self.page.font), send_body)
            return None
        if state == "invalid":
            if tried:                                # 한 번 확인하러 갔다가 돌아왔는데도 없다 → 되풀이하지 않는다
                reason = (params.get("login") or [""])[0]
                self._page(HTTPStatus.UNAUTHORIZED, views.message("본인 확인", LAB_REASONS.get(
                    reason, "Windows 계정으로 본인을 확인하지 못했습니다. 사내 PC 에서 다시 열어 주세요."), font=self.page.font), send_body)
                return None
            self._redirect(login_url)
            return None
        assert user is not None
        kind = str(user.get("state") or "member")
        if kind == "new" and not allow_new:
            self._redirect("/join")
            return None
        if kind == "pending":
            self._page(HTTPStatus.FORBIDDEN, views.message(
                "승인 대기", "가입 신청이 접수되어 관리자 승인을 기다리고 있습니다. 승인되면 바로 쓸 수 있습니다.", user, self.page.font), send_body)
            return None
        return self._with_lab(user)

    def _with_lab(self, user: dict | None) -> dict | None:
        """사이트 메뉴가 '연구실 전용' 열쇠를 보일지 알도록 소속을 표시한다(views.site_nav, 2026-12-08)."""
        if not user:
            return user
        return {**user, "lab_member": lab_allowed(user, self.config.get().lab["departments"])}

    def _nav_user(self) -> dict | None:
        """누구나 여는 화면(메인 페이지, 업데이트 안내)의 메뉴용. 쿠키가 있을 때만 묻고, LogBook 이 느려도 화면이
        늦지 않게 짧게 기다리며 30초 동안 기억한다. 확인하러 보내지 않는다."""
        token = read_cookie(self.headers.get("Cookie"), LAB_COOKIE)
        url = self.config.get().lab["whoami_url"]
        if not token or not url:
            return None
        cache = getattr(self.server, "nav_cache", None)
        now = time.monotonic()
        if cache is not None:
            hit = cache.get(token)
            if hit and now - hit[0] < NAV_CACHE_SEC:
                return hit[1]
        state, user = fetch_identity(url, token, timeout=NAV_TIMEOUT)
        user = user if state == "ok" and user and str(user.get("state") or "member") == "member" else None
        user = self._with_lab(user)
        if cache is not None:
            if len(cache) > 500:
                cache.clear()
            cache[token] = (now, user)
        return user

    def _page(self, status, body: bytes, send_body: bool):
        self._send(status, body, "text/html; charset=utf-8", send_body, "no-store")

    def _lab(self, path: str, query: str, send_body: bool):
        """연구실 전용. 소속(구조시스템연구실)은 /lab 에서, 관리자 등급은 /lab/council 에서 확인한다."""
        if path == "/council":                      # 먼저 알린 짧은 주소
            return self._redirect("/lab/council")
        if path == "/lab/logout":
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/lab")
            self.send_header("Set-Cookie", f"{LAB_COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        lab = self.config.get().lab
        if not lab["departments"]:
            return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("연구실 전용", "연구실 전용 공간이 아직 설정되지 않았습니다.", font=self.page.font), send_body)
        # 지도 본문(/view)은 틀 화면 안에서만 불린다 — 확인하러 보낼 때는 틀 화면으로 돌아오게
        back = {"/lab/strategy/view": "/lab/strategy"}.get(path) or ("/lab/videos" if path.startswith("/lab/videos/") else path)
        user = self._identify(back, query, send_body)
        if user is None:
            return None
        if not lab_allowed(user, lab["departments"]):
            return self._page(HTTPStatus.FORBIDDEN, views.message("연구실 전용", "구조시스템연구실만 접근 가능합니다.", user, self.page.font), send_body)
        # 협의체 화면(9091 /council/)은 WorkBench 관리자만 연다. 입구도 같은 기준(2026-12-07) — LogBook LV3 와 어긋나면
        # 입구는 통과하고 화면에서 거절되거나 그 반대였다. 옛 whoami(wb_admin 없음)면 예전처럼 is_admin
        admin = bool(user.get("wb_admin", user.get("is_admin")))
        if path == "/lab/ops":                      # 80 — 연구실 운영(연구실 전원). 9095 화면도 쿠키와 소속을 다시 확인한다
            if not lab["ops"]:
                return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("연구실 전용", "연구실 운영 화면 주소가 설정되지 않았습니다.", user, self.page.font), send_body)
            self._count(go="labops")
            return self._redirect(target_url(lab["ops"], request_host(self.headers.get("Host"), self.config.get().hosts), "", ""))
        if path in ("/lab/strategy", "/lab/strategy/view"):   # 전략 지도(연구실 전원). 파일은 git 밖: LogBook 이 공개 저장소라 내용을 넣지 않는다
            try:
                body = Path(lab["strategy_file"]).read_bytes() if lab["strategy_file"] else STRATEGY_FILE.read_bytes()
            except OSError:
                return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("연구실 전용", "전략 지도 파일이 아직 서버에 없습니다.", user, self.page.font), send_body)
            if path == "/lab/strategy":             # 사이트 메뉴 아래에 지도를 끼운 화면(2026-12-08). 지도 자체는 /view 가 내준다
                if send_body:
                    self._count(go="strategy")
                return self._page(HTTPStatus.OK, views.frame_page("Hi-TESS 전략 지도", "/lab/strategy/view", user, self.page.font, "/lab/strategy"), send_body)
            body = body.replace(b"{{FONT_CSS}}", self.page.font.encode("utf-8"))    # 글꼴은 메인 페이지가 /assets/ 에서 내준다
            # 사이트 메뉴 아래에 끼워 보이므로 지도 머리말의 Hi-TESS 로고는 숨긴다(로고가 두 번 보이지 않게, 2026-12-08).
            # 지도 저장소(hitess-strategy-map)의 .bar .logo 구조에 기댄다 — 바뀌면 로고가 다시 보일 뿐 깨지지는 않는다
            body = body.replace(b"</head>", FRAMED_STRATEGY_CSS + b"</head>", 1)
            return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-store")
        if path == "/lab/videos" or path.startswith("/lab/videos/"):   # 87 — Hi-TESS 영상(연구실 전원). 원본은 WorkBench Videos/
            folder = Path(lab["videos_dir"]) if lab["videos_dir"] else None
            if path != "/lab/videos":
                found = videos_mod.find(folder, path.rsplit("/", 1)[1])
                return self._send_video(found, send_body) if found else self._not_found(send_body)
            from urllib.parse import parse_qs
            if send_body:
                self._count(go="videos")
            current = (parse_qs(query).get("v") or [""])[0]
            return self._page(HTTPStatus.OK, videos_mod.render(videos_mod.load(folder), current, self.page.font, user), send_body)
        if path == "/lab/focus" or path.startswith("/lab/focus/"):   # 90 — 중점 과제 경과(연구실 전원). Atlas 가 발행한 git 밖 파일을 읽기만 한다
            try:
                data = focus_mod.load(focus_path(lab))
            except focus_mod.Broken:                # 파일은 있는데 못 읽음: '아직 없음'이나 404 로 보이지 않게 장애로 알린다
                return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("중점 과제 경과", focus_mod.BROKEN, user, self.page.font), send_body)
            current = path[len("/lab/focus/"):]     # 과제 하나는 /lab/focus/<id>(확인하러 갔다가 그 과제로 돌아온다)
            if current and focus_mod.find(data, current) is None:
                return self._not_found(send_body)
            if send_body:
                self._count(go="focus")
            return self._page(HTTPStatus.OK, focus_mod.render(data, current, self.page.font, user), send_body)
        if path == "/lab/council":
            if not admin:
                return self._page(HTTPStatus.FORBIDDEN, views.message(
                    "연구실 전용", "구조해석 자동화 협의체 과제 관리는 WorkBench 관리자만 들어갈 수 있습니다.", user, self.page.font), send_body)
            if not lab["council_url"]:
                return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("연구실 전용", "협의체 화면 주소가 설정되지 않았습니다.", user, self.page.font), send_body)
            self._count(go="council")
            return self._redirect(lab["council_url"])
        if send_body:
            self._count(go="lab")
        try:                                        # 전략 지도 갱신일(파일 시각). 없으면 화면이 '아직 서버에 없음'으로 알린다
            mtime = (Path(lab["strategy_file"]) if lab["strategy_file"] else STRATEGY_FILE).stat().st_mtime
            strategy_date = time.strftime("%Y-%m-%d", time.localtime(mtime))
        except OSError:
            strategy_date = ""
        videos = videos_mod.summary(videos_mod.load(Path(lab["videos_dir"])) if lab["videos_dir"] else None)
        try:
            focus_date = focus_mod.published_date(focus_mod.load(focus_path(lab)))
        except focus_mod.Broken:                    # 첫 화면은 그대로 열고 행의 상태 칸에만 알린다
            focus_date = None
        return self._page(HTTPStatus.OK, views.lab_page(user, self.page.font, council=admin, strategy_date=strategy_date, focus_date=focus_date,
                                                        videos=videos), send_body)

    # ── 사용자 게시판 ──────────────────────────────────────────────
    def _board_get(self, path: str, query: str, send_body: bool):
        user = self._identify(path, query, send_body)
        if user is None:
            return None
        font = self.page.font
        from urllib.parse import parse_qs
        params = parse_qs(query)
        if path == "/board":
            if send_body:
                self._count(go="board")
            status = (params.get("status") or [""])[0]
            status = status if status in board_mod.STATUSES else ""
            mine = (params.get("mine") or [""])[0] == "1"
            q = (params.get("q") or [""])[0].strip()[:60]
            wait = bool(user.get("is_admin")) and (params.get("wait") or [""])[0] == "1"   # 답변 기다림은 관리자만
            if wait:
                status = ""
            me = str(user.get("employee_id") or "") if mine else ""
            rows = self.board.list(status=status, author_id=me, q=q, waiting=wait)
            note = {"deleted": "요청을 지웠습니다."}.get((params.get("done") or [""])[0], "")
            mine_count = None
            if not user.get("is_admin"):          # 일반 사용자의 '내 요청' 탭 숫자(2026-12-11, 상태와 상관없이 내 글 전체)
                mine_count = self.board.counts(author_id=str(user.get("employee_id") or ""), q=q)["all"]
            return self._page(HTTPStatus.OK, views.board_list(rows, user, font, self.board.counts(author_id=me, q=q), status, mine, q,
                                                              mail=self._mail_state(user), wait=wait, note=note, mine_count=mine_count), send_body)
        if path == "/board/new":
            return self._page(HTTPStatus.OK, views.board_new(user, font), send_body)
        post = self._post_of(path)
        if post is None:
            return self._page(HTTPStatus.NOT_FOUND, views.message("사용자 게시판", "없거나 지워진 요청입니다.", user, font), send_body)
        by = str(user.get("employee_id") or "")
        if path.endswith("/edit"):                   # 고치기 화면(2026-12-03): 글은 쓴 사람, 답변은 남긴 사람만
            one = re.fullmatch(r"/board/\d+/reply/(\d+)/edit", path)
            if one:
                row = self.board.reply_row(post["id"], int(one.group(1)))
                if row is None or row["author_id"] != by:
                    return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 남긴 답변만 고칠 수 있습니다.", user, font), send_body)
                return self._page(HTTPStatus.OK, views.board_edit(post, user, font, reply=row), send_body)
            if post["author_id"] != by:
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 쓴 요청만 고칠 수 있습니다.", user, font), send_body)
            return self._page(HTTPStatus.OK, views.board_edit(post, user, font), send_body)
        done = (params.get("done") or [""])[0]
        note = {"linked": "업데이트 안내를 연결했습니다.",
                "linked_same": "이미 연결된 안내입니다.", "unlinked": "업데이트 안내 연결을 풀었습니다.",
                "status_same": f"지금 상태가 이미 '{post['status']}'입니다. 다른 상태를 골라 주세요.",
                "saved": "답변을 등록했습니다.", "draft_discarded": "답변 초안을 버렸습니다.", "saved_status": f"답변을 등록하고 처리 상태를 {views.with_ro(post['status'])} 바꿨습니다.",
                "status": f"처리 상태를 {views.with_ro(post['status'])} 바꿨습니다.", "removed": "답변을 지웠습니다.", "edited": "고친 내용을 저장했습니다.",
                "new": "요청을 등록했습니다. Hi-TESS가 답변하면 이 화면에 적히고 메일로도 알려 드립니다."}.get(done, "")
        linker = self._can_link(user)
        return self._page(HTTPStatus.OK, views.board_post(post, user, font, note, self.board.replies(post["id"]),
                                                          files=self.board.files(post["id"]), mail=self._mail_state(user),
                                                          votes=self.board.votes(post["id"], by), notes=self.board.note_links(post["id"]),
                                                          linker=linker, choices=self._note_choices() if linker else None,
                                                          cc=self.board.last_cc(post["id"]) if user.get("is_admin") else None,
                                                          pending=self.board.draft(post["id"]) if user.get("is_admin") else None), send_body)

    # ── 답변 초안 API(계획 85): Claude Code 명령이 쓴다. 토큰(HITESS_BOARD_TOKEN)으로만, 메일은 보내지 않는다 ──
    def _board_api_auth(self, send_body: bool) -> bool:
        """토큰이 맞으면 True. 아니면 응답을 보내고 False(토큰이 없으면 API 가 꺼진 것처럼 404)."""
        token = board_api.load_token()
        if not token:
            self._api_json(HTTPStatus.NOT_FOUND, {"error": "api_off"}, send_body)
            return False
        if not board_api.authorized(self.headers.get("Authorization"), token):
            self._api_json(HTTPStatus.UNAUTHORIZED, {"error": "token_invalid"}, send_body)
            return False
        return True

    def _focus_publish(self, length: int):
        """중점 과제 발행(계획 90): Atlas 가 보낸 묶음으로 발행본을 통째로 갈아 끼운다. 토큰은 답변 초안 API 와 같다(같은 개발자의 손).
        본문을 읽기 전에 토큰부터 본다. 토큰이 맞으면 한도를 넘는 본문도 읽고 버린 뒤 답한다(안 읽고 닫으면 Windows 가 연결을 끊는다)."""
        token = board_api.load_token()
        if not token or not board_api.authorized(self.headers.get("Authorization"), token):
            if 0 < length <= 64 * 1024:
                self.rfile.read(length)
            if not token:
                return self._api_json(HTTPStatus.NOT_FOUND, {"error": "api_off"})
            return self._api_json(HTTPStatus.UNAUTHORIZED, {"error": "token_invalid"})
        if length < 0 or length > focus_mod.BODY_MAX:
            left = length if 0 < length <= FOCUS_DRAIN_MAX else 0
            while left > 0:
                chunk = self.rfile.read(min(65536, left))
                if not chunk:
                    break
                left -= len(chunk)
            return self._api_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "too_large", "max": focus_mod.BODY_MAX})
        body = self.rfile.read(length) if length else b""
        try:
            cleaned = focus_mod.clean(json.loads(body.decode("utf-8")))
        except focus_mod.Reject as exc:
            return self._api_json(HTTPStatus.BAD_REQUEST, {"error": str(exc.args[0])})
        except (ValueError, RecursionError):         # JSON 이 아니거나 UTF-8 이 아님, 너무 깊게 겹친 JSON(Codex 검토)
            return self._api_json(HTTPStatus.BAD_REQUEST, {"error": "bad_json"})
        try:
            saved = focus_mod.save(focus_path(self.config.get().lab), cleaned, time.strftime("%Y-%m-%dT%H:%M:%S"))
        except OSError as exc:
            print(f"WARNING: 중점 과제 발행본을 쓰지 못했습니다({type(exc).__name__}: {exc})", flush=True)
            return self._api_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "save_failed"})
        return self._api_json(HTTPStatus.OK, {"tasks": len(saved["tasks"]), "published_at": saved["published_at"]})

    def _api_json(self, status, data: dict, send_body: bool = True):
        return self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", send_body, "no-store")

    def _board_api_get(self, path: str, query: str, send_body: bool):
        if not self._board_api_auth(send_body):
            return None
        if path == "/api/board/notes":                 # 연결할 수 있는 업데이트 안내(최근 순)
            choices = self._note_choices()
            return self._api_json(HTTPStatus.OK, {k: list(v)[:board_api.NOTE_LIMIT] for k, v in choices.items()}, send_body)
        if path == "/api/board/posts":
            from urllib.parse import parse_qs
            params = parse_qs(query)
            status = (params.get("status") or [""])[0]
            rows = self.board.list(status=status if status in board_mod.STATUSES else "",
                                   waiting=(params.get("waiting") or [""])[0] == "1", limit=board_api.LIST_LIMIT)
            return self._api_json(HTTPStatus.OK, {"rows": board_api.list_rows(rows)}, send_body)
        post_id = int(path.rsplit("/", 1)[1])
        post = self.board.get(post_id) if post_id <= POST_ID_MAX else None
        if post is None:
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "not_found"}, send_body)
        return self._api_json(HTTPStatus.OK, board_api.post_detail(self.board, post, self._board_link(post["id"])), send_body)

    def _board_api_draft(self, path: str, body: bytes):
        if not self._board_api_auth(True):
            return None
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("content"), str):   # 칸이 빠지면 지우기로 읽지 않는다(Codex 검토)
            return self._api_json(HTTPStatus.BAD_REQUEST, {"error": "bad_json"})
        post_id = int(path.split("/")[4])
        if post_id > POST_ID_MAX:                    # SQLite 정수 범위 밖이면 바인딩에서 죽는다
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
        try:
            state = self.board.save_draft(post_id, data["content"])
        except ValueError:
            return self._api_json(HTTPStatus.BAD_REQUEST, {"error": "content_too_long", "max": board_mod.ANSWER_MAX})
        if state is None:
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
        return self._api_json(HTTPStatus.OK, {"state": state, "link": self._board_link(post_id)})

    def _board_api_link(self, path: str, body: bytes):
        """업데이트 안내를 글에 연결한다(78 과 같은 기록, 메일 없음). 안내는 지금 목록에 있는 것만(배포 전 안내는 404 note_not_found)."""
        if not self._board_api_auth(True):
            return None
        try:
            data = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            data = None
        if not isinstance(data, dict) or not isinstance(data.get("source"), str) or not isinstance(data.get("note_id"), str):
            return self._api_json(HTTPStatus.BAD_REQUEST, {"error": "bad_json"})
        post_id = int(path.split("/")[4])
        if post_id > POST_ID_MAX or self.board.get(post_id) is None:
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
        source, note_id = data["source"], data["note_id"]
        pick = next((c for c in self._note_choices().get(source, []) if c["id"] == note_id), None)
        if pick is None:
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "note_not_found"})
        state = self.board.link_note(post_id, source=source, note_id=note_id, title=pick["title"], date=pick["date"], by=board_api.API_ACTOR)
        if state is None:
            return self._api_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
        return self._api_json(HTTPStatus.OK, {"state": state, "title": pick["title"], "link": self._board_link(post_id)})

    def _members_url(self) -> str:
        """LogBook 회원 찾기 주소(whoami 주소와 같은 곳의 /members)."""
        url = self.config.get().lab["whoami_url"]
        return url.rsplit("/", 1)[0] + "/members" if url else ""

    def _board_members(self, query: str, send_body: bool):
        """답변 참조 고르기(2026-12-09): 관리자만. LogBook(/api/portal/members)에 서버끼리 묻고 [{employee_id, name, department}]."""
        user = self._identify("/board", query, send_body)
        if user is None:
            return None
        kind = "application/json; charset=utf-8"
        if not user.get("is_admin"):
            return self._send(HTTPStatus.FORBIDDEN, b'{"rows": []}', kind, send_body, "no-store")
        from urllib.parse import parse_qs
        q = (parse_qs(query).get("q") or [""])[0].strip()[:40]
        state, rows = fetch_members(self._members_url(), read_cookie(self.headers.get("Cookie"), LAB_COOKIE), q=q)
        body = json.dumps({"rows": rows, "down": state != "ok"}, ensure_ascii=False).encode("utf-8")
        return self._send(HTTPStatus.OK, body, kind, send_body, "no-store")

    # ── 접속 통계(/stats) ──────────────────────────────────────────
    def _stats_body(self, query: str) -> bytes:
        from urllib.parse import parse_qs

        if self.stats is None:
            return views.message("접속 통계", "이 서버에서는 접속 통계를 세지 않습니다.", font=self.page.font)
        raw = (parse_qs(query).get("days") or [""])[0]
        days = int(raw) if raw.isdigit() and int(raw) in STATS_PERIODS else 30
        user = self._peek_user()
        board = board_model(self.board) if user and user.get("is_admin") else None
        cfg = self.config.get()
        login = ""
        if user is None and cfg.lab["login"]:
            login = target_url(cfg.lab["login"], request_host(self.headers.get("Host"), cfg.hosts), "", "next=/stats")
        return render_stats(self.stats, days, self.page.font, board=board, login_url=login, user=user)

    def _peek_user(self) -> dict | None:
        """쿠키가 있으면 누구인지만 본다(없거나 무효면 None, 확인하러 보내지 않는다). /stats 처럼 누구나 여는 화면용."""
        token = read_cookie(self.headers.get("Cookie"), LAB_COOKIE)
        url = self.config.get().lab["whoami_url"]
        if not token or not url:
            return None
        state, user = fetch_identity(url, token)
        return self._with_lab(user) if state == "ok" and user and str(user.get("state") or "member") == "member" else None

    # ── 업데이트 안내 연결(계획 78) ──────────────────────────────────
    def _can_link(self, user: dict) -> bool:
        """portal.json board.note_linkers 에 적힌 사번만(2026-12-04 사용자 결정: 관리자 전체가 아니라 지정한 사람)."""
        return str(user.get("employee_id") or "").upper() in self.config.get().board_cfg["note_linkers"]

    def _note_choices(self) -> dict[str, list[dict]]:
        """고를 수 있는 안내 {출처: [{id, date, title}]}. WorkBench 는 9091 에서 읽어 둔 목록(꺼져 있으면 빈 목록)."""
        url = self.config.get().updates_url
        if url:
            # 연결 칸은 지정한 사람만 가끔 연다. 10분 캐시를 기다리지 않고 지금 읽는다(2026-12-04: WorkBench Update 직후 새 안내가 목록에 없던 신고)
            self.page.updates.refresh(url)
        wb = self.page.updates.get(url).get("choices") or []
        return {"wb": list(wb), "lb": load_lb_notes()}

    def _mail_state(self, user: dict):
        """관리자에게만 메일 알림 상태를 보인다(끊겨도 아무도 모르는 일을 막으려고, 2026-12-03)."""
        if not user.get("is_admin") or self.mailer is None:
            return None
        try:
            return self.mailer.status()
        except Exception:                 # noqa: BLE001 — 상태 표시 때문에 화면이 깨지면 안 된다
            return None

    def _post_of(self, path: str):
        parts = path.strip("/").split("/")
        if len(parts) >= 2 and parts[1].isdigit():
            return self.board.get(int(parts[1]))
        return None

    def _board_post(self, path: str, form: dict):
        user = self._identify(path if path == "/board/new" else "/board", "", True)
        if user is None:
            return None
        font = self.page.font
        by = str(user.get("employee_id") or "")
        if path == "/board/new":
            values = {k: form.get(k, "") for k in ("target", "title", "content")}
            images = form.get("_images") or []
            # 대신 등록(2026-12-09): 메일로 받은 문의를 관리자가 그 사람 이름으로 올린다. 작성자는 Hi-TESS 회원만(답변 메일과 '내 요청'이 사번으로 간다)
            author = {"employee_id": by, "name": str(user.get("name") or ""), "department": str(user.get("department") or "")}
            registered = {}
            want = str(form.get("author") or "").strip().upper() if user.get("is_admin") else ""
            if want and want != by:
                problem = ""
                if not mailer_mod.EMPLOYEE_RE.fullmatch(want):
                    problem = "작성자 사번의 모양이 틀립니다. 다시 골라 주세요."
                else:
                    state, rows = fetch_members(self._members_url(), read_cookie(self.headers.get("Cookie"), LAB_COOKIE), ids=[want])
                    if state != "ok":
                        problem = "작성자가 회원인지 확인하지 못했습니다(LogBook 연결 실패). 잠시 뒤 다시 등록해 주세요."
                    elif not rows:
                        problem = f"{want} 는 Hi-TESS 회원이 아니라 작성자로 정할 수 없습니다. 회원 가입 뒤 올리거나 내 이름으로 올려 주세요."
                    else:
                        author = rows[0]
                        registered = {"registered_by": by, "registered_name": str(user.get("name") or "")}
                if problem:
                    values["author"] = want
                    return self._page(HTTPStatus.BAD_REQUEST, views.board_new(user, font, problem + (" 붙인 그림과 파일은 다시 붙여 주세요." if images else ""), values), True)
            try:
                new_id = self.board.add(author_id=author["employee_id"], author_name=str(author.get("name") or ""),
                                        author_department=str(author.get("department") or ""), images=images, **values, **registered)
            except ValueError as exc:
                text = BOARD_ERRORS.get(str(exc), "입력을 다시 확인해 주세요.") + (" 붙인 그림과 파일은 다시 붙여 주세요." if images else "")
                if registered:
                    values["author_person"] = author
                return self._page(HTTPStatus.BAD_REQUEST, views.board_new(user, font, text, values), True)
            self._notify_new(new_id)
            return self._redirect(f"/board/{new_id}?done=new")
        post = self._post_of(path)
        if post is None:
            return self._page(HTTPStatus.NOT_FOUND, views.message("사용자 게시판", "없거나 지워진 요청입니다.", user, font), True)
        is_admin = bool(user.get("is_admin"))
        if path.endswith("/vote"):                   # 같은 문제(2026-12-03): 다시 누르면 취소
            self.board.toggle_vote(post["id"], by)
            return self._redirect(f"/board/{post['id']}#votes")
        edit_one = re.fullmatch(r"/board/\d+/reply/(\d+)/edit", path)
        if edit_one:
            row = self.board.reply_row(post["id"], int(edit_one.group(1)))
            if row is None or row["author_id"] != by:
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 남긴 답변만 고칠 수 있습니다.", user, font), True)
            content = form.get("content", "")
            try:
                self.board.edit_reply(post["id"], row["id"], by=by, content=content)
            except ValueError as exc:
                text = {**BOARD_ERRORS, "content_empty": "내용을 적어 주세요. 그림만 남기려면 그림이 붙은 답변이어야 합니다."}.get(str(exc), "입력을 다시 확인해 주세요.")
                return self._page(HTTPStatus.BAD_REQUEST, views.board_edit(post, user, font, text, {"content": content}, reply=row), True)
            return self._redirect(f"/board/{post['id']}?done=edited")
        if path.endswith("/edit"):
            if post["author_id"] != by:
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 쓴 요청만 고칠 수 있습니다.", user, font), True)
            values = {k: form.get(k, "") for k in ("target", "title", "content")}
            try:
                self.board.edit(post["id"], by=by, **values)
            except ValueError as exc:
                return self._page(HTTPStatus.BAD_REQUEST, views.board_edit(post, user, font, BOARD_ERRORS.get(str(exc), "입력을 다시 확인해 주세요."), values), True)
            return self._redirect(f"/board/{post['id']}?done=edited")
        one = re.fullmatch(r"/board/\d+/reply/(\d+)/delete", path)
        if one:                                  # 답변 하나 지우기(2026-12-03): 개발자는 모든 답변, 작성자는 자기 덧붙임만
            row = self.board.reply_row(post["id"], int(one.group(1)))
            if row is None:
                return self._page(HTTPStatus.NOT_FOUND, views.message("사용자 게시판", "없거나 이미 지운 답변입니다.", user, font), True)
            if not (is_admin or (row["author_id"] == by and not row["is_dev"])):
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 쓴 답변만 지울 수 있습니다.", user, font), True)
            self.board.delete_reply(post["id"], row["id"], by=by)
            return self._redirect(f"/board/{post['id']}?done=removed")
        if path.endswith("/notes") or path.endswith("/notes/remove"):     # 업데이트 안내 연결과 풀기(계획 78)
            if not self._can_link(user):
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "업데이트 안내 연결은 지정된 관리자만 할 수 있습니다.", user, font), True)
            source, _, note_id = str(form.get("note") or "").partition(":")
            if path.endswith("/remove"):
                self.board.unlink_note(post["id"], source, note_id)
                return self._redirect(f"/board/{post['id']}?done=unlinked#notes")
            pick = next((c for c in self._note_choices().get(source, []) if c["id"] == note_id), None)
            if pick is None:
                back = f'<p><a class="btn sub" href="/board/{post["id"]}">요청으로 돌아가기</a></p>'
                return self._page(HTTPStatus.BAD_REQUEST, views.message("사용자 게시판", "고른 업데이트 안내를 목록에서 찾지 못했습니다. "
                                                                         "목록이 바뀌었을 수 있으니 다시 골라 주세요.", user, font, action=back), True)
            state = self.board.link_note(post["id"], source=source, note_id=note_id, title=pick["title"], date=pick["date"], by=by)
            if state is None:
                return self._page(HTTPStatus.NOT_FOUND, views.message("사용자 게시판", "그 사이 지워진 요청입니다.", user, font), True)
            # 연결해도 메일은 보내지 않는다(2026-12-04 사용자 결정). 글 위 [업데이트 안내에서 확인] 단추만 생긴다
            return self._redirect(f"/board/{post['id']}?done={'linked_same' if state == 'same' else 'linked'}#notes")
        if path.endswith("/draft/delete"):           # 답변 초안 버리기(계획 85, 관리자만)
            if not is_admin:
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "답변 초안은 관리자만 다룹니다.", user, font), True)
            self.board.discard_draft(post["id"], form.get("draft_at", ""))
            return self._redirect(f"/board/{post['id']}?done=draft_discarded#composer-title")
        if path.endswith("/reply") or path.endswith("/answer"):
            if not (is_admin or post["author_id"] == by):
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "답변은 Hi-TESS와 이 요청을 쓴 사람만 남길 수 있습니다.", user, font), True)
            content = form.get("content", form.get("answer", ""))
            if is_admin and form.get("only_status") == "1" and form.get("status", "") == post["status"]:   # 옆 칸 '상태 바꾸기'에서 그대로 누름
                return self._redirect(f"/board/{post['id']}?done=status_same")
            # 참조(2026-12-09): 관리자 답변 칸에서 고른 회원. 옆 칸 '상태 바꾸기'에는 참조 칸이 없다(None = 참조 칸을 거치지 않음)
            cc, cc_error = (None, "") if not is_admin or form.get("only_status") == "1" else self._check_cc(form.get("cc", ""))

            def again(text: str):
                return self._page(HTTPStatus.BAD_REQUEST, views.board_post(post, user, font, replies=self.board.replies(post["id"]), files=self.board.files(post["id"]),
                                                                          error=text, draft=content, votes=self.board.votes(post["id"], by),
                                                                          cc=cc if is_admin else None, status_pick=form.get("status", "") if is_admin else "",
                                                                          pending={"content": "", "saved_at": form["draft_at"]} if is_admin and form.get("draft_at") else None), True)
            if cc_error:
                return again(cc_error + (" 붙인 그림과 파일은 다시 붙여 주세요." if form.get("_images") else ""))
            try:
                images = form.get("_images") or []
                saved = self.board.reply(post["id"], author_id=by, author_name=str(user.get("name") or ""), is_dev=is_admin,
                                         content=content, status=form.get("status", "") if is_admin else "", images=images, cc=cc)
            except ValueError as exc:
                text = {**BOARD_ERRORS, "content_empty": "내용을 적거나 그림을 붙여 주세요." + (" 상태만 바꾸려면 다른 상태를 고르세요." if is_admin else ""),
                        "status": "상태를 다시 골라 주세요."}.get(str(exc), "입력을 다시 확인해 주세요.") + (" 붙인 그림과 파일은 다시 붙여 주세요." if form.get("_images") else "")
                return again(text)
            if saved is None:                    # 그 사이 지워졌다
                return self._page(HTTPStatus.NOT_FOUND, views.message("사용자 게시판", "그 사이 지워진 요청이라 저장하지 못했습니다.", user, font), True)
            if not is_admin and saved:           # 작성자 덧붙임 → 관리자(Hi-TESS 메일함 규칙)
                self._notify_reply(post, str(user.get("name") or ""), content, saved)
            elif is_admin:                       # 개발자 답변이나 상태 변경 → 요청한 사람(2026-12-03), 참조자(2026-12-09)
                new_status = form.get("status", "")   # 관리자 자신이 쓴 글이어도 작성자에게 보낸다(2026-12-09 사용자 지적: 시험 글 답변 메일이 안 옴)
                self._notify_author(post, str(user.get("name") or ""), content, saved,
                                    new_status if new_status in board_mod.STATUSES and new_status != post["status"] else "",
                                    cc=[p.get("employee_id") or p["email"] for p in cc or [] if p.get("employee_id") != post["author_id"]],
                                    cc_names=[p.get("name") or p.get("email") or "" for p in cc or [] if p.get("employee_id") != post["author_id"]])
            if is_admin and saved and form.get("draft_at"):   # 초안을 보고 답변했으면 그 초안은 할 일을 다 했다(계획 85, 그 뒤 새 초안은 남김)
                self.board.discard_draft(post["id"], form["draft_at"])
            new_status = form.get("status", "") if is_admin else ""
            changed = new_status in board_mod.STATUSES and new_status != post["status"]
            if not saved:                        # 상태만 바꿨다
                return self._redirect(f"/board/{post['id']}?done=status")
            return self._redirect(f"/board/{post['id']}?done={'saved_status' if changed else 'saved'}#composer-title")
        if path.endswith("/delete"):
            if not (is_admin or post["author_id"] == by):
                return self._page(HTTPStatus.FORBIDDEN, views.message("사용자 게시판", "자기가 쓴 요청만 지울 수 있습니다.", user, font), True)
            self.board.delete(post["id"], by=by)
            return self._redirect("/board?done=deleted")
        return self._not_found(True)

    def _check_cc(self, raw: str) -> tuple[list[dict], str]:
        """답변 칸의 참조(쉼표로 나눈 사번이나 메일 주소) → ([{employee_id, name, department} 또는 {email}], 오류 문구).
        사번은 저장 전에 아직 회원인지 LogBook 에 묻고, 메일 주소(회원이 아닌 사람, 2026-12-09)는 모양만 본다."""
        want = list(dict.fromkeys(e.strip().lower() if "@" in e else e.strip().upper() for e in str(raw or "").split(",") if e.strip()))
        if not want:
            return [], ""
        if len(want) > board_mod.CC_MAX:
            return [], f"참조는 {board_mod.CC_MAX}명까지 넣을 수 있습니다."
        bad = [e for e in want if not (len(e) <= 254 and board_mod.EMAIL_RE.fullmatch(e) if "@" in e else mailer_mod.EMPLOYEE_RE.fullmatch(e))]
        emails = {e: {"email": e} for e in want if "@" in e and e not in bad}
        ids = [e for e in want if "@" not in e and e not in bad]
        found: dict = {}
        state = "ok"
        if ids:
            state, rows = fetch_members(self._members_url(), read_cookie(self.headers.get("Cookie"), LAB_COOKIE), ids=ids)
            found = {r["employee_id"]: r for r in rows} if state == "ok" else {e: {"employee_id": e, "name": e, "department": ""} for e in ids}
        picked = [emails.get(e) or found[e] for e in want if e in emails or e in found]
        if bad:
            return picked, f"참조에서 메일 주소나 사번의 모양이 틀린 값을 뺐습니다({', '.join(bad)}). 확인하고 다시 보내 주세요."
        if state != "ok":    # 고른 사람은 칸에 그대로 남긴다(다시 보낼 때 다시 확인한다)
            return picked, "참조자가 회원인지 확인하지 못했습니다(LogBook 연결 실패). 잠시 뒤 다시 보내거나 참조를 비우고 보내 주세요."
        missing = [e for e in ids if e not in found]
        if missing:
            return picked, (f"참조에서 Hi-TESS 회원이 아닌 사번을 뺐습니다({', '.join(missing)}). "
                            "회원이 아니면 메일 주소를 적어 넣어 주세요.")
        return picked, ""

    def _notify_author(self, post: dict, dev_name: str, content: str, reply_id: int, new_status: str, cc=(), to_author: bool = True,
                       cc_names=()) -> None:
        """답변 알림. to_author 면 작성자에게(관리자 자신이 쓴 글이어도, 2026-12-09), cc 는 참조로.
        상태만 바꾼 것(reply_id 0)은 보내지 않는다(2026-12-11 사용자 결정: 답변 뒤 '완료'로 바꿨다는 메일이 따로 갈 필요 없음).
        답변과 함께 바꾼 상태는 그 답변 메일의 '처리 상태 → 새 상태' 줄로 알린다."""
        if self.mailer is None or not self.mailer.enabled or not reply_id:
            return
        cc = list(cc or [])
        if not to_author and not cc:
            return
        try:
            notes = self.board.note_links(post["id"])   # 연결된 업데이트 안내를 메일 단추로(2026-12-09)
        except Exception as exc:      # noqa: BLE001 — 안내 칸 때문에 답변 메일이 빠지지 않게
            notes = []
            self.mailer.log("WARNING", f"답변 메일에 넣을 업데이트 안내를 읽지 못해 빼고 보냄({type(exc).__name__})")
        try:
            images = self.board.read_images(post["id"], reply_id) if reply_id else []
            asked = [f for f in self.board.files(post["id"]) if f["reply_id"] is None]   # 원글에 붙은 파일 이름(2026-12-11)
            subject, body, att = mailer_mod.answer_mail(post, dev_name, content if reply_id else "", self._board_link(post["id"]), images,
                                                        old_status=post["status"], new_status=new_status,
                                                        notes=notes, question_files=asked)
            if to_author:
                self.mailer.notify(subject, body, att, to_employee=str(post["author_id"]), cc_employees=cc)
            else:
                self.mailer.notify(subject, body, att, to_employee=cc[0], cc_employees=cc[1:])
            copy = list(getattr(self.mailer.settings, "answer_copy", ()) or ())
            if copy:                  # 관리자 사본(2026-12-09): .env HITESS_MAIL_ANSWER_COPY 주소로 같은 내용을 '[Hi-TESS 답변]' 제목으로 따로
                who = f'{post.get("author_name") or "작성자"}님께' if to_author else "참조자에게"
                names = [str(n) for n in cc_names if n]
                if names:
                    who += f"(참조 {', '.join(names[:5])}{f' 외 {len(names) - 5}명' if len(names) > 5 else ''})"
                c_subject, c_body, c_att = mailer_mod.answer_mail(post, dev_name, content if reply_id else "", self._board_link(post["id"]), images,
                                                                  old_status=post["status"], new_status=new_status, notes=notes, copy_of=who,
                                                                  question_files=asked)
                self.mailer.notify(c_subject, c_body, c_att, to_employee=copy[0], cc_employees=copy[1:])
        except Exception as exc:      # noqa: BLE001
            self.mailer.log("WARNING", f"답변 알림 준비 실패({type(exc).__name__})")

    def _board_file(self, file_id: int, query: str, send_body: bool):
        """게시판 그림. 회원만(글과 같은 조건), 지운 글의 그림은 404. 종류는 저장할 때 바이트로 정한 값만 쓴다."""
        user = self._identify("/board", query, send_body)
        if user is None:
            return None
        item = self.board.file(file_id)
        if item is not None and not board_mod.is_image(item["mime"]):
            # PDF 는 화면 창(모달)과 새 탭에서 바로 열리게 inline, CSV 는 받기(2026-12-11). PDF 에 sandbox 머리를 붙이면 크롬 PDF 보기가 막힌다
            pdf = item["mime"] == "application/pdf"
            download = pdf and "download=1" in (query or "")
            return self._send_media(item["path"], item["mime"] if pdf and not download else "application/octet-stream", send_body,
                                    headers={"Content-Disposition": events_mod.disposition(item["name"], not pdf or download)},
                                    cache="no-store")   # 로그아웃하거나 글을 지운 뒤 브라우저 캐시로 열리지 않게(Codex 검토 2026-12-11)
        try:
            data = item["path"].read_bytes() if item else None
        except OSError:
            data = None
        if item is None or data is None:
            return self._not_found(send_body)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", item["mime"])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        self.end_headers()
        if send_body:
            self.wfile.write(data)
        return None

    # ── 게시판 메일 알림(mailer.py) — 큐에 넣기만 하고 돌아온다. 실패해도 글 저장은 끝난 뒤다 ──
    def _board_link(self, post_id: int) -> str:
        return f"http://{self.config.hosts[0]}/board/{post_id}"

    def _notify_new(self, post_id: int) -> None:
        if self.mailer is None or not self.mailer.enabled:
            return
        try:
            post = self.board.get(post_id)
            if post:
                images = self.board.read_images(post_id, None)
                self.mailer.notify(*mailer_mod.new_post_mail(post, self._board_link(post_id), images))
        except Exception as exc:      # noqa: BLE001 — 알림 때문에 등록 응답이 실패하면 안 된다
            self.mailer.log("WARNING", f"새 글 알림 준비 실패({type(exc).__name__})")

    def _notify_reply(self, post: dict, author_name: str, content: str, reply_id: int) -> None:
        if self.mailer is None or not self.mailer.enabled:
            return
        try:
            images = self.board.read_images(post["id"], reply_id)
            self.mailer.notify(*mailer_mod.reply_mail(post, author_name, content, self._board_link(post["id"]), images))
        except Exception as exc:      # noqa: BLE001
            self.mailer.log("WARNING", f"댓글 알림 준비 실패({type(exc).__name__})")

    # ── 회원 가입(WorkBench 가입 신청을 대신 보낸다) ─────────────────────────
    def _join(self, query: str, send_body: bool, form: dict | None = None):
        user = self._identify("/join", query, send_body, allow_new=True)
        if user is None:
            return None
        font = self.page.font
        if user.get("state") != "new":               # 이미 회원이면 게시판으로
            return self._redirect("/board")
        employee_id = str(user.get("employee_id") or "")
        if form is None:
            return self._page(HTTPStatus.OK, views.join_form(employee_id, font), send_body)
        values = {k: " ".join(str(form.get(k, "")).split()) for k in ("name", "company", "department", "position")}
        limits = {"name": 50, "company": 50, "department": 100, "position": 50}
        if any(not values[k] or len(values[k]) > n for k, n in limits.items()):
            return self._page(HTTPStatus.BAD_REQUEST, views.join_form(employee_id, font, "이름, 회사, 부서, 직급을 모두 적어 주세요(너무 길면 줄여 주세요).", values), True)
        url = self.config.get().members.get("register_url", "")
        state = register_member(url, employee_id, values) if url else "down"
        if state == "ok":
            return self._page(HTTPStatus.OK, views.message("가입 신청 완료", "관리자가 승인하면 사용자 게시판, 다운로드, WorkBench 를 쓸 수 있습니다.", font=font, ok=True), True)
        if state == "exists":
            return self._page(HTTPStatus.OK, views.message("승인 대기", "이미 가입 신청한 사번입니다. 관리자 승인을 기다려 주세요.", font=font), True)
        return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.join_form(employee_id, font, "WorkBench 서버에 가입 신청을 보내지 못했습니다. 잠시 뒤 다시 시도해 주세요.", values), True)

    # ── Download(회원만, portal.json 에서 public 인 항목은 누구나) ─────────────────
    def _download(self, path: str, query: str, send_body: bool):
        item_id = path[len("/download/"):]
        item = next((d for d in self.config.get().downloads if d["id"] == item_id), None)
        if item is None:
            return self._not_found(send_body)
        user = None
        if not item["public"]:
            # 본인 확인은 브라우저를 9095 로 보낸다. 80 과 9091 만 열린 망(중형선사업부, 2026-12-11)에서는 거기서 연결이 끊겨
            # 받지 못하므로, public 항목(WorkBench 설치 파일)은 확인 없이 내준다. 그 뒤 길(9091 넘기기, 횟수 세기)은 같다
            user = self._identify(path, query, send_body)
            if user is None:
                return None
        if item["kind"] == "redirect":
            self._count(go="download")
            return self._redirect(target_url(item["url"], request_host(self.headers.get("Host"), self.config.hosts), "", ""))
        if item["kind"] == "text":
            if send_body:
                self._count(go="download")
            body = item["text"].encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{item["filename"]}"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if send_body:
                self.wfile.write(body)
            return None
        try:
            fh = open(item["path"], "rb")
        except OSError as exc:
            print(f"WARNING: Download 파일을 열지 못했습니다({item['id']}: {type(exc).__name__})", flush=True)
            return self._page(HTTPStatus.SERVICE_UNAVAILABLE, views.message("다운로드", "파일을 찾지 못했습니다. 관리자에게 알려 주세요.", user, self.page.font), send_body)
        with fh:
            if send_body:
                self._count(go="download")
            # 크기를 먼저 알리지 않는다(DRM 이 크기를 바꿔 놓을 수 있다 — spa.py 규칙). 끝까지 보내고 연결을 닫는다
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{item["filename"]}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            if send_body:
                while chunk := fh.read(1 << 20):
                    self.wfile.write(chunk)
        self.close_connection = True
        return None

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not self._same_origin():
            if 0 < length <= 64 * 1024:   # 작은 본문은 읽고 버린 뒤 답한다(안 읽고 닫으면 Windows 가 연결을 끊어 응답을 못 받음)
                self.rfile.read(length)
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain; charset=utf-8", True, "no-store")
        if path == "/api/lab/focus":               # 중점 과제 발행(계획 90, 토큰). 본문 한도가 달라 아래 검사보다 먼저 받는다
            return self._focus_publish(length)
        board_form = path == "/board/new" or re.fullmatch(r"/board/\d+/(answer|reply)", path) is not None
        event_form = path == "/events/new" or re.fullmatch(r"/events/\d+/(edit|files)", path) is not None   # 자료와 긴 내용 정리(계획 86)
        if path.startswith("/events/"):
            # 일정 양식은 본문(최대 201MB)을 읽기 전에 관리자인지 본다(Codex 검토: 누구나 큰 본문을 보내 메모리를 채울 수 있었다)
            who = self._peek_user()
            if not who or not who.get("is_admin"):
                if 0 < length <= 64 * 1024:
                    self.rfile.read(length)
                return self._send(HTTPStatus.FORBIDDEN, "일정은 관리자만 등록하고 고칠 수 있습니다.".encode("utf-8"),
                                  "text/plain; charset=utf-8", True, "no-store")
        if path.startswith("/notes/"):
            # 안내 양식(그림 포함 최대 81MB)도 본문을 읽기 전에 쓸 수 있는 사람인지 본다(일정과 같은 까닭)
            who = self._peek_user()
            if not manual_notes.can_write(who):
                if 0 < length <= 64 * 1024:
                    self.rfile.read(length)
                return self._send(HTTPStatus.FORBIDDEN, "업데이트 안내는 WorkBench 관리자만 쓰고 고칠 수 있습니다.".encode("utf-8"),
                                  "text/plain; charset=utf-8", True, "no-store")
            if length < 0 or length > manual_notes.FORM_MAX:
                return self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"그림이 너무 큽니다. 한 장 {manual_notes.IMAGE_MAX // 1048576}MB 까지 올릴 수 있습니다.".encode("utf-8"),
                                  "text/plain; charset=utf-8", True, "no-store")
            form, files = manual_notes.parse_form(self.headers.get("Content-Type") or "", self.rfile.read(length) if length else b"")
            return self._notes_post(path, form, files)
        if event_form and (length < 0 or length > events_mod.BODY_MAX):
            return self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"자료가 너무 큽니다. 한 파일 {events_mod.FILE_MAX // 1048576}MB, 한 번에 모두 {events_mod.BODY_MAX // 1048576}MB 까지 올릴 수 있습니다.".encode("utf-8"),
                              "text/plain; charset=utf-8", True, "no-store")
        if not event_form and (length < 0 or length > (BOARD_BODY_MAX if board_form else 64 * 1024)):
            return self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, (f"붙인 파일이 너무 큽니다. 그림 한 장 {board_mod.IMAGE_MAX // 1048576}MB, PDF와 CSV 한 파일 {board_mod.DOC_MAX // 1048576}MB, "
                               f"모두 {board_mod.IMAGES_PER_POST}개까지 붙일 수 있습니다.").encode("utf-8"),
                              "text/plain; charset=utf-8", True, "no-store")
        from urllib.parse import parse_qs

        ctype = self.headers.get("Content-Type") or ""
        body = self.rfile.read(length) if length else b""
        images: list[tuple[str, bytes]] = []
        if (board_form or event_form) and ctype.lower().startswith("multipart/form-data"):
            form, images = parse_multipart(ctype, body, "files" if event_form else "images", keep_empty=event_form)
        else:
            raw = body.decode("utf-8", errors="replace")
            form = {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}
        form["_images"] = images
        if path == "/join":
            return self._join("", True, form)
        if re.fullmatch(r"/api/board/posts/\d+/draft", path):     # 답변 초안 저장(계획 85, 토큰)
            return self._board_api_draft(path, body)
        if re.fullmatch(r"/api/board/posts/\d+/notes", path):     # 업데이트 안내 연결(계획 85 3단계, 토큰)
            return self._board_api_link(path, body)
        if path == "/board/new" or re.fullmatch(r"/board/\d+/(answer|reply|delete|edit|vote|notes|notes/remove|draft/delete|reply/\d+/(delete|edit))", path):
            return self._board_post(path, form)
        if path == "/events/new" or re.fullmatch(r"/events/\d+/(edit|delete|files|files/\d+/delete)", path):
            return self._events_post(path, form)
        return self._not_found(True)

    def _same_origin(self) -> bool:
        """다른 사이트나 같은 이름의 다른 포트(9091, 9095 …)에서 보낸 양식을 막는다. SameSite=Lax 는 같은 이름의
        다른 포트를 같은 사이트로 보므로 이름과 포트를 함께 맞춘다(Codex 검토). 브라우저 양식은 늘 Origin 을 싣는다."""
        from urllib.parse import urlsplit

        source = self.headers.get("Origin") or self.headers.get("Referer") or ""
        if not source:
            return True                         # 브라우저가 아닌 호출(쿠키가 있어야 무엇이든 된다)
        parts = urlsplit(source)
        host, port = (parts.hostname or "").lower(), parts.port
        mine = self.server.server_address[1] if hasattr(self, "server") else 80
        if port is None:
            port = 443 if parts.scheme == "https" else 80
        if parts.scheme != "http" or port not in (80, mine):
            return False
        return host in self.config.get().hosts or host in ("127.0.0.1", "localhost")

    def _count(self, **kind):
        if self.stats is not None:
            try:
                self.stats.hit(self.client_address[0], **kind)
            except Exception as exc:  # noqa: BLE001 — 통계 때문에 넘기기가 멈추면 안 된다
                print(f"WARNING: 접속 통계를 세지 못했습니다({type(exc).__name__}: {exc})", flush=True)

    def _redirect(self, location: str):
        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")      # 넘길 곳을 바꾸면 바로 따르게
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _send(self, status, body: bytes, kind: str, send_body: bool, cache: str | None = None):
        # 바이트를 읽은 뒤 그 길이로 보낸다(DRM 이 파일 크기를 바꿔 놓아도 Content-Length 가 어긋나지 않게 — spa.py 와 같은 규칙)
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if cache:
            self.send_header("Cache-Control", cache)
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def _send_file(self, path: Path, kind: str, send_body: bool, cache: str):
        try:
            body = path.read_bytes()
        except OSError:
            return self._not_found(send_body)
        self._send(HTTPStatus.OK, body, kind, send_body, cache)

    def _not_found(self, send_body: bool):
        body = NOT_FOUND.encode("utf-8")
        self._send(HTTPStatus.NOT_FOUND, body, "text/html; charset=utf-8", send_body, "no-store")

    def log_message(self, format, *args):   # noqa: A002 — 요청마다 줄을 남기지 않는다(Server Manager 창이 넘친다)
        del format, args


NOT_FOUND = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>Hi-TESS</title>
<body style="font-family:'Malgun Gothic',sans-serif;padding:48px;color:#13171C">
<p style="font-size:15px">없는 주소입니다.</p><p><a href="/" style="color:#002554">Hi-TESS 첫 화면으로</a></p></body></html>"""


class Fetched:
    """WorkBench 서버(9091)의 JSON 을 서버에서 읽어 둔다. 브라우저가 9091 을 직접 부르면 CORS 에 막힌다
    (WorkBench 허용 목록이 고정). 요청을 막지 않게 뒤에서 읽고, 못 읽으면 직전 값을 그대로 쓴다."""

    TTL = 600.0
    TIMEOUT = 2.0
    LIMIT = 2_000_000

    def __init__(self, parse, empty):
        self.value = empty
        self._parse = parse
        self._at = 0.0
        self._busy = False
        self._lock = threading.Lock()

    def get(self, url: str):
        if not url:
            return self.value
        with self._lock:
            stale = time.monotonic() - self._at > self.TTL
            if stale and not self._busy:
                self._busy = True
                threading.Thread(target=self.refresh, args=(url,), daemon=True).start()
        return self.value

    def warm(self, url: str, wait: float = 2.5) -> None:
        """처음 한 번은 잠깐 기다려 읽는다(서버가 뜬 직후의 첫 화면에도 값이 보이게)."""
        if not url:
            return
        with self._lock:
            self._busy = True
        thread = threading.Thread(target=self.refresh, args=(url,), daemon=True)
        thread.start()
        thread.join(wait)

    def refresh(self, url: str) -> None:
        import urllib.request

        try:
            with urllib.request.urlopen(url, timeout=self.TIMEOUT) as resp:
                self.value = self._parse(json.loads(resp.read(self.LIMIT).decode("utf-8")))
        except Exception:  # noqa: BLE001 — WorkBench 가 꺼져 있어도 안내 페이지는 열린다
            pass
        finally:
            with self._lock:
                self._at, self._busy = time.monotonic(), False


def parse_version(data) -> str:
    version = str(data.get("version") or "") if isinstance(data, dict) else ""
    return version if re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,30}", version) else ""


class VersionCache(Fetched):
    """WorkBench 버전(9091 /api/version)."""

    def __init__(self):
        super().__init__(parse_version, "")


# ── 관련 자료(발표 자료 등) ──────────────────────────────────────────
DOCS_DIR = HERE / "docs"                         # git 에 함께 둔다(145 는 Update 로 받는다)
DOC_FILE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,80}\.(html|pdf)")
DOC_TYPES = {"html": "text/html; charset=utf-8", "pdf": "application/pdf"}
DOC_KIND_LABEL = {"html": "발표(HTML)", "pdf": "PDF"}


def parse_materials(raw) -> list[dict]:
    """portal.json materials → [{program, title, date, file, kind}]. 목록에 있는 파일만 /docs/ 로 내준다."""
    out: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("file") or "").strip()
        match = DOC_FILE_RE.fullmatch(name)
        title = str(item.get("title") or "").strip()
        if not match or not title:
            print(f"WARNING: 관련 자료 줄을 건너뜁니다(file 이름이나 title 이 없음): {name or title}", flush=True)
            continue
        out.append({"program": str(item.get("program") or "").strip()[:30], "title": title[:80],
                    "note": str(item.get("note") or "").strip()[:120], "date": str(item.get("date") or "").strip()[:20],
                    "file": name, "kind": match.group(1)})
    return out


MATERIAL_PROGRAMS = ("WorkBench", "LogBook")    # 프로그램 행에 붙는 자료. 그 밖의 program 은 Hi-TESS 전체 자료로 모은다


def render_materials(items: list[dict], docs_dir: Path = DOCS_DIR, program: str = "Hi-TESS") -> str:
    """관련 자료 링크 목록(2026-12-01, 따로 두던 표 대신 각 프로그램 안내 안에 붙인다).
    program 이 WorkBench, LogBook 이면 그 프로그램 자료만, 그 밖이면 나머지 전부. 파일이 없는 줄은 숨긴다."""
    import html as _html

    esc = _html.escape
    rows = []
    for item in items:
        mine = item["program"] == program if program in MATERIAL_PROGRAMS else item["program"] not in MATERIAL_PROGRAMS
        if not mine or not (docs_dir / item["file"]).is_file():
            continue
        size = (docs_dir / item["file"]).stat().st_size
        size_text = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size / 1024))} KB"
        meta = ", ".join(x for x in (DOC_KIND_LABEL[item["kind"]], size_text, item["date"]) if x)
        tip = f' title="{esc(item["note"])}"' if item["note"] else ""
        href = f"/docs/{item['file']}"
        rows.append(
            f'<li><a class="doc" href="{href}" target="_blank" rel="noopener" data-viewer="{item["kind"]}" '
            f'data-title="{esc(item["title"])}"{tip}>{esc(item["title"])}</a><span>{esc(meta)}</span></li>')
    if not rows:
        return ""
    return '<div class="docs"><p>관련 자료</p><ul>' + "".join(rows) + "</ul></div>"


class StatusCache:
    """서비스 상태(정상, 점검 중, 응답 없음). Fetched 와 달리 실패하면 직전 값이 아니라 '응답 없음'으로 바꾼다."""

    TIMEOUT = 2.0

    def __init__(self):
        self.value: dict[str, str] = {}
        self._lock = threading.Lock()

    @staticmethod
    def check(checks: list[tuple[str, str]], timeout: float = TIMEOUT) -> str:
        import urllib.request

        state = "ok"
        for kind, url in checks:
            try:
                with urllib.request.urlopen(url, timeout=timeout) as resp:
                    data = json.loads(resp.read(65536).decode("utf-8"))
            except Exception:  # noqa: BLE001 — 응답이 없거나 JSON 이 아니면 '응답 없음'
                return "down"
            if kind == "maintenance" and isinstance(data, dict) and data.get("maintenance") is True:
                state = "maint"
            elif kind == "ready" and not (isinstance(data, dict) and data.get("status") == "ready"):
                return "down"
            elif kind == "health" and not (isinstance(data, dict) and data.get("ok") is True):
                return "down"
        return state

    def refresh(self, status: dict[str, list[tuple[str, str]]]) -> None:
        found = {name: self.check(checks) for name, checks in status.items()}
        with self._lock:
            self.value = found

    def get(self) -> dict[str, str]:
        with self._lock:
            return dict(self.value)


STATUS_LABEL = {"ok": "정상", "maint": "점검 중", "down": "응답 없음"}


def render_status(state: str | None, name: str) -> str:
    if state not in STATUS_LABEL:
        return ""
    # 점검 중이거나 응답이 없으면 받기, 열기 단추 바로 옆에서 물어볼 곳을 알린다(2026-12-01)
    help_link = '<a class="svc-help" href="#board">문의처</a>' if state != "ok" else ""
    return (f'<span class="svc {state}" title="{name} 서버 상태(1분마다 확인)"><i aria-hidden="true"></i>'
            f'<span class="sr">{name} 서버 </span>{STATUS_LABEL[state]}</span>{help_link}')


def parse_news(data) -> dict:
    """WorkBench 웹 소식지(9091 /newsletter/issues.json) → 가장 최근 호 하나."""
    issues = data if isinstance(data, list) else (data.get("issues") or data.get("items")) if isinstance(data, dict) else None
    best: dict = {}
    for item in issues if isinstance(issues, list) else []:
        if not isinstance(item, dict):
            continue
        ident, title = str(item.get("id") or ""), str(item.get("title") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}(-[a-z0-9-]{1,30})?", ident) or not title:
            continue
        row = {"id": ident, "title": title[:60], "number": str(item.get("number") or "").strip()[:30],
               "date": str(item.get("date") or "").strip()[:20],
               # 소식지 원문은 가운뎃점으로 항목을 잇는다. 이 페이지는 쉼표로 쓴다(전역 규칙)
               "summary": re.sub(r"\s*·\s*", ", ", str(item.get("summary") or "").strip())[:200]}
        if not best or row["id"] > best["id"]:
            best = row
    return best


def render_news(news: dict) -> str:
    import html as _html

    esc = _html.escape
    if not news:
        return ""
    meta = " ".join(x for x in (news["number"], news["date"]) if x)
    summary = f'<span class="sum">{esc(news["summary"])}</span>' if news["summary"] else ""
    return (f'<a class="letter" href="/wbnews/{esc(news["id"])}/">'
            f'<b>Hi-TESS 소식지 {esc(news["title"])}</b><span class="no">{esc(meta)}</span>{summary}'
            f'<span class="read">소식지 읽기</span></a>')


def render_contact(contact: dict) -> str:
    import html as _html

    esc = _html.escape
    who = " ".join(esc(contact[k]) for k in ("team", "name") if contact.get(k))
    ways = []
    if contact.get("email"):
        ways.append(f'<a href="mailto:{esc(contact["email"])}">{esc(contact["email"])}</a>')
    if contact.get("phone"):
        ways.append(f'내선 <code>{esc(contact["phone"])}</code>')
    if not who and not ways:
        return ""
    return f'<p class="contact">문의 {who}{(" " if who and ways else "")}{", ".join(ways)}</p>'


UPDATES_SHOWN = 5
NOTE_CHOICES = 60                                   # 게시판 '안내 연결'에서 고를 수 있는 최근 안내 수(출처마다)
UPDATE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")


def parse_updates(data) -> dict:
    """WorkBench 업데이트 안내(9091 /updates/updates.json) → {"total": 건수, "items": 최근 몇 건}.
    남의 서버가 준 값이라 모양을 확인하고 길이를 자른다(화면에 넣을 때 한 번 더 이스케이프한다)."""
    entries = data.get("entries") if isinstance(data, dict) else None
    items: list[dict] = []
    choices: list[dict] = []
    total = 0
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        ident, date, title = str(entry.get("id") or ""), str(entry.get("date") or ""), str(entry.get("title") or "").strip()
        if not UPDATE_ID_RE.fullmatch(ident) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not title:
            continue
        total += 1
        if len(choices) < NOTE_CHOICES:
            choices.append({"id": ident, "date": date, "title": title[:200]})
        if len(items) < UPDATES_SHOWN:
            items.append({"id": ident, "date": date, "title": title[:120],
                          "app": str(entry.get("app") or "").strip()[:60],
                          "summary": str(entry.get("summary") or "").strip()[:240]})
    choices.sort(key=lambda c: c["date"], reverse=True)
    return {"total": total, "items": items, "choices": choices}


# LogBook 업데이트 안내(계획 70)는 같은 저장소의 파일이라 직접 읽는다. routers/update_notes 를 가져오면 FastAPI 와
# SQLAlchemy 까지 따라와 안내 프로그램 시작이 느려지고 WMI 멈춤의 영향을 받는다(전역 CLAUDE.md) — 규칙만 같게 둔다
LB_NOTES_FILE = REPO_ROOT / "backend" / "app" / "update_notes" / "notes.json"
LB_NOTE_ID_RE = re.compile(r"[0-9a-z][0-9a-z-]{0,63}")
_lb_cache: dict = {"key": None, "items": []}


def load_lb_notes(path: Path | None = None, manual: Path | None = None) -> list[dict]:
    """LogBook 안내 → [{id, date, title}] 최근 순. 파일이 바뀌었을 때만 다시 읽는다.
    path 를 주지 않으면 관리자가 직접 쓴 안내(계획 88, manual_notes.NOTES_DIR)도 git 글 뒤에 붙인다(id 가 겹치면 git 글)."""
    from . import manual_notes

    if path is None:
        path, manual = LB_NOTES_FILE, manual or manual_notes.NOTES_DIR

    def _stamp(p: Path):
        try:
            st = p.stat()
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    key = (str(path), _stamp(path), str(manual), _stamp(manual / manual_notes.DATA_NAME) if manual else None)
    if key[1] is None and key[3] is None:
        return []
    if _lb_cache["key"] == key:
        return _lb_cache["items"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        raw = []
    raw = manual_notes.merge(raw if isinstance(raw, list) else [], manual_notes.load(manual))
    out, seen = [], set()
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict):
            continue
        nid, date, title = str(it.get("id") or ""), str(it.get("date") or ""), str(it.get("title") or "").strip()
        if LB_NOTE_ID_RE.fullmatch(nid) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) and title and nid not in seen:
            seen.add(nid)
            # summary 는 메인 페이지 목록(render_lb_updates)이 쓴다. 게시판 연결 칸은 id, date, title 만 본다
            out.append({"id": nid, "date": date, "title": title[:200], "summary": str(it.get("summary") or "").strip()[:240]})
    out.sort(key=lambda c: c["date"], reverse=True)
    _lb_cache.update(key=key, items=out[:NOTE_CHOICES])
    return _lb_cache["items"]


def render_updates(found: dict) -> str:
    """메인 페이지의 'WorkBench 업데이트 안내' 목록. 못 읽었으면 안내 한 줄(모두 보기 단추는 페이지에 늘 있다)."""
    import html as _html

    esc = _html.escape
    if not found.get("items"):
        return '<p class="news-none">지금은 최근 목록을 불러오지 못했습니다. 왼쪽 단추로 WorkBench 업데이트 안내를 열어 주세요.</p>'
    rows = []
    for item in found["items"]:
        app = f'<span class="app">{esc(item["app"])}</span>' if item["app"] else ""
        summary = f'<span class="sum">{esc(item["summary"])}</span>' if item["summary"] else ""
        rows.append(f'<li><a href="/wbupdates/{esc(item["id"])}"><time datetime="{esc(item["date"])}">{esc(item["date"])}</time>'
                    f'<span class="body">{app}<b>{esc(item["title"])}</b>{summary}</span></a></li>')
    more = f'<p class="news-more">WorkBench 업데이트 안내에 모두 {found["total"]}건이 있습니다.</p>' if found["total"] > len(rows) else ""
    return '<ol class="news">' + "".join(rows) + "</ol>" + more


LB_UPDATES_SHOWN = 3


def render_lb_updates(items: list[dict], shown: int = LB_UPDATES_SHOWN) -> str:
    """메인 페이지의 'LogBook 업데이트 안내' 목록(2026-12-07). 링크는 /lbupdates/<id> — 이 프로그램이 로그인 없이 직접
    그리는 공개 페이지(lb_updates.py). WorkBench 안내(/wbupdates)와 공간은 따로다."""
    import html as _html

    esc = _html.escape
    if not items:
        return '<p class="news-none">아직 LogBook 업데이트 안내가 없습니다.</p>'
    rows = []
    for item in items[:shown]:
        summary = f'<span class="sum">{esc(item["summary"])}</span>' if item.get("summary") else ""
        rows.append(f'<li><a href="/lbupdates/{esc(item["id"])}"><time datetime="{esc(item["date"])}">{esc(item["date"])}</time>'
                    f'<span class="body"><b>{esc(item["title"])}</b>{summary}</span></a></li>')
    # load_lb_notes 는 최근 NOTE_CHOICES 건까지만 돌려주므로 그 이상이면 'N건 넘게'로 적는다.
    total = f"{len(items)}건 넘게" if len(items) >= NOTE_CHOICES else f"모두 {len(items)}건이"
    more = f'<p class="news-more">LogBook 업데이트 안내에 {total} 있습니다.</p>' if len(items) > len(rows) else ""
    return '<ol class="news">' + "".join(rows) + "</ol>" + more


def asset_version(static_dir: Path = STATIC_DIR) -> str:
    """static 바로 아래 파일들의 내용 지문. 페이지가 /static/hero.js?v=<지문> 으로 불러, 고치면 주소가 바뀐다."""
    import hashlib

    digest = hashlib.sha1()
    try:
        for item in sorted(static_dir.iterdir()):
            if item.is_file():
                digest.update(item.name.encode("utf-8"))
                digest.update(item.read_bytes())
    except OSError:
        return "0"
    return digest.hexdigest()[:10]


class Page:
    """page.html 의 {{이름}} 자리를 채운다. 글꼴 CSS 와 틀은 처음 한 번 읽고, 버전 줄과 업데이트 목록만 요청마다 바꾼다."""

    def __init__(self, page_file: Path = PAGE_FILE, assets: Path = DIST_ASSETS, static_dir: Path = STATIC_DIR,
                 docs_dir: Path = DOCS_DIR):
        self.docs_dir = docs_dir
        text = page_file.read_text(encoding="utf-8")
        self.font = font_css(assets)
        self._template = (text.replace("{{FONT_CSS}}", self.font).replace("{{ASSET_V}}", asset_version(static_dir))
                          .replace("{{SITE_NAV_CSS}}", views.SITE_NAV_CSS))
        self.versions = VersionCache()
        self.updates = Fetched(parse_updates, {"total": 0, "items": [], "choices": []})
        self.news = Fetched(parse_news, {})
        self.status = StatusCache()

    def render(self, config: Config, user: dict | None = None, events: tuple[list[dict], list[dict]] | None = ([], [])) -> bytes:
        import html as _html

        version = self.versions.get(config.version_url)
        line = (f'최신 버전 <code>v{_html.escape(version)}</code><a class="chg" href="#updates">바뀐 점</a>'
                if version else "")
        news = render_updates(self.updates.get(config.updates_url))
        state = self.status.get()
        values = {
            "{{WB_VERSION_LINE}}": line, "{{WB_UPDATES}}": news, "{{LB_UPDATES}}": render_lb_updates(load_lb_notes()),
            "{{WB_NEWS}}": render_news(self.news.get(config.news_url)),
            "{{WB_STATUS}}": render_status(state.get("workbench"), "WorkBench"),
            "{{LB_STATUS}}": render_status(state.get("logbook"), "LogBook"),
            "{{CONTACT}}": render_contact(config.contact),
            **{f"{{{{MATERIALS:{name}}}}}": render_materials(config.materials, self.docs_dir, name)
               for name in (*MATERIAL_PROGRAMS, "Hi-TESS")},
            "{{DOWNLOADS}}": render_downloads(config.downloads, version),
            "{{SITE_NAV}}": views.site_nav(user, "/"),        # 다른 화면과 같은 메뉴(2026-12-08)
            "{{EVENTS}}": events_mod.render_home(events, events_mod.today()),   # 일정 구역(계획 86, None = 못 읽음)
            "{{NOTES_WRITE}}": (f'<p class="notes-w">{link}</p>' if (link := manual_notes.write_link(user)) else ""),   # 계획 88 입구
        }
        text = self._template
        for key, value in values.items():
            text = text.replace(key, value)
        return text.encode("utf-8")


def keep_saving(stats: "Stats", stop: threading.Event, every: float | None = None) -> None:
    while not stop.wait(STATS_SAVE_SEC if every is None else every):
        stats.save()
    stats.save()


def keep_fresh(page: "Page", config: Config, stop: threading.Event, every: float = REFRESH_SEC) -> None:
    """방문이 없어도 WorkBench 버전과 업데이트 목록을 주기적으로 다시 읽는다(2026-11-30).
    요청이 올 때만 읽으면, 버전을 올린 뒤 처음 들어온 사람은 어제 읽어 둔 옛 버전을 본다."""
    while not stop.wait(every):
        cfg = config.get()
        if cfg.version_url:
            page.versions.refresh(cfg.version_url)
        if cfg.updates_url:
            page.updates.refresh(cfg.updates_url)
        if cfg.news_url:
            page.news.refresh(cfg.news_url)
        if cfg.status:
            page.status.refresh(cfg.status)


# ── 접속 통계 ──────────────────────────────────────────────────────
STATS_FILE = REPO_ROOT / "backend" / "logs" / "portal" / "stats.json"   # git 밖(.gitignore 의 backend/logs/)
STATS_KEEP_DAYS = 400
STATS_SAVE_SEC = 30.0
# 세는 문(2026-12-04 /stats 재구성). 이름은 _count(go=…) 값 = portal.json redirects 이름 또는 화면 이름. (이름, 화면 이름, 세는 단위)
# 여기에 없는 이름도 세어지며 화면에는 '그 밖'으로 모인다(예전에는 wbnews, lbmanual 이 보이지 않았다)
STATS_DOORS = (
    ("프로그램", (("logbook", "LogBook", "넘긴 횟수"), ("download", "다운로드", "받기를 시작한 횟수"),
                 ("wbupdates", "WorkBench 업데이트 안내", "넘긴 횟수"), ("lbupdates", "LogBook 업데이트 안내", "화면을 연 횟수"),
                 ("lbmanual", "LogBook 설명서", "넘긴 횟수"), ("wbnews", "WorkBench 소식지", "넘긴 횟수"),
                 ("history", "개발 연대기", "넘긴 횟수"))),
    ("소통", (("board", "사용자 게시판", "목록을 연 횟수"), ("events", "일정", "목록을 연 횟수"))),
    ("연구실", (("lab", "연구실 전용", "화면을 연 횟수"), ("labops", "연구실 운영", "넘긴 횟수"),
                  ("strategy", "전략 지도", "화면을 연 횟수"), ("focus", "중점 과제 경과", "화면을 연 횟수"),
                  ("videos", "Hi-TESS 영상", "화면을 연 횟수"),
                  ("council", "협의체", "넘긴 횟수"))),
    ("자료", (("docs", "관련 자료", "자료를 연 횟수"), ("cases", "문제 해결 사례", "화면을 연 횟수"))),
)
STATS_COLUMNS = tuple((key, label) for _, doors in STATS_DOORS for key, label, _ in doors)   # 날짜별 표의 열
STATS_PERIODS = (7, 30, 90)
LEGACY_CLEAR_DAYS = 14             # 예전 주소(logbook.hd.com)가 이만큼 이어서 0 이면 정리해도 된다고 보인다


# ── 연구실 전용(/lab) ─────────────────────────────────────────────
# 전략 지도(E:\hitess-strategy-map 의 tools/build-portal.mjs 가 만든 한 파일 HTML). portal.json lab.strategy_file 로 바꿀 수 있다
FRAMED_STRATEGY_CSS = b"<style>.bar .logo img,.bar .logo b{display:none}</style>"
STREAM_MIN = 8 * 1024 * 1024       # 이보다 큰 그림, 영상, 자료는 통째로 읽지 않고 구간만 읽어 보낸다(_send_media)
STRATEGY_FILE = REPO_ROOT / "backend" / "logs" / "portal" / "strategy-map.html"   # git 밖(.gitignore 의 backend/logs/)
# 중점 과제 발행본(계획 90). Atlas 가 /api/lab/focus 로 보낸 묶음. git 밖: 공개 저장소에 과제 내용을 넣지 않는다. portal.json lab.focus_file 로 바꿀 수 있다
FOCUS_FILE = REPO_ROOT / "backend" / "logs" / "portal" / "focus.json"
FOCUS_DRAIN_MAX = 4 * 1024 * 1024   # 한도를 넘은 발행 본문도 이만큼까지는 읽고 버린 뒤 413 으로 답한다


def focus_path(lab: dict) -> Path:
    return Path(lab["focus_file"]) if lab.get("focus_file") else FOCUS_FILE

NAV_CACHE_SEC = 30.0               # 누구나 여는 화면의 메뉴용 신원 기억(초). LogBook 이 느려도 메인 페이지가 늦지 않게
NAV_TIMEOUT = 1.0                  # 그때 LogBook 에 묻는 시간 한도(초). 넘으면 메뉴만 접힌 채로 보인다
LAB_COOKIE = "hitess_portal"       # LogBook routers/portal_auth.py 가 남기는 쿠키(포트를 가리지 않아 80번도 받는다)
LAB_REASONS = {
    "unavailable": "이 PC 에서는 Windows 계정으로 자동 확인을 할 수 없습니다. 회사 도메인에 로그인한 사내 PC 에서 다시 열어 주세요.",
    "windows_account_not_employee": "사번 계정이 아닌 Windows 계정으로 로그인되어 있습니다.",
    "not_registered": "WorkBench 에 가입되지 않은 사번입니다. WorkBench 에 먼저 가입해 주세요.",
    "wb_inactive": "WorkBench 계정이 비활성 상태입니다.",
    "too_many_attempts": "확인 시도가 너무 많습니다. 잠시 뒤 다시 열어 주세요.",
    "windows_login_disabled": "지금은 Windows 계정 확인이 꺼져 있습니다.",
    "ok": "본인 확인은 됐지만 브라우저가 확인 쿠키를 받지 않았습니다. 브라우저의 쿠키 차단 설정을 확인해 주세요.",
}


def lab_allowed(user: dict, departments) -> bool:
    """연구실 전용에 들어갈 수 있는가: 소속이 연구실이거나 WorkBench 관리자(2026-12-10 사용자 결정 — 파견으로 소속이 바뀐
    관리자가 막히던 문제). 소속 밖은 wb_admin 이 명시적으로 참일 때만 연다 — 옛 whoami(wb_admin 없음)에서 is_admin(LogBook LV3)
    으로 대신하면 다른 부서 LV3 가 들어오므로 대신하지 않는다(협의체 입구의 호환 규칙과 다름, Codex 검토 2026-12-10).
    9095 연구실 운영(lab_ops/access.py require_lab_user)도 같은 기준이다."""
    if not departments:
        return False
    if str(user.get("department") or "").strip() in departments:
        return True
    return user.get("wb_admin") is True


def parse_lab(raw) -> dict:
    lab = raw if isinstance(raw, dict) else {}
    deps = lab.get("departments")
    login = lab.get("login") if isinstance(lab.get("login"), dict) else {}
    port = login.get("port")
    path = str(login.get("path") or "").strip("/")
    ops = lab.get("ops") if isinstance(lab.get("ops"), dict) else {}
    ops_port, ops_path = ops.get("port"), str(ops.get("path") or "").strip("/")
    out = {
        "departments": tuple(str(d).strip() for d in deps if str(d or "").strip()) if isinstance(deps, list) else (),
        "whoami_url": str(lab.get("whoami_url") or "").strip(),
        "login": {"port": port, "scheme": "http", "path": path}
        if isinstance(port, int) and 0 < port < 65536 and re.fullmatch(r"[A-Za-z0-9._~/-]*", path) else None,
        "council_url": str(lab.get("council_url") or "").strip(),
        # 80 — 연구실 운영 화면(9095 lab-ops/). 끝의 / 는 화면 주소의 일부라 붙인다
        "ops": {"port": ops_port, "scheme": "http", "path": ops_path + "/"}
        if isinstance(ops_port, int) and 0 < ops_port < 65536 and ops_path and re.fullmatch(r"[A-Za-z0-9._~/-]*", ops_path) else None,
        "strategy_file": str(lab.get("strategy_file") or "").strip(),   # 비면 STRATEGY_FILE
        "videos_dir": str(lab.get("videos_dir") or "").strip(),         # 87 — WorkBench 백엔드 Videos/(145 같은 PC). 비면 영상 화면이 안내만
        "focus_file": str(lab.get("focus_file") or "").strip(),         # 90 — 중점 과제 발행본. 비면 FOCUS_FILE
    }
    for key in ("whoami_url", "council_url"):
        if not re.fullmatch(r"https?://[^\s\"'<>]+", out[key]):
            out[key] = ""
    return out


BOARD_ERRORS = {"target": "대상을 골라 주세요.", "title_empty": "제목을 적어 주세요.", "title_too_long": "제목이 너무 깁니다.",
                "content_empty": "내용을 적어 주세요.", "content_too_long": "내용이 너무 깁니다(5,000자까지).",
                "image_count": f"그림과 파일은 한 번에 {board_mod.IMAGES_PER_POST}개까지 붙일 수 있습니다.",
                "image_too_big": f"그림 한 장은 {board_mod.IMAGE_MAX // (1024 * 1024)}MB 까지입니다.",
                "doc_too_big": f"PDF, CSV 한 파일은 {board_mod.DOC_MAX // (1024 * 1024)}MB 까지입니다.",
                "doc_locked": "DRM 으로 잠겼거나 확장자와 내용이 맞지 않는 PDF, CSV 입니다. 잠기지 않은 파일로 붙여 주세요.",
                "image_type": "그림(PNG, JPG, GIF, WEBP), PDF, CSV 파일만 붙일 수 있습니다."}
# 그림이나 PDF 를 붙인 게시판 양식(나머지는 64KB). 파일 하나의 최대(DOC_MAX)로 잡는다(2026-12-11)
BOARD_BODY_MAX = board_mod.IMAGES_PER_POST * max(board_mod.IMAGE_MAX, board_mod.DOC_MAX) + 1024 * 1024


def parse_multipart(content_type: str, raw: bytes, file_field: str = "images",
                    keep_empty: bool = False) -> tuple[dict, list[tuple[str, bytes]]]:
    """multipart/form-data → (글자 칸, [(파일 이름, 바이트)]). 파일은 이름이 file_field 인 칸만 받는다(게시판 images, 일정 files).
    keep_empty 면 이름이 있는 0바이트 파일도 넘긴다(일정: 조용히 빠지지 않고 '빈 파일' 오류로 알리게, Codex 검토).
    파일을 고르지 않은 칸(이름도 내용도 없음)은 어느 쪽이든 버린다."""
    from email.parser import BytesParser
    from email.policy import HTTP

    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + raw)
    form: dict = {}
    files: list[tuple[str, bytes]] = []
    if not msg.is_multipart():
        return form, files
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        data = part.get_payload(decode=True)
        if not isinstance(data, bytes):
            data = b""
        filename = part.get_filename()
        if filename is not None:
            if name == file_field and (data or (keep_empty and filename)):
                files.append((filename, data))
        elif name not in form:
            form[name] = data.decode("utf-8", errors="replace")
    return form, files


def register_member(url: str, employee_id: str, values: dict, timeout: float = 5.0) -> str:
    """WorkBench 에 가입 신청을 보낸다(POST /api/register, 인증 없음, 가입하면 승인 대기) → "ok" | "exists" | "down"."""
    import urllib.error
    import urllib.request

    data = json.dumps({"employee_id": employee_id, **values}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(65536)
    except urllib.error.HTTPError as exc:
        return "exists" if exc.code == 400 else "down"
    except Exception:  # noqa: BLE001 — WorkBench 가 꺼져 있음
        return "down"
    return "ok"


DOWNLOAD_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
FILENAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}")


def parse_downloads(raw) -> list[dict]:
    """portal.json downloads → [{id, title, desc, version, size, kind, url|path|text, filename, public}]. kind 는 redirect, file, text.
    public(참 값일 때만) = 회원 확인 없이 받는 항목."""
    out: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        ident, kind = str(item.get("id") or ""), str(item.get("kind") or "")
        row: dict = {"id": ident, "kind": kind, "title": str(item.get("title") or "").strip()[:60],
               "desc": str(item.get("desc") or "").strip()[:200], "version": str(item.get("version") or "").strip()[:20],
               "size": str(item.get("size") or "").strip()[:20], "filename": str(item.get("filename") or "").strip(),
               "public": item.get("public") is True}
        if not DOWNLOAD_ID_RE.fullmatch(ident) or not row["title"]:
            continue
        if kind == "redirect":
            spec = parse_redirects({"x": item.get("url")}).get("x")
            if not spec:
                continue
            row["url"] = spec
        elif kind == "file" and FILENAME_RE.fullmatch(row["filename"]) and str(item.get("path") or "").strip():
            row["path"] = str(item["path"]).strip()
        elif kind == "text" and FILENAME_RE.fullmatch(row["filename"]):
            row["text"] = str(item.get("text") or "")
        else:
            continue
        out.append(row)
    return out


DLHELP_BUTTON = ('<button type="button" class="dlhelp-open" data-dlhelp aria-haspopup="dialog">'
                 '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6"/><path d="M12 17.2h.01"/></svg>다운로드가 막힐 때</button>')


def render_downloads(items: list[dict], wb_version: str = "") -> str:
    import html as _html

    esc = _html.escape
    if not items:
        return ""
    rows = []
    for item in items:
        version = wb_version and f"v{wb_version}" if item["version"] == "auto" else item["version"]
        meta = " ".join(x for x in (esc(version or ""), esc(item["size"])) if x)
        # WorkBench 는 exe 라 회사 Chrome, Edge 가 다운로드를 멈춘다 → 메인 페이지의 안내 창을 여는 단추(page.html data-dlhelp)
        help_btn = DLHELP_BUTTON if item["id"] == "workbench" else ""
        rows.append(f'<tr><th scope="row">{esc(item["title"])}</th><td><span class="dl-desc">{esc(item["desc"])}</span>{help_btn}</td>'
                    f'<td class="dl-meta">{meta}</td><td class="dl-act"><a class="dl-go" href="/download/{esc(item["id"])}">다운로드</a></td></tr>')
    return ('<div class="dl-wrap"><table aria-labelledby="download-title"><thead><tr><th scope="col">프로그램</th><th scope="col">설명</th>'
            '<th scope="col">버전</th><th scope="col"><span class="sr">다운로드</span></th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


def fetch_identity(url: str, token: str, timeout: float = 3.0) -> tuple[str, dict | None]:
    """LogBook 에 쿠키 값의 주인을 묻는다 → ("ok", 사용자) | ("invalid", None) | ("down", None)."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, headers={"X-Portal-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(65536).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return ("invalid", None) if exc.code == 401 else ("down", None)
    except Exception:  # noqa: BLE001 — LogBook 이 꺼져 있음
        return "down", None
    return ("ok", data) if isinstance(data, dict) and data.get("employee_id") else ("invalid", None)


POST_ID_MAX = 2 ** 31            # 초안 API 의 글 번호 상한(그보다 큰 수는 없는 글)


def fetch_members(url: str, token: str, q: str = "", ids=(), timeout: float = 3.0) -> tuple[str, list[dict]]:
    """LogBook 회원 찾기(/api/portal/members, 2026-12-09) → ("ok", 사람들) | ("denied", []) | ("down", []).
    q = 이름, 사번, 부서 일부. ids = 사번 목록(그중 활성 회원만 돌아온다)."""
    import urllib.error
    import urllib.request
    from urllib.parse import urlencode

    if not url or not token:
        return "denied", []
    query = urlencode({"ids": ",".join(ids)} if ids else {"q": q})
    req = urllib.request.Request(f"{url}?{query}", headers={"X-Portal-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(262144).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return ("denied", []) if exc.code in (401, 403) else ("down", [])
    except Exception:  # noqa: BLE001 — LogBook 이 꺼져 있음
        return "down", []
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return "down", []
    out = [{"employee_id": str(r.get("employee_id") or ""), "name": str(r.get("name") or ""), "department": str(r.get("department") or "")}
           for r in rows if isinstance(r, dict) and r.get("employee_id")]
    return "ok", out


def read_cookie(header: str | None, name: str) -> str:
    for part in (header or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value.strip()
    return ""


class Stats:
    """날짜별 숫자만 센다(2026-11-30). 메인 페이지 열람, 문별 이동, 예전 주소(logbook.hd.com)로 온 요청, 서로 다른 PC 수.
    누가 왔는지는 모른다(로그인이 없다). IP 는 저장하지 않고, 그날의 무작위 소금과 섞은 해시로 중복만 가린 뒤
    날이 바뀌면 소금과 해시를 함께 버린다. 숫자는 STATS_SAVE_SEC 마다, 그리고 끝낼 때 파일에 쓴다."""

    def __init__(self, path: Path = STATS_FILE, today=None):
        self.path = path
        self._today = today or (lambda: time.strftime("%Y-%m-%d"))
        self._lock = threading.Lock()
        self._dirty = False
        self.days: dict[str, dict] = {}
        self._day, self._salt, self._seen = "", "", set()
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        days = data.get("days")
        if isinstance(days, dict):
            self.days = {d: v for d, v in days.items() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d)) and isinstance(v, dict)}
        today = data.get("today")
        if isinstance(today, dict) and today.get("date") == self._today():
            self._day, self._salt = today["date"], str(today.get("salt") or "")
            self._seen = {str(h) for h in today.get("seen") or [] if isinstance(h, str)}

    def _roll(self) -> dict:
        import secrets

        day = self._today()
        if day != self._day:
            self._day, self._salt, self._seen = day, secrets.token_hex(16), set()
        return self.days.setdefault(day, {"page": 0, "visitors": 0, "legacy": 0, "go": {}})

    def hit(self, ip: str, page: bool = False, go: str | None = None, legacy: bool = False) -> None:
        import hashlib

        with self._lock:
            row = self._roll()
            mark = hashlib.sha256((self._salt + "|" + (ip or "")).encode("utf-8")).hexdigest()[:16]
            if mark not in self._seen:
                self._seen.add(mark)
                row["visitors"] = int(row.get("visitors", 0)) + 1
            if page:
                row["page"] = int(row.get("page", 0)) + 1
            if legacy:
                row["legacy"] = int(row.get("legacy", 0)) + 1
            if go:
                gone = row.setdefault("go", {})
                gone[go] = int(gone.get(go, 0)) + 1
            self._dirty = True

    def save(self) -> None:
        with self._lock:
            if not self._dirty:
                return
            for old in sorted(self.days)[:-STATS_KEEP_DAYS]:
                del self.days[old]
            data = {"days": self.days, "today": {"date": self._day, "salt": self._salt, "seen": sorted(self._seen)}}
            self._dirty = False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            with self._lock:
                self._dirty = True
            print(f"WARNING: 접속 통계를 쓰지 못했습니다({type(exc).__name__}: {exc})", flush=True)

    def snapshot(self) -> tuple[str, dict[str, dict]]:
        """(오늘 날짜, 날짜별 숫자 사본)."""
        with self._lock:
            return self._today(), json.loads(json.dumps(self.days))

    def recent(self, n: int = 30) -> list[tuple[str, dict]]:
        with self._lock:
            return [(d, json.loads(json.dumps(self.days[d]))) for d in sorted(self.days, reverse=True)[:n]]


def stats_model(stats: Stats, days: int = 30, clock: str | None = None) -> dict:
    """/stats 화면의 숫자(2026-12-04 재구성). 빈 날은 0 으로 채우고, 첫 기록 전의 날은 '기록 전'으로 둔다.
    서로 다른 PC 는 하루 안에서만 가린 수라 여러 날을 더하지 않고 평균만 낸다(같은 PC 가 이틀 오면 2 가 된다)."""
    import datetime as dt

    today_s, data = stats.snapshot()
    today = dt.date.fromisoformat(today_s)
    first = min(data) if data else ""

    def day(d: "dt.date") -> dict:
        key = d.isoformat()
        row = data.get(key) or {}
        go = {str(k): int(v) for k, v in (row.get("go") or {}).items() if isinstance(v, (int, float))}
        return {"date": key, "wd": "월화수목금토일"[d.weekday()], "weekend": d.weekday() >= 5, "today": key == today_s,
                "before": not first or key < first, "visitors": int(row.get("visitors", 0)), "page": int(row.get("page", 0)),
                "legacy": int(row.get("legacy", 0)), "go": go}

    rows = [day(today - dt.timedelta(days=i)) for i in range(days - 1, -1, -1)]
    last14 = [day(today - dt.timedelta(days=i)) for i in range(14, 0, -1)]          # 오늘을 뺀 지난 14일

    def avg(rs: list[dict]):
        rs = [r for r in rs if not r["before"]]
        return round(sum(r["visitors"] for r in rs) / len(rs), 1) if rs else None

    counted = [r for r in rows if not r["before"]]
    known = {key for _, doors in STATS_DOORS for key, _, _ in doors}
    totals: dict[str, int] = {}
    for r in counted:
        for k, v in r["go"].items():
            totals[k] = totals.get(k, 0) + v
    groups = [(name, sorted(({"key": k, "label": label, "unit": unit, "n": totals.get(k, 0)} for k, label, unit in doors),
                             key=lambda x: -x["n"])) for name, doors in STATS_DOORS]
    other = sum(v for k, v in totals.items() if k not in known)
    if other:
        groups.append(("그 밖", [{"key": "other", "label": "그 밖의 짧은 주소", "unit": "넘긴 횟수", "n": other}]))
    legacy_days = sorted(d for d, r in data.items() if int((r or {}).get("legacy", 0)) > 0)
    last_legacy = legacy_days[-1] if legacy_days else ""
    since = last_legacy or first
    quiet = (today - dt.date.fromisoformat(since)).days if since else 0
    if last_legacy == today_s:
        quiet = 0
    return {
        "days": days, "today": today_s, "clock": clock or time.strftime("%H:%M"), "first": first, "rows": rows,
        "avg_last7": avg(last14[7:]), "avg_prev7": avg(last14[:7]), "avg_period": avg([r for r in rows if not r["today"]]),
        "today_visitors": rows[-1]["visitors"], "peak": max((r["visitors"] for r in rows), default=0),
        "groups": groups, "door_max": max([d["n"] for _, ds in groups for d in ds] + [0]),
        "legacy": {"week": sum(r["legacy"] for r in rows[-7:]), "last": last_legacy, "quiet": quiet,
                   "clear": bool(first) and quiet >= LEGACY_CLEAR_DAYS, "need": LEGACY_CLEAR_DAYS},
        "columns": STATS_COLUMNS,
    }


def board_model(board) -> dict:
    """/stats 의 게시판 처리 현황(관리자에게만). 제목과 작성자는 싣지 않는다."""
    import datetime as dt

    counts = board.counts()
    waiting = board.list(waiting=True, limit=500)
    oldest = None
    for r in waiting:
        since = max(str(r.get("created_at") or ""), str(r.get("last_reply_at") or ""))[:10]
        try:
            age = (dt.date.today() - dt.date.fromisoformat(since)).days
        except ValueError:
            continue
        oldest = age if oldest is None else max(oldest, age)
    return {"counts": counts, "waiting": counts.get("waiting", 0), "oldest": oldest, "statuses": board_mod.STATUSES}


def render_stats(stats: Stats, days: int = 30, font: str = "", board: dict | None = None, login_url: str = "",
                 clock: str | None = None, user: dict | None = None) -> bytes:
    """/stats — 숫자뿐이라 주소를 아는 사람은 누구나 본다(2026-11-30 사용자 결정). 게시판 현황(board)은 관리자에게만 넘긴다."""
    return views.stats_page(stats_model(stats, days, clock), font, board=board, login_url=login_url, user=user)


class PortalServer(ThreadingHTTPServer):
    allow_reuse_address = False      # ⚠ Windows 에서 켜면 남이 듣는 80번에 겹쳐 열린다
    daemon_threads = True
    config: Config

    def __init__(self, *args, **kwargs):
        self.stop = threading.Event()      # 포트를 못 열면 부모가 server_close 를 부르므로 먼저 만든다
        self.nav_cache: dict[str, tuple[float, dict | None]] = {}   # 쿠키 값 → (때, 사용자). Handler._nav_user
        super().__init__(*args, **kwargs)

    def server_close(self):
        self.stop.set()
        super().server_close()

    def server_bind(self):
        # Windows: 이 소켓을 연 뒤에는 다른 프로그램이 SO_REUSEADDR 로 겹쳐 열지 못하게(Codex 검토)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(port: int, host: str = "0.0.0.0", config: Config | None = None,
                page_file: Path = PAGE_FILE, assets: Path = DIST_ASSETS, static_dir: Path = STATIC_DIR,
                stats: Stats | None = None, docs_dir: Path = DOCS_DIR, board_store=None,
                mailer: "mailer_mod.Mailer | None" = None, cases_dir: Path | None = None, events_store=None,
                notes_dir: Path | None = None) -> PortalServer:
    config = (config or Config()).get()
    page = Page(page_file, assets, static_dir, docs_dir)
    page.versions.warm(config.version_url, wait=1.5)   # 첫 화면에도 버전과 목록이 보이게 잠깐 기다려 읽는다
    page.updates.warm(config.updates_url)
    page.news.warm(config.news_url, wait=1.5)
    if config.status:                                  # 첫 화면부터 상태가 보이게(최대 몇 초)
        warm = threading.Thread(target=page.status.refresh, args=(config.status,), daemon=True)
        warm.start()
        warm.join(4.0)
    handler = type("PortalHandler", (Handler,), {"config": config, "page": page, "assets": assets, "static_dir": static_dir,
                                                 "stats": stats, "board": board_store or board_mod.Board(),
                                                 "events": events_store or events_mod.Events(),
                                                 "mailer": mailer, "cases_dir": cases_dir or cases_mod.CASES_DIR,
                                                 "notes_dir": notes_dir or manual_notes.NOTES_DIR})
    server = PortalServer((host, port), handler)
    server.config = config
    threading.Thread(target=keep_fresh, args=(page, config, server.stop), daemon=True).start()
    if stats is not None:
        threading.Thread(target=keep_saving, args=(stats, server.stop), daemon=True).start()
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.portal", description="Hi-TESS 안내 페이지(80번)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args(argv)
    warned = False
    while True:
        try:
            stats = Stats()
            mailer = mailer_mod.Mailer()
            server = make_server(args.port, args.host, stats=stats, mailer=mailer)
            break
        except OSError as exc:
            if not warned:
                print(f"WARNING: 포트 {args.port} 을 열지 못했습니다({type(exc).__name__}: {exc}). "
                      f"{int(RETRY_SEC)}초마다 다시 시도합니다. LogBook backend\\.env 에 LOGBOOK_EXTRA_PORTS=80 이 있으면 빼세요",
                      flush=True)
                warned = True
            time.sleep(RETRY_SEC)
    names = ", ".join(f"/{n}" for n in server.config.redirects) or "없음"
    print(f"INFO: Hi-TESS 안내 페이지 포트 {args.port} 에서 받습니다(넘기기 {names})", flush=True)
    print(f"INFO: {mailer.describe()}", flush=True)
    mailer.start_checks()                 # 1분 뒤, 그다음 12시간마다 로그인 점검(메일은 보내지 않음)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        stats.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
