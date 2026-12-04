"""80 — 연구실 운영: Planner 내보내기 올리기와 현황 읽기.

올리기 = 작업 ID 로 덮어쓰기. 처음 들어온 작업과 상태, 기한, 참고가 바뀐 작업은 lab_task_history 에 한 줄씩 남긴다.
파일에서 사라진 작업은 지우지 않고 missing_import_id 만 채운다(다시 나타나면 비운다).
같은 파일(sha256)을 다시 올리면 아무것도 바꾸지 않는다. 마지막 올리기보다 내보낸 날짜가 앞선 파일은 받지 않는다
(옛 파일이 새 참고 글을 덮어쓰지 않게).
"""
from __future__ import annotations

import hashlib
import os
import threading
from datetime import date, timedelta

from sqlalchemy.orm import Session

from .. import models
from ..storage.paths import StoragePaths
from .planner_xlsx import PlannerFileError, parse

MAX_BYTES = 20 * 1024 * 1024
NOTE_MAX = 200_000          # 참고 글 한 칸(글자). MEDIUMTEXT 안쪽
# 올리기는 한 번에 하나(Codex 검토: 두 사람이 동시에 올리면 서로 못 보고 옛 글로 덮을 수 있다). API 는 한 프로세스다
_IMPORT_LOCK = threading.Lock()


class LabImportError(ValueError):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def imports_dir(storage: StoragePaths):
    return storage.system / "lab_ops" / "imports"


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def import_out(imp: models.LabImport) -> dict:
    return {"id": imp.id, "plan_id": imp.plan_id, "plan_name": imp.plan_name, "exported_on": _iso(imp.exported_on),
            "file_name": imp.file_name, "rows_total": imp.rows_total, "rows_new": imp.rows_new,
            "rows_changed": imp.rows_changed, "rows_missing": imp.rows_missing, "uploaded_by": imp.uploaded_by,
            "uploaded_at": imp.uploaded_at.isoformat(timespec="seconds") if imp.uploaded_at else None}


def _latest_import(db: Session, plan_id: str) -> models.LabImport | None:
    rows = db.query(models.LabImport).filter_by(plan_id=plan_id).all()
    return max(rows, key=lambda r: (r.exported_on, r.id)) if rows else None


def import_file(db: Session, storage: StoragePaths, data: bytes, file_name: str, employee_id: str) -> dict:
    if not data:
        raise LabImportError("empty_file")
    if len(data) > MAX_BYTES:
        raise LabImportError("file_too_large")
    sha = hashlib.sha256(data).hexdigest()
    try:
        export = parse(data)
    except PlannerFileError as exc:
        raise LabImportError(exc.reason, exc.detail) from exc

    with _IMPORT_LOCK:
        db.rollback()      # 권한 확인 때 열린 읽기 스냅샷을 닫고 최신 값으로 검사한다(REPEATABLE READ)
        same = db.query(models.LabImport).filter_by(sha256=sha).first()
        if same is not None:
            return {"duplicate": True, "import": import_out(same)}
        latest = _latest_import(db, export.plan_id)
        if latest is not None and export.exported_on < latest.exported_on:
            raise LabImportError("older_export", latest.exported_on.isoformat())
        folder = imports_dir(storage)
        os.makedirs(folder, exist_ok=True)
        stored = folder / f"{export.exported_on:%Y%m%d}-{sha[:12]}.xlsx"
        stored.write_bytes(data)
        try:
            return _apply(db, export, sha, file_name, stored.name, employee_id)
        except Exception:
            db.rollback()
            stored.unlink(missing_ok=True)   # DB 에 안 들어간 원본은 남기지 않는다
            raise


def _apply(db: Session, export, sha: str, file_name: str, stored_name: str, employee_id: str) -> dict:
    imp = models.LabImport(plan_id=export.plan_id, plan_name=export.plan_name[:200], exported_on=export.exported_on,
                           sha256=sha, file_name=(file_name or "")[:255], stored_name=stored_name,
                           rows_total=len(export.tasks), uploaded_by=employee_id)
    db.add(imp)
    db.flush()

    current = {t.task_id: t for t in db.query(models.LabTask).filter_by(plan_id=export.plan_id).all()}
    new_n = changed_n = 0
    for pt in export.tasks:
        row = current.get(pt.task_id)
        is_new = row is None
        if is_new:
            row = models.LabTask(task_id=pt.task_id, plan_id=export.plan_id, first_import_id=imp.id)
            db.add(row)
            new_n += 1
            changed = True
            note_changed = True
        else:
            note_changed = (row.note or "") != pt.note[:NOTE_MAX]
            changed = note_changed or row.status != pt.status or row.due_on != pt.due_on
            if changed:
                changed_n += 1
        row.name = pt.name[:500]
        row.bucket = pt.bucket[:100]
        row.status = pt.status[:20]
        row.priority = pt.priority[:20]
        row.assignees = ";".join(pt.assignees)
        row.created_on, row.start_on, row.due_on, row.completed_on = pt.created_on, pt.start_on, pt.due_on, pt.completed_on
        row.labels = pt.labels
        row.category = pt.category[:100]
        row.request_depts = ";".join(pt.request_depts)
        row.note = pt.note[:NOTE_MAX]
        row.last_import_id = imp.id
        row.missing_import_id = None
        if note_changed:
            row.note_changed_on = export.exported_on
            row.note_changed_import_id = imp.id
        if changed:
            db.add(models.LabTaskHistory(task_id=pt.task_id, import_id=imp.id, exported_on=export.exported_on,
                                         status=row.status, due_on=row.due_on, note=row.note))

    in_file = {pt.task_id for pt in export.tasks}
    missing_n = 0
    for task_id, row in current.items():
        if task_id not in in_file and row.missing_import_id is None:
            row.missing_import_id = imp.id
            missing_n += 1
    imp.rows_new, imp.rows_changed, imp.rows_missing = new_n, changed_n, missing_n

    _save_members(db, export)
    db.commit()
    db.refresh(imp)
    return {"duplicate": False, "import": import_out(imp)}


