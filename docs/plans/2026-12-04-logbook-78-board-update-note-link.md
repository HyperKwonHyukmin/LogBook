# 78 게시판 답변과 업데이트 안내 연결

작성 2026-12-04, 상태: **1단계 구현**(2026-12-04, 커밋 전), 관련: 70(업데이트 안내), 77(Hi-TESS 메인 페이지, 사용자 게시판)

## 배경
사용자 요청(2026-12-04): "사용자 게시판의 내용에 댓글을 달면 사용자에게 자동으로 메일로 넘어가는데, 이 내용이 수정사항이기 때문에 업데이트 안내로 연동되게 하고 싶다."

지금 상태:
- 관리자가 게시판 글에 답변하거나 상태를 바꾸면 작성자에게 메일이 간다(77, `server._notify_author` → `mailer.answer_mail`). 답변은 누가 했든 'Hi-TESS'로 보인다.
- 업데이트 안내는 **두 곳**에 따로 있다.
  - WorkBench: WorkBench 저장소의 `updates.json`, 화면 9091 `/updates/<id>`, 짧은 주소 `hitess.hd.com/wbupdates/<id>`. 메인 페이지 '03 업데이트 안내'가 60초마다 읽어 최근 5건을 보인다(`server.parse_updates`).
  - LogBook: 이 저장소의 `backend/app/update_notes/notes.json`(70), 화면 `/update-notes/<id>`(LogBook 로그인 필요).
- 게시판 글의 대상은 WorkBench, LogBook, Hi-TESS 전체, 기타. WorkBench User Requests 를 대신하므로 WorkBench 글이 많다.

## 목표
요청한 사람이 "고쳤습니다" 메일에서 바로 무엇이 어떻게 바뀌었는지 안내 글로 간다. 게시판 글 화면에도 반영된 안내가 남아, '저도 같은 문제'를 누른 사람과 나중에 같은 글을 찾은 사람도 본다.

## 결정
| | 내용 | 이유 |
|---|---|---|
| D1 | 답변을 안내로 옮겨 적지 않는다. 이미 있는 안내를 게시판 글에 **연결**한다 | 아래 '일부러 뺀 것' 1번 |
| D2 | 연결 기록은 게시판 쪽(`board.sqlite3` 새 표)에 둔다. 안내 파일(`notes.json`, WorkBench `updates.json`)은 고치지 않는다 | WorkBench 안내는 다른 저장소이고, 145 에서 git 추적 파일을 쓰면 다음 Update(git pull)가 멈춘다 |
| D3 | 연결은 관리자(LV3)만, 두 자리에서: 답변 칸의 선택 칸, 글 화면의 [안내 연결] | 고친 직후 답변하며 연결하는 경우와, 안내를 나중에 쓰는 경우가 둘 다 있다 |
| D4 | 답변과 함께 연결하면 그 답변 메일에 안내 카드를 넣는다(메일 한 통). 답변 없이 나중에 연결하면 짧은 메일 한 통을 보낸다 | 안내는 보통 배포 뒤에 써서, 답변보다 늦게 나온다 |
| D5 | 연결해도 상태는 바꾸지 않고, '완료'로 바꿀 때 연결이 없어도 막지 않는다 | 작은 고침은 안내를 쓰지 않는다(70 규칙: 사용 방법이 바뀐 기능만) |

## 무엇

### 저장(`portal/board.py`)
```sql
CREATE TABLE IF NOT EXISTS note_links (
    request_id INTEGER NOT NULL REFERENCES requests(id),
    source TEXT NOT NULL,            -- 'wb' WorkBench, 'lb' LogBook
    note_id TEXT NOT NULL,
    title TEXT NOT NULL,             -- 연결할 때의 제목(안내가 빠지거나 9091 이 꺼져도 글 화면에 남게)
    date TEXT NOT NULL DEFAULT '',
    reply_id INTEGER,                -- 함께 남긴 답변(따로 연결했으면 NULL)
    linked_by TEXT NOT NULL,
    linked_at TEXT NOT NULL,
    removed_at TEXT,                 -- 연결 풀기는 표시만(다시 연결하면 비운다)
    PRIMARY KEY (request_id, source, note_id)
);
```
- 함수: `link_note`(새로 연결이면 True, 이미 있으면 False), `unlink_note`, `note_links(request_id)`.
- 옛 `board.sqlite3` 에는 시작할 때 표가 저절로 생긴다(`SCHEMA` 의 `IF NOT EXISTS`, 기존 칸 더하기와 같은 방식).
- 연결은 대화(`replies`)에 넣지 않는다. 그래서 '답변 기다림' 판정(`WAITING_SQL`)은 바뀌지 않는다.

