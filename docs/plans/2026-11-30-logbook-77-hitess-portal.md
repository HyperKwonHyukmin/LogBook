# 77 — Hi-TESS 메인 페이지(hitess.hd.com)

작성 2026-11-30, 상태: **구현**(메인 페이지, 연구실 전용, 관련 자료, 접속 통계는 배포, Download, 사용자 게시판, 회원 가입은 이번 판), 관련: 55(Windows 로그인), 76(LeaderBoard, 같은 날 다른 세션)

## 왜
- 사내 DNS 가 IP 하나에 이름 하나라 `hitess.hd.com`(= 10.14.42.145)의 80번을 Hi-TESS 전체의 입구로 쓴다.
- WorkBench 앱 안에만 있던 Download Center 와 User Requests 를 로그인 없이 닿는 곳으로 옮긴다(User Requests 는 WorkBench 에서 지울 예정, 사용자 결정).

## 결정 (사용자, 2026-11-30)
| 번호 | 결정 |
|---|---|
| D1 | 80번은 LogBook 이 아니라 작은 안내 프로그램(`backend/app/portal/`, Server Manager 'Portal')이 받는다. LogBook 은 9095 만 연다. 넘기기만 하고 중계하지 않는다(접속 IP 와 Windows 자동 로그인 유지) |
| D2 | 예전 이름 `logbook.hd.com` 으로 온 요청은 경로째 9095 로 넘긴다(`legacy_hosts`). 지우면 공유 주소와 `/sso` 가 404(그날 사고) |
| D3 | 연구실 전용(`/lab`)은 구조시스템연구실만, 그 안의 협의체(`/lab/council`)는 관리자 등급(LV3)만 |
| D4 | Download 는 **회원만**. 항목은 WorkBench, HiTESS BEAM, Server 주소 설정(ServerIP.txt). 이름은 '내려받기'가 아니라 'Download'. 2026-12-01 화면 표기는 한글 '다운로드'로 통일(메뉴, 구역, 단추 모두. 주소 `/download`, `wbdownload` 는 그대로) |
| D5 | 사용자 게시판은 **메인 페이지에** 둔다(WorkBench User Requests 대신). 쓰려면 로그인, 회원이 아니면 회원 가입으로 |
| D6 | 본인 확인은 Windows 계정만. 사번만 로그인(비밀번호 없음)으로는 연구실 전용, Download, 게시판, 가입을 열지 않는다 |

## 구조
- 본인 확인: 쿠키가 없으면 LogBook `/portal/login`(`routers/portal_auth.py`)이 Windows 계정으로 확인하고 서명 쿠키 `hitess_portal`(사번.만료.HMAC, HttpOnly, SameSite=Lax, 8시간)을 남긴다. 쿠키는 포트를 가리지 않아 80번도 받는다. 회원이 아니어도(가입 전, 승인 대기) 본인 확인은 끝났으므로 쿠키를 준다. 받는 계정은 `HHI\<사번>` 과 `VMDC\<사번>`(가상 PC, 2026-12-01 `LOGBOOK_AD_WINDOWS_DOMAINS` 기본값, WorkBench 와 같음).
- 80번은 쿠키 값을 `127.0.0.1:9095/api/portal/whoami` 로 보내 상태를 받는다: `member`(WorkBench 활성), `pending`(가입했지만 승인 전), `new`(가입 안 함). 상태는 매번 WorkBench 사용자 표에서 다시 읽는다.
- 회원 관문(`Handler._identify`): 확인 전이면 `/portal/login` 으로, `new` 면 `/join`, `pending` 이면 '승인 대기' 안내.
- 회원 가입(`/join`): 사번은 Windows 로 확인한 값만 쓰고(화면에서 못 바꿈) 이름, 회사, 부서, 직급을 받아 WorkBench `POST /api/register` 로 대신 보낸다. 승인은 지금처럼 WorkBench 관리 화면에서.
- 사용자 게시판(`/board`): `backend/logs/portal/board.sqlite3`(SQLite, git 밖). 대상(WorkBench, LogBook, Hi-TESS 전체, 기타), 상태(접수, 검토 중, 진행 중, 완료, 보류). 글은 회원 누구나 보고 쓴다. 답변은 대화로 쌓인다(`replies` 표): 개발자(LV3) 답변, 쓴 사람의 덧붙임, 개발자가 바꾼 상태 기록. 상태는 LV3 만 바꾸고(답변과 함께 또는 상태만), 지우기는 쓴 사람이나 LV3(표시만, `deleted_at`). 목록은 상태 거르기, 내 요청만, 제목과 내용 찾기. 사번은 화면에 보이지 않는다(2026-11-30 같은 날 대화형으로 바꿈).
- Download(`/download/<id>`, `portal.json` `downloads`): WorkBench 는 확인 뒤 9091 `/download` 로 넘기고, HiTESS BEAM 은 공유 폴더(UNC)의 zip 을 1MB씩 보내며, ServerIP.txt 는 설정값으로 만든다. 먼저 알린 `/wbdownload` 는 `/download/workbench` 로.
- 양식(POST)은 Origin, Referer 가 이 이름(hitess.hd.com 등)일 때만 받는다(쿠키도 SameSite=Lax).

