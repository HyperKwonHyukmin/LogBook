"""Hi-TESS 안내 페이지(app/portal, 2026-11-30) — 80번의 메인 페이지와 /logbook, /wbdownload 넘기기."""
import json
import re
import threading
import time
import urllib.error
import urllib.request

import pytest
from pathlib import Path

from app.portal import server as portal


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _get(port, path, host=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Host": host} if host else {})
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    return resp.status, dict(resp.headers), resp.read()


@pytest.fixture
def running(tmp_path):
    """임시 portal.json, page.html, 글꼴 폴더로 0번 포트(빈 포트)에 띄운다."""
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({
        "redirects": {"logbook": {"port": 9095}, "wbget": {"port": 9091, "path": "download"},
                      "other": {"url": "http://10.1.2.3:8080/app/"}, "Bad Name": {"port": 1}, "assets": {"port": 2}},
        "legacy_hosts": {"logbook.hd.com": {"port": 9095}, "bad host!": {"port": 1}, "x.hd.com": {"nope": 1}},
        "workbench_version_url": "",
    }), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<style>{{FONT_CSS}}</style><p>{{WB_VERSION_LINE}}</p>", encoding="utf-8")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index-abc.css").write_text(
        "body{x:1}@font-face{font-family:Pretendard Variable;src:url(/assets/PretendardVariable.subset.0-AbC_1.woff2)}"
        "@font-face{font-family:Other;src:url(/assets/o.woff2)}", encoding="utf-8")
    (assets / "PretendardVariable.subset.0-AbC_1.woff2").write_bytes(b"font")
    (assets / "secret.js").write_text("x", encoding="utf-8")
    static = tmp_path / "static"
    (static / "three-0.1.0").mkdir(parents=True)
    (static / "hero.js").write_text("export {}", encoding="utf-8")
    (static / "three-0.1.0" / "three.module.min.js").write_text("// three", encoding="utf-8")
    (static / "notes.txt").write_text("x", encoding="utf-8")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, assets, static)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def test_redirect_keeps_host_path_and_query(running):
    status, headers, _ = _get(running, "/logbook/e/12?x=1&y=%ED%95%9C", host="hitess.hd.com")
    assert status == 302
    assert headers["Location"] == "http://hitess.hd.com:9095/e/12?x=1&y=%ED%95%9C"
    assert headers["Cache-Control"] == "no-store"
    assert _get(running, "/LogBook", host="hitess.hd.com:80")[1]["Location"] == "http://hitess.hd.com:9095/"


def test_redirect_path_prefix_and_url(running):
    assert _get(running, "/wbget", host="hitess.hd.com")[1]["Location"] == "http://hitess.hd.com:9091/download"
    assert _get(running, "/other/x?q=1")[1]["Location"] == "http://10.1.2.3:8080/app/x?q=1"


def test_unknown_host_falls_back_to_first_allowed(running):
    """Host 를 바꿔 보내도 바깥 주소로 넘기지 않는다(허용 목록 첫째 = hitess.hd.com)."""
    assert _get(running, "/logbook", host="evil.example")[1]["Location"] == "http://hitess.hd.com:9095/"
    assert _get(running, "/logbook", host="evil.com/x")[1]["Location"] == "http://hitess.hd.com:9095/"
    assert _get(running, "/logbook", host="10.14.42.145:80")[1]["Location"] == "http://10.14.42.145:9095/"


def test_parse_redirects_rejects_unsafe_values():
    got = portal.parse_redirects({"a": {"port": 1, "path": "download\n"}, "b": {"url": "http://h/x?y=1"},
                                  "c": {"url": "http://h/x#f"}, "d": {"port": 1, "scheme": "ftp"},
                                  "e": {"url": "http://ok/x"}})
    assert got == {"e": {"url": "http://ok/x"}}


def test_config_keeps_previous_on_bad_types(tmp_path):
    cfg_file = tmp_path / "portal.json"
    cfg_file.write_text(json.dumps({"redirects": {"logbook": {"port": 9095}}}), encoding="utf-8")
    cfg = portal.Config(cfg_file).get()
    assert "logbook" in cfg.redirects
    import os
    for bad in ("null", "[]", '{"redirects": []}', '{"hosts": "x"}', "{"):
        cfg_file.write_text(bad, encoding="utf-8")
        stamp = cfg_file.stat().st_mtime + 1 + len(bad)
        os.utime(cfg_file, (stamp, stamp))
        assert "logbook" in cfg.get().redirects, bad


def test_invalid_names_are_skipped(running):
    assert _get(running, "/assets")[0] == 404
    assert _get(running, "/nope")[0] == 404


def test_main_page_and_fonts(running):
    status, headers, body = _get(running, "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    text = body.decode("utf-8")
    assert "PretendardVariable.subset.0-AbC_1.woff2" in text and "Other" not in text and "body{x:1}" not in text
    assert _get(running, "/assets/PretendardVariable.subset.0-AbC_1.woff2")[2] == b"font"
    assert _get(running, "/assets/secret.js")[0] == 404
    assert _get(running, "/healthz")[2] == b"ok"


def test_legacy_host_goes_to_logbook(running):
    """예전 이름 logbook.hd.com(80번)으로 들어온 주소는 경로와 물음표 뒤 값을 그대로 붙여 LogBook(9095)으로 넘긴다.
    2026-11-30 사고: 80번을 안내 페이지가 받으면서 logbook.hd.com/search, /e/12, /sso?code=… 가 모두 404 가 됐다."""
    for path in ("/", "/search?q=9999", "/e/12", "/update-notes/a1", "/sso?code=abc", "/api/system/health",
                 "/auth/windows", "/assets/index-abc.css", "/static/hero.js", "/logbook", "/favicon.ico"):
        status, headers, _ = _get(running, path, host="logbook.hd.com")
        assert status == 302, path
        assert headers["Location"] == "http://logbook.hd.com:9095" + path, path
        assert headers["Cache-Control"] == "no-store"
    assert _get(running, "/x", host="LOGBOOK.hd.com:80")[1]["Location"] == "http://logbook.hd.com:9095/x"
    assert _get(running, "/healthz", host="logbook.hd.com")[2] == b"ok"       # 살아 있는지 보는 주소는 그대로
    assert _get(running, "/", host="hitess.hd.com")[0] == 200                  # 새 이름의 첫 화면은 메인 페이지
    assert _get(running, "/search", host="hitess.hd.com")[0] == 404
    assert _get(running, "/", host="x.hd.com")[0] == 200                       # 잘못 적은 줄은 버린다


def test_static_files(running):
    """첫 화면 3D(hero.js, three.js)는 /static/ 에서 준다. 정해진 확장자와 한 단 폴더만."""
    status, headers, body = _get(running, "/static/hero.js?v=abc")
    assert status == 200 and body == b"export {}" and headers["Content-Type"].startswith("text/javascript")
    assert "immutable" in headers["Cache-Control"]                       # 판 표시가 붙은 주소는 오래 캐시
    assert _get(running, "/static/hero.js")[1]["Cache-Control"] == "no-cache"
    status, headers, _ = _get(running, "/static/three-0.1.0/three.module.min.js")
    assert portal.STATIC_RE.fullmatch("hull-lng.bin") and portal.STATIC_TYPES["bin"] == "application/octet-stream"
    assert status == 200 and "immutable" in headers["Cache-Control"]
    for bad in ("/static/notes.txt", "/static/nope.js", "/static/../server.py", "/static/a/b/c.js",
                "/static/..%2fserver.py", "/static/.env", "/static/"):
        assert _get(running, bad)[0] == 404, bad
    assert _get(running, "/static")[0] == 404                             # 넘기기 이름으로도 쓸 수 없다


def test_asset_version_changes_with_content(tmp_path):
    (tmp_path / "hero.js").write_text("a", encoding="utf-8")
    first = portal.asset_version(tmp_path)
    (tmp_path / "hero.js").write_text("b", encoding="utf-8")
    assert portal.asset_version(tmp_path) != first
    assert portal.asset_version(tmp_path / "none") == "0"


def test_version_line(tmp_path, monkeypatch):
    page_file = tmp_path / "p.html"
    page_file.write_text("[{{WB_VERSION_LINE}}]", encoding="utf-8")
    page = portal.Page(page_file, tmp_path)
    cfg = portal.Config(tmp_path / "none.json")
    assert page.render(cfg) == b"[]"                       # 주소가 없으면 버전 줄을 비운다
    cfg.version_url = "http://x/api/version"
    monkeypatch.setattr(page.versions, "get", lambda url: "1.7.29<b>")
    assert b"<b>" not in page.render(cfg)                  # 값은 이스케이프
    monkeypatch.setattr(page.versions, "get", lambda url: "1.7.29")
    assert page.render(cfg) == "[최신 버전 <code>v1.7.29</code><a class=\"chg\" href=\"#updates\">바뀐 점</a>]".encode("utf-8")


def test_parse_updates_keeps_only_well_formed_entries():
    """WorkBench 가 준 값이라 모양을 확인한다. 이상한 id(경로, 태그)나 날짜, 제목 없는 줄은 버리고 최근 5건만 싣는다."""
    good = [{"id": f"2026-11-{20 + i:02d}-a", "date": f"2026-11-{20 + i:02d}", "title": f"제목 {i}", "app": "앱", "summary": "요약"}
            for i in range(7)]
    bad = [{"id": "../x", "date": "2026-11-01", "title": "t"}, {"id": "ok", "date": "11/01", "title": "t"},
           {"id": "<script>", "date": "2026-11-01", "title": "t"}, {"id": "ok2", "date": "2026-11-01", "title": " "}, "text", None]
    found = portal.parse_updates({"entries": bad + good, "tags": []})
    assert found["total"] == 7 and [item["id"] for item in found["items"]] == [e["id"] for e in good[:5]]
    long = portal.parse_updates({"entries": [{"id": "a", "date": "2026-01-01", "title": "가" * 500, "summary": "나" * 900}]})
    assert len(long["items"][0]["title"]) == 120 and len(long["items"][0]["summary"]) == 240
    assert [c["id"] for c in found["choices"]] == [e["id"] for e in reversed(good)]   # 게시판 '안내 연결'용 목록은 최근 순 전부(78)
    for junk in (None, [], "x", {"entries": "x"}, {"entries": None}):
        assert portal.parse_updates(junk) == {"total": 0, "items": [], "choices": []}


def test_render_updates_escapes_and_links():
    found = portal.parse_updates({"entries": [
        {"id": "2026-11-26-a", "date": "2026-11-26", "title": "<b>굵게</b> & 제목", "app": "Group & Module", "summary": "<img src=x>"},
        {"id": "2026-11-25-b", "date": "2026-11-25", "title": "둘째"}]})
    html = portal.render_updates(found)
    assert 'href="/wbupdates/2026-11-26-a"' in html and '<time datetime="2026-11-26">2026-11-26</time>' in html
    assert "<b>굵게</b>" not in html and "&lt;b&gt;굵게&lt;/b&gt; &amp; 제목" in html and "<img" not in html
    assert "Group &amp; Module" in html and "news-more" not in html          # 다 보였으면 '모두 몇 건' 줄이 없다
    assert "news-none" in portal.render_updates({"total": 0, "items": []})
    many = {"total": 23, "items": found["items"]}
    assert "모두 23건" in portal.render_updates(many)


def test_render_lb_updates_links_and_limit(tmp_path):
    """메인 페이지의 LogBook 업데이트 안내(2026-12-07): /lbupdates/<id> 로 넘기고 최근 3건만, 요약은 이스케이프."""
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"items": [
        {"id": f"2026-11-2{i}-n{i}", "date": f"2026-11-2{i}", "title": f"안내 {i}", "summary": "<img src=x>" if i == 4 else ""}
        for i in range(5)]}), encoding="utf-8")
    items = portal.load_lb_notes(notes)
    html = portal.render_lb_updates(items)
    assert html.count("<li>") == 3 and 'href="/lbupdates/2026-11-24-n4"' in html and "2026-11-21-n1" not in html
    assert "<img" not in html and "&lt;img src=x&gt;" in html and "모두 5건" in html
    assert "news-none" in portal.render_lb_updates([])
    many = [{"id": f"n{i}", "date": "2026-11-01", "title": f"안내 {i}"} for i in range(portal.NOTE_CHOICES)]
    assert f"{portal.NOTE_CHOICES}건 넘게" in portal.render_lb_updates(many)   # 읽기가 NOTE_CHOICES 건에서 잘린다


def test_fetched_keeps_previous_value_on_failure():
    """WorkBench 가 꺼져 있으면 직전 값을 그대로 쓴다(목록이 갑자기 비지 않게)."""
    cache = portal.Fetched(portal.parse_updates, {"total": 1, "items": [{"id": "a"}]})
    cache.refresh("http://127.0.0.1:9/none.json")
    assert cache.value == {"total": 1, "items": [{"id": "a"}]}
    assert cache.get("") == cache.value                                    # 주소가 없으면 읽지 않는다


def test_keep_fresh_rereads_without_visitors(tmp_path):
    """방문이 없어도 WorkBench 버전을 주기적으로 다시 읽는다. WorkBench 버전을 올리면 메인 페이지도 따라 바뀐다."""
    page_file = tmp_path / "p.html"
    page_file.write_text("[{{WB_VERSION_LINE}}]", encoding="utf-8")
    cfg_file = tmp_path / "portal.json"
    cfg_file.write_text(json.dumps({"workbench_version_url": "http://wb.test/api/version"}), encoding="utf-8")
    page, cfg, seen = portal.Page(page_file, tmp_path, tmp_path), portal.Config(cfg_file), []
    versions = iter(["1.7.29", "1.7.30", "1.7.30", "1.7.30"])

    def fake_refresh(url):
        seen.append(url)
        page.versions.value = next(versions, "1.7.30")

    page.versions.refresh = fake_refresh
    stop = threading.Event()
    worker = threading.Thread(target=portal.keep_fresh, args=(page, cfg, stop, 0.02), daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 3
        while len(seen) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        stop.set()
        worker.join(2)
    assert len(seen) >= 2 and set(seen) == {"http://wb.test/api/version"} and not worker.is_alive()
    monkey_free = page.versions.value                     # 화면은 요청을 기다리지 않고 읽어 둔 값을 쓴다
    assert monkey_free == "1.7.30" and "v1.7.30" in page.render(cfg).decode("utf-8")


def test_page_shows_updates(tmp_path, monkeypatch):
    page_file = tmp_path / "p.html"
    page_file.write_text("[{{WB_UPDATES}}]", encoding="utf-8")
    page = portal.Page(page_file, tmp_path, tmp_path)
    cfg = portal.Config(tmp_path / "none.json")
    assert "news-none" in page.render(cfg).decode("utf-8")
    monkeypatch.setattr(page.updates, "get", lambda url: {"total": 1, "items": [
        {"id": "x1", "date": "2026-11-26", "title": "새 안내", "app": "", "summary": ""}]})
    out = page.render(cfg).decode("utf-8")
    assert 'href="/wbupdates/x1"' in out and "새 안내" in out and "{{" not in out


def test_stats_counts_and_hides_ip(tmp_path):
    """날짜별 숫자만 센다. 같은 PC 는 그날 한 번만, IP 는 파일에 남지 않는다. 다시 켜도 그날 숫자와 중복 가림이 이어진다."""
    path, day = tmp_path / "stats.json", ["2026-11-30"]
    stats = portal.Stats(path, today=lambda: day[0])
    stats.hit("10.1.1.1", page=True)
    stats.hit("10.1.1.1", page=True)
    stats.hit("10.1.1.2", go="logbook")
    stats.hit("10.1.1.3", legacy=True)
    stats.save()
    row = json.loads(path.read_text(encoding="utf-8"))["days"]["2026-11-30"]
    assert row == {"page": 2, "visitors": 3, "legacy": 1, "go": {"logbook": 1}}
    assert "10.1.1.1" not in path.read_text(encoding="utf-8")
    again = portal.Stats(path, today=lambda: day[0])          # 서버를 다시 켜도 같은 날의 같은 PC 는 새로 세지 않는다
    again.hit("10.1.1.1", page=True)
    assert again.recent(1)[0][1]["visitors"] == 3 and again.recent(1)[0][1]["page"] == 3
    day[0] = "2026-12-01"                                      # 날이 바뀌면 같은 PC 도 다시 센다
    again.hit("10.1.1.1", go="wbdownload")
    again.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["days"]["2026-12-01"]["visitors"] == 1 and data["today"]["date"] == "2026-12-01"
    assert len(data["today"]["seen"]) == 1


def test_stats_through_server(tmp_path):
    """메인 페이지 열람(GET 만), 문 이동, 예전 주소를 센다. /stats, /healthz, /static 은 세지 않는다."""
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"redirects": {"logbook": {"port": 9095}}, "legacy_hosts": {"logbook.hd.com": {"port": 9095}}}),
                   encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    stats = portal.Stats(tmp_path / "s.json", today=lambda: "2026-11-30")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, stats=stats)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        _get(port, "/")
        _get(port, "/")
        _get(port, "/logbook", host="hitess.hd.com")
        _get(port, "/e/1", host="logbook.hd.com")
        for path in ("/healthz", "/stats", "/nope"):
            _get(port, path)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/", method="HEAD")
        _opener.open(req, timeout=5).read()
        row = stats.recent(1)[0][1]
        assert row == {"page": 2, "visitors": 1, "legacy": 1, "go": {"logbook": 1}}
        status, headers, body = _get(port, "/stats")
        text = body.decode("utf-8")
        assert status == 200 and headers["Cache-Control"] == "no-store"
        assert "2026-11-30" in text and "메인 페이지 열람" in text and "예전 주소" in text and "127.0.0.1" not in text
    finally:
        srv.shutdown()
        srv.server_close()
    assert portal.parse_redirects({"stats": {"port": 1}}) == {}           # 넘기기 이름으로 쓸 수 없다