### 고를 수 있는 안내 목록
- WorkBench: 이미 읽고 있는 `updates.json` 에서 선택 칸용으로 최근 30건(id, date, title, app)을 따로 남긴다. 지금 `parse_updates` 는 화면용 5건만 남긴다.
- LogBook: 같은 저장소의 `notes.json` 을 Portal 이 직접 읽는다. `routers/update_notes.load_notes` 를 import 하지 않고 Portal 쪽에 작은 읽기 함수를 둔다(routers 를 가져오면 FastAPI, SQLAlchemy 까지 따라와 Portal 시작이 느려지고 WMI 멈춤의 영향을 받는다, 전역 CLAUDE.md).
- 저장할 때 고른 id 가 지금 목록에 있는지 확인한다(잘못된 값 막기). 9091 이 꺼져 WorkBench 목록이 비면 선택 칸에 "지금은 WorkBench 안내를 불러오지 못했습니다"를 보이고 LogBook 안내만 고르게 한다.
- 안내 제목은 남의 서버 값이라 화면과 메일에 넣을 때 이스케이프한다(지금 `render_updates` 와 같이).

### 링크 주소
- WorkBench: `http://hitess.hd.com/wbupdates/<id>`(메인 페이지 목록과 같은 길).
- LogBook: `http://hitess.hd.com/logbook/update-notes/<id>`(짧은 주소 넘기기가 뒤 경로를 붙여 9095 로 보낸다, `server.target_url`). LogBook 안내는 LogBook 로그인이 필요하지만 사내 PC 는 Windows 자동 로그인으로 들어간다.
- 호스트 이름은 `config.hosts[0]`(지금 `_board_link` 와 같다).

### 화면(`portal/views.py`)
- 답변 칸(관리자만): 상태 고르기 옆에 '반영한 업데이트 안내' 선택 칸, 기본 '없음'. 묶음 두 개('WorkBench 업데이트 안내', 'LogBook 업데이트 안내'), 글 대상이 LogBook 이면 LogBook 묶음을 위에. 항목은 '2026-12-03 제목'. 입력 오류로 다시 그릴 때 고른 값을 유지한다.
- 글 화면 제목 아래(누구나): 연결이 있으면 '반영된 업데이트 안내' 줄, 항목마다 링크(프로그램 이름, 날짜, 제목). 관리자에게는 항목 옆 [연결 풀기]와 접힌 [안내 연결] 작은 폼.
- 화면 문구는 가운뎃점과 em dash 를 쓰지 않는다.

### 메일(`portal/mailer.py`)
- `answer_mail` 에 `notes=[{source, title, date, url}]` 인자를 더해, 본문 아래 '이 요청이 반영된 업데이트 안내' 카드(제목이 링크)를 넣는다.
- 새 `note_link_mail`: 제목 `[Hi-TESS 게시판] 요청하신 글에 업데이트 안내가 연결됐습니다: <글 제목>`, 본문은 안내 카드와 게시판 글 링크뿐.
- 보내는 규칙은 지금과 같다: 작성자 사번으로 주소록을 찾아 보내고, 자기 글이면 보내지 않는다. 같은 안내를 풀었다 다시 연결하면 다시 보내지 않는다(`link_note` 가 False). 연결 풀기는 메일을 보내지 않는다.

### 시험(`tests/test_portal.py`, `tests/test_portal_mail.py`)
- 관리자만 연결하고 풀 수 있다(일반 회원 403).
- 목록에 없는 id 는 거절한다. 9091 목록이 비어도 LogBook 안내는 연결된다.
- 답변과 함께 연결하면 메일 한 통에 안내 카드가 들어간다(두 통이 아니다).
- 나중에 연결하면 짧은 메일 한 통, 같은 안내를 다시 연결하면 보내지 않는다.
- 연결을 풀면 글 화면에서 빠진다.
- 옛 `board.sqlite3` 에 표가 저절로 생긴다.
- 안내 제목의 `<script>` 가 화면과 메일에서 이스케이프된다.

