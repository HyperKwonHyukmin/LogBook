"""중점 과제 경과(계획 90, 2026-12-11): 연구실 전용 /lab/focus.

원본은 개발 PC 의 Atlas 하나다. 여기는 Atlas 가 발행한 묶음(JSON)을 받아 그대로 보이는 읽기 전용 화면이라 고치는 단추가 없다.
발행은 과제 전부를 통째로 갈아 끼운다(과제 하나만 고치는 길이 없어 어긋날 틈이 없다).
내용은 git 밖 backend/logs/portal/focus.json 에 둔다(LogBook 이 공개 저장소라 과제 내용을 넣지 않는다).

받을 때 아는 키만 골라 담는다(clean). Atlas 쪽 실수로 로컬 경로, 작업 메모, 커밋 목록이 실려 와도 파일과 화면에 남지 않는다.
연구실 운영 '기술' 탭과 겹치는 칸(담당, 기한, 성숙도)은 두지 않는다. 이 화면은 단계와 경과 글만 맡는다.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time
from pathlib import Path

from . import views
from .views import esc

BODY_MAX = 256 * 1024           # 발행 묶음 전체
TASK_MAX = 30
STEP_MAX = 40                   # 과제 하나의 단계 수
LOG_MAX = 200                   # 과제 하나의 경과 글 수
LINE_MAX = 200                  # 이름, 부제, 단계 이름
TEXT_MAX = 2000                 # 목표, 경과 글, 결과
TASK_ID = re.compile(r"[0-9a-z][0-9a-z-]{0,39}")
TASK_PATH = re.compile(r"/lab/focus/[0-9a-z][0-9a-z-]{0,39}")   # 과제 하나의 주소(server 와 portal_auth.NEXT_FOCUS 가 같은 모양)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")       # 날짜는 이 모양만(글자 순서가 날짜 순서와 같아야 최근 경과를 고를 수 있다)
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
STATUSES = ("구상", "진행", "대기", "보류", "완료")       # Atlas 의 과제 상태와 같다
STATES = ("남음", "진행", "끝남")                         # Atlas 의 단계 상태와 같다
STATUS_CLASS = {"구상": "s0", "대기": "s1", "진행": "s2", "완료": "s3", "보류": "s4"}   # 게시판 상태 알약과 같은 모양(views .st)
ORDER = {"진행": 0, "대기": 1, "보류": 2, "구상": 3, "완료": 4}                          # 목록 순서: 움직이는 과제가 위
_lock = threading.Lock()
_warned: set[tuple[str, str]] = set()
REPLACE_TRIES = 10              # 바꿔 끼우기 다시 하기(모두 약 2.7초)


class Reject(ValueError):
    """받을 수 없는 묶음. args[0] 이 API 가 돌려주는 까닭 이름이다."""


class Broken(Exception):
    """발행본 파일이 있는데 읽을 수 없다(권한, 깨진 JSON, 틀린 모양). '아직 없음'과 가른다."""


def _text(value, limit: int, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise Reject("bad_type")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:               # JSON 의 짝 없는 대리 문자(\\ud800). 파일에 쓸 수 없다(Codex 검토)
        raise Reject("bad_text") from None
    value = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(value) > limit:
        raise Reject("text_too_long")
    if required and not value:
        raise Reject("missing_text")
    return value


def _date(value, required: bool = False) -> str:
    value = _text(value, 10, required)
    if not value:
        return ""
    try:                                     # 3.11 의 fromisoformat 은 20261201 도 받는다. 그대로 두면 글자 순서 비교가 틀어진다(Codex 검토)
        if not DAY.fullmatch(value):
            raise ValueError(value)
        datetime.date.fromisoformat(value)
    except ValueError:
        raise Reject("bad_date") from None
    return value


def _rows(value, limit: int) -> list:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(v, dict) for v in value):
        raise Reject("bad_type")
    if len(value) > limit:
        raise Reject("too_many_rows")
    return value


def clean(data) -> dict:
    """발행 묶음에서 아는 키만 골라 담는다. 모양이 틀리거나 한도를 넘으면 Reject(잘라서 받지 않는다: 잘린 글이 조용히 나가지 않게)."""
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise Reject("bad_json")
    if len(data["tasks"]) > TASK_MAX:
        raise Reject("too_many_tasks")
    seen, tasks = set(), []
    for raw in data["tasks"]:
        if not isinstance(raw, dict):
            raise Reject("bad_json")
        tid = raw.get("id")
        if not isinstance(tid, str) or not TASK_ID.fullmatch(tid):
            raise Reject("bad_id")
        if tid in seen:
            raise Reject("duplicate_id")
        seen.add(tid)
        if raw.get("status") not in STATUSES:
            raise Reject("bad_status")
        steps = []
        for m in _rows(raw.get("milestones"), STEP_MAX):
            if m.get("state") not in STATES:
                raise Reject("bad_state")
            steps.append({"name": _text(m.get("name"), LINE_MAX, True), "state": m["state"], "done_at": _date(m.get("done_at"))})
        log = [{"date": _date(p.get("date"), True), "text": _text(p.get("text"), TEXT_MAX, True)}
               for p in _rows(raw.get("progress"), LOG_MAX)]
        done = raw.get("completion")
        if done is not None and not isinstance(done, dict):
            raise Reject("bad_type")
        tasks.append({
            "id": tid, "title": _text(raw.get("title"), LINE_MAX, True), "subtitle": _text(raw.get("subtitle"), LINE_MAX),
            "status": raw["status"], "started": _date(raw.get("started")), "goal": _text(raw.get("goal"), TEXT_MAX),
            "milestones": steps, "progress": log,
            "completion": {"date": _date(done.get("date")), "result": _text(done.get("result"), TEXT_MAX, True)} if done else None,
        })
    return {"tasks": tasks}


def save(path: Path, cleaned: dict, now: str) -> dict:
    """정리한 묶음을 발행 시각과 함께 통째로 갈아 끼운다(임시 파일에 쓰고 바꿔치기: 쓰다 멈춰도 앞 판이 남는다)."""
    data = {"published_at": now, "tasks": cleaned["tasks"]}
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        for i in range(REPLACE_TRIES):           # Windows 는 누가 읽는 중이면 바꿔 끼우지 못한다(백신 검사 등). manual_notes._write 와 같은 방법
            try:
                os.replace(tmp, path)
                return data
            except PermissionError:
                if i == REPLACE_TRIES - 1:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.05 * (i + 1))
    return data


def load(path: Path | None) -> dict | None:
    """발행본. 파일이 없으면 None(화면이 '아직 서버에 없음'으로 알린다). 손으로 둔 파일도 같은 검사를 거친다.
    파일이 있는데 읽을 수 없으면 Broken: 빈 목록으로 보이면 발행한 과제가 사라진 것처럼 읽힌다(Codex 검토)."""
    if path is None:
        return None
    try:
        with _lock:                              # 이 프로세스의 화면 읽기가 발행의 바꿔 끼우기를 막지 않게 같은 잠금 안에서 읽는다
            text = path.read_text(encoding="utf-8-sig")
        raw = json.loads(text)
        data = clean(raw)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        note = f"{type(exc).__name__}: {exc}"
        if (str(path), note) not in _warned:     # 요청마다 줄을 남기지 않는다(같은 까닭은 한 번만)
            _warned.add((str(path), note))
            print(f"WARNING: 중점 과제 발행본을 읽지 못했습니다({path}, {note})", flush=True)
        raise Broken(note) from None
    stamp = raw.get("published_at")
    data["published_at"] = stamp if isinstance(stamp, str) and STAMP.match(stamp) else ""
    return data


def find(data: dict | None, tid: str) -> dict | None:
    return next((t for t in data["tasks"] if t["id"] == tid), None) if data else None


def published_date(data: dict | None) -> str:
    """연구실 첫 화면 행의 상태 칸(갱신 날짜). 발행본이 없으면 빈 글자."""
    return (data.get("published_at") or "")[:10] if data else ""


def steps_done(task: dict) -> tuple[int, int]:
    return sum(1 for m in task["milestones"] if m["state"] == "끝남"), len(task["milestones"])


def last_log(task: dict) -> str:
    return max((p["date"] for p in task["progress"]), default="")


STYLE = """<style>
main.focus{max-width:none;padding:0}
.focus .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.focus .date{font-family:var(--mono);font-variant-numeric:tabular-nums}
.f-hero{padding:22px 0 26px;background:var(--navy-900);color:var(--on-navy)}
.f-hero a{color:var(--on-navy-muted);font-size:13.5px;text-decoration:none}
.f-hero a:hover{color:var(--on-navy);text-decoration:underline}
.f-hero h1{margin-top:6px;font-size:26px;line-height:1.25;letter-spacing:-.02em}
.f-hero p{margin-top:4px;color:var(--on-navy-muted);font-size:14px}
.f-facts{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;margin-top:14px;font-size:13.5px;color:var(--on-navy-muted)}
.f-facts b{color:var(--on-navy);font-weight:600}
.f-body{padding:28px 0 64px}
.f-list{border:1px solid var(--n-200);border-radius:10px;background:var(--n-0);overflow:hidden}
.f-row{display:grid;grid-template-columns:minmax(0,1fr) 220px 84px 132px 20px;align-items:center;gap:20px;padding:16px 22px;
  color:inherit;text-decoration:none;transition:background .15s}
