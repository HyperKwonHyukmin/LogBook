"""Hi-TESS 문제 해결 사례(계획 83, 2026-12-08) — hitess.hd.com/cases, /cases/<id>, /cases/files/<id>/<파일>.

Hi-TESS 해석으로 현장 문제(사고, 손상)의 원인을 찾고 고친 사례를 보여 주는 화면이다. 읽는 문서가 아니라 보여 주는 화면이라
(2026-12-08 재구성) 장면 순서로 그린다. /cases 는 해마다 묶은 사례 카드 목록이고, 사례 화면은 네이비 머리 면(결과 문장, 경과, 영상) → 요약과 수치 눈금(기준선 대비) → 절(글, 증거 짝, 비교)
→ 다른 사례 → 끝맺음(수행, 보고일, 원자료). 사례 화면에 목록 칸은 두지 않는다(머리의 목록 링크, 아래 '다른 사례').
지금은 관리자(LogBook LV3, whoami is_admin)만 연다(2026-12-08 사용자 결정, 넓힐 때는 server._cases 의 관문 한 줄을 바꾼다).

내용은 저장소에 넣지 않는다: LogBook 은 공개 저장소이고 사례는 회사 사고 자료다. 145 의 git 밖 폴더
backend/logs/portal/cases/ 에 cases.json 과 사례별 폴더(<id>/ 그림, 영상)를 둔다. 그 폴더는 MySQL 백업에 들어가지 않으므로
원본은 따로 남긴다. 화면은 서버가 다 그리고(스크립트는 링크 복사뿐), 글은 모두 이스케이프한다. 칸 설명은 계획 83.
"""
from __future__ import annotations

import html
import itertools
import json
import math
import re
from pathlib import Path

from . import lb_updates

CASES_DIR = Path(__file__).resolve().parents[3] / "backend" / "logs" / "portal" / "cases"   # git 밖(.gitignore backend/logs/)

