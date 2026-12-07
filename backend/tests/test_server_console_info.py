"""계획 81 확장(2026-12-07) — 콘솔의 판정, 웹페이지 숫자, 콘솔 기록. 화면 없이 시험한다."""
import json
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server_console import config as cfgmod  # noqa: E402
from server_console import history  # noqa: E402
from server_console import portal as web  # noqa: E402
from server_console import servers as sv  # noqa: E402
from server_console import verdict  # noqa: E402

TODAY = date(2026, 12, 7)


def _snap(key="logbook", **kw):
    procs = kw.pop("procs", [{"key": "api", "name": "API", "state": "running"},
                             {"key": "worker", "name": "Worker", "state": "running"},
                             {"key": "portal", "name": "Portal", "state": "running"}])
    s = sv.Snapshot(key=key, label="LogBook" if key == "logbook" else "WorkBench", state=sv.OK, health_ok=True)
    s.status = {"instance": "1", "processes": procs, **kw.pop("status", {})}
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_event_level_and_today_counts():
    assert sv.event_level({"event": "api_crash"}) == "bad"
    assert sv.event_level({"event": "zombie_detected"}) == "bad"
    assert sv.event_level({"event": "manager_start"}) == "quiet"
    assert sv.event_level({"event": "worker_start"}) == "quiet"
    assert sv.event_level({"event": "api_restart_done"}) == ""
    assert sv.event_level({"event": "control_request", "detail": {"ok": False}}) == "bad"
    assert sv.event_level({"event": "control_request",
                           "detail": {"ok": False, "message": "Update 진행 중이라 받지 않음"}}) == ""
    assert sv.event_level({"event": "console", "detail": {"bad": True}}) == "bad"
    events = [{"ts": "2026-12-07T09:00:00+09:00", "event": "portal_crash"},
              {"ts": "2026-12-07T09:00:03+09:00", "event": "portal_restart_done"},
              {"ts": "2026-12-06T23:00:00+09:00", "event": "api_crash"}]          # 어제는 세지 않는다
    assert sv.today_counts(events, TODAY) == {"restarts": 1, "crashes": 1, "problems": 1}
    rows = sv.merged_events([("LogBook", events)], only_bad=True)
    assert [r[2] for r in rows] == ["Portal 비정상 종료", "API 비정상 종료"]
    assert sv.event_label({"event": "console", "detail": {"message": "콘솔을 열었습니다"}}) == "콘솔을 열었습니다"


def test_uptime_text():
    assert sv.uptime_text(100, now=100 + 45) == "45초"
    assert sv.uptime_text(0, now=3 * 3600 + 12 * 60) == "3시간 12분"
    assert sv.uptime_text(0, now=2 * 86400 + 4 * 3600) == "2일 4시간"
    assert sv.uptime_text(None) == ""


def test_local_status_is_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(sv, "probe", lambda url, timeout=3: calls.append(url) or (True, 5, {"jobs": {}}))
    sv._local_cache.clear()
    assert sv._local_status("u", now=1000.0)[0] == {"jobs": {}}
    sv._local_status("u", now=1005.0)                 # 15초 안이면 다시 묻지 않는다
    sv._local_status("u", now=1016.0)
    assert len(calls) == 2


def test_config_has_logbook_local_and_portal(tmp_path):
    _, lb = cfgmod.load(tmp_path / "없음.json")
    assert lb.local_url.endswith(":9095/api/system/local-status")
    assert lb.portal_url.endswith(":80/healthz")
    assert lb.portal_dir == lb.log_dir / "portal"


def test_verdict_all_good():
    wb = _snap("workbench", procs=[{"key": "api", "name": "API", "state": "running"}], status={"db_reachable": True})
    lb = _snap(local={"storage": {"reachable": True}, "worker": {"alive": True}, "jobs": {}})
    ws = web.WebSnapshot(configured=True, ok=True, board={"waiting": 1, "oldest_days": 0}, mail={"state": "ok"})
    assert verdict.judge([wb, lb], ws) == ([], [])


