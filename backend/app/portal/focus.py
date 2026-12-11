"""중점 과제 경과(계획 90, 2026-12-11): 연구실 전용 /lab/focus.

원본은 개발 PC 의 Atlas 하나다. 여기는 Atlas 가 발행한 묶음(JSON)을 받아 그대로 보이는 읽기 전용 화면이라 고치는 단추가 없다.
발행은 과제 전부를 통째로 갈아 끼운다(과제 하나만 고치는 길이 없어 어긋날 틈이 없다).
내용은 git 밖 backend/logs/portal/focus.json 에 둔다(LogBook 이 공개 저장소라 과제 내용을 넣지 않는다).

받을 때 아는 키만 골라 담는다(clean). Atlas 쪽 실수로 로컬 경로, 작업 메모, 커밋 목록이 실려 와도 파일과 화면에 남지 않는다.
연구실 운영 '기술' 탭과 겹치는 칸(담당, 기한, 성숙도)은 두지 않는다. 언제쯤인지는 '다음 할 일' 첫 줄에 시점이 든 문장으로 쓴다.
이 화면이 답하는 것(2026-12-11 사용자 지적 두 번: 단계 막대와 경과 글만으로는 상황이 안 보인다 → 현황을 더해도 내용이 단편적이다):
  왜 하는 과제인가(소개), 지금 어떤가(지금, 쓰는 곳), 무엇이 나왔나(지금까지 된 것, 단계별 결과), 다음은 무엇인가(다음 할 일),
  누가 무엇을 정해야 하나(정할 것), 쓸 때 알아야 할 것(알려진 한계), 어떻게 왔나(경과와 끝난 단계를 한 시간축으로).
목록 카드는 훑어보는 요약이고 과제 화면은 그보다 깊어야 한다(같은 글을 두 화면에 되풀이하지 말 것).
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
NOW_MAX = 600                   # 현황의 '지금' 한 단락
ABOUT_MAX = 400                 # 소개: 왜 하는 과제이고 끝나면 무엇이 달라지는지 두세 문장
NOTE_MAX = 8                    # 줄 목록(다음 할 일, 정할 것, 지금까지 된 것, 알려진 한계)의 줄 수(한 줄은 LINE_MAX)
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


def _notes(value) -> list[str]:
    """짧은 줄 목록: 다음 할 일, 정할 것, 지금까지 된 것, 알려진 한계."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise Reject("bad_type")
    if len(value) > NOTE_MAX:
        raise Reject("too_many_rows")
    return [_text(v, LINE_MAX, True) for v in value]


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
            steps.append({"name": _text(m.get("name"), LINE_MAX, True), "state": m["state"], "done_at": _date(m.get("done_at")),
                          "note": _text(m.get("note"), LINE_MAX)})        # note: 그 단계에서 나온 것 한 줄(진행 중이면 지금 하는 일)
        log = [{"date": _date(p.get("date"), True), "text": _text(p.get("text"), TEXT_MAX, True)}
               for p in _rows(raw.get("progress"), LOG_MAX)]
        end = raw.get("completion")
        if end is not None and not isinstance(end, dict):
            raise Reject("bad_type")
        now = raw.get("now")
        if now is not None and not isinstance(now, dict):
            raise Reject("bad_type")
        tasks.append({
            "id": tid, "title": _text(raw.get("title"), LINE_MAX, True), "subtitle": _text(raw.get("subtitle"), LINE_MAX),
            "status": raw["status"], "started": _date(raw.get("started")), "touched": _date(raw.get("touched")),   # touched: 마지막 작업일
            "goal": _text(raw.get("goal"), TEXT_MAX), "about": _text(raw.get("about"), ABOUT_MAX), "use": _text(raw.get("use"), LINE_MAX),
            "now": {"date": _date(now.get("date")), "text": _text(now.get("text"), NOW_MAX, True)} if now else None,
            "next": _notes(raw.get("next")), "issues": _notes(raw.get("issues")),          # issues: 정할 것(무엇을, 누가)
            "done": _notes(raw.get("done")), "limits": _notes(raw.get("limits")),          # 지금까지 된 것, 알려진 한계
            "milestones": steps, "progress": log,
            "completion": {"date": _date(end.get("date")), "result": _text(end.get("result"), TEXT_MAX, True)} if end else None,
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


def current_steps(task: dict) -> list[str]:
    """지금 하고 있는 단계 이름(상태 '진행')."""
    return [m["name"] for m in task["milestones"] if m["state"] == "진행"]


STYLE = """<style>
main.focus{max-width:none;padding:0}
.focus .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.focus .date{font-family:var(--mono);font-variant-numeric:tabular-nums}
.focus ::selection{background:var(--brand-muted)}
.f-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.f-hero{padding:22px 0 26px;background:var(--navy-900);color:var(--on-navy)}
.f-hero ::selection{background:var(--navy-700)}
.f-hero a{color:var(--on-navy-muted);font-size:13.5px;text-decoration:underline;text-decoration-color:#6C86AB;text-underline-offset:3px}
.f-hero a:hover{color:var(--on-navy);text-decoration-color:currentColor}
.f-hero a:focus-visible{outline-color:var(--mint)}
.f-hero h1{margin-top:6px;font-size:26px;line-height:1.25;letter-spacing:-.02em;text-wrap:balance}
.f-hero p{margin-top:4px;color:var(--on-navy-muted);font-size:14px}
.f-hero p.ab{margin-top:10px;max-width:46em;font-size:15.5px;line-height:1.7;color:#E3EAF4;text-wrap:pretty}
.f-facts{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;margin-top:14px;font-size:13.5px;color:var(--on-navy-muted)}
.f-facts b{color:var(--on-navy);font-weight:600}
.f-body{padding:28px 0 64px}
.f-list{display:grid;gap:14px}
.f-card{position:relative;display:grid;grid-template-columns:minmax(0,1fr) 216px;gap:16px 48px;padding:22px 24px;border:1px solid var(--n-200);border-radius:10px;
  background:var(--n-0);transition:border-color .15s}
.f-card h2{font-size:17px;font-weight:600;line-height:1.4;letter-spacing:-.01em}
.f-card h2 a{color:var(--n-900);text-decoration:none}
.f-card h2 a::after{content:"";position:absolute;inset:0;border-radius:10px}
.f-card h2 a:focus-visible{outline:none}
.f-card:has(h2 a:focus-visible){outline:3px solid var(--brand-ring);outline-offset:2px}
.f-card .ab{margin-top:4px;font-size:14.5px;line-height:1.65;color:var(--n-600);text-wrap:pretty}
.f-kv{display:grid;gap:8px;margin:14px 0 0;padding-top:14px;border-top:1px solid var(--n-150)}
.f-kv>div{display:grid;grid-template-columns:52px minmax(0,1fr);gap:14px;align-items:baseline}
.f-kv dt{font-size:13px;color:var(--n-500)}
.f-kv dd{margin:0;font-size:14.5px;line-height:1.65;color:var(--n-700);text-wrap:pretty}
.f-kv dd.nw{font-size:15px;line-height:1.7;color:var(--n-900);display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
.f-kv dd small{margin-left:6px;font-size:12.5px;color:var(--n-500);white-space:nowrap}
.f-kv .is dt{color:var(--warn);font-weight:600}
.f-card .sd{display:flex;flex-direction:column;align-items:flex-start;gap:12px}
.f-card .sd .f-steps{width:100%}
.f-card .ar{margin-top:auto;align-self:flex-end;display:grid;place-items:center;color:var(--n-500)}
.f-card .ar svg{width:18px;height:18px;transition:transform .2s ease-out}
.f-card:hover{border-color:var(--brand-ring)}
.f-card:hover h2 a,.f-card:hover .ar{color:var(--brand)}
.f-card:hover .ar svg{transform:translateX(3px)}
.f-steps{display:flex;flex-direction:column;gap:6px;font-size:12.5px;color:var(--n-600)}
.f-bar{display:flex;gap:3px;height:8px}
.f-bar i{flex:1;min-width:3px;border-radius:2px;background:var(--n-100);box-shadow:inset 0 0 0 1px var(--n-400)}
.f-bar i.d{background:var(--navy-700);box-shadow:none}
.f-bar i.p{background:repeating-linear-gradient(135deg,var(--navy-700) 0 3px,var(--brand-muted) 3px 6px);box-shadow:none}
.f-last{font-size:13px;color:var(--n-500);white-space:nowrap}
.f-empty{padding:28px;border:1px dashed var(--n-300);border-radius:10px;color:var(--n-600);font-size:14.5px;line-height:1.7}
.f-body h2{font-size:15px;font-weight:600;color:var(--n-800)}
.f-body h2 small{margin-left:8px;font-size:13px;font-weight:400;color:var(--n-500)}
.f-now{display:grid;grid-template-columns:minmax(0,1fr);gap:20px 40px;padding:22px 24px 24px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.f-now.u{grid-template-columns:minmax(0,1fr) 300px}
.f-now p.t{margin-top:10px;max-width:46em;font-size:16.5px;line-height:1.75;color:var(--n-900);text-wrap:pretty}
.f-now.u .f-use{padding-left:28px;border-left:1px solid var(--n-200)}
.f-use p{margin-top:8px;font-size:14.5px;line-height:1.7;color:var(--n-800);text-wrap:pretty}
.f-grid{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:32px 48px;margin-top:36px;align-items:start}
.f-grid.one{grid-template-columns:minmax(0,1fr)}
.f-grid>div{display:grid;gap:30px}
.f-sec ul,.f-sec ol{margin:8px 0 0;padding:0;list-style:none}
.f-sec li{position:relative;padding:6px 0 6px 22px;max-width:46em;font-size:14.5px;line-height:1.65;color:var(--n-800);text-wrap:pretty}
.f-sec li::before{content:"";position:absolute;left:3px;top:16px;width:5px;height:5px;border-radius:50%;background:var(--n-400)}
.f-done li{font-size:15px}
.f-done li::before{left:2px;top:13px;width:9px;height:5px;border-radius:0;background:none;border-left:2px solid var(--navy-700);border-bottom:2px solid var(--navy-700);
  transform:rotate(-45deg)}
.f-next ol{counter-reset:n}
.f-next li{counter-increment:n}
.f-next li::before{content:counter(n);left:1px;top:7px;width:auto;height:auto;border-radius:0;background:none;font-family:var(--mono);font-size:12.5px;color:var(--n-500)}
.f-next li:first-child{color:var(--n-900);font-weight:600}
.f-dec h2{color:var(--warn)}
.f-dec li::before{background:var(--warn)}
.f-lim li{color:var(--n-700)}
.f-goal p,.f-result p{margin-top:8px;max-width:46em;font-size:15.5px;line-height:1.75;color:var(--n-800)}
.f-goal,.f-result{margin-top:28px}
.f-result{padding:16px 18px;border:1px solid #B7DCC3;border-radius:10px;background:var(--ok-subtle)}
.f-result h2{color:#00652A}
.f-log ol,.f-ms ol{margin:12px 0 0;padding:0;list-style:none}
.f-log li{display:grid;grid-template-columns:96px minmax(0,1fr);gap:16px;padding:14px 0;border-top:1px solid var(--n-200)}
.f-log time{font-size:13px;line-height:1.9;color:var(--n-500)}
.f-log p{max-width:44em;font-size:15px;line-height:1.75;color:var(--n-800);text-wrap:pretty}
.f-log li.m{padding:9px 0}
.f-log li.m time{line-height:1.75}
.f-log li.m p{display:flex;gap:8px;font-size:13.5px;color:var(--n-600)}
.f-log li.m b{flex:none;font-weight:600;color:var(--navy-700)}
.f-ms li{display:grid;grid-template-columns:14px minmax(0,1fr) auto;align-items:baseline;gap:10px;padding:10px 0;border-top:1px solid var(--n-200);
  font-size:14px;line-height:1.5;color:var(--n-600)}
.f-ms li>i{width:10px;height:10px;border-radius:50%;border:2px solid var(--n-400);transform:translateY(1px)}
.f-ms li.d{color:var(--n-800)}
.f-ms li.d>i{border-color:var(--navy-700);background:var(--navy-700)}
.f-ms li.p{color:var(--n-900)}
.f-ms li.p span{font-weight:600}
.f-ms li.p>i{border-color:var(--navy-700);background:linear-gradient(90deg,var(--navy-700) 50%,transparent 50%)}
.f-ms li p{margin-top:3px;font-size:13px;line-height:1.6;color:var(--n-600);text-wrap:pretty}
.f-ms li em{font-style:normal;font-weight:400;font-size:12.5px;color:var(--n-500);white-space:nowrap}
.f-ms li.p em{color:var(--navy-700);font-weight:600}
@media (prefers-reduced-motion:reduce){.f-card,.f-card .ar svg{transition:none}.f-card:hover .ar svg{transform:none}}
@media (max-width:900px){.f-grid{grid-template-columns:minmax(0,1fr);gap:32px}.f-now.u{grid-template-columns:minmax(0,1fr)}
  .f-now.u .f-use{padding:18px 0 0;border-left:0;border-top:1px solid var(--n-200)}
  .f-card{grid-template-columns:minmax(0,1fr)}.f-card .sd{flex-direction:row;flex-wrap:wrap;align-items:center;gap:10px 18px}
  .f-card .sd .f-steps{width:200px}.f-card .ar{display:none}}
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


def _more(items: list[str]) -> str:
    """목록 카드의 한 줄: 첫 줄과 나머지 개수."""
    rest = f"<small>외 {len(items) - 1}건</small>" if len(items) > 1 else ""
    return f"{esc(items[0])}{rest}"


def _items(items: list[str], tag: str = "ul") -> str:
    return f"<{tag}>" + "".join(f"<li>{esc(x)}</li>" for x in items) + f"</{tag}>"


def _worked(task: dict) -> str:
    """카드 옆 칸의 날짜. 마지막 작업일이 발행일보다 쓸모 있다(움직이는 과제와 멈춘 과제를 가른다). 없으면 현황 기준 날짜, 최근 경과 날짜."""
    if task["touched"]:
        return f'마지막 작업 <span class="date">{esc(task["touched"])}</span>'
    now, last = task["now"], last_log(task)
    if now and now["date"]:
        return f'현황 <span class="date">{esc(now["date"])}</span>'
    return f'최근 경과 <span class="date">{esc(last)}</span>' if last else "경과 글 없음"


def _list(data: dict | None) -> str:
    stamp = published_date(data)
    seen = f' 갱신 <span class="date">{esc(stamp)}</span>' if stamp else ""
    hero = ('<header class="f-hero"><div class="w"><a href="/lab">연구실 전용</a><h1>중점 과제 경과</h1>'
            f'<p>중점 과제가 지금 어디까지 왔고 다음에 무엇을 하는지 봅니다.{seen}</p></div></header>')
    tasks = sorted(data["tasks"], key=lambda t: ORDER.get(t["status"], 9)) if data else []
    if not tasks:
        return f'{hero}<div class="w f-body"><p class="f-empty">{esc(EMPTY)}</p></div>'
    rows = ""
    for t in tasks:                              # 카드는 훑어보는 요약: 무슨 과제인지, 지금 어떤지, 어디서 쓰는지, 다음 고비, 정할 것
        done, total = steps_done(t)
        lead = t["about"] or t["subtitle"]
        lead = f'<p class="ab">{_lines(lead)}</p>' if lead else ""
        now = t["now"]
        kv = ""
        if now:
            kv += f'<div><dt>지금</dt><dd class="nw">{_lines(now["text"])}</dd></div>'
        elif t["progress"]:                      # 현황을 적지 않은 과제는 가장 최근 경과 글로 대신한다
            newest = sorted(t["progress"], key=lambda p: p["date"])[-1]   # 같은 날짜가 여럿이면 뒤에 적은 글(Codex 검토)
            kv += f'<div><dt>최근</dt><dd class="nw">{_lines(newest["text"])}</dd></div>'
        if t["use"]:
            kv += f'<div><dt>쓰는 곳</dt><dd>{esc(t["use"])}</dd></div>'
        if t["next"]:
            kv += f'<div><dt>다음</dt><dd>{_more(t["next"])}</dd></div>'
        if t["issues"]:
            kv += f'<div class="is"><dt>정할 것</dt><dd>{_more(t["issues"])}</dd></div>'
        kv = f'<dl class="f-kv">{kv}</dl>' if kv else ""
        doing = len(current_steps(t))
        doing = f", 진행 중 {doing}" if doing else ""
        steps = f'<span class="f-steps">{_bar(t)}<span>단계 <span class="date">{done}/{total}</span> 끝남{doing}</span></span>' if total else ""
        # 링크는 과제 이름 하나이고 ::after 로 카드 전체를 덮는다(카드 글 전체가 링크 이름이 되면 화면 낭독기가 한 문단을 읽는다)
        rows += (f'<article class="f-card"><div class="mn"><h2><a href="/lab/focus/{esc(t["id"])}">{esc(t["title"])}</a></h2>{lead}{kv}</div>'
                 f'<div class="sd">{_badge(t["status"])}{steps}<span class="f-last">{_worked(t)}</span>'
                 f'<span class="ar" aria-hidden="true">{views.ARROW}</span></div></article>')
    return f'{hero}<div class="w f-body"><div class="f-list">{rows}</div></div>'


def _timeline(task: dict) -> str:
    """경과 글과 끝난 단계를 한 시간축에 최근 것부터 놓는다(같은 날이면 글이 먼저, 뒤에 적은 글이 위).
    같은 날 끝난 단계는 한 줄로 묶는다(첫 판을 하루에 마친 과제는 '단계 끝남' 줄만 네댓 개 쌓였다). 날짜 없는 끝난 단계는 단계 목록에만 있다."""
    notes: dict[str, list] = {}
    for p in task["progress"]:
        notes.setdefault(p["date"], []).append(p["text"])
    ends: dict[str, list] = {}
    for m in task["milestones"]:
        if m["state"] == "끝남" and m["done_at"]:
            ends.setdefault(m["done_at"], []).append(m["name"])
    out = ""
    for day in sorted(set(notes) | set(ends), reverse=True):
        when = f'<time class="date" datetime="{esc(day)}">{esc(day)}</time>'
        for text in reversed(notes.get(day, [])):
            out += f'<li>{when}<p>{_lines(text)}</p></li>'
        if day in ends:
            names = "<br>".join(esc(name) for name in ends[day])
            out += f'<li class="m">{when}<p><b>단계 끝남</b><span>{names}</span></p></li>'
    return f"<ol>{out}</ol>" if out else '<p class="f-empty" style="margin-top:12px">아직 적은 경과가 없습니다.</p>'

def _detail(task: dict) -> str:
    done, total = steps_done(task)
    facts = _badge(task["status"])
    if task["started"]:
        facts += f'<span>시작 <b class="date">{esc(task["started"])}</b></span>'
    if task["touched"]:
        facts += f'<span>마지막 작업 <b class="date">{esc(task["touched"])}</b></span>'
    lead = (f'<p class="ab">{_lines(task["about"])}</p>' if task["about"]
            else f"<p>{esc(task['subtitle'])}</p>" if task["subtitle"] else "")
    hero = (f'<header class="f-hero"><div class="w"><a href="/lab/focus">중점 과제 경과</a><h1>{esc(task["title"])}</h1>{lead}'
            f'<div class="f-facts">{facts}</div></div></header>')
    now, use = task["now"], task["use"]
    state = ""
    if now or use:                               # 맨 위: 지금 어떤지와 어디서 쓰는지
        as_of = f'<small><span class="date">{esc(now["date"])}</span> 기준</small>' if now and now["date"] else ""
        para = f'<div><h2>지금{as_of}</h2><p class="t">{_lines(now["text"])}</p></div>' if now else ""
        where = f'<div class="f-use"><h2>쓰는 곳</h2><p>{esc(use)}</p></div>' if use else ""
        state = f'<section class="f-now{" u" if now and use else ""}">{para}{where}</section>'
    left = ""
    if task["done"]:
        left += f'<section class="f-sec f-done"><h2>지금까지 된 것</h2>{_items(task["done"])}</section>'
    if task["limits"]:
        left += f'<section class="f-sec f-lim"><h2>알려진 한계</h2>{_items(task["limits"])}</section>'
    right = ""
    if task["next"]:
        right += f'<section class="f-sec f-next"><h2>다음 할 일</h2>{_items(task["next"], "ol")}</section>'
    if task["issues"]:
        right += f'<section class="f-sec f-dec"><h2>정할 것</h2>{_items(task["issues"])}</section>'
    facts_grid = ""
    if left or right:
        both = "".join(f"<div>{x}</div>" for x in (left, right) if x)
        facts_grid = f'<div class="f-grid{"" if left and right else " one"}">{both}</div>'
    end = task["completion"]
    result = ""
    if end:
        when = f'<small class="date">{esc(end["date"])}</small>' if end["date"] else ""
        result = f'<section class="f-result"><h2>결과{when}</h2><p>{_lines(end["result"])}</p></section>'
    steps = ""
    for m in task["milestones"]:
        cls = {"끝남": "d", "진행": "p"}.get(m["state"], "")
        tail = {"끝남": f'<em class="date">{esc(m["done_at"])}</em>' if m["done_at"] else "<em>끝남</em>",
                "진행": "<em>진행 중</em>"}.get(m["state"], '<em class="f-sr">남음</em>')
        note = f"<p>{esc(m['note'])}</p>" if m["note"] else ""
        steps += f'<li class="{cls}"><i aria-hidden="true"></i><div><span>{esc(m["name"])}</span>{note}</div>{tail}</li>'
    goal = ""
    if task["goal"] and not task["about"]:       # 소개가 같은 말을 읽는 사람 말로 하므로, 소개가 있으면 목표를 다시 적지 않는다
        goal = f'<section class="f-goal"><h2>목표</h2><p>{_lines(task["goal"])}</p></section>'
    side = f'<aside class="f-ms"><h2>단계<small>{done}/{total} 끝남</small></h2><ol>{steps}</ol></aside>' if steps else ""
    return (f'{hero}<div class="w f-body">{state}{goal}{result}{facts_grid}'
            f'<div class="f-grid{"" if side else " one"}"><section class="f-log"><h2>경과</h2>{_timeline(task)}</section>{side}</div></div>')


def render(data: dict | None, current: str = "", font: str = "", user: dict | None = None) -> bytes:
    """목록(/lab/focus) 또는 과제 하나(/lab/focus/<id>). 모르는 id 는 서버가 먼저 404 로 거른다.
    과제 주소를 경로로 둔 것은 본인 확인을 거쳐도 그 과제로 돌아오게 하려는 것이다(portal_auth.NEXT_FOCUS)."""
    task = find(data, current) if current else None
    title = task["title"] if task else "중점 과제 경과"
    page = views.shell(title, STYLE + (_detail(task) if task else _list(data)), font, "/lab/focus", user)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="focus">', 1)
