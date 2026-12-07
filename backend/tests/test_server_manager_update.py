"""2026-11-19 — Server Manager Update 순서: 서버가 도는 채로 git pull → 중지 → (pip) → 재시작.

예전에는 먼저 끄고 pull 해서 GitHub 에서 받는 시간만큼 검색이 멈춰 있었고(Update 직후 검색이 회색 줄로 한동안 멈춤),
pull 이 실패하면 서버가 꺼진 채로 남았다. 창(tkinter)은 띄우지 않고 가짜 self 로 _update_worker 만 돌린다."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server_manager  # noqa: E402


def _boom():
    raise RuntimeError("화면 스레드에서 중지 실패")

Manager = server_manager.LogbookManager


def _fake(pull_ok=True, req_changed=False, stop_fails=False, hashes=("abc1234", "abc1234"), code_changed=False):
    calls = []
    records = []
    hash_iter = iter(hashes)

    def after(_ms, fn, *args):
        fn(*args)   # 화면 스레드 대신 바로 실행

    me = SimpleNamespace(
        root=SimpleNamespace(after=after),
        _log=lambda *a: None,
        _get_git_hash=lambda: next(hash_iter, hashes[-1]),
        _run_cmd_capture=lambda cmd, cwd: (calls.append("pull") or (pull_ok, ["fatal: x"])),
        _stop_api=lambda: (calls.append("stop_api"), _boom() if stop_fails else None),
        _stop_children=lambda: calls.append("stop_children"),
        _requirements_changed=lambda: req_changed,
        _run_cmd=lambda cmd, cwd: calls.append("pip"),
        _post_update_start=lambda: calls.append("start"),
        _health_check_after_update=lambda: calls.append("health"),
        _finish_update=lambda: calls.append("finish"),
        _record_update=lambda started, ok, before, after, message, code_changed=False:
            records.append({"ok": ok, "before": before, "after": after, "message": message,
                            "code_changed": code_changed}),
        _manager_code_changed=lambda before, after: code_changed,
        code_changed=False,
        update_step="",
    )
    me.records = records
    me._on_ui_and_wait = lambda fn, timeout=120: Manager._on_ui_and_wait(me, fn, timeout)
    return me, calls


def test_pull_before_stop(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake()
    Manager._update_worker(me)
    assert calls == ["pull", "stop_api", "stop_children", "start", "health", "finish"]


def test_pip_after_stop_when_requirements_changed(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake(req_changed=True)
    Manager._update_worker(me)
    assert calls == ["pull", "stop_api", "stop_children", "pip", "start", "health", "finish"]


def test_failed_pull_keeps_services_running(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake(pull_ok=False)
    Manager._update_worker(me)
    assert calls == ["pull", "finish"]   # 끄지 않는다


def test_success_records_result(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake(hashes=("aaa1111", "bbb2222"))
    Manager._update_worker(me)
    assert me.records == [{"ok": True, "before": "aaa1111", "after": "bbb2222", "message": "", "code_changed": False}]


def test_failed_pull_records_failure(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake(pull_ok=False)
    Manager._update_worker(me)
    assert me.records[0]["ok"] is False and "git pull" in me.records[0]["message"]


def test_stop_failure_aborts_before_pip(monkeypatch, tmp_path):
    """계획 81 — 중지가 실패하면 pip 와 재시작 단계로 넘어가지 않고, 꺼진 것만 다시 켠다."""
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    monkeypatch.setattr(server_manager, "LOG_DIR", tmp_path)     # 실제 backend/logs 사건 기록에 쓰지 않게
    me, calls = _fake(req_changed=True, stop_fails=True)
    Manager._update_worker(me)
    assert calls == ["pull", "stop_api", "start", "finish"]
    assert me.records[0]["ok"] is False and "중지 실패" in me.records[0]["message"]
    assert "update_stop_failed" in (tmp_path / "server_events.jsonl").read_text(encoding="utf-8")


def test_manager_code_change_is_flagged(monkeypatch):
    monkeypatch.setattr(server_manager.time, "sleep", lambda s: None)
    me, calls = _fake(hashes=("aaa1111", "bbb2222"), code_changed=True)
    Manager._update_worker(me)
    assert me.code_changed is True
    assert me.records[0]["code_changed"] is True


def test_ui_wait_timeout_reports_failure():
    me = SimpleNamespace(root=SimpleNamespace(after=lambda ms, fn, *a: None))   # 화면 스레드가 돌지 않음
    ok, why = Manager._on_ui_and_wait(me, lambda: None, timeout=0.05)
    assert ok is False and "끝나지 않음" in why
