"""Hi-TESS 사용자 게시판 저장소(2026-11-30). 안내 프로그램(app/portal)이 쓴다.

WorkBench 의 User Requests 를 없앨 예정이라(사용자 결정) 요청은 여기에 둔다. 파일 하나(SQLite)라 DB 서버가 필요 없다.
- 위치: backend/logs/portal/board.sqlite3(git 밖). ⚠ LogBook 의 MySQL 백업에 들어가지 않는다 — 145 에서 따로 복사해 둔다.
- 지우기는 표시만 한다(deleted_at). 되돌릴 일이 생기면 그 칸을 비우면 된다.
- 쓰기는 한 번에 하나(잠금). 안내 프로그램은 한 프로세스다.
- 답변은 대화(replies)로 쌓는다: 개발자 답변, 작성자 덧붙임, 상태 변경 기록(kind='status'). 예전 한 칸 답변(requests.answer)은 읽을 때 첫 답변으로 보인다.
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
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    created_at TEXT NOT NULL,
    author_id TEXT NOT NULL,
    author_name TEXT NOT NULL DEFAULT '',
    is_dev INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL DEFAULT 'reply',
    content TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS replies_request ON replies(request_id, id);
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

    def list(self, *, status: str = "", author_id: str = "", q: str = "", limit: int = 200) -> list[dict]:
        """목록(새 글이 위). 답변 수, 마지막 답변 시각, 마지막 답변이 개발자 것인지를 함께 준다."""
        where, args = ["r.deleted_at IS NULL"], []
        if status in STATUSES:
            where.append("r.status = ?")
            args.append(status)
        if author_id:
            where.append("r.author_id = ?")
            args.append(author_id)
        if q.strip():
            like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(r.title LIKE ? ESCAPE '\\' OR r.content LIKE ? ESCAPE '\\')")
            args += [like, like]
        sql = ("SELECT r.id, r.created_at, r.author_id, r.author_name, r.author_department, r.target, r.title, r.status, "
               "(SELECT COUNT(*) FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply') + (r.answer != '') AS reply_count, "
               "COALESCE((SELECT MAX(p.created_at) FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply'), r.answered_at) AS last_reply_at, "
               "COALESCE((SELECT p.is_dev FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply' ORDER BY p.id DESC LIMIT 1), r.answer != '') AS last_dev "
               f"FROM requests r WHERE {' AND '.join(where)} ORDER BY r.id DESC LIMIT ?")
        with self._lock, self._open() as con:
            rows = con.execute(sql, (*args, limit)).fetchall()
        return [dict(r) for r in rows]

    def counts(self, *, author_id: str = "") -> dict:
        """상태별 글 수(지운 것 빼고). 'all' 은 전체."""
        sql, args = "SELECT status, COUNT(*) FROM requests WHERE deleted_at IS NULL", []
        if author_id:
            sql += " AND author_id = ?"
            args.append(author_id)
        with self._lock, self._open() as con:
            rows = con.execute(sql + " GROUP BY status", args).fetchall()
        out = {s: 0 for s in STATUSES}
        for status, n in rows:
            out[status] = out.get(status, 0) + n
        out["all"] = sum(n for _, n in rows)
        return out

    def replies(self, request_id: int) -> list[dict]:
        """대화(오래된 것이 위). 예전 한 칸 답변이 있으면 맨 앞에 개발자 답변으로 끼운다."""
        with self._lock, self._open() as con:
            head = con.execute("SELECT answer, answered_at, answered_by FROM requests WHERE id = ?", (request_id,)).fetchone()
            rows = [dict(r) for r in con.execute("SELECT id, created_at, author_id, author_name, is_dev, kind, content FROM replies "
                                                 "WHERE request_id = ? ORDER BY id", (request_id,)).fetchall()]
        if head and head["answer"]:
            rows.insert(0, {"id": 0, "created_at": head["answered_at"] or "", "author_id": head["answered_by"], "author_name": "",
                            "is_dev": 1, "kind": "reply", "content": head["answer"]})
        return rows

    def reply(self, request_id: int, *, author_id: str, author_name: str, is_dev: bool, content: str, status: str = "") -> bool:
        """답변이나 덧붙임을 남긴다. 개발자는 상태도 함께 바꿀 수 있다(바뀌면 대화에 기록). 지워진 글이면 False."""
        content = (content or "").strip().replace("\r\n", "\n")
        if len(content) > ANSWER_MAX:
            raise ValueError("content_too_long")
        if status and (not is_dev or status not in STATUSES):
            raise ValueError("status")
        with self._lock, self._open() as con:
            row = con.execute("SELECT status FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone()
            if row is None:
                return False
            change = bool(status) and status != row["status"]
            if not content and not change:
                raise ValueError("content_empty")
            now = _now()
            if content:
                con.execute("INSERT INTO replies (request_id, created_at, author_id, author_name, is_dev, kind, content) "
                            "VALUES (?, ?, ?, ?, ?, 'reply', ?)", (request_id, now, author_id, author_name[:50], int(is_dev), content))
            if change:
                con.execute("UPDATE requests SET status = ? WHERE id = ?", (status, request_id))
                con.execute("INSERT INTO replies (request_id, created_at, author_id, author_name, is_dev, kind, content) "
                            "VALUES (?, ?, ?, ?, 1, 'status', ?)", (request_id, now, author_id, author_name[:50], status))
            return True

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