def test_verdict_finds_problems_and_chores():
    wb = _snap("workbench", procs=[{"key": "api", "name": "API", "state": "running"}],
               status={"db_reachable": False, "code_changed": True}, health_ok=False)
    lb = _snap(procs=[{"key": "api", "name": "API", "state": "running"},
                      {"key": "worker", "name": "Worker", "state": "running"},
                      {"key": "portal", "name": "Portal", "state": "restarting"}],
               local={"storage": {"reachable": False}, "worker": {"alive": False},
                      "jobs": {"extract_file": {"queued": 1, "running": 0, "failed": 3}}})
    ws = web.WebSnapshot(configured=True, ok=False, board={"waiting": 2, "oldest_days": 3}, mail={"state": "auth"})
    bad, warn = verdict.judge([wb, lb], ws)
    assert "WorkBench API 응답 없음" in bad and "WorkBench DB 연결 끊김" in bad
    assert "LogBook Portal 다시 띄우는 중" in bad
    assert "LogBook 공유 폴더 끊김" in bad and "LogBook Worker 신호 없음" in bad
    assert "게시판 메일 로그인 거부" in bad
    assert "웹페이지 80번 응답 없음" not in bad          # Portal 이 다시 뜨는 중이면 그 줄 하나로 충분
    assert "LogBook 실패한 작업 3건" in warn
    assert "게시판 답변 기다림 2건(3일째)" in warn
    assert "WorkBench 관리 프로그램 다시 띄우기 필요" in warn


def test_verdict_web_down_while_portal_running():
    lb = _snap()
    bad, _ = verdict.judge([lb], web.WebSnapshot(configured=True, ok=False))
    assert bad == ["웹페이지 80번 응답 없음"]


def test_job_totals_and_storage_fallback():
    waiting, failed, parts = verdict.job_totals({"jobs": {"convert_model": {"queued": 2, "running": 1, "failed": 0},
                                                          "extract_file": {"queued": 5, "running": 0, "failed": 1}}})
    assert (waiting, failed) == (8, 1)
    assert parts == [("본문 추출", 5), ("모델 변환", 3)]
    s = _snap(health_data={"storage": {"reachable": False}})      # 로컬 상태가 없으면 상태 확인 응답으로
    assert verdict.storage_reachable(s) is False


def test_read_stats(tmp_path):
    f = tmp_path / "stats.json"
    f.write_text(json.dumps({"days": {
        "2026-12-03": {"visitors": 4, "legacy": 1, "go": {"board": 2}},
        "2026-12-06": {"visitors": 7, "go": {"lab": 3}},
        "2026-12-07": {"visitors": 8, "page": 31, "go": {"board": 6, "logbook": 3, "lab": 4, "docs": 1}},
    }}), encoding="utf-8")
    s = web.read_stats(f, today=TODAY)
    assert (s["visitors"], s["page"]) == (8, 31)
    assert s["avg7"] == round((4 + 0 + 0 + 7) / 4, 1)      # 첫 기록(12-03) 전의 날은 평균에 넣지 않는다
    assert [n for _, n in s["top"]] == [6, 4, 3] and s["top_scope"] == "오늘"
    assert s["legacy7"] == 1 and s["legacy_last"] == "2026-12-03"
    assert web.read_stats(tmp_path / "없음.json") is None


