# 76 — LeaderBoard 를 LogBook 안으로 옮기기

작성 2026-11-30, 상태: **80 으로 합침**(2026-12-04, 1단계 login_method 는 배포됨. 2단계부터는 계획 80 '바로잡기' 절대로 연구실 운영 안에 만든다), 관련: 15(로그인), 18(WorkBench 자동 로그인), 55(Windows 계정 로그인), 51(사이드 메뉴)
근거: LeaderBoard 저장소 `E:\LeaderBoard\docs\logbook-integration-plan.md`(LeaderBoard 세션에서 정함). 이 문서가 LogBook 쪽 기준이다.

## 왜
- LeaderBoard(연구실 운영 기록, 145 9097 단독 https 서버)는 잠금 암호로 기록을 암호화해 두어, 열 때마다 암호를 넣어야 했다.
- 로그인, DB, 배포가 LogBook 과 따로라 관리할 것이 두 벌이다.

## 결정 (사용자, 2026-11-30)

| 번호 | 결정 | 이유 |
|---|---|---|
| M1 | **암호화를 없앤다.** 기록은 평문 JSON, 첨부도 평문 파일 | 잠금 암호 없이 바로 열고 싶다. 서버, DB, 공유 폴더 관리자는 내용을 볼 수 있다는 점을 받아들임 |
| M2 | **LogBook 서버 안 라우터 하나와 LogBook 화면 안 페이지**로 운영한다. 단독 서버(145 9097)는 옮긴 뒤 끈다 | 암호화가 없으면 https 가 필요 없다. 로그인, DB, 배포를 하나로 |
| M3 | 로그인은 LogBook 세션. 단 **LeaderBoard 는 Windows 자동 로그인 또는 WorkBench 연동(`/sso`)으로 들어온 세션만** 연다. 사번만 넣어 들어온 세션은 403 | LogBook 사번 로그인은 비밀번호가 없다(145 는 `LOGBOOK_AUTH_MODE` 기본값이라 사번 로그인이 열려 있음). 평문 기록이 남의 사번으로 열리면 안 된다 |
| M4 | 메뉴는 사이드 메뉴 **하나**(예: '연구실 운영') 아래에 지금 화면 7개를 탭으로 | 사이드 메뉴를 늘리지 않는다(CLAUDE.md) |
| M5 | 보기 공유는 남긴다. 주인이 사번을 고르면 그 사람은 **읽기 전용**. 보기 암호는 없앤다 | 예제로 보여 주기는 계속 쓴다 |
| M6 | 지금 데이터(A476854 기록 90건, 첨부 0건)는 마지막으로 한 번 잠금 암호로 풀어 LogBook DB 로 옮긴다 | 암호문 그대로는 옮길 수 없다 |

## 1단계: 세션이 들어온 길 기록 (구현, 2026-11-30)
**확인 결과**: 기록하지 않았다. `user_sessions` 칸은 `token`, `employee_id`, `created_at`, `expires_at`, `wb_ref` 뿐이다.
`wb_ref` 는 `/sso` 세션에만 차지만 WorkBench 가 값을 안 주면 빈 값이라 길을 가리는 데 쓸 수 없고, Windows 와 사번 로그인은 아예 구분되지 않았다.

**구현**
- `user_sessions.login_method`(VARCHAR(20) NULL, `database.ADDED_COLUMNS` 로 기존 DB 에도 더함).
- `sessions.create(…, method=)` 를 필수 인자로. 값은 `sessions.LOGIN_METHODS` 셋뿐이고 다른 값이면 `ValueError`(새 로그인 길을 만들 때 빠뜨리지 않게).

| 들어오는 길 | 기록 값 | 만드는 곳 |
|---|---|---|
| 사번만 `POST /api/auth/login` | `employee_id` | `routers/auth.py` `login` |
| Windows `POST /api/auth/windows`, `/auth/windows` | `windows` | `routers/auth.py` `login_windows`, `login_windows_page` |
| WorkBench `/sso` | `workbench_sso` | `routers/integration.py` `sso` |

