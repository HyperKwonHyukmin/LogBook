"""권한 한 곳(13 구조, 15 규칙) — LogBook 등급(LV1~LV3)과 Entry 공개 단계.

등급(15) — 사용자는 WorkBench 가입자다(app/wb_users.py). LogBook 은 등급만 따로 둔다.
    LV1 게스트  공유 자료 + 개별 허락받은 자료 + 자기가 올린 자료. 올리기·자기 자료 수정·공유/허락은 된다.
    LV2 일반    공유 + 일반 자료(+ 블록은 개별 허락 있을 때). 공용 데이터(태그 동의어·호선 메모)·해석 검증.
    LV3 관리자  모든 자료 열람·수정·휴지통, 블록 지정·해제, 등급 지정, 분류 목록·운영.
    실효 등급 = WorkBench 관리자(users.wb_admin)면 3, 아니면 저장값(users.level).

공개 단계(Entry.access):
    shared   공유 — LV1 이상 모두
    normal   일반 — LV2 이상(기본). 알 수 없는 값(13 의 public/private 가 남은 행)도 일반으로 다룬다
    blocked  블록 — LV3 만
    team     팀 — 그 팀원(team_members)과 LV3 만(74). Entry.team_id 가 그 팀. 팀원은 팀 자료에서 올린 사람과 같다
             (고치기, 휴지통과 복원, 확정, 허락, 공개 범위). 팀 밖 자료를 팀으로 넣는 일은 LV3 와 그 자료의 주인(팀원)만
    owner_only 나만 보기 — 올린 사람과 LV3 만(82). 지정과 해제도 올린 사람과 LV3 만(팀원도 못 한다).
             WB 실행자(60)와 초안 담당자(68) 예외를 쓰지 않는다(팀 자료와 같다). 개별 허락은 올린 사람이 직접 준 것이라 쓴다.
             값 이름을 'private' 로 바꾸지 말 것 — database.migrate_access 가 시작할 때마다 'private' 를 일반으로 옮긴다
    올린 사람은 자기 자료를 늘 본다(블록돼도). 개별 허락(entry_grants)은 단계와 무관하게 그 사람에게 보인다.
    60 — WorkBench 해석 실행자(묶음 출처 origin.owner)도 그 해석에서 온 **확정** 자료를 늘 본다(등급·단계 무관).
    WB 보내기는 관리자만 해서 올린 사람이 관리자가 되므로, 실행자 본인이 LogBook·WB 가져오기에서 못 보던 것을 푼다.
    초안(관리자가 정리 중)·휴지통은 넣지 않는다.

**볼 수 없는 Entry 는 존재 자체를 숨긴다** — 상세·파일·이력은 404, 목록·건수에서는 빠진다.
목록 질의는 visible_entries_filter() 를 SQL 조건으로 끼워 쓴다(파이썬 후처리로 쪽 건수가 틀어지지 않게).
쓰기 금지는 숨김과 별개라 403 이다.
"""
from fastapi import HTTPException
from sqlalchemy import and_, false, func, or_, select, true
from sqlalchemy.orm import Session, object_session

from . import models

LEVELS = models.USER_LEVELS
LEVEL_LABELS = {1: "게스트", 2: "일반", 3: "관리자"}
ACCESS_LABELS = {"shared": "공유", "normal": "일반", "blocked": "블록", "team": "팀 전용", "owner_only": "나만 보기"}
# 74 — LV2 가 단계만으로 보는 값(블록, 팀, 82 나만 보기는 빠진다). 알 수 없는 옛 값은 일반으로 다루므로 '아닌 것' 으로 적는다
CLOSED_ACCESS = ("blocked", "team", "owner_only")
# 74, 82 — WB 실행자(60)와 초안 담당자(68, 75) 예외를 쓰지 않는 단계(개별 허락으로만 연다)
NO_EXCEPTION_ACCESS = ("team", "owner_only")


