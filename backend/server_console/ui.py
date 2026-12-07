"""서버 콘솔 화면(tkinter). 상태는 뒤 스레드가 2초마다 모으고 화면 스레드는 그리기만 한다.

배치(2026-12-07 확장): 맨 위 한 줄 판정 → 세 칸 [WorkBench | LogBook | Hi-TESS 웹페이지] → 아래 탭 [사건 기록 | 로그 | 오늘 추이].
판정 규칙은 verdict.py, 웹페이지 숫자는 portal.py, 콘솔이 쌓는 기록은 history.py.
"""
import os
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, scrolledtext

import psutil

from . import history
from . import portal as web
from . import servers as sv
from . import verdict
from .config import PACKAGE_DIR

POLL_SEC = 2.0
WEB_EVERY_SEC = 10.0          # 웹페이지 파일(접속 통계는 Portal 이 30초마다 저장)
COUNT_EVERY_SEC = 10.0        # 로그 탭의 오류 수
RAISE_FILENAME = "console-raise"
PUBLIC_URL = "http://hitess.hd.com"

BG = "#1e2130"
PANEL = "#252a3a"
PANEL2 = "#2c3246"
LINE = "#343b52"
ACCENT = "#4f8ef7"
GREEN = "#3ecf8e"
RED = "#f78080"
YELLOW = "#f7c94f"
GREY = "#7d859f"
FG = "#e8eaf0"
FG_DIM = "#a3abc2"           # PANEL 위 6.0:1, BG 위 6.6:1
FG_FAINT = "#868ea8"         # 평상시 사건(흐리게) — LOG_BG 위 5.0:1
LOG_BG = "#161925"
LOG_FG = "#c8d0e0"
WB_TINT = "#8bc1ff"
LB_TINT = "#8fe3c8"
CON_TINT = "#d9b8ff"
FONT = "Malgun Gothic"
MONO = "Consolas"

PROC_TEXT = {"running": ("정상", GREEN), "starting": ("시작 중", YELLOW), "restarting": ("다시 띄우는 중", YELLOW),
             "updating": ("Update 중", YELLOW), "stopped": ("꺼 둠", FG_DIM), "down": ("꺼짐", RED)}
STATE_TEXT = {sv.OK: ("정상", GREEN), sv.STALE: ("응답 없음", RED), sv.LEGACY: ("옛 방식(창 모드)", YELLOW),
              sv.ORPHAN: ("관리 프로그램 없음", RED), sv.DOWN: ("꺼짐", RED), sv.UNKNOWN: ("확인 불가", YELLOW),
              sv.NOT_CONFIGURED: ("설정 필요", FG_DIM)}
STATE_HELP = {
    sv.STALE: "관리 프로그램이 상태를 15초 넘게 쓰지 않습니다(화면 스레드가 막혔을 수 있음). [관리 프로그램 다시 띄우기]",
    sv.LEGACY: "상태 파일이 없는 옛 관리 프로그램(창 모드)입니다. 보기만 되고 단추는 꺼집니다. 그 창을 닫고 [관리 프로그램 다시 띄우기]",
    sv.ORPHAN: "관리 프로그램 없이 서버만 응답합니다. 자동 재시작과 감시가 없습니다. [관리 프로그램 다시 띄우기]",
    sv.DOWN: "관리 프로그램도 서버도 꺼져 있습니다. [관리 프로그램 다시 띄우기] 또는 위의 [모두 켜기]",
    sv.UNKNOWN: "관리 프로그램이 살아 있는지 읽지 못했습니다(권한).",
}
TINTS = {"WorkBench": WB_TINT, "LogBook": LB_TINT, "콘솔": CON_TINT}


def _btn(parent, text, command, color=PANEL2, fg=FG, bold=True):
    return tk.Button(parent, text=text, command=command, font=(FONT, 9, "bold" if bold else "normal"), bg=color, fg=fg,
                     activebackground=ACCENT, activeforeground="white", relief="flat", cursor="hand2",
                     padx=10, pady=4, disabledforeground=GREY, highlightthickness=0, bd=0)


def _short_ts(ts):
    # "2026-12-07T13:00:42+09:00" → "12-07 13:00:42"
    return ts[5:19].replace("T", " ") if len(ts) >= 19 else ts


def _secs(ms):
    return f"{ms / 1000:.2f}초" if isinstance(ms, (int, float)) else ""


def _clock(value):
    """epoch 나 ISO 문자열 → 'HH:MM'(오늘이 아니면 'MM-DD HH:MM')."""
    try:
        dt = datetime.fromtimestamp(value) if isinstance(value, (int, float)) else datetime.fromisoformat(str(value))
    except (TypeError, ValueError, OSError):
        return ""
    return dt.strftime("%H:%M") if dt.date() == datetime.now().date() else dt.strftime("%m-%d %H:%M")


class Facts:
    """이름 | 값 두 열. 같은 이름 목록이면 글자만 바꾼다(깜빡임 없이)."""

    def __init__(self, parent, wrap=300):
        self.frame = tk.Frame(parent, bg=PANEL)
        self.frame.columnconfigure(1, weight=1)
        self.wrap = wrap
        self.keys = []
        self.cells = []

    def set_wrap(self, width):
        """칸 너비가 바뀌면 값의 줄바꿈 폭을 맞춘다(이름 열 약 90px 을 뺀 나머지)."""
        wrap = max(140, width - 100)
        if wrap != self.wrap:
            self.wrap = wrap
            for cell in self.cells:
                cell.configure(wraplength=wrap)

    def set(self, items):
        keys = [i[0] for i in items]
        if keys != self.keys:
            for w in self.frame.winfo_children():
                w.destroy()
            self.cells = []
            for r, key in enumerate(keys):
                k = tk.Label(self.frame, text=key, font=(FONT, 9), bg=PANEL, fg=FG_DIM, anchor="nw", width=10)
                k.grid(row=r, column=0, sticky="nw", pady=1, padx=(0, 8))
                v = tk.Label(self.frame, text="", font=(FONT, 9), bg=PANEL, fg=FG, anchor="w", justify="left",
                             wraplength=self.wrap)
                v.grid(row=r, column=1, sticky="w", pady=1)
                self.cells.append(v)
            self.keys = keys
        for cell, item in zip(self.cells, items):
            cell.configure(text=item[1], fg=item[2] if len(item) > 2 and item[2] else FG)