def test_stats_page_empty():
    assert "아직 기록이 없습니다" in portal.render_stats(portal.Stats(Path("Z:/none/never.json"))).decode("utf-8")


def test_stats_model_fills_days_and_judges(tmp_path):
    """2026-12-04 재구성: 빈 날은 0, 첫 기록 전은 '기록 전', PC 는 더하지 않고 평균, 모르는 문은 '그 밖', 예전 주소 판단."""
    days = {"2026-11-20": {"visitors": 4, "page": 9, "legacy": 2, "go": {"logbook": 3, "wbnews": 1, "새문": 2}},
            "2026-11-25": {"visitors": 2, "page": 3, "legacy": 0, "go": {"board": 5}},
            "2026-12-04": {"visitors": 1, "page": 1, "legacy": 0, "go": {}}}
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"days": days}), encoding="utf-8")
    m = portal.stats_model(portal.Stats(path, today=lambda: "2026-12-04"), 30, clock="09:00")
    rows = {r["date"]: r for r in m["rows"]}
    assert len(m["rows"]) == 30 and m["rows"][-1]["today"] and m["rows"][-1]["date"] == "2026-12-04"
    assert rows["2026-11-19"]["before"] and not rows["2026-11-21"]["before"] and rows["2026-11-21"]["visitors"] == 0
    assert m["avg_last7"] == 0.0 and m["avg_prev7"] == round(6 / 7, 1)         # 11-27~12-03 은 0, 11-20~11-26 은 4 + 2
    doors = {d["key"]: d["n"] for _, ds in m["groups"] for d in ds}
    assert doors["logbook"] == 3 and doors["wbnews"] == 1 and doors["board"] == 5 and doors["other"] == 2
    assert m["legacy"]["last"] == "2026-11-20" and m["legacy"]["quiet"] == 14 and m["legacy"]["clear"]
    html = portal.render_stats(portal.Stats(path, today=lambda: "2026-12-04"), 30, clock="09:00").decode("utf-8")
    assert "정리해도 됩니다" in html and "관리자에게만 보입니다" in html and "가장 오래 기다린 글" not in html
    assert "평균" in html and "집계 중" in html and "·" not in html.split("<style>")[0] + html.split("</style>")[-1]
    with_board = portal.render_stats(portal.Stats(path, today=lambda: "2026-12-04"), 7, board={
        "counts": {"접수": 1, "all": 3, "waiting": 2}, "waiting": 2, "oldest": 5, "statuses": ("접수", "완료")}).decode("utf-8")
    assert "가장 오래 기다린 글" in with_board and "5일째" in with_board and 'href="/board?wait=1"' in with_board


def test_stats_board_section_admin_only(member_server):
    """게시판 처리 현황은 관리자 쿠키가 있을 때만. 없으면 확인하러 보내지 않고 숫자만 보인다."""
    port, _, _ = member_server
    status, _, page = _lab(port, "/stats?days=7", "admin")
    assert status == 200 and "가장 오래 기다린 글" in page and "최근 7일" in page
    assert "가장 오래 기다린 글" not in _lab(port, "/stats", "kim")[2]
    status, headers, anon = _lab(port, "/stats?days=999")
    assert status == 200 and "Location" not in headers and "Windows 계정으로 확인하기" in anon and 'aria-current=page>최근 30일' in anon


def test_status_cache(monkeypatch):
    """서비스 상태: 정상, 점검 중, 응답 없음. 실패하면 직전 값이 아니라 '응답 없음'이다."""
    answers = {"r": {"status": "ready"}, "m": {"maintenance": False}, "h": {"ok": True}}

    class Resp:
        def __init__(self, body): self.body = json.dumps(body).encode()
        def read(self, n=-1): return self.body
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(url, timeout=0):
        if url not in answers:
            raise OSError("refused")
        return Resp(answers[url])

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    cache = portal.StatusCache()
    status = {"workbench": [("ready", "r"), ("maintenance", "m")], "logbook": [("health", "h")]}
    cache.refresh(status)
    assert cache.get() == {"workbench": "ok", "logbook": "ok"}
    answers["m"] = {"maintenance": True}
    cache.refresh(status)
    assert cache.get()["workbench"] == "maint"
    del answers["h"]
    cache.refresh(status)
    assert cache.get()["logbook"] == "down"
    html = portal.render_status("down", "LogBook")
    assert "응답 없음" in html and 'class="svc down"' in html and portal.render_status(None, "x") == ""
    assert 'href="#board"' in html and 'href="#board"' not in portal.render_status("ok", "x")   # 점검이나 응답 없음이면 문의처로


def test_parse_status_and_contact(tmp_path):
    assert portal.parse_status({"a": {"ready": "http://x/r", "bad": "http://x", "health": "ftp://x"}, "b": "x", "c": {}}) == \
        {"a": [("ready", "http://x/r")]}
    assert portal.render_contact({}) == ""
    html = portal.render_contact({"team": "구조시스템연구실", "name": "<홍길동>", "email": "a@b.c", "phone": "1234"})
    assert "&lt;홍길동&gt;" in html and 'href="mailto:a@b.c"' in html and "내선 <code>1234</code>" in html
    cfg_file = tmp_path / "portal.json"
    cfg_file.write_text(json.dumps({"contact": {"team": "연구실", "name": " ", "bogus": "x"}}), encoding="utf-8")
    assert portal.Config(cfg_file).get().contact == {"team": "연구실"}


def test_parse_news_takes_latest_and_drops_middle_dots():
    news = portal.parse_news([
        {"id": "2026-10", "title": "10월호", "number": "통합 2호", "date": "2026-10", "summary": "a"},
        {"id": "2026-11", "title": "26년 11월호", "number": "통합 3호", "date": "2026-11", "summary": "가입자 200명 · 영상 10편"},
        {"id": "../x", "title": "bad"}, "junk"])
    assert news["id"] == "2026-11" and news["summary"] == "가입자 200명, 영상 10편"
    html = portal.render_news(news)
    assert 'href="/wbnews/2026-11/"' in html and "통합 3호 2026-11" in html and "Hi-TESS 소식지 26년 11월호" in html
    assert portal.parse_news({"issues": []}) == {} and portal.render_news({}) == ""


@pytest.fixture
def lab_server(tmp_path, monkeypatch):
    """/lab 을 시험하는 서버. fetch_identity 를 바꿔 LogBook 에 묻지 않는다(쿠키 값 → 사용자)."""
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {
        "departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/api/portal/whoami",
        "login": {"port": 9095, "path": "portal/login"}, "council_url": "https://wb.test:9091/council/",
        "ops": {"port": 9095, "path": "lab-ops"}}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    people = {
        "lab-admin": {"employee_id": "A1", "name": "연구실관리자", "department": "구조시스템연구실", "level": 3, "is_admin": True},
        "lab-member": {"employee_id": "A2", "name": "연구원", "department": "구조시스템연구실", "level": 2, "is_admin": False},
        # 협의체 입구는 WorkBench 관리자(wb_admin) 기준(2026-12-07): LogBook LV3 만 있는 사람은 못 가고, WB 관리자는 LV 와 상관없이 간다
        "lb-only-admin": {"employee_id": "A4", "name": "자료관리자", "department": "구조시스템연구실", "level": 3,
                          "is_admin": True, "wb_admin": False},
        "wb-admin": {"employee_id": "A5", "name": "WB관리자", "department": "구조시스템연구실", "level": 2,
                     "is_admin": False, "wb_admin": True},
        # 다른 부서의 LogBook LV3(WorkBench 관리자 아님)는 연구실 전용에 못 들어간다
        "outsider": {"employee_id": "A3", "name": "<외부>", "department": "설계부", "level": 3, "is_admin": True, "wb_admin": False},
        # 파견으로 소속이 바뀐 WorkBench 관리자는 들어간다(2026-12-10)
        "away-admin": {"employee_id": "A6", "name": "파견관리자", "department": "내업공정부", "level": 3,
                       "is_admin": True, "wb_admin": True},
    }
    asked = []

    def fake(url, token, timeout=3.0):
        asked.append(token)
        if token == "down":
            return "down", None
        return ("ok", people[token]) if token in people else ("invalid", None)

    monkeypatch.setattr(portal, "fetch_identity", fake)
    stats = portal.Stats(tmp_path / "s.json", today=lambda: "2026-11-30")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, stats=stats)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], asked, stats
    finally:
        srv.shutdown()
        srv.server_close()


def _lab(port, path, cookie=None):
    headers = {"Host": "hitess.hd.com"}
    if cookie:
        headers["Cookie"] = f"other=1; hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers)
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read().decode("utf-8")
    return resp.status, dict(resp.headers), resp.read().decode("utf-8")


def test_lab_without_cookie_goes_to_windows_check(lab_server):
    port, asked, _ = lab_server
    status, headers, _ = _lab(port, "/lab")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab"
    assert asked == []                                                 # 쿠키가 없으면 LogBook 에 묻지도 않는다
    status, headers, _ = _lab(port, "/lab/council")
    assert headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/council"
    status, _, text = _lab(port, "/lab?login=unavailable")             # 확인하러 갔다 돌아왔는데 없으면 되풀이하지 않는다
    assert status == 401 and "Windows 계정으로 자동 확인을 할 수 없습니다" in text
    status, _, text = _lab(port, "/lab?login=ok")                      # 확인은 됐는데 쿠키가 없다(차단) → 되돌지 않는다
    assert status == 401 and "쿠키" in text
    status, _, text = _lab(port, "/lab?login=ok", "lab-member")         # 쿠키가 있으면 표시는 무시
    assert status == 200


def test_lab_only_for_department(lab_server):
    port, _, stats = lab_server
    status, headers, text = _lab(port, "/lab", "outsider")
    assert status == 403 and "구조시스템연구실만 접근 가능합니다." in text and "과제 관리 열기" not in text
    assert "&lt;외부&gt;" in text and "<외부>" not in text and headers["Cache-Control"] == "no-store"
    status, _, text = _lab(port, "/lab/council", "outsider")           # 다른 부서의 LogBook LV3 는 협의체로 못 간다
    assert status == 403 and "구조시스템연구실만 접근 가능합니다." in text
    status, _, text = _lab(port, "/lab", "lab-member")
    assert status == 200 and "협의체 과제 관리" in text and "지금 계정은 WorkBench 관리자가 아닙니다" in text
    assert stats.recent(1)[0][1]["go"] == {"lab": 1}


def test_lab_council_only_for_admin(lab_server):
    port, _, stats = lab_server
    status, _, text = _lab(port, "/lab/council", "lab-member")
    assert status == 403 and "WorkBench 관리자만 들어갈 수 있습니다" in text
    status, _, text = _lab(port, "/lab/council", "lb-only-admin")
    assert status == 403 and "WorkBench 관리자만 들어갈 수 있습니다" in text
    status, _, text = _lab(port, "/lab", "lb-only-admin")
    assert '<div class="l-row locked" aria-disabled="true">' in text and 'href="/lab/council"' not in text   # 못 들어가는 방은 링크로 두지 않는다
    status, headers, _ = _lab(port, "/lab/council", "wb-admin")
    assert status == 302 and headers["Location"] == "https://wb.test:9091/council/"
    status, headers, _ = _lab(port, "/lab/council", "lab-admin")
    assert status == 302 and headers["Location"] == "https://wb.test:9091/council/"
    status, _, text = _lab(port, "/lab", "lab-admin")
    assert status == 200 and "지금 계정은 WorkBench 관리자가 아닙니다" not in text and '<a class="l-row" href="/lab/council" target="_blank" rel="noopener">' in text
    assert _lab(port, "/council")[1]["Location"] == "/lab/council"    # 먼저 알린 짧은 주소는 확인을 거친다
    assert stats.recent(1)[0][1]["go"]["council"] == 2                # wb-admin, lab-admin 두 번 넘김


def test_lab_open_to_wb_admin_of_other_department(lab_server):
    """2026-12-10 — 파견으로 소속이 바뀐 WorkBench 관리자도 연구실 전용(입구, 협의체, 운영)에 들어간다."""
    port, _, _ = lab_server
    status, _, text = _lab(port, "/lab", "away-admin")
    assert status == 200 and '<a class="l-row" href="/lab/council" target="_blank" rel="noopener">' in text
    status, headers, _ = _lab(port, "/lab/council", "away-admin")
    assert status == 302 and headers["Location"] == "https://wb.test:9091/council/"
    status, headers, _ = _lab(port, "/lab/ops", "away-admin")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/lab-ops/"
    assert not portal.lab_allowed({"department": "내업공정부", "is_admin": True}, ("구조시스템연구실",))   # 옛 whoami(wb_admin 없음)는 대신하지 않는다
    assert not portal.lab_allowed({"department": "내업공정부", "is_admin": True, "wb_admin": False}, ("구조시스템연구실",))
    assert not portal.lab_allowed({"department": "구조시스템연구실", "wb_admin": True}, ())                 # 설정이 없으면 아무도


