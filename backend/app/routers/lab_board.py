"""80(76 을 합침) — 연구실 운영 기록 API(/api/lab-ops/board). 옛 LeaderBoard(E:\\LeaderBoard) 의 /api/ops 를 옮겼다.

- 암호화를 없앴다(76 M1, 2026-11-30 사용자 결정). 기록은 평문 JSON, 첨부도 평문 파일. 서버, DB, 공유 폴더 관리자는 내용을 볼 수 있다.
- 본인 확인은 연구실 운영과 같은 쿠키(hitess_portal, Windows 계정 확인) + 연구실 소속(lab_ops/access.py). 사번만 로그인으로는 열리지 않는다(76 M3 을 이 쿠키가 채운다).
- 기록을 쓰는 사람 = portal.json lab.ops_editors. 기록은 주인만 쓰고, 주인이 고른 연구실 사번만 읽기 전용으로 본다(76 M5).
- 동시 편집: 기록마다 rev. 보낸 rev 가 지금 값과 다르면 409 와 지금 값을 돌려준다(조건부 UPDATE).
⚠ 로그와 감사 기록에 기록 내용과 파일 이름을 남기지 않는다(사번, 번호, 크기, 상태 코드만).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..dependencies import get_storage
from ..lab_ops.access import LabUser, lab_config, require_lab_user
from ..storage.paths import StoragePaths

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/lab-ops/board", tags=["lab-ops"])

MAX_RECORD_BYTES = 1024 * 1024
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_IMPORT_BYTES = 64 * 1024 * 1024
_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_DRM_MAGIC = b"HHIDRMC"
_IMPORT_LOCK = threading.Lock()     # '0건일 때만 옮기기' 검사와 넣기를 한 번에 하나로(API 는 한 프로세스)


def _commit(db: Session) -> None:
    """SQLAlchemy 오류 문구에는 넣으려던 값(기록 내용)이 들어 있다. 종류만 로그에 남기고 고정 문구로 바꾼다.
    IntegrityError 는 부른 곳이 409 로 바꾸므로 그대로 올린다."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    except SQLAlchemyError as error:
        db.rollback()
        log.error("lab board db error: %s", type(error).__name__)
        raise HTTPException(status_code=500, detail="save_failed") from None


# ── 도우미 ───────────────────────────────────────────────────────────────

