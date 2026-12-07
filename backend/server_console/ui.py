"""서버 콘솔 화면(tkinter). 상태는 뒤 스레드가 2초마다 모으고 화면 스레드는 그리기만 한다."""
import os
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext

import psutil

from . import servers as sv
from .config import PACKAGE_DIR

POLL_SEC = 2.0
RAISE_FILENAME = "console-raise"

BG = "#1e2130"
PANEL = "#252a3a"
PANEL2 = "#2c3246"
ACCENT = "#4f8ef7"
GREEN = "#3ecf8e"
RED = "#f76f6f"
YELLOW = "#f7c94f"
GREY = "#6b7390"
FG = "#e8eaf0"
FG_DIM = "#8890a8"
LOG_BG = "#161925"
LOG_FG = "#c8d0e0"
FONT = "Malgun Gothic"

PROC_TEXT = {"running": ("정상", GREEN), "starting": ("시작 중", YELLOW), "restarting": ("다시 띄우는 중", YELLOW),
             "updating": ("Update 중", YELLOW), "stopped": ("꺼 둠", GREY), "down": ("꺼짐", RED)}
STATE_TEXT = {sv.OK: ("정상", GREEN), sv.STALE: ("응답 없음", RED), sv.LEGACY: ("옛 방식(창 모드)", YELLOW),
              sv.ORPHAN: ("관리 프로그램 없음", RED), sv.DOWN: ("꺼짐", RED), sv.UNKNOWN: ("확인 불가", YELLOW),
              sv.NOT_CONFIGURED: ("설정 필요", GREY)}
STATE_HELP = {
    sv.STALE: "관리 프로그램이 상태를 15초 넘게 쓰지 않습니다(화면 스레드가 막혔을 수 있음).",
    sv.LEGACY: "상태 파일이 없는 옛 관리 프로그램(창 모드)입니다. 보기만 되고 단추는 꺼집니다. 그 창을 닫고 [다시 띄우기].",
    sv.ORPHAN: "관리 프로그램 없이 서버만 응답합니다. 자동 재시작과 감시가 없는 상태입니다.",
    sv.DOWN: "관리 프로그램도 서버도 꺼져 있습니다.",
    sv.UNKNOWN: "관리 프로그램이 살아 있는지 읽지 못했습니다(권한).",
}


def _btn(parent, text, command, color=PANEL2, fg=FG, width=None):
    b = tk.Button(parent, text=text, command=command, font=(FONT, 9, "bold"), bg=color, fg=fg,
                  activebackground=ACCENT, activeforeground="white", relief="flat", cursor="hand2",
                  padx=10, pady=4, disabledforeground=GREY)
    if width:
        b.configure(width=width)
    return b


def _short_ts(ts):
    # "2026-12-07T13:00:42+09:00" → "12-07 13:00:42"
    return ts[5:19].replace("T", " ") if len(ts) >= 19 else ts