CASE_ID = re.compile(r"[0-9a-z][0-9a-z-]{0,39}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
FILE_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{0,80}\.(png|jpg|jpeg|webp|mp4)")
FILE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4"}
APP_PATH = lb_updates.APP_PATH        # 원자료 링크(LogBook 앱 안 경로, 예: /e/123)
MAIN = b'<main id="main" tabindex="-1">'
MAIN_CASES = b'<main id="main" tabindex="-1" class="cases">'
LEAD = "Hi-TESS 해석으로 현장 문제의 원인을 찾고, 고친 방법과 효과를 수치로 확인한 사례입니다."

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


def _dicts(value) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _num(value) -> float | None:
    """'360', '약 413', '78.8 MPa' → 숫자. 눈금 막대의 길이를 정하는 데만 쓰고, 화면 글자는 적힌 그대로 둔다."""
    m = re.search(r"\d+(?:\.\d+)?", str(value).replace(",", "")) if value is not None else None
    return float(m.group()) if m else None


def _nice(top: float) -> float:
    """눈금 끝 값: 가장 큰 값보다 조금 큰 둥근 수(360 → 400, 413 → 500)."""
    mag = 10 ** math.floor(math.log10(top))
    return next(f * mag for f in (1, 2, 2.5, 4, 5, 10) if f * mag >= top)


def _figure(cid: str, img) -> str:
    """그림 하나. tag 는 캡션 앞의 굵은 구분(실제 손상, 해석 결과), fit: contain 은 틀 안에 다 보이게(도면, 해석 그림)."""
    if not isinstance(img, dict):
        return ""
    src = _src(cid, img.get("src"))
    if src is None or src.endswith(".mp4"):
        return ""
    tag = f"<b>{esc(str(img['tag']))}</b>" if img.get("tag") else ""
    text = esc(str(img["caption"])) if img.get("caption") else ""
    cap = f"<figcaption>{tag}{text}</figcaption>" if tag or text else ""
    cls = ' class="contain"' if img.get("fit") == "contain" else ""
    alt = esc(str(img.get("alt") or img.get("caption") or img.get("tag") or ""))
    return (f'<figure{cls}><a href="{src}" target="_blank" rel="noopener" title="원래 크기로 보기(새 창)">'
            f'<img src="{src}" alt="{alt}" loading="lazy" decoding="async"></a>{cap}</figure>')


def _figures(cid: str, images) -> list[str]:
    return [f for f in (_figure(cid, img) for img in _dicts(images)) if f]


def _facts(items) -> str:
    rows = "".join(f"<dt>{esc(str(f.get('label') or ''))}</dt><dd>{esc(str(f.get('text') or ''))}</dd>" for f in _dicts(items))
    return f'<dl class="facts">{rows}</dl>' if rows else ""


def _heading(s: dict) -> str:
    if not s.get("heading"):
        return ""
    # 상태 알약: 아직 확정되지 않은 내용(제안 단계)을 숨기지 않고 제목 옆에 둔다. 색만으로 말하지 않게 점과 글자를 함께
    pill = f'<span class="pill"><i aria-hidden="true"></i>{esc(str(s["status"]))}</span>' if s.get("status") else ""
    return f"<h2>{esc(str(s['heading']))}{pill}</h2>"


def _prose(s: dict) -> list[str]:
    """글 덩어리(본문, 표, 순서, 요점, 덧붙임) — 어느 배치에서나 같은 순서."""
    parts = [f"<p>{esc(p)}</p>" for p in _texts(s.get("body"))]
    facts = _facts(s.get("facts"))
    if facts:
        parts.append(facts)
    steps = _texts(s.get("steps"))
    if steps:
        parts.append('<ol class="steps">' + "".join(f"<li>{esc(t)}</li>" for t in steps) + "</ol>")
    points = _texts(s.get("points"))
    if points:
        parts.append("<ul>" + "".join(f"<li>{esc(t)}</li>" for t in points) + "</ul>")
    if s.get("note"):
        parts.append(f'<p class="note">{esc(str(s["note"]))}</p>')
    return parts


def _column(cid: str, col: dict) -> str:
    """비교 칸 하나: 위는 개략도와 글, 아래는 결과 그림(result). 두 칸의 위아래 줄은 높이를 맞춘다(subgrid)."""
    tone = col.get("tone") if col.get("tone") in ("before", "after") else ""
    fig, result = _figure(cid, col.get("image")), _figure(cid, col.get("result"))
    head = f'<h3><i aria-hidden="true"></i>{esc(str(col["title"]))}</h3>' if col.get("title") else ""
    sub = f'<p class="sub">{esc(str(col["sub"]))}</p>' if col.get("sub") else ""
    return (f'<div class="col{" " + tone if tone else ""}"><div class="top{" pic" if fig else ""}">{fig}'
            f'<div class="flow">{head}{sub}{"".join(_prose(col))}</div></div><div class="res">{result}</div></div>')


def _section(cid: str, s: dict) -> str:
    """절 하나. layout: pair = 그림을 같은 크기 틀에 나란히(증거 짝), compare = 두 칸 비교(사고 당시와 개선 뒤),
    없으면 글 절(왼쪽 제목, 오른쪽 글. 그림이 하나면 글 옆에, 여럿이면 글 아래)."""
    layout, figs, prose = s.get("layout"), _figures(cid, s.get("images")), _prose(s)
    if layout == "compare" and _dicts(s.get("columns")):
        cols = "".join(_column(cid, c) for c in _dicts(s["columns"])[:2])
        extra = f'<div class="figs">{"".join(figs)}</div>' if figs else ""
        intro = f'<div class="intro flow">{"".join(prose)}</div>' if prose else ""
        return f'<section class="sec">{_heading(s)}{intro}<div class="cmp">{cols}</div>{extra}</section>'
    if layout == "pair" and figs:
        intro = f'<div class="intro flow">{"".join(prose)}</div>' if prose else ""
        return (f'<section class="sec">{_heading(s)}{intro}'
                f'<div class="pair" style="--n:{min(len(figs), 3)}">{"".join(figs[:3])}</div></section>')
    if len(figs) == 1:
        body = f'<div class="in fig"><div class="flow">{"".join(prose)}</div>{figs[0]}</div>'
    else:
        # 그림 수는 실제로 그린 그림으로 센다(이름이 틀린 그림은 빠진다)
        extra = f'<div class="figs{" two" if len(figs) == 2 else ""}">{"".join(figs)}</div>' if figs else ""
        body = f'<div class="in flow">{"".join(prose)}{extra}</div>'
    return f'<section class="sec txt">{_heading(s)}{body}</section>'


def _gauge(m: dict) -> str:
    """수치 하나를 눈금 막대 둘(이전, 이후)로. limit 가 있으면 기준선(항복 등)을 긋고, 이전 값이 그 선에 닿으면 빨갛게 칠한다.
    숫자 글자는 사례 파일에 적힌 그대로 보이고(계산하지 않는다), 막대 길이만 그 글자에서 읽은 수로 정한다."""
    values = {k: _num(m.get(k)) for k in ("before", "after", "limit")}
    known = [v for v in values.values() if v]
    top = _num(m.get("scale")) or (_nice(max(known)) if known else 0)
    unit = esc(str(m.get("unit") or ""))
    unit_html = f' <span class="u">{unit}</span>' if unit else ""
    limit = values["limit"]
    cells = []
    for row, (key, default) in enumerate((("before", "이전"), ("after", "이후")), start=1):
        value = values[key]
        over = " over" if key == "before" and limit and value and value >= limit else ""
        width = f"{min(value / top, 1) * 100:.2f}" if value and top else "0"
        status = f'<span class="s">{esc(str(m[key + "_status"]))}</span>' if m.get(key + "_status") else ""
        cells.append(
            f'<span class="who" style="grid-row:{row}">{esc(str(m.get(key + "_label") or default))}</span>'
            f'<span class="track {key}{over}" style="grid-row:{row}" aria-hidden="true"><i style="width:{width}%"></i></span>'
            f'<span class="val {key}{over}" style="grid-row:{row}"><span class="v"><b>{esc(str(m.get(key) or ""))}</b>{unit_html}</span>{status}</span>')
    line = ""
    if limit and top:
        x = min(limit / top, 1) * 100
        label = esc(str(m.get("limit_label") or f"기준 {m.get('limit')} {m.get('unit') or ''}".strip()))
        line = f'<span class="lim{" lo" if x < 45 else ""}" style="--x:{x:.2f}%"><span>{label}</span></span>'
    axis = (f'<span class="axis" aria-hidden="true"><span>0</span><span>{top:g}{" " + unit if unit else ""}</span></span>'
            if top else "")
    change = f"<b>{esc(str(m['change']))}</b>" if m.get("change") else ""
    note = f"<span>{esc(str(m['note']))}</span>" if m.get("note") else ""
    summary = f'<p class="sum">{change}{note}</p>' if change or note else ""
    return (f'<div class="gauge{" lined" if line else ""}"><h3>{esc(str(m["label"]))}</h3>'
            f'<div class="plot">{"".join(cells)}{line}{axis}</div>{summary}</div>')


def _result(c: dict) -> str:
    """결과 수치: 제목 한 줄과 눈금 막대. 기준선이 있는 수치를 넓게 둔다."""
    gauges = [_gauge(m) for m in _dicts(c.get("metrics")) if m.get("label")]
    if not gauges:
        return ""
    title = esc(str(c.get("metrics_title") or "결과 수치"))
    return (f'<section class="c-result" aria-labelledby="case-result"><h2 id="case-result">{title}</h2>'
            f'<div class="gauges{" one" if len(gauges) == 1 else ""}">{"".join(gauges)}</div></section>')


def _video(cid: str, v) -> str:
    if not isinstance(v, dict):
        return ""
    src = _src(cid, v.get("src"))
    if src is None or not src.endswith(".mp4"):
        return ""
    poster = _src(cid, v.get("poster"))
    poster_attr = f' poster="{poster}"' if poster and not poster.endswith(".mp4") else ""
    cap = f"<figcaption>{esc(str(v['caption']))}</figcaption>" if v.get("caption") else ""
    label = esc(str(v.get("label") or v.get("caption") or "해석 영상"))
    return (f'<figure class="video"><video controls preload="metadata" playsinline{poster_attr} src="{src}" aria-label="{label}">'
            f'<a href="{src}">영상 받기</a></video>{cap}</figure>')


def _timeline(items) -> str:
    """경과: {when, text, tone: bad|good} 와 그 사이 간격 {gap: "사흘"}."""
    rows = []
    for it in _dicts(items):
        if it.get("gap"):
            rows.append(f'<li class="gap">{esc(str(it["gap"]))}</li>')
        elif it.get("text"):
            tone = f' class="{it["tone"]}"' if it.get("tone") in ("bad", "good") else ""
            when = f'<span class="when">{esc(str(it["when"]))}</span>' if it.get("when") else ""
            rows.append(f'<li{tone}>{when}<span class="what">{esc(str(it["text"]))}</span></li>')
    return f'<ol class="tl" aria-label="경과">{"".join(rows)}</ol>' if rows else ""


def _headline(c: dict) -> str:
    """머리 문장(headline, 없으면 제목). emphasis 의 구절은 민트로 — 이스케이프한 글에서 자리를 먼저 찾고 겹치지 않는 것만 감싼다."""
    text = esc(str(c.get("headline") or c["title"]).strip())
    spans: list[tuple[int, int]] = []
    for word in _texts(c.get("emphasis"))[:3]:
        mark = esc(word.strip())
        at = text.find(mark) if mark else -1
        if at >= 0 and all(at >= end or at + len(mark) <= start for start, end in spans):
            spans.append((at, at + len(mark)))
    out, pos = [], 0
    for start, end in sorted(spans):
        out += [text[pos:start], f"<em>{text[start:end]}</em>"]
        pos = end
    return "".join(out) + text[pos:]


def _hero(c: dict) -> str:
    cid = c["id"]
    name = f'<p class="name">{esc(str(c["title"]).strip())}</p>' if c.get("headline") else ""
    tags = [f"<li>{esc(str(c['hull']))}호선</li>"] if c.get("hull") else []
    if c.get("target"):
        tags.append(f"<li>{esc(str(c['target']))}</li>")
    tags.append('<li class="scope">관리자만 공개</li>')
    video = _video(cid, c.get("video"))
    about = (f'<div class="about">{name}<ul class="tags">{"".join(tags)}</ul>{_timeline(c.get("timeline"))}'
             '<div class="acts"><button type="button" class="btn ghost" data-copy>링크 복사</button></div></div>')
    back = '<svg width="8" height="12" viewBox="0 0 8 12" aria-hidden="true"><path d="M6.5 1.5 2 6l4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    return (f'<header class="c-hero"><div class="w"><a class="back" href="/cases">{back}문제 해결 사례 목록</a><h1 id="case-title">{_headline(c)}</h1>'
            f'<div class="row{"" if video else " solo"}">{about}{video}</div></div></header>')


