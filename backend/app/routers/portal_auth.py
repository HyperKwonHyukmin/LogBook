"""Hi-TESS 메인 페이지(app/portal)의 '연구실 전용' 본인 확인(2026-11-30).

메인 페이지(80번)에는 로그인이 없다. '연구실 전용'을 누르면 이 경로(9095)로 와서 Windows 계정 자동 로그인으로 본인을 확인하고,
서명한 쿠키(hitess_portal)를 남긴 뒤 메인 페이지로 돌려보낸다. 브라우저 쿠키는 포트를 가리지 않아 hitess.hd.com(80)도 이 쿠키를 받는다.
메인 페이지는 그 쿠키 값을 서버끼리 /api/portal/whoami 로 보내 이름, 부서, 관리자 여부를 받는다.

- 사번만 로그인(비밀번호 없음)은 쓰지 않는다. Windows 계정으로 확인된 사람만(남의 사번으로 연구실 화면에 들어오지 못하게).
- 세션 표(user_sessions)를 쓰지 않는다. 쿠키 = 사번.만료.서명(HMAC). 서명 열쇠는 API 프로세스가 뜰 때 새로 만든다 —
  API 를 다시 켜면 쿠키가 무효가 되고, 다음에 '연구실 전용'을 누를 때 Windows 자동 로그인으로 조용히 다시 받는다.
- Windows 계정 확인(협상, 횟수 제한)은 LogBook 로그인과 같은 windows_auth 를 쓴다. 다만 WorkBench 회원이 아니거나
  승인 대기여도 '본인 확인'은 끝난 것이므로 쿠키를 남긴다 — 메인 페이지가 가입 화면이나 '승인 대기' 안내로 보낼 수 있게(2026-11-30).
  회원이면 LogBook 로그인과 같은 auth.admit(행 맞추기, 로그인 횟수, 감사 기록)를 거친다.
- whoami 는 상태를 그때그때 WorkBench 사용자 표에서 다시 읽는다: member(활성), pending(가입했지만 승인 전), new(가입 안 함).
"""
import hashlib
import hmac
import re
import secrets
import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import login_page, models, wb_users, windows_auth
from ..config import settings
from ..database import get_db
from ..dependencies import client_ip, get_storage
from ..schemas import user_to_dict
from ..storage.paths import StoragePaths
from . import auth as auth_router

COOKIE = "hitess_portal"
HOSTS = ("hitess.hd.com", "10.14.42.145", "localhost", "127.0.0.1")   # 돌려보낼 메인 페이지 이름(첫째가 기본)
NEXTS = ("/lab", "/lab/council", "/lab/ops", "/lab/strategy", "/board", "/board/new", "/join",      # 돌려보낼 경로(열린 리다이렉트 방지)
         "/download/workbench", "/download/beam", "/download/serverip", "/lab/videos")
# 문제 해결 사례(계획 83)는 사례마다 주소가 있어 목록 대신 모양으로 받는다(/cases, /cases/<사례 id>)
NEXT_CASES = re.compile(r"/cases(/[0-9a-z][0-9a-z-]{0,39})?")
# Hi-TESS 일정(계획 86)의 관리자 화면(등록, 고치기). 보기는 누구나라 확인을 거치지 않는다
NEXT_EVENTS = re.compile(r"/events/(new|\d{1,9}/edit)")
# 중점 과제 경과(계획 90)는 과제마다 주소가 있다(/lab/focus, /lab/focus/<과제 id>). 받은 과제 주소로 돌아오게 모양으로 받는다
NEXT_FOCUS = re.compile(r"/lab/focus(/[0-9a-z][0-9a-z-]{0,39})?")
_KEY = secrets.token_bytes(32)

page_router = APIRouter(tags=["portal"])                 # /portal/login — SPA(mount_spa)보다 먼저 등록한다
router = APIRouter(prefix="/api/portal", tags=["portal"])


def _mac(body: str, key: bytes) -> str:
    return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def sign(employee_id: str, hours: float, now: float | None = None, key: bytes | None = None) -> str:
    body = f"{employee_id}.{int((now or time.time()) + hours * 3600)}"
    return f"{body}.{_mac(body, key or _KEY)}"


