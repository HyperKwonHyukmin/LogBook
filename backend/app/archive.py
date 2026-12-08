"""82 — 내 보관함: 내가 올린 자료 중 WorkBench 해석에서 온 것(묶음에 wb_analysis_id 가 있는 파일이 든 자료).

새 저장 구조를 만들지 않는다 — LogBook 자료(Entry) 그대로가 보관이다(확정 자료는 기간 제한 없음).
My Projects(한 달 보관)에서 오래 두고 싶은 해석만 사용자가 골라 보내고, 여기서 다시 찾는다.
올린 사람 본인의 자료만 싣는다(올린 사람은 자기 자료를 늘 본다 — 공개 단계와 무관). 휴지통 자료는 뺀다."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import access, models

STATUSES = ("draft", "confirmed")


def _iso(v):
    return v.isoformat() if v is not None else None


def my_archive(db: Session, user) -> dict:
    """{items: [{entry_id, title, status, access, label, analyses: [{analysis_id, program, project, created_at}],
    files, size, hulls, confirmed_at, created_at}], count, size}. 최근 것(확정일, 없으면 만든 날) 먼저."""
    E, F, B = models.Entry, models.File, models.Batch
    eid = getattr(user, "employee_id", None)
    if not eid:
        return {"items": [], "count": 0, "size": 0}
    wb_rows = (db.query(F.entry_id, B.wb_analysis_id, B.origin)
               .join(B, B.id == F.batch_id).join(E, E.id == F.entry_id)
               .filter(E.uploaded_by == eid, E.status.in_(STATUSES), B.wb_analysis_id.isnot(None),
                       F.location != "trash")
               .distinct().all())
    origins: dict[int, dict[int, dict]] = {}
    for pk, aid, o in wb_rows:
        # 해석 번호는 묶음 열(wb_analysis_id)에서. 출처 JSON 의 나머지 칸은 있으면 보이기만 한다
        o = o if isinstance(o, dict) else {}
        origins.setdefault(pk, {})[aid] = {"analysis_id": aid, **{k: o.get(k) for k in ("program", "project", "created_at")}}
    if not origins:
        return {"items": [], "count": 0, "size": 0}
    pks = list(origins)
    sizes = dict(db.query(F.entry_id, func.count(F.id)).filter(F.entry_id.in_(pks), F.location != "trash")
                 .group_by(F.entry_id).all())
    bytes_ = {pk: int(s or 0) for pk, s in db.query(F.entry_id, func.sum(F.size))
              .filter(F.entry_id.in_(pks), F.location != "trash").group_by(F.entry_id)}
    hulls: dict[int, list[str]] = {}
    for pk, no in (db.query(models.EntryHull.entry_id, models.EntryHull.hull_no)
                   .filter(models.EntryHull.entry_id.in_(pks))
                   .order_by(models.EntryHull.is_primary.desc(), models.EntryHull.hull_no)):
        hulls.setdefault(pk, []).append(no)
    items = []
    for e in db.query(E).filter(E.id.in_(pks)):
        items.append({"entry_id": e.entry_id, "title": e.title, "status": e.status, **access.access_brief(e),
                      "analyses": sorted(origins[e.id].values(), key=lambda a: a["analysis_id"]),
                      "files": sizes.get(e.id, 0), "size": bytes_.get(e.id, 0), "hulls": hulls.get(e.id, []),
                      "confirmed_at": _iso(e.confirmed_at), "created_at": _iso(e.created_at)})
    items.sort(key=lambda r: r["confirmed_at"] or r["created_at"] or "", reverse=True)
    return {"items": items, "count": len(items), "size": sum(r["size"] for r in items)}
