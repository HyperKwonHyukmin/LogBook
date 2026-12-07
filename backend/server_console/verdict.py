"""콘솔 맨 위 한 줄 판정(문제 / 살펴볼 것). 화면과 떨어져 있어 시험할 수 있다.

문제(빨강) = 지금 사용자가 못 쓰거나 곧 못 쓰게 되는 것. 살펴볼 것(노랑) = 서비스는 되지만 사람이 할 일이 있는 것.
"""
from . import servers as sv

STATE_WORDS = {sv.STALE: "관리 프로그램 응답 없음", sv.LEGACY: "옛 방식(창 모드)", sv.ORPHAN: "관리 프로그램 없음",
               sv.DOWN: "꺼짐", sv.UNKNOWN: "관리 프로그램 확인 불가", sv.NOT_CONFIGURED: "설정 필요"}
PROC_WORDS = {"down": "꺼짐", "restarting": "다시 띄우는 중", "starting": "시작 중"}
JOB_NAMES = {"convert_model": "모델 변환", "extract_file": "본문 추출", "process_batch": "올린 묶음 처리",
             "write_meta": "자료 정보 쓰기", "revision_diff": "판 비교", "solve_check": "해석 검증"}
WAIT_LONG_DAYS = 2


def storage_reachable(snap):
    """LogBook 공유 폴더 연결(로컬 상태가 있으면 그것, 없으면 상태 확인 응답). 모르면 None."""
    for src in ((snap.local or {}).get("storage"), (snap.health_data or {}).get("storage")):
        if isinstance(src, dict) and "reachable" in src:
            return bool(src["reachable"])
    return None


def job_totals(local):
    """(대기와 실행 중 합계, 실패 합계, [(이름, 대기 수)] 많은 순)."""
    jobs = (local or {}).get("jobs") or {}
    waiting, failed, parts = 0, 0, []
    for kind, c in jobs.items():
        n = int(c.get("queued", 0)) + int(c.get("running", 0))
        waiting += n
        failed += int(c.get("failed", 0))
        if n:
            parts.append((JOB_NAMES.get(kind, kind), n))
    parts.sort(key=lambda x: -x[1])
    return waiting, failed, parts


def judge(snaps, web):
    """(문제 목록, 살펴볼 것 목록)."""
    bad, warn = [], []
    for s in snaps:
        st = s.status or {}
        if s.problem:
            warn.append(f"{s.label} 설정 필요")
            continue
        if s.state != sv.OK:
            (warn if s.state == sv.LEGACY else bad).append(f"{s.label} {STATE_WORDS.get(s.state, s.state)}")
            if not s.health_ok and s.state == sv.LEGACY:
                bad.append(f"{s.label} API 응답 없음")
            continue
        if st.get("update", {}).get("running"):
            continue
        if st.get("intentional_stop"):
            warn.append(f"{s.label} 꺼 둠")
            continue
        for p in st.get("processes") or []:
            if p.get("state") in PROC_WORDS:
                bad.append(f"{s.label} {p.get('name')} {PROC_WORDS[p['state']]}")
            elif p.get("key") == "api" and not s.health_ok:
                bad.append(f"{s.label} API 응답 없음")
        if st.get("db_reachable") is False:
            bad.append(f"{s.label} DB 연결 끊김")
        if s.key == "logbook":
            if storage_reachable(s) is False:
                bad.append("LogBook 공유 폴더 끊김")
            local = s.local or {}
            worker_running = any(p.get("key") == "worker" and p.get("state") == "running" for p in st.get("processes") or [])
            if local and worker_running and (local.get("worker") or {}).get("alive") is False:
                bad.append("LogBook Worker 신호 없음")
            _, failed, _ = job_totals(local)
            if failed:
                warn.append(f"LogBook 실패한 작업 {failed}건")
            if (local.get("index") or {}).get("failing"):
                warn.append("보고서 색인 마지막 주기 실패")
        if st.get("code_changed"):
            warn.append(f"{s.label} 관리 프로그램 다시 띄우기 필요")
    if web is not None and web.configured:
        lb = next((s for s in snaps if s.key == "logbook"), None)
        portal_on = lb is not None and any(p.get("key") == "portal" and p.get("state") == "running"
                                           for p in (lb.status or {}).get("processes") or [])
        if portal_on and not web.ok:
            bad.append("웹페이지 80번 응답 없음")
        board = web.board or {}
        if board.get("waiting") and board.get("oldest_days", 0) >= WAIT_LONG_DAYS:
            warn.append(f"게시판 답변 기다림 {board['waiting']}건({board['oldest_days']}일째)")
        mail = (web.mail or {}).get("state")
        if mail == "auth":
            bad.append("게시판 메일 로그인 거부")
        elif mail == "failing":
            warn.append("게시판 메일 알림 실패")
    return bad, warn