class ServerPanel:
    def __init__(self, app, parent, cfg):
        self.app = app
        self.cfg = cfg
        self.snap = None
        self.frame = tk.Frame(parent, bg=PANEL, padx=16, pady=12)
        head = tk.Frame(self.frame, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text=cfg.label, font=(FONT, 15, "bold"), bg=PANEL, fg=FG).pack(side="left")
        tk.Label(head, text=f":{cfg.port}", font=(FONT, 10), bg=PANEL, fg=FG_DIM).pack(side="left", padx=(6, 0), pady=(5, 0))
        self.badge = tk.Label(head, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=FG_DIM)
        self.badge.pack(side="right")
        self.help = tk.Label(self.frame, text="", font=(FONT, 9), bg=PANEL, fg=YELLOW, justify="left", anchor="w",
                             wraplength=480)
        self.help.pack(fill="x", pady=(4, 0))
        self.rows = tk.Frame(self.frame, bg=PANEL)
        self.rows.pack(fill="x", pady=(8, 4))
        self.row_widgets = {}
        self.info = tk.Label(self.frame, text="", font=(FONT, 9), bg=PANEL, fg=FG_DIM, justify="left", anchor="w",
                             wraplength=480)
        self.info.pack(fill="x", pady=(2, 6))
        self.warn = tk.Label(self.frame, text="", font=(FONT, 9, "bold"), bg=PANEL, fg=YELLOW, justify="left",
                             anchor="w", wraplength=480)
        self.warn.pack(fill="x")
        btns = tk.Frame(self.frame, bg=PANEL)
        btns.pack(side="bottom", fill="x", pady=(8, 0))      # 두 칸의 단추 높이를 맞춘다
        self.b_update = _btn(btns, "⟳  Update", self.on_update, color=ACCENT, fg="white")
        self.b_update.pack(side="left", padx=(0, 6))
        self.b_restart = _btn(btns, "재시작", self.on_restart)
        self.b_restart.pack(side="left", padx=(0, 6))
        self.b_relaunch = _btn(btns, "관리 프로그램 다시 띄우기", self.on_relaunch)
        self.b_relaunch.pack(side="left", padx=(0, 6))
        self.b_folder = _btn(btns, "로그 폴더", self.on_folder)
        self.b_folder.pack(side="right")
        self.b_window = _btn(btns, "관리 창", self.on_window)
        self.b_window.pack(side="right", padx=(0, 6))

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
                text, color = "꺼 둠", GREY
            elif any(p.get("state") != "running" for p in procs):
                text, color = "일부 꺼짐", YELLOW
        self.badge.configure(text="● " + text, fg=color)
        self.help.configure(text=snap.problem or STATE_HELP.get(snap.state, ""))
        self._render_rows(snap)
        self._render_info(snap)
        ok = snap.state == sv.OK
        busy = bool(st.get("update", {}).get("running"))
        self.b_update.configure(state="normal" if ok and not busy else "disabled")
        self.b_restart.configure(state="normal" if ok and not busy else "disabled")
        self.b_window.configure(state="normal" if ok else "disabled",
                                text="관리 창 숨기기" if st.get("window_visible") else "관리 창")
        relaunch = snap.state in (sv.ORPHAN, sv.DOWN, sv.STALE, sv.LEGACY) or (ok and st.get("code_changed"))
        self.b_relaunch.configure(state="normal" if relaunch and not snap.problem else "disabled")
        self.b_folder.configure(state="normal" if self.cfg.log_dir and Path(self.cfg.log_dir).exists() else "disabled")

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
                dot = tk.Label(row, text="●", font=(FONT, 13), bg=PANEL)
                dot.pack(side="left")
                name = tk.Label(row, text=p.get("name", ""), width=7, anchor="w", font=(FONT, 10, "bold"), bg=PANEL, fg=FG)
                name.pack(side="left", padx=(4, 0))
                state = tk.Label(row, text="", width=13, anchor="w", font=(FONT, 10), bg=PANEL)
                state.pack(side="left")
                detail = tk.Label(row, text="", anchor="w", font=(FONT, 9), bg=PANEL, fg=FG_DIM)
                detail.pack(side="left", fill="x", expand=True)
                self.row_widgets[p.get("key")] = (dot, state, detail)
        health = (snap.status or {}).get("health") or {}
        for p in procs:
            dot, state, detail = self.row_widgets[p.get("key")]
            text, color = PROC_TEXT.get(p.get("state"), (p.get("state", ""), FG_DIM))
            bits = []
            if p.get("port"):
                bits.append(f":{p['port']}")
            if p.get("pid"):
                bits.append(f"PID {p['pid']}")
            if p.get("key") == "api":
                if snap.health_ok and snap.health_ms is not None:
                    bits.append(f"응답 {snap.health_ms / 1000:.2f}초")
                elif p.get("state") == "running":
                    bits.append("응답 없음")
                    if health.get("fail_streak"):
                        bits.append(f"연속 {health['fail_streak']}번")
                    text, color = "응답 없음", YELLOW
            if p.get("state") == "restarting" and p.get("next_restart_at"):
                bits.append(f"{sv.fmt_time(p['next_restart_at'])} 에 다시")
            if p.get("crashes"):
                bits.append(f"비정상 종료 {p['crashes']}번")
            dot.configure(fg=color)
            state.configure(text=text, fg=color)
            detail.configure(text="  ".join(bits))

    def _render_info(self, snap):
        st = snap.status or {}
        lines = []
        if snap.jobs is not None:
            lines.append(f"해석 진행 중 {snap.jobs['running']}건 (대기 {snap.jobs['pending']})")
        git = (st.get("git") or {}).get("hash")
        if git:
            lines.append(f"커밋 {git}")
        upd = st.get("update") or {}
        if upd.get("running"):
            lines.append(f"Update 중: {upd.get('step') or ''}")
        last = upd.get("last")
        if last:
            when = sv.fmt_time(last.get("finished_at"))
            if last.get("ok"):
                change = f"{last.get('before')} → {last.get('after')}" if last.get("before") != last.get("after") else "바뀐 것 없음"
                lines.append(f"마지막 Update {when} 성공 ({change})")
            else:
                lines.append(f"마지막 Update {when} 실패: {last.get('message', '')}")
        reqs = st.get("requests") or []
        if reqs:
            r = reqs[0]
            lines.append(f"마지막 요청 {sv.fmt_time(r.get('at'))} {r.get('action')}: {r.get('message')}")
        if snap.status and snap.state == sv.STALE and snap.status_age is not None:
            lines.append(f"상태 파일이 {int(snap.status_age)}초 전 것입니다")
        self.info.configure(text="\n".join(lines))
        warn = ""
        if st.get("code_changed") and snap.state == sv.OK:
            warn = "관리 프로그램 코드가 바뀌었습니다. [관리 프로그램 다시 띄우기]로 반영하세요(서버가 잠깐 멈춤)."
        self.warn.configure(text=warn)

    # ── 단추 ──
    def _jobs_warning(self):
        jobs = self.snap.jobs if self.snap else None
        if jobs and jobs.get("running"):
            return f"\n\n지금 해석 {jobs['running']}건이 돌고 있습니다. 끊깁니다."
        return ""

    def _send(self, action, **args):
        rid = sv.send(self.cfg, self.snap.status if self.snap else None, action, **args)
        if rid is None:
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


