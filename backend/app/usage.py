"""84 — 사용 집계(Hi-TESS 통합 통계의 LogBook 칸).

- 하루 한 사람 한 종류가 한 줄(usage_daily). 무엇을 찾았는지, 어느 자료인지는 남기지 않는다(횟수만).
- 요청의 DB 세션과 따로 짧은 연결로 쓴다: 요청 쪽 트랜잭션을 대신 커밋하지 않고, 실패해도 요청은 그대로 간다.
- 'visit'(그날 들어온 사람)는 같은 날 같은 사람이면 프로세스 안에서 한 번만 쓴다(매 요청 쓰기를 막는다).
"""
from __future__ import annotations

import logging
import threading
from datetime import date

from sqlalchemy import text

from . import database

log = logging.getLogger("logbook.usage")

# 종류 → 화면 이름. 순서대로 보인다
KINDS = {
    "visit": "들어온 사람",
    "search": "검색",
    "entry_open": "자료 열기",
    "download": "파일 받기",
    "preview": "파일 미리보기",
}

_lock = threading.Lock()
_seen: set[tuple[str, str]] = set()     # (날짜, 사번) — 'visit' 을 이미 쓴 것
_seen_day = ""


def reset() -> None:
    """시험용 — 'visit' 중복 막기 기억을 비운다."""
    global _seen_day
    with _lock:
        _seen.clear()
        _seen_day = ""


def bump(employee_id: str | None, kind: str, n: int = 1, today: date | None = None) -> None:
    if not employee_id or kind not in KINDS:
        return
    day = today or date.today()
    try:
        with database.engine.begin() as conn:
            conn.execute(text("INSERT INTO usage_daily (day, employee_id, kind, n) VALUES (:d, :e, :k, :n) "
                              "ON DUPLICATE KEY UPDATE n = n + :n"),
                         {"d": day, "e": employee_id.upper(), "k": kind, "n": n})
    except Exception:  # noqa: BLE001 — 통계 때문에 요청이 실패하면 안 된다
        log.warning("사용 집계를 쓰지 못했습니다: %s %s", kind, employee_id, exc_info=True)


def visit(employee_id: str | None, today: date | None = None) -> None:
    """그날 처음 보는 사람만 한 번 쓴다."""
    global _seen_day
    if not employee_id:
        return
    day = today or date.today()
    key = (day.isoformat(), employee_id.upper())
    with _lock:
        if _seen_day != key[0]:
            _seen.clear()
            _seen_day = key[0]
        if key in _seen:
            return
        _seen.add(key)
    bump(employee_id, "visit", today=day)