class ServerPanel:
    def __init__(self, app, parent, cfg):
        self.app = app
        self.cfg = cfg
        self.snap = None
        self.frame = tk.Frame(parent, bg=PANEL, padx=16, pady=12)
        head = tk.Frame(self.frame, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text=cfg.label, font=(FONT, 14, "bold"), bg=PANEL, fg=FG).pack(side="left")
        tk.Label(head, text=f":{cfg.port}", font=(FONT, 10), bg=PANEL, fg=FG_DIM).pack(side="left", padx=(6, 0), pady=(4, 0))
        self.badge = tk.Label(head, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=FG_DIM)
        self.badge.pack(side="right")
        self.help = tk.Label(self.frame, text="", font=(FONT, 9), bg=PANEL, fg=YELLOW, justify="left", anchor="w",
                             wraplength=380)
        self.rows = tk.Frame(self.frame, bg=PANEL)
        self.rows.pack(fill="x", pady=(8, 6))
        self.row_widgets = {}
        tk.Frame(self.frame, bg=LINE, height=1).pack(fill="x", pady=(0, 6))
        self.facts = Facts(self.frame)
        self.facts.frame.pack(fill="x")
        self.warn = tk.Label(self.frame, text="", font=(FONT, 9, "bold"), bg=PANEL, fg=YELLOW, justify="left",
                             anchor="w", wraplength=380)
        btns = tk.Frame(self.frame, bg=PANEL)
        btns.pack(side="bottom", fill="x", pady=(10, 0))      # 세 칸의 단추 높이를 맞춘다
        self.btns = btns
        self.b_update = _btn(btns, "⟳  Update", self.on_update, color=ACCENT, fg="white")
        self.b_update.pack(side="left", padx=(0, 6))
        self.b_restart = _btn(btns, "재시작", self.on_restart)
        self.b_restart.pack(side="left", padx=(0, 6))
        self.b_relaunch = _btn(btns, "관리 프로그램 다시 띄우기", self.on_relaunch, color=PANEL2, fg=YELLOW)
        self.more = tk.Menubutton(btns, text="더 보기", font=(FONT, 9), bg=PANEL2, fg=FG, activebackground=ACCENT,
                                  activeforeground="white", relief="flat", padx=10, pady=4, cursor="hand2")
        menu = tk.Menu(self.more, tearoff=0, font=(FONT, 9))
        menu.add_command(label="관리 창 보이기 / 숨기기", command=self.on_window)
        menu.add_command(label="로그 폴더 열기", command=self.on_folder)
        self.more.configure(menu=menu)
        self.menu = menu
        self.more.pack(side="right")
        self.frame.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        inner = event.width - 32
        self.facts.set_wrap(inner)
        self.help.configure(wraplength=inner)
        self.warn.configure(wraplength=inner)

    # ── 그리기 ──
    def render(self, snap):
        self.snap = snap
        st = snap.status or {}
        text, color = STATE_TEXT.get(snap.state, (snap.state, FG_DIM))
        if snap.state == sv.OK:
            procs = st.get("processes") or []
            if st.get("update", {}).get("running"):
                text, color = "Update 중", YELLOW
            elif st.get("intentional_stop"):
                text, color = "꺼 둠", FG_DIM
            elif any(p.get("state") != "running" for p in procs):
                text, color = "일부 꺼짐", YELLOW
            elif not snap.health_ok:
                text, color = "API 응답 없음", RED
        self.badge.configure(text="● " + text, fg=color)
        helptext = snap.problem or STATE_HELP.get(snap.state, "")
        self.help.configure(text=helptext)
        if helptext:
            self.help.pack(fill="x", pady=(4, 0), after=self.badge.master)
        else:
            self.help.pack_forget()
        self._render_rows(snap)
        self.facts.set(self._facts(snap))
        warn = ""
        if st.get("code_changed") and snap.state == sv.OK:
            warn = "관리 프로그램 코드가 바뀌었습니다. [관리 프로그램 다시 띄우기]로 반영하세요(서버가 10초 안팎 멈춤)."
        if st.get("update", {}).get("running"):
            warn = f"Update 중: {st['update'].get('step') or ''}"
        self.warn.configure(text=warn)
        if warn:
            self.warn.pack(fill="x", pady=(8, 0), before=self.btns)
        else:
            self.warn.pack_forget()
        ok = snap.state == sv.OK
        busy = bool(st.get("update", {}).get("running"))
        self.b_update.configure(state="normal" if ok and not busy else "disabled",
                                bg=ACCENT if ok and not busy else PANEL2)   # 꺼진 단추는 파란 바탕에서 글자가 안 보인다
        self.b_restart.configure(state="normal" if ok and not busy else "disabled")
        relaunch = (snap.state in (sv.ORPHAN, sv.DOWN, sv.STALE, sv.LEGACY) or (ok and st.get("code_changed"))) \
            and not snap.problem
        if relaunch:
            self.b_relaunch.pack(side="left", padx=(0, 6), after=self.b_restart)
        else:
            self.b_relaunch.pack_forget()
        self.menu.entryconfigure(0, state="normal" if ok else "disabled",
                                 label="관리 창 숨기기" if st.get("window_visible") else "관리 창 보이기")
        self.menu.entryconfigure(1, state="normal" if self.cfg.log_dir and Path(self.cfg.log_dir).exists() else "disabled")

    def _rows_from(self, snap):
        st = snap.status or {}
        procs = st.get("processes") if snap.state in (sv.OK, sv.STALE) else None
        if procs:
            return procs
        if snap.problem:
            return []
        return [{"key": "api", "name": "API", "state": "running" if snap.health_ok else "down"}]

    def _render_rows(self, snap):
        procs = self._rows_from(snap)
        keys = [p.get("key") for p in procs]
        if keys != list(self.row_widgets):
            for w in self.rows.winfo_children():
                w.destroy()
            self.row_widgets = {}
            for p in procs:
                row = tk.Frame(self.rows, bg=PANEL)
                row.pack(fill="x", pady=1)
                dot = tk.Label(row, text="●", font=(FONT, 11), bg=PANEL)
                dot.pack(side="left")
                name = tk.Label(row, text=p.get("name", ""), width=7, anchor="w", font=(FONT, 10, "bold"), bg=PANEL, fg=FG)
                name.pack(side="left", padx=(4, 0))
                state = tk.Label(row, text="", width=12, anchor="w", font=(FONT, 10), bg=PANEL)
                state.pack(side="left")
                detail = tk.Label(row, text="", anchor="w", font=(FONT, 9), bg=PANEL, fg=FG_DIM)
                detail.pack(side="left", fill="x", expand=True)
                self.row_widgets[p.get("key")] = (dot, state, detail)
        health = (snap.status or {}).get("health") or {}
        for p in procs:
            dot, state, detail = self.row_widgets[p.get("key")]
            text, color = PROC_TEXT.get(p.get("state"), (p.get("state", ""), FG_DIM))
            bits = []
            if p.get("state") == "running":
                up = sv.uptime_text(snap.proc_started.get(p.get("key")))
                if up:
                    bits.append(f"{up}째")
            if p.get("pid"):
                bits.append(f"PID {p['pid']}")
            if p.get("key") == "api" and p.get("state") == "running" and not snap.health_ok:
                text, color = "응답 없음", RED
                if health.get("fail_streak"):
                    bits.append(f"연속 {health['fail_streak']}번")
            if p.get("state") == "restarting" and p.get("next_restart_at"):
                bits.insert(0, f"{sv.fmt_time(p['next_restart_at'])} 에 다시")
            if p.get("crashes"):
                bits.insert(1 if p.get("state") == "restarting" else len(bits), f"비정상 종료 {p['crashes']}번")
            dot.configure(fg=color)
            state.configure(text=text, fg=color)
            detail.configure(text="   ".join(bits))

    def _facts(self, snap):
        st = snap.status or {}
        items = []
        if snap.problem:
            return items
        if snap.health_ok:
            peak = self.app.recent_peak(self.cfg.key)
            extra = f"   최근 1시간 가장 느림 {_secs(peak)}" if peak else ""
            items.append(("응답", f"{_secs(snap.health_ms)}{extra}", None))
        else:
            items.append(("응답", "응답 없음", RED))
        if snap.jobs is not None:
            busy = snap.jobs["running"] or snap.jobs["pending"]
            items.append(("해석", f"진행 {snap.jobs['running']}건, 대기 {snap.jobs['pending']}건", YELLOW if busy else None))
        if "db_reachable" in st:
            items.append(("DB", "연결됨" if st["db_reachable"] else "연결 끊김", None if st["db_reachable"] else RED))
        if self.cfg.key == "logbook":
            items += self._logbook_facts(snap)
        today = snap.today or {}
        if today:
            rough = today.get("restarts") or today.get("crashes")
            items.append(("오늘", f"자동 재시작 {today.get('restarts', 0)}, 비정상 종료 {today.get('crashes', 0)}, "
                                  f"문제 사건 {today.get('problems', 0)}", YELLOW if rough else None))
        git = (st.get("git") or {}).get("hash")
        upd = (st.get("update") or {}).get("last")
        code = git or ""
        if upd:
            when = sv.fmt_time(upd.get("finished_at"))[:5]
            if upd.get("ok"):
                change = "바뀐 것 없음" if upd.get("before") == upd.get("after") else f"{upd.get('before')} → {upd.get('after')}"
                code += f"   Update {when} 성공({change})"
            else:
                code += f"   Update {when} 실패: {upd.get('message', '')}"
        if code:
            items.append(("코드", code, RED if upd and not upd.get("ok") else None))
        reqs = st.get("requests") or []
        if reqs:
            r = reqs[0]
            refused = "받지 않음" in str(r.get("message", ""))
            items.append(("마지막 요청", f"{sv.fmt_time(r.get('at'))[:5]} {r.get('action')}: {r.get('message')}",
                          None if r.get("ok", True) else (YELLOW if refused else RED)))
        if snap.status and snap.state == sv.STALE and snap.status_age is not None:
            items.append(("상태 파일", f"{int(snap.status_age)}초 전 것", RED))
        return items

    def _logbook_facts(self, snap):
        items = []
        reach = verdict.storage_reachable(snap)
        if reach is not None:
            items.append(("공유 폴더", "연결됨" if reach else "연결 끊김(자료를 올리고 열 수 없음)", None if reach else RED))
        local = snap.local
        if not local:
            if self.cfg.local_url and snap.health_ok:
                items.append(("작업 대기", "읽지 못함(Update 전 코드일 수 있음)", FG_DIM))
            return items
        waiting, failed, parts = verdict.job_totals(local)
        text = ", ".join(f"{n} {c}건" for n, c in parts) if parts else "없음"
        items.append(("작업 대기", text, YELLOW if waiting >= 20 else None))
        if failed:
            items.append(("실패한 작업", f"{failed}건 (LogBook 관리 › 운영에서 다시 시도)", YELLOW))
        worker = local.get("worker") or {}
        if worker.get("at"):
            when = web.age_text(datetime.fromisoformat(worker["at"]).timestamp())
            items.append(("Worker 신호", when if worker.get("alive") else f"끊김(마지막 {_clock(worker['at'])})",
                          None if worker.get("alive") else RED))
        index = local.get("index")
        if index:
            c = index.get("counts") or {}
            done = int(c.get("ready", 0)) + int(c.get("partial", 0))
            bad = int(c.get("failed", 0)) + int(c.get("missing", 0))
            rest = sum(int(v) for k, v in c.items() if k not in ("ready", "partial", "failed", "missing", "removed"))
            text = f"완료 {done}건, 실패 {bad}건" + (f", 그 밖 {rest}건" if rest else "")
            if index.get("last_success_at"):
                text += f"   마지막 성공 {_clock(index['last_success_at'])}"
            items.append(("보고서 색인", text, YELLOW if index.get("failing") else None))
        return items

    # ── 단추 ──
    def _jobs_warning(self):
        jobs = self.snap.jobs if self.snap else None
        if jobs and jobs.get("running"):
            return f"\n\n지금 해석 {jobs['running']}건이 돌고 있습니다. 끊깁니다."
        return ""

    def _send(self, action, **args):
        rid = sv.send(self.cfg, self.snap.status if self.snap else None, action, **args)
        if rid is None:
            self.app.note(f"{self.cfg.label} 에 요청을 놓지 못함: {action}", bad=True)
            messagebox.showwarning("Hi-TESS 서버 콘솔", f"{self.cfg.label} 에 요청을 놓지 못했습니다.")
        else:
            self.app.note(f"{self.cfg.label} 에 요청: {action}")
        self.app.poll_now()

    def on_update(self):
        warn = self._jobs_warning()
        if warn and not messagebox.askyesno("Hi-TESS 서버 콘솔", f"{self.cfg.label} 를 Update 합니다.{warn}\n\n계속할까요?"):
            return
        self._send("update")

    def on_restart(self):
        if not messagebox.askyesno("Hi-TESS 서버 콘솔",
                                   f"{self.cfg.label} 서버를 모두 다시 시작합니다. 몇 초 동안 접속이 끊깁니다.{self._jobs_warning()}\n\n계속할까요?"):
            return
        self._send("restart", target="all")

    def on_window(self):
        visible = bool((self.snap.status or {}).get("window_visible")) if self.snap else False
        self._send("hide_window" if visible else "show_window")

    def on_folder(self):
        try:
            os.startfile(str(self.cfg.log_dir))
        except Exception as exc:
            messagebox.showwarning("Hi-TESS 서버 콘솔", f"폴더를 열지 못했습니다: {exc}")

    def on_relaunch(self):
        snap = self.snap
        if snap is None:
            return
        st = snap.status or {}
        if snap.state == sv.DOWN:
            self.app.run_bg(f"{self.cfg.label} 관리 프로그램 띄우기", lambda: sv.launch_manager(self.cfg))
            return
        if snap.state == sv.ORPHAN:
            msg = (f"{self.cfg.label} 는 관리 프로그램 없이 서버만 돌고 있습니다.\n"
                   f"다시 띄우면 지금 서버를 끄고 새로 띄웁니다(몇 초 끊김).{self._jobs_warning()}\n\n계속할까요?")
            if messagebox.askyesno("Hi-TESS 서버 콘솔", msg):
                self.app.run_bg(f"{self.cfg.label} 관리 프로그램 띄우기", lambda: sv.launch_manager(self.cfg))
            return
        if snap.state == sv.OK and st.get("code_changed"):
            msg = (f"{self.cfg.label} 관리 프로그램을 끝내고 다시 띄웁니다. 서버가 잠깐(10초 안팎) 멈춥니다."
                   f"{self._jobs_warning()}\n\n계속할까요?")
            if messagebox.askyesno("Hi-TESS 서버 콘솔", msg):
                cfg, status = self.cfg, st

                def job():
                    if sv.send(cfg, status, "quit") is None:
                        raise RuntimeError("끝내기 요청을 놓지 못함")
                    if not sv.wait_manager_gone(cfg):
                        raise RuntimeError("관리 프로그램이 40초 안에 끝나지 않음")
                    sv.launch_manager(cfg)
                self.app.run_bg(f"{self.cfg.label} 관리 프로그램 다시 띄우기", job)
            return
        if snap.state in (sv.STALE, sv.LEGACY) and snap.manager_pid:
            why = "응답하지 않는" if snap.state == sv.STALE else "옛 방식(창 모드)으로 뜬"
            msg = (f"{self.cfg.label} 의 {why} 관리 프로그램(PID {snap.manager_pid})을 강제로 끝내고 숨김 모드로 다시 띄웁니다.\n"
                   f"서버가 잠깐 멈춥니다.{self._jobs_warning()}\n\n"
                   "옛 방식 창이 화면에 있으면 그 창을 X 로 닫는 편이 더 깔끔합니다. 계속할까요?")
            if messagebox.askyesno("Hi-TESS 서버 콘솔", msg):
                cfg, pid = self.cfg, snap.manager_pid

                def job():
                    try:
                        psutil.Process(pid).kill()
                    except psutil.NoSuchProcess:
                        pass
                    if not sv.wait_manager_gone(cfg, timeout=15):
                        raise RuntimeError("관리 프로그램이 끝나지 않음")
                    sv.launch_manager(cfg)   # 새 관리 프로그램이 남은 서버 프로세스를 정리하고 띄운다
                self.app.run_bg(f"{self.cfg.label} 관리 프로그램 다시 띄우기", job)


