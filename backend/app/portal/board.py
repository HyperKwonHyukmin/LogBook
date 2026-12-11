"""Hi-TESS 사용자 게시판 저장소(2026-11-30). 안내 프로그램(app/portal)이 쓴다.

WorkBench 의 User Requests 를 없앨 예정이라(사용자 결정) 요청은 여기에 둔다. 파일 하나(SQLite)라 DB 서버가 필요 없다.
- 위치: backend/logs/portal/board.sqlite3(git 밖). ⚠ LogBook 의 MySQL 백업에 들어가지 않는다 — 145 에서 따로 복사해 둔다.
- 지우기는 표시만 한다(deleted_at). 되돌릴 일이 생기면 그 칸을 비우면 된다.
- 쓰기는 한 번에 하나(잠금). 안내 프로그램은 한 프로세스다.
- 답변은 대화(replies)로 쌓는다: 개발자 답변, 작성자 덧붙임, 상태 변경 기록(kind='status'). 예전 한 칸 답변(requests.answer)은 읽을 때 첫 답변으로 보인다.
- 답변 하나 지우기(2026-12-03): replies.deleted_at 표시만. 지운 답변과 그 그림은 대화, 목록 숫자, 그림 주소에서 모두 빠진다. 상태 변경 기록은 지우지 않는다.
- 고치기(2026-12-03): 글은 쓴 사람만, 답변과 덧붙임은 남긴 사람만 고친다(edited_at 에 고친 때). 관리자도 남의 글은 고치지 않는다.
- 같은 문제(2026-12-03): votes 표에 (글, 사번) 하나씩. 쓴 사람은 자기 글에 누르지 않는다. 다시 누르면 취소.
- 답변 기다림(2026-12-03): 마지막 대화(답변, 덧붙임, 상태 변경)가 Hi-TESS 것이 아닌 글. 답 없는 새 글도 들어간다.
- 업데이트 안내 연결(2026-12-04, 계획 78): note_links 표에 (글, 출처 wb|lb, 안내 id) 하나씩. 안내 파일(notes.json, WorkBench updates.json)은
  고치지 않는다. 풀기는 표시만(removed_at), 다시 연결하면 비운다. 연결은 대화(replies)에 넣지 않아 답변 기다림 판정이 그대로다.
- 그림(2026-12-03): 글과 답변에 화면 캡처를 붙인다. 파일은 board.sqlite3 옆 board-files/<글 번호>/ 에, 목록은 files 표.
  PNG, JPEG, GIF, WEBP 만 받고 종류는 파일 앞 바이트로 정한다(브라우저가 보낸 이름과 종류는 믿지 않는다, SVG 는 스크립트가 들어갈 수 있어 받지 않음).
  ⚠ 이 폴더도 MySQL 백업에 들어가지 않는다 — board.sqlite3 와 같이 복사해 둔다.
- 답변 참조(2026-12-09): 관리자 답변 칸에서 고른 Hi-TESS 회원이 작성자 메일의 참조로 함께 받는다. replies.cc 에
  [{employee_id, name, department}] 또는 회원이 아닌 사람은 [{email}](직접 적은 주소) JSON. NULL 은 '참조 칸 없이 남긴 줄'(옆 칸 상태 바꾸기, 예전 줄), '[]' 는 참조를 비우고 보낸 답변.
  다음 답변 칸은 마지막으로 참조 칸을 거친 줄의 값으로 미리 채운다(last_cc).
- 답변 초안(2026-12-09, 계획 85): drafts 표에 글 하나당 초안 하나(다시 넣으면 덮어씀). Claude Code 명령이 포털 API 로 넣고,
  관리자 답변 칸에만 채워진다. 관리자가 답변을 등록하거나 [초안 버리기]를 누르면 지운다. 메일은 보내지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD_FILE = HERE.parents[2] / "backend" / "logs" / "portal" / "board.sqlite3"

TARGETS = ("WorkBench", "LogBook", "Hi-TESS 전체", "기타")

# 글 속 주소를 링크로(2026-12-09 사용자 요청). http(s) 로 시작하는 주소만, 주소에 쓰는 ASCII 글자까지(뒤에 붙은 한글 조사는 빠진다).
URL_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#@!$&*+,;=%()\[\]]+")
_URL_TAIL = ".,;:!?"


def link_html(text: str, style: str = "") -> str:
    """글자를 HTML 로 이스케이프하면서 http(s) 주소만 새 탭 링크로 바꾼다. 줄바꿈은 그대로 둔다(부르는 쪽이 정한다).
    문장 끝 마침표, 쉼표와 짝 없는 닫는 괄호는 주소에서 뺀다. style = 메일처럼 CSS 가 없는 곳의 인라인 스타일."""
    import html as _html

    esc = lambda s: _html.escape(s, quote=True)  # noqa: E731
    out, pos = [], 0
    for m in URL_RE.finditer(text or ""):
        url = m.group(0)
        while url and (url[-1] in _URL_TAIL or (url[-1] in ")]" and url.count(url[-1]) > url.count("(" if url[-1] == ")" else "["))):
            url = url[:-1]
        if len(url) <= len(url.split("://", 1)[0]) + 3:      # 'http://' 만 있으면 링크가 아니다
            continue
        out.append(esc(text[pos:m.start()]))
        attr = f' style="{esc(style)}"' if style else ""
        out.append(f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer"{attr}>{esc(url)}</a>')
        pos = m.start() + len(url)
    out.append(esc((text or "")[pos:]))
    return "".join(out)
STATUSES = ("접수", "검토 중", "진행 중", "완료", "보류")
DONE_STATUS = "완료"   # 목록에서 끝난 글로 흐리게 보이는 상태(관리자만 바꾼다)
# 개발자(관리자) 답변과 상태 변경은 화면과 알림 메일에서 이 이름 하나로 보인다(2026-12-03 사용자 결정: 문의 창구를 개인이 아니라 Hi-TESS 로).
# 저장은 그대로(replies.author_id, author_name) 두고 보일 때만 바꾼다. 누가 답했는지는 DB 에 남는다.
ANSWER_NAME = "Hi-TESS"
TITLE_MAX, CONTENT_MAX, ANSWER_MAX = 120, 5000, 5000
# 업데이트 안내 출처(계획 78): 화면 이름과 메인 페이지(80번)에서 여는 길. WorkBench 는 짧은 주소, LogBook 은 /logbook 넘기기가 뒤 경로를 붙인다
NOTE_SOURCES = {"wb": "WorkBench", "lb": "LogBook"}
NOTE_PATHS = {"wb": "/wbupdates/", "lb": "/lbupdates/"}   # lb = 로그인 없는 공개 페이지(2026-12-07, lb_updates.py)
IMAGE_MAX = 10 * 1024 * 1024        # 그림 한 장
DOC_MAX = 20 * 1024 * 1024          # PDF, CSV 한 파일(2026-12-11, 보고서 PDF 는 그림보다 크다)
IMAGES_PER_POST = 6                 # 한 번에 붙이는 파일 수(그림, PDF, CSV 합쳐서)
DOC_EXTS = ("pdf", "csv")           # 그림 말고 받는 종류(2026-12-11 사용자 요청: 보고서 PDF, 입력 CSV)
CC_MAX = 30                         # 답변 하나의 참조 인원. 처음 5명이었다가 사용자 요청으로 풀었다(2026-12-09, 잘못 붙여 넣는 사고만 막는 상한)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")   # 회원이 아닌 참조자의 메일 주소
# 답변 기다림: 마지막 대화가 Hi-TESS(개발자) 것이 아니다(대화가 없으면 예전 한 칸 답변으로 본다). r = requests 별칭
WAITING_SQL = ("COALESCE((SELECT p.is_dev FROM replies p WHERE p.request_id = r.id AND p.deleted_at IS NULL "
               "ORDER BY p.id DESC LIMIT 1), r.answer != '') = 0")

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
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    reply_id INTEGER,
    created_at TEXT NOT NULL,
    author_id TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    mime TEXT NOT NULL,
    size INTEGER NOT NULL,
    stored TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS files_request ON files(request_id, id);
CREATE TABLE IF NOT EXISTS note_links (
    request_id INTEGER NOT NULL REFERENCES requests(id),
    source TEXT NOT NULL,
    note_id TEXT NOT NULL,
    title TEXT NOT NULL,
    date TEXT NOT NULL DEFAULT '',
    linked_by TEXT NOT NULL,
    linked_at TEXT NOT NULL,
    removed_at TEXT,
    PRIMARY KEY (request_id, source, note_id)
);
CREATE TABLE IF NOT EXISTS drafts (
    request_id INTEGER PRIMARY KEY REFERENCES requests(id),
    content TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'claude',
    saved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS votes (
    request_id INTEGER NOT NULL REFERENCES requests(id),
    employee_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (request_id, employee_id)
);
"""

