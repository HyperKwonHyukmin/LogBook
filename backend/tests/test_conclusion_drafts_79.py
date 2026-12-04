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
    chat = fake_chat({"conclusion": "최대 응력 180 MPa, 재질 SM490A [S1]", "caveats": ["재질은 AH36 이며 두께 12 mm [S1]"]})
    d = drafts.generate("크레인 검토", [(f, chunks)], chat=chat)
    assert d["status"] == "new" and d["cited"] == ["S1"]
    # 결론 줄: SM490A 는 S1 에 없다. 주의점 줄: 12 는 S2 에만 있는데 S1 을 인용했다 — 다른 줄의 출처를 빌리지 않는다
    assert d["checks"] == [{"line": 0, "missing": ["SM490A"]}, {"line": 1, "missing": ["12"]}]
    assert "자료 제목: 크레인 검토" in chat.calls[0][1]["content"]
    empty = drafts.generate("x", [(f, chunks)], chat=fake_chat({"conclusion": "", "caveats": []}))
    assert empty["status"] == "empty"
    with pytest.raises(drafts.DraftError):
        drafts.generate("x", [(f, [{"locator": "page:1", "text": "짧음"}])], chat=chat)


# 2026-12-04 E000346 실제 초안: 앞은 발췌를 베끼고 끝에 발췌에 없는 '추가 검증이 필요하다' 를 붙였다
E346 = ("현재 LNGC 선종의 표준선인 3380 호선에 대한 전선 무게 분포 조정 및 부력 적용 해석 수행 LNGC 선종 중 이전 2937 호선의 "
        "반목에 의한 변형 문제로 구조 보강안 작성 기존 보강 형태를 현장 작업성 및 구조 배치를 고려한 최적 구조안으로 개선하고자 함 "
        "배경 해석 내용 전선 해석 결과, 등가 응력 및 반목 반력 값 검토에 따라 개선 여지 있음을 확인함 결론")
ASSUME = "해석 모델은 선체를 탄성체로 가정하였으며 용접부 잔류응력은 고려하지 않았다. 하중은 정수 중 조건만 적용하였다. 추가 검토가 필요하다."


def test_ground_caveats_drops_added_followups_and_invented():
    ex = [{"id": "S1", "text": ASSUME}, {"id": "S2", "text": E346}]
    kept, dropped = drafts.ground_caveats([
        "해석은 전선 무게 분포 조정 및 부력 적용 해석을 기반으로 이루어졌으나, 실제 구조물의 변형과 보강 효과는 추가적인 현장 검증이 필요하다. [S2]",
        "최적 구조안의 적용은 현장 작업성과 구조 배치를 고려하였으나, 실제 설치 가능성과 유지보수 편의성은 추가적인 검토가 필요하다. [S2]",
        "실제 구조물의 거동은 계측으로 따로 확인해야 한다. [S2]",
        "선체를 탄성체로 가정했고 용접부 잔류응력은 고려하지 않았다. [S1]",
        "정수 중 하중 조건만 적용했으므로 다른 하중 조건에는 바로 쓰기 어렵다. [S1]",
        "2937호선의 반목 변형 문제를 계기로 한 해석이라 다른 선종에 그대로 적용하기 어렵다. [S2]",
        "용접부 잔류응력은 추가 검토가 필요하다. [S1]",   # 발췌에 '추가 검토' 가 있으면 둔다
    ], ex)
    # 셋째('따로 확인해야 한다')는 v3 에서 머리말 없는 일반론으로 잡힌다(앞부분이 적용 범위가 아니라 자르지도 않는다)
    assert [d["reason"] for d in dropped] == ["added_followup", "added_followup", "added_followup"]
    assert dropped[0]["text"].startswith("해석은 전선")
    assert len(kept) == 4 and kept[0].startswith("선체를") and kept[-1].startswith("용접부")
    # 다른 발췌를 인용하면 그 발췌로만 잰다(S2 를 인용하고 S1 의 말을 쓰면 뺀다)
    assert drafts.ground_caveats(["선체를 탄성체로 가정했다. [S2]"], ex)[1][0]["reason"] == "low_overlap"