- 읽기: `sessions.login_method(db, token)`. 예전 세션(빈 값)은 None 이라 LeaderBoard 에서 막힌다. 다시 로그인하면 채워진다. LogBook 다른 화면에는 영향 없음.
- 시험: `tests/test_login_method_76.py`(4), 길마다 기록 값은 `test_auth_api.py`, `test_windows_login_55.py`(API 와 화면), `test_workbench_link_18.py` 에 한 줄씩.

**`/sso` 를 믿어도 되는가(WorkBench 쪽 확인, 2026-11-30 hitess-scout)**
- WorkBench 는 `AUTH_MODE=ad` 일 때 사번만 로그인을 닫는다(비밀번호 없으면 401 `password_required`). 145 는 2026-11-04 부터 `ad`(WorkBench `docs/platform/auth.md`, 145 `.env` 는 직접 못 봄).
- 그래서 `/sso` 세션은 AD 비밀번호, Windows 통합 로그인, 등록 PC 로그인 중 하나를 거친 사번이다. 다만 WorkBench **테스트 계정**은 AD 를 거치지 않고, `/sso` 일회 코드에는 WorkBench 쪽 로그인 방식이 실리지 않는다.
  테스트 계정은 그 계정 자신의 LeaderBoard 만 열리므로 남의 기록이 새는 길은 아니라고 본다. WorkBench 를 `AUTH_MODE` 없이 다시 띄우면 `/sso` 도 사번만과 같아진다는 점은 남는다.

## 2단계: 서버 (LogBook backend)
- 라우터 의존성: `require_auth` 로 사용자를 받고, 세션 길이 `windows` 나 `workbench_sso` 가 아니면 403(`leaderboard_needs_verified_login`, 화면 문구 'LeaderBoard 는 Windows 자동 로그인으로 들어와야 열립니다').
  개발 PC 시험용 설정 키 `LOGBOOK_LEADERBOARD_ALLOW_ID_LOGIN=1` 을 두되 145 `.env` 에는 넣지 않는다.
- 표 3개(`models.py`, 새 표라 `create_all` 로 생긴다)
  - `leaderboard_records`: `employee_id`(주인)와 `id`(UUID) 복합 키, `data` JSON, `rev`, `created_at`, `updated_at`, `deleted_at`. 기록 하나 1MB 상한.
  - `leaderboard_files`: `employee_id` 와 `id`, `file_name`, `size`, `sha256`, `created_at`, `deleted_at`. 파일은 `LOGBOOK_STORAGE_ROOT` 아래 새 폴더(예: `70_LeaderBoard/<사번>/<번호>.bin`), 50MB 상한.
  - `leaderboard_shares`: `owner_employee_id` 와 `viewer_employee_id`.
- 길(`/api/leaderboard`, SPA 폴백보다 먼저 등록): LeaderBoard `server/app/ops.py` 와 같은 모양에서 암호 관련(vault, share key)만 뺀다.
  - 내 것: `GET /records`, `PUT /records/{id}` `{data, rev}`(rev 0 = 새 기록, 어긋나면 409 와 지금 값), `DELETE /records/{id}?rev=`, `POST/GET/DELETE /files/{id}`.
  - 보기 공유: `GET /share`(고른 사번, 고를 수 있는 사번), `PUT /share/viewers`, `DELETE /share`.
  - 보는 사람: `GET /shared`(나에게 허용한 주인), `GET /shared/{owner}/records`, `GET /shared/{owner}/files/{id}`. 쓰기 길 없음, 허용 안 됐으면 404.
  - 1회 옮기기: `POST /import`(본인 기록이 0건일 때만, 기록 배열 통째로).
- 지킬 것: 감사 기록(`audit.record`), 로그, 오류 문구에 기록 내용과 파일 이름을 남기지 않는다(사번, 번호, 크기, 상태 코드만). 파일 응답은 `read_bytes`, `HHIDRMC` 로 시작하면 500(DRM).
- 백업: `ops/backup.py` 가 새 표를 함께 담는지 확인(`SKIP_TABLES` 에 넣지 않는다). registry 재구축 원천에는 넣지 않는다(개인 기록, 정할 것).
- 고를 수 있는 사번 목록은 LogBook 사용자 표의 활성 사용자로(LeaderBoard 의 `LB_ALLOWED_IDS` 는 없어진다). **누가 LeaderBoard 를 쓸 수 있는지 LV 로 제한할지는 사용자 결정 필요.**

