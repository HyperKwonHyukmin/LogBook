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
RESERVED = {"assets", "healthz", "static", "stats"}
# /static/ 아래에서 내주는 이름(폴더는 한 단까지). 점으로 시작하는 이름, 역슬래시, 상위 폴더(..)는 여기서 걸러진다
STATIC_RE = re.compile(r"(?:[a-z0-9][a-z0-9._-]*/)?[a-z0-9][A-Za-z0-9._-]*\.(js|css|svg|png|webp|woff2)")
STATIC_TYPES = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8", "svg": "image/svg+xml",
                "png": "image/png", "webp": "image/webp", "woff2": "font/woff2"}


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
        self._mtime: float | None = None
        self._lock = threading.Lock()
        self.redirects: dict[str, dict] = {}
        self.legacy: dict[str, dict] = {}         # 예전 호스트 이름 → 통째로 넘길 곳(logbook.hd.com → 9095)
        self.hosts: tuple[str, ...] = DEFAULT_HOSTS
        self.version_url: str = ""
        self.updates_url: str = ""               # WorkBench 업데이트 안내 목록(JSON)
        self.news_url: str = ""                  # WorkBench 웹 소식지 호 목록(JSON)
        self.status: dict[str, list[tuple[str, str]]] = {}   # 서비스 이름 → [(검사 종류, 주소)]
        self.contact: dict[str, str] = {}        # 처음 쓰는 분께 안내의 문의처(빈 값이면 줄을 숨긴다)

    def get(self) -> "Config":
        try:
            mtime = self.path.stat().st_mtime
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
                except (OSError, ValueError, TypeError, AttributeError) as exc:
                    print(f"WARNING: {self.path.name} 을 읽지 못했습니다({type(exc).__name__}: {exc}). 직전 설정을 씁니다", flush=True)
                self._mtime = mtime
        return self


HOST_RE = re.compile(r"[A-Za-z0-9.-]{1,253}")


def host_name(header: str | None) -> str:
    """Host 머리에서 포트를 뗀 소문자 이름(믿을 수 없는 값 — 목록과 견줄 때만 쓴다)."""
    host = (header or "").strip().lower()
    return host.rsplit(":", 1)[0] if ":" in host and not host.startswith("[") else host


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
        css_files = sorted(assets.glob("index-*.css"))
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
    sys_version = ""
    config: Config
    page: Page
    stats: Stats | None = None
    assets: Path = DIST_ASSETS
    static_dir: Path = STATIC_DIR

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
            self._count(legacy=True)
            return self._redirect(target_url(legacy, host, path.lstrip("/"), query))
        if path in ("/", "/index.html"):
            if send_body:
                self._count(page=True)
            body = self.page.render(self.config.get())
            return self._send(HTTPStatus.OK, body, "text/html; charset=utf-8", send_body, "no-cache")
        if path == "/stats":
            body = render_stats(self.stats, font=self.page.font) if self.stats is not None else b"stats off"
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
    return (f'<span class="svc {state}" title="{name} 서버 상태(1분마다 확인)"><i aria-hidden="true"></i>'
            f'<span class="sr">{name} 서버 </span>{STATUS_LABEL[state]}</span>')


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
UPDATE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")


