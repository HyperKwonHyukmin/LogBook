"""Hi-TESS 문제 해결 사례(계획 83, 2026-12-08) — hitess.hd.com/cases, /cases/<id>, /cases/files/<id>/<파일>.

Hi-TESS 해석으로 현장 문제(사고, 손상)의 원인을 찾고 고친 사례를 같은 틀(개요, 수치, 영상, 원인, 개선, 재발 방지)로 모은다.
지금은 관리자(LogBook LV3, whoami is_admin)만 연다(2026-12-08 사용자 결정, 넓힐 때는 server._cases 의 관문 한 줄을 바꾼다).

내용은 저장소에 넣지 않는다: LogBook 은 공개 저장소이고 사례는 회사 사고 자료다. 145 의 git 밖 폴더
backend/logs/portal/cases/ 에 cases.json 과 사례별 폴더(<id>/ 그림, 영상)를 둔다. 그 폴더는 MySQL 백업에 들어가지 않으므로
원본은 따로 남긴다. 화면은 서버가 다 그리고(스크립트는 링크 복사뿐), 글은 모두 이스케이프한다.
틀은 LogBook 업데이트 안내(lb_updates.py)와 같다(왼쪽 목록, 오른쪽 본문) — 그 STYLE 을 같이 쓴다.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from . import lb_updates

CASES_DIR = Path(__file__).resolve().parents[3] / "backend" / "logs" / "portal" / "cases"   # git 밖(.gitignore backend/logs/)

CASE_ID = re.compile(r"[0-9a-z][0-9a-z-]{0,39}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
FILE_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{0,80}\.(png|jpg|jpeg|webp|mp4)")
FILE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4"}
APP_PATH = lb_updates.APP_PATH        # 원자료 링크(LogBook 앱 안 경로, 예: /e/123)

esc = html.escape


def load_cases(base: Path = CASES_DIR) -> list[dict]:
    """형식이 맞는 사례만, 날짜 최근 순. id 가 겹치면 앞의 것. 파일이 없거나 깨지면 빈 목록."""
    try:
        items = json.loads((base / "cases.json").read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        return []
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        cid, date, title = it.get("id"), it.get("date"), it.get("title")
        if not (isinstance(cid, str) and CASE_ID.fullmatch(cid) and isinstance(date, str) and DATE.fullmatch(date)
                and isinstance(title, str) and title.strip()) or cid in seen:
            continue
        seen.add(cid)
        out.append(it)
    return sorted(out, key=lambda x: x["date"], reverse=True)


def case_file(rest: str, base: Path = CASES_DIR) -> tuple[Path, str] | None:
    """'<사례 id>/<파일>' → (파일, 종류). 이름 규칙에 맞고 그 사례 폴더 안에 있는 파일만."""
    cid, _, name = (rest or "").partition("/")
    m = FILE_NAME.fullmatch(name)
    if not CASE_ID.fullmatch(cid) or m is None:
        return None
    folder = (base / cid).resolve()
    path = (folder / name).resolve()
    # 사례 폴더가 링크나 정션이라 다른 곳(cases 밖, 다른 사례)을 가리키면 거절한다(Codex 검토)
    if folder.parent != base.resolve() or folder.name != cid or not path.is_file() or not path.is_relative_to(folder):
        return None
    return path, FILE_TYPES[m.group(1).lower()]


def _src(cid: str, name) -> str | None:
    return f"/cases/files/{esc(cid)}/{esc(name)}" if isinstance(name, str) and FILE_NAME.fullmatch(name) else None


def _texts(value) -> list[str]:
    return [str(v) for v in value if isinstance(v, (str, int, float))] if isinstance(value, list) else []


def _figure(cid: str, img) -> str:
    if not isinstance(img, dict):
        return ""
    src = _src(cid, img.get("src"))
    if src is None or src.endswith(".mp4"):
        return ""
    cap = f"<figcaption>{esc(str(img['caption']))}</figcaption>" if img.get("caption") else ""
    return (f'<figure><a href="{src}" target="_blank" rel="noopener" title="원래 크기로 보기">'
            f'<img src="{src}" alt="{esc(str(img.get("alt") or img.get("caption") or ""))}" loading="lazy"></a>{cap}</figure>')


def _section(cid: str, s: dict) -> str:
    parts = []
    if s.get("heading"):
        parts.append(f"<h2>{esc(str(s['heading']))}</h2>")
    parts += [f"<p>{esc(p)}</p>" for p in _texts(s.get("body"))]
    raw_facts, raw_images = s.get("facts"), s.get("images")
    facts = [f for f in raw_facts if isinstance(f, dict)] if isinstance(raw_facts, list) else []
    if facts:
        rows = "".join(f"<dt>{esc(str(f.get('label') or ''))}</dt><dd>{esc(str(f.get('text') or ''))}</dd>" for f in facts)
        parts.append(f'<dl class="lbu-facts">{rows}</dl>')
    images = [img for img in raw_images if isinstance(img, dict)] if isinstance(raw_images, list) else []
    figs = [f for f in (_figure(cid, img) for img in images) if f]
    if figs:
        # 그림 둘(개략도와 해석 결과)은 나란히 — 사고 때와 개선 뒤를 같은 자리에서 견주게. 수는 실제로 그린 그림으로 센다
        parts.append(f'<div class="figs{" two" if len(figs) == 2 else ""}">{"".join(figs)}</div>')
    steps = _texts(s.get("steps"))
    if steps:
        parts.append('<ol class="steps">' + "".join(f"<li><p>{esc(t)}</p></li>" for t in steps) + "</ol>")
    points = _texts(s.get("points"))
    if points:
        parts.append("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in points) + "</ul>")
    if s.get("note"):
        parts.append(f'<p class="lbu-note">{esc(str(s["note"]))}</p>')
    return f'<section class="sec">{"".join(parts)}</section>'


def _metrics(items) -> str:
    """결과 수치 띠: 항목마다 이전 → 이후와 바뀐 정도. 숫자는 사례 파일에 적힌 글자 그대로(계산하지 않는다)."""
    rows = []
    for m in items if isinstance(items, list) else []:
        if not isinstance(m, dict) or not m.get("label"):
            continue
        unit = f' <span class="u">{esc(str(m["unit"]))}</span>' if m.get("unit") else ""
        change = f'<span class="chg">{esc(str(m["change"]))}</span>' if m.get("change") else ""
        note = f'<span class="nt">{esc(str(m["note"]))}</span>' if m.get("note") else ""
        rows.append(f'<li><span class="lb">{esc(str(m["label"]))}</span>'
                    f'<span class="val"><s>{esc(str(m.get("before") or ""))}</s><span class="to" aria-label="에서">→</span>'
                    f'<b>{esc(str(m.get("after") or ""))}</b>{unit}</span>{change}{note}</li>')
    return f'<ul class="metrics" aria-label="결과 수치">{"".join(rows)}</ul>' if rows else ""


def _video(cid: str, v) -> str:
    if not isinstance(v, dict):
        return ""
    src = _src(cid, v.get("src"))
    if src is None or not src.endswith(".mp4"):
        return ""
    poster = _src(cid, v.get("poster"))
    poster_attr = f' poster="{poster}"' if poster and not poster.endswith(".mp4") else ""
    cap = f"<figcaption>{esc(str(v['caption']))}</figcaption>" if v.get("caption") else ""
    return (f'<figure class="video"><video controls preload="metadata" playsinline{poster_attr} src="{src}">'
            f'<a href="{src}">영상 받기</a></video>{cap}</figure>')


def _nav(items: list[dict], current: str) -> str:
    rows = []
    for it in items:
        cur = ' aria-current="page"' if it["id"] == current else ""
        hull = f'{esc(str(it["hull"]))}호선 ' if it.get("hull") else ""
        rows.append(f'<li><a class="item" href="/cases/{esc(it["id"])}"{cur}><span class="d">{esc(it["date"])}</span>'
                    f'<span class="t">{hull}{esc(str(it.get("short") or it["title"]).strip())}</span></a></li>')
    return f'<ol>{"".join(rows)}</ol>'


def _article(c: dict) -> str:
    cid = c["id"]
    chips = [f'<span class="date">{esc(c["date"])}</span>']
    if c.get("hull"):
        chips.append(f'<span class="kind">{esc(str(c["hull"]))}호선</span>')
    if c.get("target"):
        chips.append(f'<span class="kind">{esc(str(c["target"]))}</span>')
    lead = f'<p class="lbu-lead">{esc(str(c["summary"]))}</p>' if c.get("summary") else ""
    acts = []
    link = c.get("logbook")
    if isinstance(link, str) and APP_PATH.fullmatch(link):
        acts.append(f'<a class="lbu-btn" href="/logbook{esc(link)}">LogBook 원자료 열기</a>')
    acts.append('<button type="button" class="share" data-copy>링크 복사</button>')
    sections = "".join(_section(cid, s) for s in c.get("sections") or [] if isinstance(s, dict))
    return (f'<article aria-labelledby="case-title"><div class="lbu-meta">{"".join(chips)}</div>'
            f'<h1 id="case-title">{esc(str(c["title"]).strip())}</h1>{lead}'
            f'<div class="acts">{"".join(acts)}</div>{_metrics(c.get("metrics"))}{_video(cid, c.get("video"))}{sections}</article>')


STYLE = """<style>
.cases .lbu-meta .kind{margin-left:2px}
.cases .metrics{list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:24px 0 0;padding:0}
.cases .metrics li{display:flex;flex-direction:column;gap:4px;padding:14px 16px;border:1px solid var(--n-200);border-radius:8px;background:var(--n-0)}
.cases .metrics .lb{font-size:13px;font-weight:600;color:var(--n-600)}
.cases .metrics .val{font-size:15px;color:var(--n-600);font-variant-numeric:tabular-nums}
.cases .metrics .val s{text-decoration-color:var(--n-400)}
.cases .metrics .to{margin:0 6px;color:var(--n-400)}
.cases .metrics .val b{font-size:28px;line-height:1.1;color:var(--brand)}
.cases .metrics .u{font-size:13px;color:var(--n-600)}
.cases .metrics .chg{font-size:13px;font-weight:600;color:var(--ok)}
.cases .metrics .nt{font-size:12.5px;color:var(--n-500)}
.cases figure.video{margin:24px 0 0}
.cases figure.video video{display:block;width:100%;border-radius:8px;background:#000;aspect-ratio:16/9}
.cases .figs{display:grid;gap:12px;margin-top:4px}
.cases .figs.two{grid-template-columns:minmax(0,2fr) minmax(0,3fr);align-items:center}
.cases .steps li>p{margin-top:0}
.cases .steps li::before{top:0}
.cases .figs figure a{display:block}
.cases .figs img{width:100%}
.cases .lbu-head .scope{display:inline-flex;align-items:center;height:22px;padding:0 8px;border-radius:4px;background:var(--n-100);color:var(--n-700);font-size:12.5px;font-weight:600}
@media (max-width:700px){.cases .figs.two{grid-template-columns:1fr}}
</style>"""


def render(items: list[dict], case_id: str, font: str = "", user: dict | None = None) -> tuple[bytes, str]:
    """(페이지, 실제로 보인 사례 id). 없는 id 면 최신 사례를 보이며 알린다."""
    from . import views

    head = ('<div class="lbu-head"><div><h1>Hi-TESS 문제 해결 사례</h1>'
            '<p class="lbu-lead">Hi-TESS 해석으로 현장 문제의 원인을 찾고, 고친 방법과 효과를 수치로 확인한 사례입니다.</p></div>'
            '<p><span class="scope">관리자만 공개</span></p></div>')
    if not items:
        body = head + '<p class="none">아직 올라온 사례가 없습니다.</p>'
        page = views.shell("문제 해결 사례", lb_updates.STYLE + STYLE + body, font, here="/cases", user=user)
        return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="lbu cases">', 1), ""
    case = next((it for it in items if it["id"] == case_id), None)
    moved = ""
    if case is None:
        if case_id:
            moved = '<p class="moved" role="status">찾는 사례가 없어 최신 사례를 보여 줍니다. 주소가 바뀌었거나 내린 사례일 수 있습니다.</p>'
        case = items[0]
    body = (head + f'<div class="grid"><nav class="notes" aria-label="사례 목록">{_nav(items, case["id"])}</nav>'
            f'<div class="doc">{moved}{_article(case)}</div></div>')
    page = views.shell(f'{str(case["title"]).strip()} - 문제 해결 사례', lb_updates.STYLE + STYLE + body, font,
                       here="/cases", user=user, script=lb_updates.SCRIPT)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="lbu cases">', 1), case["id"]
