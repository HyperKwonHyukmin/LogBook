"""Hi-TESS 사용자 게시판 저장소(2026-11-30). 안내 프로그램(app/portal)이 쓴다.

WorkBench 의 User Requests 를 없앨 예정이라(사용자 결정) 요청은 여기에 둔다. 파일 하나(SQLite)라 DB 서버가 필요 없다.
- 위치: backend/logs/portal/board.sqlite3(git 밖). ⚠ LogBook 의 MySQL 백업에 들어가지 않는다 — 145 에서 따로 복사해 둔다.
- 지우기는 표시만 한다(deleted_at). 되돌릴 일이 생기면 그 칸을 비우면 된다.
- 쓰기는 한 번에 하나(잠금). 안내 프로그램은 한 프로세스다.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD_FILE = HERE.parents[2] / "backend" / "logs" / "portal" / "board.sqlite3"

TARGETS = ("WorkBench", "LogBook", "Hi-TESS 전체", "기타")
STATUSES = ("접수", "검토 중", "진행 중", "완료", "보류")
TITLE_MAX, CONTENT_MAX, ANSWER_MAX = 120, 5000, 5000

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    author_id TEXT NOT NULL,
    author_name TEXT NOT NULL DEFAULT '',
    author_department TEXT NOT NULL DEFAULT '',
    target TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '접수',
    answer TEXT NOT NULL DEFAULT '',
    answered_at TEXT,
    answered_by TEXT NOT NULL DEFAULT '',
    deleted_at TEXT,
    deleted_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS requests_created ON requests(created_at);
"""


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


class Board:
    def __init__(self, path: Path = BOARD_FILE):
        self.path = path
        self._lock = threading.Lock()
        self._ready = False

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        if not self._ready:
            con.executescript(SCHEMA)
            self._ready = True
        return con

    @contextmanager
    def _open(self):
        """연결 하나를 열고, 끝나면 커밋하고 닫는다(실패면 되돌린다)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = self._connect()
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def list(self, limit: int = 200) -> list[dict]:
        with self._lock, self._open() as con:
            rows = con.execute("SELECT id, created_at, author_id, author_name, author_department, target, title, status, "
                               "answer != '' AS answered FROM requests WHERE deleted_at IS NULL ORDER BY id DESC LIMIT ?",
                               (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get(self, request_id: int) -> dict | None:
        with self._lock, self._open() as con:
            row = con.execute("SELECT * FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone()
        return dict(row) if row else None

    def add(self, *, author_id: str, author_name: str, author_department: str, target: str, title: str, content: str) -> int:
        clean = validate(target=target, title=title, content=content)
        with self._lock, self._open() as con:
            cur = con.execute("INSERT INTO requests (created_at, author_id, author_name, author_department, target, title, content) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (_now(), author_id, author_name[:50], author_department[:100], clean["target"], clean["title"],
                               clean["content"]))
            return int(cur.lastrowid or 0)

    def answer(self, request_id: int, *, status: str, answer: str, by: str) -> bool:
        if status not in STATUSES:
            raise ValueError("status")
        answer = (answer or "").strip()
        if len(answer) > ANSWER_MAX:
            raise ValueError("answer_too_long")
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE requests SET status = ?, answer = ?, answered_at = ?, answered_by = ? "
                              "WHERE id = ? AND deleted_at IS NULL", (status, answer, _now() if answer else None, by, request_id))
            return cur.rowcount == 1

    def delete(self, request_id: int, *, by: str) -> bool:
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE requests SET deleted_at = ?, deleted_by = ? WHERE id = ? AND deleted_at IS NULL",
                              (_now(), by, request_id))
            return cur.rowcount == 1


def validate(*, target: str, title: str, content: str) -> dict:
    """화면에서 받은 값을 다듬는다. 틀리면 ValueError(사유 코드)."""
    target, title, content = (target or "").strip(), " ".join((title or "").split()), (content or "").strip()
    if target not in TARGETS:
        raise ValueError("target")
    if not title:
        raise ValueError("title_empty")
    if len(title) > TITLE_MAX:
        raise ValueError("title_too_long")
    if not content:
        raise ValueError("content_empty")
    if len(content) > CONTENT_MAX:
        raise ValueError("content_too_long")
    return {"target": target, "title": title, "content": content.replace("\r\n", "\n")}