.f-row+.f-row{border-top:1px solid var(--n-200)}
.f-row .tx b{display:block;font-size:16px;font-weight:600;line-height:1.4;letter-spacing:-.01em;color:var(--n-900)}
.f-row .tx span{display:block;margin-top:2px;font-size:14px;line-height:1.5;color:var(--n-600)}
.f-row .ar{display:grid;place-items:center;color:var(--n-500)}
.f-row .ar svg{width:18px;height:18px;transition:transform .2s ease-out}
.f-row:hover{background:var(--n-50)}
.f-row:hover .tx b,.f-row:hover .ar{color:var(--brand)}
.f-row:hover .ar svg{transform:translateX(3px)}
.f-row:focus-visible{outline:3px solid var(--brand-ring);outline-offset:-3px}
.f-steps{display:flex;flex-direction:column;gap:6px;font-size:12.5px;color:var(--n-600)}
.f-bar{display:flex;gap:3px;height:8px}
.f-bar i{flex:1;min-width:3px;border-radius:2px;background:var(--n-200)}
.f-bar i.d{background:var(--navy-700)}
.f-bar i.p{background:repeating-linear-gradient(135deg,var(--navy-700) 0 3px,var(--brand-muted) 3px 6px)}
.f-last{font-size:13px;color:var(--n-500);white-space:nowrap;text-align:right}
.f-empty{padding:28px;border:1px dashed var(--n-300);border-radius:10px;color:var(--n-600);font-size:14.5px;line-height:1.7}
.f-body h2{font-size:15px;font-weight:600;color:var(--n-800)}
.f-body h2 small{margin-left:8px;font-size:13px;font-weight:400;color:var(--n-500)}
.f-goal p,.f-result p{margin-top:8px;max-width:72ch;font-size:15.5px;line-height:1.75;color:var(--n-800)}
.f-result{margin-top:24px;padding:16px 18px;border:1px solid #B7DCC3;border-radius:10px;background:var(--ok-subtle)}
.f-result h2{color:#00652A}
.f-cols{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:48px;margin-top:36px;align-items:start}
.f-log ol,.f-ms ol{margin:12px 0 0;padding:0;list-style:none}
.f-log li{display:grid;grid-template-columns:96px minmax(0,1fr);gap:16px;padding:14px 0;border-top:1px solid var(--n-200)}
.f-log time{font-size:13px;line-height:1.9;color:var(--n-500)}
.f-log p{max-width:68ch;font-size:15px;line-height:1.75;color:var(--n-800)}
.f-ms li{display:grid;grid-template-columns:14px minmax(0,1fr) auto;align-items:baseline;gap:10px;padding:9px 0;border-top:1px solid var(--n-200);
  font-size:14px;line-height:1.5;color:var(--n-500)}
.f-ms li i{width:10px;height:10px;border-radius:50%;border:2px solid var(--n-300);transform:translateY(1px)}
.f-ms li.d{color:var(--n-800)}
.f-ms li.d i{border-color:var(--navy-700);background:var(--navy-700)}
.f-ms li.p{color:var(--n-900);font-weight:600}
.f-ms li.p i{border-color:var(--navy-700);background:linear-gradient(90deg,var(--navy-700) 50%,transparent 50%)}
.f-ms li em{font-style:normal;font-weight:400;font-size:12.5px;color:var(--n-500);white-space:nowrap}
.f-ms li.p em{color:var(--navy-700);font-weight:600}
@media (prefers-reduced-motion:reduce){.f-row,.f-row .ar svg{transition:none}.f-row:hover .ar svg{transform:none}}
@media (max-width:900px){.f-cols{grid-template-columns:minmax(0,1fr);gap:32px}
  .f-row{grid-template-columns:minmax(0,1fr) 84px 20px}.f-row .f-steps{grid-column:1;grid-row:2}.f-row .f-last{display:none}}
@media (max-width:640px){.focus .w{padding-left:18px;padding-right:18px}.f-log li{grid-template-columns:minmax(0,1fr);gap:2px}}
</style>"""

EMPTY = "아직 올라온 중점 과제가 없습니다."
BROKEN = "중점 과제 발행본을 읽을 수 없습니다. Hi-TESS 관리자에게 알려 주세요."


def _badge(status: str) -> str:
    return f'<span class="st {STATUS_CLASS.get(status, "s4")}"><i aria-hidden="true"></i>{esc(status)}</span>'


def _bar(task: dict) -> str:
    """단계 하나가 한 칸인 막대(끝남은 채움, 진행은 빗금, 남음은 빈 칸). 퍼센트를 지어내지 않고 단계 수 그대로 보인다."""
    cells = "".join(f'<i class="{ {"끝남": "d", "진행": "p"}.get(m["state"], "") }"></i>' for m in task["milestones"])
    return f'<span class="f-bar" aria-hidden="true">{cells}</span>' if cells else ""


def _lines(text: str) -> str:
    return "<br>".join(esc(line) for line in text.split("\n"))


def _list(data: dict | None) -> str:
    stamp = published_date(data)
    seen = f' 갱신 <span class="date">{esc(stamp)}</span>' if stamp else ""
    hero = ('<header class="f-hero"><div class="w"><a href="/lab">연구실 전용</a><h1>중점 과제 경과</h1>'
            f'<p>여러 단계로 진행하는 중점 과제가 어디까지 왔는지 단계와 경과로 봅니다.{seen}</p></div></header>')
    tasks = sorted(data["tasks"], key=lambda t: ORDER.get(t["status"], 9)) if data else []
    if not tasks:
        return f'{hero}<div class="w f-body"><p class="f-empty">{esc(EMPTY)}</p></div>'
    rows = ""
    for t in tasks:
        done, total = steps_done(t)
        sub = f"<span>{esc(t['subtitle'])}</span>" if t["subtitle"] else ""
        steps = f'<span class="f-steps">{_bar(t)}<span>단계 <span class="date">{done}/{total}</span> 끝남</span></span>' if total else "<span></span>"
        last = last_log(t)
        recent = f'최근 경과 <span class="date">{esc(last)}</span>' if last else "경과 글 없음"
        rows += (f'<a class="f-row" href="/lab/focus/{esc(t["id"])}"><span class="tx"><b>{esc(t["title"])}</b>{sub}</span>'
                 f'{steps}<span>{_badge(t["status"])}</span><span class="f-last">{recent}</span>'
                 f'<span class="ar">{views.ARROW}</span></a>')
    return f'{hero}<div class="w f-body"><div class="f-list">{rows}</div></div>'


def _detail(task: dict) -> str:
    done, total = steps_done(task)
    facts = _badge(task["status"])
    if task["started"]:
        facts += f'<span>시작 <b class="date">{esc(task["started"])}</b></span>'
    if total:
        facts += f'<span>단계 <b class="date">{done}/{total}</b> 끝남</span>'
    sub = f"<p>{esc(task['subtitle'])}</p>" if task["subtitle"] else ""
    hero = (f'<header class="f-hero"><div class="w"><a href="/lab/focus">중점 과제 경과</a><h1>{esc(task["title"])}</h1>{sub}'
            f'<div class="f-facts">{facts}</div></div></header>')
    goal = f'<section class="f-goal"><h2>목표</h2><p>{_lines(task["goal"])}</p></section>' if task["goal"] else ""
    end = task["completion"]
    result = ""
    if end:
        when = f'<small class="date">{esc(end["date"])}</small>' if end["date"] else ""
        result = f'<section class="f-result"><h2>결과{when}</h2><p>{_lines(end["result"])}</p></section>'
    log = "".join(f'<li><time class="date" datetime="{esc(p["date"])}">{esc(p["date"])}</time><p>{_lines(p["text"])}</p></li>'
                  for p in sorted(task["progress"], key=lambda p: p["date"], reverse=True))
    log = f"<ol>{log}</ol>" if log else '<p class="f-empty" style="margin-top:12px">아직 적은 경과가 없습니다.</p>'
    steps = ""
    for m in task["milestones"]:
        cls = {"끝남": "d", "진행": "p"}.get(m["state"], "")
        note = {"끝남": f'<em class="date">{esc(m["done_at"])}</em>' if m["done_at"] else "<em>끝남</em>", "진행": "<em>진행 중</em>"}.get(m["state"], "<em></em>")
        steps += f'<li class="{cls}"><i aria-hidden="true"></i><span>{esc(m["name"])}</span>{note}</li>'
    side = f'<aside class="f-ms"><h2>단계<small>{done}/{total} 끝남</small></h2><ol>{steps}</ol></aside>' if steps else ""
    return (f'{hero}<div class="w f-body">{goal}{result}<div class="f-cols"><section class="f-log"><h2>경과</h2>{log}</section>'
            f'{side}</div></div>')


def render(data: dict | None, current: str = "", font: str = "", user: dict | None = None) -> bytes:
    """목록(/lab/focus) 또는 과제 하나(/lab/focus/<id>). 모르는 id 는 서버가 먼저 404 로 거른다.
    과제 주소를 경로로 둔 것은 본인 확인을 거쳐도 그 과제로 돌아오게 하려는 것이다(portal_auth.NEXT_FOCUS)."""
    task = find(data, current) if current else None
    title = task["title"] if task else "중점 과제 경과"
    page = views.shell(title, STYLE + (_detail(task) if task else _list(data)), font, "/lab/focus", user)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="focus">', 1)
