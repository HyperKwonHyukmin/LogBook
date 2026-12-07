"""Hi-TESS 웹페이지(LogBook 의 Portal, 80번) 상태 모으기.

145 에서 Portal 이 남긴 파일을 직접 읽는다(웹페이지가 죽어도 마지막 숫자가 보이고, Portal 에 요청을 더 보내지 않는다).
- 접속 통계  logs/portal/stats.json      (Portal 이 30초마다 저장 — 최대 30초 늦다)
- 게시판     logs/portal/board.sqlite3   (읽기 전용으로 연다)
- 메일 알림  logs/portal/mail-status.json
화면과 떨어져 있어 시험할 수 있다. 느릴 수 있으니 화면 스레드가 아닌 곳에서 부른다.
"""
import json
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

# Portal 의 입구 이름(app/portal/server.py STATS_DOORS)을 가져다 쓴다. 못 읽으면 열쇠 그대로 보인다
try:
    from app.portal.server import STATS_DOORS as _DOORS
    DOOR_LABELS = {key: label for _, doors in _DOORS for key, label, _ in doors}
except Exception:            # 시험 PC 에 Portal 의존성이 없을 때
    DOOR_LABELS = {}
try:
    from app.portal.board import DONE_STATUS, WAITING_SQL
except Exception:
    DONE_STATUS = "완료"
    WAITING_SQL = ("COALESCE((SELECT p.is_dev FROM replies p WHERE p.request_id = r.id AND p.deleted_at IS NULL "
                   "ORDER BY p.id DESC LIMIT 1), r.answer != '') = 0")

WAIT_LONG_DAYS = 2           # 답변을 이만큼 넘게 기다린 글이 있으면 '살펴볼 것'


@dataclass
class WebSnapshot:
    configured: bool = False
    ok: bool = False             # 80번이 응답함
    ms: int | None = None
    stats: dict | None = None
    board: dict | None = None
    mail: dict | None = None


def door_label(key):
    return DOOR_LABELS.get(key, key)


def read_stats(path, today=None):
    """오늘 들어온 PC 수와 열람 수, 지난 7일 평균, 많이 간 입구, 예전 주소 접속. 파일이 없으면 None."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        saved = path.stat().st_mtime
    except (OSError, ValueError):
        return None
    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, dict):
        return None
    today = today or date.today()
    key = today.isoformat()
    row = days.get(key) or {}
    first = min(days) if days else key
    last7 = [(today - timedelta(days=i)).isoformat() for i in range(1, 8)]
    counted = [d for d in last7 if d >= first]
    avg7 = round(sum(int((days.get(d) or {}).get("visitors", 0)) for d in counted) / len(counted), 1) if counted else None

    def doors(rows):
        total = {}
        for r in rows:
            for k, v in ((r or {}).get("go") or {}).items():
                if isinstance(v, (int, float)):
                    total[k] = total.get(k, 0) + int(v)
        return sorted(((door_label(k), n) for k, n in total.items() if n > 0), key=lambda x: -x[1])

    top_today = doors([row])
    week_rows = [days.get(d) for d in [key] + last7[:6]]
    legacy_days = sorted(d for d, r in days.items() if int((r or {}).get("legacy", 0)) > 0)
    return {
        "visitors": int(row.get("visitors", 0)), "page": int(row.get("page", 0)), "avg7": avg7,
        "top": top_today[:3] if top_today else doors(week_rows)[:3], "top_scope": "오늘" if top_today else "지난 7일",
        "legacy7": sum(int((r or {}).get("legacy", 0)) for r in week_rows),
        "legacy_last": legacy_days[-1] if legacy_days else "", "saved_at": saved, "first": first,
    }


def read_board(path, today=None):
    """답변을 기다리는 글 수와 가장 오래 기다린 날, 오늘 새 글, 끝나지 않은 글. 파일이 없으면 None."""
    path = Path(path)
    if not path.exists():
        return None
    today = today or date.today()
    try:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return None
    try:
        rows = con.execute(
            "SELECT r.created_at, COALESCE((SELECT MAX(p.created_at) FROM replies p WHERE p.request_id = r.id "
            "AND p.kind = 'reply' AND p.deleted_at IS NULL), '') FROM requests r "
            f"WHERE r.deleted_at IS NULL AND {WAITING_SQL}").fetchall()
        new_today = con.execute("SELECT COUNT(*) FROM requests WHERE deleted_at IS NULL AND created_at LIKE ?",
                                (today.isoformat() + "%",)).fetchone()[0]
        open_n = con.execute("SELECT COUNT(*) FROM requests WHERE deleted_at IS NULL AND status NOT IN (?, '보류')",
                             (DONE_STATUS,)).fetchone()[0]
    except sqlite3.Error:
        return None
    finally:
        con.close()
    since = sorted(max(str(a or ""), str(b or ""))[:10] for a, b in rows)
    oldest = since[0] if since else ""
    days = (today - date.fromisoformat(oldest)).days if oldest else 0
    return {"waiting": len(rows), "oldest": oldest, "oldest_days": days, "new_today": int(new_today), "open": int(open_n)}


def read_mail(path):
    """메일 알림 상태. ok | failing | auth(로그인 거부: Portal 재시작 전까지 보내지 않음) | none(기록 없음)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "none"}
    if not isinstance(data, dict):
        return {"state": "none"}
    check_raw, fail_raw = data.get("last_check"), data.get("last_fail")
    check: dict = check_raw if isinstance(check_raw, dict) else {}
    fail: dict = fail_raw if isinstance(fail_raw, dict) else {}
    good = max(str(data.get("last_ok") or ""), str(check.get("at") or "") if check.get("ok") else "")
    fail_at = str(fail.get("at") or "")
    if fail_at and fail_at > good:
        state = "auth" if fail.get("kind") == "auth" else "failing"
    else:
        state = "ok" if good else "none"
    return {"state": state, "good_at": good, "fail_at": fail_at, "missed": int(data.get("missed") or 0)}


def snapshot(cfg, probe):
    """WebSnapshot. probe(url) → (응답함, 밀리초, JSON)."""
    if not cfg.portal_url or not cfg.portal_dir:
        return WebSnapshot()
    ok, ms, _ = probe(cfg.portal_url)
    d = Path(cfg.portal_dir)
    return WebSnapshot(configured=True, ok=ok, ms=ms, stats=read_stats(d / "stats.json"),
                       board=read_board(d / "board.sqlite3"), mail=read_mail(d / "mail-status.json"))


def age_text(epoch, now=None):
    """'12초 전', '3분 전'. 숫자가 아니면 빈 글."""
    if not isinstance(epoch, (int, float)):
        return ""
    sec = max(0, int((now or time.time()) - epoch))
    if sec < 60:
        return f"{sec}초 전"
    if sec < 3600:
        return f"{sec // 60}분 전"
    return f"{sec // 3600}시간 전"