def test_generate_keeps_dropped_caveats_and_store_migrates(tmp_path):
    f = SimpleNamespace(id=1, name="a.pptx", sha256="s1")
    chat = fake_chat({"conclusion": "개선 여지가 있음을 확인했다 [S1]", "caveats": [
        "보강 효과는 추가적인 현장 검증이 필요하다 [S1]", "반목 반력 값을 검토했다 [S1]"]})
    d = drafts.generate("반목", [(f, [{"locator": "slide:2", "text": E346}])], chat=chat)
    assert d["caveats"] == ["반목 반력 값을 검토했다 [S1]"] and d["prompt_version"] == "conclusion-v3"
    assert d["dropped"] == [{"text": "보강 효과는 추가적인 현장 검증이 필요하다 [S1]", "reason": "added_followup"}]
    assert "일반론" in chat.calls[0][0]["content"]
    # 옛 저장소(dropped 열 없음)도 열면 열을 더한다
    import sqlite3
    old = tmp_path / "old.sqlite3"
    with sqlite3.connect(old) as c:
        c.execute("CREATE TABLE drafts (id INTEGER PRIMARY KEY, entry_pk INTEGER NOT NULL, entry_code TEXT, created_at REAL NOT NULL,"
                  " model TEXT, prompt_version TEXT, conclusion TEXT, caveats TEXT, excerpts TEXT, cited TEXT, checks TEXT,"
                  " sources TEXT, seconds REAL, status TEXT NOT NULL DEFAULT 'new', decided_by TEXT, decided_at REAL,"
                  " final_conclusion TEXT, final_caveats TEXT, review_seconds REAL, similarity REAL)")
        c.execute("INSERT INTO drafts (entry_pk, created_at, status) VALUES (1, 0, 'new')")
    s = drafts.DraftStore(old)
    assert s.latest()[0]["dropped"] == []
    new_id = s.add(2, "E2", d)
    assert s.get(new_id)["dropped"] == d["dropped"]


def test_trim_followup_keeps_scope_and_drops_restatement():
    # 145 시범(2026-12-04)에서 통째로 빠졌던 적용 범위 문장
    assert drafts.trim_followup("해석은 도킹 및 진수 조건만을 고려하였으며, 다른 조건의 반력은 추가 검토가 필요하다. [S2]") \
        == "해석은 도킹 및 진수 조건만을 고려하였다. [S2]"
    assert drafts.trim_followup("하중은 relief valve setting 압력 작용 시의 하중만 고려했으므로 다른 하중 조건에 대해서는 "
                                "추가 검토가 필요하다. [S1, S3]") == "하중은 relief valve setting 압력 작용 시의 하중만 고려했다. [S1, S3]"
    assert drafts.trim_followup("족장 길이방향 대칭 조건을 가정하였으며, 실제 설치 환경과의 일치성을 확인하기 위해 추가 검토가 필요하다. [S1]") \
        == "족장 길이방향 대칭 조건을 가정하였다. [S1]"
    # 앞부분이 되풀이(적용 범위 아님)이거나 끊을 이음 어미가 없으면 자르지 않는다
    assert drafts.trim_followup("해석은 유한요소 모델링에 기반하며, 실제 현장 조건과의 일치성을 확인하기 위해 추가 검토가 필요하다. [S1]") is None
    assert drafts.trim_followup("TP_End_2 등 초기 응력이 허용 응력을 넘는 구성요소는 추가 검토가 필요하다. [S1]") is None
    ex = [{"id": "S1", "text": ASSUME.replace(" 추가 검토가 필요하다.", "")}]
    kept, dropped = drafts.ground_caveats(["하중은 정수 중 조건만 적용하였으며, 다른 조건은 추가 검토가 필요하다. [S1]"], ex)
    assert kept == ["하중은 정수 중 조건만 적용하였다. [S1]"] and dropped[0]["reason"] == "trimmed_followup"


def test_generate_retries_then_drops_chinese():
    f = SimpleNamespace(id=1, name="a.pdf", sha256="s1")
    reports = [(f, [{"locator": "page:1", "text": GOOD}])]
    mixed = {"conclusion": "최대應力为177.34 MPa [S1]", "caveats": ["支撑结构 安全 [S1]", "용접부 잔류응력 미고려 [S1]"]}
    answers = [mixed, {"conclusion": "최대 응력 177.34 MPa [S1]", "caveats": []}]
    calls = []

    def chat(messages, *, model):
        calls.append(messages)
        return json.dumps(answers[len(calls) - 1], ensure_ascii=False)
    d = drafts.generate("x", reports, chat=chat)
    assert len(calls) == 2 and calls[1][-1]["content"] == drafts.RETRY_KOREAN and calls[1][-2]["role"] == "assistant"
    assert d["conclusion"] == "최대 응력 177.34 MPa [S1]" and d["status"] == "new"
    # 다시 물어도 섞이면 그 문장을 빼고 이유를 남긴다(결론이 빠지면 근거 부족)
    d = drafts.generate("x", reports, chat=fake_chat(mixed))
    assert d["status"] == "empty" and d["conclusion"] == ""
    assert [(x["reason"], x.get("field", "caveat")) for x in d["dropped"]][:2] == [("foreign_script", "conclusion"), ("foreign_script", "caveat")]
    # 발췌가 쓰는 한자는 옮겨 써도 된다
    assert not drafts.foreign_script("最大 응력 [S1]", [{"text": "最大 응력 180"}])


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
    # '단순화' 는 _make 의 주의점 근거 — 근거에 없는 주의점은 ground_caveats 가 뺀다
    put_doc(store, a_r, a, [("page:1", GOOD + " 해석은 받침부를 단순화하여 수행하였다.")])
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
    assert item["dropped_text"] == []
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