def verify(value: str, now: float | None = None, key: bytes | None = None) -> str | None:
    """맞으면 사번, 아니면 None(모양이 틀림, 서명이 틀림, 기한이 지남)."""
    parts = (value or "").strip().split(".")
    if len(parts) != 3 or not parts[1].isdigit():
        return None
    body = f"{parts[0]}.{parts[1]}"
    if not hmac.compare_digest(parts[2], _mac(body, key or _KEY)):
        return None
    if int(parts[1]) < (now or time.time()):
        return None
    return parts[0]


def portal_base(request: Request) -> str:
    host = (request.headers.get("host") or "").strip().lower()
    host = host.rsplit(":", 1)[0] if ":" in host and not host.startswith("[") else host
    return f"http://{host if host in HOSTS else HOSTS[0]}"


def windows_identity(request: Request) -> tuple[str, str]:
    """Negotiate 한 걸음 → 끝났으면 (사번, 상호 인증 토큰). auth._windows_admit 와 같은 순서와 횟수 제한이지만
    회원 확인(admit)은 하지 않는다. 실패는 auth.WindowsAuthFailed."""
    Failed = auth_router.WindowsAuthFailed
    if not windows_auth.enabled():
        raise Failed(404, "windows_login_disabled")
    ip = client_ip(request)
    conn_key = (ip, request.client.port if request.client else None)
    authorization = request.headers.get("authorization", "")
    limiter = windows_auth.login_attempt_limiter
    claimed = (windows_auth.employee_id_from_account(windows_auth.ntlm_claimed_account(authorization) or "")
               or windows_auth.unknown_key(ip))
    if authorization and limiter.is_blocked(claimed, ip):
        raise Failed(429, "too_many_attempts")
    step = windows_auth.negotiate_sessions.step(conn_key, authorization)
    if step.kind in ("challenge", "continue"):
        header = f"Negotiate {step.out_token}" if step.out_token else "Negotiate"
        raise Failed(401, "negotiate", {"WWW-Authenticate": header})
    if step.kind == "error":
        limiter.record_failure(claimed, ip)
        raise Failed(401, "windows_auth_failed")
    employee_id = windows_auth.employee_id_from_account(step.account)
    if not employee_id:
        raise Failed(403, "windows_account_not_employee")
    limiter.reset(employee_id)
    return employee_id, step.out_token


@page_router.get("/portal/login", include_in_schema=False)
def portal_login(request: Request, next: str | None = Query(default=None, max_length=64),
                 db: Session = Depends(get_db), storage: StoragePaths = Depends(get_storage)):
    base = portal_base(request)
    target = next if next and (next in NEXTS or NEXT_CASES.fullmatch(next) or NEXT_EVENTS.fullmatch(next) or NEXT_FOCUS.fullmatch(next)) else "/lab"
    try:
        employee_id, out_token = windows_identity(request)
        try:
            wb = wb_users.fetch(db, employee_id)
        except wb_users.WbUnavailable:
            raise auth_router.WindowsAuthFailed(503, "wb_unavailable")
        if wb is not None and wb.is_active:      # 회원이면 LogBook 로그인과 같은 절차(행 맞추기, 감사 기록)
            try:
                auth_router.admit(db, storage, employee_id, client_ip(request))
            except HTTPException as exc:
                raise auth_router.WindowsAuthFailed(exc.status_code, exc.detail if isinstance(exc.detail, str) else "login_failed")
    except auth_router.WindowsAuthFailed as exc:
        # 401 도전(negotiate)이면 브라우저가 Windows 계정을 보내 다시 온다. 못 보내면 본문이 메인 페이지로 돌려보낸다
        reason = "unavailable" if exc.reason == "negotiate" else exc.reason
        return login_page.redirect_page(f"{base}{target}?login={quote(reason)}", exc.status, exc.headers)
    headers = dict(login_page.HEADERS)
    if out_token:
        headers["WWW-Authenticate"] = f"Negotiate {out_token}"
    # ?login=ok — 돌아간 /lab 이 쿠키를 못 받았으면(브라우저가 쿠키를 막음) 다시 이리로 보내지 않고 안내로 끝낸다(Codex 검토)
    resp = RedirectResponse(base + target + "?login=ok", status_code=302, headers=headers)
    resp.set_cookie(COOKIE, sign(employee_id, settings.session_hours), max_age=int(settings.session_hours * 3600),
                    httponly=True, samesite="lax", path="/")
    return resp


