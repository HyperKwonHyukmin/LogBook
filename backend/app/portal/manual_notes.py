"""업데이트 안내 직접 쓰기(계획 88, 2026-12-10, 사용자 요청 '다른 관리자가 수동으로도 작성하여 업데이트').

지금까지 안내는 git 파일(LogBook app/update_notes/notes.json, WorkBench UpdateWeb/updates.json)뿐이라 Claude 가 커밋하고
145 Update 를 해야 올라갔다. 이제 WorkBench 관리자(whoami wb_admin, 협의체 입구와 같은 기준)가 hitess.hd.com/notes 에서
두 프로그램의 안내를 쓰고 고친다.

- 저장은 git 밖이다. 145 에서 git 파일을 고치면 다음 Update(git pull)가 충돌한다.
  LogBook 글 = 이 저장소 backend/logs/portal/notes/entries.json + img/(.gitignore backend/logs/).
  WorkBench 글 = portal.json workbench_notes_dir(145 WorkBench 백엔드 UpdateWeb/manual, WorkBench .gitignore)의 entries.json + img/.
- 안내 페이지가 git 글과 합쳐 보인다(같은 id 면 git 글이 이긴다). LogBook = lb_updates.load_notes,
  WorkBench = 그 저장소 routers/updates_web._load_data. 글 모양은 각 페이지의 모양 그대로 쓴다.
- 고치는 것은 손으로 쓴 글만(사용자 결정 2026-12-10). git 글은 Claude 가 커밋으로 관리한다.
- 그림 이름은 n- 로 시작한다(git 그림 이름과 겹치지 않게). 두 페이지 모두 img/<이름> 을 먼저 git 폴더에서, 없으면 이 폴더에서 찾는다.
- 누가 무엇을 했는지는 notes/log.jsonl 에만 남긴다(entries.json 은 공개 페이지가 그대로 내보내므로 사번을 싣지 않는다).
"""
from __future__ import annotations

import html
import json
import os
import re
import secrets
import threading
import time
from datetime import date, datetime
from pathlib import Path

NOTES_DIR = Path(__file__).resolve().parents[3] / "backend" / "logs" / "portal" / "notes"   # LogBook 손글(git 밖)
LOG_NAME = "log.jsonl"
DATA_NAME = "entries.json"
APPS = {"wb": "WorkBench", "lb": "LogBook"}
PUBLIC = {"wb": "/wbupdates", "lb": "/lbupdates"}   # 공개 안내 페이지(짧은 주소)
LB_KINDS = ("새 기능", "개선", "고침")
SECTIONS = 4                 # 구획 칸 수(비운 칸은 버린다)
IMAGES = 2                   # 구획마다 그림 칸 수
TITLE_MAX, SUMMARY_MAX, APP_MAX, VERSION_MAX, HEADING_MAX = 80, 240, 60, 30, 60
TEXT_MAX = 5000              # 구획 본문
LINE_MAX, LINES_MAX = 500, 20   # 순서와 알아 둘 점: 한 줄 길이, 줄 수
NOTE_MAX, CAPTION_MAX, TAGS_MAX = 500, 200, 4
IMAGE_MAX = 10 * 1024 * 1024
FORM_MAX = SECTIONS * IMAGES * IMAGE_MAX + 1024 * 1024   # 한 번에 보내는 양식 전체(server.do_POST 가 이보다 크면 받지 않는다)
NOTE_ID = re.compile(r"[0-9a-z][0-9a-z-]{0,63}")
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
IMG_NAME = re.compile(r"n-[0-9a-z-]{1,60}\.(png|jpg|webp|gif)")
IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
SIGNATURES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))

esc = html.escape
_lock = threading.Lock()


class NoteError(Exception):
    """사용자에게 그대로 보일 문장."""


def can_write(user: dict | None) -> bool:
    """안내를 쓰고 고치는 사람 = WorkBench 관리자(사용자 결정 2026-12-10, 협의체 입구와 같은 기준). 옛 whoami(wb_admin 없음)면 is_admin."""
    return bool(user and user.get("wb_admin", user.get("is_admin")))


def write_link(user: dict | None, cls: str = "") -> str:
    """누구나 보는 화면(메인 페이지 업데이트 안내 구역, LogBook 안내 페이지)의 작성 입구(2026-12-10 사용자 신고 '새로 작성이 없다').
    WorkBench 관리자면 눈에 띄는 링크, 누군지 모르면(쿠키 없음) 작은 '관리자 안내 쓰기'(일정 화면과 같은 방식), 관리자가 아니면 없음."""
    klass = f' class="{cls}"' if cls else ""
    if can_write(user):
        return f'<a{klass} href="/notes">업데이트 안내 쓰기</a>'
    if user is None:
        return f'<a{klass} href="/notes">관리자 안내 쓰기</a>'
    return ""


