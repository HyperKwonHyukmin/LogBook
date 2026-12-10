"""70 업데이트 안내(Update Note) — 바뀐 사용법을 사용자에게 알리는 글. 한 건마다 공유 주소 /update-notes/<id>.

WorkBench 의 '업데이트 안내'(/updates, UpdateWeb/updates.json)를 본떴다. 내용은 app/update_notes/notes.json
(새 안내가 맨 앞), 그림은 같은 폴더 img/. 작성 화면은 없다 — 파일을 고쳐 커밋하고 145 Update(프런트 빌드 불필요).
개발 기록인 업데이트 이력(46, changelog.json, LV3)과 다르다: 이것은 로그인한 사람 누구나 읽는다.
2026-12-07 부터 글은 메인 페이지 공개 페이지(80 /lbupdates, portal/lb_updates.py, 로그인 없음)가 그린다. 앱은 목록 API 만 쓴다
(안 본 안내 숫자, 관리 화면). 한 건 API 는 앱이 더 부르지 않는다.
그림은 <img> 가 Bearer 토큰을 못 보내므로 로그인 없이 준다(안내용 화면 그림뿐이다).
"""
import json
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from .. import models
from ..dependencies import require_auth
from ..portal import manual_notes   # 표준 라이브러리만 쓰는 파일(포털 서버를 띄우지 않는다)

router = APIRouter(tags=["update-notes"])

ROOT = Path(__file__).resolve().parent.parent / "update_notes"
DATA = ROOT / "notes.json"
IMG_DIR = ROOT / "img"

NOTE_ID = re.compile(r"^[0-9a-z][0-9a-z-]{0,63}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IMG_NAME = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_-]{0,80}\.(png|jpg|jpeg|webp|gif)$")
LIST_FIELDS = ("id", "date", "kind", "title", "summary")


def load_notes(path: Path = DATA) -> list[dict]:
    """형식이 맞는 안내만, 날짜 최근 순(같은 날은 파일 순서). id 가 겹치면 앞의 것.
    notes.json 을 읽을 때는 관리자가 직접 쓴 안내(계획 88, hitess.hd.com/notes)도 뒤에 붙인다 — 안 본 안내 숫자에 들어가게."""
    try:
        items = json.loads(path.read_text(encoding="utf-8")).get("items") or []
    except (OSError, ValueError):
        items = []
    if not isinstance(items, list):
        items = []
    if path == DATA:
        items = manual_notes.merge(items, manual_notes.load(manual_notes.NOTES_DIR))
    out, seen = [], set()
    for it in items:
        if not isinstance(it, dict):
            continue
        nid, date, title = it.get("id"), it.get("date"), it.get("title")
        if not (isinstance(nid, str) and NOTE_ID.match(nid) and isinstance(date, str) and DATE.match(date)
                and isinstance(title, str) and title.strip()) or nid in seen:
            continue
        seen.add(nid)
        out.append(it)
    return sorted(out, key=lambda x: x["date"], reverse=True)


@router.get("/api/update-notes")
def list_notes(user: models.User = Depends(require_auth)):
    return {"items": [{k: it.get(k) for k in LIST_FIELDS} for it in load_notes()]}


@router.get("/api/update-notes/img/{name}")
def note_image(name: str):
    if not IMG_NAME.match(name):
        raise HTTPException(status_code=404, detail="not_found")
    path = (IMG_DIR / name).resolve()
    if not path.is_file() or not path.is_relative_to(IMG_DIR.resolve()):
        raise HTTPException(status_code=404, detail="not_found")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/update-notes/{note_id}")
def get_note(note_id: str, user: models.User = Depends(require_auth)):
    for it in load_notes():
        if it["id"] == note_id:
            return it
    raise HTTPException(status_code=404, detail="note_not_found")
