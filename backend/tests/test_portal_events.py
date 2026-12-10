"""Hi-TESS 일정(계획 86, 2026-12-10) — 메인 페이지 구역, /events 목록과 상세, 관리자 등록, 자료 보기와 받기."""
import json
import threading
import urllib.error
import urllib.request
from urllib.parse import quote

import pytest

from app.portal import events as events_mod
from app.portal import server as portal


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
PDF = b"%PDF-1.7\n" + b"x" * 2000
PPTX = b"PK\x03\x04" + b"y" * 500
HTML = "<!doctype html><title>발표</title><script>1</script>".encode("utf-8")
PEOPLE = {
    "admin": {"state": "member", "employee_id": "A1", "name": "관리자", "department": "구조시스템연구실", "level": 3, "is_admin": True},
    "kim": {"state": "member", "employee_id": "A2", "name": "김", "department": "선체설계부", "level": 2, "is_admin": False},
}


@pytest.fixture
def ev_server(tmp_path, monkeypatch):
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {"departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/whoami",
                                       "login": {"port": 9095, "path": "portal/login"}}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<nav>{{SITE_NAV}}</nav><div>{{EVENTS}}</div>", encoding="utf-8")
    monkeypatch.setattr(portal, "fetch_identity", lambda url, token, timeout=3.0:
                        ("ok", PEOPLE[token]) if token in PEOPLE else ("invalid", None))
    monkeypatch.setattr(events_mod, "today", lambda: "2026-12-10")
    store = events_mod.Events(tmp_path / "portal" / "events.sqlite3")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path,
                             stats=portal.Stats(tmp_path / "s.json", today=lambda: "2026-12-10"), events_store=store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], store
    finally:
        srv.shutdown()
        srv.server_close()


def _req(port, path, *, cookie=None, data=None, headers=None, method=None):
    h = {"Host": "hitess.hd.com", **(headers or {})}
    if cookie:
        h["Cookie"] = f"hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=h, method=method)
    try:
        resp = _opener.open(req, timeout=10)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    return resp.status, dict(resp.headers), resp.read()


def _multipart(port, path, fields, files=(), cookie: str | None = "admin", origin=None):
    boundary = "----hitess-events"
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8") for k, v in fields.items()]
    for name, blob in files:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n'.encode("utf-8") + blob + b"\r\n")
    payload = b"".join(parts) + f"--{boundary}--\r\n".encode()
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if origin:
        headers["Origin"] = origin
    return _req(port, path, cookie=cookie, data=payload, headers=headers, method="POST")


