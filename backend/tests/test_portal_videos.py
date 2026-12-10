"""Hi-TESS 영상(계획 87, 2026-12-10) — 연구실 전용 /lab/videos: 소속 확인, 목록과 재생 칸, 구간 전송, 폴더 밖 파일 막기."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from app.portal import server as portal
from app.portal import videos as videos_mod


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
PEOPLE = {
    "lab-member": {"employee_id": "A2", "name": "연구원", "department": "구조시스템연구실", "level": 2, "is_admin": False},
    "outsider": {"employee_id": "A3", "name": "외부", "department": "설계부", "level": 3, "is_admin": True},
}


def _mp4(seconds: int, pad: int = 0) -> bytes:
    """moov/mvhd 만 든 작은 MP4(재생 시간 읽기용)."""
    mvhd_body = bytes(4) + (0).to_bytes(4, "big") * 2 + (1000).to_bytes(4, "big") + (seconds * 1000).to_bytes(4, "big")
    mvhd = (8 + len(mvhd_body)).to_bytes(4, "big") + b"mvhd" + mvhd_body
    moov = (8 + len(mvhd)).to_bytes(4, "big") + b"moov" + mvhd
    ftyp = (16).to_bytes(4, "big") + b"ftypisom" + bytes(4)
    return ftyp + moov + b"\x00" * pad


@pytest.fixture
def vid_server(tmp_path, monkeypatch):
    folder = tmp_path / "Videos"
    folder.mkdir()
    (folder / "HiTESS_Truss.mp4").write_bytes(_mp4(75, 5000))
    (folder / "intro.mp4").write_bytes(_mp4(3725))
    (folder / "notes.txt").write_text("영상 아님", encoding="utf-8")
    (folder / "previews").mkdir()
    (folder / "previews" / "clip.mp4").write_bytes(_mp4(3))
    (folder / "videos.json").write_text(json.dumps([
        {"file": "intro.mp4", "category": "HiTESS 소개", "title": "엔지니어링 혁신", "subtitle": "처음이라면 이것부터"},
        {"file": "없는파일.mp4", "title": "빠져야 함"},
    ], ensure_ascii=False), encoding="utf-8")
    cfg = tmp_path / "portal.json"
    cfg.write_text(json.dumps({"lab": {
        "departments": ["구조시스템연구실"], "whoami_url": "http://lb.test/api/portal/whoami",
        "login": {"port": 9095, "path": "portal/login"}, "videos_dir": str(folder)}}), encoding="utf-8")
    page = tmp_path / "page.html"
    page.write_text("<p>hi</p>", encoding="utf-8")
    monkeypatch.setattr(portal, "fetch_identity", lambda url, token, timeout=3.0:
                        ("ok", PEOPLE[token]) if token in PEOPLE else ("invalid", None))
    stats = portal.Stats(tmp_path / "s.json", today=lambda: "2026-12-10")
    srv = portal.make_server(0, "127.0.0.1", portal.Config(cfg), page, tmp_path, tmp_path, stats=stats)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield srv.server_address[1], folder, cfg, stats
    finally:
        srv.shutdown()
        srv.server_close()


def _get(port, path, cookie=None, headers=None, method="GET"):
    h = {"Host": "hitess.hd.com", **(headers or {})}
    if cookie:
        h["Cookie"] = f"hitess_portal={cookie}"
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=h, method=method)
    try:
        resp = _opener.open(req, timeout=5)
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()
    return resp.status, dict(resp.headers), resp.read()


def test_list_order_ids_and_durations(tmp_path):
    folder = tmp_path / "v"
    folder.mkdir()
    (folder / "b.mp4").write_bytes(_mp4(61))
    (folder / "HiTESS-a_b.mp4").write_bytes(b"HHIDRMC" + bytes(100))           # DRM 에 감싸인 파일: 시간만 비고 목록에는 남는다
    (folder / "videos.json").write_text(json.dumps([{"file": "b.mp4", "title": "둘째"}]), encoding="utf-8")
    items = videos_mod.load(folder)
    assert [i["title"] for i in items] == ["둘째", "a b"]                       # videos.json 이 먼저, 나머지는 파일 이름(HiTESS- 머리 뺌)
    assert items[0]["id"] == videos_mod.video_id("b.mp4") and len(items[0]["id"]) == 12   # WorkBench 와 같은 id
    assert items[0]["seconds"] == 61.0 and items[1]["seconds"] is None
    assert videos_mod.load(tmp_path / "없음") is None and videos_mod.load(None) is None
    assert videos_mod.clock(75) == "1:15" and videos_mod.clock(3725) == "1:02:05" and videos_mod.clock(None) == ""
    assert videos_mod.summary(items) == "2편" and videos_mod.summary(None) == "아직 서버에 없음"


def test_byte_range():
    assert videos_mod.byte_range(None, 100) == (0, 99, False)
    assert videos_mod.byte_range("bytes=10-", 100) == (10, 99, True)
    assert videos_mod.byte_range("bytes=10-2000", 100) == (10, 99, True)
    assert videos_mod.byte_range("bytes=-5", 100) == (95, 99, True)
    assert videos_mod.byte_range("bytes=100-", 100) is None and videos_mod.byte_range("bytes=9-3", 100) is None
    assert videos_mod.byte_range("bytes=" + "9" * 16 + "-", 100) == (0, 99, False)   # 아주 긴 숫자는 무시


def test_videos_only_for_lab_members(vid_server):
    port, folder, _, _ = vid_server
    vid = videos_mod.video_id("intro.mp4")
    status, headers, _ = _get(port, "/lab/videos")
    assert status == 302 and headers["Location"] == "http://hitess.hd.com:9095/portal/login?next=/lab/videos"
    status, headers, _ = _get(port, f"/lab/videos/file/{vid}")                 # 파일 주소도 확인하러 보내고, 돌아올 곳은 영상 화면
    assert status == 302 and headers["Location"].endswith("next=/lab/videos")
    assert _get(port, "/lab/videos", "outsider")[0] == 403
    assert _get(port, f"/lab/videos/file/{vid}", "outsider")[0] == 403


def test_videos_page_and_lab_row(vid_server):
    port, _, _, stats = vid_server
    status, _, body = _get(port, "/lab", "lab-member")
    text = body.decode("utf-8")
    assert status == 200 and '<a class="l-row" href="/lab/videos">' in text and "2편" in text
    status, headers, body = _get(port, "/lab/videos", "lab-member")
    text = body.decode("utf-8")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    assert text.index("엔지니어링 혁신") < text.index("Truss") and "빠져야 함" not in text and text.count('class="v-item"') == 2   # 하위 폴더(previews)는 목록 밖
    assert "HiTESS 소개" in text and "기타 영상" in text and "1:15" in text
    intro, truss = videos_mod.video_id("intro.mp4"), videos_mod.video_id("HiTESS_Truss.mp4")
    assert f'src="/lab/videos/file/{intro}"' in text and " autoplay" not in text   # 처음 열면 첫 영상, 자동 재생 안 함
    assert 'controlslist="nodownload nofullscreen"' in text and "연구원 A2" in text  # 내려받기 단추 숨김, 이름과 사번 표시
    assert '<a class="sn-a sn-key on" href="/lab">' in text
    _, _, body = _get(port, f"/lab/videos?v={truss}", "lab-member")
    text = body.decode("utf-8")
    assert f'src="/lab/videos/file/{truss}"' in text and " autoplay" in text
    assert f'href="/lab/videos?v={truss}" aria-current="true"' in text
    _, _, body = _get(port, "/lab/videos?v=%3Cscript%3E", "lab-member")         # 모르는 id 는 첫 영상
    assert f'src="/lab/videos/file/{intro}"'.encode() in body and body.count(b"<script") == 1 and b"aria-current" in body
    assert stats.recent(1)[0][1]["go"]["videos"] == 3


def test_video_stream_with_range(vid_server):
    port, folder, _, _ = vid_server
    data = (folder / "HiTESS_Truss.mp4").read_bytes()
    url = f"/lab/videos/file/{videos_mod.video_id('HiTESS_Truss.mp4')}"
    status, headers, body = _get(port, url, "lab-member")
    assert status == 200 and body == data and headers["Content-Type"] == "video/mp4" and headers["Accept-Ranges"] == "bytes"
    assert headers["Cache-Control"] == "no-store"
    status, headers, body = _get(port, url, "lab-member", {"Range": "bytes=100-199"})
    assert status == 206 and body == data[100:200] and headers["Content-Range"] == f"bytes 100-199/{len(data)}"
    status, headers, _ = _get(port, url, "lab-member", {"Range": f"bytes={len(data)}-"})
    assert status == 416 and headers["Content-Range"] == f"bytes */{len(data)}"
    status, headers, body = _get(port, url, "lab-member", method="HEAD")
    assert status == 200 and headers["Content-Length"] == str(len(data)) and body == b""


def test_only_listed_files_are_served(vid_server):
    port, folder, _, _ = vid_server
    for name in ("notes.txt", "previews/clip.mp4", "videos.json"):           # 폴더의 다른 파일, 하위 폴더는 id 가 있어도 못 받는다
        assert _get(port, f"/lab/videos/file/{videos_mod.video_id(name)}", "lab-member")[0] == 404
    assert _get(port, "/lab/videos/file/..%2Fportal.json", "lab-member")[0] == 404
    assert _get(port, "/lab/videos/file/ABCDEF123456", "lab-member")[0] == 404


def test_missing_folder_shows_notice(vid_server):
    port, _, cfg, _ = vid_server
    data = json.loads(cfg.read_text(encoding="utf-8"))
    data["lab"]["videos_dir"] = str(cfg.parent / "없는 폴더")
    cfg.write_text(json.dumps(data), encoding="utf-8")
    status, _, body = _get(port, "/lab/videos", "lab-member")
    assert status == 200 and "영상 폴더를 아직 읽을 수 없습니다" in body.decode("utf-8")
    assert "아직 서버에 없음" in _get(port, "/lab", "lab-member")[2].decode("utf-8")
    assert _get(port, f"/lab/videos/file/{videos_mod.video_id('intro.mp4')}", "lab-member")[0] == 404
