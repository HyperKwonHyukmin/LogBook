"""계획 88 — 업데이트 안내 직접 쓰기(hitess.hd.com/notes): WorkBench 관리자만 쓰고, 글은 git 밖, 안내 페이지가 git 글과 합쳐 보인다."""
import json
import re
import threading
import urllib.error
import urllib.request

import pytest

from app.portal import lb_updates
from app.portal import manual_notes as mn
from app.portal import server as portal
from app.routers import update_notes


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 8 + b"\0\0\x03\x20" + b"\0" * 40
PEOPLE = {
    "wbadmin": {"state": "member", "employee_id": "A1", "name": "관리자", "department": "선체설계부", "level": 1,
                "is_admin": False, "wb_admin": True},
    "lv3": {"state": "member", "employee_id": "A2", "name": "로그북", "department": "구조시스템연구실", "level": 3,
            "is_admin": True, "wb_admin": False},
}
BASE = {"title": "새 보기 안내", "date": "2026-12-10", "kind": "개선", "summary": "한 줄 요약"}


@pytest.fixture
def notes_server(tmp_path, monkeypatch):
    wb_web = tmp_path / "UpdateWeb"
    wb_web.mkdir()
    (wb_web / "updates.json").write_text(json.dumps({"tagList": ["보고서", "편집"], "entries": [
        {"id": "2026-12-10-n1", "date": "2026-12-10", "app": "Mooring Fitting Assessment", "title": "git 안내"}]},
        ensure_ascii=False), encoding="utf-8")
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"workbench_notes_dir": str(wb_web / "manual"),
                               "lab": {"departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/whoami",
                                       "login": {"port": 9095, "path": "portal/login"}}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<nav>{{SITE_NAV}}</nav>{{NOTES_WRITE}}<div>{{LB_UPDATES}}</div>", encoding="utf-8")
    lb_dir = tmp_path / "notes"
    monkeypatch.setattr(portal, "fetch_identity", lambda url, token, timeout=3.0:
                        ("ok", PEOPLE[token]) if token in PEOPLE else ("invalid", None))
    monkeypatch.setattr(lb_updates, "MANUAL_DIR", lb_dir)
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path,
                             stats=portal.Stats(tmp_path / "s.json", today=lambda: "2026-12-10"), notes_dir=lb_dir)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], lb_dir, wb_web / "manual"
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


def _form(port, path, fields, files=(), cookie="wbadmin"):
    boundary = "----hitess-notes"
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8") for k, v in fields.items()]
    for field, name, blob in files:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n'.encode("utf-8") + blob + b"\r\n")
    payload = b"".join(parts) + f"--{boundary}--\r\n".encode()
    return _req(port, path, cookie=cookie, data=payload, method="POST",
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})


def test_build_checks_and_shapes():
    with pytest.raises(mn.NoteError, match="제목"):
        mn.build("lb", {**BASE, "title": " "}, {}, None)
    with pytest.raises(mn.NoteError, match="날짜"):
        mn.build("lb", {**BASE, "date": "2026-02-30"}, {}, None)
    with pytest.raises(mn.NoteError, match="종류"):
        mn.build("lb", {**BASE, "kind": "잡담"}, {}, None)
    with pytest.raises(mn.NoteError, match="App"):
        mn.build("wb", BASE, {}, None)
    with pytest.raises(mn.NoteError, match="PNG"):
        mn.build("lb", BASE, {"s1_img1": ("a.png", b"<svg/>")}, None)
    item = mn.build("wb", {**BASE, "app": "Studio", "tag_1": "1", "s1_heading": "어디서 여나", "s1_body": "첫\n\n둘",
                           "s1_steps": "하나\n\n둘", "s3_points": "점", "s1_src1": "img/n-x.png"}, {}, None, ["보고서", "편집"])
    assert item["tags"] == ["편집"] and "kind" not in item
    # 비운 구획은 버리고 번호를 다시 매긴다. 고치는 안내에 없던 그림 이름(s1_src1)은 받지 않는다
    assert item["sections"] == [{"id": "s1", "heading": "어디서 여나", "body": ["첫", "둘"], "steps": ["하나", "둘"]},
                                {"id": "s2", "points": ["점"]}]