def parse_updates(data) -> dict:
    """WorkBench 업데이트 안내(9091 /updates/updates.json) → {"total": 건수, "items": 최근 몇 건}.
    남의 서버가 준 값이라 모양을 확인하고 길이를 자른다(화면에 넣을 때 한 번 더 이스케이프한다)."""
    entries = data.get("entries") if isinstance(data, dict) else None
    items: list[dict] = []
    total = 0
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        ident, date, title = str(entry.get("id") or ""), str(entry.get("date") or ""), str(entry.get("title") or "").strip()
        if not UPDATE_ID_RE.fullmatch(ident) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not title:
            continue
        total += 1
        if len(items) < UPDATES_SHOWN:
            items.append({"id": ident, "date": date, "title": title[:120],
                          "app": str(entry.get("app") or "").strip()[:60],
                          "summary": str(entry.get("summary") or "").strip()[:240]})
    return {"total": total, "items": items}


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

    def __init__(self, page_file: Path = PAGE_FILE, assets: Path = DIST_ASSETS, static_dir: Path = STATIC_DIR):
        text = page_file.read_text(encoding="utf-8")
        self.font = font_css(assets)
        self._template = text.replace("{{FONT_CSS}}", self.font).replace("{{ASSET_V}}", asset_version(static_dir))
        self.versions = VersionCache()
        self.updates = Fetched(parse_updates, {"total": 0, "items": []})
        self.news = Fetched(parse_news, {})
        self.status = StatusCache()

    def render(self, config: Config) -> bytes:
        import html as _html

        version = self.versions.get(config.version_url)
        line = f'최신 버전 <code>v{_html.escape(version)}</code>' if version else ""
        news = render_updates(self.updates.get(config.updates_url))
        state = self.status.get()
        values = {
            "{{WB_VERSION_LINE}}": line, "{{WB_UPDATES}}": news,
            "{{WB_NEWS}}": render_news(self.news.get(config.news_url)),
            "{{WB_STATUS}}": render_status(state.get("workbench"), "WorkBench"),
            "{{LB_STATUS}}": render_status(state.get("logbook"), "LogBook"),
            "{{CONTACT}}": render_contact(config.contact),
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
# 세는 문. 이름은 portal.json redirects 의 이름과 같다(화면의 열 이름은 STATS_COLUMNS)
STATS_COLUMNS = (("logbook", "LogBook"), ("wbdownload", "WorkBench 내려받기"), ("wbupdates", "업데이트 안내"),
                 ("council", "협의체"))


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

    def recent(self, n: int = 30) -> list[tuple[str, dict]]:
        with self._lock:
            return [(d, json.loads(json.dumps(self.days[d]))) for d in sorted(self.days, reverse=True)[:n]]


def render_stats(stats: Stats, days: int = 30, font: str = "") -> bytes:
    """/stats — 최근 30일 표 한 장. 숫자뿐이라 주소를 아는 사람은 누구나 본다(2026-11-30 사용자 결정)."""
    rows = stats.recent(days)
    cols = [("page", "메인 페이지 열람"), ("visitors", "서로 다른 PC")] + [("go:" + k, v) for k, v in STATS_COLUMNS] + [("legacy", "예전 주소")]

    def cell(row: dict, key: str) -> int:
        if key.startswith("go:"):
            return int((row.get("go") or {}).get(key[3:], 0))
        return int(row.get(key, 0))

    head = "".join(f"<th scope=\"col\">{label}</th>" for _, label in cols)
    body = "".join("<tr><th scope=\"row\">" + day + "</th>" + "".join(f"<td>{cell(row, k):,}</td>" for k, _ in cols) + "</tr>"
                   for day, row in rows)
    total = "".join(f"<td>{sum(cell(r, k) for _, r in rows):,}</td>" for k, _ in cols)
    if not rows:
        body = f"<tr><td colspan=\"{len(cols) + 1}\" class=\"none\">아직 기록이 없습니다.</td></tr>"
    html_text = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hi-TESS 접속 통계</title><link rel="icon" href="/favicon.png" type="image/png"><meta name="robots" content="noindex">
<style>
{font}
body{{margin:0;font-family:"Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif;color:#13171C;background:#FAFCFF;word-break:keep-all}}
main{{max-width:1080px;margin:0 auto;padding:48px 32px 64px}}
a{{color:#002554}}
h1{{margin:0;font-size:28px;font-weight:600;letter-spacing:-.02em}}
p{{margin:10px 0 0;font-size:14.5px;line-height:1.7;color:#4E5359}}
.wrap{{margin-top:28px;overflow-x:auto;border:1px solid #E0E5EC;border-radius:8px;background:#fff}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{padding:11px 14px;border-bottom:1px solid #E0E5EC;text-align:right;white-space:nowrap}}
thead th{{background:#F5F8FD;font-size:12.5px;font-weight:500;color:#4E5359}}
th[scope=row],thead th:first-child{{text-align:left}}
th[scope=row],td{{font-family:"JetBrains Mono",Consolas,monospace;font-variant-numeric:tabular-nums slashed-zero}}
th[scope=row]{{font-weight:500;color:#383C42}}
tfoot td,tfoot th{{font-weight:600;background:#F5F8FD;border-bottom:0}}
.none{{text-align:center;color:#686D74;font-family:inherit}}
</style></head><body><main>
<h1>Hi-TESS 접속 통계</h1>
<p>hitess.hd.com 을 거쳐 간 횟수입니다(최근 {days}일). 누가 들어왔는지는 기록하지 않고, 서로 다른 PC 는 그날 하루 안에서만 가려 셉니다.
'예전 주소'는 logbook.hd.com 으로 들어와 LogBook 으로 넘긴 횟수로, 0 에 가까워지면 예전 이름을 정리할 수 있습니다.
LogBook 안의 활동과 WorkBench 내려받기 횟수는 각 프로그램의 통계에서 봅니다.</p>
<div class="wrap"><table><thead><tr><th scope="col">날짜</th>{head}</tr></thead><tbody>{body}</tbody>
<tfoot><tr><th scope="row">합계</th>{total}</tr></tfoot></table></div>
<p><a href="/">Hi-TESS 첫 화면으로</a></p>
</main></body></html>"""
    return html_text.encode("utf-8")


class PortalServer(ThreadingHTTPServer):
    allow_reuse_address = False      # ⚠ Windows 에서 켜면 남이 듣는 80번에 겹쳐 열린다
    daemon_threads = True
    config: Config

    def __init__(self, *args, **kwargs):
        self.stop = threading.Event()      # 포트를 못 열면 부모가 server_close 를 부르므로 먼저 만든다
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
                stats: Stats | None = None) -> PortalServer:
    config = (config or Config()).get()
    page = Page(page_file, assets, static_dir)
    page.versions.warm(config.version_url, wait=1.5)   # 첫 화면에도 버전과 목록이 보이게 잠깐 기다려 읽는다
    page.updates.warm(config.updates_url)
    page.news.warm(config.news_url, wait=1.5)
    if config.status:                                  # 첫 화면부터 상태가 보이게(최대 몇 초)
        warm = threading.Thread(target=page.status.refresh, args=(config.status,), daemon=True)
        warm.start()
        warm.join(4.0)
    handler = type("PortalHandler", (Handler,), {"config": config, "page": page, "assets": assets, "static_dir": static_dir,
                                                 "stats": stats})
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
            server = make_server(args.port, args.host, stats=stats)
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