class ConsoleApp:
    def __init__(self, root, configs, *, auto_launch=True, raise_dir=None):
        self.root = root
        self.configs = configs
        self.raise_dir = Path(raise_dir) if raise_dir else None
        self.started_code = self._code_stamp()
        self.log_choice = None          # (서버 key, 하위 폴더)
        self.log_sig = None
        self.log_tabs = []
        self.log_lines = []
        self.snaps = []
        self._wake = threading.Event()
        self._closing = False

        root.title("Hi-TESS 서버 콘솔")
        root.configure(bg=BG)
        root.geometry("1200x820")
        root.minsize(900, 600)
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        threading.Thread(target=self._poll_loop, args=(auto_launch,), daemon=True).start()
        root.after(1000, self._raise_tick)
        root.after(10000, self._code_tick)

    # ── 틀 ──
    def _build(self):
        top = tk.Frame(self.root, bg=BG, padx=20, pady=12)
        top.pack(fill="x")
        tk.Label(top, text="Hi-TESS 서버 콘솔", font=(FONT, 17, "bold"), bg=BG, fg=FG).pack(side="left")
        tk.Label(top, text="이 창을 닫아도 서버는 계속 돕니다", font=(FONT, 9), bg=BG, fg=FG_DIM).pack(side="left", padx=(12, 0), pady=(6, 0))
        _btn(top, "모두 끄기", self.on_stop_all, color=PANEL2, fg=RED).pack(side="right")
        _btn(top, "모두 켜기", self.on_start_all, color=PANEL2, fg=GREEN).pack(side="right", padx=(0, 6))
        self.banner = tk.Label(self.root, text="", font=(FONT, 9, "bold"), bg=BG, fg=YELLOW, anchor="w", padx=20)
        self.banner.pack(fill="x")
        self.banner_btn = None

        mid = tk.Frame(self.root, bg=BG, padx=12)
        mid.pack(fill="x")
        mid.columnconfigure(0, weight=1, uniform="p")
        mid.columnconfigure(1, weight=1, uniform="p")
        self.panels = []
        for i, cfg in enumerate(self.configs):
            panel = ServerPanel(self, mid, cfg)
            panel.frame.grid(row=0, column=i, sticky="nsew", padx=8, pady=4)
            self.panels.append(panel)

        ev_head = tk.Frame(self.root, bg=BG, padx=20)
        ev_head.pack(fill="x", pady=(10, 2))
        tk.Label(ev_head, text="사건 기록 (두 서버, 최신이 위)", font=(FONT, 9, "bold"), bg=BG, fg=FG_DIM).pack(side="left")
        self.note_label = tk.Label(ev_head, text="", font=(FONT, 9), bg=BG, fg=FG_DIM)
        self.note_label.pack(side="right")
        self.events = tk.Text(self.root, height=8, font=("Consolas", 9), bg=LOG_BG, fg=LOG_FG, relief="flat",
                              padx=10, pady=6, state="disabled", wrap="none")
        self.events.pack(fill="x", padx=20)
        self.events.tag_config("wb", foreground="#8bc1ff")
        self.events.tag_config("lb", foreground="#8fe3c8")
        self.events.tag_config("dim", foreground=FG_DIM)
        self.events.tag_config("bad", foreground=RED)

        lg_head = tk.Frame(self.root, bg=BG, padx=20)
        lg_head.pack(fill="x", pady=(10, 2))
        tk.Label(lg_head, text="로그", font=(FONT, 9, "bold"), bg=BG, fg=FG_DIM).pack(side="left", padx=(0, 10))
        self.tab_bar = tk.Frame(lg_head, bg=BG)
        self.tab_bar.pack(side="left", fill="x")
        self.log_path_label = tk.Label(lg_head, text="", font=(FONT, 8), bg=BG, fg=FG_DIM)
        self.log_path_label.pack(side="right")
        self.log_text = scrolledtext.ScrolledText(self.root, font=("Consolas", 9), bg=LOG_BG, fg=LOG_FG,
                                                  relief="flat", padx=10, pady=6, state="disabled", wrap="none")
        self.log_text.pack(fill="both", expand=True, padx=20, pady=(0, 14))
        self.log_text.tag_config("error", foreground=RED)
        self.log_text.tag_config("warning", foreground=YELLOW)

    # ── 뒤 스레드: 상태 모으기 ──
    def _poll_loop(self, auto_launch):
        if auto_launch:
            self._startup_launch()
        while not self._closing:
            try:
                snaps = [sv.snapshot(cfg) for cfg in self.configs]
                log = self._read_log(snaps)
                self.root.after(0, self._render, snaps, log)
            except Exception as exc:          # 모으기가 실패해도 루프는 이어 간다
                try:
                    self.root.after(0, self.note, f"상태 읽기 실패: {type(exc).__name__}: {exc}")
                except Exception:
                    return
            self._wake.wait(POLL_SEC)
            self._wake.clear()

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
                self.root.after(0, self.note, f"{cfg.label} 관리 프로그램을 띄우지 못했습니다: {exc}")

    def _read_log(self, snaps):
        choice = self.log_choice
        if choice is None:
            return None
        cfg = next((c for c in self.configs if c.key == choice[0]), None)
        if cfg is None:
            return None
        path = sv.latest_log(cfg.log_dir, choice[1])
        if path is None:
            return (choice, None, None, [])
        try:
            sig = (str(path), path.stat().st_size, path.stat().st_mtime)
        except OSError:
            sig = (str(path), None, None)
        if sig == self.log_sig:
            return (choice, path, sig, None)       # 바뀌지 않음
        return (choice, path, sig, sv.tail_lines(path, n=300))

    def poll_now(self):
        self._wake.set()

    def run_bg(self, title, fn):
        self.note(f"{title}...")

        def work():
            try:
                fn()
                msg = f"{title}: 요청함"
            except Exception as exc:
                msg = f"{title} 실패: {exc}"
            try:
                self.root.after(0, self.note, msg)
            except Exception:
                pass
            self.poll_now()
        threading.Thread(target=work, daemon=True).start()

    # ── 그리기 ──
    def _render(self, snaps, log):
        self.snaps = snaps
        for panel, snap in zip(self.panels, snaps):
            panel.render(snap)
        self._render_events(snaps)
        self._render_tabs(snaps)
        if log is not None:
            self._render_log(log)

    def _render_events(self, snaps):
        rows = sv.merged_events([(s.label, s.events) for s in snaps], n=60)
        self.events.configure(state="normal")
        self.events.delete("1.0", "end")
        for ts, label, text in rows:
            self.events.insert("end", _short_ts(ts) + "  ", "dim")
            self.events.insert("end", f"{label:<10}", "wb" if label == "WorkBench" else "lb")
            bad = any(w in text for w in ("실패", "비정상", "무응답", "포기", "응답 없음"))
            self.events.insert("end", text + "\n", "bad" if bad else "")
        self.events.configure(state="disabled")

    def _render_tabs(self, snaps):
        tabs = []
        for snap in snaps:
            short = "WB" if snap.key == "workbench" else "LB"
            for name, sub in snap.logs.items():
                tabs.append((f"{short} {name}", (snap.key, sub)))
        if [t[1] for t in tabs] != [t[1] for t in self.log_tabs]:
            for w in self.tab_bar.winfo_children():
                w.destroy()
            self.log_tabs = tabs
            self.tab_buttons = {}
            for title, choice in tabs:
                b = tk.Button(self.tab_bar, text=title, font=(FONT, 9), relief="flat", padx=8, pady=1, cursor="hand2",
                              command=lambda c=choice: self.choose_log(c))
                b.pack(side="left", padx=(0, 4))
                self.tab_buttons[choice] = b
            if self.log_choice not in self.tab_buttons and tabs:
                default = next((c for t, c in tabs if c[0] == "logbook" and c[1] == "manager"), tabs[0][1])
                self.choose_log(default)
        for choice, b in self.tab_buttons.items():
            on = choice == self.log_choice
            b.configure(bg=ACCENT if on else PANEL2, fg="white" if on else FG_DIM)

    def choose_log(self, choice):
        self.log_choice = choice
        self.log_sig = None
        for c, b in getattr(self, "tab_buttons", {}).items():
            on = c == choice
            b.configure(bg=ACCENT if on else PANEL2, fg="white" if on else FG_DIM)
        self.poll_now()

    def _render_log(self, log):
        choice, path, sig, lines = log
        if choice != self.log_choice or lines is None:
            return
        first = self.log_sig is None
        self.log_sig = sig
        self.log_path_label.configure(text=f"{path.parent.name}\\{path.name}" if path else "로그 파일 없음")
        at_end = self.log_text.yview()[1] > 0.98
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        for line in lines:
            low = line.lower()
            tag = "error" if ("error" in low or "traceback" in low or "실패" in line) else ("warning" if "warning" in low else "")
            self.log_text.insert("end", line + "\n", tag)
        self.log_text.configure(state="disabled")
        if at_end or first:
            # 위로 올려 읽는 중이면 끌어내리지 않는다. 창이 처음 그려지는 중에는 see 가 먹지 않아(2026-12-07 캡처)
            # 배치가 끝난 뒤 한 번 더 내린다.
            self.log_text.see("end")
            self.log_text.after(150, lambda: self.log_text.see("end"))

    def note(self, text):
        self.note_label.configure(text=f"{time.strftime('%H:%M:%S')}  {text}")

    # ── 전체 단추 ──
    def on_stop_all(self):
        targets = [(p, s) for p, s in zip(self.panels, self.snaps) if s.state == sv.OK]
        if not targets:
            return
        names = ", ".join(p.cfg.label for p, _ in targets)
        warn = "".join(p._jobs_warning() for p, _ in targets)
        if not messagebox.askyesno("Hi-TESS 서버 콘솔", f"{names} 서버를 모두 끕니다. 사용자가 접속하지 못합니다.{warn}\n\n계속할까요?"):
            return
        for p, _ in targets:
            p._send("stop_all")

    def on_start_all(self):
        for p, s in zip(self.panels, self.snaps):
            if s.state == sv.OK:
                p._send("start_all")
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
        relaunch_self()
        self.on_close()

    def on_close(self):
        self._closing = True
        self._wake.set()
        self.root.destroy()
