"""79 — 결론 초안 시범 화면 API(관리 › 결론 초안, LV3 만).

초안은 서버 콘솔 `python -m app.cli conclusion-drafts` 가 만들고(report_index/drafts.py), 여기서는 읽고 정하기만 한다.
채택하면 자료 고치기와 같은 길(service.update_entry — 버전 검사, 감사 ENTRY_UPDATE, 검토 서명 해제)로 들어간다.
시범에서 재려는 것: 채택률(그대로, 고쳐서, 버림)과 한 건 검토 시간.
"""
import logging
import statistics
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..dependencies import client_ip, get_storage, require_admin
from ..entries import service
from ..report_index import drafts
from ..storage.paths import StoragePaths

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin/conclusion-drafts", tags=["admin"])


def get_draft_store():
    try:
        return drafts.DraftStore()
    except Exception:
        log.exception("결론 초안 저장소를 열지 못했습니다")
        return None


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None


def summary(rows, history=None):
    """정할 것(new, empty, deciding)은 자료마다 최신 판만, 정한 것은 지난 판까지 모두 센다 — 다시 만든 초안이
    앞서 버린 기록을 지우지 않게(Codex 검토)."""
    history = rows if history is None else history
    counts = {s: 0 for s in drafts.STATUSES}
    for r in rows:
        if r["status"] in drafts.PENDING:
            counts[r["status"]] += 1
    for r in history:
        if r["status"] not in drafts.PENDING:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
    rows = [r for r in rows if r["status"] in drafts.PENDING] + [r for r in history if r["status"] not in drafts.PENDING]
    decided = counts["adopted"] + counts["edited"] + counts["rejected"]
    times = [r["review_seconds"] for r in rows if r["status"] in ("adopted", "edited", "rejected") and r["review_seconds"]]
    sims = [r["similarity"] for r in rows if r["status"] == "edited" and r["similarity"] is not None]
    return {"total": len(rows), "counts": counts, "decided": decided,
            "adopt_rate": round((counts["adopted"] + counts["edited"]) / decided, 3) if decided else None,
            "median_review_seconds": round(statistics.median(times), 1) if times else None,
            "mean_edit_similarity": round(statistics.mean(sims), 3) if sims else None}


@router.get("")
def list_drafts(db: Session = Depends(get_db), user: models.User = Depends(require_admin),
                store=Depends(get_draft_store)):
    if store is None:
        return {"available": False, "items": [], "summary": summary([])}
    rows = store.latest()
    entries = {e.id: e for e in db.query(models.Entry).filter(models.Entry.id.in_([r["entry_pk"] for r in rows]))} if rows else {}
    files = {}
    file_ids = {s["file_id"] for r in rows for s in r["sources"]}
    if file_ids:
        files = {f.id: f for f in db.query(models.File).filter(models.File.id.in_(file_ids))}
    items = []
    for r in rows:
        e = entries.get(r["entry_pk"])
        # 원본 보고서가 바뀌었거나 빠졌으면 '옛 근거' — 다시 만드는 편이 낫다(정하는 것은 막지 않는다)
        stale = any((files.get(s["file_id"]) is None or files[s["file_id"]].sha256 != s["sha256"]
                     or files[s["file_id"]].entry_id != r["entry_pk"]) for s in r["sources"])
        cited = set(r["cited"])
        items.append({
            "id": r["id"], "entry_id": e.entry_id if e else r["entry_code"], "title": e.title if e else None,
            "entry_status": e.status if e else "missing", "version": e.version if e else None,
            "current_conclusion": (e.conclusion or "") if e else "", "current_caveats": (e.caveats or "") if e else "",
            "created_at": _iso(r["created_at"]), "model": r["model"], "prompt_version": r["prompt_version"],
            "seconds": r["seconds"], "conclusion": r["conclusion"], "caveats": r["caveats"],
            "conclusion_text": drafts.strip_refs(r["conclusion"]),
            "caveats_text": [drafts.strip_refs(c) for c in r["caveats"]],
            "checks": r["checks"], "stale": stale,
            "dropped_text": [{"text": drafts.strip_refs(d["text"]), "reason": d["reason"], "field": d.get("field", "caveat")}
                             for d in r["dropped"]],
            # 영구 삭제된 자료의 발췌는 보이지 않는다(초안 저장소에 남은 사본으로 읽히지 않게)
            "excerpts": [{**{k: x[k] for k in ("id", "file_id", "name", "locator", "text")}, "cited": x["id"] in cited}
                         for x in r["excerpts"]] if e else [],
            "status": r["status"], "decided_by": r["decided_by"], "decided_at": _iso(r["decided_at"]),
            "final_conclusion": r["final_conclusion"], "final_caveats": r["final_caveats"],
            "review_seconds": r["review_seconds"], "similarity": r["similarity"],
        })
    return {"available": True, "items": items, "summary": summary(rows, store.all())}