## 145 에서 챙길 것
- `board.sqlite3` 와 그림 폴더 `board-files/` 는 MySQL 백업에 들어가지 않는다. 주기적으로 같이 복사해 둔다.
- 게시판 메일: `backend\.env` 의 `HITESS_MAIL_USER`, `HITESS_MAIL_PASSWORD`(계정 hitess@hd.com, 2027-12-02 만료). 암호가 바뀌면 여기를 고치고 Portal 을 다시 시작한다. 관리자 화면 게시판 목록 머리의 메일 상태 줄로 확인.
- HiTESS BEAM 은 145 의 Server Manager 계정이 `\\storage.hpc.hd.com\...\[Hi-TESS]\6_DownloadProgram\HiTESSBEAM.zip` 을 읽을 수 있어야 한다(못 읽으면 '파일을 찾지 못했습니다').
- WorkBench 서버(9091)의 `/download`, `/api/download/client` 는 여전히 로그인 없이 열린다(먼저 알린 주소). 막으려면 WorkBench 쪽에서.

## 한계
- http 라 같은 망에서 쿠키를 엿보면 만료까지 쓸 수 있다(LogBook 로그인 토큰과 같은 수준). '다시 확인'은 그 브라우저 쿠키만 지운다.
- 도메인 밖 PC 처럼 Windows 계정을 보내지 못하는 곳에서는 연구실 전용, Download, 게시판을 쓸 수 없다. 계열사 PC 의 로컬 계정(`a590063\a590063`)도 그렇다(WorkBench 는 '등록한 PC 로그인'으로 따로 푼다).
- 게시판 알림 메일(2026-12-03)은 Hi-TESS 메일함 규칙에 기대므로, 규칙을 고치거나 지우면 코드는 그대로인데 관리자에게 안 간다. 사용자가 알림 메일에 회신하면 hitess@hd.com 받은 편지함에만 쌓인다(규칙 조건이 보낸 사람 Hi-TESS 라서).