def _post(port, path, cookie="admin"):
    return _req(port, path, cookie=cookie, data=b"", headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")


EVENT = {"title": "구조해석 자동화 협의체 3차", "kind": "협의체", "day": "2026-12-15", "time": "14:00~16:00",
         "place": "본관 3층 회의실", "audience": "선체설계부", "summary": "LogBook 사용 현황 공유",
         "content": "결정: 다음 회의는 1월\n참고 http://hitess.hd.com/lbupdates"}


def test_validate_and_dates():
    values, err = events_mod.validate(EVENT)
    assert err == "" and values["end_day"] == ""
    assert events_mod.validate({**EVENT, "title": " "})[1] == "제목을 적어 주세요."
    assert events_mod.validate({**EVENT, "kind": "잡담"})[1] == "종류를 골라 주세요."
    assert events_mod.validate({**EVENT, "day": "2026-02-30"})[1] == "날짜를 골라 주세요."
    assert "뒤여야" in events_mod.validate({**EVENT, "end_day": "2026-12-14"})[1]
    assert events_mod.validate({**EVENT, "end_day": "2026-12-15"})[0]["end_day"] == ""      # 같은 날이면 하루 일정
    assert events_mod.when_text({"day": "2026-12-15", "end_day": "2026-12-16"}) == "2026-12-15 (화) ~ 12-16 (수)"
    assert events_mod.when_text({"day": "2026-12-31", "end_day": "2027-01-02"}) == "2026-12-31 (목) ~ 2027-01-02 (토)"
    assert events_mod.dday({"day": "2026-12-15", "end_day": ""}, "2026-12-10") == "D-5"
    assert events_mod.dday({"day": "2026-12-10", "end_day": ""}, "2026-12-10") == "오늘"
    assert events_mod.dday({"day": "2026-12-09", "end_day": "2026-12-11"}, "2026-12-10") == "진행 중"
    assert events_mod.dday({"day": "2026-12-01", "end_day": ""}, "2026-12-10") == ""


def test_check_file_rejects_locked_and_unknown():
    assert events_mod.check_file("a.pdf", PDF) == ""
    assert events_mod.check_file("발표.pptx", PPTX) == ""
    assert events_mod.check_file("p.html", HTML) == ""
    assert "DRM" in events_mod.check_file("a.pdf", b"\x01\x02HHIDRMC" + PDF)                # 머리가 PDF 가 아님
    assert "DRM" in events_mod.check_file("a.pdf", b"%PDF-2.0 MicrosoftIRMServices EncryptedPayload")   # IRM 보호 PDF
    assert "DRM" in events_mod.check_file("b.docx", b"\xd0\xcf\x11\xe0" + b"z" * 100)         # Office 가 zip 이 아님(IRM 묶음)
    assert "DRM" in events_mod.check_file("c.ppt", b"\xd0\xcf\x11\xe0" + "EncryptedPackage".encode("utf-16-le"))
    assert "DRM" in events_mod.check_file("d.html", b"<p>\x00\x00")
    assert "올릴 수 없는 종류" in events_mod.check_file("run.exe", b"MZ")
    assert "올릴 수 없는 종류" in events_mod.check_file("x.svg", b"<svg/>")                   # SVG 는 스크립트를 품을 수 있어 받지 않는다
    assert events_mod.clean_name("C:\\fakepath\\보고\"서.pdf") == "보고서.pdf"
    files, err = events_mod.check_files([("a.pdf", PDF)] * (events_mod.FILES_PER_UPLOAD + 1))
    assert files == [] and "개까지" in err


def test_empty_store_does_not_create_db(tmp_path):
    store = events_mod.Events(tmp_path / "x" / "events.sqlite3")
    assert store.split("2026-12-10") == ([], []) and store.get(1) is None and store.file(1) is None
    assert not (tmp_path / "x").exists()


def test_public_list_and_main_page_without_login(ev_server):
    port, store = ev_server
    status, _, body = _req(port, "/")
    text = body.decode("utf-8")
    assert status == 200 and "지금 예정된 일정이 없습니다." in text
    assert 'href="/#events" data-sec="events"' in text                                   # 사이트 메뉴의 일정
    up = store.create(events_mod.validate(EVENT)[0], "A1")
    past = store.create(events_mod.validate({**EVENT, "title": "LogBook 설명회", "kind": "설명회", "day": "2026-11-18"})[0], "A1")
    store.delete(store.create(events_mod.validate({**EVENT, "title": "지운 일정"})[0], "A1"), "A1")
    text = _req(port, "/")[2].decode("utf-8")
    assert f'href="/events/{up}"' in text and "D-5" in text and f'href="/events/{past}"' in text and "지운 일정" not in text
    assert text.index("다가오는 일정") < text.index(f'/events/{up}"') < text.index("지난 일정") < text.index(f'/events/{past}"')
    status, _, body = _req(port, "/events")                                              # 쿠키 없이 열린다
    text = body.decode("utf-8")
    assert status == 200 and "구조해석 자동화 협의체 3차" in text and "2026년 지난 일정" in text and "지운 일정" not in text
    assert 'href="/events/new">관리자 일정 등록' in text                                    # 누군지 모를 때만 작은 링크
    text = _req(port, "/events?kind=" + quote("설명회"))[2].decode("utf-8")
    assert "LogBook 설명회" in text and "구조해석 자동화 협의체 3차" not in text
    text = _req(port, "/events", cookie="kim")[2].decode("utf-8")
    assert "일정 등록" not in text                                                        # 관리자가 아닌 회원에게는 없다
    text = _req(port, "/events", cookie="admin")[2].decode("utf-8")
    assert 'href="/events/new">' in text and ">일정 등록</a>" in text
    status, _, body = _req(port, f"/events/{up}")
    text = body.decode("utf-8")
    assert status == 200 and "본관 3층 회의실" in text and '<a href="http://hitess.hd.com/lbupdates"' in text
    assert "고치기" not in text and "자료 올리기" not in text
    assert _req(port, "/events/999")[0] == 404 and _req(port, "/events/abc")[0] == 404


def test_admin_only_writes(ev_server):
    port, store = ev_server
    status, headers, _ = _req(port, "/events/new")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/events/new"
    status, _, body = _req(port, "/events/new", cookie="kim")
    assert status == 403 and "관리자만" in body.decode("utf-8")
    status, _, _ = _multipart(port, "/events/new", EVENT, cookie="kim")
    assert status == 403 and store.list() == []
    status, _, _ = _multipart(port, "/events/new", EVENT, origin="http://hitess.hd.com:9095")   # 다른 포트에서 보낸 양식
    assert status == 403 and store.list() == []
    status, _, body = _multipart(port, "/events/new", EVENT, cookie=None)                  # 쿠키 없이: 본문을 읽기 전에 거절
    assert status == 403 and "관리자만" in body.decode("utf-8") and store.list() == []
    status, _, _ = _multipart(port, "/events/1/files", {}, [("a.pdf", PDF)], cookie="kim")
    assert status == 403


def test_admin_create_upload_view_and_remove(ev_server):
    port, store = ev_server
    status, _, body = _multipart(port, "/events/new", {**EVENT, "title": ""})
    assert status == 400 and "제목을 적어 주세요." in body.decode("utf-8") and "본관 3층 회의실" in body.decode("utf-8")   # 적은 값은 남긴다
    status, _, body = _multipart(port, "/events/new", EVENT, [("잠긴.pdf", b"\x01DRM" + PDF)])
    assert status == 400 and "DRM" in body.decode("utf-8") and store.list() == []          # 자료가 잘못되면 일정도 만들지 않는다
    status, _, body = _multipart(port, "/events/new", EVENT, [("a.pdf", PDF), ("빈.pdf", b"")])
    assert status == 400 and "빈.pdf&#x27; 은 빈 파일입니다." in body.decode("utf-8") and store.list() == []   # 빈 파일이 조용히 빠지지 않는다
    status, headers, _ = _multipart(port, "/events/new", EVENT, [("발표 자료.pdf", PDF), ("회의록.pptx", PPTX)])
    assert status == 302
    eid = int(headers["Location"].split("/")[2].split("?")[0])
    assert headers["Location"] == f"/events/{eid}?done=new"
    files = store.files(eid)
    assert [f["name"] for f in files] == ["발표 자료.pdf", "회의록.pptx"]
    status, _, _ = _multipart(port, f"/events/{eid}/files", {}, [("deck.html", HTML)])
    assert status == 302
    pdf_id, pptx_id, html_id = (f["id"] for f in store.files(eid))
    text = _req(port, f"/events/{eid}", cookie="admin")[2].decode("utf-8")
    assert "자료 올리기" in text and f"/events/{eid}/files/{pdf_id}/delete" in text and "고치기" in text
    # 누구나 받는다: PDF 는 바로 열고, PowerPoint 는 받기, HTML 은 sandbox
    status, headers, body = _req(port, f"/events/files/{pdf_id}")
    assert status == 200 and body == PDF and headers["Content-Type"] == "application/pdf"
    assert headers["Content-Disposition"].startswith("inline;") and "filename*=UTF-8''%EB%B0%9C%ED%91%9C%20" in headers["Content-Disposition"]
    status, headers, _ = _req(port, f"/events/files/{pdf_id}?download=1")
    assert headers["Content-Disposition"].startswith("attachment;") and headers["Content-Type"] == "application/octet-stream"
    status, headers, body = _req(port, f"/events/files/{pptx_id}")
    assert status == 200 and body == PPTX and headers["Content-Disposition"].startswith("attachment;")
    status, headers, body = _req(port, f"/events/files/{html_id}")
    assert body == HTML and "sandbox allow-scripts" in headers["Content-Security-Policy"] and headers["X-Content-Type-Options"] == "nosniff"
    assert "allow-downloads" not in headers["Content-Security-Policy"]
    status, headers, body = _req(port, f"/events/files/{html_id}?download=1")      # HTML 은 보기만: 받기 요청도 sandbox 보기로
    assert body == HTML and headers["Content-Disposition"].startswith("inline;") and "sandbox" in headers["Content-Security-Policy"]
    assert f"/events/files/{html_id}?download=1" not in text and f"/events/files/{pdf_id}?download=1" in text
    status, headers, body = _req(port, f"/events/files/{pdf_id}", headers={"Range": "bytes=0-3"})
    assert status == 206 and body == b"%PDF"
    # 고치기, 자료 빼기, 일정 지우기
    status, headers, _ = _multipart(port, f"/events/{eid}/edit", {**EVENT, "title": "협의체 3차(장소 바뀜)", "place": "별관"})
    assert status == 302 and store.get(eid)["title"] == "협의체 3차(장소 바뀜)" and store.get(eid)["edited_by"] == "A1"
    assert _post(port, f"/events/{eid}/files/{pptx_id}/delete")[0] == 302
    assert _req(port, f"/events/files/{pptx_id}")[0] == 404 and len(store.files(eid)) == 2
    assert _post(port, f"/events/{eid}/files/{pdf_id}/delete", cookie="kim")[0] == 403
    status, headers, _ = _post(port, f"/events/{eid}/delete")
    assert status == 302 and headers["Location"] == "/events?done=deleted"
    assert _req(port, f"/events/{eid}")[0] == 404 and _req(port, f"/events/files/{pdf_id}")[0] == 404   # 지운 일정의 자료도 닫힌다


def test_detail_page_hero_and_deck_card():
    """일정 하나: 머리 면의 발표 자료 카드, 소개와 같은 정리는 한 번만, 지난 일정의 빈 정리 안내(2026-12-10 재구성)."""
    ev = {"id": 7, "day": "2026-12-01", "end_day": "", "time": "14:00~17:00", "kind": "회의", "title": "교류회", "place": "대회의실",
          "audience": "", "summary": "자료 https://hitess.hd.com/x", "content": "자료 https://hitess.hd.com/x"}
    files = [{"id": 3, "ext": "html", "name": "deck.html", "size": 2048}, {"id": 4, "ext": "pptx", "name": "원본.pptx", "size": 4096}]
    text = events_mod.detail_page(ev, files, None, on="2026-12-10").decode("utf-8")
    assert 'class="evd-deck"' in text and 'href="/events/files/3" target="_blank"' in text
    assert "/events/files/3?download=1" not in text                                     # HTML 은 보기만(다운로드 단추 없음)
    assert "그 밖의 자료" in text and text.count('href="/events/files/3"') == 2         # 카드의 화면과 [보기]뿐, 아래 목록에서는 뺀다
    assert "/events/files/4?download=1" in text
    assert "아직 정리한 내용이 없습니다" not in text and "내용 정리" not in text        # 소개와 같은 정리: 두 번 보이지 않지만 '없음'도 아니다
    assert 'href="https://hitess.hd.com/x"' in text                                      # 소개 속 주소도 링크
    ev["content"] = ""
    assert "아직 정리한 내용이 없습니다" in events_mod.detail_page(ev, files, None, on="2026-12-10").decode("utf-8")
    assert "아직 정리한 내용이 없습니다" not in events_mod.detail_page(ev, files, None, on="2026-11-30").decode("utf-8")   # 다가오는 일정
    admin = events_mod.detail_page(ev, files, {"name": "가", "is_admin": True}, on="2026-12-10").decode("utf-8")
    assert "/events/7/files/3/delete" in admin and "자료 올리기" in admin                     # 관리자는 카드 자료도 목록에서 뺄 수 있다


def test_big_files_are_sent_in_ranges(ev_server, monkeypatch):
    """누구나 받는 자료(100MB 까지)는 통째로 읽지 않는다: STREAM_MIN 보다 크면 구간만 읽어 보낸다(Codex 검토 2026-12-10)."""
    port, store = ev_server
    status, headers, _ = _multipart(port, "/events/new", EVENT, [("발표 자료.pdf", PDF), ("deck.html", HTML)])
    eid = int(headers["Location"].split("/")[2].split("?")[0])
    pdf_id, html_id = (f["id"] for f in store.files(eid))
    monkeypatch.setattr(portal, "STREAM_MIN", 100)                   # 시험 PDF(약 2KB)가 '큰 파일'이 되게
    from pathlib import Path
    read = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: read.append(self.suffix) or real(self))
    status, headers, body = _req(port, f"/events/files/{pdf_id}")
    assert status == 200 and body == PDF and headers["Content-Type"] == "application/pdf"
    assert headers["Content-Disposition"].startswith("inline;") and headers["Cache-Control"] == "no-cache"
    status, headers, body = _req(port, f"/events/files/{pdf_id}", headers={"Range": "bytes=0-3"})
    assert status == 206 and body == b"%PDF" and headers["Content-Range"] == f"bytes 0-3/{len(PDF)}"
    status, headers, _ = _req(port, f"/events/files/{pdf_id}?download=1")
    assert headers["Content-Disposition"].startswith("attachment;") and headers["Content-Type"] == "application/octet-stream"
    _, headers, _ = _req(port, f"/events/files/{html_id}")             # 작은 파일은 예전처럼 통째로 읽고, sandbox 머리는 그대로
    assert "sandbox allow-scripts" in headers["Content-Security-Policy"]
    assert ".pdf" not in read and ".html" in read