SIGNATURES = ((b"\x89PNG\r\n\x1a\n", "image/png", "png"), (b"\xff\xd8\xff", "image/jpeg", "jpg"),
              (b"GIF87a", "image/gif", "gif"), (b"GIF89a", "image/gif", "gif"))


def sniff(data: bytes) -> tuple[str, str] | None:
    """파일 앞 바이트로 그림 종류(mime, 확장자)를 정한다. 그림이 아니면 None."""
    for head, mime, ext in SIGNATURES:
        if data.startswith(head):
            return mime, ext
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def _is_text(data: bytes) -> bool:
    """CSV 가 글자 파일인지. NUL 이 없고 UTF-8(BOM 포함)이나 CP949 로 읽혀야 한다. DRM 으로 감싼 파일은 여기서 걸린다."""
    if b"\x00" in data:
        return False
    for enc in ("utf-8-sig", "cp949"):
        try:
            data.decode(enc)
            return True
        except UnicodeDecodeError:
            pass
    return False


def sniff_doc(name: str, data: bytes) -> tuple[str, str] | None:
    """PDF, CSV 를 확장자와 앞 바이트로 확인한다(2026-12-11). 확장자가 아니면 None, 확장자는 맞는데 내용이 틀리면 ValueError(doc_locked, DRM 으로 잠긴 파일).
    PDF 는 %PDF 머리가 있고 Microsoft IRM 묶음이 아니어야 한다(전역 규칙: 2026-12-04 부터 C: 의 PDF 가 IRM 표지 파일로 바뀜, events.check_file 과 같은 기준)."""
    ext = os.path.splitext(str(name or ""))[1].lower().lstrip(".")
    if ext == "pdf":
        head = data[:4096]
        if head.startswith(b"%PDF") and b"MicrosoftIRMServices" not in head:
            return "application/pdf", "pdf"
        raise ValueError("doc_locked")
    if ext == "csv":
        if _is_text(data):
            return "text/csv", "csv"
        raise ValueError("doc_locked")
    return None