def _others(items: list[dict], current: str) -> str:
    """사례 화면 아래: 최근 다른 사례 몇 건과 목록으로 가는 링크."""
    others = [it for it in items if it["id"] != current]
    if not others:
        return ""
    rows = []
    for it in others[:4]:
        hull = f'<span class="h">{esc(str(it["hull"]))}호선</span>' if it.get("hull") else ""
        rows.append(f'<li><a href="/cases/{esc(it["id"])}"><span class="d">{esc(it["date"])}</span>{hull}'
                    f'<span class="t">{esc(str(it.get("short") or it["title"]).strip())}</span></a></li>')
    return (f'<nav class="c-others" aria-labelledby="case-others"><h2 id="case-others">다른 사례</h2><ol>{"".join(rows)}</ol>'
            f'<p class="all"><a href="/cases">모든 사례 보기({len(items)}건)</a></p></nav>')


def _thumb(c: dict) -> str | None:
    """목록 그림: thumb → 영상 포스터 → 절의 첫 그림(비교 칸의 그림 포함)."""
    cid, video = c["id"], c.get("video") if isinstance(c.get("video"), dict) else {}
    names = [c.get("thumb"), video.get("poster")]
    for s in _dicts(c.get("sections")):
        names += [img.get("src") for img in _dicts(s.get("images"))]
        for col in _dicts(s.get("columns")):
            names += [img.get("src") for img in (col.get("image"), col.get("result")) if isinstance(img, dict)]
    return next((src for src in (_src(cid, n) for n in names) if src and not src.endswith(".mp4")), None)