def test_only_workbench_admin_writes(notes_server):
    port, _, _ = notes_server
    assert _req(port, "/notes")[0] == 302                                  # 누군지 모르면 확인하러
    status, _, body = _req(port, "/notes", cookie="lv3")
    assert status == 403 and "WorkBench 관리자만" in body.decode("utf-8")  # LogBook LV3 만으로는 못 쓴다
    status, _, body = _form(port, "/notes/new/lb", BASE, cookie="lv3")
    assert status == 403
    status, _, body = _req(port, "/notes", cookie="wbadmin")
    text = body.decode("utf-8")
    assert status == 200 and "WorkBench 안내" in text and "LogBook 안내" in text and "/notes/new/wb" in text


def test_logbook_note_write_view_edit_delete(notes_server):
    port, lb_dir, _ = notes_server
    status, headers, _ = _form(port, "/notes/new/lb", {**BASE, "s1_heading": "어디서 여나", "s1_steps": "메뉴를 엽니다",
                                                       "s1_cap1": "첫 화면"}, [("s1_img1", "a.png", PNG)])
    assert status == 302 and headers["Location"] == "/notes?done=new"
    saved = json.loads((lb_dir / "entries.json").read_text(encoding="utf-8"))["items"][0]
    name = saved["sections"][0]["images"][0]["src"]
    assert re.fullmatch(r"2026-12-10-n[0-9a-f]{6}", saved["id"]) and name.startswith("n-") and "A1" not in json.dumps(saved)   # 공개 파일에 사번 없음
    assert "A1" in (lb_dir / "log.jsonl").read_text(encoding="utf-8")
    # 공개 페이지: 로그인 없이 보이고 그림은 /lbupdates/img/ 로
    status, _, body = _req(port, f"/lbupdates/{saved['id']}")
    text = body.decode("utf-8")
    assert status == 200 and "새 보기 안내" in text and f"/lbupdates/img/{name}" in text and "/notes/lb/" not in text
    assert 'width="' not in text.split(name)[1][:80]                     # 직접 쓴 그림은 절반으로 줄이지 않는다
    assert _req(port, f"/lbupdates/img/{name}")[2] == PNG
    # 관리자에게는 고치기 링크
    assert f"/notes/lb/{saved['id']}/edit" in _req(port, f"/lbupdates/{saved['id']}", cookie="wbadmin")[2].decode("utf-8")
    # 메인 페이지 목록과 LogBook 앱의 안 읽은 안내 숫자에도 들어간다
    assert any(n["id"] == saved["id"] for n in portal.load_lb_notes(manual=lb_dir, path=lb_updates.DATA))
    # 고치기: 그림 빼기
    status, _, body = _req(port, f"/notes/lb/{saved['id']}/edit", cookie="wbadmin")
    assert status == 200 and f"/notes/img/lb/{name}" in body.decode("utf-8")
    edit_fields = {**BASE, "title": "고친 제목", "s1_heading": "어디서 여나", "s1_src1": name, "s1_del1": "1"}
    status, _, body = _form(port, f"/notes/lb/{saved['id']}/edit", edit_fields)   # 판(rev) 없이 보내면 거절
    assert status == 400 and "다른 사람이 먼저 고쳤습니다" in body.decode("utf-8")
    status, _, _ = _form(port, f"/notes/lb/{saved['id']}/edit", {**edit_fields, "rev": mn.rev(saved)})
    assert status == 302
    again = json.loads((lb_dir / "entries.json").read_text(encoding="utf-8"))["items"][0]
    assert again["id"] == saved["id"] and again["title"] == "고친 제목" and "images" not in again["sections"][0]
    assert not (lb_dir / "img" / name).exists()
    # git 안내는 고치기 화면이 없다
    git_id = lb_updates.load_notes(manual=None)[0]["id"]
    assert _req(port, f"/notes/lb/{git_id}/edit", cookie="wbadmin")[0] == 404
    # 지우기
    assert _form(port, f"/notes/lb/{saved['id']}/delete", {"rev": mn.rev(saved)})[0] == 409   # 고치기 전 판으로는 못 지운다
    status, headers, _ = _form(port, f"/notes/lb/{saved['id']}/delete", {"rev": mn.rev(again)})
    assert status == 302 and headers["Location"] == "/notes?done=delete"
    assert json.loads((lb_dir / "entries.json").read_text(encoding="utf-8"))["items"] == []


