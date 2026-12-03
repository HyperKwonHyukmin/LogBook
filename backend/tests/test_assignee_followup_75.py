"""75 — 담당자가 확정 뒤에도 자료를 고치고(휴지통, 공개 범위는 아님), 파일을 기다리는 내 과제를 센다."""
import pytest

from app import access, models

OWNER, ASSIGNEE, OTHER, GUEST = "U750001", "U750002", "U750003", "G750001"


@pytest.fixture
def users(make_user):
    make_user(OWNER, name="올린 사람", level=2)
    make_user(ASSIGNEE, name="담당 일반", level=2)
    make_user(OTHER, name="다른 일반", level=2)
    make_user(GUEST, name="담당 게스트", level=1)


def _assign(db, entry, employee_id, name):
    p = db.query(models.Person).filter_by(employee_id=employee_id).first()
    if p is None:
        p = models.Person(employee_id=employee_id, name=name, source="wb")
        db.add(p)
        db.flush()
    db.add(models.EntryAssignee(entry_id=entry.id, person_id=p.id, sort_order=0))
    db.commit()


def test_confirmed_assignee_edits_but_cannot_trash_or_change_access(users, db, client, auth_headers, make_entry_file):
    e, _ = make_entry_file(status="confirmed", title="확정 과제", name="r.pdf", uploaded_by=OWNER)
    _assign(db, e, ASSIGNEE, "담당 일반")
    ha, hx = auth_headers(ASSIGNEE), auth_headers(OTHER)
    d = client.get(f"/api/entries/{e.entry_id}", headers=ha).json()
    assert d["can_edit"] is True and d["can_trash"] is False and d["can_manage_access"] is False
    # 담당하지 않은 LV2 는 보기만 한다
    other = client.get(f"/api/entries/{e.entry_id}", headers=hx).json()
    assert other["can_edit"] is False and other["can_trash"] is False
    # 올린 사람은 휴지통도 된다
    assert client.get(f"/api/entries/{e.entry_id}", headers=auth_headers(OWNER)).json()["can_trash"] is True
    r = client.patch(f"/api/entries/{e.entry_id}", json={"version": d["version"], "conclusion": "담당자가 남긴 결론"},
                     headers=ha)
    assert r.status_code == 200, r.text
    assert r.json()["conclusion"] == "담당자가 남긴 결론"
    assert client.patch(f"/api/entries/{e.entry_id}", json={"version": r.json()["version"], "title": "남이 고침"},
                        headers=hx).status_code == 403
    assert client.delete(f"/api/entries/{e.entry_id}", headers=ha).status_code == 403
    assert client.put(f"/api/entries/{e.entry_id}/access", json={"version": r.json()["version"], "access": "shared"},
                      headers=ha).status_code == 403
    db.expire_all()
    assert db.get(models.Entry, e.id).status == "confirmed"


def test_confirmed_assignee_does_not_widen_viewing(users, db, client, auth_headers, make_entry_file):
    """LV1 담당자는 일반 자료를 여전히 못 본다(보는 규칙은 그대로) — 못 보는 자료는 고칠 수도 없다."""
    e, _ = make_entry_file(status="confirmed", title="일반 확정", name="r.pdf", uploaded_by=OWNER)
    _assign(db, e, GUEST, "담당 게스트")
    assert client.get(f"/api/entries/{e.entry_id}", headers=auth_headers(GUEST)).status_code == 404
    u = db.query(models.User).filter_by(employee_id=GUEST).one()
    assert not access.can_edit_entry(u, e)
    # 공유 자료면 보이고, 담당자라 고칠 수 있다
    e.access = "shared"
    db.commit()
    assert access.can_edit_entry(u, e) and not access.can_own_entry(u, e)
    # 미리 읽은 담당 목록을 넘겨도 같은 답(검색 목록 경로)
    assert access.can_edit_entry(u, e, assigned=access.assigned_entry_pks(db, u, [e.id]))
    assert not access.can_edit_entry(u, e, assigned=set())


def test_confirmed_assignee_resolves_issue(users, db, client, auth_headers, make_entry_file):
    e, _ = make_entry_file(status="confirmed", title="이슈 자료", name="r.pdf", uploaded_by=OWNER)
    _assign(db, e, ASSIGNEE, "담당 일반")
    issue = client.post(f"/api/entries/{e.entry_id}/comments", json={"kind": "issue", "body": "하중 조건 확인 필요"},
                        headers=auth_headers(OTHER)).json()
    listed = client.get(f"/api/entries/{e.entry_id}/comments", headers=auth_headers(ASSIGNEE)).json()
    assert any(c["id"] == issue["id"] and c["can_resolve"] for c in listed["items"])
    r = client.post(f"/api/comments/{issue['id']}/resolve", headers=auth_headers(ASSIGNEE))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "resolved"


def test_draft_assignee_cannot_merge_into_wider_confirmed(users, db, client, auth_headers, make_entry_file):
    """초안 담당자가 그 초안을 공개 범위가 더 넓은 확정 자료(자기가 담당자)에 합쳐 확정하면 초안 파일이 넓게 공개된다 — 403."""
    target, _ = make_entry_file(status="confirmed", title="공유 확정", name="t.pdf", uploaded_by=OTHER)
    target.access = "shared"
    draft, _ = make_entry_file(status="draft", title="일반 초안", name="d.pdf", uploaded_by=OWNER)
    b = db.get(models.Batch, draft.batch_id)
    b.state = "processed"
    draft.merge_into_id = target.id
    db.commit()
    for x in (target, draft):
        _assign(db, x, ASSIGNEE, "담당 일반")
    r = client.post(f"/api/entries/{draft.entry_id}/confirm", headers=auth_headers(ASSIGNEE))
    assert r.status_code == 403 and r.json()["detail"] == "merge_access_differs", r.text
    db.expire_all()
    assert db.get(models.Entry, draft.id).status == "draft"


def test_summary_counts_waiting_tasks_for_assignee_only(users, db, client, auth_headers, make_entry_file):
    # 과제 엑셀 초안 모양: 파일 0개 초안(파일을 휴지통 위치로)
    task, f = make_entry_file(status="draft", title="파일 없는 과제", name="x.pdf", uploaded_by=OWNER)
    f.location = "trash"
    b = db.get(models.Batch, task.batch_id)
    b.state = "processed"
    db.commit()
    _assign(db, task, ASSIGNEE, "담당 일반")
    mine = client.get("/api/batches/summary", headers=auth_headers(ASSIGNEE)).json()
    assert mine["waiting_tasks"] == 1 and mine["drafts"] == 0
    # 엑셀을 넣은 사람(담당자 아님)에게는 세지 않는다 — 과제 수십 건이 한 사람에게 몰리지 않게
    assert client.get("/api/batches/summary", headers=auth_headers(OWNER)).json()["waiting_tasks"] == 0
    # 파일이 들어오면 '확정할 초안'으로 넘어간다
    f.location = "staging"
    db.commit()
    after = client.get("/api/batches/summary", headers=auth_headers(ASSIGNEE)).json()
    assert after["waiting_tasks"] == 0 and after["drafts"] == 1