def test_lab_ops_for_all_lab_members(lab_server):
    """80 — 연구실 운영은 연구실 전원(관리자 아니어도). 9095 화면으로 넘긴다."""
    port, _, stats = lab_server
    status, _, text = _lab(port, "/lab", "lab-member")
    assert '<a class="l-row big" href="/lab/ops">' in text
    status, headers, _ = _lab(port, "/lab/ops", "lab-member")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/lab-ops/"
    assert _lab(port, "/lab/ops")[1]["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/ops"
    status, _, text = _lab(port, "/lab/ops", "outsider")
    assert status == 403
    assert stats.recent(1)[0][1]["go"]["labops"] == 1


def test_lab_strategy_for_lab_members(lab_server, tmp_path):
    """전략 지도는 연구실 전원. 파일은 git 밖이라 portal.json lab.strategy_file 로 가리키고, 글꼴 자리에 메인 페이지 글꼴을 넣는다."""
    port, _, stats = lab_server
    status, _, text = _lab(port, "/lab", "lab-member")
    assert '<a class="l-row" href="/lab/strategy">' in text
    assert _lab(port, "/lab/strategy")[1]["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/strategy"
    status, _, text = _lab(port, "/lab/strategy", "outsider")
    assert status == 403 and "전략" not in text
    status, _, text = _lab(port, "/lab/strategy", "lab-member")          # 파일이 없으면 안내만
    assert status == 503 and "전략 지도 파일이 아직 서버에 없습니다." in text
    html = tmp_path / "strategy-map.html"
    html.write_text("<style>{{FONT_CSS}}</style><h1>전략 지도</h1>", encoding="utf-8")
    cfg = tmp_path / "portal.json"
    data = json.loads(cfg.read_text(encoding="utf-8"))
    data["lab"]["strategy_file"] = str(html)
    cfg.write_text(json.dumps(data), encoding="utf-8")
    status, headers, text = _lab(port, "/lab/strategy", "lab-member")    # 사이트 메뉴 아래에 지도를 끼운 틀(2026-12-08)
    assert status == 200 and '<main id="main" tabindex="-1" class="frame">' in text and 'src="/lab/strategy/view"' in text
    assert 'class="sitenav"' in text and '<a class="sn-a sn-key on" href="/lab">' in text
    status, headers, text = _lab(port, "/lab/strategy/view", "lab-member")
    assert status == 200 and "<h1>전략 지도</h1>" in text and "{{FONT_CSS}}" not in text
    assert headers["Cache-Control"] == "no-store"
    assert _lab(port, "/lab/strategy/view")[1]["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/strategy"
    assert _lab(port, "/lab/strategy/view", "outsider")[0] == 403
    assert stats.recent(1)[0][1]["go"]["strategy"] == 1                  # 틀 화면만 센다(지도 본문은 세지 않음)


def test_site_nav_lab_key_links_to_lab(lab_server):
    """사이트 메뉴(2026-12-08): 왼쪽은 메인 페이지 구역 순서의 공개 메뉴, 오른쪽 열쇠 '연구실 전용'은 연구실 첫 화면 링크
    (2026-12-09 사용자 결정: 펼침 목록 없음). 관리자 화면은 연구실 첫 화면의 '관리자 전용' 구역에서 연다."""
    port, asked, _ = lab_server
    _, _, member = _lab(port, "/lab", "lab-member")
    nav = member[member.index('<nav class="sitenav"'):member.index("</nav>")]
    assert [m for m in ("프로그램 안내", "다운로드", "업데이트 안내", "사용자 게시판") if m in nav] == ["프로그램 안내", "다운로드", "업데이트 안내", "사용자 게시판"]
    assert nav.index("프로그램 안내") < nav.index("다운로드") < nav.index("업데이트 안내") < nav.index("사용자 게시판") < nav.index("연구실 전용")
    assert '<a class="sn-a sn-key on" href="/lab" aria-current="page">' in nav
    assert "<button" not in nav and "aria-expanded" not in nav and 'href="/lab/ops"' not in nav and "<script" not in nav
    assert 'href="/lab/council"' not in member                         # wb_admin 아님: 방에도 없음(흐린 행)
    _, _, admin = _lab(port, "/lab", "wb-admin")
    anav = admin[admin.index('<nav class="sitenav"'):admin.index("</nav>")]
    assert 'href="/insights"' not in anav and 'href="/lab/council"' not in anav
    rooms = admin[admin.index('l-body"'):]                           # 연구실 전용 첫 화면: 관리자 전용 구역의 행으로
    assert '<h2 class="l-sec">' in rooms and '<a class="l-row" href="/insights">' in rooms
    assert rooms.index('href="/lab/council"') < rooms.index("관리자 전용") < rooms.index('href="/insights"')
    assert 'href="/cases"' not in rooms                                        # LogBook 관리자 아님(wb-admin 시험 사용자)
    _, _, outsider = _lab(port, "/lab", "outsider")                     # 확인했는데 연구실 밖: 열쇠를 숨긴다
    onav = outsider[outsider.index('<nav class="sitenav"'):outsider.index("</nav>")]
    assert "사용자 게시판" in onav and "연구실 전용" not in onav and 'class="sn-dd"' not in onav
    # 누구나 여는 화면(메인 페이지)은 쿠키가 있을 때만 묻고 30초 동안 기억한다
    before = len(asked)
    _lab(port, "/")
    assert len(asked) == before
    _lab(port, "/", "lab-member")
    _lab(port, "/", "lab-member")
    assert asked[before:] == ["lab-member"]
    lab_user = {"name": "연구원", "department": "구조시스템연구실", "lab_member": True}
    nav = portal.views.site_nav(lab_user, "/")
    assert '<a class="sn-a sn-key" href="/lab">' in nav and "aria-current" not in nav
    nav = portal.views.site_nav({**lab_user, "is_admin": True}, "/cases")
    assert '<a class="sn-a sn-key on" href="/lab">' in nav and 'href="/cases"' not in nav
    unknown = portal.views.site_nav(None, "/")                          # 누군지 모름: 같은 링크, /lab 이 확인하러 보낸다
    assert '<a class="sn-a sn-key" href="/lab">' in unknown and 'href="/cases"' not in unknown
    assert 'href="/board" data-sec="board" aria-current="page"' in portal.views.site_nav(None, "/board")


def test_lab_bad_cookie_and_logbook_down(lab_server):
    port, _, _ = lab_server
    status, headers, _ = _lab(port, "/lab", "forged")
    assert status == 302 and "/portal/login?next=/lab" in headers["Location"]
    status, _, text = _lab(port, "/lab", "down")
    assert status == 503 and "LogBook 서버에 연결할 수 없어" in text
    status, headers, _ = _lab(port, "/lab/logout", "lab-member")
    assert status == 302 and headers["Location"] == "/lab" and "hitess_portal=; Max-Age=0" in headers["Set-Cookie"]


def test_read_cookie():
    assert portal.read_cookie("a=1; hitess_portal=X.1.y; b=2", "hitess_portal") == "X.1.y"
    assert portal.read_cookie(None, "hitess_portal") == "" and portal.read_cookie("hitess_portalx=1", "hitess_portal") == ""


def test_materials_only_listed_files(tmp_path):
    """관련 자료: portal.json materials 에 적힌 파일만 /docs/ 로 내준다. 발표 HTML 은 다른 출처처럼(sandbox) 돈다."""
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "deck.html").write_text("<p>deck</p>", encoding="utf-8")
    (docs / "talk.pdf").write_bytes(b"%PDF-1.3 x")
    (docs / "secret.html").write_text("no", encoding="utf-8")
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"materials": [
        {"program": "LogBook", "title": "<소개>", "date": "2026-11-18", "file": "deck.html"},
        {"program": "Hi-TESS", "title": "발표", "file": "talk.pdf"},
        {"program": "x", "title": "없는 파일", "file": "gone.pdf"},
        {"program": "x", "title": "나쁜 이름", "file": "../server.py"}, {"title": "", "file": "a.pdf"}]}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("[{{MATERIALS:WorkBench}}|{{MATERIALS:LogBook}}|{{MATERIALS:Hi-TESS}}]", encoding="utf-8")
    stats = portal.Stats(tmp_path / "s.json", today=lambda: "2026-11-30")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, stats=stats, docs_dir=docs)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        status, _, body = _get(port, "/")
        text = body.decode("utf-8")
        assert text.count('<li><a class="doc"') == 2 and "&lt;소개&gt;" in text and "없는 파일" not in text   # 파일이 없는 줄은 숨긴다
        assert text.startswith("[|") and text.index("deck.html") < text.index("talk.pdf")   # LogBook 자료는 LogBook 칸, 나머지는 Hi-TESS 칸
        status, headers, body = _get(port, "/docs/deck.html")
        assert status == 200 and body == b"<p>deck</p>" and "sandbox allow-scripts" in headers["Content-Security-Policy"]
        status, headers, body = _get(port, "/docs/talk.pdf")
        assert status == 200 and headers["Content-Type"] == "application/pdf" and "Content-Security-Policy" not in headers
        for bad in ("/docs/secret.html", "/docs/gone.pdf", "/docs/../server.py", "/docs/", "/docs"):
            assert _get(port, bad)[0] == 404, bad
        assert stats.recent(1)[0][1]["go"]["docs"] == 2
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def mail_outbox(tmp_path):
    """게시판 알림을 실제로 보내지 않고 모은다(mailer.Mailer 에 가짜 send)."""
    import io

    from app.portal import mailer as mailer_mod
    box, ccs = [], []

    def send(s, subj, body, to, att=(), cc=()):
        box.append((subj, body, to, att))
        ccs.append(list(cc))

    m = mailer_mod.Mailer(mailer_mod.Settings(user="u@test", password="p"), send=send,
                          log_file=tmp_path / "mail.log", out=io.StringIO(),
                          resolve=lambda s, eid: None if eid == "A8" else f"{eid.lower()}@hd.test")
    m.box = box
    m.ccs = ccs                       # 메일마다 참조 주소(2026-12-09)
    return m


@pytest.fixture
def member_server(tmp_path, monkeypatch, mail_outbox):
    """회원 관문(게시판, 가입, Download)을 시험하는 서버. 쿠키 값 → 사용자 상태(member, pending, new)."""
    beam = tmp_path / "HiTESSBEAM.zip"
    beam.write_bytes(b"PK" + b"x" * (3 << 20))                      # 3MB(1MB씩 나눠 보내는지)
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({
        "lab": {"departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/whoami", "login": {"port": 9095, "path": "portal/login"}},
        "members": {"register_url": "http://wb.test/api/register"},
        "board": {"note_linkers": ["a1", "bad id!"]},
        "downloads": [
            {"id": "workbench", "title": "WorkBench", "version": "auto", "kind": "redirect", "url": {"port": 9091, "path": "download"}, "public": True},
            {"id": "beam", "title": "BEAM", "kind": "file", "path": str(beam), "filename": "HiTESSBEAM.zip"},
            {"id": "gone", "title": "없음", "kind": "file", "path": str(tmp_path / "none.zip"), "filename": "none.zip"},
            {"id": "serverip", "title": "ServerIP", "kind": "text", "text": "http://10.14.42.145:9091", "filename": "ServerIP.txt"}]}),
        encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("[{{DOWNLOADS}}]", encoding="utf-8")
    people = {
        "admin": {"state": "member", "employee_id": "A1", "name": "관리자", "department": "구조시스템연구실", "level": 3, "is_admin": True},
        "down-admin": {"state": "member", "employee_id": "A1", "name": "관리자", "department": "구조시스템연구실", "level": 3, "is_admin": True},
        "kim": {"state": "member", "employee_id": "A2", "name": "<김>", "department": "선체설계부", "level": 2, "is_admin": False},
        "lee": {"state": "member", "employee_id": "A3", "name": "이", "department": "선체설계부", "level": 2, "is_admin": False},
        "wait": {"state": "pending", "employee_id": "A4", "name": "대기", "department": "", "level": 0, "is_admin": False},
        "fresh": {"state": "new", "employee_id": "A5", "name": "", "department": "", "level": 0, "is_admin": False},
    }
    monkeypatch.setattr(portal, "fetch_identity", lambda url, token, timeout=3.0:
                        ("ok", people[token]) if token in people else ("invalid", None))
    sent = []

    def fake_register(url, employee_id, values, timeout=5.0):
        sent.append((url, employee_id, values))
        return "exists" if employee_id == "A9" else "ok"

    monkeypatch.setattr(portal, "register_member", fake_register)
    from app.portal import board as board_mod
    store = board_mod.Board(tmp_path / "board.sqlite3")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path,
                             stats=portal.Stats(tmp_path / "s.json", today=lambda: "2026-11-30"), board_store=store,
                             mailer=mail_outbox)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], store, sent
    finally:
        srv.shutdown()
        srv.server_close()


def _post(port, path, data, cookie=None, origin=None):
    from urllib.parse import urlencode

    headers = {"Host": "hitess.hd.com", "Content-Type": "application/x-www-form-urlencoded"}
    if cookie:
        headers["Cookie"] = f"hitess_portal={cookie}"
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=urlencode(data).encode(), headers=headers, method="POST")
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read().decode("utf-8")
    return resp.status, dict(resp.headers), resp.read().decode("utf-8")


def test_board_requires_member(member_server):
    port, _, _ = member_server
    assert _lab(port, "/board")[1]["Location"] == "http://hitess.hd.com:9095/portal/login?next=/board"   # 확인 전
    assert _lab(port, "/board", "fresh")[1]["Location"] == "/join"                                    # 미가입 → 회원 가입
    status, _, text = _lab(port, "/board", "wait")
    assert status == 403 and "관리자 승인을 기다리고" in text                                          # 승인 대기
    status, _, text = _lab(port, "/board", "kim")
    assert status == 200 and "아직 등록된 요청이 없습니다" in text and "요청 등록" in text


def test_board_write_answer_delete(member_server):
    port, store, _ = member_server
    status, headers, _ = _post(port, "/board/new", {"target": "LogBook", "title": "검색  느림", "content": "<b>느려요</b>"}, "kim")
    assert status == 302 and headers["Location"].startswith("/board/1")
    status, _, text = _lab(port, "/board/1?done=new", "kim")
    assert status == 200 and "&lt;b&gt;느려요&lt;/b&gt;" in text and "<b>느려요</b>" not in text and "요청을 등록했습니다" in text
    assert "덧붙이기" in text and "이름으로 답변" not in text and "이 요청 지우기" in text             # 쓴 사람: 덧붙이기와 지우기
    _, _, other = _lab(port, "/board/1", "lee")
    assert "이 요청 지우기" not in other and 'name="content"' not in other and "남길 수 있습니다" in other
    assert _post(port, "/board/1/reply", {"content": "저도요"}, "lee")[0] == 403                        # 남의 글에는 답변 못 함
    assert _post(port, "/board/1/delete", {}, "lee")[0] == 403                                        # 남의 글은 못 지움
    # 쓴 사람은 덧붙이되 상태는 못 바꾼다(보낸 status 는 무시)
    assert _post(port, "/board/1/reply", {"content": "화면 번호는 3", "status": "완료"}, "kim")[0] == 302 and store.get(1)["status"] == "접수"
    status, headers, _ = _post(port, "/board/1/reply", {"status": "완료", "content": "<i>고쳤습니다</i>"}, "admin")
    assert status == 302 and store.get(1)["status"] == "완료"
    kinds = [(r["kind"], r["is_dev"]) for r in store.replies(1)]
    assert kinds == [("reply", 0), ("reply", 1), ("status", 1)]
    _, _, page = _lab(port, "/board/1", "lee")
    assert "&lt;i&gt;고쳤습니다&lt;/i&gt;" in page and "Hi-TESS가 처리 상태를" in page and "<b>Hi-TESS</b>" in page and "<b>관리자</b>" not in page   # 답변자는 Hi-TESS 로만(2026-12-03)
    assert _post(port, "/board/1/reply", {"status": "완료", "content": ""}, "admin")[0] == 400       # 내용도 상태 변화도 없음
    assert _post(port, "/board/1/reply", {"status": "보류", "content": ""}, "admin")[0] == 302       # 상태만 바꾸기
    _, _, listing = _lab(port, "/board", "lee")
    assert "검색 느림" in listing and "보류" in listing and "&lt;김&gt;" in listing and "A2" not in listing   # 사번은 보이지 않는다
    assert "Hi-TESS 답변" in listing
    assert "검색 느림" in _lab(port, "/board?status=%EB%B3%B4%EB%A5%98", "lee")[2]                   # 상태로 거르기(보류)
    assert "검색 느림" not in _lab(port, "/board?status=%EC%99%84%EB%A3%8C", "lee")[2]
    assert "검색 느림" not in _lab(port, "/board?mine=1", "lee")[2] and "검색 느림" in _lab(port, "/board?mine=1", "kim")[2]
    assert "검색 느림" in _lab(port, "/board?q=%EB%8A%90%EB%A6%BC", "lee")[2]
    assert _post(port, "/board/1/delete", {}, "kim")[0] == 302 and store.get(1) is None
    assert _lab(port, "/board/1", "kim")[0] == 404


def test_board_wait_status_note_and_search_counts(member_server):
    """답변 기다림(관리자만), 상태만 바꾼 알림 문구, 찾기 건수(2026-12-03)."""
    port, store, _ = member_server
    assert _post(port, "/board/new", {"target": "LogBook", "title": "검색 느림", "content": "c"}, "kim")[0] == 302
    assert _post(port, "/board/new", {"target": "WorkBench", "title": "저장 오류", "content": "c"}, "lee")[0] == 302
    admin_list = _lab(port, "/board", "admin")[2]
    assert "답변 기다림<span>2</span>" in admin_list
    assert 'class="wait"' not in _lab(port, "/board", "kim")[2]                                       # 관리자만
    assert _post(port, "/board/1/reply", {"content": "보겠습니다", "status": "검토 중"}, "admin")[1]["Location"].endswith("done=saved_status#composer-title")
    waiting = _lab(port, "/board?wait=1", "admin")[2]
    assert "저장 오류" in waiting and "검색 느림" not in waiting
    assert "검색 느림" in _lab(port, "/board?wait=1", "kim")[2]                                      # 관리자가 아니면 거르기 무시
    assert _post(port, "/board/1/reply", {"content": "아직 느려요"}, "kim")[0] == 302                 # 작성자가 덧붙이면 다시 기다림
    assert "검색 느림" in _lab(port, "/board?wait=1", "admin")[2]
    status, headers, _ = _post(port, "/board/1/reply", {"status": "보류", "content": ""}, "admin")
    assert status == 302 and headers["Location"] == "/board/1?done=status"
    assert "처리 상태를 보류로 바꿨습니다" in _lab(port, "/board/1?done=status", "admin")[2]
    page = _lab(port, "/board/1", "admin")[2]
    assert "보류</span>로 바꿨습니다" in page and "(으)로" not in page
    found = _lab(port, "/board?q=%EB%8A%90%EB%A6%BC", "admin")[2]                                    # '느림'
    assert "찾은 요청 <b>1</b>건" in found and "전체<span>1</span>" in found and "찾기 지우기" in found
    status, _, body = _post(port, "/board/1/reply", {"status": "보류", "content": ""}, "admin")    # 내용도 상태 변화도 없음
    assert status == 400 and "autofocus" in body and 'id="composer-error"' in body                  # 오류 칸으로 바로 내려간다(P0)
    assert _post(port, "/board/2/delete", {}, "lee")[1]["Location"] == "/board?done=deleted"
    assert "요청을 지웠습니다" in _lab(port, "/board?done=deleted", "lee")[2]


