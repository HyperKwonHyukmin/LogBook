"""Hi-TESS 영상(계획 87, 2026-12-10): 연구실 전용 /lab/videos.

원본은 145 WorkBench 백엔드의 `Videos/` 폴더(MP4 + videos.json)를 그대로 읽는다(portal.json lab.videos_dir).
영상을 넣는 곳을 WorkBench 한 곳으로 두려고 복사본을 만들지 않는다. 목록 규칙과 영상 id 는
WorkBench `app/routers/videos.py` 와 같다(videos.json 순서가 먼저, 나머지는 파일 이름 순, id = 파일 이름 sha1 앞 12자리).

보호: WorkBench 는 Electron 전용 창이 캡처와 내려받기를 막지만 브라우저는 못 막는다. 여기서는 내려받기 단추를 숨기고
보는 사람 이름과 사번을 영상 위에 겹쳐 보이는 데까지만 한다(연구실 전원만 열리는 곳이라 이 수준으로 정함, 사용자 결정).
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path

from . import views
from .views import esc

MANIFEST = "videos.json"
VIDEO_ID = re.compile(r"[0-9a-f]{12}")
CHUNK = 1024 * 1024
_FILE_PREFIX = re.compile(r"^HiTESS[\s_-]+", re.IGNORECASE)
_durations: dict[tuple[str, int, int], float | None] = {}


def video_id(name: str) -> str:
    return hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]


def _title(name: str) -> str:
    stem = _FILE_PREFIX.sub("", Path(name).stem).replace("_", " ").strip()
    return stem or Path(name).stem


def _boxes(f, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        head = f.read(8)
        if len(head) < 8:
            return
        size, kind = struct.unpack(">I4s", head)
        header = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            return
        yield kind, pos + header, pos + size
        pos += size


def duration(path: Path) -> float | None:
    """MP4 의 moov/mvhd 에서 재생 시간(초). 못 읽으면 None(DRM 에 감싸인 파일 등). WorkBench _mp4_duration 과 같은 방법."""
    try:
        st = path.stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
        if key in _durations:
            return _durations[key]
        found = None
        with path.open("rb") as f:
            for kind, body, end in _boxes(f, 0, st.st_size):
                if kind != b"moov":
                    continue
                for sub, sbody, _ in _boxes(f, body, end):
                    if sub != b"mvhd":
                        continue
                    f.seek(sbody)
                    version = f.read(1)[0]
                    f.read(3)
                    if version == 1:
                        _, _, scale, length = struct.unpack(">QQIQ", f.read(28))
                    else:
                        _, _, scale, length = struct.unpack(">IIII", f.read(16))
                    if scale:
                        found = round(length / scale, 1)
                    break
                break
        _durations[key] = found
        return found
    except (OSError, struct.error, IndexError):
        return None


def load(folder: Path | None) -> list[dict] | None:
    """영상 목록. 폴더가 없거나 못 읽으면 None(화면이 '아직 서버에 없음'으로 알린다)."""
    if folder is None:
        return None
    try:
        files = sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".mp4")
    except OSError:
        return None
    try:
        raw = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = []
    manifest = [m for m in raw if isinstance(m, dict) and isinstance(m.get("file"), str)] if isinstance(raw, list) else []
    present, seen, items = set(files), set(), []
    for m in manifest:
        name = m["file"]
        if name in present and name not in seen:
            seen.add(name)
            items.append({"file": name, "title": str(m.get("title") or _title(name)),
                          "subtitle": str(m.get("subtitle") or ""), "category": str(m.get("category") or "")})
    items += [{"file": n, "title": _title(n), "subtitle": "", "category": ""} for n in files if n not in seen]
    for it in items:
        it["id"] = video_id(it["file"])
        it["seconds"] = duration(folder / it["file"])
    return items


def find(folder: Path | None, vid: str) -> Path | None:
    """id 로 영상 파일을 찾는다. 목록에 있는 파일만(주소로 다른 파일을 꺼내지 못하게)."""
    if folder is None or not VIDEO_ID.fullmatch(vid):
        return None
    try:
        names = [p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".mp4"]
    except OSError:
        return None
    return next((folder / n for n in names if video_id(n) == vid), None)


def byte_range(header: str | None, size: int) -> tuple[int, int, bool] | None:
    """Range 머리 → (시작, 끝, 구간 응답인지). 맞출 수 없는 구간이면 None(416). 규칙은 server._send_media 와 같다."""
    start, end = 0, size - 1
    m = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", (header or "").strip())
    if not m or not (m.group(1) or m.group(2)):
        return start, end, False
    if m.group(1):
        start = int(m.group(1))
        end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    else:                                        # bytes=-N = 끝의 N 바이트
        start = max(0, size - int(m.group(2)))
    if start >= size or start > end:
        return None
    return start, end, True


def clock(seconds: float | None) -> str:
    if not seconds:
        return ""
    s = int(round(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def summary(items: list[dict] | None) -> str:
    """연구실 첫 화면 행의 상태 칸."""
    if items is None:
        return "아직 서버에 없음"
    return f"{len(items)}편"


STYLE = """<style>
main.vids{max-width:none;padding:0}
.vids .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.v-hero{padding:22px 0 26px;background:var(--navy-900);color:var(--on-navy)}
.v-hero a{color:var(--on-navy-muted);font-size:13.5px;text-decoration:none}
.v-hero a:hover{color:var(--on-navy);text-decoration:underline}
.v-hero h1{margin-top:6px;font-size:26px;line-height:1.25;letter-spacing:-.02em}
.v-hero p{margin-top:4px;color:var(--on-navy-muted);font-size:14px}
.v-body{padding:28px 0 64px}
.v-stage{position:relative;aspect-ratio:16/9;border-radius:10px;overflow:hidden;background:#000}
.v-stage video{display:block;width:100%;height:100%;background:#000}
.v-stage:fullscreen{border-radius:0}
.v-mark{position:absolute;top:14px;right:16px;pointer-events:none;user-select:none;font-size:13px;color:rgb(255 255 255 / .45);
  text-shadow:0 1px 2px rgb(0 0 0 / .5);font-family:var(--mono);letter-spacing:.02em}
.v-now{display:flex;flex-wrap:wrap;align-items:flex-start;justify-content:space-between;gap:10px 24px;margin-top:16px}
.v-now h2{font-size:19px;line-height:1.4;letter-spacing:-.01em;color:var(--n-900)}
.v-now p{margin-top:2px;font-size:14px;color:var(--n-600)}
.v-now .tag{display:inline-block;margin-bottom:4px;font-size:12.5px;font-weight:600;color:var(--n-500)}
.v-full{display:inline-flex;align-items:center;gap:6px;height:34px;padding:0 12px;border:1px solid var(--n-300);border-radius:8px;
  background:var(--n-0);color:var(--n-800);font:inherit;font-size:13.5px;cursor:pointer;white-space:nowrap}
.v-full:hover{border-color:var(--brand);color:var(--brand)}
.v-full:focus-visible{outline:3px solid var(--brand-ring);outline-offset:1px}
.v-full svg{width:16px;height:16px}
.v-cat{display:flex;align-items:baseline;gap:10px;margin:36px 0 10px}
.v-cat h3{font-size:15px;font-weight:600;color:var(--n-800)}
.v-cat span{font-size:13px;color:var(--n-500)}
.v-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 24px;border-top:1px solid var(--n-200)}
.v-item{display:grid;grid-template-columns:28px minmax(0,1fr) auto;align-items:center;gap:12px;min-height:60px;padding:10px 8px;
  border-bottom:1px solid var(--n-200);color:inherit;text-decoration:none;transition:background .15s}
.v-item .pl{display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--n-100);color:var(--navy-700)}
.v-item .pl svg{width:12px;height:12px;fill:currentColor}
.v-item b{display:block;font-size:15px;font-weight:600;line-height:1.4;color:var(--n-900)}
.v-item small{display:block;font-size:13px;line-height:1.45;color:var(--n-600)}
.v-item .len{font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:13px;color:var(--n-500)}
a.v-item:hover{background:var(--n-50)}
a.v-item:hover b{color:var(--brand)}
a.v-item:focus-visible{outline:3px solid var(--brand-ring);outline-offset:-3px}
.v-item[aria-current]{background:var(--brand-subtle)}
.v-item[aria-current] .pl{background:var(--navy-900);color:var(--mint)}
.v-item[aria-current] .len{color:var(--navy-700);font-weight:600}
.v-empty{padding:28px;border:1px dashed var(--n-300);border-radius:10px;color:var(--n-600);font-size:14.5px;line-height:1.7}
@media (prefers-reduced-motion:reduce){.v-item{transition:none}}
@media (max-width:760px){.vids .w{padding-left:18px;padding-right:18px}.v-list{grid-template-columns:minmax(0,1fr)}}
</style>"""

PLAY = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.5v9l7.5-4.5z"/></svg>'
FULL = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>')
# 전체 화면은 영상이 아니라 틀(.v-stage)을 키운다: 영상만 키우면 이름 표시가 가려진다. 그래서 기본 단추의 전체 화면은 숨겼다.
SCRIPT = """<script>
(function(){var s=document.querySelector('.v-stage'),b=document.querySelector('.v-full');if(!s)return;
var v=s.querySelector('video');
function full(){if(document.fullscreenElement){document.exitFullscreen();}else if(s.requestFullscreen){s.requestFullscreen();}}
if(b)b.addEventListener('click',full);
if(v){v.addEventListener('dblclick',full);v.addEventListener('contextmenu',function(e){e.preventDefault();});}
})();
</script>"""


def _groups(items: list[dict]) -> list[tuple[str, list[dict]]]:
    order: dict[str, list[dict]] = {}
    for it in items:
        order.setdefault(it["category"] or "기타 영상", []).append(it)
    return list(order.items())


def _total(items: list[dict]) -> str:
    secs = sum(it["seconds"] or 0 for it in items)
    return f"{len(items)}편" + (f", 모두 {max(1, round(secs / 60))}분" if secs else "")


def render(items: list[dict] | None, current: str, font: str = "", user: dict | None = None) -> bytes:
    """영상 화면: 위에 재생 칸, 아래에 분류별 목록(10편 남짓이라 탭과 검색은 두지 않는다).
    행은 ?v=<id> 링크라 고른 영상을 주소로 나눌 수 있다. 고른 영상은 자동 재생을 시도한다(브라우저가 막으면 누르면 된다)."""
    hero = ('<header class="v-hero"><div class="w"><a href="/lab">연구실 전용</a><h1>Hi-TESS 영상</h1>'
            '<p>WorkBench 의 Hi-TESS Story 영상과 같은 영상입니다.</p></div></header>')
    if not items:
        text = ("영상 폴더를 아직 읽을 수 없습니다. 관리자가 서버 설정(portal.json lab.videos_dir)을 확인해야 합니다."
                if items is None else "아직 올라온 영상이 없습니다.")
        body = f'{STYLE}{hero}<div class="w v-body"><p class="v-empty">{esc(text)}</p></div>'
    else:
        chosen = next((it for it in items if it["id"] == current), None)
        now = chosen or items[0]
        mark = " ".join(str(user.get(k) or "") for k in ("name", "employee_id")).strip() if user else ""
        auto = " autoplay" if chosen else ""
        src = f"/lab/videos/file/{now['id']}"
        stage = (f'<div class="v-stage"><video controls playsinline preload="metadata"{auto} controlslist="nodownload nofullscreen" '
                 f'disablepictureinpicture src="{src}" aria-label="{esc(now["title"])}"></video>'
                 + (f'<span class="v-mark" aria-hidden="true">{esc(mark)}</span>' if mark else "") + "</div>")
        tag = f'<span class="tag">{esc(now["category"] or "기타 영상")}</span>'
        sub = f"<p>{esc(now['subtitle'])}</p>" if now["subtitle"] else ""
        info = (f'<div class="v-now"><div>{tag}<h2>{esc(now["title"])}</h2>{sub}</div>'
                f'<button class="v-full" type="button">{FULL}전체 화면</button></div>')
        lists = []
        for cat, group in _groups(items):
            rows = ""
            for it in group:
                cur = ' aria-current="true"' if it is now else ""
                small = f"<small>{esc(it['subtitle'])}</small>" if it["subtitle"] else ""
                length = "재생 중" if it is now else clock(it["seconds"])
                rows += (f'<a class="v-item" href="/lab/videos?v={it["id"]}"{cur}><span class="pl">{PLAY}</span>'
                         f'<span><b>{esc(it["title"])}</b>{small}</span><span class="len">{length}</span></a>')
            lists.append(f'<section><div class="v-cat"><h3>{esc(cat)}</h3><span>{_total(group)}</span></div>'
                         f'<div class="v-list">{rows}</div></section>')
        body = f'{STYLE}{hero}<div class="w v-body">{stage}{info}{"".join(lists)}</div>'
    page = views.shell("Hi-TESS 영상", body, font, "/lab/videos", user, script=SCRIPT if items else "")
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="vids">', 1)
