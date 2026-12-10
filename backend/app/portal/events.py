"""Hi-TESS 일정(계획 86, 2026-12-10) — 메인 페이지의 '일정' 구역과 /events 화면.

왜: 협의체, 설명회, 교육 같은 Hi-TESS 의 행사와 회의를 방문자 누구나 확인하고, 내용 정리와 발표 자료를 한곳에서
보고 받게 한다(2026-12-10 사용자 결정: 메인 페이지에 있으니 로그인 없이 누구나 보고 자료도 받는다).
등록, 고치기, 자료 올리기와 빼기는 관리자(whoami is_admin = LogBook LV3)만 한다.
- 저장: backend/logs/portal/events.sqlite3 + event-files/ (git 밖, MySQL 백업 밖 — 게시판과 같다). LogBook 은 공개
  저장소라 행사 내용과 자료를 git 에 넣지 않는다.
- 자료 보기: PDF, 그림, 영상, 글은 브라우저가 바로 연다. HTML 은 관련 자료(/docs)처럼 sandbox 머리를 붙여 다른 출처처럼
  돌린다(발표 HTML 의 스크립트가 이 사이트의 쿠키와 화면에 손대지 못하게, server._event_file). 나머지는 받기만.
- DRM: 사내 PC 의 문서는 암호문으로 올라올 수 있다. 확장자마다 파일 앞 바이트를 보고 맞지 않으면 받지 않는다(check_file).
- 읽기만 할 때는 DB 파일을 만들지 않는다(메인 페이지를 여는 시험이 저장소 안에 빈 DB 를 남기지 않게).
"""
from __future__ import annotations

import html as _html
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from . import board as board_mod
from . import views

esc = _html.escape

EVENTS_FILE = Path(__file__).resolve().parents[3] / "backend" / "logs" / "portal" / "events.sqlite3"   # git 밖(.gitignore backend/logs/)
KINDS = ("협의체", "설명회", "교육", "회의", "기타")
TITLE_MAX = 80
SHORT_MAX = 60                       # 장소, 대상
TIME_MAX = 30                        # 시간(예: 14:00~16:00)
SUMMARY_MAX = 200
CONTENT_MAX = 20000
FILE_MAX = 100 * 1024 * 1024         # 한 파일(발표 HTML 은 그림을 품어 수십 MB 가 된다)
FILES_PER_UPLOAD = 10
BODY_MAX = 200 * 1024 * 1024 + 1024 * 1024   # 한 번에 보내는 양식 전체(server.do_POST 가 이보다 크면 받지 않는다)
HOME_UPCOMING = 3                    # 메인 페이지에 보이는 다가오는 일정 수
HOME_PAST = 3                        # 메인 페이지에 보이는 지난 일정 수
WEEK = "월화수목금토일"
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# 확장자 → (Content-Type, 화면 이름, 브라우저에서 바로 여는지)
FILE_KINDS = {
    "pdf": ("application/pdf", "PDF", True),
    "html": ("text/html; charset=utf-8", "HTML", True),
    "htm": ("text/html; charset=utf-8", "HTML", True),
    "png": ("image/png", "그림", True),
    "jpg": ("image/jpeg", "그림", True),
    "jpeg": ("image/jpeg", "그림", True),
    "gif": ("image/gif", "그림", True),
    "webp": ("image/webp", "그림", True),
    "mp4": ("video/mp4", "영상", True),
    "txt": ("text/plain; charset=utf-8", "글", True),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "PowerPoint", False),
    "ppt": ("application/vnd.ms-powerpoint", "PowerPoint", False),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Excel", False),
    "xls": ("application/vnd.ms-excel", "Excel", False),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Word", False),
    "doc": ("application/msword", "Word", False),
    "hwp": ("application/x-hwp", "한글", False),
    "hwpx": ("application/hwp+zip", "한글", False),
    "zip": ("application/zip", "압축", False),
    "csv": ("text/csv; charset=utf-8", "CSV", False),
}
ZIP_EXTS = {"pptx", "xlsx", "docx", "hwpx", "zip"}
OLE_EXTS = {"ppt", "xls", "doc", "hwp"}
TEXT_EXTS = {"html", "htm", "txt", "csv"}
ACCEPT = ",".join("." + ext for ext in FILE_KINDS)

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    end_day TEXT NOT NULL DEFAULT '',
    time TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    place TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    edited_at TEXT,
    edited_by TEXT NOT NULL DEFAULT '',
    deleted_at TEXT,
    deleted_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS events_day ON events(day);
CREATE TABLE IF NOT EXISTS event_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events(id),
    name TEXT NOT NULL,
    ext TEXT NOT NULL,
    size INTEGER NOT NULL,
    stored TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    deleted_at TEXT,
    deleted_by TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS event_files_event ON event_files(event_id, id);