def level_of(user) -> int:
    """실효 등급 — WorkBench 관리자면 3, 아니면 저장값(없으면 1). None(로그인 안 함)은 0."""
    if user is None:
        return 0
    if getattr(user, "wb_admin", False):
        return 3
    lv = getattr(user, "level", None)
    return lv if lv in LEVELS else 1


def is_admin(user) -> bool:
    """LV3(관리자) — 예전 is_admin 검사를 모두 이것으로 바꿨다."""
    return level_of(user) >= 3


def can_write(user) -> bool:
    """올리기·자기 자료 수정 — 로그인한 누구나(LV1 이상, 15)."""
    return level_of(user) >= 1


def require_writer(user) -> None:
    if not can_write(user):
        raise HTTPException(status_code=403, detail="read_only_role")


def can_write_shared(user) -> bool:
    """공용 데이터(자유 태그 동의어·호선 선종/메모)와 남의 자료 해석 검증 — LV2 이상."""
    return level_of(user) >= 2


def require_shared_writer(user) -> None:
    if not can_write_shared(user):
        raise HTTPException(status_code=403, detail="level2_required")


def access_of(entry: models.Entry) -> str:
    """Entry 의 공개 단계. 알 수 없는 값(옮기기 전 13 값 등)은 '일반'."""
    a = getattr(entry, "access", None)
    return a if a in ("shared", "blocked", "team", "owner_only") else "normal"


# ---- 74 팀 ----

def _norm_eid(employee_id) -> str:
    return (employee_id or "").strip().upper()


def _team_ids_of(employee_id):
    """74 — 이 사번이 속한 팀 id(SQL 부분 질의, 한 사람 한 팀이라 많아야 1행)."""
    TM = models.TeamMember
    return select(TM.team_id).where(TM.employee_id == _norm_eid(employee_id))


def team_id_of(db: Session | None, user) -> int | None:
    """74 — 사용자가 속한 팀 id(없으면 None). 같은 요청 안에서는 사용자 객체에 기억해 둔다."""
    if user is None or db is None or not getattr(user, "employee_id", None):
        return None
    cached = getattr(user, "_lb_team", False)
    if cached is not False:
        return cached
    row = db.execute(_team_ids_of(user.employee_id).limit(1)).first()
    tid = row[0] if row else None
    try:
        user._lb_team = tid
    except AttributeError:
        pass
    return tid


def forget_team(user) -> None:
    """팀원 명단을 바꾼 뒤 같은 요청 안에서 다시 읽게 한다."""
    if user is not None and hasattr(user, "_lb_team"):
        try:
            del user._lb_team
        except AttributeError:
            pass


def is_team_member(user, entry: models.Entry | None, db: Session | None = None) -> bool:
    """74 — 이 사용자가 이 **팀 자료**의 팀원인가. 팀 자료가 아니면 늘 거짓."""
    if user is None or entry is None or access_of(entry) != "team" or entry.team_id is None:
        return False
    db = db or object_session(entry)
    return team_id_of(db, user) == entry.team_id


def team_name(entry: models.Entry, db: Session | None = None) -> str | None:
    """팀 자료의 팀 이름(화면, entry.json, 감사용). 팀 자료가 아니거나 팀을 못 찾으면 None."""
    if access_of(entry) != "team" or entry.team_id is None:
        return None
    db = db or object_session(entry)
    t = db.get(models.Team, entry.team_id) if db is not None else None
    return t.name if t is not None else None


# ---- Entry 열람 ----