def _key_metric(c: dict) -> str:
    """목록 카드의 대표 수치 한 줄: 이전과 이후가 모두 있는 첫 수치."""
    for m in _dicts(c.get("metrics")):
        if m.get("label") and m.get("before") and m.get("after"):
            unit = f' <span class="u">{esc(str(m["unit"]))}</span>' if m.get("unit") else ""
            chg = f'<span class="chg">{esc(str(m["change"]))}</span>' if m.get("change") else ""
            return (f'<p class="km"><span class="lb">{esc(str(m["label"]))}</span><span class="v"><span>{esc(str(m["before"]))}</span>'
                    f'<svg class="ar" width="14" height="10" viewBox="0 0 14 10" aria-hidden="true"><path d="M1 5h11M8.5 1.5 12 5l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg><span class="sr">에서</span><b>{esc(str(m["after"]))}</b>{unit}</span>{chg}</p>')
    return ""


def _card(c: dict) -> str:
    cid, thumb = c["id"], _thumb(c)
    play = (f'<span class="play"><svg width="9" height="10" viewBox="0 0 9 10" aria-hidden="true"><path d="M1 1.2v7.6L8 5z" fill="currentColor"/></svg>해석 영상</span>' if _video(cid, c.get("video")) else "")
    th = (f'<span class="th"><img src="{thumb}" alt="" loading="lazy" decoding="async">{play}</span>' if thumb
          else f'<span class="th none" aria-hidden="true"></span>')
    meta = [f'<span class="date">{esc(c["date"])}</span>']
    meta += [f'<span class="ctag">{esc(str(c["hull"]))}호선</span>'] if c.get("hull") else []
    meta += [f'<span class="ctag">{esc(str(c["target"]))}</span>'] if c.get("target") else []
    name = f'<p class="nm">{esc(str(c["title"]).strip())}</p>' if c.get("headline") else ""
    return (f'<li><a class="card" href="/cases/{esc(cid)}">{th}<div class="tx"><p class="cmeta">{"".join(meta)}</p>'
            f'<h3>{esc(str(c.get("headline") or c["title"]).strip())}</h3>{name}{_key_metric(c)}</div></a></li>')