def test_board_edit_vote_and_real_answerer(member_server):
    """자기 글 고치기, 같은 문제, 관리자에게만 실제 답변자(2026-12-03)."""
    port, store, _ = member_server
    assert _post(port, "/board/new", {"target": "LogBook", "title": "검색 느림", "content": "처음 내용"}, "kim")[0] == 302
    assert _lab(port, "/board/1/edit", "kim")[0] == 200
    assert _lab(port, "/board/1/edit", "lee")[0] == 403 and _lab(port, "/board/1/edit", "admin")[0] == 403   # 관리자도 남의 글은 못 고침
    assert _post(port, "/board/1/edit", {"target": "WorkBench", "title": "고친 제목", "content": "고친 내용"}, "lee")[0] == 403
    status, headers, _ = _post(port, "/board/1/edit", {"target": "WorkBench", "title": "고친 제목", "content": "고친 내용"}, "kim")
    assert status == 302 and headers["Location"] == "/board/1?done=edited"
    post = store.get(1)
    assert post["title"] == "고친 제목" and post["target"] == "WorkBench" and post["edited_at"]
    assert _post(port, "/board/1/edit", {"target": "WorkBench", "title": "", "content": "x"}, "kim")[0] == 400
    page = _lab(port, "/board/1?done=edited", "kim")[2]
    assert "고친 내용을 저장했습니다" in page and 'class="edited"' in page
    assert _post(port, "/board/1/reply", {"content": "덧붙임"}, "kim")[0] == 302
    assert _post(port, "/board/1/reply", {"content": "확인했습니다"}, "admin")[0] == 302
    rows = {r["content"]: r["id"] for r in store.replies(1)}
    mine, dev = rows["덧붙임"], rows["확인했습니다"]
    assert _post(port, f"/board/1/reply/{mine}/edit", {"content": "덧붙임 고침"}, "admin")[0] == 403      # 남이 남긴 것은 못 고침
    assert _post(port, f"/board/1/reply/{mine}/edit", {"content": "덧붙임 고침"}, "kim")[0] == 302
    assert _post(port, f"/board/1/reply/{dev}/edit", {"content": "확인 고침"}, "admin")[0] == 302        # 자기 답변은 고침
    assert _post(port, f"/board/1/reply/{dev}/edit", {"content": ""}, "admin")[0] == 400               # 그림 없는 답변을 비우지 못함
    assert [r["content"] for r in store.replies(1)] == ["덧붙임 고침", "확인 고침"]
    # 같은 문제: 쓴 사람은 못 누르고, 다시 누르면 취소
    assert _post(port, "/board/1/vote", {}, "kim")[0] == 302 and store.votes(1) == (0, False)
    assert _post(port, "/board/1/vote", {}, "lee")[1]["Location"] == "/board/1#votes"
    assert store.votes(1, "A3") == (1, True)
    lee_page = _lab(port, "/board/1", "lee")[2]
    assert '<b>1</b>명' in lee_page and 'aria-pressed="true"' in lee_page
    assert "같은 문제 1명" in _lab(port, "/board", "lee")[2]
    assert _post(port, "/board/1/vote", {}, "lee")[0] == 302 and store.votes(1) == (0, False)
    # 실제 답변자는 관리자 화면에만
    assert 'class="real"' in _lab(port, "/board/1", "admin")[2]
    assert 'class="real"' not in lee_page and 'class="real"' not in _lab(port, "/board/1", "kim")[2]


def test_with_ro_particle():
    from app.portal import views
    assert [views.with_ro(s) for s in ("접수", "검토 중", "진행 중", "완료", "보류")] == ["접수로", "검토 중으로", "진행 중으로", "완료로", "보류로"]


def test_board_mail_new_post_and_user_reply_only(member_server, mail_outbox):
    port, store, _ = member_server
    assert _post(port, "/board/new", {"target": "LogBook", "title": "검색 <느림>", "content": "느려요 & 답답"}, "kim")[0] == 302
    assert _post(port, "/board/new", {"target": "엉뚱", "title": "t", "content": "c"}, "kim")[0] == 400   # 저장 실패면 알림 없음
    mail_outbox.drain()
    assert len(mail_outbox.box) == 1
    subject, body, to, att = mail_outbox.box[0]
    assert subject == "[Hi-TESS 게시판] <김>님의 새 요청: 검색 <느림>" and to == ["hitess@hd.com"]          # 받는 사람은 메일함 규칙
    assert [a[3] for a in att] == ["hitess-mark@hitess"] and 'src="cid:hitess-mark@hitess"' in body       # 서명 로고만
    assert "느려요 &amp; 답답" in body and "&lt;김&gt;</b>님(선체설계부)이 LogBook 관련 요청을" in body
    assert 'href="http://hitess.hd.com/board/1"' in body and "<느림>" not in body
    assert _post(port, "/board/1/reply", {"content": "화면 번호는 3"}, "kim")[0] == 302                   # 쓴 사람의 덧붙임 → 알림
    assert _post(port, "/board/1/reply", {"status": "완료", "content": "고쳤습니다"}, "admin")[0] == 302   # 개발자 답변 → 작성자에게
    assert _post(port, "/board/1/reply", {"status": "보류", "content": ""}, "admin")[0] == 302             # 상태만 → 메일 없음(2026-12-11)
    mail_outbox.drain()
    got = [(m[0], m[2]) for m in mail_outbox.box]
    assert got == [("[Hi-TESS 게시판] <김>님의 새 요청: 검색 <느림>", ["hitess@hd.com"]),
                   ("[Hi-TESS 게시판] <김>님의 덧붙임: 검색 <느림>", ["hitess@hd.com"]),
                   ("[Hi-TESS 게시판] 요청하신 글에 답변이 달렸습니다: 검색 <느림>", ["a2@hd.test"])]           # 작성자 사번 A2 → 주소록
    assert "화면 번호는 3" in mail_outbox.box[1][1]
    assert "고쳤습니다" in mail_outbox.box[2][1] and "&rarr; <b" in mail_outbox.box[2][1] and ">완료</b>" in mail_outbox.box[2][1]


def test_board_reply_cc_members(member_server, mail_outbox, monkeypatch):
    """답변 참조(2026-12-09): 관리자가 고른 Hi-TESS 회원이 작성자 메일의 참조로 받는다. 찾기와 저장 전 확인은 LogBook 에 묻는다."""
    port, store, _ = member_server
    people = {"A6": {"employee_id": "A6", "name": "박참조", "department": "의장설계부"},
              "A7": {"employee_id": "A7", "name": "최참조", "department": ""},
              "A8": {"employee_id": "A8", "name": "주소없음", "department": ""},
              "A2": {"employee_id": "A2", "name": "<김>", "department": "선체설계부"}}
    asked = []

    def fake_members(url, token, q="", ids=(), timeout=3.0):
        asked.append((url, token, q, tuple(ids)))
        if token == "down-admin":
            return "down", []
        if ids:
            return "ok", [people[e] for e in ids if e in people]
        return "ok", [p for p in people.values() if q in p["name"]]

    monkeypatch.setattr(portal, "fetch_members", fake_members)
    assert _post(port, "/board/new", {"target": "LogBook", "title": "참조 시험", "content": "c"}, "kim")[0] == 302
    mail_outbox.drain()
    mail_outbox.box.clear()
    mail_outbox.ccs.clear()
    # 찾기: 관리자만(LogBook 주소는 whoami 옆 /members, 쿠키 값을 그대로 넘긴다)
    status, headers, raw = _get_raw(port, "/board/members?q=%EB%B0%95", "admin")
    assert status == 200 and json.loads(raw.decode("utf-8"))["rows"] == [people["A6"]] and "no-store" in headers["Cache-Control"]
    assert asked[-1][:3] == ("http://lb.test/members", "admin", "박")
    assert _get_raw(port, "/board/members?q=x", "kim")[0] == 403
    _, _, page = _lab(port, "/board/1", "admin")
    assert 'name="cc" value=""' in page and 'id="cc-input"' in page
    assert 'id="cc-input"' not in _lab(port, "/board/1", "kim")[2]                     # 작성자 덧붙이기 칸에는 참조가 없다
    # 회원이 아닌 사번은 저장 전에 되돌린다(답변도 저장하지 않음)
    status, _, text = _post(port, "/board/1/reply", {"content": "답", "cc": "A6,A9"}, "admin")
    assert status == 400 and "A9" in text and "답" in text and 'name="cc" value="A6"' in text and len(store.replies(1)) == 0
    many = ",".join(f"B{i}" for i in range(31))
    assert _post(port, "/board/1/reply", {"content": "답", "cc": many}, "admin")[0] == 400                 # 30명까지(2026-12-09 에 5명에서 풀었다)
    # 보내기: 작성자(A2)는 받는 사람, 참조 둘(작성자를 참조에 넣어도 한 번만), 주소록에 없는 A8 은 빼고 보낸다
    assert _post(port, "/board/1/reply", {"content": "확인했습니다", "cc": "a6, A7,A2,A8"}, "admin")[0] == 302
    mail_outbox.drain()
    assert [m[2] for m in mail_outbox.box] == [["a2@hd.test"]] and mail_outbox.ccs == [["a6@hd.test", "a7@hd.test"]]
    assert "참조 A8" in mail_outbox._log_file.read_text(encoding="utf-8")
    dev = [r for r in store.replies(1) if r["is_dev"]][-1]
    assert [p["employee_id"] for p in dev["cc"]] == ["A6", "A7", "A2", "A8"]
    # 다음 답변 칸은 지난 참조로 채우고, 기록은 관리자에게만 보인다
    _, _, page = _lab(port, "/board/1", "admin")
    assert 'name="cc" value="A6,A7,A2,A8"' in page and "참조 메일 박참조(의장설계부), 최참조" in page
    assert "참조 메일" not in _lab(port, "/board/1", "kim")[2] and "박참조" not in _lab(port, "/board/1", "kim")[2]
    # 비우고 보내면 다음 칸도 비고 참조 없이 간다. 옆 칸 '상태 바꾸기'는 지난 참조를 지우지 않는다
    assert _post(port, "/board/1/reply", {"content": "두 번째", "cc": ""}, "admin")[0] == 302
    assert _post(port, "/board/1/reply", {"content": "세 번째", "cc": "A6"}, "admin")[0] == 302
    assert _post(port, "/board/1/reply", {"only_status": "1", "status": "진행 중"}, "admin")[0] == 302
    mail_outbox.drain()
    assert mail_outbox.ccs[1:] == [[], ["a6@hd.test"]]             # 상태만 바꾸면 메일 없음(2026-12-11)
    assert 'name="cc" value="A6"' in _lab(port, "/board/1", "admin")[2]
    # LogBook 이 꺼져 있으면 참조를 확인할 수 없다고 되돌린다
    status, _, text = _post(port, "/board/1/reply", {"content": "넷", "cc": "A6"}, "down-admin")
    assert status == 400 and "LogBook 연결 실패" in text and 'name="cc" value="A6"' in text   # 고른 사람은 칸에 남는다


def test_board_mail_state_only_for_admins(member_server, mail_outbox):
    port, _, _ = member_server
    assert "메일 알림 정상" in _get_raw(port, "/board", "admin")[2].decode("utf-8")
    assert "메일 알림 정상" not in _get_raw(port, "/board", "kim")[2].decode("utf-8")
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim")[0] == 302
    mail_outbox.blocked = "로그인 거부(401)"
    mail_outbox.last_fail = {"at": "2026-12-03 13:40:00", "kind": "auth", "text": "로그인 거부(401)", "subject": "t"}
    page = _get_raw(port, "/board/1", "admin")[2].decode("utf-8")
    assert "메일 알림이 멈췄습니다" in page and "HITESS_MAIL_PASSWORD" in page
    assert "메일 알림이 멈췄습니다" not in _get_raw(port, "/board/1", "kim")[2].decode("utf-8")


def test_board_delete_one_reply(member_server):
    port, store, _ = member_server
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim")[0] == 302
    assert _post_files(port, "/board/1/reply", {"content": "덧붙임 하나"}, [("a.png", PNG, "image/png")], "kim")[0] == 302
    assert _post(port, "/board/1/reply", {"content": "개발자 답", "status": "검토 중"}, "admin")[0] == 302
    rows = store.replies(1)
    mine_id = next(r["id"] for r in rows if r["content"] == "덧붙임 하나")
    dev_id = next(r["id"] for r in rows if r["content"] == "개발자 답")
    status_id = next(r["id"] for r in rows if r["kind"] == "status")
    pic = store.files(1)[0]["id"]
    assert _get_raw(port, f"/board/files/{pic}", "kim")[0] == 200
    page = _get_raw(port, "/board/1", "kim")[2].decode("utf-8")
    assert f"/board/1/reply/{mine_id}/delete" in page and f"/board/1/reply/{dev_id}/delete" not in page   # 작성자는 자기 덧붙임만
    assert _post(port, f"/board/1/reply/{dev_id}/delete", {}, "kim")[0] == 403
    assert _post(port, f"/board/1/reply/{mine_id}/delete", {}, "lee")[0] == 403                     # 남의 덧붙임
    assert _post(port, f"/board/1/reply/{status_id}/delete", {}, "admin")[0] == 404                 # 상태 변경 기록은 못 지움
    status, headers, _ = _post(port, f"/board/1/reply/{mine_id}/delete", {}, "kim")
    assert status == 302 and headers["Location"] == "/board/1?done=removed"
    assert [r["content"] for r in store.replies(1)] == ["개발자 답", "검토 중"]
    assert store.files(1) == [] and _get_raw(port, f"/board/files/{pic}", "kim")[0] == 404           # 그림도 숨김
    assert store.list()[0]["reply_count"] == 1
    assert _post(port, f"/board/1/reply/{mine_id}/delete", {}, "kim")[0] == 404                      # 이미 지움
    admin_page = _get_raw(port, "/board/1?done=removed", "admin")[2].decode("utf-8")
    assert "답변을 지웠습니다." in admin_page and f"/board/1/reply/{dev_id}/delete" in admin_page
    assert _post(port, f"/board/1/reply/{dev_id}/delete", {}, "admin")[0] == 302                     # 개발자는 모든 답변
    assert [r["kind"] for r in store.replies(1)] == ["status"]


PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x03\x20\x00\x00\x01\x2c\x08\x02\x00\x00\x00" + b"\x00" * 64)   # 800x300


def _post_files(port, path, data, files, cookie):
    """multipart/form-data 로 보낸다(그림 붙이기). files = [(이름, 바이트, 종류)]."""
    boundary = "----hitess-test-boundary"
    parts = []
    for k, v in data.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    for name, blob, kind in files:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="images"; filename="{name}"\r\n'
                     f'Content-Type: {kind}\r\n\r\n'.encode("utf-8") + blob + b"\r\n")
    payload = b"".join(parts) + f"--{boundary}--\r\n".encode()
    headers = {"Host": "hitess.hd.com", "Content-Type": f"multipart/form-data; boundary={boundary}", "Cookie": f"hitess_portal={cookie}"}
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=payload, headers=headers, method="POST")
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read().decode("utf-8")
    return resp.status, dict(resp.headers), resp.read().decode("utf-8")


def _get_raw(port, path, cookie=None):
    headers = {"Host": "hitess.hd.com"}
    if cookie:
        headers["Cookie"] = f"hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers)
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    return resp.status, dict(resp.headers), resp.read()