def visible_entries_filter(user):
    """SQL 조건 — 이 사용자가 볼 수 있는 Entry(models.Entry 기준). query.filter(...) 에 그대로 끼운다.

    상태(초안·확정·휴지통) 조건은 넣지 않는다 — 부르는 쪽이 원래 쓰던 상태 조건과 함께 쓴다."""
    E = models.Entry
    if user is None:
        return false()
    lv = level_of(user)
    if lv >= 3:
        return true()
    conds = [
        E.access == "shared",
        # uploaded_by 는 NULL 일 수 있다(주인 없는 배치의 초안). 그대로 비교하면 NULL 이 되어
        # ~visible_entries_filter() (감사 로그·배치 가져가기의 '숨은 것' 조건)가 그 행을 놓친다 — NULL 안전하게
        and_(E.uploaded_by.isnot(None), E.uploaded_by == user.employee_id),
        E.id.in_(select(models.EntryGrant.entry_id).where(models.EntryGrant.employee_id == user.employee_id)),
        # 74, 82 — 팀 자료와 나만 보기에는 WB 실행자, 초안 담당자 규칙을 쓰지 않는다(그 밖의 사람에게는 개별 허락으로만)
        and_(E.status == "confirmed", E.access.notin_(NO_EXCEPTION_ACCESS),
             E.id.in_(_wb_runner_entry_ids(user.employee_id))),
        # 68 — 사번이 연결된 담당자는 자기가 맡은 초안을 본다(확정되면 다른 자료와 같은 규칙)
        and_(E.status == "draft", E.access.notin_(NO_EXCEPTION_ACCESS), E.id.in_(_draft_assignee_ids(user.employee_id))),
        # 74 — 팀 자료는 그 팀원에게(초안 포함 — 팀원 누구나 정리하고 확정한다)
        and_(E.access == "team", E.team_id.isnot(None), E.team_id.in_(_team_ids_of(user.employee_id))),
    ]
    if lv >= 2:
        conds.append(E.access.notin_(CLOSED_ACCESS))
    return or_(*conds)


def _wb_runner_entry_ids(employee_id):
    """60 — 이 사번이 WorkBench 에서 실행한 해석(묶음 origin.owner)의 파일이 든 Entry id(SQL 부분 질의).
    WB 묶음(wb_analysis_id 있음, 색인)만 보므로 가볍다. owner 는 wb_origin.clean 이 대문자로 남긴다."""
    F, B = models.File, models.Batch
    owner = func.upper(func.json_unquote(func.json_extract(B.origin, "$.owner")))
    return (select(F.entry_id).join(B, B.id == F.batch_id)
            .where(B.wb_analysis_id.isnot(None), F.entry_id.isnot(None), F.location != "trash",
                   owner == (employee_id or "").strip().upper()))


def _draft_assignee_ids(employee_id):
    """68 — 이 사번이 담당자(명부의 사번 연결)로 붙은 Entry id(SQL 부분 질의). 초안 조건은 부르는 쪽이 붙인다.
    명부 사번은 people._from_wb 가 대문자로 남긴다."""
    EA, P = models.EntryAssignee, models.Person
    eid = (employee_id or "").strip().upper()
    return (select(EA.entry_id).join(P, P.id == EA.person_id)
            .where(P.employee_id.isnot(None), P.employee_id == eid))


def is_draft_assignee(user, entry: models.Entry | None, db: Session | None = None) -> bool:
    """68 결정 1 — 이 사용자가 이 **초안**의 담당자인가(사번이 연결된 명부 사람만). 확정·휴지통 자료는 늘 거짓.
    담당자는 그 초안을 보고, 고치고, 파일을 첨부하고, 확정할 수 있다(버리기와 공개 범위는 올린 사람과 LV3 만)."""
    if user is None or entry is None or entry.status != "draft" or not getattr(user, "employee_id", None):
        return False
    if access_of(entry) in NO_EXCEPTION_ACCESS:   # 74 — 팀 초안은 팀원(is_team_member)만, 82 나만 보기는 올린 사람만
        return False
    db = db or object_session(entry)
    if db is None or entry.id is None:
        return False
    sub = _draft_assignee_ids(user.employee_id).where(models.EntryAssignee.entry_id == entry.id).limit(1)
    return db.execute(sub).first() is not None


def assigned_entry_pks(db: Session, user, pks) -> set[int]:
    """75 — 주어진 Entry pk 중 이 사용자가 (사번 연결) 담당자인 것 — 한 번의 질의. 목록에서 can_edit_entry 를
    줄마다 부를 때 미리 읽어 넘긴다(줄마다 질의하지 않게)."""
    pks = [p for p in set(pks) if p is not None]
    if not pks or user is None or not getattr(user, "employee_id", None):
        return set()
    sub = _draft_assignee_ids(user.employee_id).where(models.EntryAssignee.entry_id.in_(pks))
    return {i for (i,) in db.execute(sub)}


