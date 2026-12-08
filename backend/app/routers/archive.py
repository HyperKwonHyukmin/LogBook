"""82 — 내 보관함 API(로그인한 본인 것만)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import archive, models
from ..database import get_db
from ..dependencies import require_auth

router = APIRouter(prefix="/api/me/archive", tags=["archive"])


@router.get("")
def get_archive(db: Session = Depends(get_db), user: models.User = Depends(require_auth)):
    return archive.my_archive(db, user)