class WebPanel:
    """Hi-TESS 웹페이지(80번). LogBook 관리 프로그램의 Portal 이 맡는다."""

    def __init__(self, app, parent):
        self.app = app
        self.frame = tk.Frame(parent, bg=PANEL, padx=16, pady=12)
        head = tk.Frame(self.frame, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text="Hi-TESS 웹페이지", font=(FONT, 14, "bold"), bg=PANEL, fg=FG).pack(side="left")
        tk.Label(head, text=":80", font=(FONT, 10), bg=PANEL, fg=FG_DIM).pack(side="left", padx=(6, 0), pady=(4, 0))
        self.badge = tk.Label(head, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=FG_DIM)
        self.badge.pack(side="right")
        self.sub = tk.Label(self.frame, text="LogBook 관리 프로그램이 함께 띄웁니다(Portal).",
                            font=(FONT, 9), bg=PANEL, fg=FG_DIM, anchor="w", justify="left", wraplength=380)
        self.sub.pack(fill="x", pady=(4, 6))
        tk.Frame(self.frame, bg=LINE, height=1).pack(fill="x", pady=(0, 6))
        self.facts = Facts(self.frame)
        self.facts.frame.pack(fill="x")
        btns = tk.Frame(self.frame, bg=PANEL)
        btns.pack(side="bottom", fill="x", pady=(10, 0))
        for text, path in (("메인 페이지", "/"), ("접속 통계", "/stats"), ("게시판", "/board")):
            _btn(btns, text, lambda p=path: self.open(p), bold=False).pack(side="left", padx=(0, 6))
        self.frame.bind("<Configure>", lambda e: (self.facts.set_wrap(e.width - 32), self.sub.configure(wraplength=e.width - 32)))

    def open(self, path):
        url = PUBLIC_URL + path
        try:
            webbrowser.open(url)
            self.app.note(f"브라우저로 열기: {url}")
        except Exception as exc:
            self.app.note(f"브라우저로 열지 못함: {exc}", bad=True)

    def render(self, ws, lb_snap):
        if ws is None or not ws.configured:
            self.badge.configure(text="● 설정 없음", fg=FG_DIM)
            self.facts.set([])
            return
        portal_proc = next((p for p in ((lb_snap.status or {}).get("processes") or []) if p.get("key") == "portal"), None) \
            if lb_snap else None
        if ws.ok:
            self.badge.configure(text="● 정상", fg=GREEN)
        elif portal_proc and portal_proc.get("state") != "running":
            text, color = PROC_TEXT.get(portal_proc.get("state"), ("꺼짐", RED))
            self.badge.configure(text="● " + text, fg=color)
        else:
            self.badge.configure(text="● 응답 없음", fg=RED)
        items = [("응답", _secs(ws.ms) if ws.ok else "80번이 응답하지 않습니다(마지막 숫자를 보입니다)",
                  None if ws.ok else RED)]
        s = ws.stats
        if s:
            avg = f"   지난 7일 평균 {s['avg7']}대" if s.get("avg7") is not None else ""
            items.append(("오늘 접속", f"PC {s['visitors']}대, 메인 페이지 열람 {s['page']}회{avg}", None))
            if s.get("top"):
                items.append(("많이 간 곳", ", ".join(f"{n} {c}" for n, c in s["top"]) + f"   ({s['top_scope']})", None))
            legacy = f"logbook.hd.com 최근 7일 {s['legacy7']}회" + (f", 마지막 {s['legacy_last'][5:]}" if s.get("legacy_last") else "")
            items.append(("예전 주소", legacy, None))
        else:
            items.append(("오늘 접속", "접속 통계 파일이 아직 없습니다", FG_DIM))
        b = ws.board
        if b is not None:
            if b["waiting"]:
                text = f"답변 기다림 {b['waiting']}건, 가장 오래된 것 {b['oldest'][5:]}부터({b['oldest_days']}일째)"
                color = YELLOW if b["oldest_days"] >= web.WAIT_LONG_DAYS else None
            else:
                text, color = "답변 기다리는 글 없음", None
            text += f"   오늘 새 글 {b['new_today']}, 끝나지 않은 글 {b['open']}"
            items.append(("게시판", text, color))
        m = ws.mail or {}
        mail_text = {"ok": (f"정상   마지막 확인 {_clock(m.get('good_at'))}", None),
                     "failing": (f"실패   {m.get('missed', 0)}건 못 보냄, 마지막 실패 {_clock(m.get('fail_at'))}", YELLOW),
                     "auth": ("로그인 거부   Portal 을 다시 시작하기 전까지 보내지 않습니다(.env 의 메일 암호 확인)", RED),
                     "none": ("기록 없음   145 .env 에 메일 계정이 없으면 꺼져 있습니다", FG_DIM)}
        text, color = mail_text.get(m.get("state"), ("", None))
        items.append(("메일 알림", text, color))
        if s and s.get("saved_at"):
            items.append(("숫자 기준", f"{web.age_text(s['saved_at'])} 저장분(Portal 이 30초마다 저장)", FG_DIM))
        self.facts.set(items)