def is_entry_assignee(user, entry: models.Entry | None, db: Session | None = None,
                      assigned: set[int] | None = None) -> bool:
    """75 — 이 사용자가 이 **확정** 자료의 담당자(사번이 연결된 명부 사람)이고 그 자료를 볼 수 있는가.
    담당자는 확정한 뒤에도 고치고(분류, 결론, 주의점), 파일을 더하고 빼고, 이슈를 해결로 표시한다.
    휴지통, 공개 범위와 허락은 주지 않는다(can_own_entry). 보는 규칙은 넓히지 않는다 — 못 보는 자료는 고칠 수도 없다.
    팀 자료는 팀원 규칙(is_team_member)만, 82 나만 보기는 올린 사람만. assigned 를 주면(assigned_entry_pks) 질의하지 않는다."""
    if user is None or entry is None or entry.status != "confirmed" or not getattr(user, "employee_id", None):
        return False
    if access_of(entry) in NO_EXCEPTION_ACCESS:
        return False
    db = db or object_session(entry)
    if db is None or entry.id is None:
        return False
    if assigned is not None:
        if entry.id not in assigned:
            return False
    else:
        sub = _draft_assignee_ids(user.employee_id).where(models.EntryAssignee.entry_id == entry.id).limit(1)
        if db.execute(sub).first() is None:
            return False
    return can_view_entry(user, entry, db=db)


def is_wb_runner(db: Session, user, entry: models.Entry) -> bool:
    """60 — 이 사용자가 이 확정 Entry 의 WorkBench 해석 실행자인가(visible_entries_filter 의 같은 조건)."""
    if user is None or entry is None or entry.status != "confirmed" or db is None:
        return False
    if access_of(entry) in NO_EXCEPTION_ACCESS:   # 74 — 팀 자료는 팀원과 LV3, 개별 허락만. 82 나만 보기도
        return False
    sub = _wb_runner_entry_ids(user.employee_id).where(models.File.entry_id == entry.id).limit(1)
    return db.execute(sub).first() is not None


def _grant_holders(db: Session, entry: models.Entry) -> set[str]:
    return {e for (e,) in db.query(models.EntryGrant.employee_id).filter_by(entry_id=entry.id)}


def can_view_entry(user, entry: models.Entry | None, grants=None, db: Session | None = None) -> bool:
    """이 사용자가 이 Entry 를 볼 수 있는가. grants 는 그 Entry 의 허락받은 사번 모음(없으면 db 로 읽는다).

    visible_entries_filter() 와 같은 규칙이다(둘을 함께 고칠 것 — test_access_15 가 둘을 비교한다)."""
    if entry is None or user is None:
        return False
    lv = level_of(user)
    a = access_of(entry)
    if lv >= 3 or a == "shared":
        return True
    if entry.uploaded_by and entry.uploaded_by == user.employee_id:
        return True
    if lv >= 2 and a not in CLOSED_ACCESS:
        return True
    if is_draft_assignee(user, entry, db):   # 68
        return True
    if is_team_member(user, entry, db):   # 74
        return True
    if grants is None:
        grants = _grant_holders(db, entry) if db is not None else set()
    return user.employee_id in grants or is_wb_runner(db, user, entry)


def ensure_visible(db: Session, user, entry: models.Entry | None, detail: str = "entry_not_found") -> models.Entry:
    """볼 수 없으면(없는 것과 똑같이) 404."""
    if entry is None or not can_view_entry(user, entry, db=db):
        raise HTTPException(status_code=404, detail=detail)
    return entry


def visible_entry_pks(db: Session, user, pks) -> set[int]:
    """주어진 Entry pk 중 볼 수 있는 것 — 한 번의 질의."""
    pks = [p for p in set(pks) if p is not None]
    if not pks:
        return set()
    if is_admin(user):
        return set(pks)
    return {i for (i,) in db.query(models.Entry.id).filter(models.Entry.id.in_(pks), visible_entries_filter(user))}