@router.get("/whoami")
def whoami(x_portal_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """메인 페이지가 서버끼리 부른다. 쿠키 값(X-Portal-Token)이 맞으면 상태(member, pending, new)와 이름, 부서, 등급."""
    employee_id = verify(x_portal_token or "")
    if not employee_id:
        raise HTTPException(status_code=401, detail="portal_token_invalid")
    try:
        wb = wb_users.fetch(db, employee_id)
    except wb_users.WbUnavailable:
        raise HTTPException(status_code=503, detail="wb_unavailable")
    if wb is None:
        return {"employee_id": employee_id, "state": "new", "name": "", "department": "", "level": 0, "is_admin": False}
    if not wb.is_active:
        return {"employee_id": employee_id, "state": "pending", "name": wb.name or "", "department": wb.department or "",
                "level": 0, "is_admin": False}
    user = db.query(models.User).filter_by(employee_id=employee_id).first()
    if user is None or user.status != "active":
        # WorkBench 회원인데 LogBook 행이 없거나 막힘: 등급은 WorkBench 관리자 여부만 본다
        if user is not None and user.status != "active":
            raise HTTPException(status_code=401, detail="portal_user_inactive")
        return {"employee_id": employee_id, "state": "member", "name": wb.name or "", "department": wb.department or "",
                "level": 3 if wb.is_admin else 1, "is_admin": bool(wb.is_admin), "wb_admin": bool(wb.is_admin)}
    out = user_to_dict(user)
    # wb_admin = WorkBench 관리자 여부(2026-12-07). is_admin 은 LogBook LV3 라서, WorkBench 가 지키는 화면(협의체 /council/)의
    # 입구는 wb_admin 으로 판단한다
    return ({"state": "member"} | {key: out[key] for key in ("employee_id", "name", "department", "level", "is_admin")}
            | {"wb_admin": bool(wb.is_admin)})


MEMBER_LIMIT = 15      # 참조 고르기 한 번에 보이는 사람 수
MEMBER_IDS_MAX = 30     # 게시판 답변 참조 상한(board.CC_MAX)과 같게(2026-12-09 에 5명에서 30명으로 풀며 같이 올림)


@router.get("/members")
def members(q: str = Query(default="", max_length=40), ids: str = Query(default="", max_length=800),
            x_portal_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """게시판 답변의 참조 고르기(2026-12-09). 메인 페이지(게시판)가 서버끼리 부른다. 관리자(whoami is_admin)만.

    q = 이름, 사번, 부서의 일부 → WorkBench 활성 회원 최대 15명(이름 순). ids = 쉼표로 나눈 사번 → 그중 활성 회원만
    (답변을 저장하기 전에 고른 사람이 아직 회원인지 확인). 메일 주소는 여기서 주지 않는다 — 메인 페이지가 보낼 때 사번으로
    사내 주소록에서 찾는다(mailer.resolve_email)."""
    me = whoami(x_portal_token, db)
    if me.get("state") != "member" or not me.get("is_admin"):
        raise HTTPException(status_code=403, detail="admin_required")
    try:
        if ids.strip():
            want = [e.strip().upper() for e in ids.split(",") if e.strip()][:MEMBER_IDS_MAX]
            found = wb_users.fetch_many(db, want)
            rows = [found[e] for e in want if e in found and found[e].is_active]
        else:
            rows = wb_users.list_active(db, q, limit=MEMBER_LIMIT) if q.strip() else []
    except wb_users.WbUnavailable:
        raise HTTPException(status_code=503, detail="wb_unavailable")
    return {"rows": [{"employee_id": u.employee_id, "name": u.name or u.employee_id, "department": u.department or ""}
                     for u in rows]}
