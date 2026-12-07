"""Hi-TESS 서버 콘솔 시작점: pythonw -m server_console (HiTESS_Console.bat).

옵션
  --config <파일>     console.local.json 대신(시험용)
  --no-launch         켤 때 관리 프로그램을 띄우지 않는다(보기만, 시험용)
  --snapshot <png>    창을 그린 뒤 그 창만 찍어 저장하고 끝낸다(시험용, --snapshot-delay 초 뒤)
  --wait-pid <pid>    그 프로세스가 끝나길 기다린 뒤 시작(콘솔 다시 열기)
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from serverguard.singleton import NamedMutex  # noqa: E402

from . import config as cfgmod  # noqa: E402

MUTEX_NAME = "HiTESS-server-console"


def relaunch_self():
    """같은 인자로 새 콘솔을 띄운다. 새 콘솔은 이 프로세스가 끝나길 기다린다(뮤텍스)."""
    args, skip = [], False
    for a in sys.argv[1:]:
        if skip:
            skip = False
            continue
        if a == "--wait-pid":
            skip = True
            continue
        args.append(a)
    argv = [sys.executable, "-m", "server_console", *args, "--wait-pid", str(os.getpid())]
    subprocess.Popen(argv, cwd=str(cfgmod.LOGBOOK_BACKEND), close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


def _redirect_output(log_dir):
    """pythonw 는 표준 출력과 오류가 없다. 잡히지 않은 오류를 파일에 남긴다."""
    folder = Path(log_dir) / "console"
    folder.mkdir(parents=True, exist_ok=True)
    stream = open(folder / "stderr.log", "a", encoding="utf-8", buffering=1)
    stream.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} 시작 (PID {os.getpid()}) =====\n")
    sys.stdout = stream
    sys.stderr = stream

    def hook(exc_type, exc, tb):
        import traceback
        traceback.print_exception(exc_type, exc, tb, file=stream)

    sys.excepthook = hook
    threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)
    return hook


def _dpi_aware():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog="server_console")
    ap.add_argument("--config")
    ap.add_argument("--no-launch", action="store_true")
    ap.add_argument("--snapshot")
    ap.add_argument("--snapshot-delay", type=float, default=8.0)
    ap.add_argument("--wait-pid", type=int)
    opts = ap.parse_args(argv)

    configs = cfgmod.load(opts.config)
    lb_logs = configs[1].log_dir
    hook = None
    if sys.executable.lower().endswith("pythonw.exe"):
        hook = _redirect_output(lb_logs)

    if opts.wait_pid:
        import psutil
        try:
            psutil.Process(opts.wait_pid).wait(timeout=20)
        except Exception:
            pass

    mutex_name = MUTEX_NAME if not opts.snapshot else MUTEX_NAME + "-snapshot"
    if not NamedMutex(mutex_name).acquire():
        # 이미 떠 있다: 그 창을 앞으로 불러내고 끝낸다
        try:
            flag = Path(lb_logs) / "control" / "console-raise"
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.write_text(str(time.time()), encoding="utf-8")
        except Exception:
            pass
        return 0

    _dpi_aware()
    import tkinter as tk

    from .ui import ConsoleApp

    root = tk.Tk()
    if hook is not None:
        root.report_callback_exception = hook
    app = ConsoleApp(root, configs, auto_launch=not opts.no_launch,
                     raise_dir=Path(lb_logs) / "control")
    if opts.snapshot:
        def shoot():
            from PIL import ImageGrab
            root.attributes("-topmost", True)
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            w, h = root.winfo_width(), root.winfo_height()
            ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True).save(opts.snapshot)
            app.on_close()
        root.after(int(opts.snapshot_delay * 1000), shoot)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
