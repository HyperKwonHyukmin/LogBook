"""배치 처리: 제외·해시·분류·DRM·중복 → 묶음 제안 → 초안 Entry (설계 §5.2~5.4)."""
import logging
import os
import re
from datetime import datetime

from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session

from .. import access, audit, models
from ..entries import naming
from ..entries.files import remove_empty_dirs
from ..convert.job import enqueue_convert, set_signature
from ..extract.job import enqueue_extract
from ..storage.paths import StoragePaths, to_long, walk_root
from ..uploads import hint
from . import duplicates
from .hashing import sha256_of
from .proposal import FileInfo, propose
from .rules import CAESAR_TARGET, classify, is_caesar, is_excluded, safe_ext

MAX_REL_PATH = 1024  # models.File.rel_path 컬럼 길이
MAX_NAME = 255       # models.File.name 컬럼 길이

logger = logging.getLogger(__name__)

DRM_MAGIC = b"HHIDRMC"
def _words(title: str) -> set[str]:
    return naming.title_words(title)


def _find_similar(db: Session, hull_no: str | None, title: str) -> int | None:
    """올리기 때 '비슷한 기존 자료에 추가할까요?' 제안(suggested_entry_id). 확정 때 경고는 entries.quality.similar_entries."""
    if not hull_no:
        return None
    mine = _words(title)
    rows = (
        db.query(models.Entry)
        .join(models.EntryHull, models.EntryHull.entry_id == models.Entry.id)
        .filter(models.Entry.status == "confirmed", models.EntryHull.hull_no == hull_no)
        .all()
    )
    for e in rows:
        theirs = _words(e.title)
        if naming.jaccard(mine, theirs) >= 0.5:
            return e.id
    return None


def _wb_hints(batch: models.Batch) -> list[str]:
    """49 — WorkBench 보내기에서 관리자가 LogBook 에 주려고 적은 글(메모·묶음 이름). 기본 묶음 이름의 'WB #7740' 은
    해석 번호라 뺀다. WB 프로젝트 이름은 넣지 않는다 — '2026 FSRU' 같은 연도가 호선으로 뽑힐 수 있다."""
    o = batch.origin if isinstance(batch.origin, dict) else {}
    name = re.sub(r"WB\s*#\s*\d+", " ", batch.original_name or "", flags=re.IGNORECASE)
    return [t for t in (o.get("note"), name) if isinstance(t, str) and t.strip()]


# 2026-11-06 — WorkBench 프로그램(origin.program)으로 대상을 미리 고른다. Unit 해석(GroupModuleUnit)은 늘 대상 'Unit'.
# SidePassage 는 대상 이름이 정해지지 않아 넣지 않는다(사람이 고른다)
WB_PROGRAM_TARGETS = {"GroupModuleUnit": "Unit"}


def _wb_preset(db: Session, batch: models.Batch) -> dict | None:
    """WorkBench 묶음의 기본 분류 — 지금은 대상만. 목록에 동의어로 있으면 대표 값으로."""
    from .. import vocab

    o = batch.origin if isinstance(batch.origin, dict) else {}
    target = WB_PROGRAM_TARGETS.get(o.get("program"))
    if not target:
        return None
    return {"target": vocab.Vocab(db, "target").canon(target) or target}


def _apply_preset(db: Session, entry: models.Entry, preset: dict) -> None:
    """52 — 올리기 전에 고른 공통 분류(begin 때 이미 정리됨)를 초안에 넣고, 구역·대상이 있으면 제목 초안을 그 형식으로."""
    from ..entries import quality, service
    from .. import people

    if preset.get("zones"):
        service.set_zones(db, entry, preset["zones"])
    if preset.get("target"):
        service.set_tags(db, entry, "target", [preset["target"]])
    ids = [i for i in preset.get("assignees") or [] if isinstance(i, int)]
    persons = [p for p in (db.get(models.Person, i) for i in ids) if p is not None]
    if persons:
        people.set_assignees(db, entry, persons)
    if preset.get("zones") or preset.get("target"):
        db.flush()
        entry.title = quality.TitleContext(db).draft(entry, source=entry.title_source or entry.title) or entry.title


def _noop_progress(step: str, done: int = 0, total: int = 0, force: bool = False) -> None:
    return None