class TrendChart:
    """오늘 하루 응답 시간 꺾은선 하나(콘솔이 1분마다 남긴 표본). 응답 없던 표본은 바닥에 빨간 눈금."""

    H = 74

    def __init__(self, parent, title):
        self.frame = tk.Frame(parent, bg=LOG_BG)
        self.title = tk.Label(self.frame, text=title, font=(FONT, 9, "bold"), bg=LOG_BG, fg=FG, anchor="w")
        self.title.pack(fill="x")
        self.canvas = tk.Canvas(self.frame, height=self.H, bg=LOG_BG, highlightthickness=0)
        self.canvas.pack(fill="x", pady=(2, 8))

    def draw(self, label, points, unit="ms"):
        """points = [(epoch, 값이나 None(응답 없음))]."""
        c = self.canvas
        c.delete("all")
        w = max(c.winfo_width(), 200)
        left, right, top, bottom = 52, 10, 6, self.H - 16
        day0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        span = 86400
        vals = [v for _, v in points if v is not None]
        vmax = max(vals + [1])
        if unit == "ms":
            vmax = max(vmax, 200)
        c.create_line(left, bottom, w - right, bottom, fill=LINE)
        for hour in range(0, 25, 3):
            x = left + (w - left - right) * hour / 24
            c.create_line(x, bottom, x, bottom + 3, fill=LINE)
            c.create_text(x, bottom + 9, text=f"{hour:02d}", fill=FG_FAINT, font=(MONO, 8))
        top_label = f"{vmax / 1000:.1f}초" if unit == "ms" else f"{int(vmax)}"
        c.create_text(left - 6, top + 4, text=top_label, fill=FG_FAINT, font=(MONO, 8), anchor="e")
        c.create_text(left - 6, bottom - 2, text="0", fill=FG_FAINT, font=(MONO, 8), anchor="e")
        now_x = left + (w - left - right) * min(1, (time.time() - day0) / span)
        c.create_line(now_x, top, now_x, bottom, fill=PANEL2, dash=(2, 3))
        seg = []
        prev_t = None
        for t, v in points:
            x = left + (w - left - right) * max(0, min(1, (t - day0) / span))
            if v is None:
                c.create_line(x, bottom - 1, x, bottom - 7, fill=RED, width=2)
            gap = prev_t is not None and t - prev_t > 5 * 60      # 5분 넘게 표본이 없으면 선을 끊는다(콘솔이 꺼져 있던 때)
            if v is None or gap:
                if len(seg) >= 4:
                    c.create_line(*seg, fill=ACCENT, width=1.5)
                seg = []
            if v is not None:
                seg += [x, bottom - (bottom - top) * min(1, v / vmax)]
            prev_t = t
        if len(seg) >= 4:
            c.create_line(*seg, fill=ACCENT, width=1.5)
        elif len(seg) == 2:
            c.create_oval(seg[0] - 1.5, seg[1] - 1.5, seg[0] + 1.5, seg[1] + 1.5, fill=ACCENT, outline="")
        self.title.configure(text=label)


