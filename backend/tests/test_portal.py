"""Hi-TESS 안내 페이지(app/portal, 2026-11-30) — 80번의 메인 페이지와 /logbook, /download 넘기기."""
import json
import threading
import urllib.error
import urllib.request

import pytest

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
        "redirects": {"logbook": {"port": 9095}, "download": {"port": 9091, "path": "download"},
                      "other": {"url": "http://10.1.2.3:8080/app/"}, "Bad Name": {"port": 1}, "assets": {"port": 2}},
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
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, assets)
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
    assert _get(running, "/download", host="hitess.hd.com")[1]["Location"] == "http://hitess.hd.com:9091/download"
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
    assert page.render(cfg) == "[최신 버전 <code>v1.7.29</code>]".encode("utf-8")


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
    assert cfg.redirects["download"]["port"] == 9091 and cfg.redirects["download"]["path"] == "download"
    html = portal.PAGE_FILE.read_text(encoding="utf-8")
    assert 'href="/download"' in html and 'href="/logbook"' in html
    assert "·" not in html and "—" not in html            # 가운뎃점과 em dash 금지(전역 규칙)
