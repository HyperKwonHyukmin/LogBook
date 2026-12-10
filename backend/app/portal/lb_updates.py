"""LogBook 업데이트 안내 공개 페이지(2026-12-07) — hitess.hd.com/lbupdates, /lbupdates/<id>, /lbupdates/img/<그림>.

WorkBench 안내(9091 /updates/, 로그인 없음)와 짝이 되게 LogBook 안내도 로그인 없이 연다(사용자 결정 '공간은 독립적으로,
WorkBench 와 같은 공간으로 꺼내기'). 내용 원본은 같은 저장소의 app/update_notes/notes.json 과 img/ 이고, 글을 그리는 곳은
이 파일 하나다 — LogBook 앱의 /update-notes 는 이 페이지로 넘긴다(안 읽은 안내 숫자와 관리 화면의 목록만 앱에 남음).
화면은 서버가 다 그린다(스크립트는 링크 복사 단추뿐). 글은 모두 이스케이프한다.
"""
from __future__ import annotations

import html
import json
import re
import struct
from pathlib import Path

from . import manual_notes

ROOT = Path(__file__).resolve().parent.parent / "update_notes"
DATA = ROOT / "notes.json"
IMG_DIR = ROOT / "img"
MANUAL_DIR = manual_notes.NOTES_DIR   # 관리자가 hitess.hd.com/notes 에서 직접 쓴 안내(계획 88, git 밖)
_DEFAULT = object()