def test_board_images_upload_show_and_mail(member_server, mail_outbox):
    port, store, _ = member_server
    status, headers, _ = _post_files(port, "/board/new", {"target": "WorkBench", "title": "캡처 첨부", "content": "그림 봐 주세요"},
                                     [("image.png", PNG, "image/png")], "kim")
    assert status == 302 and headers["Location"].startswith("/board/1")
    files = store.files(1)
    assert len(files) == 1 and files[0]["reply_id"] is None and files[0]["mime"] == "image/png"
    fid = files[0]["id"]
    _, _, page = _lab(port, "/board/1", "lee")
    assert f'src="/board/files/{fid}"' in page and 'enctype="multipart/form-data"' not in page          # lee 는 답변 칸 없음
    assert 'enctype="multipart/form-data"' in _lab(port, "/board/1", "kim")[2]
    status, headers, blob = _get_raw(port, f"/board/files/{fid}", "lee")                                # 회원이면 본다
    assert status == 200 and blob == PNG and headers["Content-Type"] == "image/png" and headers["X-Content-Type-Options"] == "nosniff"
    assert _get_raw(port, f"/board/files/{fid}")[0] == 302                                               # 확인 전 → 로그인
    assert _get_raw(port, "/board/files/999", "lee")[0] == 404
    # 그림만 붙인 덧붙임
    assert _post_files(port, "/board/1/reply", {"content": ""}, [("a.png", PNG, "image/png"), ("b.png", PNG, "image/png")], "kim")[0] == 302
    replies = store.replies(1)
    assert replies[-1]["content"] == "" and [f["reply_id"] for f in store.files(1)][1:] == [replies[-1]["id"]] * 2
    mail_outbox.drain()
    (s1, b1, _, a1), (s2, b2, _, a2) = mail_outbox.box
    a1 = [a for a in a1 if a[3] != "hitess-mark@hitess"]
    a2 = [a for a in a2 if a[3] != "hitess-mark@hitess"]
    assert "새 요청: 캡처 첨부" in s1 and len(a1) == 1 and a1[0][2] == PNG and f'src="cid:{a1[0][3]}"' in b1 and 'width="590"' in b1
    assert "덧붙임" in s2 and len(a2) == 2 and "(그림만 붙였습니다)" in b2
    # 지운 글의 그림은 안 보인다
    assert _post(port, "/board/1/delete", {}, "kim")[0] == 302
    assert _get_raw(port, f"/board/files/{fid}", "kim")[0] == 404


def test_board_rejects_non_images(member_server, mail_outbox):
    port, store, _ = member_server
    status, _, text = _post_files(port, "/board/new", {"target": "기타", "title": "t", "content": "c"},
                                  [("x.png", b"<svg onload=alert(1)>", "image/png")], "kim")              # 이름과 종류를 속여도 바이트로 막는다
    assert status == 400 and "PNG, JPG, GIF, WEBP" in text and "붙인 그림과 파일은 다시 붙여 주세요" in text and store.list() == []
    status, _, text = _post_files(port, "/board/new", {"target": "기타", "title": "t", "content": "c"},
                                  [(f"{i}.png", PNG, "image/png") for i in range(7)], "kim")
    assert status == 400 and "6개까지" in text and store.list() == []


PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def test_board_pdf_csv_attach_view_and_mail(member_server, mail_outbox):
    """PDF, CSV 첨부(2026-12-11): 글에 파일 줄로 보이고, PDF 는 화면 창(dialog)에서 inline 으로, CSV 는 받기. 메일에는 보통 첨부로."""
    port, store, _ = member_server
    csv = "절점,X,Y\n1,0.0,1.5\n".encode("cp949")
    status, headers, _ = _post_files(port, "/board/new", {"target": "WorkBench", "title": "보고서 첨부", "content": "PDF 와 입력"},
                                     [("결과 보고서.pdf", PDF, "application/pdf"), ("input.csv", csv, "application/vnd.ms-excel"),
                                      ("a.png", PNG, "image/png")], "kim")
    assert status == 302
    files = {f["name"]: f for f in store.files(1)}
    assert files["결과 보고서.pdf"]["mime"] == "application/pdf" and files["input.csv"]["mime"] == "text/csv"
    pid, cid = files["결과 보고서.pdf"]["id"], files["input.csv"]["id"]
    _, _, page = _lab(port, "/board/1", "lee")
    assert f'href="/board/files/{pid}" data-pdf data-name="결과 보고서.pdf"' in page and '<dialog class="pdfv" id="pdfv"' in page
    assert f'href="/board/files/{cid}" download' in page and f'src="/board/files/{pid}"' not in page     # PDF 는 그림 칸에 넣지 않는다
    status, headers, blob = _get_raw(port, f"/board/files/{pid}", "lee")
    assert status == 200 and blob == PDF and headers["Content-Type"] == "application/pdf"
    assert headers["Content-Disposition"].startswith("inline;") and "Content-Security-Policy" not in headers   # sandbox 면 크롬 PDF 보기가 막힌다
    status, headers, _ = _get_raw(port, f"/board/files/{pid}?download=1", "lee")
    assert status == 200 and headers["Content-Disposition"].startswith("attachment;") and headers["Content-Type"] == "application/octet-stream"
    status, headers, blob = _get_raw(port, f"/board/files/{cid}", "lee")
    assert status == 200 and blob == csv and headers["Content-Disposition"].startswith("attachment;")
    assert headers["Content-Type"] == "application/octet-stream" and headers["X-Content-Type-Options"] == "nosniff"
    assert _get_raw(port, f"/board/files/{pid}")[0] == 302                                               # 확인 전 → 로그인
    assert headers["Cache-Control"] == "no-store"
    mail_outbox.drain()
    (s1, b1, _, a1), = mail_outbox.box
    names = {a[0]: a for a in a1}
    assert names["결과 보고서.pdf"][2] == PDF and names["input.csv"][2] == csv
    assert "첨부 파일: <b>결과 보고서.pdf</b>" in b1 and f'src="cid:{names["결과 보고서.pdf"][3]}"' not in b1
    from app.portal import mailer as mailer_mod
    xml = mailer_mod.soap_message("s", "b", ["a@hd.com"], [names["결과 보고서.pdf"], names["a.png"]]).decode("utf-8")
    assert xml.count("<t:IsInline>false</t:IsInline>") == 1 and xml.count("<t:IsInline>true</t:IsInline>") == 1
    # 관리자 답변 메일: 답변에 붙인 PDF 는 첨부로, 원글 파일은 이름만(2026-12-11)
    assert _post_files(port, "/board/1/reply", {"content": "수정본입니다"}, [("수정 보고서.pdf", PDF, "application/pdf")], "admin")[0] == 302
    mail_outbox.drain()
    s2, b2, _, a2 = mail_outbox.box[-1]
    assert "답변이 달렸습니다" in s2 and [a[0] for a in a2 if a[3] != "hitess-mark@hitess"] == ["수정 보고서.pdf"]
    assert "붙인 파일: 결과 보고서.pdf (1KB), input.csv (1KB), a.png (1KB)" in b2


def test_board_rejects_locked_pdf_csv(member_server, mail_outbox):
    """DRM 으로 잠긴 PDF(머리 없음, IRM 표지 파일)와 글자가 아닌 CSV 는 받지 않는다(2026-12-11)."""
    port, store, _ = member_server
    irm = b"%PDF-2.0\n" + b"MicrosoftIRMServices EncryptedPayload" + b"\x00" * 64
    for name, blob in (("a.pdf", b"HHIDRMC" + b"\x00" * 64), ("b.pdf", irm), ("c.csv", b"a,b\x00\x01\xff"), ("d.exe", b"MZ\x90\x00")):
        status, _, text = _post_files(port, "/board/new", {"target": "기타", "title": "t", "content": "c"}, [(name, blob, "application/pdf")], "kim")
        assert status == 400 and ("DRM" in text if name != "d.exe" else "PDF, CSV 파일만" in text), name
    assert store.list() == []


def test_board_saves_even_when_mail_fails(member_server, mail_outbox):
    from app.portal import mailer as mailer_mod
    port, store, _ = member_server

    def broken(*_args):
        raise mailer_mod.MailError("net", "끊김")

    mail_outbox._send = broken
    assert _post(port, "/board/new", {"target": "기타", "title": "t", "content": "c"}, "kim")[0] == 302
    mail_outbox.drain()
    assert store.get(1)["title"] == "t" and "못 보냄(net)" in (mail_outbox._log_file.read_text(encoding="utf-8"))


def test_board_rejects_bad_input_and_cross_site(member_server):
    port, store, _ = member_server
    status, _, text = _post(port, "/board/new", {"target": "엉뚱", "title": "t", "content": "c"}, "kim")
    assert status == 400 and "대상을 골라 주세요" in text
    status, _, text = _post(port, "/board/new", {"target": "LogBook", "title": "", "content": "c"}, "kim")
    assert status == 400 and "제목을 적어 주세요" in text
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim", origin="http://evil.example")[0] == 403
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "fresh")[1]["Location"] == "/join"
    assert store.list() == []
    # 같은 이름의 다른 포트(LogBook 9095, WorkBench 9091)에서 보낸 양식도 막는다
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim", origin="http://hitess.hd.com:9095")[0] == 403
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim", origin="https://hitess.hd.com")[0] == 403
    assert _post(port, "/board/new", {"target": "LogBook", "title": "t", "content": "c"}, "kim", origin="http://hitess.hd.com")[0] == 302


def test_board_answer_on_deleted_post(member_server):
    port, store, _ = member_server
    new_id = store.add(author_id="A2", author_name="김", author_department="", target="기타", title="t", content="c")
    store.delete(new_id, by="A2")
    assert _post(port, f"/board/{new_id}/reply", {"status": "완료", "content": "x"}, "admin")[0] == 404


def test_join_sends_signup_for_new_only(member_server):
    port, _, sent = member_server
    status, _, text = _lab(port, "/join", "fresh")
    assert status == 200 and 'value="A5" readonly' in text and "가입 신청" in text
    status, _, text = _post(port, "/join", {"employee_id": "A999999", "name": "새사람", "company": "HD 현대중공업",
                                             "department": "구조시스템연구실", "position": "연구원"}, "fresh")
    assert status == 200 and "가입 신청 완료" in text
    assert sent == [("http://wb.test/api/register", "A5", {"name": "새사람", "company": "HD 현대중공업",
                                                        "department": "구조시스템연구실", "position": "연구원"})]   # 사번은 Windows 확인 값
    status, _, text = _post(port, "/join", {"name": "", "company": "x", "department": "y", "position": "z"}, "fresh")
    assert status == 400 and len(sent) == 1
    assert _lab(port, "/join", "kim")[1]["Location"] == "/board"                                     # 이미 회원
    assert _lab(port, "/join", "wait")[0] == 403


def test_download_members_only(member_server):
    port, _, _ = member_server
    assert "portal/login?next=/download/beam" in _lab(port, "/download/beam")[1]["Location"]
    assert _lab(port, "/download/beam", "fresh")[1]["Location"] == "/join"
    assert _lab(port, "/download/beam", "wait")[0] == 403
    status, headers, body = _lab(port, "/download/serverip", "kim")
    assert status == 200 and body == "http://10.14.42.145:9091" and 'filename="ServerIP.txt"' in headers["Content-Disposition"]
    status, headers, _ = _lab(port, "/download/workbench", "kim")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9091/download"
    req = urllib.request.Request(f"http://127.0.0.1:{port}/download/beam", headers={"Host": "hitess.hd.com", "Cookie": "hitess_portal=kim"})
    resp = _opener.open(req, timeout=10)
    data = resp.read()
    assert resp.status == 200 and len(data) == 2 + (3 << 20) and data[:2] == b"PK"
    assert 'filename="HiTESSBEAM.zip"' in resp.headers["Content-Disposition"]
    status, _, text = _lab(port, "/download/gone", "kim")
    assert status == 503 and "파일을 찾지 못했습니다" in text
    assert _lab(port, "/download/nope", "kim")[0] == 404
    assert _lab(port, "/wbdownload")[1]["Location"] == "/download/workbench"                          # 먼저 알린 주소도 같은 길로 간다


def test_download_public_item_skips_member_check(member_server):
    """public 항목(WorkBench 설치 파일)은 회원 확인을 거치지 않는다(2026-12-11 사용자 결정).
    본인 확인은 브라우저를 9095 로 보내는데, 80 과 9091 만 열린 망(중형선사업부)에서는 거기서 연결이 끊겨 받지 못했다."""
    port, _, _ = member_server
    for cookie in (None, "fresh", "wait", "nope", "kim"):                                             # 쿠키 없음, 미가입, 승인 대기, 무효, 회원
        status, headers, _ = _lab(port, "/download/workbench", cookie)
        assert status == 302 and headers["Location"] == "http://hitess.hd.com:9091/download", cookie
    assert "portal/login?next=/download/beam" in _lab(port, "/download/beam")[1]["Location"]          # 표시가 없는 항목은 그대로 회원만
    assert "portal/login?next=/download/serverip" in _lab(port, "/download/serverip")[1]["Location"]
    rows = portal.parse_downloads([
        {"id": "a", "title": "A", "kind": "text", "text": "x", "filename": "a.txt", "public": True},
        {"id": "b", "title": "B", "kind": "text", "text": "x", "filename": "b.txt", "public": "true"},  # 글자는 표시로 보지 않는다(참 값만)
        {"id": "c", "title": "C", "kind": "text", "text": "x", "filename": "c.txt"}])
    assert [r["public"] for r in rows] == [True, False, False]


def test_does_not_reuse_busy_port():
    """⚠ Windows 에서 SO_REUSEADDR 를 켜면 남이 듣는 포트에 겹쳐 열린다(serve.py 와 같은 규칙)."""
    assert portal.PortalServer.allow_reuse_address is False
    first = portal.PortalServer(("127.0.0.1", 0), portal.Handler)
    try:
        with pytest.raises(OSError):
            portal.PortalServer(("127.0.0.1", first.server_address[1]), portal.Handler)
    finally:
        first.server_close()


def test_shipped_config_and_page():
    """저장소의 portal.json 과 page.html 이 실제로 쓰는 값."""
    cfg = portal.Config().get()
    assert cfg.redirects["logbook"] == {"port": 9095, "scheme": "http", "path": ""}
    # WorkBench 내려받기는 /wbdownload(2026-11-30 사용자 결정: 다른 프로그램이 들어올 수 있어 /download 는 비워 둔다)
    # WorkBench 내려받기는 /download/workbench(2026-11-30 회원만 → 2026-12-11 회원 확인 없이). 먼저 알린 /wbdownload 는 그리로 넘긴다
    assert "wbdownload" not in cfg.redirects and "download" not in cfg.redirects
    assert [d["id"] for d in cfg.downloads] == ["workbench", "beam", "serverip"]
    assert cfg.downloads[0]["url"] == {"port": 9091, "scheme": "http", "path": "download"}
    assert [d["public"] for d in cfg.downloads] == [True, False, False]                          # WorkBench 만 회원 확인 없이
    assert cfg.downloads[2]["text"] == "http://10.14.42.145:9091" and cfg.members["register_url"].endswith("/api/register")
    assert cfg.redirects["wbupdates"] == {"port": 9091, "scheme": "http", "path": "updates"}     # WorkBench 업데이트 안내
    assert cfg.updates_url == "http://127.0.0.1:9091/updates/updates.json"
    assert cfg.redirects["wbnews"]["path"] == "newsletter" and cfg.redirects["lbmanual"]["path"] == "manual/index.html"
    assert set(cfg.status) == {"workbench", "logbook"} and cfg.news_url.endswith("/newsletter/issues.json")
    assert cfg.legacy["logbook.hd.com"]["port"] == 9095                    # 예전 이름은 통째로 LogBook 으로
    # 연구실 전용(/lab): 구조시스템연구실만, 협의체는 관리자만. /council 은 넘기기 목록에 없다(우회 금지)
    assert "council" not in cfg.redirects and "lab" not in cfg.redirects
    assert cfg.lab["departments"] == ("구조시스템연구실",) and cfg.lab["council_url"] == "https://10.14.42.145:9091/council/"
    assert cfg.lab["login"] == {"port": 9095, "scheme": "http", "path": "portal/login"}
    html = portal.PAGE_FILE.read_text(encoding="utf-8")
    assert 'href="/download/workbench"' in html and 'href="/logbook"' in html and 'href="/wbdownload"' not in html
    assert "{{DOWNLOADS}}" in html and 'href="/board"' in html and 'id="download"' in html
    assert "{{WB_VERSION_LINE}}" in html and "/static/hero.js?v={{ASSET_V}}" in html and "{{WB_UPDATES}}" in html
    assert 'href="/wbupdates"' in html and "{{SITE_NAV}}" in html and "{{SITE_NAV_CSS}}" in html   # 머리말은 다른 화면과 같은 사이트 메뉴(2026-12-08)
    # LogBook 업데이트 안내와 개발 연대기(2026-12-07): 짧은 주소와 페이지 입구
    assert "lbupdates" not in cfg.redirects and "lbupdates" in portal.RESERVED   # 넘기지 않고 직접 그린다(lb_updates.py)
    assert cfg.redirects["history"] == {"port": 9091, "scheme": "http", "path": "history"}
    assert "{{LB_UPDATES}}" in html and 'href="/lbupdates"' in html and 'href="/history"' in html
    assert 'href="/lab"' in html and 'href="/council"' not in html and 'id="lab"' not in html
    assert 'id="flow"' not in html and "일의 흐름" not in html
    for key in ("{{WB_STATUS}}", "{{LB_STATUS}}", "{{WB_NEWS}}", "{{CONTACT}}", "{{MATERIALS:WorkBench}}", "{{MATERIALS:LogBook}}",
                "{{MATERIALS:Hi-TESS}}"):
        assert key in html, key
    assert 'href="/lbmanual"' in html and 'id="start"' not in html and "시작하기" not in html
    # 관련 자료 3건: 목록의 파일이 docs 폴더에 실제로 있어야 표에 나온다
    assert [m["file"] for m in cfg.materials] == ["workbench-launch-briefing.html", "logbook-deck-v15.html",
                                                  "council-hitess-intro-v12.pdf"]
    docs = {name: portal.render_materials(cfg.materials, program=name) for name in ("WorkBench", "LogBook", "Hi-TESS")}
    assert all(v.count('<li><a class="doc"') == 1 for v in docs.values()) and 'data-viewer="pdf"' in docs["Hi-TESS"]
    # 구역 순서(2026-12-01 재배치): 프로그램 안내, Download, 업데이트 안내, 게시판과 문의, 주소 안내. 소개 구역(about)은 01 에 합쳤다
    order = [html.index(f'id="{s}"') for s in ("programs", "download", "updates", "board", "addr")]
    assert order == sorted(order) and 'id="about"' not in html
    assert cfg.contact["email"] and cfg.contact["phone"]                  # 문의처는 게시판 구역과 footer 에 나온다
    rendered = portal.Page().render(cfg).decode("utf-8")
    assert "{{" not in rendered                                            # 채우지 못한 자리가 없다
    hero = (portal.STATIC_DIR / "hero.js").read_text(encoding="utf-8")
    # 실제 선체(2026-12-01): gzip 한 덩어리, hero.js loadHull 이 읽는 머리와 배열 길이가 맞아야 한다
    import gzip
    packed = (portal.STATIC_DIR / "hull-lng.bin").read_bytes()
    raw = gzip.decompress(packed)
    assert raw[:4] == b"HULL" and "hull-lng.bin" in hero and "hitess-hull-3" in hero
    hl = int.from_bytes(raw[4:8], "little"); head = json.loads(raw[8:8 + hl])
    size = lambda n: (n + 3) // 4 * 4
    assert head["format"] == "hitess-hull-3"
    assert 8 + hl + size(head["verts"] * 6) + head["quads"] * 16 + head["tris"] * 12 + size(head["verts"]) * 2 == len(raw)
    assert 0 < head["outer_quads"] < head["quads"] and 0 < head["outer_tris"] <= head["tris"]   # 겉면이 앞, 내부 구조가 뒤
    assert len(head["deflection"]) == 64 and head["deck_mm"] > 20000 and len(packed) < 4_000_000
    assert "data-sect" in html and "data-seam" in html                    # 횡단면 도면 자리와 절단 위치 손잡이
    three = re.search(r"from '\./(three-[0-9.]+/three\.module\.min\.js)'", hero).group(1)
    assert (portal.STATIC_DIR / three).is_file() and (portal.STATIC_DIR / three).with_name("three.core.min.js").is_file()
    assert "HiTESS" not in html                                            # 표기는 Hi-TESS(전역 규칙)
    assert "·" not in html and "—" not in html            # 가운뎃점과 em dash 금지(전역 규칙)