def is_image(mime: str) -> bool:
    return str(mime or "").startswith("image/")


def check_images(images) -> list[tuple[str, bytes, str, str]]:
    """[(이름, 바이트)] → [(이름, 바이트, mime, 확장자)]. 그림은 앞 바이트로, PDF 와 CSV 는 확장자와 내용으로(2026-12-11).
    틀리면 ValueError(image_count, image_too_big, doc_too_big, image_type, doc_locked)."""
    images = [(n, d) for n, d in (images or []) if d]
    if len(images) > IMAGES_PER_POST:
        raise ValueError("image_count")
    out = []
    for name, data in images:
        kind = sniff(data)
        if kind is not None:
            if len(data) > IMAGE_MAX:
                raise ValueError("image_too_big")
        else:
            doc = sniff_doc(name, data)
            if doc is None:
                raise ValueError("image_type")
            if len(data) > DOC_MAX:
                raise ValueError("doc_too_big")
            kind = doc
        out.append((_clean_name(name, kind[1]), data, *kind))
    return out


def _clean_name(name, ext: str, limit: int = 120) -> str:
    """저장할 파일 이름. 본이름만 줄이고 확인한 종류의 확장자로 끝나게 한다(Codex 검토 2026-12-11: 앞 120자만 자르면
    'x…x.cmd.csv' 가 '.cmd' 로 받아졌다). 이름이 비면 '그림.png', '파일.pdf' 처럼."""
    base = os.path.basename(str(name or "")).strip()
    stem, got = os.path.splitext(base)
    if got.lower().lstrip(".") != ext:          # 확장자가 다르거나 없으면 이름 전체를 본이름으로
        stem = base
    stem = stem.strip()[: max(1, limit - len(ext) - 1)] or ("그림" if ext in ("png", "jpg", "gif", "webp") else "파일")
    return f"{stem}.{ext}"


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def _dump_cc(cc: list[dict] | None) -> str | None:
    """참조 목록 → 저장 글자(None 은 그대로 None). 회원은 사번, 이름, 부서, 회원이 아니면 메일 주소만 남긴다."""
    if cc is None:
        return None
    keep = []
    for p in cc[:CC_MAX]:
        if p.get("employee_id"):
            keep.append({"employee_id": str(p["employee_id"])[:30], "name": str(p.get("name") or "")[:50],
                         "department": str(p.get("department") or "")[:100]})
        elif p.get("email"):                 # 회원이 아닌 사람은 메일 주소만(2026-12-09)
            keep.append({"email": str(p["email"])[:254]})
    return json.dumps(keep, ensure_ascii=False)