# ── 읽기 ────────────────────────────────────────────────────────────
def _valid(it) -> bool:
    return (isinstance(it, dict) and isinstance(it.get("id"), str) and NOTE_ID.fullmatch(it["id"]) is not None
            and isinstance(it.get("date"), str) and DAY_RE.fullmatch(it["date"]) is not None
            and isinstance(it.get("title"), str) and bool(it["title"].strip()))


def _read(folder: Path) -> list:
    """entries.json 의 items. 파일이 없으면 []. 있는데 못 읽으면 NoteError(그대로 덮어써 남의 글을 잃지 않게)."""
    path = folder / DATA_NAME
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise NoteError(f"안내 파일을 읽지 못했습니다({type(exc).__name__}). 잠시 뒤 다시 해 주세요.") from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):   # 모양이 틀린 파일을 빈 목록으로 보고 덮어쓰면 남의 글을 잃는다(Codex 검토)
        raise NoteError("안내 파일의 모양이 맞지 않아 저장하지 않았습니다. 관리자에게 알려 주세요.")
    return items


def load(folder: Path | None) -> list[dict]:
    """손으로 쓴 안내(파일 순서, 새 글이 앞). 모양이 틀린 항목과 겹친 id 는 뺀다. 폴더가 없거나 못 읽으면 []."""
    if folder is None:
        return []
    try:
        raw = _read(folder)
    except NoteError:
        return []
    out, seen = [], set()
    for it in raw:
        if _valid(it) and it["id"] not in seen:
            seen.add(it["id"])
            out.append(it)
    return out


def merge(git: list, manual: list) -> list:
    """git 글과 손글을 한 목록으로(아직 날짜 정렬 전). 같은 id 면 git 글만 남기고, 손글을 앞에 둔다 — 날짜로 안정 정렬하면
    같은 날 쓴 손글이 git 글 앞에 와서(보통 배포 뒤에 쓴다) 앱의 '안 본 안내' 셈(읽은 id 앞의 수)에서 빠지지 않는다(Codex 검토)."""
    ids = {it.get("id") for it in git if isinstance(it, dict)}
    return [it for it in manual if it.get("id") not in ids] + list(git)


