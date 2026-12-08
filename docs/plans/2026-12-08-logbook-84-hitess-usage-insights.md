# 84 — Hi-TESS 통합 사용 통계(관리자 화면)

- 날짜: 2026-12-08
- 상태: 1단계(LogBook 사용 집계와 합계 주소) 구현. 2단계(WorkBench 합계 주소), 3단계(메인 페이지 관리자 화면)는 다음
- 관련: 77(메인 페이지, 공개 `/stats`), 81(서버 콘솔 `local-status` 선례)

## 왜
WorkBench, LogBook, 메인 페이지의 방문과 사용 숫자가 세 곳에 흩어져 있다. 일반 소프트웨어처럼 활성 사용자, 재방문, 기능별 사용, 품질, 지원 현황을 한 페이지에서 본다.

## 정한 것(사용자, 2026-12-08)
- 보는 사람은 **WorkBench 관리자만**(협의체와 같은 기준, whoami `wb_admin`). 공개 `/stats` 는 그대로 둔다(사람을 모르는 숫자만).

## 지금 쌓이는 것(조사 2026-12-08)
| 출처 | 쌓이는 것 | 보관 |
|---|---|---|
| WorkBench MySQL | `access_sessions`(세션, 활동 시간, 메뉴별 초, 앱 버전), `analysis`(프로그램별 해석, 성공 실패, 걸린 시간), `activity_logs`(로그인, 화면, 다운로드, 클라이언트 오류), 업데이트 안내와 소식지 조회. 관리자 API `/api/analysis/report`, `/api/presence/sessions/summary` | 세션과 해석 영구, 활동 로그 30일 |
| LogBook MySQL | 감사 기록(바꾼 일만, `WB_EXPORT` 포함), 자료 증가, 사용자별 누적 로그인 수 | 영구 |
| 메인 페이지 `stats.json` | 날마다 서로 다른 PC 수(그날 소금 해시), 열람, 문별 이동 | 400일 |
| 게시판 `board.sqlite3` | 요청, 답변, 상태 시각 | 영구 |

LogBook 의 **보기 사용(검색, 열기, 받기)은 남지 않았다**: 세션은 만료 때 지우고(`routers/auth.py`), `entry_views` 는 '모두 확인'에 지우고, 다운로드 토큰도 만료 때 지운다. 그래서 1단계로 집계표를 먼저 넣었다(과거는 되살릴 수 없으니 하루라도 빨리).

## 구조
1. 각 서버에 **145 안(127.0.0.1)에서만** 받는 합계 주소. 사번, 이름, IP, 호스트 이름, 검색어, 자료는 내보내지 않는다. 메인 페이지 서버에 관리자 토큰이나 DB 계정을 두지 않는다.
2. 메인 페이지(80) 관리자 화면이 두 주소와 `stats.json`, 게시판을 모아 그린다.

## 1단계 — LogBook 사용 집계(구현 2026-12-08)
- 표 `usage_daily`(날짜, 사번, 종류, 횟수). 종류는 `usage.KINDS`: visit(그날 들어온 사람), search, entry_open, download, preview.
- 세는 곳: `require_auth`(visit, 프로세스 안에서 하루 한 번만 씀), `/api/search`(검색어나 거르개가 있는 첫 쪽만, '더 보기'와 빈 검색은 빼고), `GET /api/entries/{id}`(자료 화면과 검색 미리보기), `POST /api/files/{id}/link`(inline 이면 미리보기, 아니면 받기. 링크를 만든 횟수이지 전송 완료가 아님).
- 쓰기는 요청 세션과 따로 짧은 연결(`database.engine.begin()`), 실패해도 요청은 그대로(경고 로그만).
- 합계 주소 `GET /api/system/usage-summary?days=90`(1~400, 이 PC 에서만): 날짜별 활성 사용자와 종류별 횟수, 1일/7일/30일 활성, 달마다 활성과 신규와 재방문(지난달에 이어 쓴 사람), 부서별(사람 3명 미만 부서는 '그 밖'), `WB_EXPORT` 날짜별, 확정 자료 월별과 총수. 계산은 `usage_summary.py`.
- `usage_daily` 는 registry.json 재구축 대상이 아니다(MySQL 백업에는 들어간다).

## 2단계 — WorkBench 합계 주소(다음, WorkBench 저장소)
- `GET /api/system/usage-summary`(이 PC 에서만, LogBook 과 같은 모양): 활성 사용자(`access_sessions`), 프로그램별 해석 수와 실패율과 걸린 시간 중앙값(`analysis`), 화면별 활동 시간(`page_seconds`), 앱 버전 분포, 클라이언트 오류(30일), 부서별(3명 미만 묶기).
- 이미 있는 `usage_report_service` 의 제외 규칙을 그대로 쓴다: 개발자(`is_developer`)와 `WorkbenchSample` 빼기, 사번 대문자.

## 3단계 — 메인 페이지 관리자 화면(다음)
- 주소 `hitess.hd.com/insights`(가칭), WorkBench 관리자만(`/lab/council` 과 같은 확인).
- 첫 줄: 오늘, 7일, 30일 활성 사용자(WorkBench, LogBook, 둘 다 쓴 사람). 둘 다 쓴 사람은 두 주소가 사번을 내보내지 않으므로 그날 소금 해시를 같이 쓰는 방법을 3단계에서 정한다.
- 묶음: 도달(활성, 신규, 부서 수), 재방문, 기능 사용(해석 프로그램별, LogBook 검색과 열기와 받기), 몰입(세션 길이), 품질(해석 실패율, 오류, 버전), 성과(쌓인 자료), 지원(게시판 요청 수, 첫 답변까지 걸린 시간, 미답변), 메인 페이지 문별 이동.
- 사용자별 순위표는 넣지 않는다(개인 활동 감시처럼 보인다).

## 남은 일
- 2단계, 3단계.
- 145 반영 뒤 `usage_daily` 가 실제로 쌓이는지 하루 뒤 확인.
