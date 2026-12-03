"""DB 기반 세션 토큰. WorkBench sessions.py 를 이식했다.

매 요청마다 계정이 여전히 active 인지 확인한다 — 관리자가 비활성화하면 이미 발급된
세션도 즉시 무효가 된다.
"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from . import models

# 76 — 세션이 어느 길로 들어왔는지. 사번만 로그인은 비밀번호가 없어 남의 사번으로도 들어오므로,
# 평문 개인 기록(LeaderBoard)은 본인 확인을 거친 길(Windows 계정, WorkBench 자동 로그인)만 연다.
# 예전 세션은 빈 값(NULL) — 확인된 길로 치지 않는다(다시 로그인하면 채워진다).
LOGIN_EMPLOYEE_ID = "employee_id"     # POST /api/auth/login
LOGIN_WINDOWS = "windows"             # /auth/windows, POST /api/auth/windows
LOGIN_WORKBENCH_SSO = "workbench_sso"  # /sso
LOGIN_METHODS = (LOGIN_EMPLOYEE_ID, LOGIN_WINDOWS, LOGIN_WORKBENCH_SSO)


def create(db: Session, employee_id: str, *, hours: int, method: str, wb_ref: str | None = None,
           expires_at: datetime | None = None) -> str:
    """세션 하나를 만든다. method = 들어온 길(LOGIN_METHODS, 76).
    18 — WorkBench 자동 로그인은 wb_ref(WorkBench 세션 연결 고리)를 남기고,
    만료를 WorkBench 세션 만료(expires_at)보다 늦지 않게 자른다(지금+hours 와 expires_at 중 이른 쪽)."""
    if method not in LOGIN_METHODS:
        raise ValueError(f"unknown login method: {method}")
    token = str(uuid.uuid4())
    now = datetime.now()
    expires = now + timedelta(hours=hours)
    if expires_at is not None and expires_at < expires:
        expires = expires_at
    db.add(models.UserSession(token=token, employee_id=employee_id, created_at=now, expires_at=expires,
                              wb_ref=wb_ref, login_method=method))
    db.commit()
    return token


def resolve(db: Session, token: str) -> str | None:
    s = db.get(models.UserSession, token)
    if s is None:
        return None
    user = db.query(models.User).filter_by(employee_id=s.employee_id).first()
    if datetime.now() > s.expires_at or user is None or user.status != "active":
        db.delete(s)
        db.commit()
        return None
    return s.employee_id


def login_method(db: Session, token: str) -> str | None:
    """76 — 그 세션이 들어온 길. 없는 토큰이나 예전 세션은 None. 유효성은 resolve(require_auth)가 먼저 본다."""
    s = db.get(models.UserSession, token)
    return s.login_method if s is not None else None


def revoke(db: Session, token: str) -> None:
    s = db.get(models.UserSession, token)
    if s is not None:
        db.delete(s)
        db.commit()


def revoke_wb_ref(db: Session, wb_ref: str) -> int:
    """18 — WorkBench 에서 로그아웃한 세션(wb_ref)으로 만든 LogBook 세션을 모두 지운다. 지운 수."""
    deleted = db.query(models.UserSession).filter_by(wb_ref=wb_ref).delete(synchronize_session=False)
    db.commit()
    return deleted


def revoke_all(db: Session, employee_id: str) -> int:
    deleted = db.query(models.UserSession).filter_by(employee_id=employee_id).delete(
        synchronize_session=False
    )
    db.commit()
    return deleted