## 단계
1. **1단계(이번)**: 위 전부. Portal 만 바뀌므로 145 Update 뒤 Portal 이 다시 뜨면 반영된다(`server_manager.py` 는 안 바꿈).
2. 2단계(써 보고 필요하면): 게시판 목록에서 연결이 있는 글에 '안내' 표시, 안내 화면 쪽에서 반영한 게시판 글로 가는 역방향 링크(WorkBench 저장소도 고쳐야 함).

## 일부러 뺀 것
1. **답변 글로 안내를 자동으로 만들기.**
   - 업데이트 안내는 사용 방법이 바뀐 기능만, 캡처와 함께 쓴다(70 '새 안내 쓰는 법'). 게시판 답변은 대부분 "고쳤습니다, 다시 해 보세요" 같은 버그 고침이라 안내감이 아니다.
   - `notes.json` 은 git 이 추적하고 145 는 git pull 로 받는다. 145 에서 이 파일을 쓰면 다음 Update 가 충돌로 멈춘다.
   - WorkBench 안내는 WorkBench 저장소에 있다.
2. **안내 쪽에 게시판 번호 적기**(`notes.json` 의 `board` 칸): 두 저장소의 형식과 화면을 고쳐야 하고, 안내를 쓸 때 글 번호를 찾아 적어야 해서 잊기 쉽다. 답변을 다는 자리에서 고르는 편이 자연스럽다.
3. **연결하면 상태를 자동으로 '완료'**: 안내가 먼저 나가고 작성자 확인은 나중일 수 있다(D5).

## 배포 뒤 확인할 것
- 145 에서 다른 사번의 글에 안내를 연결한 답변을 달아, 작성자 메일의 링크가 열리는지(WorkBench 안내, LogBook 안내 둘 다). 자기 글에는 메일이 가지 않으므로 다른 사번 글이 필요하다(77 남은 일과 같이).
- 나중에 연결했을 때 짧은 메일이 한 통만 가는지.

## 실제 구현(2026-12-04, 사용자 결정으로 계획과 달라진 점)
- **연결할 수 있는 사람**: 관리자(LV3) 전체가 아니라 `portal.json` `board.note_linkers` 에 적은 사번만(지금 A476854 한 명, 사용자 지시 "이 버튼은 나만"). 다른 관리자에게는 연결 칸이 안 보이고 POST 는 403. 사번을 더하려면 이 목록에 넣는다(Portal 재시작 없이 반영).
- **연결 자리는 글 화면 옆 칸 하나**: '업데이트 안내 연결' 칸에서 안내를 골라 [안내 연결], 연결된 것은 [풀기]. 답변 칸의 선택 칸(D3 앞쪽)은 만들지 않았다 — 답변과 연결을 따로 해도 메일이 한 통씩이라 불편이 작고, 답변 칸이 복잡해진다.
- **메일 없음**(2026-12-04 사용자 결정, D4 뒤집음): 연결해도 메일을 보내지 않는다. 처음에는 연결 메일(`note_link_mail`)을 만들었다가 같은 날 뺐다. 요청한 분은 게시판 답변 메일로 알고, 글을 열면 [업데이트 안내에서 확인] 단추가 보인다. 안내를 알릴 일이 있으면 답변에 적는다.
- **글 화면**: 연결이 있으면 제목 아래에 '업데이트 안내에 반영된 요청입니다' 띠와 [업데이트 안내에서 확인] 단추(모든 회원에게). 목록에는 '업데이트 안내 있음' 표시(2단계 앞부분을 같이 함).
- **함께 한 것**: 관리자 옆 칸 맨 위 '처리 상태' 칸(상태만 바꾸기, 같은 상태를 고르면 안내 문구). 답변 칸의 상태 선택은 그대로 둔다.
- 시험: `tests/test_portal.py` `test_board_note_link_only_linker_and_button`, `test_board_side_status_change`.

## 정할 것(구현 전 기록, 위 '실제 구현'으로 정리됨)
1. D1 연결 방식. 추천: 연결. 원하신 것이 '답변 내용이 그대로 안내 글이 되는 것'이라면 '일부러 뺀 것' 1번 이유로 권하지 않는다.
2. D4 나중에 연결할 때 메일. 추천: 보낸다(한 통). 안내가 늦게 나오는 경우가 많아, 이것이 없으면 작성자는 안내가 생긴 것을 모른다.