def test_error_keeps_values(notes_server):
    port, lb_dir, _ = notes_server
    status, _, body = _form(port, "/notes/new/lb", {**BASE, "title": "", "summary": "남는 요약"}, [("s1_img1", "a.png", PNG)])
    text = body.decode("utf-8")
    assert status == 400 and "제목을 적어 주세요" in text and "남는 요약" in text and "다시 골라" in text
    assert not (lb_dir / "entries.json").exists() and not (lb_dir / "img").exists()


def test_workbench_note_goes_to_workbench_folder(notes_server):
    port, _, wb_dir = notes_server
    status, _, body = _req(port, "/notes/new/wb", cookie="wbadmin")
    text = body.decode("utf-8")
    assert status == 200 and "Mooring Fitting Assessment" in text and "편집" in text   # App 이름과 태그는 WorkBench git 안내에서
    status, _, _ = _form(port, "/notes/new/wb", {**BASE, "app": "Studio", "version": "0.1", "tag_0": "1"},
                         [("s1_img1", "a.png", PNG)])
    assert status == 302
    item = json.loads((wb_dir / "entries.json").read_text(encoding="utf-8"))["items"][0]
    assert item["id"] != "2026-12-10-n1" and item["id"].startswith("2026-12-10-n")
    assert item["app"] == "Studio" and item["tags"] == ["보고서"] and item["sections"][0]["id"] == "s1"
    src = item["sections"][0]["images"][0]["src"]
    assert src.startswith("img/n-") and (wb_dir / src).is_file()          # WorkBench 페이지가 img/<이름> 으로 찾는다


def test_workbench_folder_missing(tmp_path, monkeypatch):
    port_cfg = tmp_path / "portal.json"
    port_cfg.write_text(json.dumps({"workbench_notes_dir": str(tmp_path / "없음" / "manual")}), encoding="utf-8")
    cfg = portal.Config(port_cfg).get()
    assert "찾지 못했습니다" in mn.writable("wb", cfg.wb_notes_dir)
    assert "workbench_notes_dir" in mn.writable("wb", None)
    assert not (tmp_path / "없음").exists()                               # 잘못 적은 경로에 폴더를 만들지 않는다


def test_git_note_wins_and_bad_file_is_not_overwritten(tmp_path):
    lb_dir = tmp_path / "notes"
    lb_dir.mkdir()
    git_first = lb_updates.load_notes(manual=None)[0]
    (lb_dir / "entries.json").write_text(json.dumps({"items": [{**git_first, "title": "가짜"},
                                                               {"id": "2026-12-11-n1", "date": "2026-12-11", "title": "손글"}]},
                                                    ensure_ascii=False), encoding="utf-8")
    merged = lb_updates.load_notes(lb_updates.DATA, manual=lb_dir)
    assert merged[0]["id"] == "2026-12-11-n1" and merged[0]["_manual"] is True
    assert next(n for n in merged if n["id"] == git_first["id"])["title"] == git_first["title"]
    for bad in ("{깨짐", '{"items": {"a": 1}}'):                         # 문법이 틀려도, 모양만 틀려도 덮어쓰지 않는다
        (lb_dir / "entries.json").write_text(bad, encoding="utf-8")
        with pytest.raises(mn.NoteError):
            mn.save("lb", lb_dir, mn.build("lb", BASE, {}, None), set())
        assert (lb_dir / "entries.json").read_text(encoding="utf-8") == bad
    with pytest.raises(mn.NoteError, match="500자"):
        mn.build("lb", {**BASE, "s1_steps": "가" * 501}, {}, None)
    page = mn.form_page("lb", PEOPLE["wbadmin"], "", {**BASE, "s1_src1": "n-x.png", "s1_del1": "1"}, "오류", note_id="x").decode("utf-8")
    assert 'name="s1_del1" value="1" checked' in page                     # 오류 화면에서도 '그림 빼기'가 유지된다