async def _json_body(request: Request, limit: int) -> dict:
    """크기를 먼저 보고 JSON 객체 하나를 읽는다."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(status_code=413, detail="too_large")
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(status_code=413, detail="too_large")
        chunks.append(chunk)
    try:
        body = json.loads(b"".join(chunks))
    except ValueError:
        raise HTTPException(status_code=422, detail="not_json") from None
    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="bad_shape")
    return body


def _check_id(value: str) -> str:
    if not _UUID_RE.fullmatch(value or ""):
        raise HTTPException(status_code=422, detail="bad_id")
    return value


def _rev(value, default=None) -> int:
    value = default if value is None else value
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise HTTPException(status_code=422, detail="bad_rev")
    return value


def _dump(data) -> str:
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="data_not_object")
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(text.encode("utf-8")) > MAX_RECORD_BYTES:
        raise HTTPException(status_code=413, detail="record_too_large")
    return text


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def _record_out(row: models.LabBoardRecord) -> dict:
    return {"id": row.id, "data": json.loads(row.data) if row.data else None, "rev": row.rev, "updated_at": _iso(row.updated_at)}


def _record(db: Session, owner: str, record_id: str) -> models.LabBoardRecord | None:
    return db.query(models.LabBoardRecord).filter_by(owner_employee_id=owner, id=record_id).first()


def _conflict(row: models.LabBoardRecord) -> HTTPException:
    return HTTPException(status_code=409, detail={
        "code": "conflict",
        "message": "다른 곳에서 먼저 고쳤습니다. 지금 값을 확인한 뒤 다시 저장하세요.",
        "current": None if row.deleted_at else _record_out(row),
        "deleted": row.deleted_at is not None,
    })


def _folder(storage: StoragePaths, owner: str) -> Path:
    return Path(storage.system) / "lab_ops" / "board" / owner


def _file_path(storage: StoragePaths, owner: str, file_id: str) -> Path:
    """DB 를 믿지 않고 주인과 번호로 다시 만든다(번호는 이미 UUID 로 걸렀다)."""
    folder = _folder(storage, owner).resolve()
    target = (folder / f"{file_id}.bin").resolve()
    if target.parent != folder:
        raise HTTPException(status_code=404, detail="file_not_found")
    return target


def require_writer(user: LabUser = Depends(require_lab_user)) -> LabUser:
    if not user.can_edit:
        raise HTTPException(status_code=403, detail="board_writer_only")
    return user


def _lab_people(db: Session, exclude: str) -> list[dict]:
    """보기 공유로 고를 수 있는 사람: LogBook 사용자 중 활성이고 소속이 연구실(portal.json lab.departments)."""
    deps = lab_config()["departments"]
    if not deps:
        return []
    rows = (db.query(models.User).filter(models.User.status == "active", models.User.department.in_(deps))
            .order_by(models.User.name).all())
    return [{"employee_id": u.employee_id, "name": u.name} for u in rows if u.employee_id != exclude]


def _names(db: Session, ids) -> dict[str, str]:
    ids = list(ids)
    if not ids:
        return {}
    return {u.employee_id: u.name for u in db.query(models.User).filter(models.User.employee_id.in_(ids)).all()}


def _granted_owners(db: Session, viewer: str) -> list[str]:
    """나에게 보기를 허용했고 지금도 기록을 쓸 수 있는(편집자) 주인들."""
    editors = lab_config()["editors"]
    rows = db.query(models.LabBoardShare).filter_by(viewer_employee_id=viewer).all()
    return sorted(r.owner_employee_id for r in rows if r.owner_employee_id in editors and r.owner_employee_id != viewer)


# ── 입구 ─────────────────────────────────────────────────────────────────

@router.get("/access")
def access(user: LabUser = Depends(require_lab_user), db: Session = Depends(get_db)):
    owners = _granted_owners(db, user.employee_id)
    names = _names(db, owners)
    return {"can_write": user.can_edit, "employee_id": user.employee_id, "name": user.name,
            "shared": [{"employee_id": o, "name": names.get(o, "")} for o in owners]}


# ── 기록 ─────────────────────────────────────────────────────────────────

def _list(db: Session, owner: str) -> dict:
    rows = (db.query(models.LabBoardRecord).filter(models.LabBoardRecord.owner_employee_id == owner,
                                                    models.LabBoardRecord.deleted_at.is_(None))
            .order_by(models.LabBoardRecord.created_at, models.LabBoardRecord.id).all())
    return {"records": [_record_out(r) for r in rows]}


@router.get("/records")
def list_records(user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    return _list(db, user.employee_id)


@router.put("/records/{record_id}")
async def put_record(record_id: str, request: Request, user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    _check_id(record_id)
    body = await _json_body(request, MAX_RECORD_BYTES * 2)
    expected = _rev(body.get("rev"), 0)
    text = _dump(body.get("data"))
    owner, now = user.employee_id, datetime.now()
    if expected == 0:
        db.add(models.LabBoardRecord(owner_employee_id=owner, id=record_id, data=text, rev=1, created_at=now, updated_at=now))
        try:
            _commit(db)
        except IntegrityError:
            current = _record(db, owner, record_id)
            if current is None:
                raise HTTPException(status_code=500, detail="save_failed") from None
            raise _conflict(current) from None
        return {"id": record_id, "rev": 1, "updated_at": _iso(now)}
    rec = models.LabBoardRecord
    result = db.execute(update(rec).where(
        rec.owner_employee_id == owner, rec.id == record_id, rec.rev == expected, rec.deleted_at.is_(None),
    ).values(data=text, rev=rec.rev + 1, updated_at=now))
    _commit(db)
    if result.rowcount != 1:
        current = _record(db, owner, record_id)
        if current is None:
            raise HTTPException(status_code=409, detail={"code": "missing", "message": "서버에 없는 기록입니다. 새로 만들려면 rev 0 으로 보냅니다."})
        db.refresh(current)
        raise _conflict(current)
    return {"id": record_id, "rev": expected + 1, "updated_at": _iso(now)}


@router.delete("/records/{record_id}")
def delete_record(record_id: str, rev: int = Query(..., ge=0), user: LabUser = Depends(require_writer),
                  db: Session = Depends(get_db)):
    _check_id(record_id)
    rec, owner = models.LabBoardRecord, user.employee_id
    result = db.execute(update(rec).where(
        rec.owner_employee_id == owner, rec.id == record_id, rec.rev == rev, rec.deleted_at.is_(None),
    ).values(deleted_at=datetime.now(), data=None, rev=rec.rev + 1))
    _commit(db)
    if result.rowcount == 1:
        return {"id": record_id, "deleted": True}
    current = _record(db, owner, record_id)
    if current is None:
        raise HTTPException(status_code=404, detail="record_not_found")
    db.refresh(current)
    if current.deleted_at is not None:
        return {"id": record_id, "deleted": True}       # 두 번 지워도 같은 답
    raise _conflict(current)


@router.post("/import")
async def import_records(request: Request, user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    """옛 LeaderBoard 에서 1회 옮기기(76 M6). 본인 기록이 한 건도 없을 때만(지운 것 포함) 받는다."""
    body = await _json_body(request, MAX_IMPORT_BYTES)
    items = body.get("records")
    if not isinstance(items, list) or len(items) > 20000:
        raise HTTPException(status_code=422, detail="records_not_list")
    owner = user.employee_id
    now, seen, rows = datetime.now(), set(), []
    for item in items:
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail="bad_shape")
        rid = _check_id(item.get("id") or "")
        if rid in seen:
            raise HTTPException(status_code=422, detail="duplicate_id")
        seen.add(rid)
        rows.append(models.LabBoardRecord(owner_employee_id=owner, id=rid, data=_dump(item.get("data")), rev=1,
                                          created_at=_when(item.get("created_at")) or now,
                                          updated_at=_when(item.get("updated_at")) or now))
    with _IMPORT_LOCK:
        db.rollback()          # 권한 확인 때 열린 읽기 스냅샷을 닫고 지금 값으로 본다(REPEATABLE READ)
        if db.query(models.LabBoardRecord).filter_by(owner_employee_id=owner).first() is not None:
            raise HTTPException(status_code=409, detail="already_has_records")
        db.add_all(rows)
        try:
            _commit(db)
        except IntegrityError:
            raise HTTPException(status_code=409, detail="already_has_records") from None
    log.info("lab board import: %s n=%d", owner, len(seen))
    return {"imported": len(seen)}


def _when(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


# ── 첨부(발표본) ──────────────────────────────────────────────────────────

@router.post("/files/{file_id}")
async def upload_file(file_id: str, request: Request, user: LabUser = Depends(require_writer),
                      db: Session = Depends(get_db), storage: StoragePaths = Depends(get_storage)):
    """본문 = 파일 바이트 그대로. 같은 번호로 두 번 올리면 409(제출본은 바꾸지 않는다). 지문은 서버가 계산해 돌려준다."""
    _check_id(file_id)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="file_too_large")
    owner = user.employee_id
    if db.query(models.LabBoardFile).filter_by(owner_employee_id=owner, id=file_id).first():
        raise HTTPException(status_code=409, detail="file_exists")
    target = _file_path(storage, owner, file_id)
    if target.exists():
        raise HTTPException(status_code=409, detail="file_exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f"{file_id}.{uuid.uuid4().hex}.part")
    digest, total, claimed = hashlib.sha256(), 0, False
    try:
        with open(temp, "xb") as out:
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_FILE_BYTES:
                    raise HTTPException(status_code=413, detail="file_too_large")
                digest.update(chunk)
                out.write(chunk)
        if total == 0:
            raise HTTPException(status_code=422, detail="empty_file")
        db.add(models.LabBoardFile(owner_employee_id=owner, id=file_id, size=total, sha256=digest.hexdigest(),
                                   created_at=datetime.now()))
        try:
            _commit(db)
        except IntegrityError:
            raise HTTPException(status_code=409, detail="file_exists") from None
        claimed = True
        os.replace(temp, target)
    except BaseException as error:
        temp.unlink(missing_ok=True)
        if claimed:            # 행은 넣었는데 자리로 못 옮겼으면 행도 지운다(남으면 그 번호는 409, 받기는 410)
            db.rollback()
            db.query(models.LabBoardFile).filter_by(owner_employee_id=owner, id=file_id).delete()
            db.commit()
        if isinstance(error, HTTPException):
            raise
        log.error("lab board file store failed: %s %s %s", owner, file_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="file_store_failed") from None
    log.info("lab board file stored: %s %s %d bytes", owner, file_id, total)
    return {"id": file_id, "size": total, "sha256": digest.hexdigest()}


def _send(db: Session, storage: StoragePaths, owner: str, file_id: str) -> Response:
    _check_id(file_id)
    row = db.query(models.LabBoardFile).filter_by(owner_employee_id=owner, id=file_id).first()
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="file_not_found")
    path = _file_path(storage, owner, file_id)
    if not path.is_file():
        raise HTTPException(status_code=410, detail="file_gone")
    data = path.read_bytes()                       # FileResponse 금지: DRM 이 감싼 파일의 크기 불일치 함정
    if data.startswith(_DRM_MAGIC):
        raise HTTPException(status_code=500, detail="file_drm")
    if hashlib.sha256(data).hexdigest() != row.sha256:     # 올릴 때 지문과 다르면 내주지 않는다(옛 화면의 지문 대조를 서버로)
        log.error("lab board file sha mismatch: %s %s", owner, file_id)
        raise HTTPException(status_code=500, detail="file_corrupt")
    return Response(data, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@router.get("/files/{file_id}")
def download_file(file_id: str, user: LabUser = Depends(require_writer), db: Session = Depends(get_db),
                  storage: StoragePaths = Depends(get_storage)):
    return _send(db, storage, user.employee_id, file_id)


@router.delete("/files/{file_id}")
def delete_file(file_id: str, user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    """목록에서만 뺀다. 서버 폴더의 파일은 남긴다(실수로 지운 제출본을 되살릴 수 있게)."""
    _check_id(file_id)
    row = db.query(models.LabBoardFile).filter_by(owner_employee_id=user.employee_id, id=file_id).first()
    if row is None or row.deleted_at is not None:
        raise HTTPException(status_code=404, detail="file_not_found")
    row.deleted_at = datetime.now()
    db.commit()
    return {"id": file_id, "deleted": True}


# ── 보기 공유 ─────────────────────────────────────────────────────────────

def _share_state(db: Session, owner: str) -> dict:
    ids = [r.viewer_employee_id for r in db.query(models.LabBoardShare).filter_by(owner_employee_id=owner)
           .order_by(models.LabBoardShare.viewer_employee_id).all()]
    names = _names(db, ids)
    return {"viewers": [{"employee_id": v, "name": names.get(v, "")} for v in ids], "candidates": _lab_people(db, owner)}


@router.get("/share")
def get_share(user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    return _share_state(db, user.employee_id)


@router.put("/share/viewers")
async def put_share_viewers(request: Request, user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    """볼 수 있는 사번을 통째로 바꾼다. 연구실 사람(고를 수 있는 목록) 안의 다른 사번만 받는다."""
    body = await _json_body(request, 64 * 1024)
    raw = body.get("viewers")
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw) or len(raw) > 500:
        raise HTTPException(status_code=422, detail="viewers_not_list")
    owner = user.employee_id
    wanted = {x.strip().upper() for x in raw if x.strip()}
    allowed = {p["employee_id"] for p in _lab_people(db, owner)}
    if owner in wanted or not wanted <= allowed:
        raise HTTPException(status_code=422, detail="viewer_not_lab_member")
    db.query(models.LabBoardShare).filter_by(owner_employee_id=owner).delete()
    now = datetime.now()
    for viewer in sorted(wanted):
        db.add(models.LabBoardShare(owner_employee_id=owner, viewer_employee_id=viewer, created_at=now))
    db.commit()
    log.info("lab board share viewers set: %s n=%d", owner, len(wanted))
    return _share_state(db, owner)


@router.delete("/share")
def delete_share(user: LabUser = Depends(require_writer), db: Session = Depends(get_db)):
    db.query(models.LabBoardShare).filter_by(owner_employee_id=user.employee_id).delete()
    db.commit()
    return _share_state(db, user.employee_id)


def _shared_owner(owner: str, user: LabUser, db: Session) -> str:
    """보는 사람: 주인이 나를 허용했을 때만. 아니면 있는지 없는지 드러내지 않게 404 하나로 답한다."""
    owner = (owner or "").strip().upper()
    if owner not in _granted_owners(db, user.employee_id):
        raise HTTPException(status_code=404, detail="not_shared")
    return owner


@router.get("/shared/{owner}/records")
def shared_records(owner: str, user: LabUser = Depends(require_lab_user), db: Session = Depends(get_db)):
    return _list(db, _shared_owner(owner, user, db))


@router.get("/shared/{owner}/files/{file_id}")
def shared_file(owner: str, file_id: str, user: LabUser = Depends(require_lab_user), db: Session = Depends(get_db),
                storage: StoragePaths = Depends(get_storage)):
    return _send(db, storage, _shared_owner(owner, user, db), file_id)
