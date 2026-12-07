"""서버 하나의 상태 모으기와 조작. 화면(ui.py)과 떨어져 있어 시험할 수 있다.

snapshot() 은 느릴 수 있어(프로세스 조회, HTTP) 화면 스레드가 아닌 곳에서 부른다.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from serverguard import control, pidfile  # noqa: E402

# 서버 칸 머리의 상태
OK = "ok"                    # 관리 프로그램이 상태를 쓰고 있음
STALE = "stale"              # 관리 프로그램은 살아 있는데 status.json 이 멈춤(화면 스레드가 막힘)
LEGACY = "legacy"            # 관리 프로그램은 살아 있는데 status.json 이 없음(옛 방식, 창 모드)
ORPHAN = "orphan"            # 관리 프로그램 없이 서버만 응답함
DOWN = "down"                # 관리 프로그램도 서버도 없음
UNKNOWN = "unknown"          # 관리 프로그램 생사를 모름(권한)
NOT_CONFIGURED = "not_configured"

ALIVE, DEAD, UNREADABLE = "alive", "dead", "unreadable"


def classify(manager, status, age, health_ok, *, stale_sec=control.STATUS_STALE_SEC):
    """서버 칸 머리의 상태 하나. manager = ALIVE | DEAD | UNREADABLE."""
    fresh = status is not None and age is not None and age <= stale_sec and not status.get("stopped")
    if manager == ALIVE:
        if fresh:
            return OK
        if status is None or status.get("stopped"):
            return LEGACY
        return STALE
    if manager == UNREADABLE:
        return OK if fresh else UNKNOWN
    return ORPHAN if health_ok else DOWN


def manager_liveness(cfg):
    """PID 파일과 프로세스 명령줄로 이 백엔드의 관리 프로그램이 살아 있는지. (판정, PID)."""
    try:
        pid = pidfile.read(cfg.log_dir)
    except Exception:
        return UNREADABLE, None
    if not pid:
        return DEAD, None
    try:
        proc = psutil.Process(pid)
        if not proc.is_running():
            return DEAD, None
        cmdline = proc.cmdline()
    except psutil.NoSuchProcess:
        return DEAD, None
    except Exception:
        return UNREADABLE, pid
    if control.MANAGER_SCRIPT not in " ".join(cmdline).lower():
        return DEAD, None
    try:
        cwd = proc.cwd()
    except Exception:
        cwd = None
    verdict = control.is_manager_of(cmdline, cwd, cfg.script)
    if verdict is None:
        return UNREADABLE, pid
    return (ALIVE, pid) if verdict else (DEAD, None)


def probe(url, timeout=3):
    """(응답함, 걸린 밀리초, JSON 이나 None)."""
    started = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read(65536)
            ok = resp.status == 200
    except Exception:
        return False, None, None
    ms = round((time.monotonic() - started) * 1000)
    try:
        data = json.loads(body.decode("utf-8"))
    except Exception:
        data = None
    return ok, ms, data


def tail_lines(path, n=200, max_bytes=65536):
    """파일 끝 n 줄. 큰 로그도 끝만 읽는다."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - max_bytes))
            data = fh.read()
    except Exception:
        return []
    lines = data.decode("utf-8", errors="replace").splitlines()
    if size > max_bytes and lines:
        lines = lines[1:]            # 잘린 첫 줄은 버린다
    return lines[-n:]


def latest_log(log_dir, subdir):
    """logs/<subdir>/ 의 가장 최근 날짜 로그. 없으면 None."""
    if not log_dir:
        return None
    try:
        # 날짜 이름(YYYYMMDD.log)만 — stderr.log 같은 것이 이름순으로 뒤에 와서 골리지 않게
        files = sorted(p for p in (Path(log_dir) / subdir).glob("*.log") if p.stem.isdigit() and len(p.stem) == 8)
    except Exception:
        return None
    return files[-1] if files else None


def read_events(log_dir, n=50, name="server_events.jsonl"):
    """server_events.jsonl 의 최근 n 줄(오래된 것 먼저)."""
    if not log_dir:
        return []
    out = []
    for line in tail_lines(Path(log_dir) / name, n=n, max_bytes=262144):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


