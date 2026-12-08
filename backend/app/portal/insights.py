"""Hi-TESS 사용 통계(계획 84 3단계) — hitess.hd.com/insights, WorkBench 관리자만.

WorkBench(9091)와 LogBook(9095)이 145 안에서만 내주는 사용 합계(/api/system/usage-summary)를 모아
한 화면에 그린다. 두 합계 모두 사번, 이름, IP 없이 숫자만 온다(3명 미만 부서는 '그 밖').
메인 페이지 접속 숫자(Stats)는 /stats 와 같은 것을 한 칸으로만 보이고 자세한 것은 /stats 로 보낸다.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import date, timedelta

from . import views
from .views import esc

SOURCES = (("workbench", "WorkBench", "http://127.0.0.1:9091/api/system/usage-summary"),
           ("logbook", "LogBook", "http://127.0.0.1:9095/api/system/usage-summary"))
PERIODS = (30, 90, 365)
TIMEOUT = 8.0
CACHE_OK_SEC = 60          # 같은 기간을 1분 안에 다시 열면 받아 둔 것을 쓴다
CACHE_FAIL_SEC = 10
FAIL_RATE_FLAG = 0.2       # 실패율 20% 이상, 실행 20건 이상이면 '살펴볼 것'
FAIL_RUNS_FLAG = 20
TOP_PROGRAMS = 12
WEEKDAYS = "월화수목금토일"
EMPTY = '<p class="empty">기록 없음</p>'

_cache: dict = {}
_lock = threading.Lock()


def fetch(url: str, days: int, timeout: float = TIMEOUT) -> tuple[dict | None, str]:
    """→ (합계, '') | (None, 까닭)."""
    try:
        with urllib.request.urlopen(f"{url}?days={days}", timeout=timeout) as resp:
            data = json.loads(resp.read(8_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}" + (" (이 서버 버전에는 합계 주소가 없습니다)" if exc.code == 404 else "")
    except Exception:  # noqa: BLE001 — 꺼져 있거나 시간 초과
        return None, "응답 없음"
    return (data, "") if isinstance(data, dict) else (None, "응답 모양이 다릅니다")


def collect(days: int, sources=None, now: float | None = None) -> dict:
    """두 서버의 합계를 동시에 받는다 → {키: (합계 | None, 까닭)}."""
    sources = SOURCES if sources is None else sources
    now = time.time() if now is None else now
    key = (days, tuple(url for _, _, url in sources))
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < hit[2]:
            return hit[1]
    out: dict = {}

    def one(k, url):
        out[k] = fetch(url, days)

    threads = [threading.Thread(target=one, args=(k, url), daemon=True) for k, _, url in sources]
    for t in threads:
        t.start()
    for t in threads:
        t.join(TIMEOUT + 1)
    res = {k: out.get(k, (None, "응답 없음")) for k, _, _ in sources}
    ttl = CACHE_OK_SEC if all(v[0] is not None for v in res.values()) else CACHE_FAIL_SEC
    with _lock:
        _cache[key] = (now, res, ttl)
    return res


def clear_cache() -> None:
    with _lock:
        _cache.clear()


# ── 숫자 정리 ─────────────────────────────────────────────────────
def _ver(v: str) -> tuple:
    out = []
    for part in str(v).split("."):
        out.append(int(part) if part.isdigit() else -1)
    return tuple(out)


def _pct(a: int, b: int) -> str:
    return f"{round(a / b * 100)}%" if b else "-"


def _n(v) -> str:
    if v is None:
        return "-"
    return f"{v:,}" if isinstance(v, int) else f"{v:,.1f}"


def _days(today: date, days: int, since: str | None, by_day: dict) -> list[dict]:
    """기간의 모든 날(빈 날은 0). 첫 기록 전의 날은 before."""
    rows = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        key = d.isoformat()
        rows.append({"date": key, "wd": WEEKDAYS[d.weekday()], "weekend": d.weekday() >= 5, "today": i == 0,
                     "before": not since or key < since, "row": by_day.get(key) or {}})
    return rows


def _chart(rows: list[dict], value, tip, *, label: str, unit: str, fail=None, cid: str) -> str:
    """접속 통계(/stats)의 막대 부품(.plot/.col)을 그대로 쓴다. fail 이 있으면 막대 위쪽을 실패 몫으로 칠한다."""
    n = len(rows)
    peak = max([value(r) for r in rows if not r["before"]] + [0])
    top = max(peak, 1)
    cols, axis = [], []
    for i, r in enumerate(rows):
        cls = "col" + (" we" if r["weekend"] and n <= 90 else "") + (" today" if r["today"] else "") + (" before" if r["before"] else "")
        v = value(r)
        if r["before"]:
            bar, t = "<b></b>", f'{r["date"][5:]}({r["wd"]}) 기록 전'
        else:
            t = tip(r) + (" (집계 중)" if r["today"] else "")
            h = round(v / top * 100, 1)
            if not v:
                bar = '<b class="z"></b>'
            elif fail:
                f = min(fail(r), v)
                bar = (f'<span class="stk" style="height:{h}%">' + (f'<i class="f" style="flex:{f}"></i>' if f else "")
                       + f'<i class="s" style="flex:{v - f}"></i></span>' if v - f else
                       f'<span class="stk" style="height:{h}%"><i class="f" style="flex:1"></i></span>')
            else:
                bar = f'<b style="height:{h}%"></b>'
        cols.append(f'<div class="{cls}" data-tip="{esc(t)}">{bar}</div>')
        near_end = n - 1 - i < (3 if n <= 30 else max(8, n // 12)) and not r["today"]
        marked = (i == 0 or r["wd"] == "월" or r["today"]) if n <= 30 else (i == 0 or r["today"] or r["date"].endswith("-01"))
        axis.append(f'<span>{r["date"][5:].replace("-", "/") if marked and not near_end else ""}</span>')
    aria = f"{label}. 가장 많은 날 {peak}{unit}."
    return (f'<div class="chart" id="{cid}" role="img" aria-label="{esc(aria)}" style="--n:{n}">'
            f'<div class="plot" style="--n:{n}"><span class="gl" style="bottom:100%"><i>{peak:,}{unit}</i></span>{"".join(cols)}</div>'
            f'<div class="axis" aria-hidden="true">{"".join(axis)}</div></div>')


def _bars(items: Sequence[tuple[str, str, float, str]], cls: str = "") -> str:
    """(이름, 작은 설명, 값, 값 글자) 목록 → 접속 통계의 가로 막대 줄(.doors li)."""
    top = max([v for _, _, v, _ in items] + [0]) or 1
    lis = "".join(
        f'<li class="{"zero" if not v else ""}"><span class="nm">{name}{f"<small>{small}</small>" if small else ""}</span>'
        f'<span class="trk" aria-hidden="true"><b style="width:{round(v / top * 100, 1)}%"></b></span><span class="v">{vt}</span></li>'
        for name, small, v, vt in items)
    return f'<ul class="{cls}">{lis}</ul>'


def _src_chip(name: str, state: tuple) -> str:
    data, why = state
    if data is not None:
        return f'<span class="src ok"><i aria-hidden="true"></i>{name} 받음</span>'
    return f'<span class="src bad"><i aria-hidden="true"></i>{name} {esc(why)}</span>'


def _months(wb: dict | None, lb: dict | None) -> str:
    wm = {m["month"]: m for m in (wb or {}).get("months") or []}
    lm = {m["month"]: m for m in (lb or {}).get("months") or []}
    months = sorted(set(wm) | set(lm), reverse=True)[:12]
    if not months:
        return '<p class="empty">아직 달마다 셀 기록이 없습니다.</p>'

    def cells(m):
        if not m:
            return '<td class="n n0">-</td><td class="n n0">-</td><td class="n n0">-</td>'
        ret = (f'{m["returned"]:,}<small>{_pct(m["returned"], m["prev_active"])}</small>' if m["prev_active"] else '<span class="n0">-</span>')
        return f'<td class="n">{m["active"]:,}</td><td class="n">{m["new"]:,}</td><td class="n">{ret}</td>'

    body = "".join(f'<tr><th scope="row"><span class="d">{esc(m)}</span></th>{cells(wm.get(m))}{cells(lm.get(m))}</tr>' for m in months)
    return ('<div class="tbl" tabindex="0" role="region" aria-label="달마다 쓴 사람 표"><table>'
            '<caption>재방문은 바로 앞 달에도 쓴 사람이고, 작은 글자는 앞 달 사람 가운데 다시 온 비율입니다.</caption>'
            '<thead><tr><th scope="col" rowspan="2">달</th><th scope="colgroup" colspan="3" class="grp">WorkBench</th>'
            '<th scope="colgroup" colspan="3" class="grp">LogBook</th></tr>'
            '<tr><th scope="col">쓴 사람</th><th scope="col">처음 온 사람</th><th scope="col">재방문</th>'
            '<th scope="col">쓴 사람</th><th scope="col">처음 온 사람</th><th scope="col">재방문</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def _departments(wb: dict | None, lb: dict | None) -> str:
    rows: dict[str, dict] = {}
    for d in (wb or {}).get("departments") or []:
        rows.setdefault(d["department"], {})["wb"] = d
    for d in (lb or {}).get("departments") or []:
        rows.setdefault(d["department"], {})["lb"] = d
    if not rows:
        return '<p class="empty">아직 부서별로 셀 기록이 없습니다.</p>'
    other = "그 밖"
    names = sorted(rows, key=lambda k: (k == other, -(rows[k].get("wb") or {}).get("users", 0), -(rows[k].get("lb") or {}).get("users", 0), k))

    def num(v):
        return f'<td class="n">{v:,}</td>' if v else '<td class="n n0">-</td>'

    body = "".join(
        f'<tr><th scope="row">{esc(k)}</th>{num((rows[k].get("wb") or {}).get("users", 0))}{num((rows[k].get("wb") or {}).get("runs", 0))}'
        f'{num((rows[k].get("lb") or {}).get("users", 0))}{num((rows[k].get("lb") or {}).get("events", 0))}</tr>'
        for k in names)
    mn = (wb or lb or {}).get("min_dept_users", 3)
    return ('<div class="tbl" tabindex="0" role="region" aria-label="부서별 표"><table>'
            f'<caption>기간 안에 쓴 사람 수. {mn}명보다 적은 부서는 한 사람이 드러나지 않게 &#39;그 밖&#39;으로 묶었습니다.</caption>'
            '<thead><tr><th scope="col">부서</th><th scope="col">WorkBench 사람</th><th scope="col">해석 실행</th>'
            '<th scope="col">LogBook 사람</th><th scope="col">LogBook 동작</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def model_checks(wb: dict | None, today: date) -> list[str]:
    """'살펴볼 것' 문장(HTML). 숫자만으로 판단할 수 있는 것만."""
    out = []
    if not wb:
        return out
    risky = [p for p in wb.get("programs") or [] if p["runs"] >= FAIL_RUNS_FLAG and p["failed"] / p["runs"] >= FAIL_RATE_FLAG]
    for p in sorted(risky, key=lambda p: -p["failed"] / p["runs"])[:4]:
        out.append(f'<b>{esc(p["program"])}</b> 실패 <span class="num">{p["failed"]:,}/{p["runs"]:,}건({_pct(p["failed"], p["runs"])})</span>, '
                   f'사람 <span class="num">{p["users"]}</span>명')
    errs = {e["day"]: e["n"] for e in wb.get("client_errors") or []}
    t = errs.get(today.isoformat(), 0)
    past = [errs.get((today - timedelta(days=i)).isoformat(), 0) for i in range(1, 30)]
    avg = sum(past) / len(past)
    if t >= 5 and t >= 3 * max(avg, 1):
        out.append(f'오늘 클라이언트 오류 <span class="num">{t}</span>건, 지난 29일 하루 평균 <span class="num">{avg:.1f}</span>건. '
                   'WorkBench 관리 화면의 활동 기록(CLIENT_ERROR)에서 내용을 봅니다')
    vers = wb.get("versions") or []
    if vers:
        latest = max(vers, key=lambda v: _ver(v["version"]))
        total = sum(v["users"] for v in vers)
        out.append(f'최신 <b>{esc(latest["version"])}</b> 을 쓰는 사람 <span class="num">{latest["users"]}/{total}</span>명'
                   f'({_pct(latest["users"], total)}). 사람마다 기간 안 마지막 접속의 버전입니다')
    return out


STYLE = """<style>
.ins-src{display:flex;flex-wrap:wrap;gap:6px 8px;margin-top:12px}
.src{display:inline-flex;align-items:center;gap:6px;height:24px;padding:0 9px;border-radius:12px;font-size:12.5px;font-weight:500;border:1px solid var(--n-200);color:var(--n-700);background:var(--n-0)}
.src i{width:7px;height:7px;border-radius:50%;background:var(--ok)}
.src.bad{border-color:var(--err-line,#F4C7C1);background:var(--err-bg,#FDEEEC);color:var(--err,#B42318)}
.src.bad i{background:currentColor}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-top:28px}
.kpi{padding:18px 20px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.kpi h2{font-size:14px;font-weight:600;color:var(--n-800)}
.kpi dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 12px;margin:14px 0 0}
.kpi dt{grid-row:2;font-size:12.5px;color:var(--n-500)}
.kpi dd{grid-row:1;margin:0;font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:26px;font-weight:600;color:var(--n-900);line-height:1.2}
.kpi dd small{margin-left:2px;font-size:13px;font-weight:500;color:var(--n-500)}
.kpi p{margin-top:12px;font-size:13px;line-height:1.6;color:var(--n-600)}
.kpi p .num,.checks .num{font-family:var(--mono);font-variant-numeric:tabular-nums}
.kpi.off dd{color:var(--n-400)}
.checks{list-style:none;margin:14px 0 0;padding:0}
.checks li{position:relative;padding:9px 0 9px 22px;border-bottom:1px solid var(--n-100);font-size:14px;line-height:1.6;color:var(--n-700)}
.checks li::before{content:"";position:absolute;left:4px;top:17px;width:8px;height:8px;border-radius:50%;background:var(--warn,#A34A07)}
.checks li b{color:var(--n-900);font-weight:600}
.checks li.none::before{background:var(--ok)}
.stk{display:flex;flex-direction:column;gap:2px;width:100%;max-width:28px}
.stk i{display:block;min-height:2px}
.stk i:first-child{border-radius:4px 4px 0 0}
.stk .s{background:var(--navy-700)}
.stk .f{background:var(--err,#B42318)}
.col:hover .stk .s{background:var(--brand-hover)}
.col.today .stk .s{background:repeating-linear-gradient(135deg,var(--navy-700) 0 3px,#6E86AB 3px 6px)}
.legend .k-ok{background:var(--navy-700)}
.legend .k-fail{background:var(--err,#B42318)}
.pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 48px}
.pair h3{margin-top:20px;font-size:13.5px;font-weight:600;color:var(--n-700)}
.pair .sub{margin-top:2px}
.ins .doors ul{margin-top:12px}
.ins .doors li{grid-template-columns:minmax(150px,16em) minmax(0,1fr) 5em;min-height:40px;padding:3px 0}
.pill{display:inline-flex;align-items:center;height:20px;margin-left:6px;padding:0 7px;border-radius:10px;font-size:11.5px;font-weight:600;background:var(--warn-subtle,#FDF3E7);color:var(--warn,#A34A07);vertical-align:1px}
.tbl th.grp{text-align:center;border-left:1px solid var(--n-200)}
.tbl td small{margin-left:6px;font-size:11.5px;color:var(--n-500)}
.empty{margin-top:14px;font-size:13.5px;color:var(--n-500)}
@media (max-width:1100px){.kpis{grid-template-columns:1fr}.pair{grid-template-columns:1fr}}
</style>"""


def render(data: dict, days: int, font: str = "", user: dict | None = None, portal: dict | None = None,
           today: date | None = None) -> bytes:
    wb_state, lb_state = data.get("workbench", (None, "응답 없음")), data.get("logbook", (None, "응답 없음"))
    wb, lb = wb_state[0], lb_state[0]
    today = today or date.fromisoformat((wb or lb or {}).get("today") or date.today().isoformat())
    seg = "".join(f'<a href="/insights{"" if d == 30 else f"?days={d}"}"{" aria-current=page" if d == days else ""}>최근 {d}일</a>'
                  for d in PERIODS)

    # 머리: 판단 문장과 받은 곳
    parts = []
    if wb:
        a = wb["active"]
        parts.append(f'WorkBench 는 최근 30일 <b><span class="num">{a["d30"]:,}</span>명</b>이 썼고 오늘은 <span class="num">{a["d1"]:,}</span>명입니다.')
    if lb:
        a = lb["active"]
        if lb.get("since"):
            parts.append(f'LogBook 은 최근 30일 <b><span class="num">{a["d30"]:,}</span>명</b>, 오늘 <span class="num">{a["d1"]:,}</span>명입니다.')
        else:
            parts.append("LogBook 은 사용 기록을 모으기 시작했고 아직 센 날이 없습니다.")
    summary = " ".join(parts) or "두 서버 모두에서 합계를 받지 못했습니다."
    head = (f'<div class="st-head"><div><h1>사용 통계</h1><p class="st-sum">{summary}</p>'
            f'<div class="ins-src">{_src_chip("WorkBench", wb_state)}{_src_chip("LogBook", lb_state)}</div></div>'
            f'<nav class="seg" aria-label="기간">{seg}</nav></div>')

    # 숫자 세 칸
    def kpi(name, s, note):
        if not s:
            return (f'<section class="kpi off"><h2>{name}</h2><dl><dd>-</dd><dt>오늘</dt><dd>-</dd><dt>7일</dt><dd>-</dd><dt>30일</dt></dl>'
                    f'<p>합계를 받지 못했습니다.</p></section>')
        a = s["active"]
        return (f'<section class="kpi"><h2>{name}</h2><dl>'
                f'<dd>{a["d1"]:,}<small>명</small></dd><dt>오늘</dt><dd>{a["d7"]:,}<small>명</small></dd><dt>최근 7일</dt>'
                f'<dd>{a["d30"]:,}<small>명</small></dd><dt>최근 30일</dt></dl><p>{note}</p></section>')

    def month_note(s, what):
        ms = s.get("months") or [] if s else []
        if not ms:
            return f"{what} 기록이 쌓이면 달마다 처음 온 사람과 재방문이 보입니다."
        cur = ms[-1]
        return (f'이번 달 <span class="num">{cur["active"]:,}</span>명, 처음 온 사람 <span class="num">{cur["new"]:,}</span>명. '
                f'기록은 <span class="num">{esc(s.get("since") or "")}</span> 부터.')

    if portal and portal.get("first"):
        pv = (f'<section class="kpi"><h2>메인 페이지</h2><dl><dd>{portal["today_visitors"]:,}<small>대</small></dd><dt>오늘 PC</dt>'
              f'<dd>{_n(portal["avg_last7"])}<small>대</small></dd><dt>7일 하루 평균</dt>'
              f'<dd>{_n(portal["avg_period"])}<small>대</small></dd><dt>30일 하루 평균</dt></dl>'
              f'<p>hitess.hd.com 을 연 서로 다른 PC(하루 안에서만 가림). <a href="/stats">접속 통계 자세히</a></p></section>')
    else:
        pv = '<section class="kpi off"><h2>메인 페이지</h2><dl><dd>-</dd><dt>오늘 PC</dt><dd>-</dd><dt>7일</dt><dd>-</dd><dt>30일</dt></dl><p><a href="/stats">접속 통계</a></p></section>'
    kpis = f'<div class="kpis">{kpi("WorkBench", wb, month_note(wb, "WorkBench"))}{kpi("LogBook", lb, month_note(lb, "LogBook"))}{pv}</div>'

    # 살펴볼 것
    checks = model_checks(wb, today)
    lis = "".join(f"<li>{c}</li>" for c in checks) or '<li class="none">숫자로 걸리는 것이 없습니다.</li>'
    check_sec = (f'<section class="st-sec" aria-labelledby="chk-title"><header><h2 id="chk-title">살펴볼 것</h2>'
                 f'<p class="sub">실패율 {round(FAIL_RATE_FLAG * 100)}% 이상(실행 {FAIL_RUNS_FLAG}건 이상), 평소의 3배를 넘은 오늘 오류, 최신 버전 비율</p></header>'
                 f'<ul class="checks">{lis}</ul></section>')

    # 날마다 쓴 사람
    wb_day = {r["day"]: r for r in (wb or {}).get("series") or []}
    lb_day = {r["day"]: r for r in (lb or {}).get("series") or []}
    wb_rows = _days(today, days, (wb or {}).get("since"), wb_day)
    lb_rows = _days(today, days, (lb or {}).get("since"), lb_day)

    def people_tip(r):
        return f'{r["date"][5:]}({r["wd"]}) {r["row"].get("active", 0)}명'

    def lb_tip(r):
        k = r["row"].get("kinds") or {}
        extra = ", ".join(f'{lab} {k.get(key, 0)}' for key, lab in (("search", "검색"), ("entry_open", "자료 열기"), ("download", "받기")) if k.get(key))
        return people_tip(r) + (f", {extra}" if extra else "")

    active = lambda r: int(r["row"].get("active", 0))   # noqa: E731
    lb_note = ("" if (lb or {}).get("since") else ' <span class="pill">기록 모으는 중</span>')
    people = (f'<section class="st-sec" aria-labelledby="ppl-title"><header><h2 id="ppl-title">날마다 쓴 사람</h2>'
              f'<p class="sub">WorkBench 는 접속하거나 해석을 돌린 사람, LogBook 은 로그인해 화면을 연 사람. 개발자 계정은 뺐습니다.</p></header>'
              f'<div class="pair"><div><h3>WorkBench</h3>{_chart(wb_rows, active, people_tip, label="WorkBench 날마다 쓴 사람", unit="명", cid="c-wb")}</div>'
              f'<div><h3>LogBook{lb_note}</h3>{_chart(lb_rows, active, lb_tip, label="LogBook 날마다 쓴 사람", unit="명", cid="c-lb")}</div></div>'
              '<p class="legend" aria-hidden="true"><span><i class="k-today"></i>오늘(집계 중)</span><span><i class="k-we"></i>주말</span></p></section>')

    # WorkBench 해석 실행
    runs = lambda r: int(r["row"].get("runs", 0))       # noqa: E731
    failed = lambda r: int(r["row"].get("failed", 0))   # noqa: E731
    total_runs = sum(runs(r) for r in wb_rows)
    total_fail = sum(failed(r) for r in wb_rows)
    progs = (wb or {}).get("programs") or []
    items = []
    for p in progs[:TOP_PROGRAMS]:
        rate = p["failed"] / p["runs"] if p["runs"] else 0
        flag = f'<span class="pill">실패 {_pct(p["failed"], p["runs"])}</span>' if p["runs"] >= FAIL_RUNS_FLAG and rate >= FAIL_RATE_FLAG else ""
        med = f', 걸린 시간 중앙 {p["median_seconds"]:,}초' if p.get("median_seconds") is not None else ""
        items.append((esc(p["program"]) + flag, f'{p["users"]}명, 실패 {p["failed"]:,}건{med}', p["runs"], f'{p["runs"]:,}'))
    rest = progs[TOP_PROGRAMS:]
    if rest:
        n = sum(p["runs"] for p in rest)
        items.append((f"그 밖 {len(rest)}개 프로그램", "", n, f"{n:,}"))
    prog_list = _bars(items) if items else '<p class="empty">기간 안 해석 실행이 없습니다.</p>'
    run_sec = (f'<section class="st-sec" aria-labelledby="run-title"><header><h2 id="run-title">WorkBench 해석 실행</h2>'
               f'<p class="sub">기간 합계 <span class="num">{total_runs:,}</span>건, 실패 <span class="num">{total_fail:,}</span>건({_pct(total_fail, total_runs)}). 샘플 실행은 뺐습니다.</p></header>'
               + (_chart(wb_rows, runs, lambda r: f'{r["date"][5:]}({r["wd"]}) 실행 {runs(r)}건, 실패 {failed(r)}건',
                         label="WorkBench 날마다 해석 실행", unit="건", fail=failed, cid="c-run") if wb else "")
               + '<p class="legend" aria-hidden="true"><span><i class="k-ok"></i>실행</span><span><i class="k-fail"></i>실패</span></p>'
               f'<div class="doors"><h3>프로그램별(권상 세부 검토는 부모 App 으로 합침)</h3>{prog_list}</div></section>')

    # 화면과 버전, 오류
    pages = (wb or {}).get("pages") or []
    page_list = _bars([(esc(p["page"]), "", p["hours"], f'{p["hours"]:,.1f}시간') for p in pages[:10]]) if pages else '<p class="empty">기록 없음</p>'
    vers = sorted((wb or {}).get("versions") or [], key=lambda v: _ver(v["version"]), reverse=True)
    vitems = [(esc(v["version"]), "", v["users"], f'{v["users"]}명') for v in vers[:6]]
    if len(vers) > 6:
        n = sum(v["users"] for v in vers[6:])
        vitems.append((f"그 밖 {len(vers) - 6}개 버전", "", n, f"{n}명"))
    ver_list = _bars(vitems) if vitems else '<p class="empty">기록 없음</p>'
    use_sec = (f'<section class="st-sec ins-grid" aria-labelledby="use-title"><header><h2 id="use-title">WorkBench 화면과 버전</h2>'
               f'<p class="sub">세션 <span class="num">{((wb or {}).get("sessions") or {}).get("count", 0):,}</span>개, '
               f'활동 시간 합계 <span class="num">{_n(((wb or {}).get("sessions") or {}).get("active_hours"))}</span>시간, '
               f'세션 하나의 활동 시간 중앙 <span class="num">{_n(((wb or {}).get("sessions") or {}).get("median_active_minutes"))}</span>분</p></header>'
               f'<div class="pair"><div class="doors"><h3>화면별 활동 시간(위 10개)</h3>{page_list}</div>'
               f'<div class="doors"><h3>쓰는 버전(사람마다 마지막 접속, 새 버전이 위)</h3>{ver_list}</div></div></section>')

    err_rows = _days(today, 30, (today - timedelta(days=29)).isoformat(), {e["day"]: {"n": e["n"]} for e in (wb or {}).get("client_errors") or []})
    err_sec = (f'<section class="st-sec" aria-labelledby="err-title"><header><h2 id="err-title">WorkBench 클라이언트 오류</h2>'
               f'<p class="sub">최근 30일(활동 기록 보관 기간). 내용은 WorkBench 관리 화면의 활동 기록에서 봅니다.</p></header>'
               + (_chart(err_rows, lambda r: int(r["row"].get("n", 0)), lambda r: f'{r["date"][5:]}({r["wd"]}) 오류 {r["row"].get("n", 0)}건',
                         label="WorkBench 날마다 클라이언트 오류", unit="건", cid="c-err") if wb else '<p class="empty">합계를 받지 못했습니다.</p>')
               + '</section>')

    # LogBook 활동
    if lb:
        kinds = lb.get("kinds") or {}
        sums = {k: 0 for k in kinds}
        for r in lb.get("series") or []:
            for k, v in (r.get("kinds") or {}).items():
                sums[k] = sums.get(k, 0) + int(v)
        kitems = [(esc(kinds.get(k, k)), "", sums.get(k, 0), f'{sums.get(k, 0):,}') for k in kinds if k != "visit"]
        conf = lb.get("confirmed_monthly") or []
        citems = [(esc(c["month"]), "", c["n"], f'{c["n"]:,}건') for c in conf[-6:]]
        exports = sum(e["n"] for e in lb.get("wb_exports") or [])
        lb_sec = (f'<section class="st-sec" aria-labelledby="lb-title"><header><h2 id="lb-title">LogBook 활동</h2>'
                  f'<p class="sub">확정 자료 모두 <span class="num">{int(lb.get("entries_total") or 0):,}</span>건, '
                  f'기간 안 WorkBench 로 보낸 파일 <span class="num">{exports:,}</span>건</p></header>'
                  f'<div class="pair"><div class="doors"><h3>기간 안 동작 횟수' + ("" if lb.get("since") else " (기록 모으는 중)") + f'</h3>{_bars(kitems)}</div>'
                  f'<div class="doors"><h3>달마다 확정한 자료(최근 6달)</h3>{_bars(citems) if citems else EMPTY}</div></div></section>')
    else:
        lb_sec = ""

    month_sec = (f'<section class="st-sec" aria-labelledby="mon-title"><header><h2 id="mon-title">달마다 쓴 사람</h2>'
                 f'<p class="sub">최근 12달, 최근 달이 위</p></header>{_months(wb, lb)}</section>')
    dept_sec = (f'<section class="st-sec" aria-labelledby="dep-title"><header><h2 id="dep-title">부서별</h2>'
                f'<p class="sub">최근 {days}일</p></header>{_departments(wb, lb)}</section>')
    notes = ('<ul class="notes"><li>두 서버가 145 안에서만 내주는 합계를 모은 것입니다. 사번, 이름, IP, PC 이름은 받지 않습니다.</li>'
             '<li>WorkBench 의 쓴 사람은 그날 접속 세션을 시작했거나 해석을 실행한 사람입니다. 개발자 계정과 샘플 실행은 뺍니다.</li>'
             '<li>LogBook 은 2026-12-08 부터 셉니다(그 전 사용은 남아 있지 않습니다). 검색은 첫 쪽만, 같은 사람의 같은 날 들어옴은 한 번으로 셉니다.</li>'
             '<li>숫자는 1분 동안 받아 둔 것을 씁니다.</li></ul>')
    body = f'<div class="ins">{head}{kpis}{check_sec}{people}{run_sec}{use_sec}{err_sec}{lb_sec}{month_sec}{dept_sec}{notes}</div>'
    return views.shell("사용 통계", body, font, "/insights", user, script=views.STATS_STYLE + STYLE)
