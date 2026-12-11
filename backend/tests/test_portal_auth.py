"""Hi-TESS 메인 페이지 '연구실 전용' 본인 확인(routers/portal_auth.py, 2026-11-30).

Windows 계정 확인은 _windows_admit 를 가짜로 바꾼다(실제 도메인 컨트롤러에 묻지 않는다)."""
import pytest

from app.routers import auth as auth_router
from app.routers import portal_auth


def test_sign_and_verify():
    key = b"k" * 32
    value = portal_auth.sign("A300001", 8, now=1000, key=key)
    assert portal_auth.verify(value, now=1000, key=key) == "A300001"
    assert portal_auth.verify(value, now=1000 + 8 * 3600 + 1, key=key) is None          # 기한이 지남
    assert portal_auth.verify(value, now=1000, key=b"x" * 32) is None                   # 다른 열쇠(API 를 다시 켬)
    eid, exp, mac = value.split(".")
    assert portal_auth.verify(f"A300002.{exp}.{mac}", now=1000, key=key) is None         # 사번을 바꿔 치기
    for bad in ("", "a.b", "a.b.c.d", "A1.x.y"):
        assert portal_auth.verify(bad, key=key) is None


def _windows_as(monkeypatch, employee_id):
    monkeypatch.setattr(portal_auth, "windows_identity", lambda request: (employee_id, ""))


def test_login_sets_cookie_and_returns_to_portal(client, make_user, monkeypatch):
    make_user("A300001", level=2)
    _windows_as(monkeypatch, "A300001")
    r = client.get("/portal/login?next=/lab/council", headers={"Host": "hitess.hd.com:9095"}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://hitess.hd.com/lab/council?login=ok"
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("hitess_portal=A300001.") and "HttpOnly" in cookie and "Path=/" in cookie
    # 메인 페이지 밖으로는 보내지 않는다
    r = client.get("/portal/login?next=//evil.example", headers={"Host": "evil.example"}, follow_redirects=False)
    assert r.headers["location"] == "http://hitess.hd.com/lab?login=ok"
    # 중점 과제(계획 90)는 받은 과제 주소로 돌아간다. 모양이 틀리면 /lab
    r = client.get("/portal/login?next=/lab/focus/mb-engine", headers={"Host": "hitess.hd.com:9095"}, follow_redirects=False)
    assert r.headers["location"] == "http://hitess.hd.com/lab/focus/mb-engine?login=ok"
    r = client.get("/portal/login?next=/lab/focus/..%2Fx", headers={"Host": "hitess.hd.com:9095"}, follow_redirects=False)
    assert r.headers["location"] == "http://hitess.hd.com/lab?login=ok"


def test_login_failure_goes_back_with_reason(client, monkeypatch):
    def fail(request):
        raise auth_router.WindowsAuthFailed(401, "negotiate", {"WWW-Authenticate": "Negotiate"})

    monkeypatch.setattr(portal_auth, "windows_identity", fail)
    r = client.get("/portal/login", headers={"Host": "hitess.hd.com:9095"}, follow_redirects=False)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Negotiate"
    assert "http://hitess.hd.com/lab?login=unavailable" in r.text and "set-cookie" not in r.headers


def test_whoami(client, make_user, db):
    make_user("A300001", level=3)
    token = portal_auth.sign("A300001", 1)
    r = client.get("/api/portal/whoami", headers={"X-Portal-Token": token})
    assert r.status_code == 200
    body = r.json()
    assert body["employee_id"] == "A300001" and body["is_admin"] is True and body["state"] == "member" and set(body) == {
        "state", "employee_id", "name", "department", "level", "is_admin", "wb_admin"}
    assert body["wb_admin"] is False          # LogBook LV3 이지만 WorkBench 관리자는 아니다(협의체 입구는 이 값을 본다)
    assert client.get("/api/portal/whoami").status_code == 401
    assert client.get("/api/portal/whoami", headers={"X-Portal-Token": token + "x"}).status_code == 401
    r = client.get("/api/portal/whoami", headers={"X-Portal-Token": portal_auth.sign("A399999", 1)})
    assert r.status_code == 200 and r.json()["state"] == "new"                 # Windows 로 확인됐지만 WorkBench 에 가입 안 함


def test_states_new_and_pending_still_get_cookie(client, monkeypatch):
    """회원이 아니거나 승인 대기여도 본인 확인은 끝났으므로 쿠키를 남긴다(메인 페이지가 가입이나 대기 안내로 보낸다)."""
    _windows_as(monkeypatch, "A355555")
    r = client.get("/portal/login?next=/join", headers={"Host": "hitess.hd.com:9095"}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "http://hitess.hd.com/join?login=ok"
    token = r.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    assert client.get("/api/portal/whoami", headers={"X-Portal-Token": token}).json()["state"] == "new"
    from conftest import wb_put

    wb_put("A355555", name="대기자", active=False, department="구조시스템연구실")
    body = client.get("/api/portal/whoami", headers={"X-Portal-Token": token}).json()
    assert body["state"] == "pending" and body["name"] == "대기자" and body["is_admin"] is False
    wb_put("A355555", name="대기자", active=True, department="구조시스템연구실")
    body = client.get("/api/portal/whoami", headers={"X-Portal-Token": token}).json()
    assert body["state"] == "member" and body["department"] == "구조시스템연구실"


def test_members_for_board_cc(client, make_user):
    """게시판 답변 참조 고르기(2026-12-09): 관리자만, 활성 회원을 이름, 부서, 사번으로 찾는다. 메일 주소는 주지 않는다."""
    from conftest import wb_put

    make_user("A300001", level=3)
    make_user("A300002", level=2)
    wb_put("A300010", name="김선체", department="선체설계부")
    wb_put("A300011", name="김의장", department="의장설계부")
    wb_put("A300012", name="김대기", department="선체설계부", active=False)
    admin = {"X-Portal-Token": portal_auth.sign("A300001", 1)}
    rows = client.get("/api/portal/members", params={"q": "김"}, headers=admin).json()["rows"]
    assert [r["employee_id"] for r in rows] == ["A300010", "A300011"]               # 승인 대기(비활성)는 빠진다
    assert set(rows[0]) == {"employee_id", "name", "department"}
    assert [r["name"] for r in client.get("/api/portal/members", params={"q": "선체설계"}, headers=admin).json()["rows"]] == ["김선체"]
    assert client.get("/api/portal/members", params={"q": " "}, headers=admin).json()["rows"] == []
    got = client.get("/api/portal/members", params={"ids": "a300011,A300012,A399999"}, headers=admin).json()["rows"]
    assert [r["employee_id"] for r in got] == ["A300011"]                               # 사번 확인: 활성 회원만
    many = [f"A3001{i:02d}" for i in range(30)]                                         # 참조 30명까지 한 번에 확인(Codex 검토)
    for e in many:
        wb_put(e, name=e, department="선체설계부")
    got = client.get("/api/portal/members", params={"ids": ",".join(many)}, headers=admin).json()["rows"]
    assert [r["employee_id"] for r in got] == many
    member = {"X-Portal-Token": portal_auth.sign("A300002", 1)}
    assert client.get("/api/portal/members", params={"q": "김"}, headers=member).status_code == 403
    assert client.get("/api/portal/members", params={"q": "김"}).status_code == 401