"""
FIELDS = ("day", "end_day", "time", "kind", "title", "place", "audience", "summary", "content")


def today() -> str:
    return date.today().isoformat()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ── 입력 확인 ─────────────────────────────────────────────────────
def _is_day(text: str) -> bool:
    if not DAY_RE.fullmatch(text or ""):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def validate(form: dict) -> tuple[dict, str]:
    """양식 → (값, 오류 문장). 오류가 없으면 빈 문장."""
    values = {k: str(form.get(k) or "").strip() for k in FIELDS}
    values["content"] = str(form.get("content") or "").replace("\r\n", "\n").strip()
    if not values["title"]:
        return values, "제목을 적어 주세요."
    if len(values["title"]) > TITLE_MAX:
        return values, f"제목은 {TITLE_MAX}자까지 적을 수 있습니다."
    if values["kind"] not in KINDS:
        return values, "종류를 골라 주세요."
    if not _is_day(values["day"]):
        return values, "날짜를 골라 주세요."
    if values["end_day"] == values["day"]:
        values["end_day"] = ""
    if values["end_day"] and (not _is_day(values["end_day"]) or values["end_day"] < values["day"]):
        return values, "끝나는 날은 시작하는 날 뒤여야 합니다."
    if len(values["time"]) > TIME_MAX:
        return values, f"시간은 {TIME_MAX}자까지 적을 수 있습니다."
    if len(values["place"]) > SHORT_MAX or len(values["audience"]) > SHORT_MAX:
        return values, f"장소와 대상은 {SHORT_MAX}자까지 적을 수 있습니다."
    if len(values["summary"]) > SUMMARY_MAX:
        return values, f"한 줄 소개는 {SUMMARY_MAX}자까지 적을 수 있습니다."
    if len(values["content"]) > CONTENT_MAX:
        return values, f"내용 정리는 {CONTENT_MAX:,}자까지 적을 수 있습니다."
    return values, ""


def clean_name(raw: str) -> str:
    """브라우저가 보낸 파일 이름 → 화면과 받기에 쓸 이름(폴더 부분, 제어 문자 빼기, 너무 길면 줄이기)."""
    name = re.split(r"[\\/]", raw or "")[-1]
    name = re.sub(r'[\x00-\x1f\x7f"]', "", name).strip()
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:100] + dot + ext[:10]) if dot else name[:120]
    return name or "file"


def _ext(name: str) -> str:
    stem, dot, ext = name.rpartition(".")
    return ext.lower() if dot and stem else ""


def check_file(name: str, data: bytes) -> str:
    """올릴 수 있는 파일인지. 문제가 있으면 사용자에게 보일 문장, 없으면 빈 문장.
    DRM 으로 잠긴 문서는 확장자와 앞 바이트가 맞지 않는다(PDF 머리 없음, Office 가 zip 이 아님, IRM 묶음)."""
    ext = _ext(name)
    if ext not in FILE_KINDS:
        return f"'{name}' 은 올릴 수 없는 종류입니다. PDF, HTML, PowerPoint, Excel, Word, 한글, 그림, 영상, zip 을 올릴 수 있습니다."
    if not data:
        return f"'{name}' 은 빈 파일입니다."
    if len(data) > FILE_MAX:
        return f"'{name}' 이 너무 큽니다. 한 파일은 {FILE_MAX // (1024 * 1024)}MB 까지 올릴 수 있습니다."
    head = data[:4096]
    if ext == "pdf":
        ok = head.startswith(b"%PDF") and b"MicrosoftIRMServices" not in head
    elif ext in ZIP_EXTS:
        ok = head.startswith(b"PK\x03\x04")
    elif ext in OLE_EXTS:
        ok = head.startswith(b"\xd0\xcf\x11\xe0") and "EncryptedPackage".encode("utf-16-le") not in data[:1024 * 1024]
    elif ext == "png":
        ok = head.startswith(b"\x89PNG\r\n\x1a\n")
    elif ext in ("jpg", "jpeg"):
        ok = head.startswith(b"\xff\xd8\xff")
    elif ext == "gif":
        ok = head.startswith(b"GIF8")
    elif ext == "webp":
        ok = head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    elif ext == "mp4":
        ok = head[4:8] == b"ftyp"
    else:                                            # TEXT_EXTS: 글 파일에 NUL 바이트가 있으면 암호문이다
        ok = b"\x00" not in head
    if not ok:
        return f"'{name}' 은 DRM 으로 잠겼거나 확장자와 내용이 맞지 않는 파일입니다. 잠기지 않은 파일로 올려 주세요."
    return ""


def check_files(raw: list[tuple[str, bytes]]) -> tuple[list[tuple[str, bytes]], str]:
    """multipart 로 받은 [(이름, 바이트)] → ([(정리한 이름, 바이트)], 오류 문장). 하나라도 문제가 있으면 모두 받지 않는다."""
    files = [(clean_name(name), data) for name, data in raw if data or name]
    if len(files) > FILES_PER_UPLOAD:
        return [], f"자료는 한 번에 {FILES_PER_UPLOAD}개까지 올릴 수 있습니다."
    for name, data in files:
        problem = check_file(name, data)
        if problem:
            return [], problem
    return files, ""


def disposition(name: str, download: bool) -> str:
    """Content-Disposition. 한글 이름은 filename* 로(옛 브라우저용 filename 은 영문으로 바꾼 이름)."""
    plain = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "file"
    return f"{'attachment' if download else 'inline'}; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"


# ── 저장 ──────────────────────────────────────────────────────────
class Events:
    def __init__(self, path: Path = EVENTS_FILE):
        self.path = path
        self.files_dir = path.parent / "event-files"
        self._lock = threading.Lock()
        self._ready = False

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        if not self._ready:
            con.executescript(SCHEMA)
            con.commit()
            self._ready = True
        return con

    @contextmanager
    def _open(self):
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

    def _empty(self) -> bool:
        """아직 한 건도 저장한 적이 없다(읽기만 할 때 DB 파일을 만들지 않는다)."""
        return not self.path.exists()

    def list(self, kind: str = "") -> list[dict]:
        """지우지 않은 일정 모두(날짜가 늦은 것이 위). 자료 수를 함께 준다."""
        if self._empty():
            return []
        where, args = ["e.deleted_at IS NULL"], []
        if kind in KINDS:
            where.append("e.kind = ?")
            args.append(kind)
        sql = ("SELECT e.*, (SELECT COUNT(*) FROM event_files f WHERE f.event_id = e.id AND f.deleted_at IS NULL) AS file_count "
               f"FROM events e WHERE {' AND '.join(where)} ORDER BY e.day DESC, e.id DESC")
        with self._lock, self._open() as con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]

    def split(self, on: str, kind: str = "") -> tuple[list[dict], list[dict]]:
        """(다가오는 일정: 가까운 것이 위, 지난 일정: 최근 것이 위). 끝나는 날(없으면 그날)이 오늘 이후면 다가오는 일정."""
        rows = self.list(kind)
        upcoming = sorted((r for r in rows if (r["end_day"] or r["day"]) >= on), key=lambda r: (r["day"], r["id"]))
        past = [r for r in rows if (r["end_day"] or r["day"]) < on]
        return upcoming, past

    def get(self, event_id: int) -> dict | None:
        if self._empty():
            return None
        with self._lock, self._open() as con:
            row = con.execute("SELECT * FROM events WHERE id = ? AND deleted_at IS NULL", (event_id,)).fetchone()
        return dict(row) if row else None

    def create(self, values: dict, by: str, files: list[tuple[str, bytes]] | None = None) -> int:
        """일정과 첫 자료를 한 거래로 저장한다. 자료를 쓰다 실패하면 일정 줄도 되돌리고 쓴 파일을 지운다
        (Codex 검토: 먼저 커밋하면 실패한 뒤 일정만 공개되고, 다시 올리면 같은 일정이 두 건이 된다)."""
        cols = ", ".join(FIELDS)
        marks = ", ".join("?" for _ in FIELDS)
        written: list[str] = []
        try:
            with self._lock, self._open() as con:
                cur = con.execute(f"INSERT INTO events ({cols}, created_at, created_by) VALUES ({marks}, ?, ?)",
                                  (*(values[k] for k in FIELDS), _now(), by))
                event_id = int(cur.lastrowid or 0)
                self._store(con, event_id, files or [], by, written)
        except Exception:
            self._unlink(written)
            raise
        return event_id

    def _store(self, con: sqlite3.Connection, event_id: int, files: list[tuple[str, bytes]], by: str, written: list[str]) -> None:
        """파일을 쓰고 같은 연결에 줄을 넣는다(커밋은 부르는 쪽). 쓴 파일은 written 에 모아 실패 때 지우게 한다."""
        if not files:
            return
        (self.files_dir / str(event_id)).mkdir(parents=True, exist_ok=True)
        for name, data in files:
            ext = _ext(name)
            stored = f"{event_id}/{secrets.token_hex(8)}.{ext}"
            (self.files_dir / stored).write_bytes(data)
            written.append(stored)
            con.execute("INSERT INTO event_files (event_id, name, ext, size, stored, created_at, created_by) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", (event_id, name, ext, len(data), stored, _now(), by))

    def _unlink(self, written: list[str]) -> None:
        for stored in written:
            (self.files_dir / stored).unlink(missing_ok=True)

    def update(self, event_id: int, values: dict, by: str) -> bool:
        sets = ", ".join(f"{k} = ?" for k in FIELDS)
        with self._lock, self._open() as con:
            cur = con.execute(f"UPDATE events SET {sets}, edited_at = ?, edited_by = ? WHERE id = ? AND deleted_at IS NULL",
                              (*(values[k] for k in FIELDS), _now(), by, event_id))
            return cur.rowcount == 1

    def delete(self, event_id: int, by: str) -> bool:
        """지운 표시만 한다(자료 파일도 남긴다 — 잘못 지웠을 때 DB 에서 되살릴 수 있게)."""
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE events SET deleted_at = ?, deleted_by = ? WHERE id = ? AND deleted_at IS NULL",
                              (_now(), by, event_id))
            return cur.rowcount == 1

    def add_files(self, event_id: int, files: list[tuple[str, bytes]], by: str) -> int:
        """자료 더하기(한 거래). 하나라도 실패하면 이번에 쓴 파일과 줄을 모두 되돌린다."""
        written: list[str] = []
        try:
            with self._lock, self._open() as con:
                self._store(con, event_id, files, by, written)
        except Exception:
            self._unlink(written)
            raise
        return len(written)

    def files(self, event_id: int) -> list[dict]:
        if self._empty():
            return []
        with self._lock, self._open() as con:
            rows = con.execute("SELECT id, name, ext, size, created_at FROM event_files WHERE event_id = ? AND deleted_at IS NULL "
                               "ORDER BY id", (event_id,)).fetchall()
        return [dict(r) for r in rows]

    def file(self, file_id: int) -> dict | None:
        """받을 파일 하나(지운 일정, 뺀 자료는 None). path 는 저장한 파일의 실제 위치."""
        if self._empty():
            return None
        with self._lock, self._open() as con:
            row = con.execute("SELECT f.id, f.event_id, f.name, f.ext, f.size, f.stored FROM event_files f "
                              "JOIN events e ON e.id = f.event_id WHERE f.id = ? AND f.deleted_at IS NULL AND e.deleted_at IS NULL",
                              (file_id,)).fetchone()
        if row is None or row["ext"] not in FILE_KINDS:
            return None
        item = dict(row)
        item["path"] = self.files_dir / item["stored"]
        return item

    def remove_file(self, event_id: int, file_id: int, by: str) -> bool:
        """자료 빼기(표시만, 파일은 남긴다)."""
        with self._lock, self._open() as con:
            cur = con.execute("UPDATE event_files SET deleted_at = ?, deleted_by = ? WHERE id = ? AND event_id = ? AND deleted_at IS NULL",
                              (_now(), by, file_id, event_id))
            return cur.rowcount == 1


# ── 날짜 표시 ─────────────────────────────────────────────────────
def _date(text: str) -> date:
    return date.fromisoformat(text)


def _wd(text: str) -> str:
    return WEEK[_date(text).weekday()]


def when_text(ev: dict) -> str:
    """'2026-12-15 (월)', 여러 날이면 '2026-12-15 (월) ~ 12-16 (화)'(해가 바뀌면 끝도 해까지)."""
    start = f"{ev['day']} ({_wd(ev['day'])})"
    if not ev.get("end_day"):
        return start
    end = ev["end_day"] if ev["end_day"][:4] != ev["day"][:4] else ev["end_day"][5:]
    return f"{start} ~ {end} ({_wd(ev['end_day'])})"


def dday(ev: dict, on: str) -> str:
    """'D-3', '오늘', '진행 중'(여러 날 일정의 중간), 지난 일정은 빈 문장."""
    last = ev.get("end_day") or ev["day"]
    if last < on:
        return ""
    if ev["day"] > on:
        return f"D-{(_date(ev['day']) - _date(on)).days}"
    return "오늘" if ev["day"] == on and not ev.get("end_day") else "진행 중"


def _size(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def _facts(ev: dict) -> str:
    """종류 뒤에 붙는 시간, 장소(있는 것만)."""
    return "".join(f"<span>{esc(ev[k])}</span>" for k in ("time", "place") if ev.get(k))


# ── 메인 페이지 구역 ──────────────────────────────────────────────
def _home_row(ev: dict, on: str) -> str:
    d = _date(ev["day"])
    mark = dday(ev, on)
    dd = f'<span class="ev-dd{" now" if mark in ("오늘", "진행 중") else ""}">{esc(mark)}</span>' if mark else ""
    summary = f'<span class="sum">{esc(ev["summary"])}</span>' if ev.get("summary") else ""
    return (f'<li><a href="/events/{ev["id"]}"><span class="ev-cal" aria-hidden="true"><small>{d.year}.{d.month:02d}</small>'
            f'<b>{d.day:02d}</b><small>{_wd(ev["day"])}</small></span>'
            f'<span class="body"><span class="ev-kind"><span>{esc(ev["kind"])}</span>{_facts(ev)}</span>'
            f'<b>{esc(ev["title"])}</b>{summary}<span class="sr">{esc(when_text(ev))}</span></span>{dd}</a></li>')


def render_home(found: tuple[list[dict], list[dict]] | None, on: str) -> str:
    """메인 페이지 '일정' 구역의 오른쪽 목록(다가오는 일정 3건, 지난 일정 3건). found 가 None 이면 못 읽은 것."""
    if found is None:
        return '<p class="news-none">지금은 일정을 불러오지 못했습니다. 왼쪽 단추로 일정 화면을 열어 주세요.</p>'
    upcoming, past = found
    parts = ['<h3 class="news-h">다가오는 일정</h3>']
    if upcoming:
        parts.append('<ol class="evs">' + "".join(_home_row(e, on) for e in upcoming[:HOME_UPCOMING]) + "</ol>")
        if len(upcoming) > HOME_UPCOMING:
            parts.append(f'<p class="news-more">다가오는 일정이 모두 {len(upcoming)}건 있습니다.</p>')
    else:
        parts.append('<p class="news-none">지금 예정된 일정이 없습니다.</p>')
    if past:
        parts.append('<h3 class="news-h">지난 일정</h3>')
        parts.append('<ol class="evs past">' + "".join(_home_row(e, on) for e in past[:HOME_PAST]) + "</ol>")
    return "".join(parts)


# ── /events 화면 ──────────────────────────────────────────────────
STYLE = """<style>
.kind{display:inline-flex;align-items:center;height:22px;padding:0 8px;border-radius:4px;background:var(--brand-subtle);color:var(--brand);font-size:12px;font-weight:600;white-space:nowrap}
.dd{display:inline-flex;align-items:center;height:24px;padding:0 9px;border-radius:12px;background:var(--brand-subtle);color:var(--brand);font-family:var(--mono);font-size:12.5px;font-weight:600;white-space:nowrap}
.dd.now{background:var(--brand);color:#fff}
.post-sub .dd{margin-left:12px}
.ev-group{margin-top:32px}
.ev-group > h2{margin-bottom:10px;font-size:14px;font-weight:600;color:var(--n-600)}
.ev-list{list-style:none;margin:0;padding:0;background:var(--n-0);border:1px solid var(--n-200);border-radius:8px}
.ev-list li + li{border-top:1px solid var(--n-200)}
.ev-row{display:grid;grid-template-columns:240px minmax(0,1fr) auto;align-items:center;gap:18px;padding:14px 18px;color:inherit;text-decoration:none}
.ev-row:hover{background:var(--n-50)}
.ev-row:hover .ev-title{color:var(--brand);text-decoration:underline}
.ev-when{font-family:var(--mono);font-size:13px;font-variant-numeric:tabular-nums;color:var(--n-600)}
.ev-title{display:block;font-size:15.5px;font-weight:600;line-height:1.45;color:var(--n-900)}
.ev-line{display:flex;flex-wrap:wrap;align-items:center;gap:4px 0;margin-top:4px;font-size:13px;color:var(--n-500)}
.ev-line > * + *::before{content:"";display:inline-block;width:1px;height:11px;margin:0 10px;background:var(--n-250);vertical-align:-1px}
.ev-side{display:flex;align-items:center;gap:10px;font-size:12.5px;color:var(--n-500);white-space:nowrap}
.ev-none{padding:28px 20px;text-align:center;color:var(--n-600);background:var(--n-0);border:1px solid var(--n-200);border-radius:8px}
.ev-admin-link{margin-top:40px;font-size:13px;color:var(--n-500)}
.ev-admin-link a{color:var(--n-600)}
.ev-acts{display:flex;flex-wrap:wrap;gap:8px}
.ev-lead{margin-top:16px;max-width:60em;font-size:16px;line-height:1.75;color:var(--n-700)}
.ev-sec{margin-top:24px;padding:20px 22px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.ev-sec > h2{margin-bottom:12px;font-size:15px}
.ev-body{max-width:75ch;font-size:15px;line-height:1.85;white-space:pre-wrap;color:var(--n-800)}
.ev-body a{color:var(--brand);text-decoration:underline;text-underline-offset:2px;word-break:break-all}
.ev-empty{font-size:14px;color:var(--n-500)}
.ev-files{list-style:none;margin:0;padding:0}
.ev-files li{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:8px 16px;padding:12px 0;border-top:1px solid var(--n-150)}
.ev-files li:first-child{border-top:0;padding-top:2px}
.ev-files .fname{display:block;font-size:15px;font-weight:600;color:var(--n-900);word-break:break-all}
.ev-files .fmeta{display:block;margin-top:2px;font-size:12.5px;color:var(--n-500)}
.ev-files .acts{display:flex;align-items:center;gap:6px}
.ev-files .acts form{margin:0}
.ev-files .btn{height:34px;padding:0 14px;font-size:13.5px}
.ev-up{display:flex;flex-wrap:wrap;align-items:center;gap:10px 12px;margin-top:16px;padding-top:16px;border-top:1px dashed var(--n-250)}
.ev-up input[type=file]{flex:1;min-width:240px;padding:7px 10px}
.ev-up .hint{flex-basis:100%}
.ev-form{display:grid;gap:18px;margin-top:24px;padding:24px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.ev-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:end}   /* 설명 글이 있는 칸과 없는 칸의 입력란 높이를 맞춘다 */
.ev-form .wide{grid-column:1 / -1}
.ev-form textarea[name=content]{min-height:260px}
.ev-form .foot{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.ev-danger{margin-top:40px;padding-top:20px;border-top:1px solid var(--n-200)}
@media (max-width:760px){
  .ev-row{grid-template-columns:1fr;gap:6px}
  .ev-grid{grid-template-columns:1fr}
  .ev-files li{grid-template-columns:1fr}
}
</style>"""

DONE_NOTES = {"new": "일정을 등록했습니다.", "edited": "고친 내용을 저장했습니다.", "deleted": "일정을 지웠습니다.",
              "uploaded": "자료를 올렸습니다.", "removed": "자료를 뺐습니다."}
ICON_DOWN = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>')


def _admin(user: dict | None) -> bool:
    return bool(user and user.get("is_admin"))


def _list_row(ev: dict, on: str) -> str:
    mark = dday(ev, on)
    dd = f'<span class="dd{" now" if mark in ("오늘", "진행 중") else ""}">{esc(mark)}</span>' if mark else ""
    files = f'<span>자료 {ev["file_count"]}</span>' if ev.get("file_count") else ""
    line = "".join(f"<span>{esc(ev[k])}</span>" for k in ("time", "place", "audience") if ev.get(k))
    summary = f'<span class="ev-line"><span>{esc(ev["summary"])}</span></span>' if ev.get("summary") else ""
    return (f'<li><a class="ev-row" href="/events/{ev["id"]}"><span class="ev-when">{esc(when_text(ev))}</span>'
            f'<span><span class="ev-title">{esc(ev["title"])}</span>{summary}'
            f'{f"<span class=ev-line>{line}</span>" if line else ""}</span>'
            f'<span class="ev-side"><span class="kind">{esc(ev["kind"])}</span>{files}{dd}</span></a></li>')


def list_page(upcoming: list[dict], past: list[dict], user: dict | None, font: str = "", kind: str = "",
              on: str = "", note: str = "") -> bytes:
    on = on or today()
    tabs = "".join(f'<a href="/events{f"?kind={quote(k)}" if k else ""}"{" aria-current=page" if k == kind else ""}>{esc(k or "전체")}</a>'
                   for k in ("", *KINDS))
    new_btn = f'<a class="btn" href="/events/new">{views.ICON_PLUS}일정 등록</a>' if _admin(user) else ""
    parts = [STYLE, f'<div class="page-head"><div><h1>Hi-TESS 일정</h1><p class="lead">협의체, 설명회, 교육처럼 Hi-TESS 가 여는 자리의 '
             f'날짜와 내용입니다. 지난 자리의 내용 정리와 발표 자료도 로그인 없이 보고 받을 수 있습니다.</p></div>{new_btn}</div>']
    if note:
        parts.append(f'<p class="done" role="status" style="margin-top:20px">{esc(note)}</p>')
    parts.append(f'<div class="tools"><nav class="seg" aria-label="종류">{tabs}</nav></div>')
    parts.append('<section class="ev-group" aria-labelledby="ev-up"><h2 id="ev-up">다가오는 일정</h2>')
    parts.append('<ol class="ev-list">' + "".join(_list_row(e, on) for e in upcoming) + "</ol>" if upcoming
                 else '<p class="ev-none">지금 예정된 일정이 없습니다.</p>')
    parts.append("</section>")
    years: dict[str, list[dict]] = {}
    for ev in past:
        years.setdefault(ev["day"][:4], []).append(ev)
    for year, rows in years.items():
        parts.append(f'<section class="ev-group" aria-labelledby="ev-y{year}"><h2 id="ev-y{year}">{year}년 지난 일정</h2>'
                     '<ol class="ev-list">' + "".join(_list_row(e, on) for e in rows) + "</ol></section>")
    if user is None:                                 # 누군지 모를 때(쿠키 없음): 관리자가 들어갈 길만 작게
        parts.append('<p class="ev-admin-link"><a href="/events/new">관리자 일정 등록</a></p>')
    return views.shell("일정", "".join(parts), font, here="/events", user=user)


def _file_row(f: dict, event_id: int, admin: bool) -> str:
    _, label, view = FILE_KINDS[f["ext"]]
    href = f"/events/files/{f['id']}"
    acts = []
    if view:
        acts.append(f'<a class="btn sub" href="{href}" target="_blank" rel="noopener">보기</a>')
    if f["ext"] not in NO_DOWNLOAD_EXTS:
        acts.append(f'<a class="btn sub" href="{href}?download=1" download>{ICON_DOWN}다운로드</a>')
    if admin:
        acts.append(f'<form method="post" action="/events/{event_id}/files/{f["id"]}/delete" '
                    f'onsubmit="return confirm(\'이 자료를 뺄까요?\')"><button class="btn ghost" type="submit">빼기</button></form>')
    return (f'<li><span><span class="fname">{esc(f["name"])}</span><span class="fmeta">{esc(label)}, {_size(f["size"])}</span></span>'
            f'<span class="acts">{"".join(acts)}</span></li>')


ICON = {   # 머리 면의 사실 줄(날짜, 시간, 장소, 대상). 선 그림 하나 굵기
    "day": '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M8 3v4M16 3v4"/>',
    "time": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "place": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
    "audience": '<circle cx="9" cy="8.5" r="3"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0M16 5.8a3 3 0 0 1 0 5.4M17.5 14.2a5.5 5.5 0 0 1 3 4.8"/>',
}
ICON_OPEN = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>')
NO_DOWNLOAD_EXTS = ("html", "htm")   # 화면에서 보기만(2026-12-10 사용자 결정): 다운로드 단추 없음, ?download=1 도 보기로 낸다
DECK_EXTS = ("html", "htm", "pdf")    # 머리 면의 발표 자료 카드로 올리는 종류(화면에서 바로 열리는 문서)

DETAIL_STYLE = """<style>
/* 일정 하나(2026-12-10 재구성, 사용자 지적 '너무 멋이 없다'): 사례 화면처럼 위쪽 바와 이어지는 네이비 머리 면에
   큰 날짜, 제목, 사실 줄, 오른쪽에 발표 자료 카드. 본문은 흰 면 */
main.evd{max-width:none;padding:0}
.evd .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.evd-hero{padding:24px 0 44px;background:var(--navy-900);color:var(--on-navy)}
.evd-hero ::selection{background:var(--mint);color:var(--navy-900)}
.evd-hero :focus-visible{outline-color:var(--mint)}
.evd-top{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:34px}
.evd-top .back{margin-top:0;display:inline-flex;align-items:center;gap:6px;color:var(--on-navy-muted);font-size:13.5px;text-decoration:none}
.evd-top .back:hover{color:var(--on-navy);text-decoration:underline}
.evd-top .back svg{width:15px;height:15px}
.btn.inv{height:34px;padding:0 14px;background:var(--n-0);color:var(--navy-900);font-size:13.5px}
.btn.inv:hover{background:var(--brand-subtle)}
.btn.line{height:34px;padding:0 14px;background:none;color:var(--on-navy);box-shadow:inset 0 0 0 1px #4A6A97;font-size:13.5px}
.btn.line:hover{background:var(--navy-700)}
.btn.line svg,.btn.inv svg{width:16px;height:16px}
.evd-main{display:grid;grid-template-columns:116px minmax(0,1fr);gap:32px;align-items:start;margin-top:22px}
.evd-main.deck{grid-template-columns:116px minmax(0,1fr) 340px}
.evd-cal{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;height:128px;border-radius:12px;
  background:var(--navy-800);box-shadow:inset 0 0 0 1px #2C4E7E;font-variant-numeric:tabular-nums}
.evd-cal.now{box-shadow:inset 0 0 0 2px var(--mint)}
.evd-cal small{font-family:var(--mono);font-size:12.5px;color:var(--on-navy-muted)}
.evd-cal b{font-size:50px;line-height:1.05;font-weight:700;letter-spacing:-.03em}
.evd-tags{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.evd-kind{display:inline-flex;align-items:center;height:24px;padding:0 10px;border-radius:4px;background:var(--navy-700);font-size:12.5px;font-weight:600}
.evd-dd{display:inline-flex;align-items:center;height:24px;padding:0 10px;border-radius:12px;box-shadow:inset 0 0 0 1px var(--mint);color:var(--mint);
  font-family:var(--mono);font-size:12.5px;font-weight:600}
.evd-dd.now{background:var(--mint);color:var(--navy-900);box-shadow:none}
.evd-hero h1{margin-top:12px;font-size:clamp(26px,2.5vw,36px);line-height:1.3;letter-spacing:-.025em;text-wrap:balance}
.evd-sum{margin-top:10px;max-width:42em;font-size:16px;line-height:1.7;color:var(--on-navy-muted)}
.evd-sum a{color:var(--mint);text-decoration:underline;text-underline-offset:2px;word-break:break-all}
.evd-facts{display:flex;flex-wrap:wrap;gap:10px 28px;margin:22px 0 0;padding:18px 0 0;list-style:none;border-top:1px solid #2C4E7E}
.evd-facts li{display:flex;align-items:center;gap:8px;font-size:14.5px}
.evd-facts svg{width:18px;height:18px;flex:none;fill:none;stroke:var(--mint);stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
.evd-facts .k{font-size:12.5px;color:var(--on-navy-muted)}
.evd-deck{border-radius:12px;background:var(--navy-800);box-shadow:inset 0 0 0 1px #2C4E7E;overflow:hidden}
.evd-deck .scr{position:relative;display:block;aspect-ratio:16/9;background:var(--navy-950,#001A3D);border-bottom:1px solid #2C4E7E;color:inherit}
.evd-deck .scr i{position:absolute;left:9%;height:6px;border-radius:3px;background:#2C4E7E}
.evd-deck .scr .play{position:absolute;right:9%;bottom:13%;display:grid;place-items:center;width:46px;height:46px;border-radius:50%;
  background:var(--mint);color:var(--navy-900);transition:transform .15s}
.evd-deck .scr .play svg{width:18px;height:18px;margin-left:3px;fill:currentColor}
.evd-deck .scr:hover .play{transform:scale(1.06)}
.evd-deck .scr .lbl{position:absolute;left:9%;top:14%;font-size:12px;font-weight:600;letter-spacing:.04em;color:var(--mint)}
.evd-deck .inf{padding:14px 16px 16px}
.evd-deck .inf b{display:block;font-size:15px;font-weight:600;line-height:1.4;word-break:break-all}
.evd-deck .inf small{display:block;margin-top:2px;font-size:12.5px;color:var(--on-navy-muted)}
.evd-deck .go{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.evd-body{padding:32px 0 72px}
.evd-body .done,.evd-body .err{margin-bottom:20px}
@media (prefers-reduced-motion:reduce){.evd-deck .scr .play{transition:none}}
@media (max-width:980px){.evd-main.deck{grid-template-columns:116px minmax(0,1fr)}.evd-deck{grid-column:1 / -1;max-width:420px}}
@media (max-width:640px){.evd .w{padding-left:18px;padding-right:18px}.evd-main,.evd-main.deck{grid-template-columns:1fr}.evd-cal{width:116px}}
</style>"""
BACK = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>')
PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12.5-7.5z"/></svg>'


def _deck_card(f: dict) -> str:
    """머리 면 오른쪽의 발표 자료 카드. 그림 대신 화면 틀(실제 미리보기는 수십 MB 를 열어야 해서 그리지 않는다)."""
    href = f"/events/files/{f['id']}"
    _, label, _ = FILE_KINDS[f["ext"]]
    kind = "발표 자료" if f["ext"] in ("html", "htm") else "PDF 자료"
    lines = "".join(f'<i style="top:{t}%;width:{w}%"></i>' for t, w in ((34, 52), (46, 38), (58, 44)))
    return (f'<aside class="evd-deck" aria-label="{kind}"><a class="scr" href="{href}" target="_blank" rel="noopener" '
            f'aria-label="{kind} 보기(새 탭)"><span class="lbl">{kind}</span>{lines}<span class="play">{PLAY}</span></a>'
            f'<div class="inf"><b>{esc(f["name"])}</b><small>{esc(label)}, {_size(f["size"])}</small>'
            f'<div class="go"><a class="btn inv" href="{href}" target="_blank" rel="noopener">{ICON_OPEN}보기</a>'
            + (f'<a class="btn line" href="{href}?download=1" download>{ICON_DOWN}다운로드</a>' if f["ext"] not in NO_DOWNLOAD_EXTS else "")
            + '</div></div></aside>')


def detail_page(ev: dict, files: list[dict], user: dict | None, font: str = "", on: str = "", note: str = "",
                error: str = "") -> bytes:
    """일정 하나. 머리 면(날짜, 종류, D-day, 제목, 한 줄 소개, 사실 줄, 발표 자료 카드) + 흰 본문(내용 정리, 그 밖의 자료, 관리)."""
    on = on or today()
    admin = _admin(user)
    mark = dday(ev, on)
    now = mark in ("오늘", "진행 중")
    d = _date(ev["day"])
    cal = (f'<div class="evd-cal{" now" if now else ""}" aria-hidden="true"><small>{d.year}.{d.month:02d}</small>'
           f'<b>{d.day:02d}</b><small>{_wd(ev["day"])}</small></div>')
    dd = f'<b class="evd-dd{" now" if now else ""}">{esc(mark)}</b>' if mark else ""
    facts = [("day", "날짜", when_text(ev))] + [(k, n, ev.get(k) or "") for k, n in (("time", "시간"), ("place", "장소"), ("audience", "대상"))]
    fact_html = "".join(f'<li><svg viewBox="0 0 24 24" aria-hidden="true">{ICON[k]}</svg><span class="k">{n}</span>{esc(v)}</li>'
                        for k, n, v in facts if v)
    deck = next((f for f in files if f["ext"] in DECK_EXTS), None)
    summary = (ev.get("summary") or "").strip()
    edit = f'<a class="btn inv" href="/events/{ev["id"]}/edit">고치기</a>' if admin else ""
    hero = (f'<header class="evd-hero"><div class="w"><div class="evd-top"><a class="back" href="/events">{BACK}일정 목록</a>{edit}</div>'
            f'<div class="evd-main{" deck" if deck else ""}">{cal}<div><div class="evd-tags"><span class="evd-kind">{esc(ev["kind"])}</span>{dd}</div>'
            f'<h1>{esc(ev["title"])}</h1>' + (f'<p class="evd-sum">{board_mod.link_html(summary)}</p>' if summary else "")
            + f'<ul class="evd-facts">{fact_html}</ul></div>' + (_deck_card(deck) if deck else "") + "</div></div></header>")
    parts = []
    if note:
        parts.append(f'<p class="done" role="status">{esc(note)}</p>')
    if error:
        parts.append(f'<p class="err" role="alert">{esc(error)}</p>')
    content = (ev.get("content") or "").strip()
    if content and content != summary:            # 한 줄 소개를 그대로 옮겨 적은 내용은 두 번 보이지 않는다
        parts.append(f'<section class="ev-sec" aria-labelledby="ev-c"><h2 id="ev-c">내용 정리</h2>'
                     f'<div class="ev-body">{board_mod.link_html(ev["content"])}</div></section>')
    elif not content and last_day_passed(ev, on):   # 소개와 같은 정리는 적은 것이다(비었다고 하지 않는다, Codex 검토)
        parts.append('<section class="ev-sec" aria-labelledby="ev-c"><h2 id="ev-c">내용 정리</h2>'
                     '<p class="ev-empty">아직 정리한 내용이 없습니다.</p></section>')
    shown = files if admin else [f for f in files if f is not deck]   # 관리자는 빼기를 위해 모든 자료를 본다
    if shown or admin:
        rows = "".join(_file_row(f, ev["id"], admin) for f in shown)
        listing = f'<ul class="ev-files">{rows}</ul>' if rows else '<p class="ev-empty">올린 자료가 없습니다.</p>'
        upload = ""
        if admin:
            upload = (f'<form class="ev-up" method="post" action="/events/{ev["id"]}/files" enctype="multipart/form-data">'
                      f'<input type="file" name="files" multiple required accept="{ACCEPT}" aria-label="올릴 자료">'
                      f'<button class="btn sub" type="submit">자료 올리기</button>'
                      f'<p class="hint">한 파일 {FILE_MAX // (1024 * 1024)}MB, 한 번에 {FILES_PER_UPLOAD}개까지. PDF, HTML, 그림, 영상은 화면에서 바로 열리고 '
                      f'나머지는 다운로드만 됩니다. HTML 은 보기만 되고 다운로드 단추가 없습니다. 첫 HTML 이나 PDF 는 위쪽 발표 자료 카드로 보입니다. DRM 으로 잠긴 파일은 올라가지 않습니다.</p></form>')
        title = "자료" if admin or not deck else "그 밖의 자료"
        parts.append(f'<section class="ev-sec" aria-labelledby="ev-f"><h2 id="ev-f">{title}</h2>{listing}{upload}</section>')
    if admin:
        parts.append(f'<form class="ev-danger" method="post" action="/events/{ev["id"]}/delete" '
                     f'onsubmit="return confirm(\'이 일정을 지울까요? 방문자 화면에서 사라집니다.\')">'
                     f'<button class="btn ghost" type="submit">일정 지우기</button></form>')
    body = STYLE + DETAIL_STYLE + hero + (f'<div class="w evd-body">{"".join(parts)}</div>' if parts else "")
    page = views.shell(ev["title"], body, font, here="/events", user=user)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="evd">', 1)


def last_day_passed(ev: dict, on: str) -> bool:
    return (ev.get("end_day") or ev["day"]) < on


def _field(label: str, name: str, value: str, *, kind: str = "text", hint: str = "", wide: bool = False,
           required: bool = False, maxlength: int = 0) -> str:
    extra = (" required" if required else "") + (f' maxlength="{maxlength}"' if maxlength else "")
    tip = f'<span class="hint">{esc(hint)}</span>' if hint else ""
    cls = ' class="field wide"' if wide else ' class="field"'
    return f'<label{cls}>{esc(label)}{tip}<input type="{kind}" name="{name}" value="{esc(value)}"{extra}></label>'


def form_page(user: dict, font: str = "", values: dict | None = None, error: str = "", event_id: int | None = None) -> bytes:
    """일정 등록(event_id 없음)과 고치기. 내용이 길 수 있어 늘 multipart 로 보낸다(urlencoded 는 64KB 한도)."""
    v = {k: str((values or {}).get(k) or "") for k in FIELDS}
    editing = event_id is not None
    kinds = "".join(f'<option{" selected" if k == v["kind"] else ""}>{esc(k)}</option>' for k in KINDS)
    files = ("" if editing else
             f'<label class="field wide">자료<span class="hint">한 파일 {FILE_MAX // (1024 * 1024)}MB, {FILES_PER_UPLOAD}개까지. '
             f'나중에 일정 화면에서 더 올릴 수 있습니다.</span><input type="file" name="files" multiple accept="{ACCEPT}"></label>')
    action = f"/events/{event_id}/edit" if editing else "/events/new"
    back = f"/events/{event_id}" if editing else "/events"
    title = "일정 고치기" if editing else "일정 등록"
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    body = (STYLE + f'<p class="crumb"><a href="/events">일정</a></p><h1>{title}</h1>'
            f'<p class="lead">메인 페이지와 일정 화면에 로그인 없이 누구나 보입니다. 공개하면 안 되는 내용은 적지 마세요.</p>'
            f'<form class="ev-form" method="post" action="{action}" enctype="multipart/form-data">{err}'
            f'<div class="ev-grid">'
            + _field("제목", "title", v["title"], wide=True, required=True, maxlength=TITLE_MAX)
            + f'<label class="field">종류<select name="kind" required>{kinds}</select></label>'
            + _field("날짜", "day", v["day"], kind="date", required=True)
            + _field("끝나는 날", "end_day", v["end_day"], kind="date", hint="여러 날일 때만")
            + _field("시간", "time", v["time"], hint="예: 14:00~16:00", maxlength=TIME_MAX)
            + _field("장소", "place", v["place"], maxlength=SHORT_MAX)
            + _field("대상", "audience", v["audience"], hint="예: 선체설계부 구조 담당", maxlength=SHORT_MAX)
            + _field("한 줄 소개", "summary", v["summary"], wide=True, hint="목록과 메인 페이지에 보입니다", maxlength=SUMMARY_MAX)
            + f'<label class="field wide">내용 정리<span class="hint">결정한 것, 다음에 할 일, 참고 주소. 주소는 링크로 보입니다.</span>'
              f'<textarea name="content" maxlength="{CONTENT_MAX}">{esc(v["content"])}</textarea></label>'
            + files
            + f'</div><div class="foot"><button class="btn" type="submit">{"저장" if editing else "등록"}</button>'
              f'<a class="btn sub" href="{back}">취소</a></div></form>')
    return views.shell(title, body, font, here="/events", user=user)
