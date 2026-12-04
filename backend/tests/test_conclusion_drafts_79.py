"""79 — 결론 초안 시범(계획 36 2번). Ollama 는 모의한다. 초안 저장소와 보고서 색인은 임시 폴더 SQLite, 자료는 logbook_test."""
import json
from types import SimpleNamespace

import httpx
import pytest

from app.report_index import drafts
from app.report_index.extractors import VERSION
from app.report_index.store import IndexStore
from app.routers.conclusion_drafts import get_draft_store

GOOD = "크레인 받침부 구조 강도 검토 결과 최대 응력 180 MPa 로 허용응력 235 MPa 이내이며 재질은 AH36 이다."


@pytest.fixture
def store(tmp_path):
    return IndexStore(tmp_path / "idx" / "index.sqlite3")


@pytest.fixture
def dstore(tmp_path):
    return drafts.DraftStore(tmp_path / "drafts" / "drafts.sqlite3")


def put_doc(store, f, e, chunks, state="ready"):
    store.upsert_document(
        file_id=f.id, entry_id=e.id, name=f.name, path="원본", sha256=f.sha256, version=VERSION,
        metadata={"registered_sha256": f.sha256, "rel_path": f.rel_path, "vault_rel": e.vault_rel, "entry_id": e.id},
        chunks=[{"locator": loc, "text": text} for loc, text in chunks], state=state)


def fake_chat(answer):
    calls = []

    def chat(messages, *, model):
        calls.append(messages)
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
    chat.calls = calls
    return chat


# ---- 순수 함수 ----

def test_text_quality_drops_broken_ocr():
    assert drafts.text_quality(GOOD) > 0.8
    assert drafts.text_quality("ㅁ ㅂ ㄱ ▒ ▒ ※ ㅎ ▓ ▒ ㅁ ㄹ ▒ ▓ ㅊ ㅋ ▒ ▓ ▒ ㅁ ㅂ ㄱ ▒ ▒ ※ ㅎ ▓ ▒ ㅁ ㄹ ▒") < 0.6
    assert drafts.text_quality("") == 0.0


def test_pick_excerpts_prefers_conclusion_keeps_order_and_each_report():
    f1, f2 = SimpleNamespace(id=1, name="a.pdf", sha256="s1"), SimpleNamespace(id=2, name="b.pdf", sha256="s2")
    body = "일반 본문 내용입니다. 하중 조건과 경계 조건을 설명한다. " * 3
    c1 = [{"locator": f"page:{i}", "text": body} for i in range(1, 30)]
    c1.append({"locator": "page:30", "text": "5. 결 론 " + GOOD})
    c2 = [{"locator": "page:1", "text": "가정: 해치 코밍은 강체로 단순화하였다. " * 3}]
    picked = drafts.pick_excerpts([(f1, c1), (f2, c2)])
    locs = [(p["file_id"], p["locator"]) for p in picked]
    assert (1, "page:30") in locs and (2, "page:1") in locs
    assert locs == sorted(locs, key=lambda x: (x[0], int(x[1].split(":")[1])))   # 보고서, 쪽 순서
    assert [p["id"] for p in picked] == [f"S{i}" for i in range(1, len(picked) + 1)]
    assert sum(len(p["text"]) for p in picked) <= drafts.BUDGET and len(picked) <= drafts.MAX_EXCERPTS


def test_parse_answer_drops_uncited_and_unknown_sources():
    ex = [{"id": "S1", "text": GOOD}, {"id": "S2", "text": "가정"}]
    c, cav = drafts.parse_answer(json.dumps({"conclusion": "응력 180 MPa [S1]", "caveats": [
        "단순화 [S2]", "출처 없음", "없는 출처 [S9]", 3]}), ex)
    assert c == "응력 180 MPa [S1]" and cav == ["단순화 [S2]"]
    assert drafts.parse_answer(json.dumps({"conclusion": "출처 없는 결론"}), ex) == ("", [])
    # 여러 줄은 한 줄로 편다 — 출처 없는 문단이 대조를 빠져나가지 않고 줄 번호가 항목과 맞는다(Codex 검토)
    c, cav = drafts.parse_answer(json.dumps({"conclusion": "최대 응력은 999 MPa이다.\n\n검토를 수행했다 [S1]",
                                             "caveats": ["가정\n단순화 [S2]"]}), ex)
    assert c == "최대 응력은 999 MPa이다. 검토를 수행했다 [S1]" and cav == ["가정 단순화 [S2]"]
    assert drafts.checks_for(c, cav, ex) == [{"line": 0, "missing": ["999"]}]
    with pytest.raises(drafts.DraftError):
        drafts.parse_answer("not json", ex)
    with pytest.raises(drafts.DraftError):
        drafts.parse_answer("[1, 2]", ex)


