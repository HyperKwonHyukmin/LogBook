"""82 — 공개 단계 'owner_only'(나만 보기 — 올린 사람과 LV3 만), WorkBench 보내기의 공개 단계, 새는 길, 재구축 보존.
합성 데이터만(가상 호선 9999)."""
import dataclasses
from datetime import datetime, timedelta

import pytest

from app import access, models, wb_origin
from app.ingest.process import process_batch
from app.routers import integration

OWNER = "P820001"   # 올린 사람(LV2, 배관팀 팀원)
PEER = "M820001"    # 같은 팀 팀원(LV2) — 나만 보기 자료의 WB 실행자이자 담당자로도 붙인다
OUT2, OUT1 = "N820001", "G820001"   # 팀 밖(LV2, LV1)
ADMIN = "A820001"
SECRET = "test-integration-secret-82"
H = {"X-HiTESS-Integration": SECRET}
OCTET = {**H, "Content-Type": "application/octet-stream"}


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setattr(integration, "settings", dataclasses.replace(integration.settings, wb_integration_secret=SECRET))


def _target(db, entry, value):
    t = db.query(models.Tag).filter_by(kind="target", value=value).first()
    if t is None:
        t = models.Tag(kind="target", value=value, listed=True)
        db.add(t)
        db.flush()
    db.add(models.EntryTag(entry_id=entry.id, tag_id=t.id))


@pytest.fixture
def world(db, make_user, make_entry_file):
    make_user(OWNER, name="올린 사람", level=2)
    make_user(PEER, name="같은 팀", level=2)
    make_user(OUT2, name="구조 일반", level=2)
    make_user(OUT1, name="구조 게스트", level=1)
    make_user(ADMIN, name="관리자", level=3)
    pipe = models.Team(name="배관해석82")
    db.add(pipe)
    db.flush()
    db.add_all([models.TeamMember(team_id=pipe.id, employee_id=OWNER), models.TeamMember(team_id=pipe.id, employee_id=PEER)])
    now = datetime.now().replace(microsecond=0)
    priv, pf = make_entry_file(title="나만 보는 해석 모델", hulls=("9999",), name="priv.pdf", kind="report",
                               uploaded_by=OWNER, confirmed_at=now - timedelta(days=1))
    priv.access = "owner_only"
    _target(db, priv, "보관82")
    # 60 — 실행자 예외와 75 — 담당자 예외가 나만 보기를 열지 않는지 보려고 PEER 를 둘 다로 붙인다
    wb_origin.stamp(db.get(models.Batch, pf.batch_id), {"analysis_id": 8201, "owner": PEER.lower(),
                                                         "program": "GroupModuleUnit"})
    person = models.Person(employee_id=PEER, name="같은 팀", source="wb")
    db.add(person)
    db.flush()
    db.add(models.EntryAssignee(entry_id=priv.id, person_id=person.id, sort_order=0))
    normal, _ = make_entry_file(title="구조 해석 일반", hulls=("9999",), name="hull.pdf", kind="report",
                                uploaded_by=OUT2, confirmed_at=now - timedelta(days=1))
    mine, _ = make_entry_file(title="올린 사람 일반 자료", hulls=(), name="mine.pdf", kind="report", uploaded_by=OWNER)
    team, _ = make_entry_file(title="올린 사람 팀 자료", hulls=(), name="team.pdf", kind="report", uploaded_by=OWNER)
    team.access, team.team_id = "team", pipe.id
    draft, _ = make_entry_file(title="나만 보기 초안", status="draft", hulls=(), name="d.pdf", uploaded_by=OWNER)
    draft.access = "owner_only"
    db.add(models.EntryAssignee(entry_id=draft.id, person_id=person.id, sort_order=0))
    db.commit()
    return {"priv": priv.entry_id, "priv_file": pf.id, "normal": normal.entry_id, "mine": mine.entry_id,
            "team": team.entry_id, "draft": draft.entry_id, "pipe": pipe.id}


SEES = {OWNER: True, ADMIN: True, PEER: False, OUT2: False, OUT1: False}


