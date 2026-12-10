# 86. Hi-TESS 일정 (메인 페이지 행사와 회의)

- 날짜: 2026-12-10
- 상태: 1단계 커밋, 푸시(`6cb841a` 2026-12-10, 계획 87 세션이 영상과 함께 올림). 같은 날 상세 화면 재구성 `0443bcb`, HTML 보기만 `5645d7a` 푸시. 145 는 `6cb841a` 까지 반영 확인(교류회 일정과 발표 HTML 등록됨), 뒤의 두 커밋은 Update 확인 안 함
- 관련: 77(메인 페이지), 83(문제 해결 사례, 같은 git 밖 저장 방식), 70(업데이트 안내)

## 왜

협의체, 설명회, 교육 같은 Hi-TESS 의 자리를 방문자가 메인 페이지에서 바로 확인하고, 끝난 자리의 내용 정리와 발표 자료를 한곳에서 보고 받게 한다.
지금은 발표 자료가 프로그램 안내 안의 '관련 자료'(portal.json materials, git 에 넣은 파일)로 흩어져 있고, 날짜와 내용 정리를 적을 곳이 없다.

## 결정 (2026-12-10 사용자)

- **누구나 본다.** 메인 페이지에 있으니 일정, 내용 정리, 자료 보기와 받기 모두 로그인 없이 연다(처음 제안은 자료를 회원만으로 했으나 사용자가 공개로 정함).
- 등록, 고치기, 자료 올리기와 빼기, 지우기는 **관리자**(whoami `is_admin`, LogBook LV3)만.
- 저장은 포털 자체(연구실 운영 회의와 잇지 않음). 연구실 운영 기록은 사번별 개인 보드라 메인 페이지가 한 사람의 보드에 묶이고, 내부 회의 메모와 방문자용 정리는 글이 다르다.

## 구현 (1단계)

| 곳 | 내용 |
|---|---|
| `backend/app/portal/events.py` | 저장(`Events`, SQLite `events`, `event_files`), 입력 확인(`validate`), 파일 확인(`check_file`), 화면(목록, 상세, 등록과 고치기), 메인 구역(`render_home`) |
| `server.py` | `/events`(목록, 종류 거르기 `?kind=`), `/events/<번호>`, `/events/files/<번호>`(`?download=1` 받기), 관리자 `/events/new`, `/events/<번호>/edit`, POST `edit`, `delete`, `files`, `files/<번호>/delete` |
| `page.html` | 04 일정 구역(업데이트 안내와 게시판 사이, 옅은 회청 바탕), 게시판 05, 주소 안내 06, 주소 행 `hitess.hd.com/events` |
| `views.py`, `SiteBar.jsx` | 사이트 메뉴에 '일정'(`/#events`) |
| 접속 통계 | `STATS_DOORS` 소통 › 일정(목록을 연 횟수) |

- 메인 구역: 다가오는 일정 3건(D-day, 오늘, 진행 중)과 지난 일정 3건. 끝나는 날(없으면 그날)이 오늘 이후면 다가오는 일정.
- 자료: 한 파일 100MB, 한 번에 10개, 양식 전체 201MB(`events.BODY_MAX`). PDF, HTML, 그림, 영상, 글은 바로 열고 나머지(PowerPoint, Excel, Word, 한글, zip, CSV)는 받기만.
- HTML 은 `/docs` 와 같은 `Content-Security-Policy: sandbox …` 로 다른 출처처럼 연다(쿠키와 다른 화면에 손대지 못함). SVG 는 받지 않는다.
- DRM: 확장자마다 앞 바이트를 본다(PDF 머리와 IRM 표지, Office 의 zip 머리, 옛 Office 의 `EncryptedPackage`, 글 파일의 NUL). 맞지 않으면 '잠기지 않은 파일로 올려 주세요'. 옛 Office(ppt, xls, doc, hwp)의 HHIDRMC 는 머리 모양을 몰라 못 거른다.
- 지우기와 자료 빼기는 표시만 한다(파일과 줄이 남아 DB 에서 되살릴 수 있다).
- 등록과 고치기 양식은 늘 multipart(내용 정리 2만 자가 urlencoded 64KB 한도를 넘어서).
- 읽기만 할 때는 DB 파일을 만들지 않는다(메인 페이지를 여는 시험이 저장소 안에 빈 DB 를 남기지 않게).

## 저장 위치와 백업

- 145 `backend/logs/portal/events.sqlite3` + `event-files/<일정 번호>/`. git 밖, MySQL 백업 밖(게시판 `board.sqlite3`, `board-files/` 와 같다).
- LogBook 은 공개 저장소라 행사 내용과 자료를 git 에 넣지 않는다.

## 남은 일

- 145 반영: `0443bcb`, `5645d7a` 를 Server Manager Update 로 올리고 `/events/1` 화면 확인. 새 `.env` 키 없음.
- 관련 자료(`materials`)의 행사 발표(협의체 11-23 발표 등)를 일정으로 옮길지 정하기. 옮기면 프로그램 안내에는 프로그램 소개 자료만 남는다.
- 포털 저장소(`board.sqlite3`, `events.sqlite3`, 파일 폴더) 백업 방법(지금은 없음).
- 하면 좋은 것: [Outlook 일정에 추가](.ics), 일정 화면 안 보기 창(지금은 새 탭).

## 상세 화면 재구성과 HTML 보기만 (2026-12-10)
- 사용자 지적('너무 멋이 없다')으로 상세 화면을 네이비 머리 면 + 발표 자료 카드로 바꿨다(`0443bcb`, 규칙은 DESIGN.md '일정 하나'). 첫 HTML 이나 PDF 가 카드로 올라가고, 방문자 목록에서는 빠진다. 내용 정리가 한 줄 소개와 같으면 한 번만 보인다.
- HTML 자료는 보기만(`5645d7a`, 사용자 결정): 다운로드 단추 없음, `?download=1` 도 sandbox 보기로, sandbox 에서 `allow-downloads` 뺌(`events.NO_DOWNLOAD_EXTS`). 브라우저의 '다른 이름으로 저장'은 막지 못한다.
- 교류회 발표(12-10)는 PresentationMaster `html/hitess-workshop` 을 자산을 모두 넣은 한 파일(60MB, 발표 메모 뺌)로 만들어 올렸다. 영상은 base64 로 넣고 열 때 Blob 으로 푼다(sandbox 의 opaque origin 에서도 됨). 영상 재생과 145 에서 여는 시간은 확인 안 함.
- 145 에 등록된 교류회 값은 시간 칸 `14:00`, 장소 칸 `17:00` 이라 새 화면에 '장소 17:00' 으로 보인다 → 관리자가 [고치기]로 바로잡을 것.

## 커밋 전 Codex 검토에서 남긴 것 (2026-12-10)
- 자료 쓰기가 중간에 실패하면(디스크 부족 등) 쓰다 만 파일이 `event-files/` 에 남을 수 있다(`events.py` 쓰기 직후에야 정리 목록에 넣음). 쓰기 전에 정리 목록에 넣으면 된다.
- 고치기 요청 사이에 다른 관리자가 그 일정을 지우면 저장되지 않았는데도 '고쳤다'로 넘어간다(`server._events_post` 가 `update()` 결과를 보지 않음). 드문 경우라 남겨 둠.
- 고친 것: 큰 자료(8MB 넘음)는 통째로 읽지 않고 구간만 보낸다(`STREAM_MIN`, 계획 87).