def test_strip_refs_and_decision_status():
    assert drafts.strip_refs("강재 [S355] 응력 180 MPa [S1, S2].") == "강재 [S355] 응력 180 MPa."
    assert drafts.strip_refs("재질은 [S355, S1]이다.") == "재질은 [S355]이다."   # 출처와 섞인 값은 남긴다(Codex 검토)
    assert drafts.decision_status("응력 [S1]", ["가정 [S2]"], "응력", "가정") == "adopted"
    assert drafts.decision_status("응력 [S1]", ["가정 [S2]"], "응력 180", "가정") == "edited"
    assert drafts.decision_status("응력 [S1]", [], "응력", "") == "adopted"


def test_generate_checks_numbers_per_line():
    f = SimpleNamespace(id=1, name="a.pdf", sha256="s1")
    chunks = [{"locator": "page:1", "text": GOOD}, {"locator": "page:2", "text": "가정: 해치 코밍은 강체로 단순화하였다. 두께 12 mm."}]
    chat = fake_chat({"conclusion": "최대 응력 180 MPa, 재질 SM490A [S1]", "caveats": ["두께 12 mm 로 가정 [S1]"]})
    d = drafts.generate("크레인 검토", [(f, chunks)], chat=chat)
    assert d["status"] == "new" and d["cited"] == ["S1"]
    # 결론 줄: SM490A 는 S1 에 없다. 주의점 줄: 12 는 S2 에만 있는데 S1 을 인용했다 — 다른 줄의 출처를 빌리지 않는다
    assert d["checks"] == [{"line": 0, "missing": ["SM490A"]}, {"line": 1, "missing": ["12"]}]
    assert "자료 제목: 크레인 검토" in chat.calls[0][1]["content"]
    empty = drafts.generate("x", [(f, chunks)], chat=fake_chat({"conclusion": "", "caveats": []}))
    assert empty["status"] == "empty"
    with pytest.raises(drafts.DraftError):
        drafts.generate("x", [(f, [{"locator": "page:1", "text": "짧음"}])], chat=chat)


def test_window_keeps_conclusion_of_long_chunk():
    text = "가" * 1700 + " 결론: 만족한다"
    assert "결론" in drafts._window(text, 1500) and len(drafts._window(text, 1500)) == 1500
    assert drafts._window("짧은 글", 1500) == "짧은 글"


def test_claim_blocks_second_decider(dstore):
    f = SimpleNamespace(id=1, name="a", sha256="s")
    d = dstore.add(1, "E1", drafts.generate("x", [(f, [{"locator": "page:1", "text": GOOD}])],
                                            chat=fake_chat({"conclusion": "결론 [S1]", "caveats": []})))
    assert dstore.claim(d, "A") and not dstore.claim(d, "B")
    assert not dstore.decide(d, status="rejected", by="B")   # 잡지 않은 사람은 정하지 못한다
    dstore.release(d)
    assert dstore.get(d)["status"] == "new" and dstore.claim(d, "B")
    assert dstore.claim(d, "C", now=__import__("time").time() + drafts.CLAIM_SECONDS + 1)   # 멈춘 잡기는 5분 뒤 풀린다


# ---- 대상 고르기와 실행 ----

@pytest.fixture
def world(db, client, make_user, make_entry_file, auth_headers, store, dstore):
    make_user("A100001", name="작성자")
    make_user("Z900009", name="관리자", level=3)
    a, a_r = make_entry_file(title="크레인 검토", name="크레인.pdf")
    b, b_r = make_entry_file(title="계류 검토", name="계류.pdf")
    done, done_r = make_entry_file(title="결론 있음", name="완료.pdf")
    done.conclusion = "사람이 쓴 결론"
    db.commit()
    put_doc(store, a_r, a, [("page:1", GOOD)])
    put_doc(store, done_r, done, [("page:1", GOOD)])
    # b 는 색인 없음 → 대상 아님
    client.app.dependency_overrides[get_draft_store] = lambda: dstore
    return SimpleNamespace(a=a, b=b, done=done, h=auth_headers("A100001"), admin=auth_headers("Z900009"))


def test_candidates_and_run(db, store, dstore, world):
    ids = [e.entry_id for e, _ in drafts.candidates(db, store, dstore)]
    assert ids == [world.a.entry_id]   # 색인 없는 자료, 결론 있는 자료는 빠진다
    assert [e.entry_id for e, _ in drafts.candidates(db, store, dstore, entry_codes=[world.done.entry_id])] == [world.done.entry_id]
    lines = []
    out = SimpleNamespace(write=lines.append, flush=lambda: None)
    r = drafts.run(db, store, dstore, chat=fake_chat({"conclusion": "응력 180 MPa [S1]", "caveats": []}), out=out)
    assert r == {"made": 1, "empty": 0, "failed": 0, "stopped": None}
    assert drafts.candidates(db, store, dstore) == []   # 같은 지시문 판은 다시 만들지 않는다
    assert len(drafts.candidates(db, store, dstore, force=True)) == 1