def _note_setup(member_server, tmp_path, monkeypatch):
    """업데이트 안내 연결 시험용: LogBook 안내 파일과 WorkBench 목록(9091 대신)을 채운다."""
    from app.portal import server as srv_mod
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"items": [
        {"id": "2026-12-04-search", "date": "2026-12-04", "title": "검색 <빨라짐>"},
        {"id": "Bad Id", "date": "2026-12-04", "title": "형식 틀림"}]}), encoding="utf-8")
    monkeypatch.setattr(srv_mod, "LB_NOTES_FILE", notes)
    import gc
    for obj in gc.get_objects():          # 띄운 서버의 Page 를 찾아 WorkBench 목록을 넣는다
        if isinstance(obj, srv_mod.Page):
            obj.updates.value = {"total": 1, "items": [], "choices": [{"id": "wb-101", "date": "2026-12-02", "title": "보고서 저장"}]}


def test_board_note_link_only_linker_and_button(member_server, mail_outbox, tmp_path, monkeypatch):
    """계획 78: 지정한 사번(portal.json board.note_linkers)만 안내를 연결하고, 누구나 [업데이트 안내에서 확인] 단추를 본다."""
    port, store, _ = member_server
    _note_setup(member_server, tmp_path, monkeypatch)
    assert _post(port, "/board/new", {"target": "LogBook", "title": "검색 느림", "content": "c"}, "kim")[0] == 302
    _, _, page = _lab(port, "/board/1", "admin")
    assert "업데이트 안내 연결" in page and 'value="lb:2026-12-04-search"' in page and 'value="wb:wb-101"' in page
    assert "형식 틀림" not in page                                               # 형식이 틀린 안내는 고를 수 없다
    assert page.index("LogBook 업데이트 안내") < page.index("WorkBench 업데이트 안내")   # LogBook 글이면 LogBook 안내가 위
    assert 'id="note-links"' not in _lab(port, "/board/1", "lee")[2] and 'id="note-links"' in page
    assert _post(port, "/board/1/notes", {"note": "lb:2026-12-04-search"}, "kim")[0] == 403   # 지정 안 된 사람(작성자도)
    assert _post(port, "/board/1/notes", {"note": "lb:none"}, "admin")[0] == 400           # 목록에 없는 안내
    mail_outbox.box.clear()
    status, headers, _ = _post(port, "/board/1/notes", {"note": "lb:2026-12-04-search"}, "admin")
    assert status == 302 and headers["Location"].endswith("done=linked#notes")
    mail_outbox.drain()
    assert mail_outbox.box == []                                                  # 연결은 메일을 보내지 않는다(2026-12-04 사용자 결정)
    _, _, other = _lab(port, "/board/1", "lee")
    assert 'href="/lbupdates/2026-12-04-search"' in other and "업데이트 안내에서 확인" in other
    assert "검색 &lt;빨라짐&gt;" in other and "<빨라짐>" not in other
    assert "업데이트 안내 있음" in _lab(port, "/board", "lee")[2]
    assert _post(port, "/board/1/notes", {"note": "lb:2026-12-04-search"}, "admin")[1]["Location"].endswith("done=linked_same#notes")
    assert _post(port, "/board/1/notes/remove", {"note": "lb:2026-12-04-search"}, "admin")[0] == 302
    assert "업데이트 안내에서 확인" not in _lab(port, "/board/1", "lee")[2]
    assert _post(port, "/board/1/notes", {"note": "lb:2026-12-04-search"}, "admin")[0] == 302
    assert _post(port, "/board/1/notes", {"note": "wb:wb-101"}, "admin")[0] == 302
    mail_outbox.drain()
    assert mail_outbox.box == []
    assert 'href="/wbupdates/wb-101"' in _lab(port, "/board/1", "lee")[2]
    assert [n["note_id"] for n in store.note_links(1)] == ["2026-12-04-search", "wb-101"]
    assert store.list()[0]["notes"] == 2 and store.counts()["waiting"] == 1     # 연결은 답변 기다림 판정을 바꾸지 않는다
    # 답변 메일에는 연결된 안내가 '○○ 업데이트 안내 보기' 단추로 실린다(2026-12-09, 사용자가 게시판에 들어오지 않아도 안내로 가게)
    assert _post(port, "/board/1/reply", {"content": "고쳤습니다", "status": "완료"}, "admin")[0] == 302
    mail_outbox.drain()
    (_, body, to, _), = mail_outbox.box
    assert to == ["a2@hd.test"] and "답변에서 안내한 업데이트" in body
    assert 'href="http://hitess.hd.com/lbupdates/2026-12-04-search"' in body and "LogBook 업데이트 안내 보기" in body
    assert 'href="http://hitess.hd.com/wbupdates/wb-101"' in body and "WorkBench 업데이트 안내 보기" in body
    mail_outbox.box.clear()                     # 안내 목록을 못 읽어도 답변 메일은 간다(안내 칸만 빠짐)
    monkeypatch.setattr(store, "note_links", lambda request_id: 1 / 0)
    assert _post(port, "/board/1/reply", {"content": "한 번 더"}, "admin")[0] == 302
    mail_outbox.drain()
    (_, body, _, _), = mail_outbox.box
    assert "한 번 더" in body and "업데이트 안내 보기" not in body


def test_board_admin_own_post_answer_mails_author(member_server, mail_outbox):
    """관리자가 자기 이름으로 올린 글(시험 글 등)에 답해도 작성자인 자신에게 답변 메일이 간다(2026-12-09 사용자 지적)."""
    port, _, _ = member_server
    assert _post(port, "/board/new", {"target": "WorkBench", "title": "[시험] t", "content": "c"}, "admin")[0] == 302
    mail_outbox.drain()
    mail_outbox.box.clear()
    assert _post(port, "/board/1/reply", {"content": "안내 시험 http://hitess.hd.com/lbupdates/x-1에서 <보기>"}, "admin")[0] == 302
    mail_outbox.drain()
    (subj, _, to, _), = mail_outbox.box
    assert to == ["a1@hd.test"] and "답변이 달렸습니다" in subj
    page = _lab(port, "/board/1", "admin")[2]           # 글 속 주소는 게시판 화면에서도 링크(2026-12-09)
    assert '<a href="http://hitess.hd.com/lbupdates/x-1" target="_blank" rel="noopener noreferrer">' in page and "x-1</a>에서 &lt;보기&gt;" in page


def test_board_answer_copy_to_admin(member_server, mail_outbox):
    """답변 사본(2026-12-09): .env HITESS_MAIL_ANSWER_COPY 주소로 같은 답변을 '[Hi-TESS 답변] 제목'으로 따로 보낸다."""
    import dataclasses
    port, _, _ = member_server
    assert _post(port, "/board/new", {"target": "WorkBench", "title": "검색 느림", "content": "c"}, "kim")[0] == 302
    mail_outbox.drain()
    mail_outbox.box.clear()
    mail_outbox.settings = dataclasses.replace(mail_outbox.settings, answer_copy=("boss@hd.test",))
    assert _post(port, "/board/1/reply", {"content": "고쳤습니다 http://hitess.hd.com", "cc": "x@out.test"}, "admin")[0] == 302
    mail_outbox.drain()
    (s1, _, to1, _), (s2, b2, to2, _) = mail_outbox.box
    assert to1 == ["a2@hd.test"] and s1.startswith("[Hi-TESS 게시판]")
    assert to2 == ["boss@hd.test"] and s2 == "[Hi-TESS 답변] 검색 느림" and mail_outbox.ccs[-2:] == [["x@out.test"], []]
    assert "&lt;김&gt;님께(참조 x@out.test) 보낸 답변입니다." in b2 and "고쳤습니다" in b2


def test_board_side_status_change(member_server):
    """처리 상태는 답변 칸 머리 한 곳에서(2026-12-09 사용자 결정, 옆 칸 '처리 상태'는 뺌). 예전 옆 칸 요청(only_status)도 그대로 받는다."""
    port, store, _ = member_server
    assert _post(port, "/board/new", {"target": "WorkBench", "title": "t", "content": "c"}, "kim")[0] == 302
    _, _, page = _lab(port, "/board/1", "admin")
    assert 'id="side-status"' not in page and 'name="only_status"' not in page and page.count('class="state-pick"') == 1
    assert page.count('type="radio" name="status"') == 5 and "<small>지금</small>" in page   # 상태는 누르는 단추(2026-12-11)
    assert _post(port, "/board/1/reply", {"content": "", "status": "진행 중"}, "admin")[0] == 302 and store.get(1)["status"] == "진행 중"
    assert _post(port, "/board/1/reply", {"only_status": "1", "status": "검토 중"}, "admin")[0] == 302 and store.get(1)["status"] == "검토 중"
    assert _post(port, "/board/1/reply", {"only_status": "1", "status": "완료"}, "admin")[0] == 302 and store.get(1)["status"] == "완료"
    status, headers, _ = _post(port, "/board/1/reply", {"only_status": "1", "status": "완료"}, "admin")   # 같은 상태면 오류 화면 대신 안내
    assert status == 302 and headers["Location"].endswith("done=status_same")
    assert "다른 상태를 골라 주세요" in _lab(port, "/board/1?done=status_same", "admin")[2]
    assert _post(port, "/board/1/reply", {"only_status": "1", "status": "보류"}, "kim")[0] == 400 and store.get(1)["status"] == "완료"   # 작성자는 못 바꿈(상태는 무시, 빈 덧붙임은 거절)


def test_board_list_dims_done_requests():
    """처리 상태가 '완료'인 글만 목록에서 흐리게 보인다(2026-12-07)."""
    from app.portal import board as board_mod, views
    rows = [{"id": i + 1, "status": s, "title": f"글{i + 1}", "target": "LogBook", "author_name": "김", "author_department": "",
             "created_at": "2026-12-07 10:00", "reply_count": 0, "last_reply_at": None, "last_dev": 0, "votes": 0, "notes": 0}
            for i, s in enumerate(board_mod.STATUSES)]
    html = views.board_list(rows, {"name": "김", "is_admin": False}).decode("utf-8")
    items = re.findall(r'<li( class="closed")?><a class="req" href="/board/(\d+)">', html)
    assert len(items) == len(board_mod.STATUSES)
    closed = {int(n) for mark, n in items if mark}
    assert closed == {board_mod.STATUSES.index(board_mod.DONE_STATUS) + 1}


# ── LogBook 업데이트 안내 공개 페이지(2026-12-07, lb_updates.py) ─────────────────────
def _png(width: int, height: int = 10) -> bytes:
    import struct
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00" + b"\x00" * 8


def test_lb_updates_render_note_and_list(tmp_path):
    """한 건 화면: 구획(문단, 단계와 단계 그림, 그림, 사실, 점, 주의), 앱 열기 링크, 목록 표시, 글 이스케이프, 그림 절반 폭."""
    from app.portal import lb_updates
    img = tmp_path / "img"
    img.mkdir()
    (img / "step.png").write_bytes(_png(800))
    notes = tmp_path / "notes.json"
    notes.write_text(json.dumps({"items": [
        {"id": "2026-11-24-solid", "date": "2026-11-24", "kind": "새 기능", "title": "솔리드 <b>미리보기</b>", "summary": "겉면",
         "links": [{"label": "업무별 모음", "path": "/targets"}, {"label": "나쁨", "path": "javascript:alert(1)"}],
         "sections": [{"heading": "바깥 면", "body": ["본문 <i>문단</i>"], "steps": ["첫 단계", {"text": "둘째", "image": {"src": "step.png", "alt": "단계 그림", "caption": "① 여기"}}],
                       "facts": [{"label": "어디서", "text": "자료 화면"}], "points": ["점 하나"], "note": "주의 한 줄",
                       "image": {"src": "../secret.png"}}]},
        {"id": "2026-10-30-old", "date": "2026-10-30", "title": "옛 안내"},
        {"id": "BAD ID", "date": "2026-12-01", "title": "버림"},
    ]}), encoding="utf-8")
    items = lb_updates.load_notes(notes)
    assert [it["id"] for it in items] == ["2026-11-24-solid", "2026-10-30-old"]
    page, shown = lb_updates.render(items, "", img_dir=img)
    html = page.decode("utf-8")
    assert shown == "2026-11-24-solid" and "솔리드 &lt;b&gt;미리보기&lt;/b&gt;" in html and "본문 &lt;i&gt;문단&lt;/i&gt;" in html
    assert 'src="/lbupdates/img/step.png"' in html and 'width="400"' in html and "secret.png" not in html
    assert 'href="/logbook/targets"' in html and "javascript:" not in html
    assert "<dt>어디서</dt><dd>자료 화면</dd>" in html and "점 하나" in html and "주의 한 줄" in html and "① 여기" in html
    assert 'href="/lbupdates/2026-11-24-solid" aria-current="page"' in html and "2026년 10월" in html
    assert 'href="/wbupdates"' in html and "data-copy" in html
    other, shown = lb_updates.render(items, "2026-10-30-old", img_dir=img)
    assert shown == "2026-10-30-old" and 'href="/lbupdates/2026-10-30-old" aria-current="page"' in other.decode("utf-8")
    missing, shown = lb_updates.render(items, "no-such", img_dir=img)
    assert shown == "2026-11-24-solid" and "찾는 안내가 없어 최신 안내를 보여 줍니다" in missing.decode("utf-8")
    empty, shown = lb_updates.render([], "", img_dir=img)
    assert shown == "" and "아직 올라온 안내가 없습니다" in empty.decode("utf-8")
    assert lb_updates.image_file("step.png", img) is not None
    for bad in ("../notes.json", "x.svg", ".hidden.png", "none.png", "a/b.png"):
        assert lb_updates.image_file(bad, img) is None, bad