def _block_duplicates(db: Session, storage: StoragePaths, batch: models.Batch,
                      rows: dict[int, models.File]) -> tuple[list[dict], dict[int, object]]:
    """이 배치의 BDF 중 이미 있는 자료(확정·정리 대기, 이 배치 밖)의 BDF 와 완전히 같은 것과, 이 배치 안에서 앞 파일과 같은 것을
    File 행에서 뺀다(rows 에서도). 원본은 지우지 않는다 — _staging/<key> 에 그대로 남는다(탐색기로 넣은 사람은 원본을 옮겨
    버렸을 수 있다. 경로 길이·읽기 실패 제외와 같은 규칙). 돌려주는 것: (excluded 항목, 남은 본 BDF 의 서명 {file_id: Signature})."""
    root = storage.staging / batch.key
    model_rows = [f for f in rows.values() if f.kind == "model" and not f.drm_encrypted]
    if not model_rows:
        return [], {}
    probes, _deferred = duplicates.probe(root, [(f.rel_path, f.size) for f in model_rows],
                                         sha={f.rel_path: f.sha256 for f in model_rows})
    listed = [(f.rel_path, f.size) for f in rows.values()]
    blocked = duplicates.decide(db, probes, files=listed, exclude_batch_id=batch.id)
    by_rel = {f.rel_path.casefold(): f for f in rows.values()}
    for b in blocked:
        for rel in (b.rel, *b.includes):
            f = by_rel.get(rel.casefold())
            if f is not None and f.id in rows:
                rows.pop(f.id)
                db.delete(f)
    if blocked:
        db.flush()
        logger.info("배치 %s: 완전 동일 BDF %d개를 제외(원본은 _staging 에 둠)", batch.key, len(blocked))
    fragments = {i.casefold() for p in probes for i in p.includes}
    signatures = {by_rel[p.rel.casefold()].id: p.sig for p in probes
                  if p.sig is not None and p.rel.casefold() not in fragments
                  and by_rel[p.rel.casefold()].id in rows}
    sizes = {r.casefold(): s for r, s in listed}
    return duplicates.records(blocked, sizes, kept=True), signatures


TASK_SHEET_EXTS = (".xlsx", ".xlsm")


def _try_task_sheet(db: Session, batch: models.Batch, root, long_root: str, listing: list) -> bool:
    """68 — 묶음에 (임시 파일을 빼고) xlsx 하나만 있고 머리 서명이 맞으면 과제 엑셀 묶음으로: 원본을 staging 의
    _task_sheet.xlsx 로 옮기고, 행 목록을 batch.preset['task_sheet'] 에 두고 review 로 끝낸다(File 행·초안을 만들지 않는다).
    다른 파일과 섞였거나, DRM 암호문이거나, 서명이 없으면 False(지금처럼 일반 자료). 파싱은 자식 프로세스에서 제한 시간 안에."""
    from .. import isolated
    from ..config import settings
    from ..entries.task_import import SHEET_FILE, SHEET_KEY
    from .task_sheet import probe

    cands = [(d, n) for d, n in listing if not is_excluded(n)]
    if len(cands) != 1 or not cands[0][1].lower().endswith(TASK_SHEET_EXTS):
        return False
    full = os.path.join(*cands[0])
    try:
        with open(to_long(full), "rb") as fh:
            if fh.read(16).startswith(DRM_MAGIC):
                return False
        res = isolated.run(probe, to_long(full), timeout=settings.extract_timeout)
    except Exception:   # noqa: BLE001 — 읽지 못하면 일반 자료로
        logger.warning("배치 %s 과제 엑셀 확인 실패 — 일반 자료로 처리", batch.key, exc_info=True)
        return False
    if res.get("kind") not in ("task", "error"):
        return False
    sheet = res.get("data") or {"error": res.get("message"), "rows": []}
    sheet["file"] = cands[0][1]
    dest = os.path.join(long_root, SHEET_FILE)
    if os.path.normcase(full) != os.path.normcase(dest):
        os.replace(full, dest)
    batch.preset = {**(batch.preset if isinstance(batch.preset, dict) else {}), SHEET_KEY: sheet}
    batch.state = "review"
    batch.processed_at = datetime.now().replace(microsecond=0)
    db.commit()
    remove_empty_dirs(root)
    logger.info("배치 %s — 과제 엑셀 %d행, 미리보기 대기", batch.key, len(sheet.get("rows") or []))
    return True


