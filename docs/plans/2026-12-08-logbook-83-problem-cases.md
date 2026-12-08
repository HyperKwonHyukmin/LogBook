# LogBook 83 — Hi-TESS 문제 해결 사례(/cases)

> 상태: 1단계 구현(2026-12-08). 지금은 관리자만 공개. 남은 것: 145 반영, 공개 범위 넓히기(요청 때), 사례 추가.
> 관련: 77(메인 페이지), 70(업데이트 안내 공개 페이지, 같은 틀)

## 1. 무엇을, 왜
Hi-TESS 해석으로 현장 문제(사고, 손상)의 원인을 찾고 고친 사례를 메인 페이지(hitess.hd.com)의 한 화면에 모은다.
첫 사례는 4289호선 래싱브리지 No.07 탑재 중 구조손상 원인분석(2026-12-07 보고).

- 원자료(보고서, 모델, 영상)는 LogBook 자료로 보관하고(사용자가 직접 올림), 이 화면은 보여 주는 요약이다.
- LogBook 이 아니라 메인 페이지에 두는 이유: 자료 창고가 아니라 이야기(문제, 원인, 조치, 효과)를 보여 주는 용도이고, 영상 재생과 사례별 같은 틀이 필요하다.

## 2. 결정(2026-12-08 사용자)
- 위치와 이름: `/cases`(목록), `/cases/<id>`(사례), 이름 '문제 해결 사례'('RCA' 같은 약어 대신 기능 그대로).
- 공개 범위: 처음에는 'HD현대중공업 회원만'으로 정했다가 같은 날 **관리자만**으로 바꿈. 넓힐 때는 다시 요청한다.
  - 관리자 = 메인 페이지 whoami 의 `is_admin`(LogBook LV3, 게시판에서 '관리자'로 보이는 사람). WorkBench 관리자(`wb_admin`)만으로는 열리지 않는다.
  - 넓히는 곳은 `server._cases` 의 관문 한 줄. 회사로 거르려면 whoami 가 회사 값을 넘겨야 한다(지금은 안 넘김, `wb_users.WbUser` 에 company 없음. WorkBench 회원 표에는 company 칸이 있고 값은 'HD 현대중공업' 처럼 자유 입력).
- 메인 페이지 첫 화면에는 링크를 두지 않는다(관리자만 열리는 링크를 모두에게 보이지 않게). 메뉴 링크는 메인 페이지의 다른 화면(게시판, 연구실 등) 위쪽 바에 관리자에게만.

## 3. 구현
- `backend/app/portal/cases.py`: 사례 읽기(`load_cases`), 파일 찾기(`case_file`, 사례 폴더 밖과 이름 규칙 밖은 거절), 화면 그리기(`render`). 틀과 STYLE 은 `lb_updates.py`(LogBook 업데이트 안내)를 같이 쓴다.
- 사례 하나의 순서: 머리(날짜, 호선, 대상, 제목, 요약) → [LogBook 원자료 열기] → 결과 수치 띠(이전 → 이후, 바뀐 정도) → 해석 영상 → 구역들(무슨 일이 있었나, 원인, 개선, Hi-TESS 가 한 일, 재발 방지).
- `server.py`: `/cases` 경로, 관문(`_identify` 뒤 `is_admin`), 그림과 영상은 `_send_media`(구간 요청 Range 206, 416). 그림과 영상도 같은 관문을 지난다.
- `routers/portal_auth.py`: 로그인 뒤 돌아갈 주소에 `/cases`, `/cases/<id>`(`NEXT_CASES` 모양 검사).
- `views.shell`: 관리자에게만 위쪽 바에 '문제 해결 사례'.
- 접속 통계: 자료 묶음에 '문제 해결 사례'(화면을 연 횟수).
- 시험: `tests/test_portal.py` 의 `test_cases_*` 4개(로그인과 관리자 관문, 이스케이프, 파일 경로 거절, Range).

## 4. 내용 두는 곳(git 밖)
LogBook 은 공개 GitHub 저장소라 사고 자료를 넣지 않는다. 145 의 `backend/logs/portal/cases/`:
```
cases/
  cases.json            # items: id, date, hull, target, short, title, summary, logbook(/e/<n>), metrics, video, sections
  4289-lb07/            # 사례 id 와 같은 폴더. 파일 이름은 영문, 숫자, _, - 와 png, jpg, jpeg, webp, mp4
    analysis.mp4, poster.jpg, site-lifting.jpg, site-damage.jpg, cause-wire.png, cause-stress.png, fix-wire.png, fix-stress.png
```
- 이 폴더는 MySQL 백업에 들어가지 않는다. 개발 PC 의 같은 폴더가 원본이다(바꾸면 145 로 폴더째 복사).
- 고치면 다시 시작하지 않아도 다음 열기에 반영된다.
- sections 의 칸: heading, body(문단 목록), facts(label, text), images(src, caption, 둘이면 나란히), steps(번호 목록), points, note.
- metrics 의 칸: label, before, after, unit, change, note. 숫자는 적힌 글자 그대로 보인다(계산하지 않음).

## 5. 사례 더하는 법
발표자료(pptx)와 영상을 받으면: 그림은 pptx 에서 꺼내고(python-pptx 의 그림 요소), 영상 첫 장면은 ffmpeg 로 poster.jpg, 글과 수치는 발표자료 그대로 옮겨 `cases.json` 맨 앞에 더한다. 가운뎃점과 em dash 를 쓰지 않는다.

## 6. 남은 것
- 145 반영: 코드 Update 뒤 `backend/logs/portal/cases/` 폴더째 복사.
- 4289 사례의 `logbook` 칸: 사용자가 LogBook 에 올린 뒤 자료 번호(/e/<n>)를 넣는다.
- 공개 범위 넓히기(요청 때): 회사로 거르려면 whoami 에 company 를 더하고(wb_users 읽기 칸), 메인 페이지 01 구역의 '개발 연대기' 줄 아래에 링크.
- 사례가 3건쯤 되면 메인 페이지 독립 구역(숫자 요약만)을 다시 본다.
