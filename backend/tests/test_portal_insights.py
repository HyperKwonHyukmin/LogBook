"""계획 84 3단계 — Hi-TESS 사용 통계(/insights, WorkBench 관리자만)."""
import json
import threading
import urllib.error
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.portal import insights
from app.portal import server as portal

TODAY = date(2026, 12, 8)
WB = {
    "app": "workbench", "today": "2026-12-08", "days": 30, "since": "2026-04-06",
    "series": [{"day": "2026-12-07", "active": 9, "runs": 21, "failed": 0}, {"day": "2026-12-08", "active": 9, "runs": 8, "failed": 2}],
    "active": {"d1": 9, "d7": 34, "d30": 89},
    "months": [{"month": "2026-11", "active": 86, "new": 37, "returned": 28, "prev_active": 42},
               {"month": "2026-12", "active": 37, "new": 6, "returned": 26, "prev_active": 86}],
    "programs": [{"program": "GroupModuleUnit", "runs": 1737, "failed": 36, "users": 16, "median_seconds": 1},
                 {"program": "MooringFitting <b>", "runs": 66, "failed": 34, "users": 7, "median_seconds": 2},
                 {"program": "PsaReport", "runs": 1, "failed": 1, "users": 1, "median_seconds": None}],
    "sessions": {"count": 761, "median_active_minutes": 4.8, "active_hours": 126.5},
    "pages": [{"page": "Truss Structural Assessment", "hours": 38.4}],
    "versions": [{"version": "1.7.27", "users": 15}, {"version": "1.8.5", "users": 6}, {"version": "1.10.0", "users": 1}],
    "client_errors": [{"day": "2026-11-24", "n": 4}, {"day": "2026-12-08", "n": 22}],
    "departments": [{"department": "기장설계부", "users": 29, "runs": 429}, {"department": "그 밖", "users": 22, "runs": 967}],
    "min_dept_users": 3,
}
LB = {
    "app": "logbook", "today": "2026-12-08", "days": 30, "since": None, "kinds": {"visit": "들어온 사람", "search": "검색"},
    "series": [], "active": {"d1": 0, "d7": 0, "d30": 0}, "months": [], "departments": [], "min_dept_users": 3,
    "wb_exports": [{"day": "2026-11-20", "n": 1}], "confirmed_monthly": [{"month": "2026-11", "n": 138}], "entries_total": 166,
}


def test_render_summary_checks_and_escaping():
    body = insights.render({"workbench": (WB, ""), "logbook": (LB, "")}, 30, "", {"name": "관리자", "wb_admin": True},
                           {"first": "2026-11-30", "today_visitors": 12, "avg_last7": 20.5, "avg_period": 18.0}, today=TODAY)
    text = body.decode("utf-8")
    assert "<h1>사용 통계</h1>" in text and "최근 30일 <b><span class=\"num\">89</span>명</b>" in text
    assert "WorkBench 받음" in text and "LogBook 받음" in text and "기록 모으는 중" in text
    # 살펴볼 것: 실패율 높은 프로그램(이름은 이스케이프), 오늘 오류 급증, 최신 버전(1.10.0 이 1.8.5 보다 새 버전)
    assert "<b>MooringFitting &lt;b&gt;</b> 실패" in text and "MooringFitting <b>" not in text
    assert "PsaReport</b> 실패" not in text                       # 1건짜리는 걸지 않는다
    assert "오늘 클라이언트 오류 <span class=\"num\">22</span>건" in text
    assert "최신 <b>1.10.0</b>" in text
    assert "재방문" in text and "<small>30%</small>" in text      # 26/86
    assert 'href="/stats"' in text and "20.5" in text
    assert 'aria-current=page>최근 30일' in text
    tail = text.split("</style>")[-1]
    assert "·" not in tail and "—" not in tail