def file_visible(db: Session, user, f: models.File | None) -> bool:
    """파일은 그 파일이 든 Entry 를 볼 수 있을 때만 보인다. Entry 가 없는 파일(배치에서 빠진 것)은
    그 배치를 올린 사람·LV3 만."""
    if f is None:
        return False
    if f.entry_id is None:
        if is_admin(user):
            return True
        b = db.get(models.Batch, f.batch_id) if f.batch_id else None
        return bool(b is not None and b.uploader and user is not None and b.uploader == user.employee_id)
    return can_view_entry(user, db.get(models.Entry, f.entry_id), db=db)


# ---- Entry 쓰기 ----

def is_uploader(user, entry: models.Entry) -> bool:
    return bool(user is not None and entry.uploaded_by and entry.uploaded_by == user.employee_id)


def can_review(user, entry: models.Entry) -> bool:
    """53 — 검토 서명: 확정 자료, LV2 이상이고 작성자 본인이 아니다(검토 = 다른 사람의 눈)."""
    return entry.status == "confirmed" and can_write_shared(user) and not is_uploader(user, entry)


def can_unreview(user, entry: models.Entry) -> bool:
    """53 — 서명 취소: 서명한 사람 또는 LV3."""
    return bool(entry.reviewed_by) and user is not None and (
        user.employee_id == entry.reviewed_by or is_admin(user))


def can_edit_entry(user, entry: models.Entry, assigned: set[int] | None = None) -> bool:
    """Entry 수정·복원·파일 추가와 빼기·판 정리 — 올린 사람(LV1 이상) 또는 LV3.
    68 — 초안이면 담당자도(고치기, 첨부, 나누기와 합치기). 초안 버리기와 공개 범위는 can_own_entry 로 따로 막는다.
    75 — 확정 자료도 담당자가 고친다(is_entry_assignee). 확정 자료의 휴지통은 can_own_entry(service.trash).
    assigned 는 목록에서 미리 읽은 담당 자료 pk(assigned_entry_pks)."""
    if user is None or not can_write(user):
        return False
    return (is_admin(user) or is_uploader(user, entry) or is_draft_assignee(user, entry)
            or is_team_member(user, entry)   # 74 — 팀 자료의 팀원
            or is_entry_assignee(user, entry, assigned=assigned))


def can_own_entry(user, entry: models.Entry) -> bool:
    """68 — 담당자에게는 주지 않는 일(초안 버리기, 공개 범위와 허락) — 올린 사람(LV1 이상) 또는 LV3.
    74 — 팀 자료는 그 팀원도(팀원 누구나 올린 사람과 같다)."""
    if user is None or not can_write(user):
        return False
    return is_admin(user) or is_uploader(user, entry) or is_team_member(user, entry)


def ensure_can_edit(user, entry: models.Entry) -> None:
    require_writer(user)
    if not can_edit_entry(user, entry):
        raise HTTPException(status_code=403, detail="not_uploader")


def can_manage_access(user, entry: models.Entry) -> bool:
    """공유/일반 바꾸기·개별 허락 — 올린 사람 + LV3. 블록된 자료는 LV3 만(올린 사람도 못 바꾼다). 68 — 담당자는 아니다.
    82 — 나만 보기 자료는 올린 사람과 LV3 만(팀원 규칙은 팀 자료에만 쓰이므로 여기서 따로 막을 것은 없다)."""
    if not can_own_entry(user, entry):
        return False
    return is_admin(user) or access_of(entry) != "blocked"


def can_set_owner_only(user, entry: models.Entry) -> bool:
    """82 — '나만 보기' 로 두기: 올린 사람과 LV3 만. 팀 자료의 다른 팀원은 못 한다(자기도 못 보게 되는 일이라).
    올린 사람이 없는 자료(주인 없는 묶음의 초안)는 LV3 만."""
    if user is None or not can_write(user):
        return False
    return is_admin(user) or is_uploader(user, entry)