@pytest.mark.parametrize("who", list(SEES))
def test_owner_only_hidden_everywhere(who, world, client, auth_headers):
    h = auth_headers(who)
    ok = SEES[who]
    p = world["priv"]
    r = client.get(f"/api/entries/{p}", headers=h)
    assert r.status_code == (200 if ok else 404), (who, r.text)
    if ok:
        assert r.json()["access"] == "owner_only" and r.json()["label"] == "나만 보기"
    found = {i["entry_id"] for i in client.get("/api/search", headers=h).json()["items"]}
    assert (p in found) is ok
    found = {i["entry_id"] for i in client.get("/api/search", params={"q": "나만 보는"}, headers=h).json()["items"]}
    assert (p in found) is ok
    hl = {x["hull_no"]: x["entries"] for x in client.get("/api/hulls", headers=h).json()}
    base = 0 if who == OUT1 else 1   # 일반 자료 1건(LV2 이상)
    assert hl.get("9999", 0) == base + (1 if ok else 0), (who, hl)
    cards = [c["value"] for c in client.get("/api/targets", headers=h).json()["targets"]]
    assert ("보관82" in cards) is ok
    new = {i["entry_id"] for i in client.get("/api/search", params={"new": "true"}, headers=h).json()["items"]}
    assert (p in new) is (ok and who != OWNER)
    assert client.get("/api/me/news", headers=h).json()["count"] == len(new)
    # 나만 보기 초안 — 담당자(PEER)에게도 열리지 않는다
    assert client.get(f"/api/entries/{world['draft']}", headers=h).status_code == (200 if ok else 404)
    # 파일 받기
    assert client.get(f"/api/files/{world['priv_file']}", headers=h).status_code in ((200,) if ok else (404,))


def test_filter_and_function_agree(world, db):
    rows = {e.entry_id: e for e in db.query(models.Entry)}
    for who in SEES:
        u = db.query(models.User).filter_by(employee_id=who).one()
        by_sql = {eid for (eid,) in db.query(models.Entry.entry_id).filter(access.visible_entries_filter(u))}
        by_fn = {eid for eid, e in rows.items() if access.can_view_entry(u, e, db=db)}
        assert by_sql == by_fn, who
        assert (world["priv"] in by_sql) is SEES[who]


def test_runner_and_assignee_exceptions_closed(world, db):
    peer = db.query(models.User).filter_by(employee_id=PEER).one()
    priv = db.query(models.Entry).filter_by(entry_id=world["priv"]).one()
    draft = db.query(models.Entry).filter_by(entry_id=world["draft"]).one()
    assert access.is_wb_runner(db, peer, priv) is False
    assert access.is_entry_assignee(peer, priv, db) is False
    assert access.is_draft_assignee(peer, draft, db) is False
    assert access.can_edit_entry(peer, priv) is False


def test_lifting_reference_hides_owner_only(world, db):
    from app.lifting_refs import reference_visible_filter

    for who, ok in SEES.items():
        u = db.query(models.User).filter_by(employee_id=who).one()
        got = {eid for (eid,) in db.query(models.Entry.entry_id).filter(reference_visible_filter(u))}
        assert (world["priv"] in got) is ok, who


def test_grant_opens_to_one_person(world, client, auth_headers):
    p = world["priv"]
    assert client.get(f"/api/entries/{p}", headers=auth_headers(OUT1)).status_code == 404
    r = client.put(f"/api/entries/{p}/grants", json={"employee_id": OUT1}, headers=auth_headers(OWNER))
    assert r.status_code == 200, r.text
    assert client.get(f"/api/entries/{p}", headers=auth_headers(OUT1)).status_code == 200
    assert client.get(f"/api/entries/{p}", headers=auth_headers(OUT2)).status_code == 404


def test_access_change_rules(world, client, auth_headers, db, storage):
    from app.ops.registry import read_registry

    mine, team, normal, p = world["mine"], world["team"], world["normal"], world["priv"]
    ho, hp, h2, ha = auth_headers(OWNER), auth_headers(PEER), auth_headers(OUT2), auth_headers(ADMIN)
    # 올린 사람이 자기 일반 자료를 나만 보기로 — 감사 기록과 registry 에 남는다
    d = client.get(f"/api/entries/{mine}", headers=ho).json()
    assert d["can_owner_only"] is True
    r = client.put(f"/api/entries/{mine}/access", json={"access": "owner_only"}, headers=ho)
    assert r.status_code == 200 and r.json()["access"] == "owner_only", r.text
    assert client.get(f"/api/entries/{mine}", headers=h2).status_code == 404
    db.expire_all()
    row = db.query(models.AuditLog).filter_by(action="ENTRY_ACCESS", target_id=mine).one()
    assert row.after == {"access": "owner_only"}
    assert {"entry_id": mine, "access": "owner_only"} in read_registry(storage)["entry_access"]
    # 팀 자료의 다른 팀원은 팀 자료를 고칠 수 있어도 나만 보기로는 못 바꾼다
    d = client.get(f"/api/entries/{team}", headers=hp).json()
    assert d["can_manage_access"] is True and d["can_owner_only"] is False
    r = client.put(f"/api/entries/{team}/access", json={"access": "owner_only"}, headers=hp)
    assert r.status_code == 403 and r.json()["detail"] == "uploader_required"
    # 올린 사람은 된다 — 그러면 팀원도 못 본다
    r = client.put(f"/api/entries/{team}/access", json={"access": "owner_only"}, headers=ho)
    assert r.status_code == 200 and "team" not in r.json()
    assert client.get(f"/api/entries/{team}", headers=hp).status_code == 404
    # 남의 일반 자료는 LV2 라도 못 바꾼다(올린 사람이 아님)
    r = client.put(f"/api/entries/{normal}/access", json={"access": "owner_only"}, headers=hp)
    assert r.status_code == 403
    # 관리자는 남의 자료도. 올린 사람은 계속 보고, 다른 LV2 는 못 본다
    r = client.put(f"/api/entries/{normal}/access", json={"access": "owner_only"}, headers=ha)
    assert r.status_code == 200
    assert client.get(f"/api/entries/{normal}", headers=h2).status_code == 200
    assert client.get(f"/api/entries/{normal}", headers=hp).status_code == 404
    # 올린 사람이 일반으로 풀면 LV2 가 본다(결정 1)
    r = client.put(f"/api/entries/{p}/access", json={"access": "normal"}, headers=ho)
    assert r.status_code == 200
    assert client.get(f"/api/entries/{p}", headers=h2).status_code == 200


