"""80 — 연구실 운영의 본인 확인과 권한.

본인 확인은 메인 페이지 '연구실 전용'과 같은 쿠키(hitess_portal, routers/portal_auth.py 가 Windows 계정 확인 뒤 남김)만 쓴다.
사번만 로그인(LogBook 세션)으로는 열지 않는다. 메인 페이지(80)가 넘겨 줄 때 소속을 확인하지만, 9095 주소로 바로 올 수도 있으니
여기서도 다시 확인한다.

- 보기: WorkBench 활성 회원 + 소속이 portal.json lab.departments 중 하나(연구실 전원, 2026-12-04 사용자 결정),
  또는 WorkBench 관리자(파견으로 소속이 바뀐 관리자, 2026-12-10 사용자 결정 — 메인 페이지 portal/server.py lab_allowed 와 같은 기준).
- 올리기와 편집: portal.json lab.ops_editors 에 적은 사번만(LV3 는 Hi-TESS 관리자 등급이라 연구실 팀장과 다르다).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import models, wb_users
from ..database import get_db
from ..routers import portal_auth

log = logging.getLogger(__name__)
CONFIG_FILE = Path(__file__).resolve().parents[1] / "portal" / "portal.json"
_cache: dict = {"mtime": None, "value": None}


def lab_config(path: Path | None = None) -> dict:
    """portal.json lab → {"departments": (...), "editors": frozenset(사번 대문자)}. 고친 시각이 바뀌면 다시 읽는다."""
    p = path or CONFIG_FILE
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return {"departments": (), "editors": frozenset()}
    if path is None and _cache["mtime"] == mtime and _cache["value"] is not None:
        return _cache["value"]
    try:
        lab = json.loads(p.read_text(encoding="utf-8")).get("lab") or {}
    except (OSError, ValueError, AttributeError):
        log.warning("portal.json 을 읽지 못했습니다(연구실 운영)", exc_info=True)
        return _cache["value"] or {"departments": (), "editors": frozenset()}
    deps = lab.get("departments") if isinstance(lab.get("departments"), list) else []
    eds = lab.get("ops_editors") if isinstance(lab.get("ops_editors"), list) else []
    value = {"departments": tuple(str(d).strip() for d in deps if str(d or "").strip()),
             "editors": frozenset(str(e).strip().upper() for e in eds if str(e or "").strip())}
    if path is None:
        _cache.update(mtime=mtime, value=value)
    return value


@dataclass(frozen=True)
class LabUser:
    employee_id: str
    name: str
    department: str
    can_edit: bool
    wb_admin: bool = False      # 사이트 메뉴의 협의체 항목(WorkBench 관리자만, 2026-12-08)
    is_admin: bool = False      # 사이트 메뉴의 문제 해결 사례(LogBook LV3 와 같은 기준, portal_auth.whoami)


def require_lab_user(request: Request, db: Session = Depends(get_db)) -> LabUser:
    employee_id = portal_auth.verify(request.cookies.get(portal_auth.COOKIE) or "")
    if not employee_id:
        raise HTTPException(status_code=401, detail="lab_login_required")
    employee_id = employee_id.strip().upper()
    try:
        wb = wb_users.fetch(db, employee_id)
    except wb_users.WbUnavailable:
        raise HTTPException(status_code=503, detail="wb_unavailable")
    if wb is None or not wb.is_active:
        raise HTTPException(status_code=403, detail="lab_not_member")
    user = db.query(models.User).filter_by(employee_id=employee_id).first()
    if user is not None and user.status == "disabled":
        raise HTTPException(status_code=403, detail="lab_not_member")
    cfg = lab_config()
    department = (wb.department or "").strip()
    if not cfg["departments"] or (department not in cfg["departments"] and not wb.is_admin):
        raise HTTPException(status_code=403, detail="lab_not_lab_member")
    # 관리자 판단은 메인 페이지 whoami 와 같다: LogBook 행이 있으면 실효 등급 3, 없으면 WorkBench 관리자 여부
    from ..access import level_of    # 순환 import 를 피해 여기서

    admin = level_of(user) >= 3 if user is not None else bool(wb.is_admin)
    return LabUser(employee_id=employee_id, name=wb.name or "", department=department,
                   can_edit=employee_id in cfg["editors"], wb_admin=bool(wb.is_admin), is_admin=admin)


def require_lab_editor(user: LabUser = Depends(require_lab_user)) -> LabUser:
    if not user.can_edit:
        raise HTTPException(status_code=403, detail="lab_editor_only")
    return user