def _save_members(db: Session, export) -> None:
    rows = {m.name: m for m in db.query(models.LabMember).filter_by(plan_id=export.plan_id).all()}
    names = list(export.buckets)
    # 버킷에는 없지만 작업 버킷 칸에 나온 이름도 사람으로 본다(버킷 시트가 빠진 파일 대비)
    for t in export.tasks:
        if t.bucket and t.bucket not in names:
            names.append(t.bucket)
    for order, name in enumerate(names):
        info = export.members.get(name)
        row = rows.get(name)
        if row is None:
            row = models.LabMember(plan_id=export.plan_id, name=name[:100])
            db.add(row)
        row.sort_order = order
        row.in_bucket = True
        if info is not None:
            row.title, row.department = info.title[:100], info.department[:100]
    for name, row in rows.items():
        if name not in names:
            row.in_bucket = False


def _split(s: str | None) -> list[str]:
    return [x for x in (s or "").split(";") if x]


def task_out(t: models.LabTask, latest_id: int | None, has_previous: bool, history_n: int, first_id: int | None = None) -> dict:
    return {
        "id": t.task_id, "name": t.name, "bucket": t.bucket, "status": t.status, "priority": t.priority,
        "assignees": _split(t.assignees), "created_on": _iso(t.created_on), "start_on": _iso(t.start_on),
        "due_on": _iso(t.due_on), "completed_on": _iso(t.completed_on), "category": t.category,
        "request_depts": _split(t.request_depts), "labels": t.labels or "", "note": t.note or "",
        "note_changed_on": _iso(t.note_changed_on),
        # 고친 날을 안다 = 그 플랜의 첫 올리기 뒤에 바뀜(첫 파일의 날짜는 '처음 본 날'이라 고친 날로 보이지 않는다)
        "note_changed_known": bool(t.note_changed_import_id is not None and t.note_changed_import_id != first_id),
        # 지난 올리기 뒤에 참고가 바뀐 작업(처음 올린 파일이면 비교할 것이 없어 모두 False)
        "changed_latest": bool(has_previous and t.note_changed_import_id == latest_id and t.first_import_id != latest_id),
        "new_latest": bool(has_previous and t.first_import_id == latest_id),
        "history_n": history_n,
    }


# 연구실의 세 팀. 팀마다 Teams 플랜이 따로 있고 플랜 이름이 팀 이름이다(예: '시스템솔루션팀').
# '하중구조솔루션팀' 이 '구조솔루션팀' 을 품고 있어 긴 이름부터 맞춘다. 맞는 팀이 없는 플랜은 플랜 이름 그대로 따로 보인다.
TEAMS = ("구조솔루션팀", "시스템솔루션팀", "하중구조솔루션팀")


def team_of(plan_name: str | None) -> str:
    s = (plan_name or "").replace(" ", "")
    for team in sorted(TEAMS, key=len, reverse=True):
        if team in s:
            return team
    return ""


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def week_label(monday: date) -> str:
    """주의 목요일이 든 달과 그 달의 몇째 주(TEAMS_주간업무보고 폴더 이름 '12월 1주' 와 같은 셈)."""
    thursday = monday + timedelta(days=3)
    return f"{thursday.month}월 {(thursday.day - 1) // 7 + 1}주"


def _parse_day(s: str | None) -> date | None:
    try:
        return date.fromisoformat(s) if s else None
    except ValueError:
        return None


def _task_at(t: models.LabTask, rows: list, cur: models.LabImport, prev: models.LabImport | None,
             first: models.LabImport) -> dict:
    """작업 하나를 올리기 cur 시점의 값으로. 상태, 기한, 참고는 그때까지의 이력 마지막 줄, 나머지는 최신 값."""
    last = rows[-1]
    note_row, prev_note = None, None
    for h in rows:                       # 참고가 마지막으로 바뀐 줄
        if note_row is None or (h.note or "") != prev_note:
            note_row = h
        prev_note = h.note or ""
    has_previous = prev is not None
    out = task_out(t, cur.id, has_previous, len(rows), first.id)
    out.update({
        "status": last.status, "due_on": _iso(last.due_on), "note": last.note or "",
        "completed_on": _iso(t.completed_on) if last.status == "완료" else None,
        "note_changed_on": _iso(note_row.exported_on),
        "note_changed_known": note_row.import_id != first.id,
        "changed_latest": bool(has_previous and note_row.import_id == cur.id and t.first_import_id != cur.id),
        "new_latest": bool(has_previous and t.first_import_id == cur.id),
    })
    return out


