"""게시판 답변 초안 API(2026-12-09, 계획 85). Claude Code 명령(/board-reply)이 글을 읽고 답변 초안을 넣는 통로.

왜 이렇게:
- 메일은 보내지 않는다. 초안만 저장하고, 관리자가 글 화면에서 고치고 참조를 고른 뒤 [답변 등록]으로 보낸다(D2).
- 본인 확인은 backend\\.env 의 HITESS_BOARD_TOKEN 하나(D3). 없거나 짧으면 API 가 꺼진다(404). 환경 변수가 있으면 그것이 먼저다.
  LogBook 로그인(사번만)을 쓰지 않는 것은 사번만 알면 누구나 초안을 넣게 되기 때문이다. 이 토큰으로는 읽기와 초안 저장만 된다.
- 응답에 사번은 싣지 않는다(이름과 부서만). 답변자는 화면과 같이 'Hi-TESS' 로만 보인다.
- .env 는 요청마다 읽는다(작은 파일). 토큰을 바꾸면 Portal 을 다시 켜지 않아도 바로 바뀐다.
- 3단계(업데이트 안내 연결): GET /api/board/notes 와 POST /api/board/posts/<번호>/notes. 기록은 78 과 같은 note_links,
  메일은 보내지 않는다(2026-12-04 결정). 화면의 연결 칸은 note_linkers 사번만이지만 토큰은 그 사람(개발자)의 손이라 같은 권한으로 본다.
"""
from __future__ import annotations

import hmac
import os
from pathlib import Path

from . import board as board_mod
from .mailer import ENV_FILE

ENV_KEY = "HITESS_BOARD_TOKEN"
TOKEN_MIN = 24                  # 이보다 짧은 값은 켜지 않는다(추측하기 쉬운 값 방지)
LIST_LIMIT = 100
NOTE_LIMIT = 30                 # 안내 목록은 최근 것만(연결은 보통 방금 쓴 안내)
API_ACTOR = "claude"            # API 로 연결한 기록의 linked_by(사번 자리, 화면에는 안 보임)


def load_token(path: Path = ENV_FILE, environ: dict | None = None) -> str:
    env = os.environ if environ is None else environ
    value = str(env.get(ENV_KEY) or "").strip()
    if not value:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lines = []
        for line in lines:
            key, sep, raw = line.strip().partition("=")
            if sep and key.strip() == ENV_KEY:
                raw = raw.strip()
                if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                    raw = raw[1:-1]
                value = raw.strip()
    return value if len(value) >= TOKEN_MIN else ""


def authorized(header: str | None, token: str) -> bool:
    """Authorization: Bearer <토큰> 이 맞는지(시간이 새지 않게 비교)."""
    scheme, _, given = str(header or "").strip().partition(" ")
    return bool(token) and scheme.lower() == "bearer" and hmac.compare_digest(given.strip().encode(), token.encode())


def list_rows(rows: list[dict]) -> list[dict]:
    return [{"id": r["id"], "title": r["title"], "target": r["target"], "status": r["status"], "created_at": r["created_at"],
             "author_name": r["author_name"], "author_department": r["author_department"],
             "replies": int(r.get("reply_count") or 0), "last_reply_at": r.get("last_reply_at") or "",
             "last_from_hitess": bool(r.get("last_dev")), "has_draft": bool(r.get("has_draft"))} for r in rows]


def post_detail(store: board_mod.Board, post: dict, link: str) -> dict:
    """글 하나: 본문, 대화(답변자는 Hi-TESS 또는 작성자), 그림 수, 연결된 업데이트 안내, 지금 초안."""
    files = store.files(post["id"])
    pics: dict = {}
    docs: dict = {}
    for f in files:
        if board_mod.is_image(f["mime"]):
            pics[f["reply_id"]] = pics.get(f["reply_id"], 0) + 1
        else:                    # PDF, CSV(2026-12-11)는 이름으로. 내용은 게시판에서 본다
            docs.setdefault(f["reply_id"], []).append(f["name"])
    talk = [{"kind": r["kind"], "from": board_mod.ANSWER_NAME if r["is_dev"] else "작성자", "created_at": r["created_at"],
             "content": r["content"], "images": pics.get(r["id"], 0) if r["id"] else 0,
             "files": docs.get(r["id"], []) if r["id"] else []} for r in store.replies(post["id"])]
    notes = [{"app": n.get("app", ""), "title": n.get("title", ""), "date": n.get("date", ""), "path": n.get("path", "")}
             for n in store.note_links(post["id"])]
    draft = store.draft(post["id"])
    return {"id": post["id"], "title": post["title"], "target": post["target"], "status": post["status"],
            "created_at": post["created_at"], "author_name": post["author_name"], "author_department": post["author_department"],
            "content": post["content"], "images": pics.get(None, 0), "files": docs.get(None, []), "link": link, "replies": talk, "notes": notes,
            "draft": {"content": draft["content"], "saved_at": draft["saved_at"]} if draft else None}