class Decide(BaseModel):
    action: str = Field(pattern="^(adopt|reject)$")
    conclusion: str = Field(default="", max_length=drafts.CONCLUSION_MAX)
    caveats: str = Field(default="", max_length=20000)
    version: int | None = Field(default=None, ge=0)
    review_seconds: float | None = Field(default=None, ge=0)


@router.post("/{draft_id}/decide")
def decide(draft_id: int, body: Decide, request: Request, db: Session = Depends(get_db),
           storage: StoragePaths = Depends(get_storage), user: models.User = Depends(require_admin),
           store=Depends(get_draft_store)):
    """채택(adopt)이면 자료 결론과 주의점에 넣고, 버림(reject)이면 기록만. 한 초안은 한 번만 정한다(409 draft_decided)."""
    if store is None:
        raise HTTPException(status_code=503, detail="drafts_unavailable")
    draft = store.get(draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="draft_not_found")
    conclusion, caveats = body.conclusion.strip(), body.caveats.strip()
    if body.action == "adopt" and not conclusion:
        raise HTTPException(status_code=422, detail="draft_conclusion_required")
    who = user.employee_id
    # 먼저 초안을 잡는다 — 두 사람이(또는 두 탭이) 같이 정해 자료와 초안 기록이 엇갈리지 않게(Codex 검토 2026-12-04)
    if not store.claim(draft_id, who):
        raise HTTPException(status_code=409, detail="draft_decided")
    seconds = min(body.review_seconds, 3600.0) if body.review_seconds is not None else None   # 창을 열어 둔 채 자리를 비운 시간은 자른다
    if body.action == "reject":
        store.decide(draft_id, status="rejected", by=who, review_seconds=seconds)
        return {"status": "rejected"}
    try:
        entry = db.get(models.Entry, draft["entry_pk"])
        if entry is None or entry.status != "confirmed":
            raise HTTPException(status_code=409, detail="entry_unavailable")
        entry = service.update_entry(db, storage, entry, user,
                                     {"version": body.version, "conclusion": conclusion, "caveats": caveats or None},
                                     client_ip(request))
    except BaseException:
        store.release(draft_id)   # 자료를 못 고쳤으면 초안은 다시 정할 수 있게
        raise
    status = drafts.decision_status(draft["conclusion"], draft["caveats"], conclusion, caveats)
    # 자료는 이미 고쳤다. 여기서 SQLite 기록이 실패하면 초안은 'deciding' 으로 남고 5분 뒤 다시 잡을 수 있다
    # (다시 채택하면 버전이 달라 409 — 화면을 새로 고치면 자료의 새 결론이 '지금 결론' 으로 보인다)
    store.decide(draft_id, status=status, by=who, final_conclusion=conclusion, final_caveats=caveats,
                 review_seconds=seconds,
                 similarity_value=drafts.similarity(drafts.strip_refs(draft["conclusion"]), conclusion))
    return {"status": status, "entry": {"entry_id": entry.entry_id, "version": entry.version,
                                        "conclusion": entry.conclusion, "caveats": entry.caveats}}
