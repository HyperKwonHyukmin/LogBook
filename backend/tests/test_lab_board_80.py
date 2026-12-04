"""80(76 을 합침) — 연구실 운영 기록(옛 LeaderBoard): 주인만 쓰기, rev 충돌, 보기 공유 읽기 전용, 첨부, 1회 옮기기."""
import pytest

from app.lab_ops import access
from app.routers import portal_auth

R1 = "11111111-1111-4111-8111-111111111111"
R2 = "22222222-2222-4222-8222-222222222222"
F1 = "33333333-3333-4333-8333-333333333333"
BASE = "/api/lab-ops/board"


@pytest.fixture
def lab(monkeypatch, wb, make_user, db):
    monkeypatch.setattr(access, "lab_config", lambda path=None: {"departments": ("구조시스템연구실",), "editors": frozenset({"A100001", "A100003"})})
    from app.routers import lab_board
    monkeypatch.setattr(lab_board, "lab_config", lambda path=None: {"departments": ("구조시스템연구실",), "editors": frozenset({"A100001", "A100003"})})
    for eid, name in (("A100001", "주인"), ("A100002", "연구원"), ("A100003", "다른주인")):
        u = make_user(eid, name=name)             # make_user 가 WorkBench 쪽도 만들므로 소속은 뒤에서 덮는다
        u.department = "구조시스템연구실"
        db.commit()
        wb(eid, name=name, department="구조시스템연구실")
    wb("A100009", name="밖", department="선장설계부")


def _as(client, employee_id):
    client.cookies.set(portal_auth.COOKIE, portal_auth.sign(employee_id, 1))


def test_needs_cookie_and_writer(client, lab):
    assert client.get(BASE + "/access").status_code == 401
    _as(client, "A100009")
    assert client.get(BASE + "/access").status_code == 403
    _as(client, "A100002")
    a = client.get(BASE + "/access").json()
    assert a["can_write"] is False and a["shared"] == []
    assert client.get(BASE + "/records").json()["detail"] == "board_writer_only"
    assert client.put(BASE + f"/records/{R1}", json={"data": {"kind": "issue"}, "rev": 0}).status_code == 403


def test_records_rev_conflict_and_owner_only(client, lab):
    _as(client, "A100001")
    r = client.put(BASE + f"/records/{R1}", json={"data": {"kind": "issue", "title": "가"}, "rev": 0})
    assert r.status_code == 200 and r.json()["rev"] == 1
    assert client.put(BASE + f"/records/{R1}", json={"data": {"kind": "issue", "title": "나"}, "rev": 1}).json()["rev"] == 2
    stale = client.put(BASE + f"/records/{R1}", json={"data": {"kind": "issue", "title": "다"}, "rev": 1})
    d = stale.json()["detail"]
    assert stale.status_code == 409 and d["code"] == "conflict" and d["current"]["data"]["title"] == "나" and d["current"]["rev"] == 2
    again = client.put(BASE + f"/records/{R1}", json={"data": {"kind": "x"}, "rev": 0})
    assert again.status_code == 409 and again.json()["detail"]["current"]["rev"] == 2
    assert client.put(BASE + f"/records/{R2}", json={"data": {"kind": "x"}, "rev": 3}).json()["detail"]["code"] == "missing"
    assert client.put(BASE + f"/records/{R2}", json={"data": [1], "rev": 0}).status_code == 422
    assert client.put(BASE + "/records/NOT-A-UUID", json={"data": {}, "rev": 0}).status_code == 422
    recs = client.get(BASE + "/records").json()["records"]
    assert [(x["id"], x["data"]["title"]) for x in recs] == [(R1, "나")]

    _as(client, "A100003")                        # 다른 편집자는 내 기록을 못 본다
    assert client.get(BASE + "/records").json()["records"] == []
    assert client.put(BASE + f"/records/{R1}", json={"data": {"kind": "y"}, "rev": 0}).status_code == 200   # 자기 칸에 같은 번호는 별개

    _as(client, "A100001")
    assert client.delete(BASE + f"/records/{R1}", params={"rev": 1}).status_code == 409
    assert client.delete(BASE + f"/records/{R1}", params={"rev": 2}).json()["deleted"] is True
    assert client.delete(BASE + f"/records/{R1}", params={"rev": 2}).json()["deleted"] is True     # 두 번 지워도 같은 답
    assert client.get(BASE + "/records").json()["records"] == []