def _index(items: list[dict], moved: str) -> str:
    """목록 화면(/cases): 해마다 묶은 사례 카드, 최근 것이 위. 사례가 쌓여도 같은 모양으로 늘어난다."""
    count = f"<li>사례 {len(items)}건</li>" if items else ""
    hero = (f'<header class="c-hero c-list-hero"><div class="w"><h1>Hi-TESS 문제 해결 사례</h1><p class="lead">{LEAD}</p>'
            f'<ul class="tags">{count}<li class="scope">관리자만 공개</li></ul></div></header>')
    if not items:
        return hero + f'<div class="w c-body">{moved}<p class="none">아직 올라온 사례가 없습니다.</p></div>'
    years = []
    for year, group in itertools.groupby(items, key=lambda it: it["date"][:4]):
        years.append(f'<section class="yr" aria-labelledby="y{year}"><h2 id="y{year}">{year}</h2>'
                     f'<ol class="clist">{"".join(_card(c) for c in group)}</ol></section>')
    return hero + f'<div class="w c-body">{moved}{"".join(years)}</div>'


def _end(c: dict) -> str:
    """끝맺음: 수행 조직, 보고일, 원자료. 회색 단서 문구로 끝내지 않는다."""
    rows = f'<div><dt>수행</dt><dd>{esc(str(c["by"]))}</dd></div>' if c.get("by") else ""
    rows += f'<div><dt>보고</dt><dd class="date">{esc(c["date"])}</dd></div>'
    link = c.get("logbook")
    act = (f'<a class="btn inv" href="/logbook{esc(link)}">LogBook 원자료 열기</a>'
           if isinstance(link, str) and APP_PATH.fullmatch(link) else "")
    return f'<footer class="c-end"><div class="w"><dl>{rows}</dl>{act}</div></footer>'


def _case(c: dict, items: list[dict]) -> str:
    lead = f'<p class="c-lead">{esc(str(c["summary"]))}</p>' if c.get("summary") else ""
    sections = "".join(_section(c["id"], s) for s in _dicts(c.get("sections")))
    return (f'<article aria-labelledby="case-title">{_hero(c)}'
            f'<div class="w c-body">{lead}{_result(c)}{sections}{_others(items, c["id"])}</div>{_end(c)}</article>')