_PROC_NAMES = {"api": "API", "server": "API", "uvicorn": "API", "worker": "Worker", "index": "Index", "portal": "Portal"}
_EVENT_NAMES = {
    "manager_start": "관리 프로그램 시작",
    "manager_stop": "관리 프로그램 끝",
    "duplicate_launch_blocked": "중복 실행 막음",
    "pidfile_write_failed": "PID 파일 쓰기 실패",
    "health_degraded": "API 응답 없음(관찰 중)",
    "health_recovered": "API 응답 회복",
    "zombie_detected": "API 3분 무응답, 강제 재시작",
    "crash_detected": "API 비정상 종료",
    "orphan_killed": "남은 자손 프로세스 정리",
    "update_done": "Update 완료",
    "update_failed": "Update 실패",
    "update_stop_failed": "Update 중 서비스 중지 실패",
    "control_request": "콘솔 요청",
    "watchdog_revive": "와치독이 관리 프로그램을 다시 띄움",
    "watchdog_revive_result": "와치독 되살리기 결과",
    "watchdog_revive_failed": "와치독 되살리기 실패",
    "watchdog_revive_no_breakaway": "와치독: 작업 스케줄러에서 떼어내지 못함",
    "watchdog_giveup": "와치독 포기(30분에 3번 넘음)",
    "watchdog_orphan_uvicorn": "와치독: 관리 프로그램 없이 서버만 돎",
    "watchdog_manager_unreadable": "와치독: 관리 프로그램 판독 불가",
    "watchdog_launcher_missing": "와치독: 실행 파일 없음",
}
_SUFFIXES = (
    ("_restart_done", "자동 재시작"), ("_restart_begin", "재시작 시작"), ("_backoff_wait", "재시작 대기(연속 실패)"),
    ("_start_failed", "시작 실패"), ("_stray_killed", "남은 프로세스 정리"),
    ("_crash", "비정상 종료"), ("_start", "시작"),
)


# 사건의 무게. bad = 문제(빨강, '문제만' 거르기와 오늘 문제 수), quiet = 평상시(흐리게)
_BAD_EVENTS = {"zombie_detected", "crash_detected", "update_failed", "update_stop_failed", "pidfile_write_failed",
               "watchdog_revive_failed", "watchdog_giveup", "watchdog_orphan_uvicorn", "watchdog_launcher_missing",
               "health_degraded", "watchdog_revive_no_breakaway"}
_BAD_SUFFIXES = ("_crash", "_start_failed", "_backoff_wait")
_QUIET_EVENTS = {"manager_start", "manager_stop", "health_recovered", "update_done"}
_QUIET_SUFFIXES = ("_start", "_restart_begin", "_stray_killed")


def event_level(rec):
    """'bad' | 'quiet' | ''."""
    name = str(rec.get("event", ""))
    detail = rec.get("detail") if isinstance(rec.get("detail"), dict) else {}
    if name == "console":
        return "bad" if detail.get("bad") else ""
    if name == "control_request":
        # 'Update 진행 중이라 받지 않음' 같은 거절은 관리 프로그램이 제대로 막은 것이라 문제가 아니다
        if detail.get("ok", True) or "받지 않음" in str(detail.get("message", "")):
            return ""
        return "bad"
    if name == "watchdog_revive_result":
        return "" if detail.get("recovered") else "bad"
    if name in _BAD_EVENTS or name.endswith(_BAD_SUFFIXES):
        return "bad"
    if name in _QUIET_EVENTS or name.endswith(_QUIET_SUFFIXES):
        return "quiet"
    return ""


def today_counts(events, today=None):
    """오늘 사건 중 자동 재시작, 비정상 종료, 문제 수."""
    prefix = (today or datetime.now().date()).isoformat()
    out = {"restarts": 0, "crashes": 0, "problems": 0}
    for rec in events:
        if not str(rec.get("ts", "")).startswith(prefix):
            continue
        name = str(rec.get("event", ""))
        if name.endswith("_restart_done") or name == "zombie_detected":
            out["restarts"] += 1
        if name.endswith("_crash") or name == "crash_detected":
            out["crashes"] += 1
        if event_level(rec) == "bad":
            out["problems"] += 1
    return out


def event_label(rec):
    """사건 이름을 한국어 한 줄로. 모르는 이름은 그대로."""
    name = str(rec.get("event", ""))
    detail = rec.get("detail") or {}
    if name == "console" and isinstance(detail, dict):
        return str(detail.get("message", ""))
    if name == "control_request" and isinstance(detail, dict):
        return f"콘솔 요청 {detail.get('action', '')}: {detail.get('message', '')}".strip()
    if name in _EVENT_NAMES:
        text = _EVENT_NAMES[name]
        if name == "watchdog_revive_result" and isinstance(detail, dict):
            text += " (살아남)" if detail.get("recovered") else " (응답 없음)"
        if name == "update_failed" and isinstance(detail, dict) and detail.get("message"):
            text += f": {detail['message']}"
        return text
    for suffix, word in _SUFFIXES:
        if name.endswith(suffix):
            head = name[: -len(suffix)]
            return f"{_PROC_NAMES.get(head, head)} {word}"
    return name


def merged_events(servers_events, n=50, only_bad=False):
    """[(서버 이름, [사건])] → 시각 순(최신이 위) 목록 [(ts, 서버 이름, 한국어, 무게)]."""
    rows = []
    for label, recs in servers_events:
        for rec in recs:
            level = event_level(rec)
            if only_bad and level != "bad":
                continue
            rows.append((str(rec.get("ts", "")), label, event_label(rec), level))
    rows.sort(key=lambda r: r[0], reverse=True)
    return rows[:n]