class ConsoleApp:
    def __init__(self, root, configs, *, auto_launch=True, raise_dir=None):
        self.root = root
        self.configs = configs
        self.raise_dir = Path(raise_dir) if raise_dir else None
        self.started_code = self._code_stamp()
        lb = configs[1]
        self.console_dir = Path(lb.log_dir) / "console" if lb.log_dir else None
        self.clog = history.ConsoleLog(self.console_dir) if self.console_dir else None
        self.samples_store = history.Samples(self.console_dir / "samples") if self.console_dir else None
        self.samples = self.samples_store.load() if self.samples_store else []
        if self.console_dir:
            history.prune(self.console_dir)
        self.counter = history.ErrorCounter()
        self.log_choice = None          # (서버 key, 하위 폴더)
        self.log_sig = None
        self.log_tabs = []
        self.tab_buttons = {}
        self.log_lines = []
        self.errors_only = tk.BooleanVar(value=False)
        self.bad_only = tk.BooleanVar(value=False)
        self.snaps = []
        self.web = None
        self.counts = {}
        self.view = "events"
        self._web_at = 0.0
        self._count_at = 0.0
        self._wake = threading.Event()
        self._closing = False

        root.title("Hi-TESS 서버 콘솔")
        root.configure(bg=BG)
        root.geometry("1360x900")
        root.minsize(1120, 820)       # 세 칸 글이 줄바꿈되면 칸이 길어진다. 아래 탭이 사라지지 않게
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Configure>", lambda e: self.verdict_detail.configure(wraplength=max(300, root.winfo_width() - 480))
                  if e.widget is root else None)
        self.note("콘솔을 열었습니다")
        threading.Thread(target=self._poll_loop, args=(auto_launch,), daemon=True).start()
        root.after(1000, self._raise_tick)
        root.after(10000, self._code_tick)

    # ── 틀 ──
    def _build(self):
        top = tk.Frame(self.root, bg=BG, padx=20, pady=12)
        top.pack(fill="x")
        tk.Label(top, text="Hi-TESS 서버 콘솔", font=(FONT, 16, "bold"), bg=BG, fg=FG).pack(side="left")
        self.verdict = tk.Label(top, text="", font=(FONT, 11, "bold"), bg=BG, fg=FG_DIM, anchor="w")
        self.verdict.pack(side="left", padx=(18, 0), pady=(3, 0))
        _btn(top, "모두 끄기", self.on_stop_all, color=PANEL2, fg=RED).pack(side="right")
        _btn(top, "모두 켜기", self.on_start_all, color=PANEL2, fg=GREEN).pack(side="right", padx=(0, 6))
        sub = tk.Frame(self.root, bg=BG, padx=20)
        sub.pack(fill="x")
        self.verdict_detail = tk.Label(sub, text="", font=(FONT, 9), bg=BG, fg=FG_DIM, anchor="w", justify="left",
                                       wraplength=900)
        self.verdict_detail.pack(side="left")
        self.read_at = tk.Label(sub, text="", font=(FONT, 9), bg=BG, fg=FG_DIM)
        self.read_at.pack(side="right")
        self.banner = tk.Label(self.root, text="", font=(FONT, 9, "bold"), bg=BG, fg=YELLOW, anchor="w", padx=20)
        self.banner.pack(fill="x")
        self.banner_btn = None

        mid = tk.Frame(self.root, bg=BG, padx=12)
        mid.pack(fill="x", pady=(4, 0))
        for i in range(3):
            mid.columnconfigure(i, weight=1, uniform="p")
        self.panels = []
        for i, cfg in enumerate(self.configs):
            panel = ServerPanel(self, mid, cfg)
            panel.frame.grid(row=0, column=i, sticky="nsew", padx=8, pady=4)
            self.panels.append(panel)
        self.web_panel = WebPanel(self, mid)
        self.web_panel.frame.grid(row=0, column=len(self.configs), sticky="nsew", padx=8, pady=4)

        # 아래 탭
        bar = tk.Frame(self.root, bg=BG, padx=20)
        bar.pack(fill="x", pady=(12, 0))
        self.view_buttons = {}
        for key, text in (("events", "사건 기록"), ("logs", "로그"), ("trend", "오늘 추이")):
            b = tk.Button(bar, text=text, font=(FONT, 10, "bold"), relief="flat", padx=14, pady=4, cursor="hand2",
                          bd=0, highlightthickness=0, command=lambda k=key: self.show_view(k))
            b.pack(side="left", padx=(0, 2))
            self.view_buttons[key] = b
        self.note_label = tk.Label(bar, text="", font=(FONT, 9), bg=BG, fg=FG_DIM)
        self.note_label.pack(side="right")
        self.body = tk.Frame(self.root, bg=LOG_BG)
        self.body.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self._build_events()
        self._build_logs()
        self._build_trend()
        self.show_view("events")

    def _toolbar(self, parent):
        bar = tk.Frame(parent, bg=PANEL2, padx=10, pady=5)
        bar.pack(fill="x")
        return bar

    def _check(self, parent, text, var, command):
        return tk.Checkbutton(parent, text=text, variable=var, command=command, font=(FONT, 9), bg=PANEL2, fg=FG,
                              selectcolor=LOG_BG, activebackground=PANEL2, activeforeground=FG, bd=0,
                              highlightthickness=0, cursor="hand2")

    def _build_events(self):
        f = tk.Frame(self.body, bg=LOG_BG)
        bar = self._toolbar(f)
        self._check(bar, "문제만", self.bad_only, lambda: self._render_events(self.snaps)).pack(side="left")
        self.events_summary = tk.Label(bar, text="", font=(FONT, 9), bg=PANEL2, fg=FG_DIM)
        self.events_summary.pack(side="left", padx=(14, 0))
        tk.Label(bar, text="최신이 위, 두 서버와 콘솔", font=(FONT, 9), bg=PANEL2, fg=FG_DIM).pack(side="right")
        self.events = scrolledtext.ScrolledText(f, font=(FONT, 9), bg=LOG_BG, fg=LOG_FG, relief="flat", padx=10, pady=6,
                                                state="disabled", wrap="none", bd=0, tabs=("120p", "205p"), spacing1=1,
                                                height=8)
        self.events.pack(fill="both", expand=True)
        for name, color in TINTS.items():
            self.events.tag_config(name, foreground=color)
        self.events.tag_config("dim", foreground=FG_DIM)
        self.events.tag_config("quiet", foreground=FG_FAINT)
        self.events.tag_config("bad", foreground=RED)
        self.views = {"events": f}

    def _build_logs(self):
        f = tk.Frame(self.body, bg=LOG_BG)
        bar = self._toolbar(f)
        self.tab_bar = tk.Frame(bar, bg=PANEL2)
        self.tab_bar.pack(side="left", fill="x")
        self.log_path_label = tk.Label(bar, text="", font=(FONT, 8), bg=PANEL2, fg=FG_DIM)
        self.log_path_label.pack(side="right")
        self._check(bar, "오류만", self.errors_only, self._refilter_log).pack(side="right", padx=(0, 12))
        self.log_text = scrolledtext.ScrolledText(f, font=(MONO, 9), bg=LOG_BG, fg=LOG_FG, relief="flat", padx=10, pady=6,
                                                  state="disabled", wrap="none", bd=0, height=8)
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_config("error", foreground=RED)
        self.log_text.tag_config("warning", foreground=YELLOW)
        self.views["logs"] = f

    def _build_trend(self):
        f = tk.Frame(self.body, bg=LOG_BG)
        bar = self._toolbar(f)
        tk.Label(bar, text="콘솔이 1분마다 남긴 표본(backend/logs/console/samples). 콘솔이 꺼져 있던 때는 선이 끊깁니다. "
                           "빨간 눈금 = 응답 없던 표본.", font=(FONT, 9), bg=PANEL2, fg=FG_DIM).pack(side="left")
        inner = tk.Frame(f, bg=LOG_BG, padx=12, pady=8)
        inner.pack(fill="both", expand=True)
        self.charts = {}
        inner.columnconfigure(0, weight=1, uniform="c")
        inner.columnconfigure(1, weight=1, uniform="c")
        for i, (key, title) in enumerate((("workbench", "WorkBench API"), ("logbook", "LogBook API"),
                                          ("web", "Hi-TESS 웹페이지"), ("queue", "LogBook 작업 대기"))):
            ch = TrendChart(inner, title)
            ch.frame.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 16) if i % 2 == 0 else (16, 0))
            self.charts[key] = ch
        self.views["trend"] = f

    def show_view(self, key):
        self.view = key
        for k, frame in self.views.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()
        self._paint_view_buttons()
        if key == "trend":
            self.root.after(50, self._render_trend)
        if key == "logs":
            # 숨겨진 동안 채운 글은 see("end") 가 먹지 않는다(145 캡처: 로그 탭을 처음 열면 맨 위가 보였다)
            self.root.after(50, lambda: self.log_text.see("end"))

    def _paint_view_buttons(self):
        problems = sum((s.today or {}).get("problems", 0) for s in self.snaps)
        errors = sum(e for e, _ in self.counts.values())
        labels = {"events": "사건 기록" + (f"  오늘 문제 {problems}" if problems else ""),
                  "logs": "로그" + (f"  오류 {errors}" if errors else ""), "trend": "오늘 추이"}
        for k, b in self.view_buttons.items():
            on = k == self.view
            b.configure(text=labels[k], bg=PANEL2 if on else BG, fg=FG if on else FG_DIM,
                        activebackground=PANEL2, activeforeground=FG)

    # ── 뒤 스레드: 상태 모으기 ──
    def _poll_loop(self, auto_launch):
        if auto_launch:
            self._startup_launch()
        while not self._closing:
            try:
                snaps = [sv.snapshot(cfg) for cfg in self.configs]
                now = time.time()
                ws = self.web
                if now - self._web_at >= WEB_EVERY_SEC or ws is None:
                    ws = web.snapshot(self.configs[1], sv.probe)
                    self._web_at = now
                counts = self.counts
                if now - self._count_at >= COUNT_EVERY_SEC:
                    counts = self._count_errors(snaps)
                    self._count_at = now
                sample = None
                if self.samples_store and self.samples_store.due(now):
                    sample = self.samples_store.append(self._sample(snaps, ws), now)
                log = self._read_log(snaps)
                console_events = sv.read_events(self.console_dir, n=200, name="events.jsonl") if self.console_dir else []
                self.root.after(0, self._render, snaps, ws, counts, sample, log, console_events)
            except Exception as exc:          # 모으기가 실패해도 루프는 이어 간다
                try:
                    self.root.after(0, self.note, f"상태 읽기 실패: {type(exc).__name__}: {exc}", True)
                except Exception:
                    return
            self._wake.wait(POLL_SEC)
            self._wake.clear()

    @staticmethod
    def _sample(snaps, ws):
        rec = {}
        for s in snaps:
            row = {"ok": bool(s.health_ok), "ms": s.health_ms, "state": s.state}
            if s.local:
                row["queue"] = verdict.job_totals(s.local)[0]
            rec[s.key] = row
        if ws is not None and ws.configured:
            rec["web"] = {"ok": ws.ok, "ms": ws.ms, "visitors": (ws.stats or {}).get("visitors")}
        return rec

    def _log_targets(self, snaps):
        """[(탭 이름, (서버 key, 하위 폴더))]. 맨 끝은 콘솔 자신의 기록."""
        tabs = []
        for snap in snaps:
            short = "WB" if snap.key == "workbench" else "LB"
            for name, sub in snap.logs.items():
                tabs.append((f"{short} {name}", (snap.key, sub)))
        if self.console_dir:
            tabs.append(("콘솔 기록", ("logbook", "console")))
        return tabs

    def _log_path(self, choice):
        cfg = next((c for c in self.configs if c.key == choice[0]), None)
        return sv.latest_log(cfg.log_dir, choice[1]) if cfg else None

    def _count_errors(self, snaps):
        today = datetime.now().strftime("%Y%m%d")
        out = {}
        for _, choice in self._log_targets(snaps):
            path = self._log_path(choice)
            out[choice] = self.counter.count(path) if path is not None and path.stem == today else (0, 0)
        return out

    def _startup_launch(self):
        """켤 때: 관리 프로그램이 없고 서버도 응답하지 않는 서버만 띄운다(계획 81 D9).
        서버만 응답하면(고아) 띄우지 않는다 — 새 관리 프로그램이 그 서버를 끄기 때문(WorkBench 는 해석이 끊김)."""
        for cfg in self.configs:
            if cfg.problem:
                continue
            liveness, _ = sv.manager_liveness(cfg)
            if liveness != sv.DEAD:
                continue
            ok, _, _ = sv.probe(cfg.health_url)
            if ok:
                self.root.after(0, self.note, f"{cfg.label}: 관리 프로그램 없이 서버만 돌고 있어 그대로 둡니다")
                continue
            try:
                sv.launch_manager(cfg)
                self.root.after(0, self.note, f"{cfg.label} 관리 프로그램을 띄웠습니다")
            except Exception as exc:
                self.root.after(0, self.note, f"{cfg.label} 관리 프로그램을 띄우지 못했습니다: {exc}", True)

    def _read_log(self, snaps):
        choice = self.log_choice
        if choice is None:
            return None
        path = self._log_path(choice)
        if path is None:
            return (choice, None, None, [])
        try:
            sig = (str(path), path.stat().st_size, path.stat().st_mtime)
        except OSError:
            sig = (str(path), None, None)
        if sig == self.log_sig:
            return (choice, path, sig, None)       # 바뀌지 않음
        return (choice, path, sig, sv.tail_lines(path, n=1000, max_bytes=262144))

    def poll_now(self):
        self._wake.set()

    def run_bg(self, title, fn):
        self.note(f"{title}...")

        def work():
            try:
                fn()
                msg, bad = f"{title}: 요청함", False
            except Exception as exc:
                msg, bad = f"{title} 실패: {exc}", True
            try:
                self.root.after(0, self.note, msg, bad)
            except Exception:
                pass
            self.poll_now()
        threading.Thread(target=work, daemon=True).start()

    # ── 그리기 ──
    def _render(self, snaps, ws, counts, sample, log, console_events):
        self.snaps = snaps
        self.web = ws
        self.counts = counts
        self.console_events = console_events
        if sample is not None:
            self.samples.append(sample)
            today0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            self.samples = [s for s in self.samples if s["t"] >= today0]
        for panel, snap in zip(self.panels, snaps):
            panel.render(snap)
        self.web_panel.render(ws, next((s for s in snaps if s.key == "logbook"), None))
        self._render_verdict(snaps, ws)
        self._render_events(snaps)
        self._render_tabs(snaps)
        if log is not None:
            self._render_log(log)
        if sample is not None and self.view == "trend":
            self._render_trend()
        self._paint_view_buttons()
        self.read_at.configure(text=f"{time.strftime('%H:%M:%S')} 에 읽음   이 창을 닫아도 서버는 계속 돕니다")

    def _render_verdict(self, snaps, ws):
        bad, warn = verdict.judge(snaps, ws)
        if bad:
            self.verdict.configure(text=f"● 문제 {len(bad)}건" + (f", 살펴볼 것 {len(warn)}건" if warn else ""), fg=RED)
        elif warn:
            self.verdict.configure(text=f"● 살펴볼 것 {len(warn)}건", fg=YELLOW)
        else:
            self.verdict.configure(text="● 모두 정상", fg=GREEN)
        parts = bad + warn
        self.verdict_detail.configure(text=", ".join(parts) if parts else "두 서버와 웹페이지가 모두 응답합니다.",
                                      fg=FG if parts else FG_DIM)

    def recent_peak(self, key):
        """최근 1시간 표본 중 가장 느린 응답(밀리초)."""
        since = time.time() - 3600
        vals = [s[key]["ms"] for s in self.samples if s.get("t", 0) >= since and isinstance(s.get(key), dict)
                and s[key].get("ok") and isinstance(s[key].get("ms"), (int, float))]
        return max(vals) if vals else None

    def _render_events(self, snaps):
        groups = [(s.label, s.events) for s in snaps] + [("콘솔", getattr(self, "console_events", []))]
        rows = sv.merged_events(groups, n=300, only_bad=self.bad_only.get())
        total = sum((s.today or {}).get("problems", 0) for s in snaps)
        self.events_summary.configure(text=f"오늘 문제 사건 {total}건" if total else "오늘 문제 사건 없음",
                                      fg=RED if total else FG_DIM)
        at_top = self.events.yview()[0] < 0.02
        self.events.configure(state="normal")
        self.events.delete("1.0", "end")
        if not rows:
            self.events.insert("end", "문제 사건이 없습니다." if self.bad_only.get() else "사건 기록이 없습니다.", "dim")
        for ts, label, text, level in rows:
            self.events.insert("end", _short_ts(ts) + "	", "dim")
            self.events.insert("end", label + "	", label)
            self.events.insert("end", text + "\n", {"bad": "bad", "quiet": "quiet"}.get(level, ""))
        self.events.configure(state="disabled")
        if at_top:
            self.events.yview_moveto(0)

    def _render_tabs(self, snaps):
        tabs = self._log_targets(snaps)
        if [t[1] for t in tabs] != [t[1] for t in self.log_tabs]:
            for w in self.tab_bar.winfo_children():
                w.destroy()
            self.log_tabs = tabs
            self.tab_buttons = {}
            for title, choice in tabs:
                b = tk.Button(self.tab_bar, text=title, font=(FONT, 9), relief="flat", padx=8, pady=1, cursor="hand2",
                              bd=0, highlightthickness=0, command=lambda c=choice: self.choose_log(c))
                b.pack(side="left", padx=(0, 4))
                self.tab_buttons[choice] = (b, title)
            if self.log_choice not in self.tab_buttons and tabs:
                default = next((c for t, c in tabs if c[0] == "logbook" and c[1] == "manager"), tabs[0][1])
                self.choose_log(default)
        self._paint_tabs()

    def _paint_tabs(self):
        for choice, (b, title) in self.tab_buttons.items():
            on = choice == self.log_choice
            errors = (self.counts.get(choice) or (0, 0))[0]
            b.configure(text=f"{title}  {errors}" if errors else title,
                        bg=ACCENT if on else LOG_BG, fg="white" if on else (RED if errors else FG_DIM))

    def choose_log(self, choice):
        self.log_choice = choice
        self.log_sig = None
        self._paint_tabs()
        self.poll_now()

    def _render_log(self, log):
        choice, path, sig, lines = log
        if choice != self.log_choice or lines is None:
            return
        first = self.log_sig is None
        self.log_sig = sig
        self.log_lines = lines
        today = datetime.now().strftime("%Y%m%d")
        if path is None:
            label = "로그 파일 없음"
        else:
            label = f"{path.parent.name}\\{path.name}" + ("" if path.stem == today else "   (오늘 기록 없음, 마지막 파일)")
        self.log_path_label.configure(text=label)
        self._fill_log(follow=first)

    def _refilter_log(self):
        self._fill_log(follow=True)

    def _fill_log(self, follow=False):
        at_end = self.log_text.yview()[1] > 0.98
        only = self.errors_only.get()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        shown = 0
        for line in self.log_lines:
            tag = history.line_level(line)
            if only and tag != "error":
                continue
            self.log_text.insert("end", line + "\n", tag)
            shown += 1
        if only and not shown:
            self.log_text.insert("end", "마지막 1,000줄 안에 오류 줄이 없습니다.\n")
        self.log_text.configure(state="disabled")
        if at_end or follow:
            # 위로 올려 읽는 중이면 끌어내리지 않는다. 창이 처음 그려지는 중에는 see 가 먹지 않아(2026-12-07 캡처)
            # 배치가 끝난 뒤 한 번 더 내린다.
            self.log_text.see("end")
            self.log_text.after(150, lambda: self.log_text.see("end"))

    def _render_trend(self):
        rows = self.samples
        for key in ("workbench", "logbook", "web"):
            pts = [(s["t"], (s[key].get("ms") if s[key].get("ok") else None)) for s in rows if isinstance(s.get(key), dict)]
            pct, bad = history.availability(rows, key)
            name = {"workbench": "WorkBench API", "logbook": "LogBook API", "web": "Hi-TESS 웹페이지(80번)"}[key]
            vals = [v for _, v in pts if v is not None]
            if pct is None:
                label = f"{name}   오늘 표본 없음"
            else:
                label = (f"{name}   응답한 비율 {pct}%" + (f"(응답 없던 표본 {bad}개)" if bad else "")
                         + (f"   평균 {_secs(sum(vals) / len(vals))}, 가장 느림 {_secs(max(vals))}" if vals else ""))
            self.charts[key].draw(label, pts)
        q = [(s["t"], s["logbook"].get("queue")) for s in rows
             if isinstance(s.get("logbook"), dict) and isinstance(s["logbook"].get("queue"), int)]
        qmax = max([v for _, v in q] + [0])
        self.charts["queue"].draw(f"LogBook 작업 대기   지금 {q[-1][1] if q else '-'}건, 오늘 가장 많을 때 {qmax}건", q,
                                  unit="count")

    def note(self, text, bad=False):
        self.note_label.configure(text=f"{time.strftime('%H:%M:%S')}  {text}", fg=RED if bad else FG_DIM)
        if self.clog is not None:
            self.clog.write(text, bad=bad)

    # ── 전체 단추 ──
    def on_stop_all(self):
        targets = [(p, s) for p, s in zip(self.panels, self.snaps) if s.state == sv.OK]
        if not targets:
            return
        names = ", ".join(p.cfg.label for p, _ in targets)
        warn = "".join(p._jobs_warning() for p, _ in targets)
        if not messagebox.askyesno("Hi-TESS 서버 콘솔",
                                   f"{names} 서버를 모두 끕니다. 사용자가 접속하지 못합니다(웹페이지 80번 포함).{warn}\n\n계속할까요?"):
            return
        for p, _ in targets:
            p._send("stop_all")

    def on_start_all(self):
        # 꺼 둔 서버나 꺼진 프로세스가 있는 서버에만 보낸다. Update 중인 서버는 건너뛴다(2026-12-07 145: Update 중에 눌러 거절됨)
        for p, s in zip(self.panels, self.snaps):
            st = s.status or {}
            if s.state == sv.OK:
                if st.get("update", {}).get("running"):
                    self.note(f"{p.cfg.label}: Update 중이라 켜기를 건너뜁니다")
                    continue
                if st.get("intentional_stop") or any(x.get("state") != "running" for x in st.get("processes") or []):
                    p._send("start_all")
                else:
                    self.note(f"{p.cfg.label}: 이미 모두 켜져 있습니다")
            elif s.state == sv.DOWN and not s.problem:
                self.run_bg(f"{p.cfg.label} 관리 프로그램 띄우기", lambda cfg=p.cfg: sv.launch_manager(cfg))

    # ── 두 번째 실행이 보낸 '앞으로' 요청, 콘솔 코드 바뀜 ──
    def _raise_tick(self):
        self.root.after(1000, self._raise_tick)
        if not self.raise_dir:
            return
        flag = self.raise_dir / RAISE_FILENAME
        if flag.exists():
            try:
                flag.unlink()
            except OSError:
                pass
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(300, lambda: self.root.attributes("-topmost", False))
            self.root.focus_force()

    @staticmethod
    def _code_stamp():
        files = list(PACKAGE_DIR.glob("*.py")) + [PACKAGE_DIR.parent / "serverguard" / "control.py"]
        stamp = []
        for f in files:
            try:
                stamp.append((f.name, f.stat().st_mtime))
            except OSError:
                pass
        return sorted(stamp)

    def _code_tick(self):
        self.root.after(10000, self._code_tick)
        if self.banner_btn is not None or self._code_stamp() == self.started_code:
            return
        self.banner.configure(text="콘솔 코드가 바뀌었습니다(Update). 콘솔만 다시 열면 됩니다(서버는 그대로).")
        self.banner_btn = _btn(self.banner.master, "콘솔 다시 열기", self.reopen, color=ACCENT, fg="white")
        self.banner_btn.pack(after=self.banner, anchor="w", padx=20, pady=(2, 4))

    def reopen(self):
        from .__main__ import relaunch_self
        self.note("콘솔을 다시 엽니다(코드 바뀜)")
        relaunch_self()
        self.on_close()

    def on_close(self):
        self._closing = True
        self._wake.set()
        self.root.destroy()