def _load_cc(text) -> list[dict] | None:
    if text is None:
        return None
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return []
    return [p for p in value if isinstance(p, dict)] if isinstance(value, list) else []


class Board:
    def __init__(self, path: Path = BOARD_FILE):
        self.path = path
        self.files_dir = path.parent / "board-files"
        self._lock = threading.Lock()
        self._ready = False

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        if not self._ready:
            con.executescript(SCHEMA)
            # 옛 DB 에 나중에 생긴 칸을 더한다(답변 하나 지우기, 고치기 2026-12-03)
            for table, cols in (("replies", ("deleted_at TEXT", "deleted_by TEXT NOT NULL DEFAULT ''", "edited_at TEXT", "cc TEXT")),
                                ("requests", ("edited_at TEXT", "registered_by TEXT NOT NULL DEFAULT ''", "registered_name TEXT NOT NULL DEFAULT ''"))):
                have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
                for col in cols:
                    if col.split()[0] not in have:
                        con.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
            con.commit()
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

    @staticmethod
    def _filters(author_id: str = "", q: str = "") -> tuple[list[str], list]:
        """목록과 숫자가 같이 쓰는 거르기(지운 글 빼기, 내 요청, 찾기)."""
        where, args = ["r.deleted_at IS NULL"], []
        if author_id:
            where.append("r.author_id = ?")
            args.append(author_id)
        if q.strip():
            like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(r.title LIKE ? ESCAPE '\\' OR r.content LIKE ? ESCAPE '\\')")
            args += [like, like]
        return where, args

    def list(self, *, status: str = "", author_id: str = "", q: str = "", waiting: bool = False, limit: int = 200) -> list[dict]:
        """목록(새 글이 위). 답변 수, 마지막 답변 시각, 마지막 답변이 개발자 것인지, 같은 문제 수를 함께 준다."""
        where, args = self._filters(author_id, q)
        if status in STATUSES:
            where.append("r.status = ?")
            args.append(status)
        if waiting:
            where.append(f"{WAITING_SQL}")
        sql = ("SELECT r.id, r.created_at, r.author_id, r.author_name, r.author_department, r.target, r.title, r.status, "
               "(SELECT COUNT(*) FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply' AND p.deleted_at IS NULL) + (r.answer != '') AS reply_count, "
               "COALESCE((SELECT MAX(p.created_at) FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply' AND p.deleted_at IS NULL), "
               "r.answered_at) AS last_reply_at, "
               "COALESCE((SELECT p.is_dev FROM replies p WHERE p.request_id = r.id AND p.kind = 'reply' AND p.deleted_at IS NULL "
               "ORDER BY p.id DESC LIMIT 1), r.answer != '') AS last_dev, "
               "(SELECT COUNT(*) FROM votes v WHERE v.request_id = r.id) AS votes, "
               "(SELECT COUNT(*) FROM note_links n WHERE n.request_id = r.id AND n.removed_at IS NULL) AS notes, "
               "EXISTS(SELECT 1 FROM drafts d WHERE d.request_id = r.id) AS has_draft "
               f"FROM requests r WHERE {' AND '.join(where)} ORDER BY r.id DESC LIMIT ?")
        with self._lock, self._open() as con:
            rows = con.execute(sql, (*args, limit)).fetchall()
        return [dict(r) for r in rows]

    def counts(self, *, author_id: str = "", q: str = "") -> dict:
        """상태별 글 수(지운 것 빼고, 내 요청과 찾기를 반영). 'all' 은 전체, 'waiting' 은 답변 기다림."""
        where, args = self._filters(author_id, q)
        cond = " AND ".join(where)
        with self._lock, self._open() as con:
            rows = con.execute(f"SELECT r.status, COUNT(*) FROM requests r WHERE {cond} GROUP BY r.status", args).fetchall()
            waiting = con.execute(f"SELECT COUNT(*) FROM requests r WHERE {cond} AND {WAITING_SQL}", args).fetchone()[0]
        out = {s: 0 for s in STATUSES}
        for status, n in rows:
            out[status] = out.get(status, 0) + n
        out["all"] = sum(n for _, n in rows)
        out["waiting"] = int(waiting)
        return out

    def replies(self, request_id: int) -> list[dict]:
        """대화(오래된 것이 위). 예전 한 칸 답변이 있으면 맨 앞에 개발자 답변으로 끼운다."""
        with self._lock, self._open() as con:
            head = con.execute("SELECT answer, answered_at, answered_by FROM requests WHERE id = ?", (request_id,)).fetchone()
            rows = [dict(r) for r in con.execute("SELECT id, created_at, author_id, author_name, is_dev, kind, content, edited_at, cc FROM replies "
                                                 "WHERE request_id = ? AND deleted_at IS NULL ORDER BY id", (request_id,)).fetchall()]
        if head and head["answer"]:
            rows.insert(0, {"id": 0, "created_at": head["answered_at"] or "", "author_id": head["answered_by"], "author_name": "",
                            "is_dev": 1, "kind": "reply", "content": head["answer"], "edited_at": None, "cc": None})
        for r in rows:
            r["cc"] = _load_cc(r.get("cc"))
        return rows

    def draft(self, request_id: int) -> dict | None:
        """답변 초안(계획 85) {content, source, saved_at} 또는 None."""
        with self._lock, self._open() as con:
            row = con.execute("SELECT content, source, saved_at FROM drafts WHERE request_id = ?", (request_id,)).fetchone()
        return dict(row) if row else None

    def save_draft(self, request_id: int, content: str, source: str = "claude") -> str | None:
        """초안을 넣는다(있으면 덮어씀). 빈 글이면 지운다. 돌려주는 값: 'saved' | 'cleared', 지운 글이면 None.
        너무 길면 ValueError(content_too_long)."""
        content = (content or "").strip().replace("\r\n", "\n")
        if len(content) > ANSWER_MAX:
            raise ValueError("content_too_long")
        with self._lock, self._open() as con:
            if con.execute("SELECT 1 FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone() is None:
                return None
            if not content:
                con.execute("DELETE FROM drafts WHERE request_id = ?", (request_id,))
                return "cleared"
            con.execute("INSERT INTO drafts (request_id, content, source, saved_at) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(request_id) DO UPDATE SET content = excluded.content, source = excluded.source, "
                        "saved_at = excluded.saved_at", (request_id, content, source[:20], _now()))
            return "saved"

    def discard_draft(self, request_id: int, saved_at: str | None = None) -> None:
        """초안을 지운다. saved_at 을 주면 그 판일 때만(화면을 연 뒤 명령이 새 초안을 넣었으면 그것은 남긴다, Codex 검토)."""
        with self._lock, self._open() as con:
            if saved_at is None:
                con.execute("DELETE FROM drafts WHERE request_id = ?", (request_id,))
            else:
                con.execute("DELETE FROM drafts WHERE request_id = ? AND saved_at = ?", (request_id, saved_at))

    def last_cc(self, request_id: int) -> list[dict]:
        """다음 답변 칸에 미리 채울 참조(2026-12-09): 참조 칸을 거친 마지막 Hi-TESS 줄의 값. 비우고 보냈으면 빈 목록."""
        with self._lock, self._open() as con:
            row = con.execute("SELECT cc FROM replies WHERE request_id = ? AND is_dev = 1 AND cc IS NOT NULL AND deleted_at IS NULL "
                              "ORDER BY id DESC LIMIT 1", (request_id,)).fetchone()
        return (_load_cc(row["cc"]) or []) if row else []

    def reply(self, request_id: int, *, author_id: str, author_name: str, is_dev: bool, content: str, status: str = "",
              images=(), cc: list[dict] | None = None) -> int | None:
        """답변이나 덧붙임을 남긴다(그림만 있어도 된다). 개발자는 상태도 함께 바꿀 수 있다(바뀌면 대화에 기록).
        cc = 관리자 답변 칸에서 고른 참조(None 이면 참조 칸 없이 남긴 것). 답변 줄이 생기면 그 줄에, 상태만 바꿨으면 상태 줄에 적는다.
        돌려주는 값: 지워진 글이면 None, 남긴 답변 번호, 상태만 바꿨으면 0."""
        cc_text = _dump_cc(cc) if is_dev else None
        content = (content or "").strip().replace("\r\n", "\n")
        if len(content) > ANSWER_MAX:
            raise ValueError("content_too_long")
        if status and (not is_dev or status not in STATUSES):
            raise ValueError("status")
        pics = check_images(images)
        with self._lock, self._open() as con:
            row = con.execute("SELECT status FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone()
            if row is None:
                return None
            change = bool(status) and status != row["status"]
            if not content and not pics and not change:
                raise ValueError("content_empty")
            now = _now()
            reply_id = 0
            if content or pics:
                cur = con.execute("INSERT INTO replies (request_id, created_at, author_id, author_name, is_dev, kind, content, cc) "
                                  "VALUES (?, ?, ?, ?, ?, 'reply', ?, ?)", (request_id, now, author_id, author_name[:50], int(is_dev), content, cc_text))
                reply_id = int(cur.lastrowid or 0)
                self._save_images(con, request_id, reply_id, author_id, now, pics)
            if change:
                con.execute("UPDATE requests SET status = ? WHERE id = ?", (status, request_id))
                con.execute("INSERT INTO replies (request_id, created_at, author_id, author_name, is_dev, kind, content, cc) "
                            "VALUES (?, ?, ?, ?, 1, 'status', ?, ?)", (request_id, now, author_id, author_name[:50], status,
                                                                      None if reply_id else cc_text))
            return reply_id

    def _save_images(self, con, request_id: int, reply_id: int | None, author_id: str, now: str, pics) -> None:
        """그림 파일을 쓰고 files 표에 적는다. 쓰다 실패하면 이미 쓴 파일을 지우고 예외를 올린다(바깥이 DB 를 되돌림)."""
        written: list[Path] = []
        try:
            for name, data, mime, ext in pics:
                cur = con.execute("INSERT INTO files (request_id, reply_id, created_at, author_id, name, mime, size, stored) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?, '')", (request_id, reply_id, now, author_id, name, mime, len(data)))
                file_id = int(cur.lastrowid or 0)
                stored = f"{request_id}/{file_id}.{ext}"
                target = self.files_dir / stored
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                written.append(target)
                con.execute("UPDATE files SET stored = ? WHERE id = ?", (stored, file_id))
        except Exception:
            for p in written:
                try:
                    p.unlink()
                except OSError:
                    pass
            raise

    def files(self, request_id: int) -> list[dict]:
        """글 하나의 그림 목록(오래된 것이 위). reply_id 가 None 이면 글 본문의 그림."""
        with self._lock, self._open() as con:
            rows = con.execute("SELECT f.id, f.reply_id, f.name, f.mime, f.size FROM files f LEFT JOIN replies p ON p.id = f.reply_id "
                               "WHERE f.request_id = ? AND p.deleted_at IS NULL ORDER BY f.id", (request_id,)).fetchall()
        return [dict(r) for r in rows]

    def file(self, file_id: int) -> dict | None:
        """그림 하나(지운 글의 것은 None). path = 디스크 위치."""
        with self._lock, self._open() as con:
            row = con.execute("SELECT f.* FROM files f JOIN requests r ON r.id = f.request_id LEFT JOIN replies p ON p.id = f.reply_id "
                              "WHERE f.id = ? AND r.deleted_at IS NULL AND p.deleted_at IS NULL AND f.stored != ''", (file_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["path"] = self.files_dir / out["stored"]
        return out

    def read_images(self, request_id: int, reply_id: int | None) -> list[tuple[str, str, bytes]]:
        """알림 메일에 넣을 그림 [(이름, mime, 바이트)]. 디스크에서 못 읽은 것은 건너뛴다."""
        with self._lock, self._open() as con:
            if reply_id is None:
                rows = con.execute("SELECT name, mime, stored FROM files WHERE request_id = ? AND reply_id IS NULL AND stored != '' "
                                   "ORDER BY id", (request_id,)).fetchall()
            else:
                rows = con.execute("SELECT name, mime, stored FROM files WHERE reply_id = ? AND stored != '' ORDER BY id",
                                   (reply_id,)).fetchall()
        out = []
        for r in rows:
            try:
                out.append((r["name"], r["mime"], (self.files_dir / r["stored"]).read_bytes()))
            except OSError:
                pass
        return out

    def get(self, request_id: int) -> dict | None:
        with self._lock, self._open() as con:
            row = con.execute("SELECT * FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone()
        return dict(row) if row else None

    def add(self, *, author_id: str, author_name: str, author_department: str, target: str, title: str, content: str,
            images=(), registered_by: str = "", registered_name: str = "") -> int:
        """registered_by = 관리자가 메일 문의를 대신 올렸을 때 그 관리자 사번(2026-12-09, 관리자 화면에만 보인다)."""
        clean = validate(target=target, title=title, content=content)
        pics = check_images(images)
        with self._lock, self._open() as con:
            now = _now()
            cur = con.execute("INSERT INTO requests (created_at, author_id, author_name, author_department, target, title, content, "
                              "registered_by, registered_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (now, author_id, author_name[:50], author_department[:100], clean["target"], clean["title"],
                               clean["content"], registered_by[:30], registered_name[:50]))
            new_id = int(cur.lastrowid or 0)
            self._save_images(con, new_id, None, author_id, now, pics)
            return new_id

    def reply_row(self, request_id: int, reply_id: int) -> dict | None:
        """답변 하나(지운 것과 상태 변경 기록은 None). 지우기 권한을 볼 때 쓴다."""
        with self._lock, self._open() as con:
            row = con.execute("SELECT id, request_id, author_id, is_dev, kind, content FROM replies "
                              "WHERE id = ? AND request_id = ? AND kind = 'reply' AND deleted_at IS NULL", (reply_id, request_id)).fetchone()
        return dict(row) if row else None

    def delete_reply(self, request_id: int, reply_id: int, *, by: str) -> bool:
        """답변 하나를 지운 것으로 표시한다(그림도 함께 숨겨진다). 상태 변경 기록은 지우지 않는다."""
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE replies SET deleted_at = ?, deleted_by = ? WHERE id = ? AND request_id = ? AND kind = 'reply' "
                              "AND deleted_at IS NULL", (_now(), by, reply_id, request_id))
            return cur.rowcount == 1

    def edit(self, request_id: int, *, by: str, target: str, title: str, content: str) -> bool:
        """쓴 사람이 글을 고친다(그림은 그대로). 남의 글이나 지운 글이면 False. 틀린 값이면 ValueError."""
        clean = validate(target=target, title=title, content=content)
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE requests SET target = ?, title = ?, content = ?, edited_at = ? "
                              "WHERE id = ? AND author_id = ? AND deleted_at IS NULL",
                              (clean["target"], clean["title"], clean["content"], _now(), request_id, by))
            return cur.rowcount == 1

    def edit_reply(self, request_id: int, reply_id: int, *, by: str, content: str) -> bool:
        """남긴 사람이 답변이나 덧붙임을 고친다. 그림이 붙어 있으면 내용을 비워도 된다."""
        content = (content or "").strip().replace("\r\n", "\n")
        if len(content) > ANSWER_MAX:
            raise ValueError("content_too_long")
        with self._lock, self._open() as con:
            if not content and not con.execute("SELECT 1 FROM files WHERE reply_id = ? LIMIT 1", (reply_id,)).fetchone():
                raise ValueError("content_empty")
            cur = con.execute("UPDATE replies SET content = ?, edited_at = ? WHERE id = ? AND request_id = ? AND author_id = ? "
                              "AND kind = 'reply' AND deleted_at IS NULL", (content, _now(), reply_id, request_id, by))
            return cur.rowcount == 1

    def votes(self, request_id: int, employee_id: str = "") -> tuple[int, bool]:
        """같은 문제 수와 이 사람이 눌렀는지."""
        with self._lock, self._open() as con:
            n = con.execute("SELECT COUNT(*) FROM votes WHERE request_id = ?", (request_id,)).fetchone()[0]
            mine = bool(employee_id) and con.execute("SELECT 1 FROM votes WHERE request_id = ? AND employee_id = ?",
                                                     (request_id, employee_id)).fetchone() is not None
        return int(n), mine

    def toggle_vote(self, request_id: int, employee_id: str) -> bool | None:
        """같은 문제를 누르거나 취소한다 → 지금 눌린 상태. 쓴 사람이거나 지운 글이면 None."""
        with self._lock, self._open() as con:
            row = con.execute("SELECT author_id FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone()
            if row is None or not employee_id or row["author_id"] == employee_id:
                return None
            if con.execute("DELETE FROM votes WHERE request_id = ? AND employee_id = ?", (request_id, employee_id)).rowcount:
                return False
            con.execute("INSERT INTO votes (request_id, employee_id, created_at) VALUES (?, ?, ?)", (request_id, employee_id, _now()))
            return True

    def note_links(self, request_id: int) -> list[dict]:
        """연결된 업데이트 안내(먼저 연결한 것이 위). path = 메인 페이지에서 여는 주소."""
        with self._lock, self._open() as con:
            rows = con.execute("SELECT source, note_id, title, date, linked_by, linked_at FROM note_links "
                               "WHERE request_id = ? AND removed_at IS NULL ORDER BY linked_at, rowid", (request_id,)).fetchall()
        return [{**dict(r), "app": NOTE_SOURCES.get(r["source"], ""), "path": note_path(r["source"], r["note_id"])} for r in rows]

    def link_note(self, request_id: int, *, source: str, note_id: str, title: str, date: str, by: str) -> str | None:
        """업데이트 안내를 글에 연결한다 → "new"(처음), "again"(풀었던 것을 다시), "same"(이미 연결됨), 지운 글이면 None.
        알림 메일은 "new" 일 때만 보낸다(풀었다 다시 붙여도 두 번 가지 않게)."""
        if source not in NOTE_SOURCES or not note_id:
            raise ValueError("note")
        with self._lock, self._open() as con:
            if con.execute("SELECT 1 FROM requests WHERE id = ? AND deleted_at IS NULL", (request_id,)).fetchone() is None:
                return None
            row = con.execute("SELECT removed_at FROM note_links WHERE request_id = ? AND source = ? AND note_id = ?",
                              (request_id, source, note_id)).fetchone()
            now = _now()
            if row is None:
                con.execute("INSERT INTO note_links (request_id, source, note_id, title, date, linked_by, linked_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (request_id, source, note_id, title[:200], date[:10], by, now))
                return "new"
            if row["removed_at"]:
                con.execute("UPDATE note_links SET removed_at = NULL, title = ?, date = ?, linked_by = ?, linked_at = ? "
                            "WHERE request_id = ? AND source = ? AND note_id = ?", (title[:200], date[:10], by, now, request_id, source, note_id))
                return "again"
            return "same"

    def unlink_note(self, request_id: int, source: str, note_id: str) -> bool:
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE note_links SET removed_at = ? WHERE request_id = ? AND source = ? AND note_id = ? AND removed_at IS NULL",
                              (_now(), request_id, source, note_id))
            return cur.rowcount == 1

    def delete(self, request_id: int, *, by: str) -> bool:
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE requests SET deleted_at = ?, deleted_by = ? WHERE id = ? AND deleted_at IS NULL",
                              (_now(), by, request_id))
            return cur.rowcount == 1


def note_path(source: str, note_id: str) -> str:
    """안내를 여는 메인 페이지 경로(80번 기준). 모르는 출처면 빈 값."""
    from urllib.parse import quote

    base = NOTE_PATHS.get(source)
    return base + quote(note_id, safe="") if base and note_id else ""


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