def test_lb_updates_through_server(running):
    """로그인 없이 열린다. 목록, 한 건, 그림은 200, 틀린 id 와 그림 이름은 404. 짧은 주소로 넘기지 않는다."""
    from app.portal import lb_updates
    items = lb_updates.load_notes()
    assert items, "저장소 notes.json 에 안내가 있어야 한다"
    status, headers, body = _get(running, "/lbupdates")
    assert status == 200 and "LogBook 업데이트 안내" in body.decode("utf-8")
    assert f'href="/lbupdates/{items[0]["id"]}" aria-current="page"' in body.decode("utf-8")
    status, _, body = _get(running, f"/lbupdates/{items[-1]['id']}")
    assert status == 200 and f'href="/lbupdates/{items[-1]["id"]}" aria-current="page"' in body.decode("utf-8")
    pic = next(p.name for p in lb_updates.IMG_DIR.iterdir() if p.suffix == ".png")
    status, headers, body = _get(running, f"/lbupdates/img/{pic}")
    assert status == 200 and headers["Content-Type"] == "image/png" and body[:4] == b"\x89PNG"
    for bad in ("/lbupdates/BAD_ID", "/lbupdates/img/..%2Fnotes.json", "/lbupdates/img/notes.json", "/lbupdates/a/b"):
        assert _get(running, bad)[0] == 404, bad
    # 예전 이름(logbook.hd.com)으로 온 /lbupdates 는 9095 가 아니라 기본 이름의 공개 페이지로 보낸다(그 이름으로 그리면 링크가 9095 로 샌다)
    status, headers, _ = _get(running, f"/lbupdates/{items[0]['id']}", host="logbook.hd.com")
    assert status == 302 and headers["Location"] == f"http://{portal.DEFAULT_HOSTS[0]}/lbupdates/{items[0]['id']}"
    assert _get(running, "/lbupdatesx", host="logbook.hd.com")[0] == 302


# ── 문제 해결 사례(/cases, 계획 83) — 지금은 관리자만 ─────────────────────────────
@pytest.fixture
def cases_server(tmp_path, monkeypatch):
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {
        "departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/api/portal/whoami",
        "login": {"port": 9095, "path": "portal/login"}}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    base = tmp_path / "cases"
    (base / "c1").mkdir(parents=True)
    (base / "c1" / "a.png").write_bytes(b"\x89PNG\r\n\x1a\nimg")
    (base / "c1" / "v.mp4").write_bytes(bytes(range(256)) * 4)          # 1024 바이트
    (base / "secret.png").write_bytes(b"\x89PNG\r\n\x1a\nno")          # 사례 폴더 밖 — 내주면 안 된다
    (base / "cases.json").write_text(json.dumps({"items": [
        {"id": "c1", "date": "2026-12-07", "hull": "4289", "target": "래싱브리지", "title": "첫 사례 <script>x</script>",
         "summary": "요약", "logbook": "/e/12",
         "metrics": [{"label": "최대 응력", "before": "360", "after": "79", "unit": "MPa", "change": "약 78% 감소"}],
         "video": {"src": "v.mp4", "poster": "a.png", "caption": "영상"},
         "sections": [{"heading": "원인", "images": [{"src": "a.png", "caption": "그림"}, {"src": "../secret.png"}],
                       "facts": [{"label": "일시", "text": "12월 4일"}], "steps": ["하나"], "points": ["둘"], "note": "안"}]},
        {"id": "c0", "date": "2026-11-01", "title": "옛 사례"},
        {"id": "Bad ID", "date": "2026-12-08", "title": "버림"}, {"id": "c2", "date": "2026-13", "title": "버림"},
    ]}), encoding="utf-8")
    people = {
        # 연구실 밖의 LogBook LV3(WorkBench 관리자 아님). WorkBench 관리자면 소속과 상관없이 연구실 열쇠가 보인다(2026-12-10)
        "admin": {"employee_id": "A1", "name": "관리자", "department": "설계부", "level": 3, "is_admin": True, "wb_admin": False,
                  "state": "member"},
        "member": {"employee_id": "A2", "name": "회원", "department": "구조시스템연구실", "level": 2, "is_admin": False,
                   "wb_admin": True, "state": "member"},
    }
    monkeypatch.setattr(portal, "fetch_identity",
                        lambda url, token, timeout=3.0: ("ok", people[token]) if token in people else ("invalid", None))
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, cases_dir=base)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], base
    finally:
        srv.shutdown()
        srv.server_close()


def _cases_get(port, path, cookie=None, headers=None):
    h = {"Host": "hitess.hd.com", **(headers or {})}
    if cookie:
        h["Cookie"] = f"hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h)
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    return resp.status, dict(resp.headers), resp.read()


def test_cases_need_login_and_admin(cases_server):
    port, _ = cases_server
    status, headers, _ = _cases_get(port, "/cases/c1")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/cases/c1"
    assert _cases_get(port, "/cases/files/c1/a.png")[1]["Location"].endswith("next=/cases")
    # 관리자가 아니면 페이지도 파일도 막는다(WorkBench 관리자여도 LogBook 관리자가 아니면 막힘). 막힌 화면 메뉴에 사례 링크가 없다
    for path in ("/cases", "/cases/c1", "/cases/files/c1/a.png", "/cases/files/c1/v.mp4"):
        status, _, body = _cases_get(port, path, "member")
        assert status == 403, path
        assert "관리자만" in body.decode("utf-8") and 'href="/cases"' not in body.decode("utf-8")


def test_cases_page_for_admin(cases_server):
    port, _ = cases_server
    # /cases 는 목록: 최근 사례가 위, 대표 그림(영상 포스터), 대표 수치, 영상 표시
    status, headers, body = _cases_get(port, "/cases", "admin")
    text = body.decode("utf-8")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert "<script>x</script>" not in text and "<h3>첫 사례 &lt;script&gt;x&lt;/script&gt;</h3>" in text   # 글은 이스케이프
    assert text.index('href="/cases/c1"') < text.index('href="/cases/c0"')                          # 최신 사례가 먼저
    assert "Bad ID" not in text and "버림" not in text and 'id="case-title"' not in text
    assert '<img src="/cases/files/c1/a.png"' in text and "해석 영상" not in text and "<b>79</b>" in text   # 목록 썸네일에 영상 표식 없음
    # 연구실 밖 관리자: 화면은 열리지만 메뉴에는 열쇠가 없다(관리자 전용 칸은 연구실 전용 안, 2026-12-08 사용자 결정)
    assert "연구실 전용" not in text[text.index('<nav class="sitenav"'):text.index("</nav>")]
    # 사례 화면
    status, _, body = _cases_get(port, "/cases/c1", "admin")
    text = body.decode("utf-8")
    assert status == 200 and 'id="case-title">첫 사례 &lt;script&gt;' in text and 'class="back" href="/cases"' in text
    assert 'src="/cases/files/c1/v.mp4"' in text and 'poster="/cases/files/c1/a.png"' in text
    assert "<b>79</b>" in text and "약 78% 감소" in text and 'href="/logbook/e/12"' in text
    assert 'class="in fig"' in text and "secret" not in text                                         # 폴더 밖 그림은 그리지 않음
    assert 'href="/cases/c0"' in text and "모든 사례 보기(2건)" in text                                  # 다른 사례
    status, _, body = _cases_get(port, "/cases/zz", "admin")
    assert status == 200 and "찾는 사례가 없어 목록을" in body.decode("utf-8") and 'href="/cases/c1"' in body.decode("utf-8")
    assert _cases_get(port, "/cases/Bad%20ID", "admin")[0] == 404


def test_cases_index_years_and_thumbs():
    """목록: 해마다 묶고, 대표 그림은 thumb → 포스터 → 절의 첫 그림(비교 칸 포함), 없으면 빈 틀."""
    from app.portal import cases as cases_mod

    items = [
        {"id": "a", "date": "2027-01-05", "title": "새해", "thumb": "t.png", "video": {"src": "v.mp4", "poster": "p.jpg"}},
        {"id": "b", "date": "2026-12-07", "title": "비교 그림만", "headline": "머리 문장",
         "sections": [{"layout": "compare", "columns": [{"image": {"src": "w.png"}}]}],
         "metrics": [{"label": "글자", "before": "", "after": "1"}, {"label": "응력", "before": "360", "after": "79", "unit": "MPa"}]},
        {"id": "c", "date": "2026-11-01", "title": "그림 없음", "thumb": "../x.png"},
    ]
    body, shown = cases_mod.render(items, "", "", {"name": "관리자", "is_admin": True})
    text = body.decode("utf-8")
    assert shown == "" and "사례 3건" in text
    assert text.index('<h2 id="y2027">2027</h2>') < text.index('<h2 id="y2026">2026</h2>')
    assert '<img src="/cases/files/a/t.png"' in text and "해석 영상" not in text and "p.jpg" not in text
    assert '<img src="/cases/files/b/w.png"' in text and '<h3>머리 문장</h3><p class="nm">비교 그림만</p>' in text
    assert '<span class="lb">응력</span>' in text and '<span class="lb">글자</span>' not in text      # 이전과 이후가 다 있는 첫 수치
    assert '<span class="th none" aria-hidden="true">' in text and "x.png" not in text
    tail = text.split("</style>")[-1]
    assert "·" not in tail and "—" not in tail


def test_cases_files_and_video_range(cases_server):
    port, _ = cases_server
    status, headers, body = _cases_get(port, "/cases/files/c1/a.png", "admin")
    assert status == 200 and headers["Content-Type"] == "image/png" and body.endswith(b"img")
    assert headers["Cache-Control"] == "no-store"                                              # 관문을 거치지 않는 캐시 금지
    data = bytes(range(256)) * 4
    status, headers, body = _cases_get(port, "/cases/files/c1/v.mp4", "admin", {"Range": "bytes=100-199"})
    assert status == 206 and body == data[100:200] and headers["Content-Range"] == "bytes 100-199/1024"
    assert headers["Accept-Ranges"] == "bytes" and headers["Content-Type"] == "video/mp4"
    assert _cases_get(port, "/cases/files/c1/v.mp4", "admin", {"Range": "bytes=1000-"})[2] == data[1000:]
    assert _cases_get(port, "/cases/files/c1/v.mp4", "admin", {"Range": "bytes=-24"})[2] == data[-24:]
    status, headers, _ = _cases_get(port, "/cases/files/c1/v.mp4", "admin", {"Range": "bytes=2000-"})
    assert status == 416 and headers["Content-Range"] == "bytes */1024"
    assert _cases_get(port, "/cases/files/c1/v.mp4", "admin")[2] == data                      # 구간 없으면 통째로
    status, _, body = _cases_get(port, "/cases/files/c1/v.mp4", "admin", {"Range": "bytes=" + "9" * 5000 + "-"})
    assert status == 200 and body == data                                                     # 이상한 구간은 무시
    req = urllib.request.Request(f"http://127.0.0.1:{port}/cases/files/c1/v.mp4", method="HEAD",
                                 headers={"Host": "hitess.hd.com", "Cookie": "hitess_portal=admin", "Range": "bytes=0-0"})
    resp = _opener.open(req, timeout=5)
    assert resp.status == 200 and resp.headers["Content-Length"] == "1024"                    # HEAD 는 Range 무시
    for bad in ("/cases/files/c1/../secret.png", "/cases/files/c1/%2e%2e/secret.png", "/cases/files/../secret.png",
                "/cases/files/c1/a.svg", "/cases/files/c1/none.png", "/cases/files/c1"):
        assert _cases_get(port, bad, "admin")[0] == 404, bad



def test_cases_scene_layout():
    """장면형 구성(2026-12-08): 머리 문장과 경과, 기준선이 있는 눈금, 증거 짝, 두 칸 비교, 상태 알약, 끝맺음."""
    from app.portal import cases as cases_mod

    case = {
        "id": "c9", "date": "2026-12-07", "hull": "4289", "title": "원래 제목", "by": "연구실 <b>",
        "headline": "사고 사흘 만에 <i>원인</i>을 밝혔습니다", "emphasis": ["사흘 만에", "em", "<i>원인</i>", "없는 말"],
        "timeline": [{"when": "12.04", "text": "손상", "tone": "bad"}, {"gap": "사흘"}, {"when": "12.07", "text": "보고", "tone": "x"}],
        "metrics_title": "눈금 제목",
        "metrics": [{"label": "최대 응력", "before": "360", "after": "79", "unit": "MPa", "limit": "355", "limit_label": "항복 355 MPa",
                     "scale": "400", "before_label": "사고 당시", "after_status": "소성 없음"},
                    {"label": "모멘트", "before": "약 413", "after": "155"}, {"label": "글자뿐", "before": "큼", "after": "작음"}],
        "sections": [
            {"layout": "pair", "heading": "증거", "images": [{"src": "a.png", "tag": "실제 손상"}, {"src": "b.png", "fit": "contain"}]},
            {"layout": "compare", "heading": "비교", "columns": [
                {"tone": "before", "title": "사고 당시", "image": {"src": "a.png"}, "result": {"src": "b.png"}, "facts": [{"label": "응력", "text": "360"}]},
                {"tone": "evil\"", "title": "개선"}, {"title": "셋째는 버림"}]},
            {"heading": "대책", "status": "제안 단계", "steps": ["하나"]},
        ],
    }
    other = {"id": "c1", "date": "2026-11-01", "title": "다른 사례", "hull": "1234"}
    body, shown = cases_mod.render([case, other], "c9", "", {"name": "관리자", "is_admin": True})
    text = body.decode("utf-8")
    assert shown == "c9"
    # 머리 문장: 강조는 이스케이프한 글 위에서만, 태그 글자('em')나 겹치는 구절로 마크업이 깨지지 않는다
    assert ('<h1 id="case-title">사고 <em>사흘 만에</em> <em>&lt;i&gt;원인&lt;/i&gt;</em>을 밝혔습니다</h1>') in text
    assert text.count("<h1") == 1 and '<p class="name">원래 제목</p>' in text and "관리자만 공개" in text
    assert '<li class="bad"><span class="when">12.04</span>' in text and '<li class="gap">사흘</li>' in text and 'class="x"' not in text
    # 눈금: 막대 길이는 적힌 숫자에서, 기준선에 닿은 이전 값만 빨갛게. 숫자를 못 읽으면 막대 없이 글자만
    assert 'class="track before over" style="grid-row:1" aria-hidden="true"><i style="width:90.00%">' in text
    assert 'class="track after" style="grid-row:2" aria-hidden="true"><i style="width:19.75%">' in text
    assert 'class="lim" style="--x:88.75%"><span>항복 355 MPa</span>' in text and "<span>400 MPa</span>" in text
    assert '<i style="width:82.60%">' in text and "<b>약 413</b>" in text and "<span>500</span>" in text       # 눈금 끝은 둥근 수
    assert "<b>큼</b>" in text and text.count('<i style="width:0%">') == 2
    assert ">사고 당시</span>" in text and ">이후</span>" in text and "눈금 제목" in text
    assert 'class="pair" style="--n:2"' in text and "<figcaption><b>실제 손상</b></figcaption>" in text and '<figure class="contain">' in text
    assert 'class="col before"><div class="top pic">' in text and 'class="res"><figure>' in text
    assert "evil" not in text and "셋째는 버림" not in text
    assert '<span class="pill"><i aria-hidden="true"></i>제안 단계</span>' in text
    assert 'href="/cases/c1"' in text and 'href="/cases/c9"' not in text and "다른 사례" in text      # 보고 있는 사례는 다른 사례에서 뺀다
    assert "<dt>수행</dt><dd>연구실 &lt;b&gt;</dd>" in text and "LogBook 원자료" not in text
    tail = text.split("</style>")[-1]
    assert "·" not in tail and "—" not in tail                                          # 틀이 가운뎃점, 줄표를 만들지 않는다


def test_cases_empty_and_wiring(tmp_path):
    from app.portal import cases as cases_mod
    from app.routers import portal_auth

    body, shown = cases_mod.render(cases_mod.load_cases(tmp_path), "", "", {"name": "관리자", "is_admin": True})
    assert shown == "" and "아직 올라온 사례가 없습니다" in body.decode("utf-8")
    assert "cases" in portal.RESERVED and ("cases", "문제 해결 사례", "화면을 연 횟수") in dict(portal.STATS_DOORS)["자료"]
    assert portal_auth.NEXT_CASES.fullmatch("/cases") and portal_auth.NEXT_CASES.fullmatch("/cases/4289-lb07")
    assert not portal_auth.NEXT_CASES.fullmatch("/cases//evil.com") and not portal_auth.NEXT_CASES.fullmatch("/cases/x?y")
    # 내용은 git 밖(공개 저장소에 사고 자료를 넣지 않는다)
    assert "backend" in cases_mod.CASES_DIR.parts and "logs" in cases_mod.CASES_DIR.parts