## 경과
- 2026-12-01 `5ec2e56` 구성 재배치(Impeccable critique 26/40, 기록 `.impeccable/critique/2026-11-30T23-23-33Z__backend-app-portal-page-html.md`): 소개 구역을 01 에 합침, 순서 프로그램 안내 → 다운로드 → 업데이트 안내 → 게시판과 문의 → 주소 안내, 관련 자료 표를 프로그램별 링크로, 문의처(권혁민 책임연구원) 표시, 점검 중이면 상태 옆 문의처 링크, 버전 옆 '바뀐 점', 주소 안내는 얇은 띠, 받는 동작 표기는 '다운로드'로 통일. 휴대폰은 범위 밖(사내망 PC 전용).
- 2026-12-01 `a4eac57` VMDC 계정 거절 수정: 게시판에서 '사번 계정이 아닌 Windows 계정' 신고(A553262, `whoami` = `vmdc\a553262`). LogBook 이 WorkBench 의 11-09 VMDC 수정 전에 코드를 가져와 HHI 만 받았다. LogBook Windows 로그인도 같은 함수라 함께 풀린다.
- 남은 일: 145 Update 뒤 A553262 게시판 접속 확인, 1366px 125% 배율 화면 확인. 업데이트 목록의 `HiTESS Model Builder` 표기는 WorkBench 자료라 그쪽에서.
- 2026-12-01 첫 화면 선체를 실제 모델로: 3476 호선 BDF(판 27만 요소)와 OP2 에서 겉면 8.3만 요소를 골라 4만 삼각형으로 줄인 `static/hull-lng.bin`(427KB), 길이 방향 응력과 처짐 곡선. 도구 `backend/scripts/hero_hull.py`(pyNastran, pyfqmr, scipy 는 임시 가상환경). 이 OP2 의 응력 크기는 MPa 로 읽으면 약 1,000배라 하중 단위가 다른 것으로 보인다(화면에 숫자를 안 쓰니 분포만 씀).
- 2026-12-01 실제 선체 다시 만듦(145 에서 거주구가 찢어지고 등고선이 각진다는 신고): 원인은 삼각형 줄이기(pyfqmr)와 칸 채우기 어림으로 고른 겉면. 겉면을 WebGL 로 320방향에서 그려 보인 방향 수로 고르고(8만 요소), 메시는 줄이지 않고 gzip(835KB)으로 싣는다. 화물창 안쪽 바닥이 갑판의 돔 개구부로 방향마다 조금씩 보여 겉면이 되던 것은 '보인 방향이 2% 이상' 조건으로 뺐다.
- 2026-12-01 첫 화면을 '단면으로 가른 선체'로(선체 구조 담당자도 감탄할 전문성 요청): 가운데 선이 선체를 실제로 자르는 스테이션 평면이 되고, 내부 구조까지 판 요소 27만 개 전부를 싣는다(2.75MB). 오른쪽 위에 절단 위치의 실제 횡단면 도면(A.P. 기준 거리 표시, 모델 원점을 A.P. 로 봄). hero.js 는 실제 모델 전용으로 다시 썼고 수식 선체 코드는 뺐다. 남긴 생각: 실제 요소망 돋보기, 전단력과 굽힘 모멘트 선도(OP2 하중 벡터를 읽어야 함).
- 2026-12-01 바다와 새깅 파형을 넣었다가(`84df97f`) 같은 날 뺌: 흘수선이 해석 결과처럼 읽히고 파도로 보이지 않았다(사용자 결정). hero.js 와 page.html 을 `fb14225` 상태로 되돌림.
- 2026-12-03 게시판 메일 알림과 다듬기(`05bdae3` `6022503` `2f36831` `6833850` `f7bcbaa`, 모두 145 배포): 새 글과 사용자 덧붙임은 hitess@hd.com 자신에게 보내고 그 메일함 규칙(보낸 사람 Hi-TESS + 제목 `[Hi-TESS 게시판]` → 리디렉션)이 관리자 7명에게 넘긴다(사용자 결정, 받는 사람을 코드 밖에 둠). 개발자 답변과 상태 변경은 작성자 사번을 사내 주소록에서 찾아 그 사람에게 보낸다. 답변은 메일이 아니라 게시판에서 한다(사용자 결정). 게시판 그림 붙이기(Ctrl+V), HTML 메일과 회사 서명, 관리자 화면의 메일 발송 상태와 12시간 로그인 점검, 글 화면 대화형 정리, 답변 하나 지우기(개발자는 모두, 작성자는 자기 덧붙임만, 상태 기록은 못 지움). SMTP 25 는 STARTTLS 가 없어 쓰지 않는다.
- 남은 일: 다른 사번 글에 답변을 달아 작성자 메일 도착 확인(자기 글에 단 답변은 일부러 안 보냄). 사용자 회신도 받으려면 OWA 에 회신용 규칙 추가(제목 `[Hi-TESS 게시판]` + 보낸 사람이 Hi-TESS 아님). 시험 글 지우기.
- 2026-12-03 게시판 재점검(Impeccable critique, 기록 `.impeccable/critique/2026-12-03T06-55-59Z__backend-app-portal-views-py.md`, **커밋 전**): 답변과 상태 변경은 누가 했든 'Hi-TESS'로만 보이고(사용자 결정, 화면과 메일 모두), 머리줄 역할 표는 '개발자'에서 '관리자'로. 관리자에게만 '답변 기다림' 거르기(마지막 대화가 Hi-TESS 가 아닌 글), 찾은 건수 줄, 옆 칸 축소(제목 아래와 겹치는 상태와 작성자 뺌), 자기 글과 자기 답변 고치기(관리자도 남의 글은 못 고침), '저도 같은 문제' 토글(`votes` 표, 작성자는 못 누름), 관리자 화면에만 Hi-TESS 옆 괄호로 실제 답변자, 상태 줄 조사(`with_ro`), 보류 점선 알약, 오류 때 입력 칸 포커스, 등록 화면 안내 목록과 대상 필수 선택. 옛 `board.sqlite3` 에는 시작할 때 칸과 표가 저절로 더해진다. 포털 시험 65개 통과, 미리보기 서버로 1366, 820, 683 폭 확인.
- 남은 일: 커밋과 145 Update 뒤 실제 게시판에서 답변 기다림, 같은 문제, 고치기를 한 번씩 확인.
- 2026-12-07 Hi-TESS 전체 배치 정리(사용자 결정, WorkBench 와 함께, **커밋 전**): 요청 창구는 이 게시판 하나(WorkBench 의 User Requests 와 App 게시판 없앰, WB 서버 쓰기는 410). 협의체 입구는 `/lab/council` 하나이고 권한은 LogBook LV3 대신 WorkBench 관리자(`whoami` 에 `wb_admin` 추가, 옛 whoami 면 `is_admin` 으로 대체). 개발 연대기는 01 구역 머리 링크와 짧은 주소 `/history`(→ 9091 `/history`, 파일은 WB 에 그대로). 03 업데이트 안내에 LogBook 안내 최근 3건(`render_lb_updates`, `{{LB_UPDATES}}`)과 짧은 주소 `/lbupdates`(→ 9095 `/update-notes`, 로그인 뒤 열림)를 더했다. 포털 시험 52개 통과, 헤드리스 Chrome 1440 폭과 500 폭(창 최소)에서 가로 넘침 없음. 커밋 `0aa0bef`.
- 2026-12-07 LogBook 업데이트 안내 공개 페이지(사용자 결정, 커밋 `233b0fd`, 145 반영 전): `/lbupdates` 를 9095 로 넘기지 않고 포털이 직접 그린다(`lb_updates.py`, 로그인 없음, 목록 왼쪽과 본문 오른쪽, 좁은 화면은 본문 다음 목록). 게시판 '업데이트 안내 연결'의 LogBook 링크도 `/lbupdates/<id>`. 짧은 주소 표에서 lbupdates 를 빼고 `RESERVED` 에 넣음, 통계 단위는 '화면을 연 횟수'. 03 구역 문구 '두 안내 모두 로그인 없이'. 상세는 계획 70.