def _plan_at(db: Session, plan_id: str, rows: list, upto: list) -> dict:
    cur, prev, first = upto[-1], (upto[-2] if len(upto) > 1 else None), rows[0]
    ids = [r.id for r in upto]
    idset = set(ids)
    hist: dict[str, list] = {}
    for h in db.query(models.LabTaskHistory).filter(models.LabTaskHistory.import_id.in_(ids)).all():
        hist.setdefault(h.task_id, []).append(h)
    tasks = []
    for t in db.query(models.LabTask).filter_by(plan_id=plan_id).all():
        if t.first_import_id not in idset or (t.missing_import_id is not None and t.missing_import_id in idset):
            continue                     # 그때 아직 없었거나 그 전에 파일에서 빠진 작업
        mine = hist.get(t.task_id)
        if not mine:
            continue
        mine.sort(key=lambda h: (h.exported_on, h.id))
        tasks.append(_task_at(t, mine, cur, prev, first))
    tasks.sort(key=lambda t: (t["bucket"], t["created_on"] or "", t["id"]))
    members = [{"name": m.name, "title": m.title, "department": m.department}
               for m in sorted(db.query(models.LabMember).filter_by(plan_id=plan_id, in_bucket=True).all(),
                               key=lambda m: (m.sort_order, m.name))]
    return {"plan": {"plan_id": plan_id, "plan_name": cur.plan_name}, "latest": import_out(cur),
            "previous": import_out(prev) if prev else None, "is_newest": cur.id == rows[-1].id,
            "members": members, "tasks": tasks}


def status(db: Session, week: str | None = None) -> dict:
    """연구원 현황. 팀(플랜)마다 고른 주의 마지막 파일 시점 값을 준다. 그 주에 파일이 없는 팀은 그 전 파일(stale)."""
    imports = db.query(models.LabImport).all()
    weeks = sorted({week_start(i.exported_on) for i in imports}, reverse=True)
    week_list = [{"week": w.isoformat(), "label": week_label(w)} for w in weeks]
    if not imports:
        return {"weeks": [], "week": None, "teams": [{"team": t, "plan": None} for t in TEAMS]}
    chosen = _parse_day(week)
    chosen = week_start(chosen) if chosen and week_start(chosen) in weeks else weeks[0]
    end = chosen + timedelta(days=6)
    by_plan: dict[str, list] = {}
    for imp in imports:
        by_plan.setdefault(imp.plan_id, []).append(imp)
    entries = []
    for plan_id, rows in by_plan.items():
        rows.sort(key=lambda r: (r.exported_on, r.id))
        upto = [r for r in rows if r.exported_on <= end]
        if upto:
            e = _plan_at(db, plan_id, rows, upto)
            e["stale"] = week_start(upto[-1].exported_on) < chosen
            entries.append(e)
    # 같은 팀 이름의 플랜이 둘이면 최근 것이 팀 칸을 맡고 나머지는 플랜 이름으로 따로 보인다
    entries.sort(key=lambda e: (e["latest"]["exported_on"], e["latest"]["id"]), reverse=True)
    teams: dict[str, dict] = {}
    for e in entries:
        name = team_of(e["plan"]["plan_name"])
        if not name or name in teams:
            name = e["plan"]["plan_name"] or e["plan"]["plan_id"]
        teams[name] = {"team": name, **e}
    out = [teams.pop(t, {"team": t, "plan": None}) for t in TEAMS]
    out += sorted(teams.values(), key=lambda e: e["team"])
    return {"weeks": week_list, "week": chosen.isoformat(), "teams": out}


def history(db: Session, task_id: str, upto: str | None = None) -> list[dict] | None:
    """작업의 이력(최근이 먼저). upto 를 주면 그날까지 내보낸 파일의 줄만(지난 주를 볼 때)."""
    if db.get(models.LabTask, task_id) is None:
        return None
    rows = db.query(models.LabTaskHistory).filter_by(task_id=task_id).all()
    until = _parse_day(upto)
    if until:
        rows = [r for r in rows if r.exported_on <= until]
    rows.sort(key=lambda r: (r.exported_on, r.id), reverse=True)
    return [{"exported_on": _iso(r.exported_on), "status": r.status, "due_on": _iso(r.due_on), "note": r.note or ""}
            for r in rows]


def import_list(db: Session) -> list[dict]:
    rows = db.query(models.LabImport).all()
    rows.sort(key=lambda r: (r.exported_on, r.id), reverse=True)
    return [import_out(r) for r in rows]