def ensure_can_manage_access(user, entry: models.Entry, new_access: str | None = None,
                             team_id: int | None = None) -> None:
    """공개 단계 바꾸기·허락 주기/회수 권한. new_access='blocked' 이거나 지금 블록이면 LV3 만(403 level3_required).
    74 — new_access='team' 은 LV3(아무 팀) 또는 팀원(자기 팀으로만, 403 team_member_required). team_id 는
    resolve_team 이 정한 값(검사만 한다)."""
    ensure_can_edit(user, entry)
    if not can_own_entry(user, entry):   # 68 — 초안 담당자는 고칠 수는 있어도 공개 범위는 못 바꾼다
        raise HTTPException(status_code=403, detail="not_uploader")
    if not is_admin(user) and (access_of(entry) == "blocked" or new_access == "blocked"):
        raise HTTPException(status_code=403, detail="level3_required")
    if new_access == "owner_only" and access_of(entry) != "owner_only" and not can_set_owner_only(user, entry):
        raise HTTPException(status_code=403, detail="uploader_required")   # 82
    if new_access == "team" and not is_admin(user):
        mine = team_id_of(object_session(entry), user)
        if mine is None or (team_id is not None and team_id != mine):
            raise HTTPException(status_code=403, detail="team_member_required")


# 82 — WorkBench 보내기에서 고른 공개 단계를 묶음(batches.preset)에 남기는 열쇠. 처리(ingest/process.py)가 초안에 쓴다
BATCH_ACCESS_KEY = "access"
BATCH_ACCESS_VALUES = ("normal", "owner_only")


def batch_access(batch) -> str | None:
    """82 — 묶음에 남긴 공개 단계('owner_only' 만 의미가 있다). 없으면 None(기본 규칙 default_access)."""
    p = getattr(batch, "preset", None)
    v = p.get(BATCH_ACCESS_KEY) if isinstance(p, dict) else None
    return v if v == "owner_only" else None


def default_access(db: Session, employee_id) -> tuple[str, int | None]:
    """74 결정 9 — 새 초안의 공개 단계 기본값: 올린 사람이 팀원이면 ('team', 그 팀), 아니면 ('normal', None)."""
    if not employee_id or db is None:
        return "normal", None
    row = db.execute(_team_ids_of(employee_id).limit(1)).first()
    return ("team", row[0]) if row else ("normal", None)


def resolve_team(db: Session, user, entry: models.Entry, team_id: int | None) -> int:
    """74 — 공개 단계를 'team' 으로 둘 때 쓸 팀. 준 값이 있으면 그 팀(없는 팀이면 404 team_not_found),
    없으면 지금 팀 자료면 그 팀, 아니면 사용자 자기 팀(없으면 422 team_required)."""
    if team_id is not None:
        if db.get(models.Team, team_id) is None:
            raise HTTPException(status_code=404, detail="team_not_found")
        return team_id
    if access_of(entry) == "team" and entry.team_id is not None:
        return entry.team_id
    mine = team_id_of(db, user)
    if mine is None:
        # 팀이 없는 사람은 팀 자료를 만들 수 없다(403). LV3 는 팀을 골라야 한다(422)
        raise HTTPException(status_code=422 if is_admin(user) else 403,
                            detail="team_required" if is_admin(user) else "team_member_required")
    return mine


def access_brief(entry: models.Entry) -> dict:
    """화면용 공개 단계 한 덩어리 — {access, label}. 일반(기본)은 label 없음(배지를 그리지 않는다)."""
    a = access_of(entry)
    out = {"access": a, "label": None if a == "normal" else ACCESS_LABELS[a]}
    if a == "team":   # 74 — 팀 이름(화면 배지, entry.json)
        out["team"] = {"id": entry.team_id, "name": team_name(entry)}
    return out


class _System:
    """내부 호출용 '모두 보는' 사용자(CLI·워커·테스트의 직접 검색). API 요청에는 쓰지 않는다."""
    employee_id = "system"
    level = 3
    wb_admin = False
    is_admin = True
    status = "active"


SYSTEM = _System()