def test_read_board_counts_waiting(tmp_path):
    db = tmp_path / "board.sqlite3"
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE requests (id INTEGER PRIMARY KEY, created_at TEXT, status TEXT, answer TEXT DEFAULT '', deleted_at TEXT);
        CREATE TABLE replies (id INTEGER PRIMARY KEY, request_id INTEGER, created_at TEXT, is_dev INTEGER, kind TEXT, deleted_at TEXT);
        INSERT INTO requests VALUES (1, '2026-12-04 10:00', '접수', '', NULL);
        INSERT INTO requests VALUES (2, '2026-12-05 10:00', '진행 중', '', NULL);
        INSERT INTO replies VALUES (1, 2, '2026-12-05 11:00', 1, 'reply', NULL);
        INSERT INTO requests VALUES (3, '2026-12-07 09:00', '접수', '', NULL);
        INSERT INTO requests VALUES (4, '2026-12-01 09:00', '완료', '', '2026-12-02');
    """)
    con.commit()
    con.close()
    b = web.read_board(db, today=TODAY)
    assert b["waiting"] == 2                       # 2번은 개발자가 마지막으로 답함, 4번은 지운 글
    assert (b["oldest"], b["oldest_days"]) == ("2026-12-04", 3)
    assert b["new_today"] == 1 and b["open"] == 3
    assert web.read_board(tmp_path / "없음.sqlite3") is None


def test_read_mail_states(tmp_path):
    f = tmp_path / "mail-status.json"
    assert web.read_mail(f)["state"] == "none"
    f.write_text(json.dumps({"last_ok": "2026-12-07T09:00:00", "last_fail": {}, "last_check": {}}), encoding="utf-8")
    assert web.read_mail(f)["state"] == "ok"
    f.write_text(json.dumps({"last_ok": "2026-12-07T09:00:00", "last_fail": {"at": "2026-12-07T10:00:00", "kind": "auth"},
                             "missed": 2}), encoding="utf-8")
    m = web.read_mail(f)
    assert m["state"] == "auth" and m["missed"] == 2
    f.write_text(json.dumps({"last_ok": "", "last_fail": {"at": "2026-12-07T08:00:00", "kind": "send"},
                             "last_check": {"at": "2026-12-07T09:00:00", "ok": True}}), encoding="utf-8")
    assert web.read_mail(f)["state"] == "ok"        # 실패 뒤 점검이 성공했으면 정상


def test_line_level():
    assert history.line_level("14:58:02 [error] 보고서 색인 주기 실패") == "error"
    assert history.line_level("Traceback (most recent call last):") == "error"
    assert history.line_level("WARNING: slow") == "warning"
    assert history.line_level("14:56:16 [success] API 시작됨") == ""


def test_error_counter_reads_only_new_part(tmp_path):
    f = tmp_path / "20261207.log"
    f.write_text("[error] a\n[info] b\n[warning] c\n[error] 반 줄", encoding="utf-8")
    c = history.ErrorCounter()
    assert c.count(f) == (1, 1)                    # 끝의 반 줄은 아직 세지 않는다
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(" 끝\n[info] d\n")
    assert c.count(f) == (2, 1)
    f.write_text("[info] 새 파일\n", encoding="utf-8")      # 줄어들면 처음부터
    assert c.count(f) == (0, 0)
    assert c.count(None) == (0, 0)


def test_samples_roundtrip_prune_and_availability(tmp_path):
    s = history.Samples(tmp_path / "samples")
    now = time.time()
    assert s.due(now)
    s.append({"logbook": {"ok": True, "ms": 40}}, now)
    s.append({"logbook": {"ok": False, "ms": None}}, now + 60)
    assert not s.due(now + 70)
    rows = s.load(datetime.fromtimestamp(now).date())
    assert len(rows) == 2
    assert history.availability(rows, "logbook") == (50.0, 1)
    assert history.availability(rows, "workbench") == (None, 0)
    old = tmp_path / "samples" / "20250101.jsonl"
    old.write_text("{}", encoding="utf-8")
    (tmp_path / "20250101.log").write_text("x", encoding="utf-8")
    history.prune(tmp_path, today=TODAY)
    assert not old.exists() and not (tmp_path / "20250101.log").exists()
    assert s.path(datetime.fromtimestamp(now).date()).exists()


def test_console_log_writes_log_and_event(tmp_path):
    log = history.ConsoleLog(tmp_path)
    log.write("WorkBench 에 요청: update")
    log.write("요청을 놓지 못함", bad=True)
    events = sv.read_events(tmp_path, name="events.jsonl")
    assert [sv.event_label(e) for e in events] == ["WorkBench 에 요청: update", "요청을 놓지 못함"]
    assert [sv.event_level(e) for e in events] == ["", "bad"]
    text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    assert "[error] 요청을 놓지 못함" in text