STYLE = """<style>
main.cases{max-width:none;padding:0}
.cases .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.cases b,.cases strong{font-weight:600}
.cases h2{font-size:22px;line-height:1.35;letter-spacing:-.018em;text-wrap:balance}
.cases h3{font-size:15px;font-weight:600;color:var(--n-800)}
.cases .flow>*+*{margin-top:14px}
.cases .flow>:first-child{margin-top:0}
.cases .date{font-family:var(--mono);font-variant-numeric:tabular-nums}
.c-hero{padding:44px 0 52px;background:var(--navy-900);color:var(--on-navy)}
.c-hero ::selection,.c-end ::selection{background:var(--mint);color:var(--navy-900)}
.c-hero :focus-visible,.c-end :focus-visible{outline-color:var(--mint)}
.c-hero h1{max-width:25em;font-size:clamp(28px,2.75vw,40px);line-height:1.28;letter-spacing:-.025em;text-wrap:balance}
.c-hero h1 em{font-style:normal;color:var(--mint)}
.c-hero .row{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:48px;align-items:start;margin-top:32px}
.c-hero .row.solo{grid-template-columns:minmax(0,1fr)}
.c-hero .name{font-size:15px;line-height:1.55;color:var(--on-navy-muted)}
.c-hero .tags{display:flex;flex-wrap:wrap;gap:6px;list-style:none;margin:12px 0 0;padding:0}
.c-hero .name+.tags{margin-top:12px}
.c-hero .tags:first-child{margin-top:0}
.c-hero .tags li{display:inline-flex;align-items:center;height:22px;padding:0 8px;border-radius:4px;background:var(--navy-700);font-size:12.5px;font-weight:500}
.c-hero .tags .scope{background:none;box-shadow:inset 0 0 0 1px #4A6A97;color:var(--on-navy-muted)}
.c-hero .tl{list-style:none;margin:26px 0 0;padding:0}
.c-hero .tl li{position:relative;padding:0 0 16px 24px}
.c-hero .tl li:last-child{padding-bottom:0}
.c-hero .tl li::before{content:"";position:absolute;left:0;top:6px;width:9px;height:9px;border-radius:50%;background:var(--on-navy-muted)}
.c-hero .tl li.bad::before{background:#F8A59B}
.c-hero .tl li.good::before{background:var(--mint)}
.c-hero .tl li:not(:last-child)::after{content:"";position:absolute;left:4px;top:20px;bottom:-2px;width:1px;background:#4A6A97}
.c-hero .tl li.gap{font-size:13px;font-weight:600;color:var(--mint)}
.c-hero .tl li.gap::before{display:none}
.c-hero .tl li.gap::after{top:2px}
.c-hero .tl .when{display:block;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--on-navy-muted)}
.c-hero .tl .what{display:block;margin-top:1px;font-weight:500}
.c-hero .acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:26px}
.cases .btn{display:inline-flex;align-items:center;min-height:34px;padding:0 14px;border-radius:6px;font:inherit;font-size:14px;font-weight:600;text-decoration:none;cursor:pointer}
.cases .btn.inv{background:var(--n-0);color:var(--brand);border:1px solid var(--n-0)}
.cases .btn.inv:hover{background:var(--brand-subtle);border-color:var(--brand-subtle)}
.cases .btn.ghost{background:transparent;color:var(--on-navy);border:1px solid #4A6A97}
.cases .btn.ghost:hover{background:var(--navy-800);border-color:var(--on-navy-muted)}
.cases figure{margin:0}
.c-hero video{display:block;width:100%;aspect-ratio:16/9;border-radius:8px;background:#00183B;box-shadow:0 0 0 1px var(--navy-700)}
.c-hero figcaption{margin-top:10px;font-size:13px;line-height:1.5;color:var(--on-navy-muted)}
.c-body{padding-top:44px;padding-bottom:88px}
.c-hero .back{display:inline-flex;align-items:center;gap:8px;margin-bottom:20px;font-size:13.5px;font-weight:500;color:var(--on-navy-muted);text-decoration:none}
.c-hero .back:hover{color:var(--on-navy)}
.c-list-hero{padding:48px 0 44px}
.c-list-hero .lead{max-width:40em;margin-top:12px;font-size:16px;line-height:1.7;color:var(--on-navy-muted)}
.c-list-hero .tags{margin-top:22px}
.cases .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.yr+.yr{margin-top:56px}
.yr h2{padding-bottom:12px;border-bottom:1px solid var(--n-200);font-family:var(--mono);font-size:15px;font-weight:500;letter-spacing:0;color:var(--n-500)}
.clist{list-style:none;margin:0;padding:0}
.clist .card{display:grid;grid-template-columns:320px minmax(0,1fr);gap:32px;align-items:start;padding:28px 0;border-bottom:1px solid var(--n-200);color:inherit;text-decoration:none}
.clist .card:focus-visible{outline-offset:6px}
.clist .th{position:relative;display:block;aspect-ratio:16/9;border-radius:8px;overflow:hidden;background:var(--navy-900)}
.clist .th img{display:block;width:100%;height:100%;object-fit:cover;transition:transform .5s cubic-bezier(.16,1,.3,1)}
.clist .card:hover .th img{transform:scale(1.035)}
.clist .play{position:absolute;left:10px;bottom:10px;display:inline-flex;align-items:center;gap:7px;height:24px;padding:0 10px;border-radius:12px;background:rgb(0 24 59 / .85);color:var(--on-navy);font-size:12px;font-weight:600}
.clist .cmeta{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:13px;color:var(--n-500)}
.clist .cmeta .ctag{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--n-100);color:var(--n-700);font-size:12px;font-weight:600}
.clist h3{margin-top:10px;font-size:21px;line-height:1.42;letter-spacing:-.018em;color:var(--n-900);text-wrap:balance}
.clist .card:hover h3{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:.2em}
.clist .nm{margin-top:6px;font-size:14px;color:var(--n-600)}
.clist .km{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px;margin-top:18px;padding-top:14px;border-top:1px solid var(--n-150);font-size:13.5px;color:var(--n-600)}
.clist .km .v{display:inline-flex;align-items:center;gap:8px;color:var(--n-700);font-variant-numeric:tabular-nums}
.clist .km .v b{font-size:20px;letter-spacing:-.01em;color:var(--brand)}
.clist .km .ar{color:var(--n-600)}
.clist .km .chg{font-weight:600;color:var(--n-800)}
.c-others .all{margin-top:14px;font-size:14px}
.cases .none{margin-top:24px;color:var(--n-600)}
.cases .moved{margin-bottom:24px;padding:10px 12px;border-radius:6px;background:var(--warn-subtle);color:var(--warn);font-size:14px}
.c-lead{max-width:46em;font-size:17px;line-height:1.75;color:var(--n-800);text-wrap:pretty}
.c-result{margin-top:44px}
.gauges{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:32px 64px;margin-top:24px}
.gauges.one{grid-template-columns:minmax(0,1fr)}
.gauge .plot{display:grid;grid-template-columns:max-content minmax(0,1fr) max-content;gap:18px 16px;align-items:center;margin-top:14px}
.gauges:has(.lined) .plot{margin-top:40px}
.gauge .who{grid-column:1;font-size:13.5px;font-weight:500;color:var(--n-700)}
.gauge .track{grid-column:2;height:20px;border-radius:2px;background:var(--n-100)}
.gauge .track i{display:block;height:100%;min-width:2px;border-radius:2px;background:var(--n-500);transform-origin:left;animation:c-grow .9s cubic-bezier(.16,1,.3,1) .15s backwards}
.gauge .track.after i{background:var(--brand)}
.gauge .track.over i{background:var(--danger)}
.gauge .val{grid-column:3;display:flex;flex-direction:column;line-height:1.3}
.gauge .val .v{font-size:14px;color:var(--n-600);font-variant-numeric:tabular-nums}
.gauge .val b{font-size:26px;letter-spacing:-.02em;color:var(--n-900)}
.gauge .val.after b{color:var(--brand)}
.gauge .val.over b{color:var(--danger)}
.gauge .val .s{font-size:12.5px;color:var(--n-600)}
.gauge .lim{grid-column:2;grid-row:1/span 2;align-self:stretch;position:relative;pointer-events:none}
.gauge .lim::before{content:"";position:absolute;left:var(--x);top:-10px;bottom:-10px;border-left:1.5px solid var(--n-900)}
.gauge .lim span{position:absolute;left:var(--x);bottom:calc(100% + 14px);transform:translateX(-100%);white-space:nowrap;font-size:12.5px;font-weight:600;color:var(--n-800)}
.gauge .lim.lo span{transform:none}
.gauge .axis{grid-column:2;grid-row:3;display:flex;justify-content:space-between;margin-top:-6px;font-family:var(--mono);font-size:12px;color:var(--n-500)}
.gauge .sum{margin-top:14px;font-size:13.5px;color:var(--n-600)}
.gauge .sum b{margin-right:10px;color:var(--n-900)}
@keyframes c-grow{from{transform:scaleX(0)}}
.cases .sec,.c-others{margin-top:64px;padding-top:36px;border-top:1px solid var(--n-200)}
.cases .sec p{color:var(--n-700)}
.cases .sec ul{margin-bottom:0;padding-left:20px;color:var(--n-700)}
.cases .sec ul li+li{margin-top:6px}
.cases .sec .intro{max-width:46em;margin-top:12px}
.cases .sec.txt{display:grid;grid-template-columns:240px minmax(0,1fr);gap:16px 40px}
.cases .sec.txt .in{min-width:0}
.cases .sec.txt .in.fig{display:grid;grid-template-columns:minmax(0,1fr) 240px;gap:32px;align-items:start}
.cases .pill{display:flex;align-items:center;gap:6px;width:max-content;height:22px;margin-top:10px;padding:0 9px;border-radius:11px;background:var(--warn-subtle);color:var(--warn);font-size:12.5px;font-weight:600;line-height:1;letter-spacing:0}
.cases .pill i{width:6px;height:6px;border-radius:50%;background:currentColor}
.cases .facts{display:grid;grid-template-columns:minmax(88px,max-content) minmax(0,1fr);gap:8px 20px;margin-bottom:0}
.cases .facts dt{font-weight:600;color:var(--n-800)}
.cases .facts dd{margin:0;color:var(--n-700)}
.cases .steps{list-style:none;margin-bottom:0;padding:0;counter-reset:s}
.cases .steps li{counter-increment:s;position:relative;padding-left:34px;color:var(--n-800)}
.cases .steps li+li{margin-top:12px}
.cases .steps li::before{content:counter(s);position:absolute;left:0;top:1px;width:22px;height:22px;border-radius:50%;background:var(--brand-subtle);color:var(--brand);font-size:12.5px;font-weight:600;line-height:22px;text-align:center;font-variant-numeric:tabular-nums}
.cases .note{font-size:13.5px;color:var(--n-600)}
.cases .sec figure a{display:block;border:1px solid var(--n-200);border-radius:6px;overflow:hidden;background:var(--n-50);cursor:zoom-in}
.cases .sec figure a:hover{border-color:var(--n-300)}
.cases .sec figure img{display:block;width:100%;height:auto}
.cases .sec figcaption{margin-top:8px;font-size:13px;line-height:1.5;color:var(--n-600)}
.cases .sec figcaption b{margin-right:8px;color:var(--n-900)}
.cases .figs{display:grid;gap:16px;margin-top:24px}
.cases .figs.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.cases .pair{display:grid;grid-template-columns:repeat(var(--n,2),minmax(0,1fr));gap:20px;margin-top:24px}
.cases .pair figure a{aspect-ratio:3/2}
.cases .pair figure img{height:100%;object-fit:cover}
.cases .pair figure.contain img{object-fit:contain}
.cases .cmp{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto auto;row-gap:22px;margin-top:28px}
.cases .cmp .col{display:grid;grid-row:span 2;grid-template-rows:subgrid;min-width:0;padding:0 32px}
.cases .cmp .top.pic{display:grid;grid-template-columns:200px minmax(0,1fr);gap:24px;align-items:start}
.cases .cmp .res figure a{aspect-ratio:21/10}
.cases .cmp .res figure img{height:100%;object-fit:contain}
.cases .cmp .col:first-child{padding-left:0;border-right:1px solid var(--n-200)}
.cases .cmp .col:last-child{padding-right:0}
.cases .cmp h3{display:flex;align-items:center;gap:8px;font-size:17px;color:var(--n-900)}
.cases .cmp h3 i{flex:none;width:10px;height:10px;border-radius:2px;background:var(--n-500)}
.cases .cmp .before h3 i{background:var(--danger)}
.cases .cmp .after h3 i{background:var(--brand)}
.cases .cmp .sub{margin-top:6px;font-weight:600;color:var(--n-800)}
.cases .cmp .facts{padding-top:14px;border-top:1px solid var(--n-200);font-size:14px}
.c-others ol{list-style:none;margin:10px 0 0;padding:0}
.c-others a{display:flex;align-items:baseline;gap:16px;padding:12px 0;border-bottom:1px solid var(--n-200);color:var(--n-900);text-decoration:none}
.c-others a:hover .t{text-decoration:underline;text-underline-offset:.22em}
.c-others .d{font-family:var(--mono);font-size:13px;color:var(--n-500)}
.c-others .h{font-size:13px;font-weight:600;color:var(--brand)}
.c-others .t{font-weight:500}
.c-end{background:var(--navy-900);color:var(--on-navy)}
.c-end .w{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px 32px;padding-top:26px;padding-bottom:26px}
.c-end dl{display:flex;flex-wrap:wrap;gap:6px 40px;margin:0}
.c-end dl div{display:flex;align-items:baseline;gap:10px}
.c-end dt{font-size:13px;color:var(--on-navy-muted)}
.c-end dd{margin:0;font-weight:500}
@media (max-width:900px){.clist .card{grid-template-columns:240px minmax(0,1fr);gap:20px}.c-hero .row,.gauges,.cases .sec.txt,.cases .cmp{grid-template-columns:minmax(0,1fr)}.c-hero .row{gap:28px}
  .cases .cmp .col{padding:0}.cases .cmp .col:first-child{margin-bottom:24px;padding-bottom:24px;border-right:0;border-bottom:1px solid var(--n-200)}}
@media (max-width:640px){.clist .card{grid-template-columns:minmax(0,1fr)}.cases .w{padding-left:16px;padding-right:16px}.cases .pair,.cases .figs.two,.cases .sec.txt .in.fig,.cases .cmp .top.pic{grid-template-columns:minmax(0,1fr)}}
@media (prefers-reduced-motion:reduce){.gauge .track i{animation:none}.clist .th img{transition:none}}
</style>"""


def render(items: list[dict], case_id: str, font: str = "", user: dict | None = None) -> tuple[bytes, str]:
    """(페이지, 실제로 보인 사례 id). id 가 없으면 목록, 없는 id 면 목록을 보이며 알린다."""
    from . import views

    case = next((it for it in items if it["id"] == case_id), None) if case_id else None
    if case is None:
        moved = ('<p class="moved" role="status">찾는 사례가 없어 목록을 보여 줍니다. 주소가 바뀌었거나 내린 사례일 수 있습니다.</p>'
                 if case_id else "")
        page = views.shell("문제 해결 사례", STYLE + _index(items, moved), font, here="/cases", user=user)
        return page.replace(MAIN, MAIN_CASES, 1), ""
    page = views.shell(f'{str(case["title"]).strip()} - 문제 해결 사례', STYLE + _case(case, items), font,
                       here="/cases", user=user, script=lb_updates.SCRIPT)
    return page.replace(MAIN, MAIN_CASES, 1), case["id"]