def _api(port, path, token=None, body=None, method=None):
    headers = {"Host": "hitess.hd.com"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8") if not isinstance(body, bytes) else body
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers, method=method or ("POST" if data else "GET"))
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8") or "{}")
    return resp.status, json.loads(resp.read().decode("utf-8"))


def test_board_api_token_file(tmp_path):
    """초안 API 토큰(계획 85): .env 에서 읽고, 환경 변수가 먼저, 짧은 값은 꺼짐."""
    from app.portal import board_api

    env = tmp_path / ".env"
    env.write_text("A=1\nHITESS_BOARD_TOKEN = 'abcdefghijklmnopqrstuvwxyz'\n", encoding="utf-8")
    assert board_api.load_token(env, {}) == "abcdefghijklmnopqrstuvwxyz"
    assert board_api.load_token(env, {"HITESS_BOARD_TOKEN": "z" * 30}) == "z" * 30
    env.write_text("HITESS_BOARD_TOKEN=short\n", encoding="utf-8")
    assert board_api.load_token(env, {}) == ""
    assert board_api.load_token(tmp_path / "none", {}) == ""
    assert board_api.authorized("Bearer " + "t" * 30, "t" * 30) and board_api.authorized("bearer " + "t" * 30, "t" * 30)
    assert not board_api.authorized("Bearer x", "t" * 30) and not board_api.authorized(None, "t" * 30) and not board_api.authorized("Bearer ", "")


def test_board_api_drafts(member_server, mail_outbox, monkeypatch):
    """답변 초안 API(계획 85): 토큰으로 글을 읽고 초안을 넣는다. 메일은 보내지 않고, 관리자 답변 칸에만 채워진다."""
    from app.portal import board_api

    port, store, _ = member_server
    token = "k" * 32
    assert _post(port, "/board/new", {"target": "LogBook", "title": "초안 시험", "content": "모델이 안 열립니다"}, "kim")[0] == 302
    mail_outbox.drain()
    mail_outbox.box.clear()
    # 토큰이 없으면 API 자체가 꺼져 있다
    monkeypatch.setattr(board_api, "load_token", lambda *a, **k: "")
    assert _api(port, "/api/board/posts", token) == (404, {"error": "api_off"})
    monkeypatch.setattr(board_api, "load_token", lambda *a, **k: token)
    assert _api(port, "/api/board/posts")[0] == 401
    assert _api(port, "/api/board/posts", "x" * 32)[0] == 401
    assert _api(port, "/api/board/posts/1/draft", "x" * 32, {"content": "a"})[0] == 401
    status, data = _api(port, "/api/board/posts?waiting=1", token)
    assert status == 200 and [r["id"] for r in data["rows"]] == [1] and data["rows"][0]["has_draft"] is False
    assert "author_id" not in data["rows"][0]
    status, post = _api(port, "/api/board/posts/1", token)
    assert status == 200 and post["content"] == "모델이 안 열립니다" and post["draft"] is None and post["link"].endswith("/board/1")
    assert "A2" not in json.dumps(post)                                   # 사번은 싣지 않는다
    assert _api(port, "/api/board/posts/99", token)[0] == 404
    # 초안 넣기 → 관리자 답변 칸에만 채워지고 메일은 없다
    status, data = _api(port, "/api/board/posts/1/draft", token, {"content": "  2.3 판에서 고쳤습니다.\r\n다시 열어 보세요.  "})
    assert status == 200 and data["state"] == "saved"
    assert store.draft(1)["content"] == "2.3 판에서 고쳤습니다.\n다시 열어 보세요."
    mail_outbox.drain()
    assert mail_outbox.box == []
    _, _, page = _lab(port, "/board/1", "admin")
    assert "Claude 답변 초안" in page and "2.3 판에서 고쳤습니다." in page and "/board/1/draft/delete" in page
    kim = _lab(port, "/board/1", "kim")[2]
    assert "2.3 판에서" not in kim and "Claude 답변 초안" not in kim
    assert 'class="draftmark"' in _lab(port, "/board", "admin")[2] and 'class="draftmark"' not in _lab(port, "/board", "kim")[2]
    assert _api(port, "/api/board/posts/1", token)[1]["draft"]["content"].startswith("2.3 판")
    assert _api(port, "/api/board/posts/1/draft", token, b"not json")[0] == 400
    assert _api(port, "/api/board/posts/1/draft", token, {"content": 3})[0] == 400
    assert _api(port, "/api/board/posts/1/draft", token, {"content": "x" * (board_mod_answer_max() + 1)})[0] == 400
    assert _api(port, "/api/board/posts/99/draft", token, {"content": "a"})[0] == 404
    assert _api(port, "/api/board/posts/1/draft", token, {"contents": "a"})[0] == 400 and store.draft(1) is not None   # 칸이 빠지면 지우지 않는다
    assert _api(port, "/api/board/posts/9223372036854775808", token)[0] == 404
    assert _api(port, "/api/board/posts/9223372036854775808/draft", token, {"content": "a"})[0] == 404
    seen = store.draft(1)["saved_at"]
    assert f'name="draft_at" value="{seen}"' in page
    # 초안 버리기는 관리자만
    assert _post(port, "/board/1/draft/delete", {}, "kim")[0] == 403
    assert _post(port, "/board/1/draft/delete", {"draft_at": "1999-01-01 00:00:00"}, "admin")[0] == 302 and store.draft(1) is not None   # 다른 판은 남김
    assert _post(port, "/board/1/draft/delete", {"draft_at": seen}, "admin")[0] == 302 and store.draft(1) is None
    # 상태만 바꾸면 초안은 남고, 답변을 등록하면 지운다
    _api(port, "/api/board/posts/1/draft", token, {"content": "다시 쓴 초안"})
    assert _post(port, "/board/1/reply", {"content": "", "status": "검토 중", "only_status": "1"}, "admin")[0] == 302
    assert store.draft(1) is not None
    at = store.draft(1)["saved_at"]
    assert _post(port, "/board/1/reply", {"content": "초안 없이 쓴 답", "cc": ""}, "admin")[0] == 302
    assert store.draft(1) is not None                                     # 초안을 보지 않고 쓴 답변은 초안을 지우지 않는다
    assert _post(port, "/board/1/reply", {"content": "다시 쓴 초안", "cc": "", "draft_at": at}, "admin")[0] == 302
    assert store.draft(1) is None
    # 업데이트 안내 연결(3단계): 지금 목록에 있는 안내만, 메일 없음
    monkeypatch.setattr(portal.Handler, "_note_choices", lambda self: {"wb": [{"id": "u7", "date": "2026-12-09", "title": "보고서 저장"}], "lb": []},
                        raising=False)
    status, data = _api(port, "/api/board/notes", token)
    assert status == 200 and data["wb"][0]["id"] == "u7" and data["lb"] == []
    assert _api(port, "/api/board/notes")[0] == 401
    mail_outbox.drain()
    mail_outbox.box.clear()
    status, data = _api(port, "/api/board/posts/1/notes", token, {"source": "wb", "note_id": "u7"})
    assert status == 200 and data["state"] == "new" and data["title"] == "보고서 저장"
    assert _api(port, "/api/board/posts/1/notes", token, {"source": "wb", "note_id": "u7"})[1]["state"] == "same"
    assert [n["note_id"] for n in store.note_links(1)] == ["u7"]
    assert _api(port, "/api/board/posts/1/notes", token, {"source": "wb", "note_id": "nope"}) == (404, {"error": "note_not_found"})
    assert _api(port, "/api/board/posts/99/notes", token, {"source": "wb", "note_id": "u7"})[0] == 404
    assert _api(port, "/api/board/posts/1/notes", token, {"source": "wb"})[0] == 400
    assert _api(port, "/api/board/posts/1/notes", "x" * 32, {"source": "wb", "note_id": "u7"})[0] == 401
    assert _api(port, "/api/board/posts/1", token)[1]["notes"][0]["title"] == "보고서 저장"
    mail_outbox.drain()
    assert mail_outbox.box == []
    # 빈 글은 초안 지우기
    _api(port, "/api/board/posts/1/draft", token, {"content": "a"})
    assert _api(port, "/api/board/posts/1/draft", token, {"content": " "})[1]["state"] == "cleared" and store.draft(1) is None


def board_mod_answer_max():
    from app.portal import board as board_mod
    return board_mod.ANSWER_MAX


def test_board_cc_email_and_proxy_author(member_server, mail_outbox, monkeypatch):
    """2026-12-09: 회원이 아닌 사람은 메일 주소로 참조, 관리자는 메일 문의를 회원 이름으로 대신 올린다."""
    port, store, _ = member_server
    people = {"A6": {"employee_id": "A6", "name": "박참조", "department": "의장설계부"},
              "A2": {"employee_id": "A2", "name": "<김>", "department": "선체설계부"}}

    def fake_members(url, token, q="", ids=(), timeout=3.0):
        if token == "down-admin":
            return "down", []
        return "ok", [people[e] for e in ids if e in people] if ids else list(people.values())

    monkeypatch.setattr(portal, "fetch_members", fake_members)
    # 대신 등록: 관리자가 작성자를 A6 로 고르면 A6 의 글이 된다(대신 올린 사람은 관리자 화면에만)
    page = _lab(port, "/board/new", "admin")[2]
    assert 'id="author-input"' in page and 'name="author"' in page
    assert 'id="author-input"' not in _lab(port, "/board/new", "kim")[2]
    status, headers, _ = _post(port, "/board/new", {"target": "WorkBench", "title": "메일 문의", "content": "메일로 받은 내용", "author": "a6"}, "admin")
    assert status == 302
    post_id = int(headers["Location"].split("/board/")[1].split("?")[0])
    post = store.get(post_id)
    assert (post["author_id"], post["author_name"], post["author_department"], post["registered_by"], post["registered_name"]) == \
        ("A6", "박참조", "의장설계부", "A1", "관리자")
    assert "관리자 대신 등록" in _lab(port, f"/board/{post_id}", "admin")[2]
    assert "관리자 대신 등록" not in _lab(port, f"/board/{post_id}", "kim")[2] and 'title="메일 문의를 관리자가 대신 올림"' not in _lab(port, f"/board/{post_id}", "kim")[2]
    # 회원이 아니면 작성자로 정하지 않고 되돌린다, LogBook 이 안 닿아도 저장하지 않는다
    before = len(store.list())
    status, _, text = _post(port, "/board/new", {"target": "WorkBench", "title": "t", "content": "c", "author": "A9"}, "admin")
    assert status == 400 and "A9" in text and "회원이 아니" in text
    assert _post(port, "/board/new", {"target": "WorkBench", "title": "t", "content": "c", "author": "A6"}, "down-admin")[0] == 400
    assert len(store.list()) == before
    # 관리자가 아니면 작성자 칸을 보내도 자기 글이 된다
    status, headers, _ = _post(port, "/board/new", {"target": "WorkBench", "title": "내 글", "content": "c", "author": "A6"}, "kim")
    mine = store.get(int(headers["Location"].split("/board/")[1].split("?")[0]))
    assert mine["author_id"] == "A2" and mine["registered_by"] == ""
    # 메일 주소 참조: 모양이 틀리면 되돌리고, 맞으면 주소 그대로 참조로 간다
    mail_outbox.drain()
    mail_outbox.box.clear()
    mail_outbox.ccs.clear()
    status, _, text = _post(port, f"/board/{post_id}/reply", {"content": "답", "cc": "A6,bad@x"}, "admin")
    assert status == 400 and "bad@x" in text and len([r for r in store.replies(post_id) if r["is_dev"]]) == 0
    assert _post(port, f"/board/{post_id}/reply", {"content": "고쳤습니다", "cc": "Out.Side@Partner.co.kr, A2"}, "admin")[0] == 302
    mail_outbox.drain()
    assert [m[2] for m in mail_outbox.box] == [["a6@hd.test"]] and mail_outbox.ccs == [["out.side@partner.co.kr", "a2@hd.test"]]
    dev = [r for r in store.replies(post_id) if r["is_dev"]][-1]
    assert dev["cc"] == [{"email": "out.side@partner.co.kr"}, people["A2"]]
    page = _lab(port, f"/board/{post_id}", "admin")[2]
    assert 'name="cc" value="out.side@partner.co.kr,A2"' in page and "참조 메일 out.side@partner.co.kr, &lt;김&gt;(선체설계부)" in page
    assert 'class="mail"' in page
    long_mail = "a" * 250 + "@x.com"                                       # 254자를 넘는 주소는 잘라 받지 않고 되돌린다
    assert _post(port, f"/board/{post_id}/reply", {"content": "답", "cc": long_mail}, "admin")[0] == 400

def test_board_layout_mine_tab_status_default_and_notes_below(member_server, tmp_path, monkeypatch):
    """2026-12-11 게시판 다듬기: 일반 사용자는 '내 요청' 탭, 접수 글 답변 칸은 '검토 중' 기본, 반영 안내는 대화 아래, 관리자 줄은 목록 아래."""
    port, _, _ = member_server
    _note_setup(member_server, tmp_path, monkeypatch)
    assert _post(port, "/board/new", {"target": "LogBook", "title": "내 글", "content": "위\n\n\n\n\n아래"}, "kim")[0] == 302
    assert _post(port, "/board/new", {"target": "LogBook", "title": "남의 글", "content": "c"}, "lee")[0] == 302
    page = _lab(port, "/board", "kim")[2]
    assert 'class="mytab"' in page and "내 요청<span>1</span>" in page and 'name="mine"' not in page   # 체크박스 대신 탭
    mine = _lab(port, "/board?mine=1", "kim")[2]
    assert 'class="mytab" href="/board" aria-current=true' in mine and "남의 글" not in mine
    assert 'name=mine value=1' in mine                                          # 찾기에도 내 요청 거르기가 이어진다
    admin = _lab(port, "/board", "admin")[2]
    assert 'class="mytab"' not in admin and 'name="mine"' in admin              # 관리자는 체크박스 그대로
    assert admin.index('class="reqs"') < admin.index('href="/stats"')            # 접속 통계는 목록 아래
    post = _lab(port, "/board/1", "admin")[2]
    assert 'value="검토 중" checked' in post                                     # 접수 글은 '검토 중'을 미리 고른다
    assert "위\n\n아래" in post                                                 # 연속 빈 줄은 화면에서 하나로
    import time
    t0 = time.perf_counter()
    assert portal.views._squeeze_blank_lines("a" + " " * 200000 + "b") == "a" + " " * 200000 + "b"   # 긴 공백도 한 번에(제곱 시간 아님)
    assert portal.views._squeeze_blank_lines("a\r\n \n\t\n\nb\n\nc") == "a\n \nb\n\nc"
    assert time.perf_counter() - t0 < 0.5
    status, _, again = _post(port, "/board/1/reply", {"content": "답", "status": "접수", "cc": "bad@x"}, "admin")
    assert status == 400 and 'value="접수" checked' in again                   # 저장 오류 뒤에는 고른 상태 그대로
    assert _post(port, "/board/1/notes", {"note": "lb:2026-12-04-search"}, "admin")[0] == 302
    other = _lab(port, "/board/1", "lee")[2]
    assert other.index('class="turns"') < other.index('id="notes"')              # 반영 안내는 대화 아래


def test_config_reloads_within_same_clock_tick(tmp_path):
    """같은 시각 눈금 안에 portal.json 을 다시 쓰면 고친 시각이 같다(2026-12-11 영상 시험이 한 번 실패한 까닭). 크기도 같이 본다."""
    import os

    cfg_file = tmp_path / "portal.json"
    cfg_file.write_text(json.dumps({"lab": {"departments": ["구조시스템연구실"]}}), encoding="utf-8")
    cfg = portal.Config(cfg_file)
    assert cfg.get().lab["departments"] == ("구조시스템연구실",)
    st = cfg_file.stat()
    cfg_file.write_text(json.dumps({"lab": {"departments": ["구조시스템연구실", "선체설계부"]}}), encoding="utf-8")
    os.utime(cfg_file, ns=(st.st_atime_ns, st.st_mtime_ns))                 # 고친 시각을 앞 판과 똑같이 맞춘다
    assert cfg_file.stat().st_mtime_ns == st.st_mtime_ns
    assert cfg.get().lab["departments"] == ("구조시스템연구실", "선체설계부")
