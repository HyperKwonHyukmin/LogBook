# 88 업데이트 안내 직접 쓰기

상태: 구현(2026-12-10, 커밋 전, 145 미반영). 사용자 요청: "HiTESS 업데이트 안내에 다른 관리자가 수동으로도 작성하여 업데이트 할수 있도록 해줘".

## 정한 것(2026-12-10 사용자 결정)
- 범위: WorkBench 와 LogBook 안내 둘 다, `hitess.hd.com/notes` 한 곳에서 쓴다.
- 고치는 범위: 손으로 쓴 글만. git 으로 올린 안내(notes.json, updates.json)는 읽기만(Claude 가 커밋으로 관리).
- 쓰는 사람: WorkBench 관리자(whoami `wb_admin`, 옛 whoami 면 `is_admin`). 협의체 입구와 같은 기준, LogBook LV3 만으로는 못 쓴다.

## 무엇
- `/notes`: 두 프로그램의 직접 쓴 안내 목록(마지막 저장한 사람과 시각), [새 안내 쓰기], [안내 페이지 열기], 줄마다 [보기] [고치기].
- `/notes/new/<wb|lb>`, `/notes/<wb|lb>/<id>/edit`: 기본(제목, 날짜, 한 줄 요약, LogBook 은 종류, WorkBench 는 App, 버전, 태그) + 구획 4칸(소제목, 본문, 순서, 그림 2장과 설명, 알아 둘 점, 참고). 구획 2~4 는 접어 둔다. 비운 구획은 버린다. 고치기 화면 맨 아래 [안내 지우기].
- 저장하면 바로 공개(로그인 없이 누구나). 임시 저장과 미리 보기는 없다(필요해지면 따로).
- 들어가는 길: 연구실 전용 첫 화면 '관리자 전용'의 '업데이트 안내 쓰기', LogBook 안내 페이지 머리의 '안내 쓰기'와 직접 쓴 안내의 [고치기](WorkBench 관리자에게만).

## 데이터
- LogBook 글: 이 저장소 `backend/logs/portal/notes/entries.json`(items) + `img/`(git 밖, MySQL 백업 밖).
- WorkBench 글: `portal.json` `workbench_notes_dir` = 145 WorkBench 백엔드 `UpdateWeb/manual/`(그 저장소 .gitignore). 부모 `UpdateWeb` 가 없으면 쓰지 않고 목록에 까닭을 보인다.
- 글 모양은 각 페이지 모양 그대로(LogBook = 계획 70 모양, WorkBench = updates.json 모양, 구획 id `s1`…). 새 id 는 `<날짜>-n<임의 6자>`(순번이면 지운 안내의 주소를 새 글이 다시 받는다, Codex 검토), 고쳐도 id 는 그대로(공유 주소 유지).
- 그림 이름은 `n-` 로 시작. LogBook 은 `/lbupdates/img/<이름>`, WorkBench 는 `img/<이름>`(그 서버가 UpdateWeb/img 에 없으면 manual/img 에서 찾는다). 직접 쓴 그림은 절반 폭으로 줄이지 않는다(1배 캡처로 본다). 종류는 파일 앞 바이트(PNG, JPG, GIF, WEBP), 한 장 10MB.
- 누가 무엇을 했는지: `backend/logs/portal/notes/log.jsonl`(사번과 이름). entries.json 은 공개 페이지가 그대로 내보내므로 사번을 싣지 않는다.
- 합쳐 읽는 곳: `lb_updates.load_notes`(공개 페이지), `server.load_lb_notes`(메인 페이지 목록, 게시판 안내 연결), `routers/update_notes.load_notes`(앱의 안 본 안내 숫자), WorkBench `updates_web._load_data`(페이지, 메인 페이지 목록, 앱 안 안내 줄). 같은 id 면 git 글이 이기고, 같은 날짜면 손글이 앞(`manual_notes.merge`, 앱의 '안 본 안내' 셈이 읽은 id 앞의 수라 같은 날 쓴 손글을 놓치지 않게).

## 한계
- 손글에는 WorkBench `programs`(App 분류 키)가 없어 WorkBench 통계의 'App 사용자 가운데 본 사람'을 세지 못한다(조회 수는 센다).
- 단계 하나마다 그림을 붙이는 모양(LogBook `steps[{text, image}]`)과 `facts` 표는 쓰지 않는다. 그림은 구획마다 2장.

## 안전
- POST 는 본문(최대 81MB)을 읽기 전에 쿠키로 WorkBench 관리자인지 본다(일정과 같은 까닭). 같은 출처 검사는 다른 양식과 같다.
- 고치기 화면은 연 시점의 판(`rev`, 글 내용의 해시)을 같이 보내고, 저장 때 판이 다르면 거절한다(두 사람이 같이 고칠 때 글과 그림을 잃지 않게, Codex 검토).
- 저장 파일을 못 읽으면 덮어쓰지 않고 오류로 멈춘다(남의 글을 잃지 않게). 새 파일에 쓰고 바꿔 끼운다(Windows 에서 읽는 중이면 몇 번 다시).
- 글은 두 페이지 모두 이스케이프해서 그린다(LogBook 서버 그리기, WorkBench textContent).

## 145 반영
1. LogBook 과 WorkBench 둘 다 커밋, 푸시 → 145 서버 콘솔에서 두 서버 Update. 설정 손댈 것 없음(`workbench_notes_dir` 는 portal.json 에 들어 있음).
2. Portal 은 Update 로 같이 다시 뜬다. WorkBench 안내 페이지는 9091 재시작 뒤 손글을 읽는다.

## 시험
- LogBook `tests/test_portal_notes_88.py`(권한, LogBook 쓰기와 보기와 고치기와 지우기, 오류 때 값 유지, WorkBench 폴더 쓰기, 폴더 없음, git 글 우선과 깨진 파일 보호, 앱 목록 API, 관리자 메뉴).
- WorkBench `tests/test_updates_web.py` 두 개(손글 합치기와 그림, 깨진 손글 파일).