def test_upload_without_file_and_too_big(ev_server, monkeypatch):
    port, store = ev_server
    eid = store.create(events_mod.validate(EVENT)[0], "A1")
    status, _, body = _multipart(port, f"/events/{eid}/files", {})
    assert status == 400 and "올릴 파일을 골라 주세요." in body.decode("utf-8")
    monkeypatch.setattr(events_mod, "BODY_MAX", 1000)
    status, _, body = _multipart(port, f"/events/{eid}/files", {}, [("a.pdf", PDF)])
    assert status == 413 and "너무 큽니다" in body.decode("utf-8")


def test_create_rolls_back_when_file_write_fails(tmp_path, monkeypatch):
    store = events_mod.Events(tmp_path / "events.sqlite3")
    values = events_mod.validate(EVENT)[0]
    store.create(values, "A1")                                                           # DB 를 먼저 만들어 둔다
    real = type(tmp_path).write_bytes
    calls = []

    def flaky(self, data):
        calls.append(self)
        if len(calls) == 2:
            raise OSError("디스크 꽉 참")
        return real(self, data)

    monkeypatch.setattr(type(tmp_path), "write_bytes", flaky)
    with pytest.raises(OSError):
        store.create(values, "A1", [("a.pdf", PDF), ("b.pdf", PDF)])
    assert len(store.list()) == 1                                                        # 일정만 남지 않는다
    assert not calls[0].exists()                                                         # 먼저 쓴 파일도 지웠다


def test_login_returns_to_event_admin_pages():
    from app.routers import portal_auth

    assert portal_auth.NEXT_EVENTS.fullmatch("/events/new") and portal_auth.NEXT_EVENTS.fullmatch("/events/12/edit")
    assert not portal_auth.NEXT_EVENTS.fullmatch("/events//evil.example") and not portal_auth.NEXT_EVENTS.fullmatch("/events/1")


def test_menu_and_stats_know_events():
    assert "events" in portal.RESERVED
    assert ("events", "일정", "목록을 연 횟수") in dict(portal.STATS_DOORS)["소통"]
    nav = portal.views.site_nav(None, "/events")
    assert 'href="/#events" data-sec="events" aria-current="page"' in nav