def test_draft_patch_and_bulk(world, client, auth_headers, db):
    ho = auth_headers(OWNER)
    d = client.get(f"/api/entries/{world['draft']}", headers=ho).json()
    r = client.patch(f"/api/entries/{world['draft']}", json={"version": d["version"], "access": "normal"}, headers=ho)
    assert r.status_code == 200 and r.json()["access"] == "normal", r.text
    r = client.patch(f"/api/entries/{world['draft']}", json={"version": r.json()["version"], "access": "owner_only"},
                     headers=ho)
    assert r.status_code == 200 and r.json()["access"] == "owner_only", r.text
    r = client.post("/api/entries/bulk-classify", json={"entry_ids": [world["mine"], world["normal"]],
                                                        "access": "owner_only"}, headers=ho).json()
    assert r["changed"] == [world["mine"]]
    assert [f["entry_id"] for f in r["failed"]] == [world["normal"]]


def test_migrate_access_keeps_owner_only(world, db):
    """'private' 가 아니라 'owner_only' 인 까닭 — 시작할 때마다 도는 옛 값 옮기기가 건드리지 않는다."""
    from app import database

    database.migrate_access()
    db.expire_all()
    assert db.query(models.Entry).filter_by(entry_id=world["priv"]).one().access == "owner_only"


def test_registry_and_rebuild_restore(world, db):
    from app.ops import rebuild
    from app.ops.registry import build_registry

    reg = build_registry(db)
    assert {"entry_id": world["priv"], "access": "owner_only"} in reg["entry_access"]
    assert {"entry_id": world["draft"], "access": "owner_only"} in reg["entry_access"]
    for e in db.query(models.Entry):
        e.access, e.team_id = "normal", None
    db.commit()
    rebuild._restore_access(db, reg)
    db.commit()
    assert db.query(models.Entry).filter_by(entry_id=world["priv"]).one().access == "owner_only"
    assert rebuild.access_value("owner_only") == "owner_only"


def test_my_archive_lists_only_my_wb_entries(world, client, auth_headers, db, make_entry_file):
    """내 보관함 — 내가 올린 자료 중 WB 해석에서 온 것만, 크기 합계와 함께. 남에게는 보이지 않는다."""
    from app import wb_origin as w

    # 남이 올린 WB 자료(내 보관함에 들면 안 된다)와 내 WB 아닌 자료(mine)
    other, of = make_entry_file(title="남의 WB 자료", name="o.bdf", kind="model", uploaded_by=OUT2)
    w.stamp(db.get(models.Batch, of.batch_id), {"analysis_id": 8299, "owner": OUT2.lower(), "program": "X"})
    f = db.get(models.File, world["priv_file"])
    f.size = 1234
    db.commit()
    body = client.get("/api/me/archive", headers=auth_headers(OWNER)).json()
    assert [r["entry_id"] for r in body["items"]] == [world["priv"]]
    row = body["items"][0]
    assert row["access"] == "owner_only" and row["label"] == "나만 보기"
    assert row["analyses"] == [{"analysis_id": 8201, "program": "GroupModuleUnit", "project": None, "created_at": None}]
    assert row["files"] == 1 and row["size"] == 1234 and body["size"] == 1234 and body["count"] == 1
    assert row["hulls"] == ["9999"]
    assert client.get("/api/me/archive", headers=auth_headers(PEER)).json()["items"] == []
    assert [r["entry_id"] for r in client.get("/api/me/archive", headers=auth_headers(OUT2)).json()["items"]] == [
        other.entry_id]


# ---- WorkBench 보내기(3-2) ----

def _begin(client, who=OWNER, **extra):
    body = {"name": "WB #8209 · GroupModuleUnit", "via": "my_projects",
            "origin": {"analysis_id": 8209, "owner": who.lower(), "program": "GroupModuleUnit"}, **extra}
    return client.post(f"/api/integration/uploads?as={who}", headers=H, json=body)


