"""계획 81 — 서버 콘솔의 화면 밖 판단(상태 분류, 사건 이름, 로그 끝 읽기, 설정)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server_console import config as cfgmod  # noqa: E402
from server_console import servers as sv  # noqa: E402

FRESH = {"instance": "1-1", "written_at": 100.0}


def test_classify_states():
    assert sv.classify(sv.ALIVE, FRESH, 3.0, True) == sv.OK
    assert sv.classify(sv.ALIVE, FRESH, 60.0, True) == sv.STALE          # 화면 스레드가 막힘
    assert sv.classify(sv.ALIVE, None, None, True) == sv.LEGACY          # 옛 방식(창 모드)
    assert sv.classify(sv.ALIVE, {**FRESH, "stopped": True}, 1.0, True) == sv.LEGACY
    assert sv.classify(sv.DEAD, FRESH, 60.0, True) == sv.ORPHAN          # 서버만 돎
    assert sv.classify(sv.DEAD, None, None, False) == sv.DOWN
    assert sv.classify(sv.UNREADABLE, FRESH, 2.0, True) == sv.OK
    assert sv.classify(sv.UNREADABLE, None, None, True) == sv.UNKNOWN


def test_event_labels_in_korean():
    assert sv.event_label({"event": "api_start"}) == "API 시작"
    assert sv.event_label({"event": "worker_crash"}) == "Worker 비정상 종료"
    assert sv.event_label({"event": "index_backoff_wait"}) == "Index 재시작 대기(연속 실패)"
    assert sv.event_label({"event": "server_start"}) == "API 시작"                  # WorkBench 이름
    assert sv.event_label({"event": "zombie_detected"}) == "API 3분 무응답, 강제 재시작"
    assert sv.event_label({"event": "control_request", "detail": {"action": "update", "message": "Update 시작"}}) \
        == "콘솔 요청 update: Update 시작"
    assert sv.event_label({"event": "watchdog_revive_result", "detail": {"recovered": False}}).endswith("(응답 없음)")
    assert sv.event_label({"event": "something_new"}) == "something_new"


def test_merged_events_newest_first():
    wb = [{"ts": "2026-12-07T10:00:00+09:00", "event": "manager_start"}]
    lb = [{"ts": "2026-12-07T11:00:00+09:00", "event": "api_start"},
          {"ts": "2026-12-07T09:00:00+09:00", "event": "api_crash"}]
    rows = sv.merged_events([("WorkBench", wb), ("LogBook", lb)])
    assert [(r[1], r[2]) for r in rows] == [("LogBook", "API 시작"), ("WorkBench", "관리 프로그램 시작"),
                                            ("LogBook", "API 비정상 종료")]


def test_tail_lines_reads_only_the_end(tmp_path):
    f = tmp_path / "a.log"
    f.write_text("".join(f"줄 {i}\n" for i in range(5000)), encoding="utf-8")
    lines = sv.tail_lines(f, n=3, max_bytes=200)
    assert lines == ["줄 4997", "줄 4998", "줄 4999"]
    assert sv.tail_lines(tmp_path / "없음.log") == []


def test_latest_log_and_events(tmp_path):
    (tmp_path / "uvicorn").mkdir()
    (tmp_path / "uvicorn" / "20261206.log").write_text("x", encoding="utf-8")
    (tmp_path / "uvicorn" / "20261207.log").write_text("y", encoding="utf-8")
    (tmp_path / "uvicorn" / "stderr.log").write_text("z", encoding="utf-8")       # 날짜 로그가 아니면 고르지 않는다
    assert sv.latest_log(tmp_path, "uvicorn").name == "20261207.log"
    assert sv.latest_log(tmp_path, "없음") is None
    (tmp_path / "server_events.jsonl").write_text(
        json.dumps({"ts": "t", "event": "api_start"}) + "\n깨진 줄\n", encoding="utf-8")
    assert [e["event"] for e in sv.read_events(tmp_path)] == ["api_start"]


def test_config_without_local_file_shows_only_logbook(tmp_path):
    wb, lb = cfgmod.load(tmp_path / "없는파일.json")
    assert wb.problem.startswith("경로 설정 필요")
    assert lb.backend_dir == cfgmod.LOGBOOK_BACKEND
    assert lb.health_url.endswith(":9095/api/system/health")


def test_config_reads_workbench_paths(tmp_path):
    wb_dir = tmp_path / "wb"
    (wb_dir / "WorkBenchEnv" / "Scripts").mkdir(parents=True)
    (wb_dir / "server_manager.py").write_text("", encoding="utf-8")
    (wb_dir / "WorkBenchEnv" / "Scripts" / "pythonw.exe").write_text("", encoding="utf-8")
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"workbench": {"backend_dir": str(wb_dir)}}), encoding="utf-8-sig")
    wb, _ = cfgmod.load(f)
    assert wb.problem == ""
    assert wb.pythonw == wb_dir / "WorkBenchEnv" / "Scripts" / "pythonw.exe"
    assert wb.script == wb_dir / "server_manager.py"


def test_send_needs_instance(tmp_path):
    cfg = cfgmod.ServerConfig(key="logbook", label="LogBook", backend_dir=tmp_path, pythonw=None,
                              health_url="", port=1)
    assert sv.send(cfg, None, "update") is None                       # 옛 방식: 요청 못 놓음
    rid = sv.send(cfg, {"instance": "5-5"}, "restart", target="all")
    req = json.loads((tmp_path / "logs" / "control" / f"req-{rid}.json").read_text(encoding="utf-8"))
    assert req["instance"] == "5-5" and req["args"] == {"target": "all"}


def test_launch_manager_detaches_hidden(tmp_path):
    import subprocess
    calls = []
    cfg = cfgmod.ServerConfig(key="logbook", label="LogBook", backend_dir=tmp_path, pythonw=tmp_path / "pythonw.exe",
                              health_url="", port=1)
    sv.launch_manager(cfg, spawn=lambda argv, **kw: calls.append((argv, kw)))
    argv, kw = calls[0]
    assert argv == [str(tmp_path / "pythonw.exe"), str(tmp_path / "server_manager.py"), "--hidden"]
    assert kw["creationflags"] & subprocess.DETACHED_PROCESS
    assert kw["cwd"] == str(tmp_path)
