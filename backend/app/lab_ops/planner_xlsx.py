"""80 — Teams Planner 내보내기(xlsx) 읽기.

시트: 플랜(플랜 ID, 이름, 내보낸 날짜), 통합 데이터(이름이 풀린 작업 표, 이것을 읽는다), 버킷(= 연구원), 사용자(이름/직급/소속/회사).
한 파일에 그 플랜의 작업 전체가 들어 있다(주마다 새 파일이 앞 파일을 품는다). 열은 이름으로 찾는다(순서가 바뀌어도 되게).
'작성자' 열이 둘이다: 앞이 만든 사람, 뒤가 완료한 사람.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime


class PlannerFileError(ValueError):
    """화면에 보일 이유 코드(reason)를 담는다."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# 레이블 중 과제 구분으로 보는 값. 그 밖의 값은 의뢰 부서(색 이름은 버린다)
CATEGORY_FIXED = ("현업지원과제", "부서추진과제", "휴가&출장")
CATEGORY_RE = re.compile(r"^'?\d{2} ?기술개발과제$")
COLOR_LABELS = frozenset({"빨강", "주황", "노랑", "초록", "파랑", "보라", "분홍", "갈색", "회색", "검정", "청록", "자주",
                          "빨간색", "주황색", "노란색", "녹색", "파란색", "보라색", "분홍색", "회색"})
# 빠지면 받지 않는 열. 덮어쓰기라 '참고'나 '기한' 열이 없는 파일을 받으면 기존 글과 기한이 모두 지워진다(Codex 검토)
REQUIRED = ("작업 ID", "작업 이름", "버킷", "상태", "할당 대상", "만든 날짜", "기한", "시작 날짜", "실제 완료 날짜", "레이블", "참고")


@dataclass
class PlannerTask:
    task_id: str
    name: str
    bucket: str
    status: str
    priority: str = ""
    assignees: list[str] = field(default_factory=list)
    created_on: date | None = None
    start_on: date | None = None
    due_on: date | None = None
    completed_on: date | None = None
    labels: str = ""
    category: str = ""
    request_depts: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class PlannerMember:
    name: str
    title: str = ""
    department: str = ""


@dataclass
class PlannerExport:
    plan_id: str
    plan_name: str
    exported_on: date
    buckets: list[str]
    members: dict[str, PlannerMember]
    tasks: list[PlannerTask]


def to_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    try:
        return date.fromisoformat(s[:10])          # '2026-04-16', '2026-04-16 09:00:00'
    except ValueError:
        pass
    for fmt in ("%Y/%m/%d", "%m/%d/%Y", "%Y. %m. %d.", "%Y.%m.%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def person_name(raw: str) -> str:
    """'임홍일(Im, Hongil)/책임연구원/구조시스템연구실/HD현대중공업' → '임홍일'."""
    s = (raw or "").strip()
    return re.split(r"[(/]", s, maxsplit=1)[0].strip()


def parse_person(raw: str) -> PlannerMember:
    parts = [p.strip() for p in (raw or "").split("/")]
    return PlannerMember(name=person_name(raw), title=parts[1] if len(parts) > 1 else "",
                         department=parts[2] if len(parts) > 2 else "")


def split_labels(raw: str) -> tuple[str, list[str]]:
    """레이블 원문 → (과제 구분, 의뢰 부서 목록). 구분이 둘이면 앞의 것."""
    category, depts = "", []
    for part in (p.strip() for p in (raw or "").split(";")):
        if not part:
            continue
        if part in CATEGORY_FIXED or CATEGORY_RE.match(part):
            category = category or part
        elif part not in COLOR_LABELS:
            depts.append(part)
    return category, depts


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def _rows(wb, title: str) -> list[tuple]:
    if title not in wb.sheetnames:
        return []
    return [tuple(r) for r in wb[title].iter_rows(values_only=True)]


def parse(data: bytes) -> PlannerExport:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, OSError) as exc:
        raise PlannerFileError("not_xlsx", str(exc)) from exc
    try:
        plan_rows = _rows(wb, "플랜")
        task_rows = _rows(wb, "통합 데이터")
        bucket_rows = _rows(wb, "버킷")
        user_rows = _rows(wb, "사용자")
    finally:
        wb.close()
    if len(plan_rows) < 2 or not task_rows:
        raise PlannerFileError("not_planner_export", "플랜 또는 통합 데이터 시트가 없습니다")

    plan_head = [_text(c) for c in plan_rows[0]]
    plan_val = plan_rows[1]

    def plan_cell(name: str) -> str:
        return _text(plan_val[plan_head.index(name)]) if name in plan_head and plan_head.index(name) < len(plan_val) else ""

    plan_id, plan_name = plan_cell("플랜 ID"), plan_cell("플랜 이름")
    exported_on = to_date(plan_cell("내보낸 날짜"))
    if not plan_id or exported_on is None:
        raise PlannerFileError("not_planner_export", "플랜 ID 나 내보낸 날짜가 없습니다")

    head = [_text(c) for c in task_rows[0]]
    missing = [c for c in REQUIRED if c not in head]
    if missing:
        raise PlannerFileError("not_planner_export", "열이 없습니다: " + ", ".join(missing))
    col = {}
    for i, name in enumerate(head):
        key = "완료한 사람" if name == "작성자" and "작성자" in col else name
        col.setdefault(key, i)

    def cell(row, name):
        i = col.get(name)
        return row[i] if i is not None and i < len(row) else None

    tasks: list[PlannerTask] = []
    seen: set[str] = set()
    for row in task_rows[1:]:
        task_id = _text(cell(row, "작업 ID"))
        if not task_id or task_id in seen:
            continue
        seen.add(task_id)
        labels = _text(cell(row, "레이블"))
        category, depts = split_labels(labels)
        assignees = [person_name(p) for p in _text(cell(row, "할당 대상")).split(";") if p.strip()]
        tasks.append(PlannerTask(
            task_id=task_id, name=_text(cell(row, "작업 이름")), bucket=_text(cell(row, "버킷")),
            status=_text(cell(row, "상태")), priority=_text(cell(row, "우선 순위")), assignees=assignees,
            created_on=to_date(cell(row, "만든 날짜")), start_on=to_date(cell(row, "시작 날짜")),
            due_on=to_date(cell(row, "기한")), completed_on=to_date(cell(row, "실제 완료 날짜")),
            labels=labels, category=category, request_depts=depts,
            note=str(cell(row, "참고") or "").replace("\r\n", "\n").strip()))

    buckets = [_text(r[1]) for r in bucket_rows[1:] if len(r) > 1 and _text(r[1])]
    members: dict[str, PlannerMember] = {}
    for r in user_rows[1:]:
        if len(r) > 1 and _text(r[1]):
            m = parse_person(_text(r[1]))
            if m.name:
                members.setdefault(m.name, m)
    return PlannerExport(plan_id=plan_id, plan_name=plan_name, exported_on=exported_on,
                         buckets=list(dict.fromkeys(buckets)), members=members, tasks=tasks)