def test_features_endpoint(secret, client):
    r = client.get("/api/integration/features", headers=H)
    assert r.status_code == 200 and "owner_only" in r.json()["features"]


def test_wb_send_owner_only_makes_private_draft(secret, client, db, storage, make_user):
    """팀원이 보내도 나만 보기가 팀 기본값을 덮어쓴다. 응답과 registry 에 실제 값이 남는다."""
    from app.ops.registry import read_registry

    make_user(OWNER, level=2)
    pipe = models.Team(name="배관해석82w")
    db.add(pipe)
    db.flush()
    db.add(models.TeamMember(team_id=pipe.id, employee_id=OWNER))
    db.commit()
    r = _begin(client, access="owner_only")
    assert r.status_code == 201, r.text
    assert r.json()["access"] == "owner_only" and "owner_only" in r.json()["features"]
    key = r.json()["key"]
    assert {"key": key, "uploader": OWNER} in read_registry(storage)["owner_only_batches"]
    r = client.put(f"/api/integration/uploads/{key}/chunk", headers=OCTET,
                   params={"as": OWNER, "path": "run/9999_priv.bdf", "offset": 0}, content=b"SOL 101\nCEND\n")
    assert r.status_code == 200, r.text
    r = client.post(f"/api/integration/uploads/{key}/finish?as={OWNER}", headers=H,
                    json={"files": [{"rel_path": "run/9999_priv.bdf", "size": 13}]})
    assert r.status_code == 200 and r.json()["access"] == "owner_only", r.text
    db.expire_all()
    b = db.query(models.Batch).filter_by(key=key).one()
    log = db.query(models.AuditLog).filter_by(action="WB_UPLOAD", target_id=key).one()
    assert log.after["access"] == "owner_only"
    process_batch(db, storage, b)
    db.expire_all()
    [e] = db.query(models.Entry).filter_by(batch_id=b.id).all()
    assert (e.access, e.team_id, e.uploaded_by) == ("owner_only", None, OWNER)


def test_wb_send_default_and_bad_value(secret, client, make_user):
    make_user(OWNER, level=2)
    r = _begin(client)
    assert r.status_code == 201 and r.json()["access"] == "normal"
    r = _begin(client, access="normal")
    assert r.status_code == 201 and r.json()["access"] == "normal"
    r = _begin(client, access="blocked")
    assert r.status_code == 422


def test_registry_keeps_private_batches_without_wb_number(world, db):
    """Codex 검토 P1 — 재구축으로 되살린 묶음(WB 번호 없음)과 사람이 나만 보기로 바꾼 초안의 묶음도 owner_only_batches 에 남는다
    (다음 재구축에서 일반 공개 초안이 되지 않게)."""
    from app.ops.registry import build_registry

    b = models.Batch(key="20261208-000009-o82r", source="inbox", original_name="x", state="processed", uploader=OWNER,
                     preset={access.BATCH_ACCESS_KEY: "owner_only"})
    db.add(b)
    db.commit()
    draft = db.query(models.Entry).filter_by(entry_id=world["draft"]).one()
    draft_batch = db.get(models.Batch, draft.batch_id)
    rows = build_registry(db)["owner_only_batches"]
    assert {"key": b.key, "uploader": OWNER} in rows
    assert {"key": draft_batch.key, "uploader": OWNER} in rows
    priv = db.query(models.Entry).filter_by(entry_id=world["priv"]).one()   # 확정 자료의 묶음은 싣지 않는다(entry.json 이 원천)
    assert db.get(models.Batch, priv.batch_id).key not in {r["key"] for r in rows}


def test_rebuild_staging_keeps_owner_only_batch(db, storage, make_user):
    """재구축은 미확정 초안을 staging 폴더에서 주인 없는 묶음으로 다시 처리한다 — registry 의 owner_only_batches 로
    올린 사람과 나만 보기를 되살린다(없으면 일반 공개 초안이 된다)."""
    from app.ops import rebuild

    make_user(OWNER, level=2)
    key_p, key_n = "20261208-000000-o82p", "20261208-000001-o82n"
    for key in (key_p, key_n):
        f = storage.staging / key / "run" / "a.pdf"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"%PDF 82")
    rebuild._restore_staging(db, storage, {"owner_only_batches": [{"key": key_p, "uploader": OWNER}]})
    db.commit()
    for key, want in ((key_p, ("owner_only", OWNER)), (key_n, ("normal", None))):
        b = db.query(models.Batch).filter_by(key=key).one()
        process_batch(db, storage, b)
        db.expire_all()
        [e] = db.query(models.Entry).filter_by(batch_id=b.id).all()
        assert (e.access, e.uploaded_by) == want, key