def rev(item: dict | None) -> str:
    """안내의 판. 고치기 화면이 연 판과 저장 때의 판이 다르면 거절한다(두 사람이 같이 고칠 때 글과 그림을 잃지 않게)."""
    import hashlib

    return hashlib.sha1(json.dumps(item or {}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def get(folder: Path | None, note_id: str) -> dict | None:
    return next((it for it in load(folder) if it["id"] == note_id), None)


def image_path(folder: Path | None, name: str) -> tuple[Path, str] | None:
    """손글 그림 이름 → (파일, 종류). 이름 규칙에 맞고 그 폴더의 img 안에 있는 파일만."""
    m = IMG_NAME.fullmatch(name or "")
    if folder is None or m is None:
        return None
    base = (folder / "img").resolve()
    path = (base / name).resolve()
    if not path.is_file() or not path.is_relative_to(base):
        return None
    return path, IMG_TYPES[m.group(1)]


def wb_git(folder: Path | None) -> dict:
    """WorkBench git 안내(UpdateWeb/updates.json, 손글 폴더의 부모)에서 id, 태그 목록, App 이름. 못 읽으면 빈 값."""
    out = {"ids": set(), "tags": [], "apps": []}
    if folder is None:
        return out
    try:
        data = json.loads((folder.parent / "updates.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    if not isinstance(data, dict):
        return out
    apps: list[str] = []
    for e in data.get("entries") or [] if isinstance(data.get("entries"), list) else []:
        if isinstance(e, dict) and isinstance(e.get("id"), str):
            out["ids"].add(e["id"])
            app = str(e.get("app") or "").strip()
            if app and app not in apps:
                apps.append(app)
    tags = data.get("tagList")
    out["tags"] = [t.strip() for t in tags if isinstance(t, str) and 0 < len(t.strip()) <= 16][:200] if isinstance(tags, list) else []
    out["apps"] = apps
    return out


def git_ids(app: str, folder: Path | None) -> set[str]:
    if app == "wb":
        return wb_git(folder)["ids"]
    from . import lb_updates   # 늦게(lb_updates 가 이 파일을 가져온다)

    return {it["id"] for it in lb_updates.load_notes(manual=None)}


def writable(app: str, folder: Path | None) -> str:
    """쓸 수 있으면 "", 아니면 까닭. WorkBench 폴더는 부모(UpdateWeb)가 있어야 만든다(잘못 적은 경로에 폴더를 만들지 않게)."""
    if folder is None:
        return "portal.json 에 workbench_notes_dir 가 없어 WorkBench 안내를 쓸 수 없습니다."
    if app == "wb" and not folder.is_dir() and not folder.parent.is_dir():
        return f"WorkBench 안내 폴더를 찾지 못했습니다({folder.parent}). portal.json 의 workbench_notes_dir 를 확인해 주세요."
    return ""


# ── 양식 ────────────────────────────────────────────────────────────
def parse_form(content_type: str, raw: bytes) -> tuple[dict, dict]:
    """multipart/form-data → (글자 칸, {칸 이름: (파일 이름, 바이트)}). 그림 칸마다 이름이 달라(s1_img1 …) 칸째로 돌려준다."""
    from email.parser import BytesParser
    from email.policy import HTTP

    form: dict = {}
    files: dict = {}
    if not content_type.lower().startswith("multipart/form-data"):
        from urllib.parse import parse_qs

        return {k: v[0] for k, v in parse_qs(raw.decode("utf-8", errors="replace"), keep_blank_values=True).items()}, files
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + raw)
    if not msg.is_multipart():
        return form, files
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        data = part.get_payload(decode=True)
        data = data if isinstance(data, bytes) else b""
        filename = part.get_filename()
        if filename is not None:
            if filename or data:
                files.setdefault(name, (filename, data))
        elif name not in form:
            form[name] = data.decode("utf-8", errors="replace")
    return form, files


def sniff(data: bytes) -> str | None:
    for head, ext in SIGNATURES:
        if data.startswith(head):
            return ext
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _one_line(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _lines(text) -> list[str]:
    lines = [" ".join(t.split()) for t in str(text or "").splitlines() if t.strip()]
    if any(len(t) > LINE_MAX for t in lines):   # 조용히 자르지 않고 알린다(Codex 검토)
        raise NoteError(f"순서와 알아 둘 점은 한 줄에 {LINE_MAX}자까지 적을 수 있습니다.")
    return lines


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", str(text or "").replace("\r\n", "\n")) if p.strip()]


def build(app: str, form: dict, files: dict, old: dict | None, wb_tags: list[str] | None = None) -> dict:
    """양식 → 안내(글 모양은 그 페이지 모양). 새 그림은 {"_data", "_ext"} 를 달고 오고 save 가 파일로 쓴다.
    틀리면 NoteError. 그림 칸의 '기존 그림'(s1_src1 …)은 고치는 안내에 있던 이름만 받는다(남의 그림을 끌어오지 못하게)."""
    title = _one_line(form.get("title"), TITLE_MAX)
    day = str(form.get("date") or "").strip()
    if not title:
        raise NoteError("제목을 적어 주세요.")
    try:
        date.fromisoformat(day)
        if not DAY_RE.fullmatch(day):
            raise ValueError
    except ValueError:
        raise NoteError("날짜를 골라 주세요.") from None
    item: dict = {"id": old["id"] if old else "", "date": day, "title": title}
    if app == "lb":
        kind = str(form.get("kind") or "")
        if kind not in LB_KINDS:
            raise NoteError("종류를 골라 주세요.")
        item["kind"] = kind
    else:
        name = _one_line(form.get("app"), APP_MAX)
        if not name:
            raise NoteError("어느 App 의 안내인지 적어 주세요.")
        item["app"] = name
        version = _one_line(form.get("version"), VERSION_MAX)
        if version:
            item["version"] = version
        allowed = wb_tags or []
        tags = [t for t in allowed if form.get(f"tag_{allowed.index(t)}") == "1"]
        if len(tags) > TAGS_MAX:
            raise NoteError(f"태그는 {TAGS_MAX}개까지 고를 수 있습니다.")
        if tags:
            item["tags"] = tags
    summary = _one_line(form.get("summary"), SUMMARY_MAX)
    if summary:
        item["summary"] = summary
    old_srcs = {im.get("src") for s in (old or {}).get("sections") or [] for im in s.get("images") or [] if isinstance(im, dict)}
    sections = []
    for n in range(1, SECTIONS + 1):
        sec: dict = {}
        heading = _one_line(form.get(f"s{n}_heading"), HEADING_MAX)
        body = str(form.get(f"s{n}_body") or "")
        if len(body) > TEXT_MAX:
            raise NoteError(f"{n}번째 구획의 본문이 너무 깁니다({TEXT_MAX}자까지).")
        steps, points = _lines(form.get(f"s{n}_steps")), _lines(form.get(f"s{n}_points"))
        if len(steps) > LINES_MAX or len(points) > LINES_MAX:
            raise NoteError(f"{n}번째 구획의 순서와 알아 둘 점은 {LINES_MAX}줄까지 적을 수 있습니다.")
        note = _one_line(form.get(f"s{n}_note"), NOTE_MAX)
        images = []
        for k in range(1, IMAGES + 1):
            caption = _one_line(form.get(f"s{n}_cap{k}"), CAPTION_MAX)
            upload = files.get(f"s{n}_img{k}")
            src = str(form.get(f"s{n}_src{k}") or "")
            if upload and upload[1]:
                data = upload[1]
                if len(data) > IMAGE_MAX:
                    raise NoteError(f"그림은 한 장 {IMAGE_MAX // 1048576}MB 까지 올릴 수 있습니다.")
                ext = sniff(data)
                if ext is None:
                    raise NoteError("그림은 PNG, JPG, GIF, WEBP 만 올릴 수 있습니다.")
                images.append({"_data": data, "_ext": ext, "alt": caption or title, **({"caption": caption} if caption else {})})
            elif src and src in old_srcs and form.get(f"s{n}_del{k}") != "1":
                images.append({"src": src, "alt": caption or title, **({"caption": caption} if caption else {})})
        if heading:
            sec["heading"] = heading
        if _paragraphs(body):
            sec["body"] = _paragraphs(body)
        if steps:
            sec["steps"] = steps
        if images:
            sec["images"] = images
        if points:
            sec["points"] = points
        if note:
            sec["note"] = note
        if sec:
            sections.append({"id": f"s{len(sections) + 1}", **sec})
    item["sections"] = sections
    return item


def to_form(item: dict, wb_tags: list[str] | None = None) -> dict:
    """저장된 안내 → 양식 값(고치기 화면이 채울 값)."""
    values = {k: str(item.get(k) or "") for k in ("date", "title", "summary", "kind", "app", "version")}
    values["rev"] = rev(item)
    allowed = wb_tags or []
    for t in item.get("tags") or []:
        if t in allowed:
            values[f"tag_{allowed.index(t)}"] = "1"
    for n, s in enumerate((item.get("sections") or [])[:SECTIONS], start=1):
        values[f"s{n}_heading"] = str(s.get("heading") or "")
        values[f"s{n}_body"] = "\n\n".join(str(p) for p in s.get("body") or [])
        values[f"s{n}_steps"] = "\n".join(str(p) if isinstance(p, str) else str((p or {}).get("text") or "") for p in s.get("steps") or [])
        values[f"s{n}_points"] = "\n".join(str(p) for p in s.get("points") or [])
        values[f"s{n}_note"] = str(s.get("note") or "")
        for k, im in enumerate((s.get("images") or [])[:IMAGES], start=1):
            if isinstance(im, dict) and im.get("src"):
                values[f"s{n}_src{k}"] = str(im["src"])
                values[f"s{n}_cap{k}"] = str(im.get("caption") or "")
    return values


# ── 쓰기 ────────────────────────────────────────────────────────────
def _write(folder: Path, items: list) -> None:
    """새 파일에 다 쓴 뒤 바꿔 끼운다(읽는 쪽이 반쯤 쓴 파일을 보지 않게). Windows 는 읽는 중이면 잠깐 막혀 몇 번 다시 한다."""
    folder.mkdir(parents=True, exist_ok=True)
    data = {"_comment": "hitess.hd.com/notes 에서 관리자가 직접 쓴 업데이트 안내(계획 88). 손으로 고치지 말 것.", "items": items}
    tmp = folder / f".{DATA_NAME}.{os.getpid()}.{threading.get_ident()}.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for i in range(20):
        try:
            os.replace(tmp, folder / DATA_NAME)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    tmp.unlink(missing_ok=True)
    raise NoteError("안내 파일을 바꾸지 못했습니다. 잠시 뒤 다시 해 주세요.")


def _srcs(item: dict | None) -> set[str]:
    return {im["src"] for s in (item or {}).get("sections") or [] for im in s.get("images") or []
            if isinstance(im, dict) and isinstance(im.get("src"), str)}


def _new_id(day: str, used: set) -> str:
    """<날짜>-n<임의 6자>. 순번으로 매기면 지운 안내의 id 를 새 글이 다시 받아 옛 공유 주소와 게시판 연결이 남의 글을 가리킨다(Codex 검토)."""
    while True:
        nid = f"{day}-n{secrets.token_hex(3)}"
        if nid not in used:
            return nid


def save(app: str, folder: Path, item: dict, taken: set[str], seen_rev: str = "") -> dict:
    """새 안내(id 없음)는 맨 앞에 넣고, 있으면 그 자리에서 바꾼다. 새 그림을 쓰고, 빠진 옛 그림은 지운다. → 저장한 안내.
    taken = git 안내 id(새 id 가 겹치지 않게). seen_rev = 고치기 화면을 열 때의 판(다르면 NoteError)."""
    with _lock:
        items = _read(folder)
        ids = {it.get("id") for it in items if isinstance(it, dict)}
        old = next((it for it in items if isinstance(it, dict) and it.get("id") == item["id"]), None) if item["id"] else None
        if item["id"] and old is None:
            raise NoteError("없거나 지운 안내입니다.")
        if old is not None and seen_rev != rev(old):
            raise NoteError("이 안내를 연 뒤에 다른 사람이 먼저 고쳤습니다. 고치기 화면을 다시 열어 주세요(지금 적은 내용은 아래에 남아 있습니다).")
        if not item["id"]:
            item = {**item, "id": _new_id(item["date"], ids | taken)}
        written: list[Path] = []
        img_dir = folder / "img"
        try:
            for sec in item["sections"]:
                for im in sec.get("images") or []:
                    if "_data" in im:
                        img_dir.mkdir(parents=True, exist_ok=True)
                        name = f"n-{item['id'][:40]}-{secrets.token_hex(4)}.{im.pop('_ext')}"
                        (img_dir / name).write_bytes(im.pop("_data"))
                        written.append(img_dir / name)
                        im["src"] = name if app == "lb" else f"img/{name}"
                        # 키 순서를 src 먼저로(파일을 사람이 읽을 때)
                        im_sorted = {"src": im["src"], **{k: v for k, v in im.items() if k != "src"}}
                        im.clear()
                        im.update(im_sorted)
            if old is None:
                items.insert(0, item)
            else:
                items[items.index(old)] = item
            _write(folder, items)
        except Exception:
            for p in written:
                p.unlink(missing_ok=True)
            raise
        for src in _srcs(old) - _srcs(item):
            _remove_image(folder, src)
    return item


def delete(folder: Path, note_id: str, seen_rev: str | None = None) -> dict | None:
    """seen_rev 를 주면 지금 판과 같을 때만 지운다(오래 열어 둔 화면이 남이 고친 최신 글을 지우지 않게, Codex 검토)."""
    with _lock:
        items = _read(folder)
        old = next((it for it in items if isinstance(it, dict) and it.get("id") == note_id), None)
        if old is None:
            return None
        if seen_rev is not None and seen_rev != rev(old):
            raise NoteError("이 안내를 연 뒤에 다른 사람이 먼저 고쳤습니다. 고치기 화면을 다시 열어 확인한 뒤 지워 주세요.")
        items.remove(old)
        _write(folder, items)
        for src in _srcs(old):
            _remove_image(folder, src)
    return old


def _remove_image(folder: Path, src: str) -> None:
    found = image_path(folder, src.rsplit("/", 1)[-1])
    if found:
        try:
            found[0].unlink()
        except OSError:
            pass


def log(action: str, app: str, note: dict, user: dict, log_dir: Path = NOTES_DIR) -> None:
    """누가 무엇을 했는지(관리자 목록의 '마지막 고침'). 실패해도 저장은 그대로."""
    row = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "action": action, "app": app, "id": note["id"],
           "title": note.get("title", ""), "by": str(user.get("employee_id") or ""), "name": str(user.get("name") or "")}
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / LOG_NAME).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"WARNING: 안내 기록을 남기지 못했습니다({type(exc).__name__}: {exc})", flush=True)


def last_edits(log_dir: Path = NOTES_DIR) -> dict:
    """(app, id) → (이름, 시각) 마지막 저장."""
    out: dict = {}
    try:
        lines = (log_dir / LOG_NAME).read_text(encoding="utf-8").splitlines()[-5000:]
    except OSError:
        return out
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("action") in ("new", "edit"):
            out[(row.get("app"), row.get("id"))] = (str(row.get("name") or ""), str(row.get("at") or ""))
    return out


# ── 화면 ────────────────────────────────────────────────────────────
STYLE = """<style>
.mn-app{margin-top:32px}
.mn-app-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 20px;margin-bottom:10px}
.mn-app-head h2{font-size:18px}
.mn-app-head .acts{display:flex;flex-wrap:wrap;gap:8px}
.mn-list{list-style:none;margin:0;padding:0;background:var(--n-0);border:1px solid var(--n-200);border-radius:8px}
.mn-list li{display:grid;grid-template-columns:110px minmax(0,1fr) auto;align-items:center;gap:16px;padding:12px 16px}
.mn-list li + li{border-top:1px solid var(--n-200)}
.mn-list .d{font-family:var(--mono);font-size:13px;color:var(--n-600)}
.mn-list .t{display:block;font-size:15px;font-weight:600;color:var(--n-900)}
.mn-list .by{display:block;margin-top:2px;font-size:12.5px;color:var(--n-500)}
.mn-list .acts{display:flex;gap:6px}
.mn-none{padding:22px 18px;color:var(--n-600);background:var(--n-0);border:1px solid var(--n-200);border-radius:8px}
.mn-form{display:grid;gap:20px;margin-top:24px}
.mn-box{display:grid;gap:16px;padding:22px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.mn-box > h2{font-size:15px}
.mn-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:end}
.mn-grid .wide{grid-column:1 / -1}
.mn-form textarea{min-height:96px}
.mn-form textarea.tall{min-height:150px}
.mn-tagbox{display:grid;gap:6px;font-size:13px;font-weight:600;color:var(--n-700)}
.mn-tagbox .hint{margin-left:6px}
.mn-tags{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13.5px;font-weight:400;color:var(--n-700)}
.mn-tags label{display:inline-flex;align-items:center;gap:6px}
details.mn-box > summary{cursor:pointer;font-size:15px;font-weight:600;color:var(--n-800)}
details.mn-box[open] > summary{margin-bottom:4px}
.mn-imgs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.mn-img{display:grid;gap:8px;align-content:start;padding:12px;border:1px dashed var(--n-250);border-radius:8px}
.mn-img img{display:block;max-width:100%;max-height:160px;border:1px solid var(--n-200);border-radius:4px;background:var(--n-50)}
.mn-img .rm{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:400;color:var(--n-700)}
.mn-foot{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.mn-danger{margin-top:40px;padding-top:20px;border-top:1px solid var(--n-200)}
@media (max-width:760px){.mn-grid,.mn-imgs{grid-template-columns:1fr}.mn-list li{grid-template-columns:1fr;gap:6px}}
</style>"""

DONE_NOTES = {"new": "안내를 올렸습니다. 안내 페이지와 메인 페이지에 바로 보입니다.", "edit": "고친 내용을 저장했습니다.",
              "delete": "안내를 지웠습니다."}


def view_url(app: str, note_id: str) -> str:
    return f"{PUBLIC[app]}/{note_id}"


def _rows(app: str, items: list[dict], edits: dict) -> str:
    if not items:
        return '<p class="mn-none">직접 쓴 안내가 아직 없습니다.</p>'
    rows = []
    for it in items:
        who = edits.get((app, it["id"]))
        by = f'<span class="by">마지막 저장 {esc(who[0])} {esc(who[1])}</span>' if who and who[0] else ""
        rows.append(f'<li><span class="d">{esc(it["date"])}</span><span><span class="t">{esc(it["title"])}</span>{by}</span>'
                    f'<span class="acts"><a class="btn ghost" href="{view_url(app, it["id"])}" target="_blank" rel="noopener">보기</a>'
                    f'<a class="btn ghost" href="/notes/{app}/{esc(it["id"])}/edit">고치기</a></span></li>')
    return '<ol class="mn-list">' + "".join(rows) + "</ol>"


def list_page(user: dict, font: str, mine: dict[str, list[dict]], problems: dict[str, str], edits: dict, note: str = "") -> bytes:
    """/notes: 프로그램마다 손으로 쓴 안내 목록과 [새 안내 쓰기]."""
    from . import views

    parts = [STYLE, '<div class="page-head"><div><h1>업데이트 안내 쓰기</h1>'
             '<p class="lead">WorkBench 와 LogBook 업데이트 안내를 여기서 직접 쓰고 고칩니다. 저장하면 안내 페이지와 메인 페이지에 바로 '
             '보이고, 로그인 없이 누구나 읽습니다. 배포와 함께 git 으로 올린 안내는 목록에 없고 여기서 고칠 수 없습니다.</p></div></div>']
    if note:
        parts.append(f'<p class="done" role="status">{esc(note)}</p>')
    for app in ("wb", "lb"):
        name = APPS[app]
        problem = problems.get(app, "")
        new_btn = "" if problem else f'<a class="btn" href="/notes/new/{app}">{views.ICON_PLUS}새 안내 쓰기</a>'
        parts.append(f'<section class="mn-app" aria-labelledby="mn-{app}"><div class="mn-app-head"><h2 id="mn-{app}">{name} 안내</h2>'
                     f'<span class="acts"><a class="btn sub" href="{PUBLIC[app]}" target="_blank" rel="noopener">안내 페이지 열기</a>{new_btn}</span></div>')
        parts.append(f'<p class="err" role="alert">{esc(problem)}</p>' if problem else _rows(app, mine.get(app) or [], edits))
        parts.append("</section>")
    return views.shell("업데이트 안내 쓰기", "".join(parts), font, here="/notes", user=user)


def _input(label: str, name: str, value: str, *, kind: str = "text", hint: str = "", wide: bool = False,
           required: bool = False, maxlength: int = 0, extra: str = "") -> str:
    attrs = (" required" if required else "") + (f' maxlength="{maxlength}"' if maxlength else "") + extra
    tip = f'<span class="hint">{esc(hint)}</span>' if hint else ""
    cls = "field wide" if wide else "field"
    return f'<label class="{cls}">{esc(label)}{tip}<input type="{kind}" name="{name}" value="{esc(value)}"{attrs}></label>'


def _area(label: str, name: str, value: str, hint: str = "", tall: bool = False, maxlength: int = 0) -> str:
    tip = f'<span class="hint">{esc(hint)}</span>' if hint else ""
    cls = ' class="tall"' if tall else ""
    limit = f' maxlength="{maxlength}"' if maxlength else ""
    return f'<label class="field wide">{esc(label)}{tip}<textarea name="{name}"{cls}{limit}>{esc(value)}</textarea></label>'


def _image_slot(app: str, n: int, k: int, v: dict) -> str:
    src = v.get(f"s{n}_src{k}", "")
    cap = _input("그림 설명", f"s{n}_cap{k}", v.get(f"s{n}_cap{k}", ""), maxlength=CAPTION_MAX, hint="그림 아래에 보입니다")
    if src:
        name = src.rsplit("/", 1)[-1]
        now = (f'<input type="hidden" name="s{n}_src{k}" value="{esc(src)}">'
               f'<img src="/notes/img/{app}/{esc(name)}" alt="">'
               f'<label class="rm"><input type="checkbox" name="s{n}_del{k}" value="1"{" checked" if v.get(f"s{n}_del{k}") == "1" else ""}>이 그림 빼기</label>')
        pick = f'<label class="field">다른 그림으로 바꾸기<input type="file" name="s{n}_img{k}" accept="image/png,image/jpeg,image/gif,image/webp"></label>'
    else:
        now = ""
        pick = f'<label class="field">그림 {k}<input type="file" name="s{n}_img{k}" accept="image/png,image/jpeg,image/gif,image/webp"></label>'
    return f'<div class="mn-img">{now}{pick}{cap}</div>'


def _section_box(app: str, n: int, v: dict) -> str:
    filled = any(v.get(f"s{n}_{key}") for key in ("heading", "body", "steps", "points", "note", "src1", "src2"))
    inner = (f'<div class="mn-grid">'
             + _input("소제목", f"s{n}_heading", v.get(f"s{n}_heading", ""), wide=True, maxlength=HEADING_MAX,
                      hint="예: 어디서 여나, 화면 읽는 법, 알아 둘 점")
             + _area("본문", f"s{n}_body", v.get(f"s{n}_body", ""), "빈 줄로 문단을 나눕니다", tall=True, maxlength=TEXT_MAX)
             + _area("순서", f"s{n}_steps", v.get(f"s{n}_steps", ""), "한 줄에 한 단계. 번호가 붙어 보입니다")
             + f'<div class="wide mn-imgs">{"".join(_image_slot(app, n, k, v) for k in range(1, IMAGES + 1))}</div>'
             + _area("알아 둘 점", f"s{n}_points", v.get(f"s{n}_points", ""), "한 줄에 하나. 점 목록으로 보입니다")
             + _input("참고", f"s{n}_note", v.get(f"s{n}_note", ""), wide=True, maxlength=NOTE_MAX, hint="회색 상자 한 줄")
             + "</div>")
    if n == 1:
        return f'<fieldset class="mn-box"><h2>구획 1</h2>{inner}</fieldset>'
    return f'<details class="mn-box"{" open" if filled else ""}><summary>구획 {n}{"" if filled else " (필요할 때 펼쳐 쓰기)"}</summary>{inner}</details>'


def form_page(app: str, user: dict, font: str, values: dict | None = None, error: str = "", note_id: str = "",
              wb: dict | None = None) -> bytes:
    """새 안내(note_id 없음)와 고치기. 그림이 있어 늘 multipart 로 보낸다."""
    from . import views

    v = {k: str(val) for k, val in (values or {}).items() if isinstance(val, str)}
    v.setdefault("date", date.today().isoformat())
    name = APPS[app]
    editing = bool(note_id)
    if app == "lb":
        kinds = "".join(f'<option{" selected" if k == v.get("kind") else ""}>{esc(k)}</option>' for k in LB_KINDS)
        own = f'<label class="field">종류<select name="kind" required>{kinds}</select></label>'
    else:
        apps = "".join(f'<option value="{esc(a)}">' for a in (wb or {}).get("apps") or [])
        tags = (wb or {}).get("tags") or []
        boxes = "".join(f'<label><input type="checkbox" name="tag_{i}" value="1"{" checked" if v.get(f"tag_{i}") == "1" else ""}>{esc(t)}</label>'
                        for i, t in enumerate(tags))
        own = (_input("App", "app", v.get("app", ""), required=True, maxlength=APP_MAX, hint="안내 페이지 왼쪽 App 목록으로 묶입니다",
                      extra=' list="mn-apps"') + f'<datalist id="mn-apps">{apps}</datalist>'
               + _input("버전", "version", v.get("version", ""), maxlength=VERSION_MAX, hint="예: Studio 0.1.102 (선택)")
               + (f'<div class="mn-tagbox wide"><span>태그<span class="hint">{TAGS_MAX}개까지 (선택)</span></span><div class="mn-tags">{boxes}</div></div>' if tags else ""))
    head = ('<div class="mn-grid">'
            + _input("제목", "title", v.get("title", ""), wide=True, required=True, maxlength=TITLE_MAX)
            + _input("날짜", "date", v.get("date", ""), kind="date", required=True)
            + own
            + _input("한 줄 요약", "summary", v.get("summary", ""), wide=True, maxlength=SUMMARY_MAX,
                     hint="무엇이 좋아졌는지 한 문장. 목록과 메인 페이지에 보입니다")
            + "</div>")
    action = f"/notes/{app}/{esc(note_id)}/edit" if editing else f"/notes/new/{app}"
    keep_rev = f'<input type="hidden" name="rev" value="{esc(v.get("rev", ""))}">' if editing else ""
    title = f"{name} 안내 고치기" if editing else f"{name} 안내 쓰기"
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    view = (f'<a class="btn sub" href="{view_url(app, note_id)}" target="_blank" rel="noopener">안내 보기</a>' if editing else "")
    body = (STYLE + f'<p class="crumb"><a href="/notes">업데이트 안내 쓰기</a></p><h1>{title}</h1>'
            '<p class="lead">저장하면 바로 공개됩니다(로그인 없이 누구나 읽음). 공개하면 안 되는 내용과 실제 자료 화면은 넣지 마세요. '
            '구획은 보통 어디서 여나, 화면 읽는 법, 알아 둘 점 순서로 씁니다.</p>'
            f'<form class="mn-form" method="post" action="{action}" enctype="multipart/form-data">{err}{keep_rev}'
            f'<fieldset class="mn-box"><h2>기본</h2>{head}</fieldset>'
            + "".join(_section_box(app, n, v) for n in range(1, SECTIONS + 1))
            + f'<div class="mn-foot"><button class="btn" type="submit">{"저장" if editing else "올리기"}</button>{view}'
              f'<a class="btn sub" href="/notes">취소</a><span class="hint">그림은 한 장 {IMAGE_MAX // 1048576}MB 까지, PNG JPG GIF WEBP</span></div></form>')
    if editing:
        body += (f'<form class="mn-danger" method="post" action="/notes/{app}/{esc(note_id)}/delete" '
                 f'onsubmit="return confirm(\'이 안내를 지울까요? 안내 페이지에서 사라지고 되돌릴 수 없습니다.\')">{keep_rev}'
                 f'<button class="btn ghost" type="submit">안내 지우기</button></form>')
    return views.shell(title, body, font, here="/notes", user=user)