def test_admin_room_only_for_workbench_admins():
    """사용 통계는 사이트 메뉴가 아니라 연구실 첫 화면의 '관리자 전용' 칸에만 있다(2026-12-09 펼침 목록을 없앤 뒤, admin_items)."""
    from app.portal import views

    assert "/insights" in [href for href, _, _ in views.admin_items({"name": "가", "wb_admin": True})]
    assert "/insights" not in [href for href, _, _ in views.admin_items({"name": "나", "is_admin": True, "wb_admin": False})]
    assert views.admin_items(None) == []
    for user in ({"name": "가", "wb_admin": True, "lab_member": True}, None):
        assert 'href="/insights"' not in views.site_nav(user)
    page = insights.render({"workbench": (WB, ""), "logbook": (LB, "")}, 30, "",
                           {"name": "가", "wb_admin": True, "lab_member": True}, today=TODAY).decode("utf-8")
    assert '<a class="sn-a sn-key on" href="/lab">' in page                  # 사용 통계 화면에서는 '연구실 전용' 열쇠가 켜진다


def test_render_when_a_server_is_down():
    text = insights.render({"workbench": (None, "응답 없음"), "logbook": (LB, "")}, 90, today=TODAY).decode("utf-8")
    assert "WorkBench 응답 없음" in text and "합계를 받지 못했습니다" in text and "aria-current=page>최근 90일" in text


class _Up(BaseHTTPRequestHandler):
    hits = []

    def do_GET(self):  # noqa: N802
        _Up.hits.append(self.path)
        data = WB if self.path.startswith("/wb") else LB
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


@pytest.fixture
def ins_server(tmp_path, monkeypatch):
    up = ThreadingHTTPServer(("127.0.0.1", 0), _Up)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{up.server_address[1]}"
    monkeypatch.setattr(insights, "SOURCES", (("workbench", "WorkBench", base + "/wb"), ("logbook", "LogBook", base + "/lb")))
    insights.clear_cache()
    _Up.hits = []
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {"departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/api/portal/whoami",
                                       "login": {"port": 9095, "path": "portal/login"}}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    people = {
        "wbadmin": {"employee_id": "A1", "name": "관리자", "department": "구조시스템연구실", "is_admin": False, "wb_admin": True, "state": "member"},
        "lbadmin": {"employee_id": "A2", "name": "LB관리자", "department": "설계부", "is_admin": True, "wb_admin": False, "state": "member"},
        "member": {"employee_id": "A3", "name": "회원", "department": "설계부", "is_admin": False, "state": "member"},
    }
    monkeypatch.setattr(portal, "fetch_identity",
                        lambda url, token, timeout=3.0: ("ok", people[token]) if token in people else ("invalid", None))
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        up.shutdown()
        up.server_close()
        insights.clear_cache()


def _get(port, path, cookie=None):
    h = {"Host": "hitess.hd.com"}
    if cookie:
        h["Cookie"] = f"hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h)
    opener = urllib.request.build_opener(type("NoRedirect", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *a, **k: None}))
    try:
        resp = opener.open(req, timeout=10)
    except urllib.error.HTTPError as exc:
        resp = exc
    return resp.status, dict(resp.headers), resp.read()


def test_insights_only_for_workbench_admins(ins_server):
    port = ins_server
    status, headers, _ = _get(port, "/insights")
    assert status == 302 and headers["Location"].endswith("next=/insights")
    for who in ("lbadmin", "member"):                          # LogBook 관리자여도 WorkBench 관리자가 아니면 막는다
        status, _, body = _get(port, "/insights", who)
        assert status == 403 and "WorkBench 관리자만" in body.decode("utf-8")
    assert _Up.hits == []                                      # 막힌 사람에게는 합계를 받으러 가지도 않는다


def test_insights_page_collects_both_and_caches(ins_server):
    port = ins_server
    status, headers, body = _get(port, "/insights?days=90", "wbadmin")
    text = body.decode("utf-8")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert "WorkBench 받음" in text and "LogBook 받음" in text and "GroupModuleUnit" in text
    assert sorted(_Up.hits) == ["/lb?days=90", "/wb?days=90"]
    _get(port, "/insights?days=90", "wbadmin")
    assert len(_Up.hits) == 2                                  # 1분 안에는 받아 둔 것을 쓴다
    _get(port, "/insights?days=7", "wbadmin")                  # 없는 기간은 30일로
    assert "/wb?days=30" in _Up.hits