def test_share_is_read_only_for_chosen_lab_member(client, lab, storage):
    _as(client, "A100001")
    client.put(BASE + f"/records/{R1}", json={"data": {"kind": "strategy", "title": "전략"}, "rev": 0})
    up = client.post(BASE + f"/files/{F1}", content=b"PPTX-bytes", headers={"Content-Type": "application/octet-stream"})
    assert up.status_code == 200 and up.json()["size"] == 10 and len(up.json()["sha256"]) == 64
    assert client.post(BASE + f"/files/{F1}", content=b"again").status_code == 409
    assert client.get(BASE + f"/files/{F1}").content == b"PPTX-bytes"
    st = client.get(BASE + "/share").json()
    assert {p["employee_id"] for p in st["candidates"]} == {"A100002", "A100003"} and st["viewers"] == []
    assert client.put(BASE + "/share/viewers", json={"viewers": ["A100009"]}).status_code == 422     # 연구실 밖
    assert client.put(BASE + "/share/viewers", json={"viewers": ["A100001"]}).status_code == 422     # 자기 자신
    assert client.put(BASE + "/share/viewers", json={"viewers": ["a100002"]}).json()["viewers"] == [{"employee_id": "A100002", "name": "연구원"}]

    _as(client, "A100002")
    assert client.get(BASE + "/access").json()["shared"] == [{"employee_id": "A100001", "name": "주인"}]
    assert client.get(BASE + "/shared/A100001/records").json()["records"][0]["data"]["title"] == "전략"
    assert client.get(BASE + f"/shared/A100001/files/{F1}").content == b"PPTX-bytes"
    assert client.get(BASE + "/shared/A100003/records").status_code == 404                          # 허용 안 한 주인
    assert client.put(BASE + f"/records/{R1}", json={"data": {"kind": "x"}, "rev": 1}).status_code == 403

    _as(client, "A100003")
    assert client.get(BASE + "/shared/A100001/records").status_code == 404

    _as(client, "A100001")
    assert client.delete(BASE + f"/files/{F1}").json()["deleted"] is True
    assert client.get(BASE + f"/files/{F1}").status_code == 404
    assert client.delete(BASE + "/share").json()["viewers"] == []
    _as(client, "A100002")
    assert client.get(BASE + "/shared/A100001/records").status_code == 404


def test_file_checks_sha_and_cleans_row_when_move_fails(client, lab, storage, monkeypatch):
    from app.routers import lab_board
    _as(client, "A100001")
    assert client.post(BASE + f"/files/{F1}", content=b"original").status_code == 200
    path = lab_board._file_path(storage, "A100001", F1)
    path.write_bytes(b"changed!")
    assert client.get(BASE + f"/files/{F1}").json()["detail"] == "file_corrupt"

    real = lab_board.os.replace

    def boom(*_a, **_k):
        raise PermissionError("share gone")
    monkeypatch.setattr(lab_board.os, "replace", boom)
    r = client.post(BASE + f"/files/{R2}", content=b"bytes")
    assert r.status_code == 500 and r.json()["detail"] == "file_store_failed"
    monkeypatch.setattr(lab_board.os, "replace", real)
    assert client.post(BASE + f"/files/{R2}", content=b"bytes").status_code == 200     # 행이 남지 않아 같은 번호로 다시 올린다


def test_import_once(client, lab):
    _as(client, "A100001")
    body = {"records": [{"id": R1, "data": {"kind": "meeting"}, "created_at": "2026-11-01T09:00:00", "updated_at": "2026-11-02T09:00:00"},
                        {"id": R2, "data": {"kind": "issue"}}]}
    assert client.post(BASE + "/import", json={"records": [{"id": R1, "data": {}}, {"id": R1, "data": {}}]}).status_code == 422
    assert client.post(BASE + "/import", json=body).json()["imported"] == 2
    recs = client.get(BASE + "/records").json()["records"]
    assert [x["id"] for x in recs] == [R1, R2] and recs[0]["updated_at"] == "2026-11-02T09:00:00"
    assert client.post(BASE + "/import", json=body).status_code == 409
