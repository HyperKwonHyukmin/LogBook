"""중점 과제 경과(계획 90, 2026-12-11) — 연구실 전용 /lab/focus: 소속 확인, 토큰 발행, 아는 키만 저장, 목록과 과제 화면."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from app.portal import board_api
from app.portal import focus as focus_mod
from app.portal import server as portal
from app.routers import portal_auth


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
TOKEN = "f" * 32
PEOPLE = {
    "lab-member": {"employee_id": "A2", "name": "연구원", "department": "구조시스템연구실", "level": 2, "is_admin": False},
    "outsider": {"employee_id": "A3", "name": "외부", "department": "설계부", "level": 3, "is_admin": True},
}


def _bundle():
    """Atlas 가 보내는 묶음. 내보내지 않기로 한 칸(경로, 작업 메모, 할 일, 결정)이 실수로 실려 온 경우까지 담았다."""
    return {"published_at": "1999-01-01T00:00:00", "tasks": [
        {"id": "done-one", "title": "끝난 과제", "status": "완료", "started": "2026-10-01",
         "completion": {"date": "2026-11-30", "result": "현업 배포를 마쳤습니다.", "requester": "비밀"}},
        {"id": "mb-engine", "title": "MB 엔진 <개선>", "subtitle": "CSV 에서 FE 모델까지", "status": "진행", "started": "2026-11-12", "touched": "2026-12-10",
         "about": "변환 엔진을 손봐 바로 해석되게 합니다.\n<i>기울임</i> 아님", "use": "WorkBench <Model Builder>",
         "done": ["기준선 97.2점", "점수판 <b>완성</b>"], "limits": ["배 전체 CSV 는 나눠 넣는다"],
         "goal": "사람 손 없이 해석되는 모델을 만든다.\n안 되는 것은 까닭을 남긴다.",
         "now": {"date": "2026-12-11", "text": "변환 평균이 97.2점입니다.\n<u>밑줄</u> 아님", "memo": "숨길 것"},
         "next": ["자동 연결 감점 줄이기", "실제 입력 첫 분류"], "issues": ["표준집 <i>PDF</i> 가 열리지 않음"],
         "milestones": [{"name": "측정 장치", "state": "끝남", "done_at": "2026-11-12", "doneAt": "x", "note": "회귀 장치를 <만듦>", "publicNote": "숨길 것"},
                        {"name": "원인별 처방", "state": "진행"}, {"name": "구조 정리", "state": "남음"}],
         "progress": [{"date": "2026-12-04", "text": "회귀 기준선을 다시 잡았습니다."},
                      {"date": "2026-12-11", "text": "자동 연결 결함을 줄였습니다.\n<b>굵게</b> 아님"}],
         "sources": {"repos": [{"path": "C:\\Coding\\WorkBench"}]}, "brief": {"text": "다음 세션 작업 메모"},
         "todos": [{"text": "할 일 세부"}], "decisions": [{"date": "2026-12-04", "text": "ReviewCatalog.cs 한 곳"}]},
    ]}


@pytest.fixture
def focus_server(tmp_path, monkeypatch):
    target = tmp_path / "store" / "focus.json"
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {
        "departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/api/portal/whoami",
        "login": {"port": 9095, "path": "portal/login"}, "focus_file": str(target)}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    monkeypatch.setattr(portal, "fetch_identity", lambda url, token, timeout=3.0:
                        ("ok", PEOPLE[token]) if token in PEOPLE else ("invalid", None))
    monkeypatch.setattr(board_api, "load_token", lambda *a, **k: TOKEN)
    stats = portal.Stats(tmp_path / "s.json", today=lambda: "2026-12-11")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, stats=stats)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], target, stats
    finally:
        srv.shutdown()
        srv.server_close()


def _get(port, path, cookie=None):
    h = {"Host": "hitess.hd.com"}
    if cookie:
        h["Cookie"] = f"hitess_portal={cookie}"
    try:
        resp = _opener.open(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h), timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read().decode("utf-8")
    return resp.status, dict(resp.headers), resp.read().decode("utf-8")


def _publish(port, body, token=TOKEN, origin=None):
    headers = {"Host": "hitess.hd.com", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if origin:
        headers["Origin"] = origin
    data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/lab/focus", data=data, headers=headers, method="POST")
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, json.loads(raw) if raw.startswith("{") else raw
    return resp.status, json.loads(resp.read().decode("utf-8"))


def _reason(data) -> str:
    with pytest.raises(focus_mod.Reject) as err:
        focus_mod.clean(data)
    return err.value.args[0]


def test_clean_keeps_known_keys_only():
    out = focus_mod.clean(_bundle())
    assert set(out) == {"tasks"}                                              # 발행 시각은 서버가 찍는다(보낸 값은 버림)
    mb = out["tasks"][1]
    assert set(mb) == {"id", "title", "subtitle", "status", "started", "touched", "goal", "about", "use", "now", "next", "issues", "done", "limits",
                       "milestones", "progress", "completion"}
    assert mb["about"].startswith("변환 엔진을") and mb["use"] == "WorkBench <Model Builder>" and mb["touched"] == "2026-12-10"
    assert mb["done"] == ["기준선 97.2점", "점수판 <b>완성</b>"] and mb["limits"] == ["배 전체 CSV 는 나눠 넣는다"]
    first = out["tasks"][0]                                                   # 새 칸이 없는 묶음(앞 판 Atlas)도 그대로 받는다
    assert (first["about"], first["use"], first["touched"], first["done"], first["limits"]) == ("", "", "", [], [])
    assert mb["now"] == {"date": "2026-12-11", "text": "변환 평균이 97.2점입니다.\n<u>밑줄</u> 아님"}     # 현황: 아는 칸만
    assert mb["next"] == ["자동 연결 감점 줄이기", "실제 입력 첫 분류"] and mb["issues"] == ["표준집 <i>PDF</i> 가 열리지 않음"]
    assert out["tasks"][0]["now"] is None and out["tasks"][0]["next"] == [] and out["tasks"][0]["issues"] == []   # 없으면 빈 값
    assert focus_mod.current_steps(mb) == ["원인별 처방"]
    assert mb["milestones"][0] == {"name": "측정 장치", "state": "끝남", "done_at": "2026-11-12", "note": "회귀 장치를 <만듦>"}
    assert mb["milestones"][1]["note"] == ""
    assert mb["milestones"][1]["done_at"] == "" and mb["completion"] is None
    assert out["tasks"][0]["completion"] == {"date": "2026-11-30", "result": "현업 배포를 마쳤습니다."}
    text = json.dumps(out, ensure_ascii=False)
    for leak in ("Coding", "작업 메모", "할 일 세부", "ReviewCatalog", "비밀", "숨길 것"):      # 경로, 메모, 할 일, 결정, 요청자는 남지 않는다
        assert leak not in text
    assert focus_mod.steps_done(mb) == (1, 3) and focus_mod.last_log(mb) == "2026-12-11"


def test_clean_rejects_bad_bundles():
    def one(**change):
        task = {"id": "a", "title": "과제", "status": "진행"}
        task.update(change)
        return {"tasks": [task]}

    assert focus_mod.clean(one())["tasks"][0]["milestones"] == []
    assert _reason([]) == "bad_json" and _reason({"tasks": "x"}) == "bad_json" and _reason({"tasks": ["x"]}) == "bad_json"
    assert _reason(one(id="../etc")) == "bad_id" and _reason(one(id="A")) == "bad_id" and _reason(one(id=3)) == "bad_id"
    assert _reason({"tasks": [one()["tasks"][0], one()["tasks"][0]]}) == "duplicate_id"
    assert _reason(one(status="진행중")) == "bad_status"
    assert _reason(one(title="")) == "missing_text" and _reason(one(title=3)) == "bad_type"
    assert _reason(one(title="가" * (focus_mod.LINE_MAX + 1))) == "text_too_long"
    assert _reason(one(goal="가" * (focus_mod.TEXT_MAX + 1))) == "text_too_long"         # 잘라서 받지 않는다
    assert _reason(one(started="2026-13-45")) == "bad_date" and _reason(one(started="12월")) == "bad_date"
    assert _reason(one(started="20261201")) == "bad_date"                     # 3.11 의 fromisoformat 은 받지만 글자 순서 비교가 틀어진다
    assert _reason(one(title="깨진 \ud800 글자")) == "bad_text"                  # 짝 없는 대리 문자는 파일에 쓸 수 없다
    assert _reason(one(milestones=[{"name": "단계", "state": "완료"}])) == "bad_state"
    assert _reason(one(milestones="x")) == "bad_type" and _reason(one(milestones=["x"])) == "bad_type"
    assert _reason(one(progress=[{"text": "날짜 없음"}])) == "missing_text"
    assert _reason(one(progress=[{"date": "2026-12-11", "text": " "}])) == "missing_text"
    assert _reason(one(progress=[{"date": "2026-12-11", "text": "x"}] * (focus_mod.LOG_MAX + 1))) == "too_many_rows"
    assert _reason(one(completion="끝")) == "bad_type"
    assert _reason(one(now="지금")) == "bad_type" and _reason(one(now={"date": "2026-12-11", "text": " "})) == "missing_text"
    assert _reason(one(now={"date": "12-11", "text": "글"})) == "bad_date"
    assert _reason(one(now={"text": "가" * (focus_mod.NOW_MAX + 1)})) == "text_too_long"
    assert focus_mod.clean(one(now={"text": "날짜 없는 현황"}))["tasks"][0]["now"] == {"date": "", "text": "날짜 없는 현황"}
    assert _reason(one(next="할 일")) == "bad_type" and _reason(one(next=[3])) == "bad_type" and _reason(one(issues=[""])) == "missing_text"
    assert _reason(one(next=["줄"] * (focus_mod.NOTE_MAX + 1))) == "too_many_rows"
    assert _reason(one(issues=["가" * (focus_mod.LINE_MAX + 1)])) == "text_too_long"
    assert _reason(one(about="가" * (focus_mod.ABOUT_MAX + 1))) == "text_too_long" and _reason(one(about=3)) == "bad_type"
    assert _reason(one(use="가" * (focus_mod.LINE_MAX + 1))) == "text_too_long" and _reason(one(touched="어제")) == "bad_date"
    assert _reason(one(done="된 것")) == "bad_type" and _reason(one(limits=["줄"] * (focus_mod.NOTE_MAX + 1))) == "too_many_rows"
    assert _reason(one(milestones=[{"name": "단계", "state": "끝남", "note": "가" * (focus_mod.LINE_MAX + 1)}])) == "text_too_long"
    many = {"tasks": [{"id": f"t{i}", "title": "과제", "status": "구상"} for i in range(focus_mod.TASK_MAX + 1)]}
    assert _reason(many) == "too_many_tasks"


def test_focus_only_for_lab_members(focus_server):
    port, _, _ = focus_server
    status, headers, _ = _get(port, "/lab/focus")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/focus"
    status, headers, _ = _get(port, "/lab/focus/mb-engine")                   # 과제 주소를 받은 사람은 확인 뒤 그 과제로 돌아온다
    assert status == 302 and headers["Location"].endswith("next=/lab/focus/mb-engine")
    assert portal_auth.NEXT_FOCUS.fullmatch("/lab/focus") and portal_auth.NEXT_FOCUS.fullmatch("/lab/focus/mb-engine")
    assert not portal_auth.NEXT_FOCUS.fullmatch("/lab/focus//evil.com") and not portal_auth.NEXT_FOCUS.fullmatch("/lab/focus/a?b")
    assert _get(port, "/lab/focus", "outsider")[0] == 403
    assert _get(port, "/lab/focus/mb-engine", "outsider")[0] == 403


def test_empty_until_published(focus_server):
    port, target, _ = focus_server
    status, headers, text = _get(port, "/lab/focus", "lab-member")
    assert status == 200 and headers["Cache-Control"] == "no-store" and focus_mod.EMPTY in text
    assert _get(port, "/lab/focus/mb-engine", "lab-member")[0] == 404
    lab = _get(port, "/lab", "lab-member")[2]
    assert '<a class="l-row" href="/lab/focus">' in lab and "중점 과제 경과" in lab
    # 파일은 있는데 읽을 수 없으면 '없음'으로 보이지 않고 장애로 알린다(발행한 과제가 사라진 것처럼 보이지 않게, Codex 검토)
    target.parent.mkdir(parents=True)
    target.write_text("{깨진 파일", encoding="utf-8")
    status, _, text = _get(port, "/lab/focus", "lab-member")
    assert status == 503 and focus_mod.BROKEN in text and focus_mod.EMPTY not in text
    assert _get(port, "/lab/focus/mb-engine", "lab-member")[0] == 503
    lab = _get(port, "/lab", "lab-member")                                    # 연구실 첫 화면은 그대로 열리고 행에만 알린다
    assert lab[0] == 200 and "읽을 수 없음" in lab[2] and "아직 서버에 없음" not in lab[2].split('href="/lab/focus"')[1].split("</a>")[0]
    target.write_text(json.dumps({"tasks": [{"id": "a", "title": "과제", "status": "모르는 상태"}]}), encoding="utf-8")
    assert _get(port, "/lab/focus", "lab-member")[0] == 503                   # 모양이 틀린 파일(손으로 둔 것, 옛 판)도 같다
    with pytest.raises(focus_mod.Broken):
        focus_mod.load(target)
    assert focus_mod.load(target.with_name("없는 파일.json")) is None and focus_mod.load(None) is None


def test_publish_needs_token(focus_server, monkeypatch):
    port, target, _ = focus_server
    assert _publish(port, _bundle(), token=None) == (401, {"error": "token_invalid"})
    assert _publish(port, _bundle(), token="x" * 32) == (401, {"error": "token_invalid"})
    assert _publish(port, _bundle(), origin="http://evil.test")[0] == 403     # 브라우저가 다른 사이트에서 보낸 요청
    monkeypatch.setattr(board_api, "load_token", lambda *a, **k: "")          # 토큰이 없으면 API 가 꺼져 있다
    assert _publish(port, _bundle()) == (404, {"error": "api_off"})
    assert not target.exists()
    status, _, _ = _get(port, "/api/lab/focus", "lab-member")                 # 읽는 API 는 없다(화면으로만 본다)
    assert status == 404


def test_publish_and_pages(focus_server):
    port, target, stats = focus_server
    status, data = _publish(port, _bundle())
    assert status == 200 and data["tasks"] == 2 and data["published_at"].startswith("20") and data["published_at"] != "1999-01-01T00:00:00"
    saved = target.read_text(encoding="utf-8")
    for leak in ("Coding", "작업 메모", "할 일 세부", "ReviewCatalog", "1999-01-01"):
        assert leak not in saved
    day = data["published_at"][:10]
    assert f'갱신 <span class="date">{day}</span>' in _get(port, "/lab", "lab-member")[2]

    status, _, text = _get(port, "/lab/focus", "lab-member")
    assert status == 200 and text.count('class="f-card"') == 2
    assert text.index("MB 엔진 &lt;개선&gt;") < text.index("끝난 과제")          # 진행 과제가 위, 완료가 아래
    # 링크는 과제 이름 하나(카드 전체는 ::after 로 덮는다). 소개가 있으면 부제 대신 소개가 보인다
    assert '<h2><a href="/lab/focus/mb-engine">MB 엔진 &lt;개선&gt;</a></h2><p class="ab">변환 엔진을 손봐 바로 해석되게 합니다.<br>&lt;i&gt;기울임&lt;/i&gt; 아님</p>' in text
    assert "CSV 에서 FE 모델까지" not in text
    assert '단계 <span class="date">1/3</span> 끝남, 진행 중 1' in text and '<i class="d"></i><i class="p"></i><i class=""></i>' in text
    assert '마지막 작업 <span class="date">2026-12-10</span>' in text and "경과 글 없음" in text   # 발행일이 아니라 마지막 작업일
    # 카드는 훑어보는 요약: 지금, 쓰는 곳, 다음(첫 줄과 남은 개수), 정할 것. 단계 이름은 과제 화면에서 본다
    assert '<dt>지금</dt><dd class="nw">변환 평균이 97.2점입니다.<br>&lt;u&gt;밑줄&lt;/u&gt; 아님</dd>' in text
    assert "<dt>쓰는 곳</dt><dd>WorkBench &lt;Model Builder&gt;</dd>" in text and "<dt>단계</dt>" not in text
    assert "<dt>다음</dt><dd>자동 연결 감점 줄이기<small>외 1건</small></dd>" in text
    assert '<div class="is"><dt>정할 것</dt><dd>표준집 &lt;i&gt;PDF&lt;/i&gt; 가 열리지 않음</dd></div>' in text and "<u>" not in text
    assert "기준선 97.2점" not in text and "배 전체 CSV" not in text and "회귀 장치" not in text   # 된 것, 한계, 단계 결과는 과제 화면에서만(과제 화면이 목록보다 깊다)
    assert '<a class="sn-a sn-key on" href="/lab">' in text and "<개선>" not in text

    status, _, text = _get(port, "/lab/focus/mb-engine", "lab-member")
    assert status == 200 and "<title>MB 엔진 &lt;개선&gt; - Hi-TESS</title>" in text
    assert '<a href="/lab/focus">중점 과제 경과</a>' in text
    assert text.index("자동 연결 결함을 줄였습니다.") < text.index("회귀 기준선을 다시 잡았습니다.")   # 경과는 최근 것부터
    assert "&lt;b&gt;굵게&lt;/b&gt; 아님" in text and "<b>굵게</b>" not in text
    assert ('<li class="d"><i aria-hidden="true"></i><div><span>측정 장치</span><p>회귀 장치를 &lt;만듦&gt;</p></div>'
            '<em class="date">2026-11-12</em></li>') in text                  # 단계마다 나온 것 한 줄
    assert '<li class="p"><i aria-hidden="true"></i><div><span>원인별 처방</span></div><em>진행 중</em></li>' in text
    assert '<li class=""><i aria-hidden="true"></i><div><span>구조 정리</span></div><em class="f-sr">남음</em></li>' in text   # 남은 단계도 상태 낱말이 있다(화면 낭독기)
    assert 'class="f-goal"' not in text and "사람 손 없이 해석되는 모델을 만든다" not in text   # 소개가 있으면 목표를 다시 적지 않는다
    assert "숨길 것" not in text
    assert "단계<small>1/3 끝남</small>" in text and "고치" not in text          # 읽기 전용: 고치는 단추가 없다
    # 과제 화면: 소개(머리) → 지금과 쓰는 곳 → 지금까지 된 것, 알려진 한계 | 다음 할 일, 정할 것 → 경과 | 단계
    assert '<p class="ab">변환 엔진을 손봐 바로 해석되게 합니다.<br>&lt;i&gt;기울임&lt;/i&gt; 아님</p>' in text
    assert '<span>마지막 작업 <b class="date">2026-12-10</b></span>' in text
    assert ('<section class="f-now u"><div><h2>지금<small><span class="date">2026-12-11</span> 기준</small></h2>'
            '<p class="t">변환 평균이 97.2점입니다.<br>&lt;u&gt;밑줄&lt;/u&gt; 아님</p></div>'
            '<div class="f-use"><h2>쓰는 곳</h2><p>WorkBench &lt;Model Builder&gt;</p></div></section>') in text
    assert '<section class="f-sec f-done"><h2>지금까지 된 것</h2><ul><li>기준선 97.2점</li><li>점수판 &lt;b&gt;완성&lt;/b&gt;</li></ul></section>' in text
    assert '<section class="f-sec f-lim"><h2>알려진 한계</h2><ul><li>배 전체 CSV 는 나눠 넣는다</li></ul></section>' in text
    assert '<section class="f-sec f-next"><h2>다음 할 일</h2><ol><li>자동 연결 감점 줄이기</li><li>실제 입력 첫 분류</li></ol></section>' in text
    assert '<section class="f-sec f-dec"><h2>정할 것</h2><ul><li>표준집 &lt;i&gt;PDF&lt;/i&gt; 가 열리지 않음</li></ul></section>' in text
    assert (text.index('class="f-now u"') < text.index('class="f-sec f-done"') < text.index('class="f-sec f-next"')
            < text.index('class="f-log"') < text.index('class="f-ms"'))
    # 경과 글과 끝난 단계가 한 시간축에 최근 것부터 놓인다
    mark = '<li class="m"><time class="date" datetime="2026-11-12">2026-11-12</time><p><b>단계 끝남</b><span>측정 장치</span></p></li>'
    assert mark in text and text.index("회귀 기준선을 다시 잡았습니다.") < text.index(mark)
    for leak in ("Coding", "작업 메모", "할 일 세부", "ReviewCatalog"):
        assert leak not in text

    text = _get(port, "/lab/focus/done-one", "lab-member")[2]
    assert "현업 배포를 마쳤습니다." in text and '<small class="date">2026-11-30</small>' in text and "아직 적은 경과가 없습니다." in text
    assert 'class="f-now' not in text and 'class="f-grid one"' in text        # 현황과 단계를 적지 않은 과제는 그 칸이 없다
    # 현황이 없는 과제의 목록 카드는 가장 최근 경과 글로 대신한다(같은 날짜면 뒤에 적은 글)
    old = {"tasks": [{"id": "old", "title": "옛 묶음", "status": "진행",
                      "progress": [{"date": "2026-12-10", "text": "오전: 연결 실패"}, {"date": "2026-12-10", "text": "오후: 연결 복구"},
                                   {"date": "2026-12-01", "text": "시작"}]}]}
    assert _publish(port, old)[0] == 200
    text = _get(port, "/lab/focus", "lab-member")[2]
    assert '<dt>최근</dt><dd class="nw">오후: 연결 복구</dd>' in text and "<dt>지금</dt>" not in text
    assert _get(port, "/lab/focus/none", "lab-member")[0] == 404
    assert _get(port, "/lab/focus/%3Cscript%3E", "lab-member")[0] == 404
    assert stats.recent(1)[0][1]["go"]["focus"] == 4                          # 목록 2 + 과제 화면 2(404 는 세지 않는다)


def test_publish_replaces_whole_file(focus_server):
    port, target, _ = focus_server
    assert _publish(port, _bundle())[0] == 200
    before = target.read_text(encoding="utf-8")
    # 틀린 묶음은 거절하고 앞 판을 그대로 둔다
    assert _publish(port, b"not json") == (400, {"error": "bad_json"})
    assert _publish(port, b"\xff\xfe") == (400, {"error": "bad_json"})
    assert _publish(port, b"[" * 3000 + b"]" * 3000) == (400, {"error": "bad_json"})          # 깊게 겹친 JSON
    assert _publish(port, b'{"tasks":[{"id":"a","title":"\\ud800","status":"\xec\xa7\x84\xed\x96\x89"}]}') == (400, {"error": "bad_text"})
    assert _publish(port, {"tasks": [{"id": "a", "title": "과제", "status": "모름"}]}) == (400, {"error": "bad_status"})
    big = {"tasks": [{"id": "a", "title": "과제", "status": "진행", "junk": "가" * focus_mod.BODY_MAX}]}
    assert _publish(port, big) == (413, {"error": "too_large", "max": focus_mod.BODY_MAX})
    assert target.read_text(encoding="utf-8") == before
    # 다시 발행하면 빠진 과제는 화면에서도 사라진다(통째로 바꾸기)
    assert _publish(port, {"tasks": [{"id": "only", "title": "하나만", "status": "구상"}]})[1]["tasks"] == 1
    text = _get(port, "/lab/focus", "lab-member")[2]
    assert "하나만" in text and "끝난 과제" not in text and text.count('class="f-card"') == 1
    assert _get(port, "/lab/focus/mb-engine", "lab-member")[0] == 404
    assert not target.with_name("focus.json.tmp").exists()


def test_save_retries_when_file_is_being_read(tmp_path, monkeypatch):
    """Windows 는 읽는 중인 파일을 바꿔 끼우지 못한다(PermissionError). 잠깐 막힌 것은 다시 하고, 끝내 안 되면 앞 판을 남긴다(Codex 검토)."""
    target = tmp_path / "focus.json"
    one = focus_mod.clean({"tasks": [{"id": "a", "title": "앞 판", "status": "진행"}]})
    two = focus_mod.clean({"tasks": [{"id": "b", "title": "새 판", "status": "진행"}]})
    focus_mod.save(target, one, "2026-12-11T10:00:00")
    real, calls = focus_mod.os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) <= 2:
            raise PermissionError(13, "읽는 중")
        return real(src, dst)

    monkeypatch.setattr(focus_mod.time, "sleep", lambda s: None)
    monkeypatch.setattr(focus_mod.os, "replace", flaky)
    focus_mod.save(target, two, "2026-12-11T11:00:00")
    assert len(calls) == 3 and focus_mod.load(target)["tasks"][0]["title"] == "새 판"

    def blocked(src, dst):
        raise PermissionError(13, "계속 막힘")

    monkeypatch.setattr(focus_mod.os, "replace", blocked)
    with pytest.raises(OSError):
        focus_mod.save(target, one, "2026-12-11T12:00:00")
    assert focus_mod.load(target)["tasks"][0]["title"] == "새 판" and list(tmp_path.iterdir()) == [target]   # 앞 판 그대로, 임시 파일 없음


def test_focus_file_stays_out_of_git():
    assert "logs" in portal.FOCUS_FILE.parts and portal.FOCUS_FILE.name == "focus.json"   # 공개 저장소에 과제 내용을 넣지 않는다
    assert portal.focus_path({"focus_file": ""}) == portal.FOCUS_FILE
    assert ("focus", "중점 과제 경과") in portal.STATS_COLUMNS


def test_timeline_groups_same_day_steps():
    """같은 날 끝난 단계는 한 줄로 묶고, 글이 그 위에 온다(뒤에 적은 글이 먼저). 날짜 없는 끝난 단계와 남은 단계는 시간축에 없다."""
    task = {"progress": [{"date": "2026-11-12", "text": "첫 글"}, {"date": "2026-11-12", "text": "둘째 글"}, {"date": "2026-11-20", "text": "나중 글"}],
            "milestones": [{"name": "틀 <1>", "state": "끝남", "done_at": "2026-11-12", "note": ""},
                           {"name": "화면", "state": "끝남", "done_at": "2026-11-12", "note": ""},
                           {"name": "날짜 없음", "state": "끝남", "done_at": "", "note": ""},
                           {"name": "남은 것", "state": "남음", "done_at": "", "note": ""}]}
    html = focus_mod._timeline(task)
    assert html.count('class="m"') == 1 and "<b>단계 끝남</b><span>틀 &lt;1&gt;<br>화면</span>" in html
    assert html.index("나중 글") < html.index("둘째 글") < html.index("첫 글") < html.index("단계 끝남")
    assert "날짜 없음" not in html and "남은 것" not in html
    assert "아직 적은 경과가 없습니다." in focus_mod._timeline({"progress": [], "milestones": task["milestones"][2:]})


def test_goal_shows_only_without_about():
    """소개가 없는 과제(앞 판 묶음)만 목표를 따로 보인다. 소개가 있으면 같은 말이 두 번 나오지 않게 뺀다."""
    one = focus_mod.clean({"tasks": [{"id": "a", "title": "과제", "status": "진행", "goal": "옛 <목표>"}]})["tasks"][0]
    assert '<section class="f-goal"><h2>목표</h2><p>옛 &lt;목표&gt;</p></section>' in focus_mod._detail(one)
    assert 'class="f-goal"' not in focus_mod._detail({**one, "about": "소개 글"})