## 3단계: 화면 (LogBook frontend)
- 옮길 것: `E:\LeaderBoard\web\src\ops\*`, `web\src\utils\opsFilters.js`(와 시험 `opsFilters.test.js`, 순수 함수라 그대로), `ops-user-guide.md`.
- 버릴 것: `opsCrypto.js` 와 시험, `LockScreen.jsx`, 설정의 암호 바꾸기, 복구 키, 보기 암호, 백업(암호문) 부분, `App.jsx` 의 잠금 단계, 30분 자동 잠금.
- `useOpsData.js`: 암호화와 풀기를 빼고 `data` 를 그대로 주고받는다. 409 처리, 같은 기록 저장 차례, 되돌리기는 그대로.
- `opsApi.js`(axios) → LogBook `api()`(fetch 래퍼, 토큰 `logbook_token`)로.
- 라우트: `App.jsx` 에 `/leaderboard`(lazy), 사이드 메뉴 하나(8 → 9개, CLAUDE.md 메뉴 줄도 고친다), `pageTitle.js`. 안쪽 탭 7개는 LeaderBoard 화면 안에서.
- 403(사번만 로그인)일 때 화면: 'Windows 자동 로그인으로 다시 들어오기' 단추(`/auth/windows?next=/leaderboard`).
- CSS: `ops.css` 는 최상위 클래스(예: `.lb-root`) 아래로 묶어 Tailwind v4 와 겹치지 않게. 짧은 일반 클래스 이름(ring, fixed 등) 금지.
- 보는 사람 화면: 머리줄 '계정 바꾸기', 읽기 전용 표시, 고치기 막기(`OpsWorkspace` 의 readOnly 흐름 그대로).

## 4단계: 데이터 옮기기 (M6)
1. 새 길이 145 에 배포된 뒤, 개발 PC 에서 1회용 스크립트를 사용자가 실행한다: 145 단독 서버(9097)에서 기록을 받아 잠금 암호로 풀고 `POST /api/leaderboard/import` 로 보낸다.
   LogBook 쪽 로그인은 Windows 방식이 필요하다. 추천: 스크립트가 `curl.exe --negotiate -u : -X POST http://10.14.42.145:9095/api/auth/windows` 로 토큰을 받는다(토큰을 대화창이나 파일에 남기지 않음).
2. 건수(90건)와 종류별 수가 같은지 확인, 화면에서 대시보드와 연구실 전략(경쟁 조직 3곳 포함) 확인.
3. 그 뒤 145 의 `LeaderBoard_Server.bat` 창을 닫고 방화벽 9097 규칙을 지운다. 공유 폴더의 `LeaderBoard` 데이터 폴더(암호문)는 한동안 남겨 둔다.

## 시험과 배포
- `backend\.venv\Scripts\pytest.exe -q`(시험 DB 공유, 동시 실행 금지), `frontend` `npm test`, `npm run build` 후 dist 커밋, 145 Server Manager Update.
- LeaderBoard `server/tests/test_ops.py` 에서 옮길 것: 기록 rev 충돌, 남의 기록 차단, 보기 공유 읽기 전용, 첨부 비공개. 더할 것: 사번만 로그인 세션 403, 예전 세션(빈 값) 403.

## 남는 일
- LeaderBoard 저장소: 옮기기가 끝나면 README 맨 위에 '보관: LogBook 으로 옮김(날짜, LogBook 계획 76)'을 적고 더는 고치지 않는다. 개발 PC 의 `server/.env`, `server/data` 는 옮긴 뒤 지워도 된다.
- `docs/plans/README.md` 표에 76 줄 올리기(2026-11-30 은 75 세션의 미커밋 변경이 그 파일에 있어 보류).
