"""상태 확인(로그인 불필요)과 감사 로그 조회(관리자만 — 2026-11-24 사용자 결정, 관리 › 활동 로그)."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models
from ..config import APP_VERSION
from ..database import get_db
from ..dependencies import get_storage, require_admin
from ..storage.paths import StoragePaths

router = APIRouter(prefix="/api", tags=["system"])

# 서버 콘솔(계획 81)만 묻는 주소가 받는 곳. 시험이 'testclient' 를 더한다
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


@router.get("/system/health")
def health(storage: StoragePaths = Depends(get_storage)):
    return {
        "ok": True,
        "version": APP_VERSION,
        # 죽은 공유 폴더에 요청이 물리지 않도록 timeout+캐시가 있는 check_reachable() 사용.
        # 55 — 저장소 경로(UNC·개인 폴더 이름)는 로그인 없이 보이는 응답이라 내보내지 않는다
        "storage": {"reachable": storage.check_reachable()},
    }



@router.get("/system/local-status")
def local_status(request: Request, db: Session = Depends(get_db), storage: StoragePaths = Depends(get_storage)):
    """Hi-TESS 서버 콘솔(계획 81)이 보는 작업 대기 수와 연결 상태. WorkBench 의 같은 이름 주소와 짝.

    로그인 없이 받는 대신 **이 PC(127.0.0.1)에서 온 요청만** 받고 건수만 돌려준다(파일 이름, 사번, 오류 문구 없음).
    145 앞에는 역방향 프록시가 없어 바깥 요청이 127.0.0.1 로 보이는 길이 없다(Portal 은 302 로 넘기기만 함).
    """
    from ..ops.state import worker_status

    host = request.client.host if request.client else ""
    if host not in LOCAL_HOSTS:
        raise HTTPException(status_code=403, detail="이 PC 에서만 볼 수 있습니다.")
    jobs: dict[str, dict] = {}
    for kind, state, n in (db.query(models.Job.type, models.Job.state, func.count(models.Job.id))
                           .filter(models.Job.state.in_(("queued", "running", "failed")))
                           .group_by(models.Job.type, models.Job.state)):
        jobs.setdefault(kind, {"queued": 0, "running": 0, "failed": 0})[state] = int(n)
    worker = worker_status(db, datetime.now())
    return {
        "storage": {"reachable": storage.check_reachable()},
        "worker": {"alive": worker["alive"], "at": worker["at"]},
        "jobs": jobs,
        "index": _index_counts(),
    }


@router.get("/system/usage-summary")
def usage_summary(request: Request, days: int = Query(default=90, ge=1, le=400), db: Session = Depends(get_db)):
    """84 — Hi-TESS 통합 통계(메인 페이지 관리자 화면)가 모아 가는 LogBook 사용 합계. local-status 처럼 이 PC 에서만.
    사번, 이름, 자료, 검색어는 내보내지 않는다. 부서는 사람이 MIN_DEPT_USERS 명 이상인 곳만 이름을 보이고 나머지는 '그 밖'."""
    host = request.client.host if request.client else ""
    if host not in LOCAL_HOSTS:
        raise HTTPException(status_code=403, detail="이 PC 에서만 볼 수 있습니다.")
    from ..usage_summary import summary

    return summary(db, days)


def _index_counts():
    """보고서 색인(41) 건수. 색인을 열 수 없으면 None."""
    from .reports import get_report_index

    store = get_report_index()
    if store is None:
        return None
    try:
        st = store.status()
    except Exception:
        return None
    worker = st.get("worker") or {}
    return {"counts": st.get("counts") or {}, "retry_waiting": st.get("retry_waiting", 0),
            "last_success_at": worker.get("last_success_at"), "last_scan_at": worker.get("last_scan_at"),
            "failing": bool(worker.get("last_error"))}


@router.get("/audit")
def list_audit(
    limit: int = Query(default=100, ge=1, le=500),
    action: str | None = None,
    employee_id: str | None = None,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_admin),
):
    # 2026-11-24 — 예전엔 로그인한 누구나 보고(볼 수 없는 자료의 기록만 뺌, 13·47), 누가 언제 무엇을 했는지가
    # 사번과 함께 다 보였다. 이제 관리자(LV3)만 보므로 거르개와 내용 가리기가 필요 없다
    q = db.query(models.AuditLog)
    if action:
        q = q.filter_by(action=action)
    if employee_id:
        q = q.filter_by(employee_id=employee_id.upper())
    rows = q.order_by(models.AuditLog.at.desc(), models.AuditLog.id.desc()).limit(limit)
    return [
        {
            "id": r.id,
            "at": r.at.isoformat(timespec="seconds"),
            "employee_id": r.employee_id,
            "action": r.action,
            "target": {"type": r.target_type, "id": r.target_id},
            "before": r.before,
            "after": r.after,
        }
        for r in rows
    ]