def test_run_stops_when_ollama_unreachable(db, store, dstore, world):
    def down(messages, *, model):
        raise httpx.ConnectError("refused")
    out = SimpleNamespace(write=lambda s: None, flush=lambda: None)
    r = drafts.run(db, store, dstore, chat=down, out=out)
    assert r["stopped"] == "ollama_unreachable" and dstore.latest() == []


# ---- API ----

def _make(db, store, dstore, conclusion="응력 180 MPa [S1]", caveats=("단순화 [S1]",)):
    drafts.run(db, store, dstore, chat=fake_chat({"conclusion": conclusion, "caveats": list(caveats)}),
               out=SimpleNamespace(write=lambda s: None, flush=lambda: None))
    return dstore.latest()[0]


def test_api_admin_only_list_and_adopt(client, db, store, dstore, world):
    d = _make(db, store, dstore)
    assert client.get("/api/admin/conclusion-drafts", headers=world.h).status_code == 403
    r = client.get("/api/admin/conclusion-drafts", headers=world.admin).json()
    item = r["items"][0]
    assert item["entry_id"] == world.a.entry_id and item["conclusion_text"] == "응력 180 MPa"
    assert item["caveats_text"] == ["단순화"] and item["excerpts"][0]["cited"] is True and item["stale"] is False
    assert r["summary"]["counts"]["new"] == 1 and r["summary"]["adopt_rate"] is None
    body = {"action": "adopt", "conclusion": "응력 180 MPa", "caveats": "단순화", "version": item["version"],
            "review_seconds": 42}
    res = client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json=body)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "adopted" and res.json()["entry"]["conclusion"] == "응력 180 MPa"
    db.expire_all()
    db.refresh(world.a)
    assert world.a.conclusion == "응력 180 MPa" and world.a.caveats == "단순화"
    # 한 번만 정한다
    assert client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json=body).status_code == 409
    s = client.get("/api/admin/conclusion-drafts", headers=world.admin).json()["summary"]
    assert s["counts"]["adopted"] == 1 and s["adopt_rate"] == 1.0 and s["median_review_seconds"] == 42


def test_api_edit_reject_and_version_conflict(client, db, store, dstore, world):
    d = _make(db, store, dstore)
    item = client.get("/api/admin/conclusion-drafts", headers=world.admin).json()["items"][0]
    stale = {"action": "adopt", "conclusion": "고친 결론", "caveats": "", "version": item["version"] - 1}
    assert client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json=stale).status_code == 409
    assert dstore.get(d["id"])["status"] == "new"   # 자료를 못 고쳤으면 초안도 그대로
    empty = {"action": "adopt", "conclusion": "  ", "version": item["version"]}
    assert client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json=empty).status_code == 422
    ok = {**stale, "version": item["version"], "review_seconds": 99999}
    r = client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json=ok).json()
    assert r["status"] == "edited"
    row = dstore.get(d["id"])
    assert row["review_seconds"] == 3600.0 and 0 <= row["similarity"] < 1
    # 버리기는 자료를 고치지 않는다(근거 파일이 지금 파일과 다르면 '옛 근거')
    f = SimpleNamespace(id=1, name="a", sha256="s")
    other = dstore.add(world.a.id, world.a.entry_id, drafts.generate(
        "x", [(f, [{"locator": "page:1", "text": GOOD}])], chat=fake_chat({"conclusion": "다른 결론 [S1]", "caveats": []})))
    assert client.get("/api/admin/conclusion-drafts", headers=world.admin).json()["items"][0]["stale"] is True
    r = client.post(f"/api/admin/conclusion-drafts/{other}/decide", headers=world.admin, json={"action": "reject"})
    assert r.json() == {"status": "rejected"}
    db.expire_all()
    db.refresh(world.a)
    assert world.a.conclusion == "고친 결론"


def test_summary_keeps_decisions_after_regeneration(client, db, store, dstore, world):
    """버린 뒤 --force 로 다시 만들어도 앞선 버림이 채택률에서 사라지지 않는다(Codex 검토)."""
    d = _make(db, store, dstore)
    client.post(f"/api/admin/conclusion-drafts/{d['id']}/decide", headers=world.admin, json={"action": "reject"})
    drafts.run(db, store, dstore, force=True, chat=fake_chat({"conclusion": "응력 180 MPa [S1]", "caveats": []}),
               out=SimpleNamespace(write=lambda s: None, flush=lambda: None))
    r = client.get("/api/admin/conclusion-drafts", headers=world.admin).json()
    assert [i["status"] for i in r["items"]] == ["new"]
    assert r["summary"]["counts"]["rejected"] == 1 and r["summary"]["counts"]["new"] == 1 and r["summary"]["total"] == 2
