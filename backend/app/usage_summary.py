"""84 — LogBook 사용 합계(usage_daily, 감사 기록, 자료 증가). 사번은 밖으로 내보내지 않는다."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models
from .usage import KINDS

MIN_DEPT_USERS = 3          # 이보다 적은 부서는 한 사람이 드러날 수 있어 '그 밖'으로 묶는다
OTHER_DEPT = "그 밖"


def _month(d: date) -> str:
    return d.strftime("%Y-%m")


def _prev_month(m: str) -> str:
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"


def summary(db: Session, days: int = 90, today: date | None = None) -> dict:
    today = today or date.today()
    start = today - timedelta(days=days - 1)
    U = models.UsageDaily
    first = db.query(func.min(U.day)).scalar()
    rows = db.query(U.day, U.employee_id, U.kind, U.n).filter(U.day >= start, U.day <= today).all()

    per_day: dict[date, dict] = {}
    active_by_day: dict[date, set] = defaultdict(set)
    events_by_emp: Counter = Counter()
    for d, emp, kind, n in rows:
        active_by_day[d].add(emp)
        k = per_day.setdefault(d, {kind_: 0 for kind_ in KINDS})
        k[kind] = k.get(kind, 0) + int(n)
        if kind != "visit":
            events_by_emp[emp] += int(n)
    series = [{"day": d.isoformat(), "active": len(active_by_day[d]), "kinds": per_day[d]} for d in sorted(per_day)]

    def active_since(n_days: int) -> int:
        lo = today - timedelta(days=n_days - 1)
        return len({e for d, es in active_by_day.items() if d >= lo for e in es})

    # 달마다 쓴 사람과 지난달에 이어 이번 달도 쓴 사람(재방문). 달 경계는 기간과 상관없이 전체 기록으로 센다
    month_users: dict[str, set] = defaultdict(set)
    for d, emp in db.query(U.day, U.employee_id).filter(U.day <= today).distinct():
        month_users[_month(d)].add(emp)
    months = []
    seen: set = set()
    for m in sorted(month_users):
        cur, prev = month_users[m], month_users.get(_prev_month(m), set())   # 바로 앞 달(비어 있던 달이면 0)
        months.append({"month": m, "active": len(cur), "new": len(cur - seen), "returned": len(cur & prev), "prev_active": len(prev)})
        seen |= cur

    # 부서(기간 안 활동). 사람이 적은 부서는 '그 밖'
    emps = {e for es in active_by_day.values() for e in es}
    dept_of = dict(db.query(models.User.employee_id, models.User.department).filter(models.User.employee_id.in_(emps or {""})))
    by_dept: dict[str, dict] = defaultdict(lambda: {"users": 0, "events": 0})
    for e in emps:
        name = (dept_of.get(e) or "").strip() or "부서 모름"
        by_dept[name]["users"] += 1
        by_dept[name]["events"] += events_by_emp[e]
    departments, other = [], {"users": 0, "events": 0}
    for name, v in by_dept.items():
        if v["users"] >= MIN_DEPT_USERS:
            departments.append({"department": name, **v})
        else:
            other["users"] += v["users"]
            other["events"] += v["events"]
    departments.sort(key=lambda x: (-x["users"], x["department"]))
    if other["users"]:
        departments.append({"department": OTHER_DEPT, **other})

    # WorkBench 로 보낸 파일(감사 기록 WB_EXPORT, 전송 시작 기준)과 확정 자료(월별)
    A = models.AuditLog
    wb_exports = [{"day": d.isoformat() if hasattr(d, "isoformat") else str(d), "n": int(n)} for d, n in
                  db.query(func.date(A.at), func.count(A.id)).filter(A.action == "WB_EXPORT", A.at >= start, A.at < today + timedelta(days=1))
                  .group_by(func.date(A.at)).order_by(func.date(A.at))]
    E = models.Entry
    mon = func.date_format(E.confirmed_at, "%Y-%m")
    confirmed = [{"month": m, "n": int(n)} for m, n in
                 db.query(mon, func.count(E.id)).filter(E.status == "confirmed", E.confirmed_at.isnot(None))
                 .group_by(mon).order_by(mon)]
    return {
        "app": "logbook", "today": today.isoformat(), "days": days, "since": first.isoformat() if first else None,
        "kinds": KINDS, "series": series,
        "active": {"d1": len(active_by_day.get(today, ())), "d7": active_since(7), "d30": active_since(30)},
        "months": months, "departments": departments, "min_dept_users": MIN_DEPT_USERS,
        "wb_exports": wb_exports, "confirmed_monthly": confirmed,
        "entries_total": db.query(func.count(E.id)).filter(E.status == "confirmed").scalar() or 0,
    }