def test_app_list_api_includes_manual(tmp_path, monkeypatch):
    lb_dir = tmp_path / "notes"
    lb_dir.mkdir()
    (lb_dir / "entries.json").write_text(json.dumps({"items": [{"id": "2099-01-01-n1", "date": "2099-01-01", "title": "손글"}]},
                                                    ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(mn, "NOTES_DIR", lb_dir)
    assert update_notes.load_notes()[0]["id"] == "2099-01-01-n1"


def test_write_entry_on_public_pages(notes_server):
    """메인 페이지 업데이트 안내 구역과 LogBook 안내 페이지에 작성 입구(2026-12-10 사용자 신고 '새로 작성이 없다')."""
    port, _, _ = notes_server
    assert mn.write_link({"wb_admin": True}) and "관리자 안내 쓰기" in mn.write_link(None)
    assert mn.write_link({"wb_admin": False, "is_admin": True}) == ""      # 관리자가 아닌 것이 확인되면 숨긴다
    assert 'href="/notes">관리자 안내 쓰기' in _req(port, "/lbupdates")[2].decode("utf-8")
    assert 'href="/notes">업데이트 안내 쓰기' in _req(port, "/lbupdates", cookie="wbadmin")[2].decode("utf-8")
    assert "/notes" not in _req(port, "/lbupdates", cookie="lv3")[2].decode("utf-8").split("<main")[1]
    assert "{{NOTES_WRITE}}" in portal.PAGE_FILE.read_text(encoding="utf-8")
    home = _req(port, "/")[2].decode("utf-8")
    assert 'class="notes-w"><a href="/notes">관리자 안내 쓰기' in home and "{{NOTES_WRITE}}" not in home
    assert 'href="/notes">업데이트 안내 쓰기' in _req(port, "/", cookie="wbadmin")[2].decode("utf-8")
    assert "notes-w" not in _req(port, "/", cookie="lv3")[2].decode("utf-8")


def test_admin_menu_and_reserved():
    from app.portal import views

    assert "notes" in portal.RESERVED
    assert ("/notes", "업데이트 안내 쓰기", "WorkBench 와 LogBook 안내를 직접 씀") in views.admin_items({"wb_admin": True})
    assert all(href != "/notes" for href, _, _ in views.admin_items({"is_admin": True, "wb_admin": False}))


def test_concurrent_edit_rejected_and_ids_not_reused(tmp_path):
    lb_dir = tmp_path / "notes"
    first = mn.save("lb", lb_dir, mn.build("lb", BASE, {"s1_img1": ("a.png", PNG)}, None), set())
    src = first["sections"][0]["images"][0]["src"]
    opened = mn.to_form(first)                                            # 두 사람이 같은 판을 연다
    a = mn.build("lb", {**opened, "s1_del1": "1"}, {}, first)
    mn.save("lb", lb_dir, a, set(), opened["rev"])                       # A 가 그림을 빼고 먼저 저장
    b = mn.build("lb", {**opened, "title": "B 제목"}, {}, first)
    with pytest.raises(mn.NoteError, match="먼저 고쳤습니다"):
        mn.save("lb", lb_dir, b, set(), opened["rev"])                   # B 는 옛 판이라 거절(그림을 되살리거나 지우지 않음)
    assert not (lb_dir / "img" / src).exists() and mn.get(lb_dir, first["id"])["title"] == BASE["title"]
    mn.delete(lb_dir, first["id"])
    again = mn.save("lb", lb_dir, mn.build("lb", BASE, {}, None), set())
    assert again["id"] != first["id"]                                     # 지운 안내의 주소를 새 글이 받지 않는다


def test_same_day_manual_note_comes_before_git(tmp_path):
    git = [{"id": "2026-12-10-git", "date": "2026-12-10", "title": "git"}, {"id": "2026-12-01-old", "date": "2026-12-01", "title": "옛"}]
    manual = [{"id": "2026-12-10-nabc123", "date": "2026-12-10", "title": "손글"}, {"id": "2026-12-01-old", "date": "2026-12-01", "title": "가짜"}]
    merged = sorted(mn.merge(git, manual), key=lambda x: x["date"], reverse=True)
    assert [m["title"] for m in merged] == ["손글", "git", "옛"]          # 앱이 읽은 id(git) 앞의 손글을 새 글로 센다