# routers/update_notes.py 와 같은 규칙(그 파일을 가져오면 FastAPI 와 SQLAlchemy 까지 따라와 안내 프로그램 시작이 느려진다)
NOTE_ID = re.compile(r"[0-9a-z][0-9a-z-]{0,63}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
IMG_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{0,80}\.(png|jpg|jpeg|webp|gif)")
IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
APP_PATH = re.compile(r"/[A-Za-z0-9/_?=&.-]{0,200}")   # 안내의 '화면 열기' 경로(LogBook 앱 안 경로)

esc = html.escape


def load_notes(path: Path = DATA, manual: Path | None | object = _DEFAULT) -> list[dict]:
    """형식이 맞는 안내만, 날짜 최근 순(같은 날은 파일 순서). id 가 겹치면 앞의 것.
    manual = 직접 쓴 안내 폴더(계획 88). 기본은 path 가 notes.json 일 때만 MANUAL_DIR, None 이면 git 글만.
    직접 쓴 안내는 manual_notes.merge 로 합친다(id 가 겹치면 git 글, 같은 날이면 손글이 앞). "_manual": True 를 단다(그림 찾기와 고치기 링크)."""
    if manual is _DEFAULT:
        manual = MANUAL_DIR if path == DATA else None
    try:
        items = json.loads(path.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        items = []
    if not isinstance(items, list):
        items = []
    folder = manual if isinstance(manual, Path) else None
    items = manual_notes.merge(items, [{**it, "_manual": True} for it in manual_notes.load(folder)])
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        nid, date, title = it.get("id"), it.get("date"), it.get("title")
        if not (isinstance(nid, str) and NOTE_ID.fullmatch(nid) and isinstance(date, str) and DATE.fullmatch(date)
                and isinstance(title, str) and title.strip()) or nid in seen:
            continue
        seen.add(nid)
        out.append(it)
    return sorted(out, key=lambda x: x["date"], reverse=True)


def image_file(name: str, img_dir: Path = IMG_DIR, manual: Path | None | object = _DEFAULT) -> tuple[Path, str] | None:
    """그림 이름 → (파일, 종류). 이름 규칙에 맞고 img 폴더 안에 있는 파일만. 없으면 직접 쓴 안내의 그림 폴더에서(n- 로 시작)."""
    m = IMG_NAME.fullmatch(name or "")
    if m is None:
        return None
    path = (img_dir / name).resolve()
    if not path.is_file() or not path.is_relative_to(img_dir.resolve()):
        folder = MANUAL_DIR if manual is _DEFAULT else manual
        return manual_notes.image_path(folder if isinstance(folder, Path) else None, name)
    return path, IMG_TYPES[m.group(1)]


def _png_half_width(path: Path) -> int | None:
    """안내 그림은 2배 해상도로 찍었다 — 화면에는 절반 폭으로(작은 캡처가 칸 폭만큼 늘어나 흐려지지 않게)."""
    try:
        with path.open("rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return max(1, struct.unpack(">I", head[16:20])[0] // 2)


def _figure(img, img_dir: Path, manual: bool = False) -> str:
    if not isinstance(img, dict) or not isinstance(img.get("src"), str):
        return ""
    found = image_file(img["src"], img_dir)
    if found is None:
        return ""
    src = f"/lbupdates/img/{esc(img['src'])}"
    # 직접 쓴 안내의 그림은 보통 1배 캡처라 절반으로 줄이지 않는다(칸 폭에 맞춰 줄어들기만 한다)
    width = _png_half_width(found[0]) if found[1] == "image/png" and not manual else None
    size = f' width="{width}"' if width else ""
    cap = f"<figcaption>{esc(str(img['caption']))}</figcaption>" if img.get("caption") else ""
    return (f'<figure><a href="{src}" target="_blank" rel="noopener" title="원래 크기로 보기">'
            f'<img src="{src}" alt="{esc(str(img.get("alt") or ""))}" loading="lazy"{size}></a>{cap}</figure>')


def _texts(value) -> list[str]:
    return [str(v) for v in value if isinstance(v, (str, int, float))] if isinstance(value, list) else []


def _section(s: dict, img_dir: Path, manual: bool = False) -> str:
    parts = []
    if s.get("heading"):
        parts.append(f"<h2>{esc(str(s['heading']))}</h2>")
    parts += [f"<p>{esc(p)}</p>" for p in _texts(s.get("body"))]
    steps = s.get("steps") if isinstance(s.get("steps"), list) else []
    if steps:
        rows = []
        for st in steps:
            text = st if isinstance(st, str) else (st.get("text") if isinstance(st, dict) else "")
            pic = _figure(st.get("image"), img_dir, manual) if isinstance(st, dict) else ""
            rows.append(f"<li><p>{esc(str(text or ''))}</p>{pic}</li>")
        parts.append(f'<ol class="steps">{"".join(rows)}</ol>')
    extra = s.get("images")
    images = ([s["image"]] if s.get("image") else []) + (extra if isinstance(extra, list) else [])
    parts += [_figure(img, img_dir, manual) for img in images]
    facts = [f for f in (s.get("facts") or []) if isinstance(f, dict)] if isinstance(s.get("facts"), list) else []
    if facts:
        rows = "".join(f"<dt>{esc(str(f.get('label') or ''))}</dt><dd>{esc(str(f.get('text') or ''))}</dd>" for f in facts)
        parts.append(f'<dl class="lbu-facts">{rows}</dl>')
    points = _texts(s.get("points"))
    if points:
        parts.append("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in points) + "</ul>")
    if s.get("note"):
        parts.append(f'<p class="lbu-note">{esc(str(s["note"]))}</p>')
    return f'<section class="sec">{"".join(parts)}</section>'


def _month_label(month: str) -> str:
    return f"{month[:4]}년 {int(month[5:7])}월" if re.fullmatch(r"\d{4}-\d{2}", month) else month


def _nav(items: list[dict], current: str) -> str:
    out, month = [], None
    for it in items:
        m = it["date"][:7]
        if m != month:
            if month is not None:
                out.append("</ol>")
            out.append(f'<h2 class="month">{esc(_month_label(m))}</h2><ol>')
            month = m
        cur = ' aria-current="page"' if it["id"] == current else ""
        out.append(f'<li><a class="item" href="/lbupdates/{esc(it["id"])}"{cur}><span class="d">{esc(it["date"])}</span>'
                   f'<span class="t">{esc(str(it["title"]).strip())}</span></a></li>')
    if month is not None:
        out.append("</ol>")
    return "".join(out)


def _article(note: dict, img_dir: Path, admin: bool = False) -> str:
    kind = f'<span class="kind{" new" if note.get("kind") == "새 기능" else ""}">{esc(str(note["kind"]))}</span>' if note.get("kind") else ""
    lead = f'<p class="lbu-lead">{esc(str(note["summary"]))}</p>' if note.get("summary") else ""
    links = []
    for link in note.get("links") or [] if isinstance(note.get("links"), list) else []:
        path = link.get("path") if isinstance(link, dict) else None
        if isinstance(path, str) and APP_PATH.fullmatch(path):
            # 앱 안 경로는 짧은 주소 /logbook 을 거쳐 LogBook(9095)의 그 화면으로 간다(로그인은 LogBook 이 묻는다)
            links.append(f'<a class="lbu-btn" href="/logbook{esc(path)}">{esc(str(link.get("label") or "LogBook"))} 열기</a>')
    share = '<button type="button" class="share" data-copy>링크 복사</button>'
    if admin and note.get("_manual"):   # 직접 쓴 안내만 화면에서 고친다(계획 88)
        share += f'<a class="share" href="/notes/lb/{esc(note["id"])}/edit">고치기</a>'
    manual = bool(note.get("_manual"))
    sections = "".join(_section(s, img_dir, manual) for s in note.get("sections") or [] if isinstance(s, dict))
    return (f'<article aria-labelledby="note-title"><div class="lbu-meta"><span class="date">{esc(note["date"])}</span>{kind}</div>'
            f'<h1 id="note-title">{esc(str(note["title"]).strip())}</h1>{lead}'
            f'<div class="acts">{"".join(links)}{share}</div>{sections}</article>')


STYLE = """<style>
main.lbu{max-width:1120px}
.lbu .lbu-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px 24px;padding-bottom:20px;border-bottom:1px solid var(--n-200)}
.lbu .lbu-head p{font-size:14px;color:var(--n-600)}
.lbu .lbu-links{display:flex;gap:16px}
.lbu .grid{display:grid;grid-template-columns:240px minmax(0,1fr);gap:40px;margin-top:24px}
.lbu nav.notes{align-self:start;position:sticky;top:16px;max-height:calc(100vh - 32px);overflow:auto}
.lbu .month{font-size:12.5px;font-weight:600;color:var(--n-500);margin:14px 0 4px;padding:0 10px}
.lbu .month:first-child{margin-top:0}
.lbu nav.notes ol{list-style:none;margin:0;padding:0}
.lbu .item{display:block;padding:8px 10px;border-radius:6px;text-decoration:none;color:var(--n-700)}
.lbu .item:hover{background:var(--n-100);color:var(--n-900)}
.lbu .item[aria-current]{background:var(--brand-subtle);color:var(--brand)}
.lbu .item .d{display:block;font-family:var(--mono);font-size:11.5px;color:var(--n-500)}
.lbu .item .t{display:block;font-size:14px;line-height:1.45;font-weight:500}
.lbu .doc{min-width:0}
.lbu article{min-width:0;max-width:720px}
.lbu .lbu-meta{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--n-500)}
.lbu .date{font-family:var(--mono)}
.lbu .kind{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--n-100);color:var(--n-700);font-size:12px;font-weight:600}
.lbu .kind.new{background:var(--brand-subtle);color:var(--brand)}
.lbu article h1{margin-top:8px;font-size:26px;line-height:1.3;text-wrap:balance}
.lbu .lbu-lead{margin-top:10px;font-size:16px;line-height:1.7;color:var(--n-800)}
.lbu .acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.lbu .lbu-btn,.lbu .share{display:inline-flex;align-items:center;min-height:34px;padding:0 14px;border-radius:6px;font:inherit;font-size:14px;font-weight:600;text-decoration:none;cursor:pointer}
.lbu .lbu-btn{background:var(--brand);color:var(--on-navy);border:1px solid var(--brand)}
.lbu .lbu-btn:hover{background:var(--brand-hover)}
.lbu .share{background:var(--n-0);color:var(--brand);border:1px solid var(--n-250)}
.lbu .share:hover{border-color:var(--brand)}
.lbu .sec{margin-top:32px;padding-top:24px;border-top:1px solid var(--n-200)}
.lbu .sec h2{font-size:18px}
.lbu .sec p{margin-top:10px;color:var(--n-700)}
.lbu .sec ul{margin:10px 0 0;padding-left:20px;color:var(--n-700)}
.lbu .sec ul li{margin-top:6px}
.lbu .steps{list-style:none;margin:12px 0 0;padding:0;counter-reset:s}
.lbu .steps li{counter-increment:s;position:relative;padding:0 0 14px 32px}
.lbu .steps li::before{content:counter(s) ".";position:absolute;left:0;top:10px;width:22px;text-align:right;color:var(--brand);font-weight:700;font-variant-numeric:tabular-nums}
.lbu .steps li>p{color:var(--n-800)}
.lbu figure{margin:14px 0 0}
.lbu figure a{display:inline-block;max-width:100%;border:1px solid var(--n-200);border-radius:6px;overflow:hidden;cursor:zoom-in;background:var(--n-50)}
.lbu figure a:hover{border-color:var(--n-300)}
.lbu figure img{display:block;max-width:100%;height:auto}
.lbu figcaption{margin-top:6px;font-size:13px;color:var(--n-600)}
.lbu .lbu-facts{display:grid;grid-template-columns:minmax(110px,max-content) minmax(0,1fr);gap:8px 20px;margin:12px 0 0;padding:12px 0;border-top:1px solid var(--n-200);border-bottom:1px solid var(--n-200)}
.lbu .lbu-facts dt{font-weight:600;color:var(--n-800)}
.lbu .lbu-facts dd{margin:0;color:var(--n-700)}
.lbu .lbu-note{padding:10px 12px;border-radius:6px;background:var(--n-50)}
.lbu .moved{margin-bottom:18px;padding:10px 12px;border-radius:6px;background:var(--warn-subtle);color:var(--warn);font-size:14px}
.lbu .none{margin-top:24px;color:var(--n-600)}
@media (max-width:900px){.lbu .grid{grid-template-columns:1fr;gap:28px}.lbu nav.notes{position:static;max-height:none;order:2;border-top:1px solid var(--n-200);padding-top:16px}}
@media (max-width:560px){.lbu .lbu-facts{grid-template-columns:1fr;gap:2px}.lbu .lbu-facts dd{margin-bottom:8px}}
</style>"""

# 링크 복사 — 사내 http 주소에서는 clipboard API 가 막혀 있을 수 있어 실패하면 주소창의 주소를 쓰라고 알린다
SCRIPT = """<script>
document.querySelectorAll('[data-copy]').forEach(function(b){b.addEventListener('click',function(){
  var url=location.href.split('#')[0],t=b.textContent,done=function(m){b.textContent=m;setTimeout(function(){b.textContent=t},1800)};
  var old=function(){var a=document.createElement('textarea');a.value=url;document.body.appendChild(a);a.select();
    var ok=false;try{ok=document.execCommand('copy')}catch(e){}a.remove();done(ok?'복사됨':'주소창의 주소를 쓰세요')};
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(url).then(function(){done('복사됨')},old)}else{old()}
})});
</script>"""


def render(items: list[dict], note_id: str, font: str = "", img_dir: Path = IMG_DIR, user: dict | None = None) -> tuple[bytes, str]:
    """(페이지, 실제로 보인 안내 id). 없는 id 면 최신 안내를 보이며 알린다(죽은 링크 없음)."""
    from . import views

    admin = manual_notes.can_write(user)   # 안내 쓰기는 WorkBench 관리자(계획 88, /notes 관문과 같은 기준)
    write = manual_notes.write_link(user)   # 관리자면 '업데이트 안내 쓰기', 누군지 모르면 '관리자 안내 쓰기'
    head = ('<div class="lbu-head"><div><h1>LogBook 업데이트 안내</h1>'
            '<p class="lbu-lead">새로 생긴 기능과 바뀐 사용법을 화면과 함께 안내합니다. 로그인 없이 읽고, 주소를 그대로 보낼 수 있습니다.</p></div>'
            f'<p class="lbu-links">{write}<a href="/wbupdates">WorkBench 업데이트 안내</a></p></div>')
    if not items:
        body = head + '<p class="none">아직 올라온 안내가 없습니다.</p>'
        return views.shell("LogBook 업데이트 안내", STYLE + body, font, user=user).replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="lbu">', 1), ""
    note = next((it for it in items if it["id"] == note_id), None)
    moved = ""
    if note is None:
        if note_id:
            moved = '<p class="moved" role="status">찾는 안내가 없어 최신 안내를 보여 줍니다. 주소가 바뀌었거나 지워진 안내일 수 있습니다.</p>'
        note = items[0]
    body = (head + f'<div class="grid"><nav class="notes" aria-label="안내 목록">{_nav(items, note["id"])}</nav>'
            f'<div class="doc">{moved}{_article(note, img_dir, admin)}</div></div>')
    title = f'{str(note["title"]).strip()} - LogBook 업데이트 안내'
    page = views.shell(title, STYLE + body, font, user=user, script=SCRIPT)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="lbu">', 1), note["id"]
