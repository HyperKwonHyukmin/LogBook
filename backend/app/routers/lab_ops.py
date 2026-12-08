"""80 — 연구실 운영 API(/api/lab-ops). 본인 확인과 권한은 lab_ops/access.py."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_storage
from ..lab_ops import service
from ..lab_ops.access import LabUser, require_lab_editor, require_lab_user
from ..storage.paths import StoragePaths

router = APIRouter(prefix="/api/lab-ops", tags=["lab-ops"])


@router.get("/me")
def me(user: LabUser = Depends(require_lab_user)):
    return {"employee_id": user.employee_id, "name": user.name, "department": user.department, "can_edit": user.can_edit,
            "wb_admin": user.wb_admin, "is_admin": user.is_admin}


@router.get("/status")
def status(week: str | None = Query(default=None, max_length=10), _user: LabUser = Depends(require_lab_user),
           db: Session = Depends(get_db)):
    return service.status(db, week)


@router.get("/imports")
def imports(_user: LabUser = Depends(require_lab_user), db: Session = Depends(get_db)):
    return {"items": service.import_list(db)}


@router.post("/imports")
async def upload(file: UploadFile = File(...), user: LabUser = Depends(require_lab_editor),
                 db: Session = Depends(get_db), storage: StoragePaths = Depends(get_storage)):
    data = await file.read(service.MAX_BYTES + 1)
    try:
        return service.import_file(db, storage, data, file.filename or "", user.employee_id)
    except service.LabImportError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail={"reason": exc.reason, "detail": exc.detail})


@router.get("/tasks/{task_id}/history")
def task_history(task_id: str, upto: str | None = Query(default=None, max_length=10),
                 _user: LabUser = Depends(require_lab_user), db: Session = Depends(get_db)):
    rows = service.history(db, task_id, upto)
    if rows is None:
        raise HTTPException(status_code=404, detail="task_not_found")
    return {"items": rows}