def process_batch(db: Session, storage: StoragePaths, batch: models.Batch, progress=None) -> None:
    """progress(step, done, total, force=False) — 정리 대기 화면에 보일 진행 상황(ingest.progress).
    단계: scan(파일 목록) → files(파일마다 제외·분류·DRM·해시·중복) → propose(묶음·호선 추정) → queue(추출·변환 예약)."""
    progress = progress or _noop_progress
    if batch.state != "staged":
        # 이미 처리됐거나(재시도로 큐에 중복 등록 등) 다른 상태면 아무것도 하지 않는다 —
        # 그대로 다시 돌면 File 행이 중복 생성된다(I4, 멱등성).
        logger.info("배치 %s 는 이미 %s 상태 — process_batch 를 건너뜀", batch.key, batch.state)
        return

    root = storage.staging / batch.key
    long_root = walk_root(root)
    excluded: list[dict] = []
    infos: list[FileInfo] = []
    rows: dict[int, models.File] = {}

    def _onerror(exc: OSError) -> None:
        # os.walk 가 하위 폴더 하나를 못 읽어도(권한 등) 배치 전체를 실패시키지 않는다 —
        # 그 폴더 안 파일은 이번엔 못 건너뛰고 남지만, 나머지는 정상 처리된다.
        logger.warning("배치 %s 처리 중 하위 폴더를 읽지 못함(건너뜀): %s", batch.key, exc)

    # 먼저 목록만 훑는다 — 전체 개수를 알아야 화면에 n/N 을 보일 수 있다(이름만 읽어 값싸다).
    progress("scan", 0, 0, force=True)
    listing = [(dirpath, name) for dirpath, _dirs, files in os.walk(long_root, onerror=_onerror) for name in files]
    # 68 — 과제 엑셀 하나만 든 묶음은 초안을 바로 만들지 않고 미리보기(review)로 둔다
    if batch.target_entry_id is None and batch.wb_analysis_id is None and _try_task_sheet(db, batch, root, long_root, listing):
        return
    total = len(listing)
    progress("files", 0, total, force=True)
    for done, (dirpath, name) in enumerate(listing):
        progress("files", done, total)
        full = os.path.join(dirpath, name)
        opened = to_long(full)   # 열 때는 접두사를 뗀다(짧으면) — DRM 이 접두 경로의 .pdf 열기를 막는다
        # rel 은 문자열을 직접 잘라 만든다(os.path.relpath 는 abspath 를 다시 타서
        # 끝 공백·점을 지워 버린다 — I1). dirpath 는 os.walk(long_root) 가 준 것이라
        # 항상 long_root 로 시작한다.
        rel = full[len(long_root) + 1:].replace("\\", "/")
        size = 0
        if len(rel) > MAX_REL_PATH or len(name) > MAX_NAME:
            excluded.append({"name": rel, "size": 0, "reason": "path_too_long"})
            continue
        try:
            size = os.path.getsize(opened)
            if is_excluded(name):
                os.remove(opened)
                excluded.append({"name": rel, "size": size})
                continue
            with open(opened, "rb") as fh:
                head = fh.read(16)
            digest = sha256_of(opened)
        except OSError as exc:
            # 파일 하나가 못 읽혀도(권한·레이스로 사라짐 등) 배치 전체는 계속 진행한다 —
            # 사유를 남겨 사람이 나중에 batches.excluded 화면에서 알 수 있게 한다.
            excluded.append({"name": rel, "size": size, "reason": str(exc)})
            logger.warning("배치 %s 처리 중 파일을 건너뜀: %s (%s)", batch.key, rel, exc)
            continue

        # 62 — 확정 자료(vault)뿐 아니라 다른 묶음의 정리 대기 초안 파일과도 비교한다(확정 전에 같은 폴더를
        # 두 번 올리면 보고서 등은 막히지 않아 초안이 둘 생긴다 — '…에 이미 있음' 으로 알린다). 확정 자료를 먼저 가리킨다
        dup = (
            db.query(models.File.id)
            .outerjoin(models.Entry, models.Entry.id == models.File.entry_id)
            .filter(models.File.sha256 == digest, or_(
                models.File.location == "vault",
                and_(models.File.location == "staging", models.Entry.status == "draft",
                     models.File.batch_id != batch.id)))
            .order_by(case((models.File.location == "vault", 0), else_=1), models.File.id)
            .first()
        )
        f = models.File(batch_id=batch.id, rel_path=rel, name=name, ext=safe_ext(name),
                        kind=classify(name), size=size, sha256=digest,
                        duplicate_of_id=dup[0] if dup else None,
                        drm_encrypted=head.startswith(DRM_MAGIC), location="staging")
        db.add(f)
        db.flush()
        rows[f.id] = f
        infos.append(FileInfo(key=f.id, rel_path=rel))

    # 17 — 완전 동일 BDF(탐색기로 넣은 것·큰 파일·동시 업로드 경합). 웹 업로드 마무리가 이미 막은 것은 여기 오지 않는다
    progress("propose", total, total, force=True)
    signatures: dict[int, object] = {}
    if not batch.allow_duplicates:
        blocked_records, signatures = _block_duplicates(db, storage, batch, rows)
        excluded.extend(blocked_records)
        infos = [i for i in infos if i.key in rows]

    if batch.target_entry_id is None:
        # 2026-11-20 — '그래도 올리기' 묶음은 처음 묶음의 초안에 붙인다(정리 뒤 워커의 auto_merge_batch 가 옮긴다)
        from ..entries.draft_attachments import join_target

        joined = join_target(db, batch, [rows[i.key].rel_path for i in infos])
        if joined is not None:
            batch.target_entry_id = joined.id

    known = {h for (h,) in db.query(models.Hull.hull_no)}
    created = 0
    draft_hulls: set[str] = set()   # 43 — 초안에 붙은 호선은 확정을 기다리지 않고 PLM 조회
    # 49 — WorkBench 해석 1건은 자료 1건(부모·세부 검토 작업 폴더가 갈라져 와도). WB 에서 실행한 사람(origin.owner)은
    # 담당자가 아니라 '실행자'로만 보인다(wb_origin.runners) — 담당자는 과제를 맡은 연구원이라 사람이 고른다
    from_wb = batch.wb_analysis_id is not None
    preset = batch.preset if isinstance(batch.preset, dict) and batch.target_entry_id is None else None
    # 56 — 사람이 고른 공통 분류가 없으면 초안마다 자기 폴더·파일 이름으로 비슷한 기존 자료의 구역·대상을 넣는다.
    # 사람이 비워 보냈거나(skip_hint) WorkBench·기존 자료에 추가하는 묶음은 하지 않는다
    chosen = preset if preset and any(preset.get(k) for k in ("zones", "target", "assignees")) else None
    hint_user = None
    if (chosen is None and not from_wb and batch.target_entry_id is None
            and not (preset or {}).get(hint.SKIP_KEY)):
        hint_user = db.query(models.User).filter_by(employee_id=batch.uploader).first()
    if chosen is None and from_wb and batch.target_entry_id is None:
        chosen = _wb_preset(db, batch)
    hinted: dict[str, str] = {}
    # 74 결정 9 — 팀원이 올린 묶음의 초안은 처음부터 팀 자료(재구축 뒤 다시 정리할 때도 같다)
    new_access, new_team = access.default_access(db, batch.uploader)
    if access.batch_access(batch) == "owner_only":   # 82 — WorkBench '나만 보기' 로 보낸 묶음(팀원이어도 덮어쓴다)
        new_access, new_team = "owner_only", None
    term = (db.query(models.Tag).filter_by(kind="target", value=CAESAR_TARGET, alias_of_id=None)
            .filter(models.Tag.listed.is_(True)).first())
    caesar_term = term.value if term is not None else None
    for p in propose(infos, known, single=from_wb, hints=_wb_hints(batch) if from_wb else None,
                     split_top=bool(batch.split_top), whole=bool(batch.whole)):
        # 20 — 호선을 알면 제목 초안을 형식(`3496 · 구별자`)으로, 모르면 예전처럼 폴더/파일 이름. 구역·대상은
        # 사람이 정리 대기에서 고르고, 그때 (사람이 제목을 고치지 않았으면) 제목도 따라 바뀐다
        title = naming.title_draft(p.source, hulls=[p.best_hull] if p.best_hull else []) if p.best_hull else p.title
        entry = models.Entry(title=title or p.title, status="draft", batch_id=batch.id, uploaded_by=batch.uploader,
                             hull_evidence=p.hull_candidates, merge_into_id=batch.target_entry_id,
                             # Targeted upload proposals are temporary. Only their uploader/admin
                             # may see them until files inherit the selected Entry's visibility.
                             access="blocked" if batch.target_entry_id is not None else new_access,
                             team_id=None if batch.target_entry_id is not None else new_team,
                             title_source=p.source or None)
        db.add(entry)
        db.flush()
        entry.entry_id = f"E{entry.id:06d}"
        if p.best_hull:
            db.add(models.EntryHull(entry_id=entry.id, hull_no=p.best_hull, is_primary=True))
            draft_hulls.add(p.best_hull)
        if chosen:
            _apply_preset(db, entry, chosen)
        elif hint_user is not None:
            found = hint.similar_preset(db, hint_user, [p.source or entry.title])
            if found:
                _apply_preset(db, entry, found)
                hinted[entry.entry_id] = found["from_entry"]
        if batch.target_entry_id is None and caesar_term and not (chosen or {}).get("target") and any(
                is_caesar(rows[k].name) for k in p.file_keys):
            from ..entries.service import target_of
            if not target_of(db, entry):   # 74 결정 10 — CAESAR 입력이 든 초안은 대상 '배관'(사람이 고른 대상은 그대로)
                _apply_preset(db, entry, {"target": caesar_term})
        if batch.target_entry_id is None:
            entry.suggested_entry_id = _find_similar(db, p.best_hull, entry.title)
        for key in p.file_keys:
            rows[key].entry_id = entry.id
        created += 1

    if hinted:
        batch.preset = {**(preset or {}), hint.HINTS_KEY: hinted}   # 정리 대기 카드가 '비슷한 기존 자료 E…' 를 보인다
    if draft_hulls:
        from .. import plm_ship   # 43 — 호선 행 + PLM 일괄 조회 작업(설정돼 있을 때만, 워커가 처리)

        plm_ship.register_hulls(db, draft_hulls)
    # 보고서 본문 추출·BDF 변환은 워커가 따로 처리한다(배치 처리를 무겁게 만들지 않게).
    progress("queue", total, total, force=True)
    for f in rows.values():
        enqueue_extract(db, f)
        enqueue_convert(db, f)
    if signatures:
        # 17 — 서명을 변환 전에 적어 둔다: 다음 배치·확정 재검사·정리 대기 칩이 변환을 기다리지 않는다.
        # 변환이 끝나면 같은 값으로 덮거나(include·요소 없음이면) 지운다.
        db.flush()
        for fid, sig in signatures.items():
            row = db.get(models.ModelSummary, fid)
            if row is not None:
                set_signature(row, sig)

    # 웹 업로드가 미리 적어 둔 DRM 거부 목록 등을 지우지 않는다(process_batch 는 배치당 한 번만 돈다).
    batch.excluded = list(batch.excluded or []) + excluded
    batch.processed_at = datetime.now().replace(microsecond=0)
    if created == 0:
        # 초안이 하나도 안 생겼다(전부 제외됨 등) — 확정할 것이 없으니 곧장 done 으로
        # 두고 staging 을 정리한다(M4). 그대로 'processed' 로 두면 아무도 확정하지
        # 않을 초안 없는 배치가 목록에 영원히 남는다.
        batch.state = "done"
        remove_empty_dirs(root)
    else:
        batch.state = "processed"
    db.commit()
    blocked = [x for x in excluded if x.get("reason") == duplicates.REASON_MODEL]
    if blocked:
        # 17 — 워커가 뺀 동일 BDF 도 활동 로그에 남긴다(웹 업로드 마무리와 같은 동작 이름, 대상 자료는 적지 않는다).
        # 배치 처리 트랜잭션은 위에서 끝났다 — 감사 실패가 처리 결과를 되돌리지 않게 따로 커밋한다
        try:
            audit.record(db, storage, actor=batch.uploader, action="UPLOAD_DUPLICATE_BLOCKED", target_type="batch",
                         target_id=batch.key, after={"name": batch.original_name, "files": [x["name"] for x in blocked],
                                                     "source": batch.source, "kept": True})
        except Exception:
            db.rollback()
            logger.exception("배치 %s 의 동일 BDF 감사 기록 실패(처리는 완료됨)", batch.key)
    # 66 — '올리고 바로 확정'을 켠 묶음: 사람이 볼 것이 없는 초안은 곧바로 확정한다(나머지는 올리기와 확정에 남는다).
    # 정리 결과는 위에서 이미 커밋했다 — 자동 확정이 실패해도 초안은 그대로 남는다
    from . import auto_confirm

    try:
        auto_confirm.run(db, storage, batch)
    except Exception:   # noqa: BLE001
        db.rollback()
        logger.exception("배치 %s 자동 확정 실패(초안은 그대로)", batch.key)
