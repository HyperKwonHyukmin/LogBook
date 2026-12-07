"""Hi-TESS LogBook Server Manager — API(9095)·Worker·보고서 색인 워커·Hi-TESS 안내 페이지(80)를 하나의 GUI 창에서 관리한다.

- 세 자식을 각각 Popen 으로 품고, 로그를 한 창에 Tee 한다.
- 크래시 시 지수 백오프로 자동 재시작(각자 독립 예산).
- API 는 HTTP 좀비 감지 — 3분(15초×12) 응답 없으면 강제 재시작.
- Worker·Index 는 HTTP endpoint 가 없어 프로세스 생존만 판정(BackgroundChild 한 틀).
- Index(41) = `app.report_index.worker --loop`. 145 는 작업 스케줄러를 쓰지 않아 여기서 띄운다.
- Portal(2026-11-30) = `app.portal`. hitess.hd.com(80번)의 메인 페이지와 /logbook, /wbdownload 넘기기. 프로세스 생존만 본다.
- Update 버튼: git pull + requirements 변경 시 pip install + 재시작.
- 중복 실행 방지: 이름 있는 뮤텍스(serverguard/singleton.py) + PID 파일.
- 로그온 자동 시작: install-autostart.ps1 가 shell:startup 폴더에 바로가기 생성.
- 서버 콘솔(계획 81): --hidden 이면 창을 숨긴 채 돌고, logs/control/status.json 을 3초마다 쓰고
  logs/control/req-*.json 요청(Update, 재시작, 모두 끄기 등)을 2초마다 받아 실행한다(serverguard/control.py).
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from tkinter import messagebox, scrolledtext

import psutil

from serverguard import control, diagnostics, events, health, pidfile, proctree
from serverguard.backoff import RestartPolicy
from serverguard.singleton import NamedMutex

BASE_DIR = Path(__file__).resolve().parent      # ...\backend
REPO_ROOT = BASE_DIR.parent                     # ...\Logbook
LOG_DIR = BASE_DIR / "logs"
SCRIPT_PATH = Path(__file__).resolve()

# 서버 콘솔(계획 81)
SERVER_NAME = "logbook"
MUTEX_NAME = "HiTESS-logbook-server-manager"
STATUS_INTERVAL_MS = 3000
REQUEST_INTERVAL_MS = 2000
UI_WAIT_TIMEOUT_SEC = 120
# Update 가 이 경로를 바꾸면 창(관리 프로그램)을 다시 띄워야 새 코드가 돈다
MANAGER_CODE_PATHS = ("backend/server_manager.py", "backend/serverguard")

HEALTH_INTERVAL_MS = health.CHECK_INTERVAL_SEC * 1000
RESTART_DELAY_MS = 3000

# venv 자동 탐색 — .venv 가 없으면 현재 실행 중인 python 사용
_venv_python = BASE_DIR / ".venv" / "Scripts" / "python.exe"
if _venv_python.exists():
    PYTHON = str(_venv_python)
    PIP = str(_venv_python.parent / "pip.exe")
else:
    PYTHON = sys.executable
    PIP = str(Path(sys.executable).parent / "pip.exe")

# 2026-11-24 — app/serve.py 가 uvicorn 프로세스 하나로 9095 와 덧붙인 포트(LOGBOOK_EXTRA_PORTS, 2026-11-30 부터 기본 없음)를 함께 연다.
# 프로세스는 여전히 하나다(NTLM 상태가 메모리 — --workers 를 넣지 않는 것과 같은 이유). 이 창은 9095 로만 상태를 본다.
API_CMD = [PYTHON, "-m", "app.serve"]
WORKER_CMD = [PYTHON, "-m", "app.worker"]
INDEX_CMD = [PYTHON, "-m", "app.report_index.worker", "--loop"]
PORTAL_CMD = [PYTHON, "-m", "app.portal"]     # 2026-11-30 — Hi-TESS 안내 페이지(80번)
HEALTH_URL = "http://127.0.0.1:9095/api/system/health"
API_PORT = 9095

# 자식 python 이 로그를 UTF-8 로 쓰고 버퍼에 묶이지 않게 — Windows 기본 CP949 로
# 출력하면 한글이 깨지고(`��Ŀ`), 버퍼링이 켜져 있으면 급사 시 마지막 줄이 사라진다.
_CHILD_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}

# UI 색
BG = "#1e2130"
PANEL = "#252a3a"
ACCENT = "#4f8ef7"
GREEN = "#3ecf8e"
RED = "#f76f6f"
YELLOW = "#f7c94f"
FG = "#e8eaf0"
FG_DIM = "#8890a8"
LOG_BG = "#161925"
LOG_FG = "#c8d0e0"


class BackgroundChild:
    """HTTP 없이 프로세스 생존만 보는 자식(Worker·Index) 하나의 상태.

    name 은 화면 라벨·로그 머리·이벤트 이름(소문자)에 쓴다. 로그는 logs\\<subdir>\\YYYYMMDD.log."""

    def __init__(self, name, cmd, subdir, tag):
        self.name = name
        self.key = name.lower()
        self.cmd = cmd
        self.subdir = subdir
        self.tag = tag
        self.proc = None
        self.log = events.DailyLogWriter(LOG_DIR, subdir=subdir)
        self.policy = RestartPolicy()
        self.next_restart_at = None     # 예약된 자동 재시작 시각(epoch), 없으면 None
        self.crashes = 0                # 이 관리 프로그램이 뜬 뒤 예기치 않게 끝난 횟수
        self.dot: tk.Label | None = None
        self.label: tk.Label | None = None

    def running(self):
        return self.proc is not None and self.proc.poll() is None


class LogbookManager:
    def __init__(self, root, hidden=False):
        self.root = root
        self.hidden = hidden
        self.started_at = time.time()
        self.instance = control.instance_id(os.getpid(), self.started_at)
        self.mutex = NamedMutex(MUTEX_NAME)
        self.api_proc = None
        self.intentional_stop = False
        self.is_updating = False
        self.api_next_restart_at = None
        self.api_crashes = 0
        self.health_latency_ms = None
        self.git_hash = ""
        self.update_step = ""
        self.last_update = None
        self.code_changed = False
        self.recent_requests = []
        self.manager_log = events.DailyLogWriter(LOG_DIR, subdir="manager")
        self.uvicorn_log = events.DailyLogWriter(LOG_DIR, subdir="uvicorn")
        self.health_tracker = health.HealthTracker()
        self.api_restart_policy = RestartPolicy()
        self.children = [BackgroundChild("Worker", WORKER_CMD, "worker", "worker"),
                         BackgroundChild("Index", INDEX_CMD, "report-index", "index"),
                         BackgroundChild("Portal", PORTAL_CMD, "portal", "portal")]

        if self._abort_if_already_running():
            self.aborted = True
            self.root.destroy()
            return
        self.aborted = False

        self._setup_window()
        self._build_ui()
        if self.hidden:
            self.root.withdraw()
        self._write_pidfile()
        events.append_event(LOG_DIR, "L1", "manager_start", {"pid": os.getpid(), "hidden": self.hidden})
        events.prune_events(LOG_DIR)
        for subdir in ["uvicorn", "manager"] + [c.subdir for c in self.children]:
            events.prune_uvicorn_logs(LOG_DIR, subdir=subdir)
        for req in control.abandon_taken(LOG_DIR):
            # 이전 실행이 처리 도중 죽은 요청 — 다시 실행하지 않는다
            self._remember_request(req, False, "중단됨(이전 관리 프로그램이 처리 도중 끝남)")
        self.git_hash = self._get_git_hash()

        # 프로세스는 mainloop 가 돈 뒤에 띄운다. 먼저 띄우면 로그를 읽는 스레드가 root.after 를 부르다
        # 'main thread is not in main loop' 로 죽는다(남은 프로세스 훑기가 한 번에 약 3초라 mainloop 가 늦게 시작한다.
        # 2026-12-07 계획 81 시험에서 발견). 죽은 스레드는 자식의 출력을 더 읽지 않아 파이프가 차면 자식이 멈춘다.
        self.starting = True
        self.root.after(0, self._status_tick)
        self.root.after(50, self._start_initial)
        self.root.after(HEALTH_INTERVAL_MS, self._health_tick)
        self.root.after(REQUEST_INTERVAL_MS, self._request_tick)
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)

    # ── 중복 실행 차단 ───────────────────────────────────────────────────
    def _find_running_manager(self):
        try:
            pid = pidfile.read(LOG_DIR)
        except Exception:
            return None
        if not pid or pid == os.getpid():
            return None
        try:
            proc = psutil.Process(pid)
            if not proc.is_running():
                return None
            cmdline = proc.cmdline()
            if "server_manager.py" not in " ".join(cmdline).lower():
                return None
            try:
                cwd = proc.cwd()
            except Exception:
                cwd = None
            # 이름만 보면 145 의 WorkBench 관리 프로그램과 헷갈린다(계획 81). 모르면 떠 있는 쪽으로 본다
            if control.is_manager_of(cmdline, cwd, SCRIPT_PATH) is False:
                return None
            return pid
        except Exception:
            return None

    def _abort_if_already_running(self):
        if not self.mutex.acquire():
            other = self._find_running_manager() or "?"
        else:
            other = self._find_running_manager()     # 뮤텍스를 모르는 옛 관리 프로그램이 떠 있을 수 있다
        if other is None:
            return False
        events.append_event(LOG_DIR, "L1", "duplicate_launch_blocked",
                            {"running_pid": other, "hidden": self.hidden})
        self.root.withdraw()
        if self.hidden:
            return True     # 숨김 모드: 보이지 않는 확인 창에서 멈추지 않게 기록만 남기고 끝낸다
        messagebox.showwarning(
            "Hi-TESS LogBook — Server Manager",
            f"이미 실행 중입니다 (PID {other}).\n\n"
            "두 개를 동시에 띄우면 서로의 서버를 종료시킵니다.\n"
            "작업 표시줄에서 기존 창을 찾아 주세요.",
        )
        return True

    def _write_pidfile(self):
        try:
            pidfile.write(LOG_DIR, os.getpid())
        except Exception as exc:
            self._log(f"PID 파일을 쓰지 못했습니다: {exc}", "error")
            events.append_event(LOG_DIR, "L1", "pidfile_write_failed",
                                {"error": f"{type(exc).__name__}: {exc}"[:300]})

    # ── 창 ───────────────────────────────────────────────────────────────
    def _setup_window(self):
        self.root.title("Hi-TESS LogBook — Server Manager")
        self.root.configure(bg=BG)
        self.root.geometry("960x620")
        self.root.minsize(640, 480)

    def _build_ui(self):
        header = tk.Frame(self.root, bg=PANEL, pady=14)
        header.pack(fill="x")
        tk.Label(header, text="Hi-TESS LogBook", font=("Segoe UI", 16, "bold"),
                 bg=PANEL, fg=FG).pack(side="left", padx=20)
        tk.Label(header, text="Server Manager", font=("Segoe UI", 11),
                 bg=PANEL, fg=FG_DIM).pack(side="left")

        state = tk.Frame(self.root, bg=BG, pady=12, padx=20)
        state.pack(fill="x")

        # API 상태
        api_box = tk.Frame(state, bg=BG)
        api_box.pack(side="left", padx=(0, 24))
        self.api_dot = tk.Label(api_box, text="●", font=("Segoe UI", 18), bg=BG, fg=RED)
        self.api_dot.pack(side="left")
        tk.Label(api_box, text="API", font=("Segoe UI", 11, "bold"),
                 bg=BG, fg=FG).pack(side="left", padx=(4, 2))
        self.api_label = tk.Label(api_box, text="Stopped", font=("Segoe UI", 11),
                                  bg=BG, fg=RED)
        self.api_label.pack(side="left", padx=(4, 0))
        self.api_port = tk.Label(api_box, text="", font=("Segoe UI", 9),
                                 bg=BG, fg=FG_DIM)
        self.api_port.pack(side="left", padx=(6, 0))

        # Worker·Index 상태
        for child in self.children:
            box = tk.Frame(state, bg=BG)
            box.pack(side="left", padx=(0, 24))
            child.dot = tk.Label(box, text="●", font=("Segoe UI", 18), bg=BG, fg=RED)
            child.dot.pack(side="left")
            tk.Label(box, text=child.name, font=("Segoe UI", 11, "bold"),
                     bg=BG, fg=FG).pack(side="left", padx=(4, 2))
            child.label = tk.Label(box, text="Stopped", font=("Segoe UI", 11), bg=BG, fg=RED)
            child.label.pack(side="left", padx=(4, 0))

        # 버튼
        btn_frame = tk.Frame(state, bg=BG)
        btn_frame.pack(side="right")
        self.toggle_btn = tk.Button(btn_frame, text="Stop All", width=10,
                                    font=("Segoe UI", 10, "bold"),
                                    bg=RED, fg="white", activebackground="#d45f5f",
                                    relief="flat", cursor="hand2", pady=6,
                                    command=self._toggle_all)
        self.toggle_btn.pack(side="left", padx=(0, 8))
        self.update_btn = tk.Button(btn_frame, text="⟳  Update", width=12,
                                    font=("Segoe UI", 10, "bold"),
                                    bg=ACCENT, fg="white", activebackground="#3a7ae0",
                                    relief="flat", cursor="hand2", pady=6,
                                    command=self._run_update)
        self.update_btn.pack(side="left")

        tk.Frame(self.root, bg=PANEL, height=1).pack(fill="x")
        log_header = tk.Frame(self.root, bg=BG, pady=6, padx=20)
        log_header.pack(fill="x")
        tk.Label(log_header, text="Server Log", font=("Segoe UI", 9, "bold"),
                 bg=BG, fg=FG_DIM).pack(side="left")
        self.clear_btn = tk.Button(log_header, text="Clear", font=("Segoe UI", 8),
                                   bg=PANEL, fg=FG_DIM, activebackground=BG,
                                   relief="flat", cursor="hand2", pady=2, padx=8,
                                   command=self._clear_log)
        self.clear_btn.pack(side="right")

        self.log_text = scrolledtext.ScrolledText(
            self.root, font=("Consolas", 9),
            bg=LOG_BG, fg=LOG_FG, insertbackground=LOG_FG,
            relief="flat", bd=0, wrap="word", state="disabled",
            padx=12, pady=8
        )
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log_text.tag_config("info", foreground=LOG_FG)
        self.log_text.tag_config("success", foreground=GREEN)
        self.log_text.tag_config("warning", foreground=YELLOW)
        self.log_text.tag_config("error", foreground=RED)
        self.log_text.tag_config("dim", foreground=FG_DIM)
        self.log_text.tag_config("api", foreground="#8bc1ff")
        self.log_text.tag_config("worker", foreground="#f7c994")
        self.log_text.tag_config("index", foreground="#c9a7f7")
        self.log_text.tag_config("portal", foreground="#8fe3c8")

    def _log(self, message, tag="info", persist=True):
        """창의 로그 칸에 한 줄. persist 면 logs/manager/ 에도 남긴다(서버 콘솔이 숨김 모드의 진행을 읽는다).
        자식 프로세스의 줄은 이미 각자의 로그 파일에 있으므로 persist=False 로 부른다."""
        if persist:
            self.manager_log.write(f"[{tag}] {message}")
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{timestamp}] ", "dim")
        self.log_text.insert("end", message + "\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_api_state(self, running):
        if running:
            self.api_dot.configure(fg=GREEN)
            self.api_label.configure(text="Running", fg=GREEN)
            self.api_port.configure(text="  :9095")
        else:
            self.api_dot.configure(fg=RED)
            self.api_label.configure(text="Stopped", fg=RED)
            self.api_port.configure(text="")

    def _set_child_state(self, child, running):
        color = GREEN if running else RED
        child.dot.configure(fg=color)
        child.label.configure(text="Running" if running else "Stopped", fg=color)

    def _kill_port(self, port):
        try:
            result = subprocess.run(["netstat", "-ano"], capture_output=True, text=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            pids = set()
            for line in result.stdout.splitlines():
                if f":{port}" in line and ("LISTENING" in line or "0.0.0.0:0" in line):
                    parts = line.split()
                    if parts:
                        pids.add(parts[-1])
            for pid in pids:
                if pid.isdigit() and pid != "0":
                    subprocess.run(["taskkill", "/PID", pid, "/F"],
                                   capture_output=True,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                    self._log(f"  기존 포트 {port} 프로세스 종료: PID {pid}", "warning")
        except Exception as e:
            self._log(f"  포트 정리 중 오류: {e}", "error")

    # ── API 시작/스트리밍/종료 ──────────────────────────────────────────
    def _start_api(self):
        if self.api_proc and self.api_proc.poll() is None:
            return True
        self.intentional_stop = False
        self._log("API 시작 중...", "info")
        self._kill_port(API_PORT)
        try:
            self.api_proc = subprocess.Popen(
                API_CMD, cwd=str(BASE_DIR),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                env=_CHILD_ENV,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            self.health_tracker.reset()
            self.api_next_restart_at = None
            self._set_api_state(True)
            self._log(f"API 시작됨 (PID {self.api_proc.pid}, :{API_PORT})", "success")
            events.append_event(LOG_DIR, "L1", "api_start", {"pid": self.api_proc.pid})
            threading.Thread(target=self._stream_api,
                             args=(self.api_proc,), daemon=True).start()
            return True
        except OSError as exc:
            self._log(f"API 시작 실패: {type(exc).__name__}: {exc}", "error")
            events.append_event(LOG_DIR, "L1", "api_start_failed",
                                {"error": f"{type(exc).__name__}: {exc}"[:300]})
            return False

    def _stream_api(self, proc):
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            self.uvicorn_log.write(line)
            tag = "api"
            lower = line.lower()
            if "error" in lower:
                tag = "error"
            elif "warning" in lower:
                tag = "warning"
            elif "application startup complete" in lower or "started server" in lower:
                tag = "success"
            self.root.after(0, self._log, "[API] " + line, tag, False)
        self.root.after(0, self._on_api_exit, proc)

    def _on_api_exit(self, proc):
        if proc is not self.api_proc:
            return
        self._set_api_state(False)
        if self.is_updating or self.intentional_stop:
            return
        self._log("API 가 예기치 않게 종료되었습니다.", "error")
        self.api_crashes += 1
        detail = diagnostics.collect()
        if self.api_proc is not None:
            detail["crashed_pid"] = self.api_proc.pid
            detail["exit_code"] = self.api_proc.poll()
        events.append_event(LOG_DIR, "L1", "api_crash", detail)
        self._schedule_api_restart()

    # ── Worker·Index 시작/스트리밍/종료 ────────────────────────────────
    def _kill_strays(self, *children):
        """이 backend 의 같은 명령으로 떠 있는데 이 창이 품지 않은 프로세스(창이 강제로 꺼지며 남긴 고아)를 끝낸다.

        API 의 _kill_port 와 같은 자리. 남겨 두면 Index 는 잠금에 막혀 못 뜨고, Worker 는 옛 코드로 작업을 계속 처리한다(41).
        venv python.exe 는 실제 python 을 자식으로 띄우므로 찾은 프로세스의 자손까지 끝낸다.
        모든 프로세스의 명령줄을 읽는 훑기는 한 번에 약 3초(개발 PC 2026-12-07, 프로세스 454개)라 여러 자식을 한 번에 훑는다."""
        targets = [(child, " ".join(child.cmd[1:]).lower()) for child in children]
        if not targets:
            return
        base = str(BASE_DIR).lower()
        own = {os.getpid()} | {p.pid for p in psutil.Process().children(recursive=True)}
        for proc in psutil.process_iter(["pid", "cmdline"]):
            try:
                cmdline = " ".join(proc.info["cmdline"] or []).lower()
                if proc.pid in own or base not in cmdline:
                    continue
                child = next((c for c, needle in targets if needle in cmdline), None)
                if child is None:
                    continue
                victims = [proc] + proc.children(recursive=True)
                for victim in victims:
                    victim.kill()
                psutil.wait_procs(victims, timeout=5)
                self._log(f"  남아 있던 {child.name} 프로세스 종료: PID {proc.pid}", "warning")
                events.append_event(LOG_DIR, "L1", f"{child.key}_stray_killed", {"pid": proc.pid})
            except psutil.Error:
                continue

    def _start_child(self, child, check_strays=True):
        if child.running():
            return True
        self._log(f"{child.name} 시작 중...", "info")
        if check_strays:
            self._kill_strays(child)
        try:
            child.proc = subprocess.Popen(
                child.cmd, cwd=str(BASE_DIR),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                env=_CHILD_ENV,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            child.next_restart_at = None
            self._set_child_state(child, True)
            self._log(f"{child.name} 시작됨 (PID {child.proc.pid})", "success")
            events.append_event(LOG_DIR, "L1", f"{child.key}_start", {"pid": child.proc.pid})
            threading.Thread(target=self._stream_child,
                             args=(child, child.proc), daemon=True).start()
            return True
        except OSError as exc:
            self._log(f"{child.name} 시작 실패: {type(exc).__name__}: {exc}", "error")
            events.append_event(LOG_DIR, "L1", f"{child.key}_start_failed",
                                {"error": f"{type(exc).__name__}: {exc}"[:300]})
            return False

    def _stream_child(self, child, proc):
        for line in proc.stdout:
            line = line.rstrip()
            if not line:
                continue
            child.log.write(line)
            tag = child.tag
            lower = line.lower()
            if "error" in lower:
                tag = "error"
            elif "warning" in lower:
                tag = "warning"
            self.root.after(0, self._log, f"[{child.name}] " + line, tag, False)
        self.root.after(0, self._on_child_exit, child, proc)

    def _on_child_exit(self, child, proc):
        if proc is not child.proc:
            return
        self._set_child_state(child, False)
        if self.is_updating or self.intentional_stop:
            return
        self._log(f"{child.name} 가 예기치 않게 종료되었습니다.", "error")
        child.crashes += 1
        detail = {"crashed_pid": proc.pid, "exit_code": proc.poll()}
        events.append_event(LOG_DIR, "L1", f"{child.key}_crash", detail)
        self._schedule_child_restart(child)

    # ── 자동 재시작 ─────────────────────────────────────────────────────
    def _schedule_api_restart(self):
        now = time.monotonic()
        action, delay = self.api_restart_policy.on_crash(now)
        if action == "wait":
            minutes = round(delay / 60, 1)
            self._log(f"API 연속 실패 — {minutes}분 뒤 다시 시도.", "error")
            events.append_event(LOG_DIR, "L1", "api_backoff_wait",
                                {"delay_sec": round(delay),
                                 "level": self.api_restart_policy.backoff_level})
            self.api_next_restart_at = time.time() + delay
            self.root.after(int(delay * 1000), self._api_restart_fire)
            return
        self._log(f"{RESTART_DELAY_MS // 1000}초 뒤 API 자동 재시작.", "warning")
        self.api_next_restart_at = time.time() + RESTART_DELAY_MS / 1000
        self.root.after(RESTART_DELAY_MS, self._api_restart_fire)

    def _schedule_child_restart(self, child):
        now = time.monotonic()
        action, delay = child.policy.on_crash(now)
        if action == "wait":
            minutes = round(delay / 60, 1)
            self._log(f"{child.name} 연속 실패 — {minutes}분 뒤 다시 시도.", "error")
            events.append_event(LOG_DIR, "L1", f"{child.key}_backoff_wait",
                                {"delay_sec": round(delay), "level": child.policy.backoff_level})
            child.next_restart_at = time.time() + delay
            self.root.after(int(delay * 1000), self._child_restart_fire, child)
            return
        self._log(f"{RESTART_DELAY_MS // 1000}초 뒤 {child.name} 자동 재시작.", "warning")
        child.next_restart_at = time.time() + RESTART_DELAY_MS / 1000
        self.root.after(RESTART_DELAY_MS, self._child_restart_fire, child)

    def _api_restart_fire(self):
        if self.is_updating or self.intentional_stop:
            return
        if self.api_proc and self.api_proc.poll() is None:
            return
        if self._start_api():
            events.append_event(LOG_DIR, "L1", "api_restart_done", {"reason": "crash"})
        else:
            self._schedule_api_restart()

    def _child_restart_fire(self, child):
        if self.is_updating or self.intentional_stop:
            return
        if child.running():
            return
        if self._start_child(child):
            events.append_event(LOG_DIR, "L1", f"{child.key}_restart_done", {"reason": "crash"})
        else:
            self._schedule_child_restart(child)

    # ── 좀비 감지 (API 만, Worker·Index 는 HTTP endpoint 없음) ──────────
    def _health_tick(self):
        self.root.after(HEALTH_INTERVAL_MS, self._health_tick)
        proc = self.api_proc
        if self.is_updating or not (proc and proc.poll() is None):
            self.health_tracker.reset()
            return
        threading.Thread(target=self._probe_health, args=(proc,), daemon=True).start()

    def _probe_health(self, proc):
        started = time.monotonic()
        ok = health.probe(url=HEALTH_URL)
        latency_ms = round((time.monotonic() - started) * 1000) if ok else None
        self.root.after(0, self._on_health_result, ok, proc, latency_ms)

    def _on_health_result(self, ok, proc, latency_ms=None):
        if proc is not self.api_proc:
            return
        if ok:
            self.health_latency_ms = latency_ms
        state, changed = self.health_tracker.record(ok, now=time.time())
        if not changed:
            return
        if state == health.HEALTHY:
            self._log("API 응답 회복.", "success")
            events.append_event(LOG_DIR, "L1", "health_recovered")
            self.api_restart_policy.record_success()
        elif state == health.SUSPECT:
            self._log("API 응답 없음 — 관찰 중.", "warning")
            events.append_event(LOG_DIR, "L1", "health_degraded",
                                {"fail_streak": self.health_tracker.fail_streak})
        elif state == health.ZOMBIE:
            self._force_restart_zombie()

    def _force_restart_zombie(self):
        if self.api_proc is None or self.api_proc.poll() is not None:
            self.health_tracker.reset()
            return
        pid = self.api_proc.pid
        self._log("3분간 응답 없음 — API 강제 재시작.", "error")
        self.api_crashes += 1
        snapshot = diagnostics.collect(uvicorn_pid=pid)
        children = proctree.snapshot_tree(pid)
        snapshot["fail_streak"] = self.health_tracker.fail_streak
        last_ok = self.health_tracker.last_ok_at
        snapshot["last_ok"] = (
            datetime.fromtimestamp(last_ok, tz=timezone.utc).astimezone().isoformat(timespec="seconds")
            if last_ok is not None else None
        )
        snapshot["children"] = children
        events.append_event(LOG_DIR, "L1", "zombie_detected", snapshot)
        events.append_event(LOG_DIR, "L1", "api_restart_begin", {"reason": "zombie"})

        if self.api_proc and self.api_proc.poll() is None:
            try:
                self.api_proc.terminate()
                try:
                    self.api_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.api_proc.kill()
            except Exception as exc:
                self._log(f"  API 종료 실패: {exc}", "error")
        self.api_proc = None
        self._set_api_state(False)

        if children:
            try:
                attempted = proctree.kill_survivors(children)
                if attempted:
                    self._log(f"  자손 프로세스 {len(attempted)}개 정리", "warning")
                    events.append_event(LOG_DIR, "L1", "orphan_killed",
                                        {"attempted": len(attempted),
                                         "entries": attempted})
            except Exception as exc:
                events.append_event(LOG_DIR, "L1", "orphan_cleanup_failed",
                                    {"error": f"{type(exc).__name__}: {exc}"[:300]})

        self._kill_port(API_PORT)
        self.health_tracker.reset()

        now = time.monotonic()
        action, delay = self.api_restart_policy.on_crash(now)
        if action == "wait":
            self.api_next_restart_at = time.time() + delay
            self.root.after(int(delay * 1000), self._api_restart_fire)
        else:
            self.api_next_restart_at = time.time() + RESTART_DELAY_MS / 1000
            self.root.after(RESTART_DELAY_MS, self._api_restart_fire)

    # ── 수동 Stop/Start ────────────────────────────────────────────────
    def _stop_api(self):
        if self.api_proc and self.api_proc.poll() is None:
            self._log("API 중지...", "warning")
            try:
                self.api_proc.terminate()
                try:
                    self.api_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.api_proc.kill()
            except Exception as exc:
                self._log(f"  API 종료 실패: {exc}", "error")
            self.api_proc = None
        self._set_api_state(False)

    def _stop_child(self, child):
        if child.running():
            self._log(f"{child.name} 중지...", "warning")
            try:
                child.proc.terminate()
                try:
                    child.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.proc.kill()
            except Exception as exc:
                self._log(f"  {child.name} 종료 실패: {exc}", "error")
            child.proc = None
        self._set_child_state(child, False)

    def _stop_children(self):
        for child in self.children:
            self._stop_child(child)

    def _any_running(self):
        return bool((self.api_proc and self.api_proc.poll() is None)
                    or any(c.running() for c in self.children))

    def _stop_all(self):
        """모두 끈다. 여러 번 불러도 같다(멱등). 예약된 자동 재시작은 intentional_stop 을 보고 그냥 지나간다."""
        self.intentional_stop = True
        self.api_next_restart_at = None
        for child in self.children:
            child.next_restart_at = None
        self._stop_api()
        self._stop_children()
        self._log("모든 서비스가 중지되었습니다.", "warning")
        self._sync_toggle_btn()

    def _start_all(self):
        """꺼진 것만 켠다. 여러 번 불러도 같다(멱등)."""
        self.intentional_stop = False
        self.api_restart_policy.reset()
        if not self._start_api():
            self._schedule_api_restart()
        self._kill_strays(*[c for c in self.children if not c.running()])
        for child in self.children:
            child.policy.reset()
            if not self._start_child(child, check_strays=False):
                self._schedule_child_restart(child)
        self._sync_toggle_btn()

    def _start_initial(self):
        try:
            self._start_all()
        finally:
            self.starting = False

    def _sync_toggle_btn(self):
        if self.intentional_stop:
            self.toggle_btn.configure(text="Start All", bg=GREEN, activebackground="#2db87a")
        else:
            self.toggle_btn.configure(text="Stop All", bg=RED, activebackground="#d45f5f")

    def _toggle_all(self):
        """창의 단추. 서버 콘솔 요청은 이 토글을 쓰지 않고 _stop_all, _start_all 을 직접 부른다
        (같은 중지 요청이 두 번 오면 토글은 서버를 다시 켠다)."""
        if self._any_running():
            self._stop_all()
        else:
            self._start_all()

    # ── Update ─────────────────────────────────────────────────────────
    def _run_update(self):
        if self.is_updating:
            return
        self.is_updating = True
        self.update_btn.configure(state="disabled", text="Updating...")
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _on_ui_and_wait(self, fn, timeout=UI_WAIT_TIMEOUT_SEC):
        """화면 스레드에서 fn 을 돌리고 끝날 때까지 기다린다(업데이트 스레드에서 부른다).

        (성공 여부, 실패 설명)을 돌려준다. 예전에는 시간을 넘기거나 fn 이 실패해도 Update 가 pip 와 재시작으로
        넘어갔다(계획 81 검토)."""
        done = threading.Event()
        errors = []

        def run():
            try:
                fn()
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
            finally:
                done.set()

        self.root.after(0, run)
        if not done.wait(timeout=timeout):
            return False, f"{timeout}초 안에 끝나지 않음"
        if errors:
            return False, errors[0]
        return True, ""

    def _update_worker(self):
        """2026-11-19 — 순서: 서버가 도는 채로 git pull → 서비스 중지 → (requirements 가 바뀌었으면) pip → 재시작.
        예전에는 먼저 끄고 pull 해서 GitHub 에서 받는 시간(사내망에서 가끔 느림)만큼 검색이 멈춰 있었고(사용자 신고:
        Update 직후 검색이 회색 줄로 한동안 멈춤), pull 이 실패하면 서버가 꺼진 채로 남았다.
        pull 과 중지 사이의 짧은 틈에 돌던 프로세스가 새 코드를 늦게 import 할 수 있지만, 곧바로 끄고 다시 띄운다."""
        self.root.after(0, self._log, "=" * 50, "dim")
        self.root.after(0, self._log, "업데이트 시작.", "info")
        started = time.time()

        self.update_step = "1/4 git pull"
        self.root.after(0, self._log, "[1/4] git pull origin main (서비스는 그대로 돈다)", "info")
        before = self._get_git_hash()
        if before:
            self.root.after(0, self._log, f"  Before: {before}", "dim")
        ok, lines = self._run_cmd_capture(["git", "pull", "origin", "main"],
                                           cwd=str(REPO_ROOT))
        if not ok:
            self.root.after(0, self._log, "git pull 실패. Update aborted — 서비스는 옛 코드로 계속 돈다.", "error")
            for line in lines[-5:]:
                self.root.after(0, self._log, f"  {line}", "error")
            self._record_update(started, False, before, before, "git pull 실패: " + (lines[-1] if lines else ""))
            self._finish_update()
            return
        after = self._get_git_hash()
        if after:
            self.root.after(0, self._log, f"  After:  {after}", "dim")
        code_changed = bool(before and after and before != after and self._manager_code_changed(before, after))
        if code_changed:
            self.code_changed = True
            self.root.after(0, self._log, "  관리 프로그램 코드가 바뀌었습니다. 이 창(관리 프로그램)을 다시 띄워야 반영됩니다.", "warning")

        self.update_step = "2/4 서비스 중지"
        self.root.after(0, self._log, "[2/4] 서비스 중지", "info")
        for stop in (self._stop_api, self._stop_children):
            stopped, why = self._on_ui_and_wait(stop)
            if not stopped:
                # 화면 스레드가 막혔거나 중지가 실패했다. pip 와 재시작으로 넘어가지 않고 꺼진 것만 다시 켠다
                self.root.after(0, self._log, f"서비스 중지 실패({why}). Update 를 멈춥니다.", "error")
                events.append_event(LOG_DIR, "L1", "update_stop_failed", {"error": why[:300]})
                self.root.after(0, self._post_update_start)
                self._record_update(started, False, before, after, f"서비스 중지 실패: {why}", code_changed)
                self._finish_update()
                return

        self.update_step = "3/4 의존성 확인"
        self.root.after(0, self._log, "[3/4] 의존성 변경 확인", "info")
        if self._requirements_changed():
            self.root.after(0, self._log, "  requirements.txt 변경 — pip install", "warning")
            self._run_cmd([PIP, "install", "-r", "requirements.txt"], cwd=str(BASE_DIR))
        else:
            self.root.after(0, self._log, "  의존성 변경 없음", "dim")

        self.update_step = "4/4 서비스 재시작"
        self.root.after(0, self._log, "[4/4] 서비스 재시작", "success")
        self.root.after(0, self._post_update_start)
        time.sleep(5)
        self._health_check_after_update()
        self.root.after(0, self._log, "업데이트 완료.", "success")
        self.root.after(0, self._log, "=" * 50, "dim")
        self._record_update(started, True, before, after, "", code_changed)
        self._finish_update()

    def _post_update_start(self):
        self._start_all()

    def _record_update(self, started, ok, before, after, message, code_changed=False):
        """서버 콘솔이 볼 마지막 Update 결과(status.json 의 update.last)."""
        self.last_update = {"started_at": started, "finished_at": time.time(), "ok": ok,
                            "before": before, "after": after, "message": message[:300],
                            "manager_code_changed": code_changed}
        if after:
            self.git_hash = after
        events.append_event(LOG_DIR, "L1", "update_done" if ok else "update_failed",
                            {"before": before, "after": after, "message": message[:300]})

    def _manager_code_changed(self, before, after):
        try:
            r = subprocess.run(["git", "diff", "--name-only", before, after, "--", *MANAGER_CODE_PATHS],
                               cwd=str(REPO_ROOT), capture_output=True, text=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            return r.returncode != 0 or bool(r.stdout.strip())
        except Exception:
            return True

    def _get_git_hash(self):
        try:
            r = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                               cwd=str(REPO_ROOT),
                               capture_output=True, text=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""

    def _run_cmd_capture(self, cmd, cwd):
        lines = []
        try:
            proc = subprocess.Popen(cmd, cwd=cwd,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace",
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    lines.append(line)
                    self.root.after(0, self._log, f"  {line}", "dim")
            proc.wait()
            return proc.returncode == 0, lines
        except Exception as e:
            self.root.after(0, self._log, f"  오류: {e}", "error")
            return False, [str(e)]

    def _requirements_changed(self):
        try:
            r = subprocess.run(
                ["git", "diff", "HEAD@{1}", "HEAD", "--", "backend/requirements.txt"],
                cwd=str(REPO_ROOT), capture_output=True, text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            if r.returncode != 0:
                return True
            return bool(r.stdout.strip())
        except Exception:
            return True

    def _run_cmd(self, cmd, cwd):
        try:
            proc = subprocess.Popen(cmd, cwd=cwd,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace",
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    self.root.after(0, self._log, f"  {line}", "dim")
            proc.wait()
            return proc.returncode == 0
        except Exception as e:
            self.root.after(0, self._log, f"  오류: {e}", "error")
            return False

    def _health_check_after_update(self):
        try:
            req = urllib.request.urlopen(HEALTH_URL, timeout=5)
            data = json.loads(req.read().decode())
            ver = data.get("version", "?")
            self.root.after(0, self._log, f"  Server: v{ver}", "success")
        except Exception as e:
            self.root.after(0, self._log, f"  헬스 체크 실패: {e}", "warning")

    def _finish_update(self):
        self.is_updating = False
        self.update_step = ""
        self.root.after(0, self.update_btn.configure,
                        {"state": "normal", "text": "⟳  Update"})

    # ── 서버 콘솔 연결(계획 81) ─────────────────────────────────────────
    def _process_rows(self):
        def state(running, next_at):
            if running:
                return "running"
            if self.is_updating:
                return "updating"
            if getattr(self, "starting", False):
                return "starting"
            if self.intentional_stop:
                return "stopped"
            return "restarting" if next_at else "down"

        api = self.api_proc if (self.api_proc and self.api_proc.poll() is None) else None
        rows = [{"key": "api", "name": "API", "port": API_PORT,
                 "pid": api.pid if api else None,
                 "state": state(api is not None, self.api_next_restart_at),
                 "next_restart_at": self.api_next_restart_at, "crashes": self.api_crashes}]
        rows[0]["log"] = "uvicorn"
        for child in self.children:
            proc = child.proc if child.running() else None
            rows.append({"key": child.key, "name": child.name,
                         "port": 80 if child.key == "portal" else None,
                         "pid": proc.pid if proc else None,
                         "state": state(proc is not None, child.next_restart_at),
                         "next_restart_at": child.next_restart_at, "crashes": child.crashes,
                         "log": child.subdir})
        return rows

    def _status_data(self):
        return {
            "server": SERVER_NAME,
            "instance": self.instance,
            "manager_pid": os.getpid(),
            "started_at": self.started_at,
            "hidden": self.hidden,
            "window_visible": self.root.state() != "withdrawn",
            "intentional_stop": self.intentional_stop,
            "processes": self._process_rows(),
            "health": {"state": self.health_tracker.state, "fail_streak": self.health_tracker.fail_streak,
                       "last_ok_at": self.health_tracker.last_ok_at, "latency_ms": self.health_latency_ms},
            "git": {"hash": self.git_hash},
            "update": {"running": self.is_updating, "step": self.update_step, "last": self.last_update},
            "code_changed": self.code_changed,
            "requests": self.recent_requests,
        }

    def _status_tick(self):
        """3초마다 status.json. 화면 스레드에서 쓰므로 화면 스레드가 막히면 멈추고, 콘솔은 그것으로 '응답 없음'을 안다."""
        self.root.after(STATUS_INTERVAL_MS, self._status_tick)
        try:
            control.write_status(LOG_DIR, self._status_data())
        except Exception as exc:
            self.manager_log.write(f"[error] status.json 쓰기 실패: {type(exc).__name__}: {exc}")

    def _remember_request(self, req, ok, message):
        self.recent_requests = ([{"id": req.get("id"), "action": req.get("action"), "ok": ok,
                                  "message": message, "at": time.time()}] + self.recent_requests)[:10]
        events.append_event(LOG_DIR, "L1", "control_request",
                            {"id": req.get("id"), "action": req.get("action"), "ok": ok, "message": message})

    def _request_tick(self):
        self.root.after(REQUEST_INTERVAL_MS, self._request_tick)
        try:
            taken = control.take_requests(LOG_DIR, self.instance)
        except Exception as exc:
            self.manager_log.write(f"[error] 요청 읽기 실패: {type(exc).__name__}: {exc}")
            return
        reasons = {control.EXPIRED: "버림(너무 오래된 요청)",
                   control.OTHER_INSTANCE: "버림(이전 관리 프로그램에 보낸 요청)",
                   control.BROKEN: "버림(읽을 수 없는 요청 파일)",
                   control.UNKNOWN_ACTION: "버림(모르는 요청)"}
        for req, verdict in taken:
            if verdict != control.RUN:
                self._remember_request(req, False, reasons.get(verdict, verdict))
                continue
            try:
                ok, message = self._run_request(req)
            except Exception as exc:
                ok, message = False, f"실패: {type(exc).__name__}: {exc}"[:300]
            control.finish(req)
            self._remember_request(req, ok, message)

    def _run_request(self, req):
        """요청 하나를 실행하고 (성공, 설명)을 돌려준다. 한 번에 하나: Update 가 도는 동안은 받지 않는다."""
        action = req.get("action")
        args = req.get("args") or {}
        if action in ("show_window", "hide_window"):
            if action == "show_window":
                self.root.deiconify()
                self.root.lift()
            else:
                self.root.withdraw()
            return True, "창을 " + ("보임" if action == "show_window" else "숨김")
        if self.is_updating:
            return False, "Update 진행 중이라 받지 않음"
        self._log(f"서버 콘솔 요청: {action} {args or ''}".rstrip(), "info")
        if action == "update":
            self._run_update()
            return True, "Update 시작"
        if action == "stop_all":
            self._stop_all()
            return True, "모두 끔"
        if action == "start_all":
            self._start_all()
            return True, "모두 켬"
        if action == "restart":
            target = str(args.get("target") or "all").lower()
            if target == "all":
                self._stop_all()
                self._start_all()
                return True, "모두 다시 시작"
            if target == "api":
                self._stop_api()
                self.intentional_stop = False
                self.api_restart_policy.reset()
                if not self._start_api():
                    self._schedule_api_restart()
                    return False, "API 시작 실패(자동 재시작 예약)"
                return True, "API 다시 시작"
            for child in self.children:
                if child.key == target:
                    self._stop_child(child)
                    self.intentional_stop = False
                    child.policy.reset()
                    if not self._start_child(child):
                        self._schedule_child_restart(child)
                        return False, f"{child.name} 시작 실패(자동 재시작 예약)"
                    return True, f"{child.name} 다시 시작"
            return False, f"모르는 대상: {target}"
        if action == "quit":
            self.root.after(500, self._on_close)     # 결과를 status.json 에 한 번 남길 틈을 둔다
            return True, "관리 프로그램을 끝냄(서버도 끔)"
        return False, f"모르는 요청: {action}"

    # ── 종료 ───────────────────────────────────────────────────────────
    def _on_window_close(self):
        """창의 X. 숨김 모드(서버 콘솔이 띄움)에서는 창만 숨긴다 — 문제를 보려고 연 창을 닫다가 서버를 끄지 않게.
        서버를 끄는 것은 서버 콘솔의 [모두 끄기]나 관리 프로그램 끝내기."""
        if self.hidden:
            self.root.withdraw()
            self._log("창을 숨겼습니다(서버는 그대로 돎).", "dim")
            return
        self._on_close()

    def _on_close(self):
        self.intentional_stop = True
        self._stop_api()
        self._stop_children()
        events.append_event(LOG_DIR, "L1", "manager_stop")
        pidfile.clear(LOG_DIR)
        try:
            control.write_status(LOG_DIR, {**self._status_data(), "stopped": True})
        except Exception:
            pass
        self.uvicorn_log.close()
        self.manager_log.close()
        for child in self.children:
            child.log.close()
        self.root.destroy()


def _redirect_output_for_hidden():
    """pythonw 로 돌면 표준 출력과 오류가 없다. 잡히지 않은 오류가 아무 데도 안 남지 않게 파일로 돌린다."""
    folder = LOG_DIR / "manager"
    folder.mkdir(parents=True, exist_ok=True)
    stream = open(folder / "stderr.log", "a", encoding="utf-8", buffering=1)
    stream.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} 시작 (PID {os.getpid()}) =====\n")
    sys.stdout = stream
    sys.stderr = stream

    def hook(exc_type, exc, tb):
        import traceback
        traceback.print_exception(exc_type, exc, tb, file=stream)

    sys.excepthook = hook
    threading.excepthook = lambda args: hook(args.exc_type, args.exc_value, args.exc_traceback)
    return hook


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hi-TESS LogBook Server Manager")
    parser.add_argument("--hidden", action="store_true", help="창을 숨긴 채 돈다(서버 콘솔이 띄울 때, 계획 81)")
    opts = parser.parse_args()
    hook = _redirect_output_for_hidden() if opts.hidden else None
    root = tk.Tk()
    if hook is not None:
        root.report_callback_exception = hook
    app = LogbookManager(root, hidden=opts.hidden)
    if not app.aborted:
        root.mainloop()