@dataclass
class Snapshot:
    key: str
    label: str
    problem: str = ""
    state: str = NOT_CONFIGURED
    manager_pid: int | None = None
    status: dict | None = None
    status_age: float | None = None
    health_ok: bool = False
    health_ms: int | None = None
    jobs: dict | None = None             # {"running": n, "pending": n}
    health_data: dict | None = None      # 상태 확인 주소의 JSON(LogBook: 공유 폴더 연결)
    local: dict | None = None            # LogBook 로컬 전용 주소(작업 대기, 워커, 보고서 색인)
    local_at: float | None = None
    proc_started: dict = field(default_factory=dict)   # {프로세스 key: 시작 시각(epoch)}
    today: dict = field(default_factory=dict)           # today_counts()
    events: list = field(default_factory=list)
    logs: dict = field(default_factory=dict)    # {탭 이름: 하위 폴더}


def snapshot(cfg, now=None):
    snap = Snapshot(key=cfg.key, label=cfg.label, problem=cfg.problem)
    if cfg.problem:
        return snap
    manager, pid = manager_liveness(cfg)
    status = control.read_status(cfg.log_dir)
    age = control.status_age(status, now=now)
    ok, ms, hdata = probe(cfg.health_url)
    snap.manager_pid = pid
    snap.status = status
    snap.status_age = age
    snap.health_ok, snap.health_ms = ok, ms
    snap.health_data = hdata if isinstance(hdata, dict) else None
    if cfg.local_url and ok:
        snap.local, snap.local_at = _local_status(cfg.local_url, now)
    for row in (status or {}).get("processes") or []:
        started = _proc_started(row.get("pid"))
        if started:
            snap.proc_started[row.get("key")] = started
    snap.state = classify(manager, status, age, ok)
    if cfg.jobs_url and ok:
        jok, _, data = probe(cfg.jobs_url, timeout=2)
        if jok and isinstance(data, dict) and "running" in data:
            snap.jobs = {"running": int(data.get("running") or 0), "pending": int(data.get("pending") or 0)}
    snap.events = read_events(cfg.log_dir, n=400)
    snap.today = today_counts(snap.events)
    logs = {"관리": "manager"}
    procs = (status or {}).get("processes") or []
    if procs:
        for row in procs:
            if row.get("log"):
                logs[str(row.get("name") or row.get("key"))] = row["log"]
    else:
        for key, sub in cfg.default_logs.items():
            logs[_PROC_NAMES.get(key, key)] = sub
    snap.logs = logs
    return snap


LOCAL_EVERY_SEC = 15.0
_local_cache: dict = {}          # url → (읽은 시각, JSON)
_started_cache: dict = {}        # pid → 시작 시각


def _local_status(url, now=None):
    """로컬 전용 주소는 DB 를 세므로 15초에 한 번만 묻는다. (JSON 이나 None, 읽은 시각)."""
    now = now or time.time()
    at, data = _local_cache.get(url, (0.0, None))
    if now - at >= LOCAL_EVERY_SEC:
        ok, _, fresh = probe(url, timeout=5)
        data = fresh if ok and isinstance(fresh, dict) else None
        at = now
        _local_cache[url] = (at, data)
    return data, (at if data is not None else None)


def _proc_started(pid):
    if not pid:
        return None
    if pid not in _started_cache:
        try:
            _started_cache[pid] = psutil.Process(pid).create_time()
        except Exception:
            return None
    return _started_cache[pid]


def uptime_text(started, now=None):
    """'3시간 12분', '2일 4시간'. 없으면 빈 글."""
    if not isinstance(started, (int, float)):
        return ""
    sec = max(0, int((now or time.time()) - started))
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}일 {h}시간"
    if h:
        return f"{h}시간 {m}분"
    return f"{m}분" if m else f"{sec}초"


# ── 조작 ────────────────────────────────────────────────────────────────
def launch_manager(cfg, *, spawn=subprocess.Popen):
    """관리 프로그램을 숨김 모드로, 콘솔과 떨어진 프로세스로 띄운다(콘솔을 닫아도 산다)."""
    argv = [str(cfg.pythonw), str(cfg.script), "--hidden"]
    kwargs = {"cwd": str(cfg.backend_dir), "close_fds": True}
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        return spawn(argv, creationflags=base | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs)
    except OSError:
        return spawn(argv, creationflags=base, **kwargs)


def send(cfg, status, action, **args):
    """요청 파일을 놓는다. 상태 파일이 없으면(옛 방식) None."""
    if not status or not status.get("instance"):
        return None
    return control.put_request(cfg.log_dir, action, status["instance"], **args)


def wait_manager_gone(cfg, timeout=40, sleep=time.sleep):
    """관리 프로그램이 끝날 때까지 기다린다. 끝났으면 True."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if manager_liveness(cfg)[0] == DEAD:
            return True
        sleep(0.5)
    return False


def fmt_time(epoch):
    if not isinstance(epoch, (int, float)):
        return ""
    return datetime.fromtimestamp(epoch).strftime("%H:%M:%S")
