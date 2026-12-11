# Hi-TESS LogBook — 구조해석 항해일지

구조해석 모델(BDF)·결과·보고서를 호선·선종·구역으로 묶어 보관·검색·확인하는 팀 자료 창고. Hi-TESS(구조 해석 도구 묶음)의 한 갈래다.

- **사용자 = HiTESS WorkBench 가입자**(15). 같은 MySQL 의 `hitessworkbench.users` 를 **읽기만** 한다 — logbook DB 계정에 `GRANT SELECT ON hitessworkbench.users` 가 필요하다(아래 'WorkBench 사용자 표'). 자체 가입은 없고, 처음 들어오면 LV1(게스트)이다. WorkBench 관리자는 자동 LV3.

- 설계: `docs/specs/2026-09-28-logbook-design.md` · 계획: `docs/plans/` · WorkBench 재사용 목록: `docs/reuse-inventory.md`
- 데이터 원본: `\\storage.hpc.hd.com\a476854\00_PROJECT\AA_300_CF44\999_LogBook`
- 서버: **http://hitess.hd.com/logbook** → 10.14.42.145:9095 (사내 DNS hitess.hd.com → 10.14.42.145, 2026-11-30. 개발 PC 에서 개발·테스트 → 커밋·푸시 → 145 에서 `git pull`)
  - **80번 = Hi-TESS 안내 페이지**(2026-11-30, `backend/app/portal/`, Server Manager 의 'Portal'). `/` 는 메인 페이지(WorkBench 내려받기와 LogBook 열기), `/logbook` 은 같은 이름의 9095 로, `/wbdownload` 는 9091 `/download`(WorkBench 설치 파일)로 302 넘긴다(프로그램 이름을 붙인 주소 — 다른 프로그램이 들어올 수 있어 `/download` 는 비워 둔다, 2026-11-30 사용자 결정). 뒤에 붙은 경로와 물음표 뒤 값도 넘긴다(`/logbook/e/12` → `:9095/e/12`).
    넘길 곳은 `backend/app/portal/portal.json` 의 `redirects`(`port` = 같은 이름에 포트만 바꿈, `path` = 앞에 붙는 경로, `url` = 다른 PC 주소). 고치면 다시 시작하지 않아도 넘기기에 반영된다(페이지 글은 `page.html`, 고치면 Update 로 재시작).
    **넘기기만 하고 내용을 나르지 않는다** — 브라우저가 9095 에 직접 붙어 접속 IP 와 Windows 자동 로그인이 유지된다. 역방향 프록시로 바꾸지 말 것(아래 포트 전달과 같은 문제).
    첫 화면의 3D 선체는 `portal/static/hero.js` 가 three.js 로 그린다. 배는 멤브레인형 LNG 운반선이다(트렁크 갑판, 구상 선수, 탱크 4개 — 2026-11-30 사용자가 준 사진의 선종. 특정 호선의 도색과 이름은 싣지 않는다). (왼쪽 = WorkBench 가 본 요소망과 응력, 오른쪽 = LogBook 이 본 구역, 가운데 선을 끌어 나눈다). three.js 는 사내망에서 CDN 을 못 써서 `portal/static/three-0.184.0/` 에 npm 공식 배포본(sha512 대조, MIT)을 넣어 두었다. 올릴 때는 새 판 폴더를 만들고 `hero.js` 의 import 경로를 바꾼다. 응력은 선체 거더 굽힘을 보 이론으로 계산한 예시이고(호깅과 새깅이 번갈아 오며 인장과 압축을 다른 색으로 칠한다, 숫자는 보이지 않는다. 화면을 볼 때 `?phase=0` 은 호깅, `?phase=180` 은 새깅에서 멈춘다) 구역 경계는 `frontend/src/lib/shipZones.js` 와 같은 값이다(그쪽을 바꾸면 `hero.js` 의 `BOUNDS` 도).
    **예전 이름 `logbook.hd.com` 은 DNS 에 그대로 남아 있다.** 그 이름으로 80번에 온 요청은 `portal.json` 의 `legacy_hosts` 가 경로와 물음표 뒤 값까지 붙여 9095 로 넘긴다(`logbook.hd.com/e/12` → `logbook.hd.com:9095/e/12`). 이 줄을 지우면 즐겨찾기, 공유한 자료 주소, 업데이트 안내 주소, WorkBench 자동 로그인(`/sso`)이 404 가 된다(2026-11-30 실제 사고, 80번을 안내 페이지로 넘긴 직후).
    `/wbupdates` 는 WorkBench 업데이트 안내(9091 `/updates/`, 로그인 없는 공개 페이지)로 넘기고 `/wbupdates/<안내 id>` 는 그 안내 하나로 넘긴다. 메인 페이지의 'WorkBench 업데이트 안내' 구역은 안내 프로그램이 `http://127.0.0.1:9091/updates/updates.json` 을 1분마다 읽어 최근 5건을 보인다(`portal.json` `workbench_updates_url`). 못 읽으면 직전 목록을 그대로 쓰고, 한 번도 못 읽었으면 '모두 보기' 단추만 남는다.
    **연구실 전용**(2026-11-30, 같은 날 바뀜): 메인 페이지에는 구역이 없고 위쪽 메뉴 '연구실 전용'이 `/lab` 을 연다. `/lab` 은 부서가 `portal.json` `lab.departments`(구조시스템연구실)인 사람만 열리고, 아니면 '구조시스템연구실만 접근 가능합니다.' 를 띄운다. 그 안의 협의체 단추(`/lab/council`, 먼저 알린 `/council` 도 여기로)는 LogBook 관리자 등급(LV3, WorkBench 관리자 포함)만 WorkBench 화면으로 넘긴다.
    본인 확인: 쿠키가 없으면 LogBook `/portal/login`(`routers/portal_auth.py`)으로 보내 **Windows 계정 자동 로그인**으로 확인하고, 서명한 쿠키 `hitess_portal`(사번.만료.HMAC, HttpOnly, 8시간)을 남긴 뒤 돌려보낸다. 브라우저 쿠키는 포트를 가리지 않아 80번도 받고, 안내 프로그램은 그 값을 `127.0.0.1:9095/api/portal/whoami` 로 보내 이름, 부서, 관리자 여부를 받는다. 사번만 로그인은 이 길에 쓰지 않는다(남의 사번으로 들어오지 못하게). 서명 열쇠는 LogBook API 가 뜰 때 새로 만들어, Update 뒤에는 다음 클릭에서 Windows 확인을 조용히 다시 한다. 한계: http 라 같은 망에서 쿠키를 엿보면 만료까지 쓸 수 있다(LogBook 로그인 토큰과 같은 수준), '다시 확인'은 이 브라우저의 쿠키만 지운다. 협의체 화면 자체도 WorkBench 관리자 로그인을 요구한다.
    **접속 통계**(2026-11-30): `hitess.hd.com/stats` 에 최근 30일 표(메인 페이지 열람, 서로 다른 PC 수, 문별 이동 횟수, 예전 주소로 온 횟수). 메뉴에는 걸지 않았고 주소를 아는 사람은 누구나 본다(숫자뿐이라). 누가 왔는지는 모르고 IP 는 저장하지 않는다(그날의 무작위 소금과 섞은 해시로 중복만 가리고 날이 바뀌면 버림). 파일은 `backend/logs/portal/stats.json`(git 밖, 30초마다 저장, 400일 보관). '예전 주소' 가 0 에 가까워지면 `legacy_hosts` 를 정리할 수 있다.
    **서비스 상태, 소식지, 처음 쓰는 분께**(2026-11-30): 첫 화면의 두 단추 옆에 WorkBench, LogBook 서버 상태(정상, 점검 중, 응답 없음, 1분마다 `portal.json` `status` 의 주소로 확인), 업데이트 안내 구역에 최신 WorkBench 웹 소식지 카드(`workbench_news_url`, `/wbnews` → 9091 `/newsletter`), '처음 쓰는 분께' 구역(설치, 로그인, 도움 받기)과 LogBook 사용 설명서(`/lbmanual` → 9095 `/manual/index.html`). 문의처는 `portal.json` `contact`(team, name, email, phone) — 비어 있는 칸은 숨긴다.
    **관련 자료**(2026-11-30): 프로그램 안내 구역 아래 표. 파일은 `backend/app/portal/docs/`(git), 목록은 `portal.json` `materials`(program, title, note, date, file) — 목록에 적힌 파일만 `/docs/<file>` 로 내준다. [보기]는 페이지 위 보기 창(dialog + iframe, Esc 로 닫힘), [새 창]은 따로 연다. 발표 HTML 은 CSP sandbox 로 다른 출처처럼 돌게 해 쿠키와 이 페이지에 손대지 못한다. 자료를 바꾸려면 같은 이름으로 덮어쓰거나 새 파일을 넣고 목록을 고친 뒤 커밋, 145 Update. 로그인 없이 사내망 누구나 본다.
    **Download, 사용자 게시판, 회원 가입**(2026-11-30, 계획 77): Download(`/download/<id>`)와 게시판(`/board`)은 회원만(WorkBench 설치 파일만 예외로 회원 확인 없이 받는다, 2026-12-11: `portal.json` 항목의 `public`. 본인 확인이 9095 를 거쳐서 80 과 9091 만 열린 망에서는 받지 못했다) — 연구실 전용과 같은 Windows 확인, 미가입이면 `/join`(WorkBench 가입 신청 대행), 승인 대기면 안내. 게시판 저장은 `backend/logs/portal/board.sqlite3`(git 밖, **MySQL 백업에 안 들어감**). HiTESS BEAM 은 공유 폴더 zip 을 안내 프로그램이 보낸다(145 계정이 그 UNC 를 읽어야 함).
    WorkBench 버전은 안내 프로그램이 `http://127.0.0.1:9091/api/version` 을 1분마다 읽어 보인다(방문이 없어도 읽는다. WorkBench 서버의 버전을 올리면 1분 안에 메인 페이지에 반영된다)(브라우저에서 9091 을 직접 부르면 WorkBench CORS 허용 목록에 막힌다). 못 읽으면 버전 줄만 빠진다.
  - 2026-11-24 ~ 11-30 에는 LogBook API 가 80번을 직접 열었다(`backend/app/serve.py`, `LOGBOOK_EXTRA_PORTS`). 이제 기본값은 없음이다. **145 `.env` 에 `LOGBOOK_EXTRA_PORTS=80` 이 있으면 지운다** — 남아 있으면 API 가 먼저 80번을 잡아 안내 페이지가 못 뜬다(Portal 로그 '포트 80 을 열지 못했습니다'). 방화벽 인바운드 규칙 'LogBook 80'(TCP 80)은 안내 페이지가 그대로 쓴다.
  - 처음에는 Windows 포트 전달(`netsh interface portproxy`, 80 을 9095 로)을 썼다가 뺐다. 그 길로 온 사용자는 모두 127.0.0.1 로 보여 Windows 로그인 제한기(IP 별 실패 20번, 모르는 실패 4번, 동시 협상 10개)가 80번 사용자 전체를 한 사람으로 세고 감사 IP 도 127.0.0.1 이 됐다. **포트 전달을 다시 넣지 말 것.** 남아 있으면 지운다: `netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=80`(확인 `netsh interface portproxy show all`).
  - 예전 :9095 주소와 WorkBench 연결은 그대로 동작한다(WorkBench 는 `LOGBOOK_BASE_URL` 이 없으면 `http://<접속 호스트>:9095` 로 연다). logbook.hd.com 은 2026-11-30 DNS 에서 없어졌으니 145 WorkBench `.env` 에 `LOGBOOK_BASE_URL=http://logbook.hd.com` 이 있으면 `http://hitess.hd.com:9095` 로 바꾼다.

## 개발 PC

MySQL 에 전용 계정 `logbook_app` 을 만든다(WorkBench 의 `admin` 계정을 공유하지 않는다 — 2026-09-29 사용자 결정). root 로 한 번만 실행:

```sql
CREATE USER IF NOT EXISTS 'logbook_app'@'localhost' IDENTIFIED BY '<비밀번호>';
CREATE DATABASE IF NOT EXISTS logbook CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS logbook_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON logbook.* TO 'logbook_app'@'localhost';
GRANT ALL PRIVILEGES ON logbook_test.* TO 'logbook_app'@'localhost';
FLUSH PRIVILEGES;
```

그다음:

    cd backend
    py -3.11 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    Copy-Item .env.example .env          # LOGBOOK_DB_USER=logbook_app, LOGBOOK_DB_PASSWORD 입력
    .venv\Scripts\python.exe scripts\create_db.py
    .venv\Scripts\pytest.exe -q

    cd ..\frontend
    npm install
    npm test
    npm run build                         # dist 는 커밋한다(145 에 Node 불필요)

    cd ..\backend
    .venv\Scripts\python.exe -m app.cli create-admin <사번> <이름> [부서]   # WorkBench 관리자가 아니면서 LV3 가 필요할 때만
    .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 9095

프론트 개발 서버(핫 리로드)는 `cd frontend; npm run dev` → http://localhost:5180 (/api 는 9095 로 전달).

백엔드 테스트 DB(`logbook_test`) 초기화 방식(`backend/tests/conftest.py`): 스키마는 pytest 세션 시작 때 한 번만
만들고, 테스트 사이에는 손댄 표의 데이터만 비운다(DELETE + `AUTO_INCREMENT=1`, FULLTEXT 표는 TRUNCATE — id 는
새 표처럼 1번부터). 전체 실행 ~29분 → ~4.5분. **스키마를 바꾸는 테스트**(ALTER TABLE·DROP INDEX·일부 표 drop 후
`init_schema` 등)에는 `@pytest.mark.fresh_schema` 를 단다 — 그 테스트만 앞뒤로 drop_all/create_all 한다.
표시를 빠뜨리면 테스트 끝에 스키마 지문을 비교해 표를 다시 만들고 "fresh_schema 를 달 것" 경고를 남긴다.

## 145 서버 (첫 배포)

145 의 MySQL 에도 같은 전용 계정을 만든다(개발 PC 와 동일한 SQL — WorkBench `admin` 계정을 쓰지 않는다). root 로 한 번만 실행:

```sql
CREATE USER IF NOT EXISTS 'logbook_app'@'localhost' IDENTIFIED BY '<비밀번호>';
CREATE DATABASE IF NOT EXISTS logbook CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON logbook.* TO 'logbook_app'@'localhost';
FLUSH PRIVILEGES;
```

`logbook_test` 는 145 에 만들지 않는다 — 테스트 실행용 DB 라 **개발 PC 에서만** 필요하다. `scripts/create_db.py`
는 `logbook`·`logbook_test` 둘 다 무조건 만들려 하므로(위 SQL 은 `logbook.*` 에만 권한을 줬다), **145 에서는
이 스크립트를 실행하지 않는다** — 위 SQL 로 `logbook` 은 이미 만들어졌으니 곧바로 다음 단계로 간다.

그다음:

    git clone https://github.com/HyperKwonHyukmin/LogBook.git
    cd LogBook\backend
    python -m venv .venv                  # Python 3.10 이상
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    Copy-Item .env.example .env           # LOGBOOK_DB_USER=logbook_app, LOGBOOK_DB_PASSWORD 입력
    .venv\Scripts\python.exe -m app.cli create-admin <사번> <이름>
    .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 9095

업데이트: `git pull` 후 서버 재시작. 첫 배포 점검: 팀원 PC 에서 http://10.14.42.145:9095 접속(안 되면 145 방화벽 9095 인바운드 허용), 화면 좌측 하단 "999_LogBook 연결됨" 확인.

## WorkBench 사용자 표 (15)

LogBook 은 로그인·매 요청 확인에 WorkBench 의 users 표를 **SELECT 만** 한다(INSERT·UPDATE·DDL 없음 — `tests/test_wb_users_15.py` 가 고정).
표 이름은 `LOGBOOK_WB_USERS_TABLE`(기본 `hitessworkbench.users`), 활성 여부 캐시는 `LOGBOOK_WB_CACHE_SECONDS`(기본 60초). root 로 한 번:

```sql
GRANT SELECT ON hitessworkbench.users TO '<logbook 계정>'@'<호스트>';
FLUSH PRIVILEGES;
SHOW GRANTS FOR '<logbook 계정>'@'<호스트>';
```

확인: 관리자 화면 '운영' 의 'WorkBench 사용자 표' 가 '연결됨 · 활성 N명'. 권한이 없으면 로그인이 'WorkBench 사용자 정보를 읽을 수 없습니다'(503)로 실패한다.
개발 PC 테스트는 `logbook_test` 안의 가짜 표 `wb_users`(conftest 가 만든다)를 쓴다 — 실제 `hitessworkbench` 에 접속하지 않는다.

## 사내 PLM 선박 정보 (30)

호선 화면 [선박 정보 검색]·호선 목록 [선종 채우기(PLM)]·확정 때 자동 조회는 사내 PLM(`VT_PLM_SHIP`)을 **LogBook 이 직접** 읽는다
(WorkBench 가 꺼져 있어도 된다). 145 에서 한 번:

1. Server Manager ⟳ Update — `requirements.txt` 에 `oracledb` 가 새로 들어와 Update 가 pip install 까지 한다(수동이면 `.venv\Scripts\python.exe -m pip install -r requirements.txt`).
2. `.env` 에 WorkBench `.env` 의 같은 이름 줄을 그대로 옮긴다: `PLM_ORACLE_DSN` · `PLM_ORACLE_USER` · `PLM_ORACLE_PASSWORD` ·
   `PLM_ORACLE_LIB_DIR`(145 의 PLM 은 10G password verifier 라 Oracle Client 폴더를 주는 thick mode 가 필요하다) ·
   **`TNS_ADMIN`**(별칭 `HIPLM` 을 풀 tnsnames.ora 폴더 — 빠지면 다른 tnsnames 의 옛 주소로 가서 `ORA-12541 No listener`).
3. 서버 재시작 → 호선 화면에서 [선박 정보 검색]. 처음 한 번은 `.venv\Scripts\python.exe -m app.cli plm-fill` 로 기존 호선을 모두 채운다.
   시리즈 호선(45, 2026-10-21): PLM 선행호선이 같은 호선은 검색 · 관계 지도 · 갖춤 현황에서 한 묶음이다. 시리즈는 자동으로 채운다 — 워커가 시작할 때 · 자료를 올리고 확정할 때 시리즈를 아직 안 본 호선과 같은 시리즈 호선(자료 없는 것 포함)을 PLM 에서 읽는다. 바로 채우려면 `plm-fill --series`.

접속이 안 되면 `.venv\Scripts\python.exe -m app.cli plm-check 3370` — 모드(thin/thick)·`TNS_ADMIN`·별칭이 가리키는 tnsnames 항목을 보이고 한 번 조회해 본다(WorkBench `scripts\inspect_plm_hull_tables.py` 결과와 견준다).

비워 두면 기능만 꺼진다(단추를 누르면 'PLM 접속 정보가 설정되지 않았습니다'). 개발 PC 는 PLM 에 닿지 않아 늘 이 상태다.

## 등급 정리 · WorkBench 연동 (31)

관리자가 아닌 사람은 LV1(게스트 — 공유·허락받은 자료·자기 자료만)로 둔다. 145 에서 한 번:
`.venv\Scripts\python.exe -m app.cli level-guest` 로 대상을 보고 `level-guest --apply`. WorkBench 관리자는 자동 LV3, LogBook 에서 LV3 로
지정한 사람도 그대로다. WorkBench 사용자 관리 표의 'LogBook' 열은 `/api/integration/levels`(공유 비밀키)를 읽어 보여 준다.

**구조시스템연구실은 LV2**(2026-11-19, 설명회와 오픈): 그 부서(WorkBench 부서 이름과 글자 그대로) 사람은 로그인할 때 LV1 이면 LV2 로 올라간다
(일반 자료 열람, 남의 자료 수정 및 휴지통은 안 됨, 블록 자료는 계속 LV3 만). 부서 목록은 `.env` 의 `LOGBOOK_LV2_DEPARTMENTS`(쉼표, 기본 `구조시스템연구실`, 빈 값이면 끔).
로그인 전에 한 번에 올리려면 `.venv\Scripts\python.exe -m app.cli level-dept` 로 명단을 보고 `level-dept --apply`(처음인 사람은 LogBook 행도 만든다).
내리지 않으므로 이 부서 사람을 LV1 로 내려도 다음 로그인 때 다시 LV2 가 된다. `level-guest` 는 이 부서 사람을 내리지 않는다.

자료의 변경 이력에는 자료 내용 변경만 남긴다. **열람 허락·회수는 기록하지 않는다**(2026-10-20 결정). 지금 누가 허락받았는지는 자료 화면의 허락 목록이 보여 준다.
예전 기록은 `.venv\Scripts\python.exe -m app.cli audit-purge-grants` 로 건수를 보고 `--apply` 로 지운다. DB 와 공유 폴더 감사 파일(`90_System\audit\*.jsonl`) 둘 다 지우므로 재구축해도 돌아오지 않는다.

## Windows 계정 자동 로그인 (55)

크롬에서 주소를 열면 로그인 화면이 `/auth/windows` 로 넘어가고, 크롬이 PC 에 로그인한 Windows 계정(`HHI\사번`)을 자동으로 보낸다(NTLM/Kerberos, 비밀번호 없음).
서버는 pywin32 `sspi` 로 확인하고 사번 로그인과 같은 절차(WorkBench 표 활성 확인)를 밟는다. 설계·남은 일은 `docs/plans/2026-11-06-logbook-55-windows-login.md`.

- `LOGBOOK_AUTH_MODE` — 비움(기본) = 사번만 로그인도 열림(개발 PC·테스트). `windows` = 사번만 로그인을 닫는다(403 `employee_id_login_disabled`). 들어오는 길은 Windows 계정과 WorkBench(`/sso`)뿐이다.
- `LOGBOOK_WINDOWS_LOGIN=0` 이면 Windows 계정 로그인을 끈다. `LOGBOOK_AD_DOMAIN` 기본 `HHI`. `LOGBOOK_AD_WINDOWS_DOMAINS`(쉼표, 기본 `VMDC`)는 자동 로그인이 더 받는 도메인이다. VMDC(가상 PC) 계정은 `VMDC\<사번>` 이라 넣었다(2026-12-01, WorkBench `AD_WINDOWS_DOMAINS` 와 같음). 계정 이름이 본인 사번인 도메인만 넣는다.
- 스크립트·관리 작업: `curl.exe --negotiate -u : -X POST http://10.14.42.145:9095/api/auth/windows` → `{token, user}`(본문 없이 보낸다).
- ⚠ NTLM 상태를 프로세스 메모리에 두므로 API 는 uvicorn 프로세스 하나로 돈다(`server_manager.py` `API_CMD` = `python -m app.serve`, 포트가 둘이어도 프로세스는 하나. `--workers` 나 포트별 서버를 따로 띄우지 않는다).

## WorkBench 해석 출처 (39, Hi-TESS Core 1단계)

WorkBench 관리자가 All Projects 에서 해석 1건을 보내면 자료 화면 속성 칸 '출처'에 `WB #번호`·프로그램·해석자·일시와
'WB 산출물과 같음'(해석 여권 sha256 대조)이 보인다. 검색창에 `WB #번호` 로도 찾는다. 145 `.env` 두 곳에 키가 있어야 한다(2026-10-19 넣음):
LogBook `LOGBOOK_WB_ORIGIN_SHOW=1`(화면·검색), WorkBench `LOGBOOK_SEND_PASSPORT=1`(여권 싣기). 비우고 재시작하면 꺼진다(출처 저장은 늘 한다).
두 플랫폼 사이 약속은 `hitess-core` 저장소(`docs/02-current-links.md`·`docs/03-safety.md`) — 연동을 바꾸기 전에 먼저 본다.

## 구역·대상 (40)

분류 두 칸은 뜻이 다르다. **구역 = 배 안의 위치**(선수부·기관실·거주구, 여럿), **대상 = 해석한 구조물·모델 단위**(전선 모델·블록·Unit·Truss, 하나).
같은 값을 두 목록에 두지 않는다. BDF 자료는 구역 **또는** 대상 중 하나만 있으면 확정된다(위치 없는 Unit·Truss 모델은 대상만).
WorkBench 보내기 규칙도 대상으로 정한다(기본: Truss = 대상 'Truss' 또는 태그 'Truss').
구역 목록에 잘못 들어간 구조물 값은 145 에서 보고서를 본 뒤 옮긴다:
`.venv\Scripts\python.exe -m app.cli vocab-move zone Unit target` → 확인 후 같은 명령에 `--apply`.
이미 다른 대상이 있는 자료는 옮기지 않고 보고만 한다(그 자료의 구역 값은 '목록 밖 값'으로 남으니 관리 › 분류 목록에서 정리).

42 — **해석 종류는 없앴다**(필수 칸·제목·검색·분류 목록 모두. DB 열·옛 값은 남지만 읽지 않는다). 분류 목록에서 구역·대상 용어를 **지우면**
그 값(동의어 포함)을 단 자료에서도 함께 빠진다(`DELETE /api/vocab/terms/{id}`, 확정 자료는 이력·entry.json). 이름 바꾸기는 전부터 자료 전부에 반영된다.

## 담당자 · 업데이트 이력 (46)

**담당자 = 과제를 한 사람**, 올린 사람(작성자)과 따로다. 올리기와 확정 화면의 초안 카드·자료 상세 [변경하기]의 '담당자' 칸에서
WorkBench 사용자를 찾아 넣거나, 없으면 [직접 입력]으로 이름·부서·직책·재직을 넣어 **담당자 명부**(`people`)에 만든다. 여러 명, 첫 사람이 주 담당자.
퇴사 표시는 명부 한 곳(연필 단추, LV2 이상 — 바로 저장)에서 하면 그 사람의 모든 자료에 보인다. 검색창에 담당자 이름·사번을 치면 그 자료가 나오고,
검색 필터·보기 기준·분류 화면에 **작성자**(옛 '올린 사람')와 **담당자** 칸이 있다(`?assignee=<명부 번호>`).
entry.json `assignees`(사람 정보 사본)가 재구축 원천이다.

**업데이트 이력** — 관리 › 업데이트 이력(`/admin/updates`, 앱 안 화면 — LV3). 내용은 `/api/admin/updates`, 옛 주소 `/updates` 는 이 화면으로 넘어간다.
항목은 `backend/app/changelog/changelog.json` 의 `items` 맨 앞에 더한다(프런트 빌드 불필요 — 145 Update 로 바로 바뀐다).
기간은 두 단 — 전체·최근 7일·최근 30일·해(2026년), 아래 단은 보고 있는 해의 달. 주소 `?period=2026`·`?period=2026-10` 으로 공유한다. 요청자가 있으면 `requester`('요청 김도현 선임'). 운영 서버(145) 확인이 남은 항목은 `status: "운영 확인 전"`, 확인하면 지운다.

## 운영 참고 (145)

- **uvicorn 실행 계정 권한**: 145 에서 `uvicorn app.main:app` 을 실행하는 Windows 계정은 `999_LogBook` UNC 경로(`\\storage.hpc.hd.com\a476854\00_PROJECT\AA_300_CF44\999_LogBook`)에 **쓰기 권한**이 있어야 한다. 없으면 폴더 구조 생성(`ensure_layout`)·업로드·감사 로그 JSONL 기록이 조용히 실패한다(DB 기록은 남지만 파일 기록은 경고 로그만 남고 사라짐 — `app/audit.py` 참고).
- **서버 관리자 [API] 로그의 `ConnectionResetError: [WinError 10054]`**(`_ProactorBasePipeTransport._call_connection_lost`)는 무해하다(2026-10-19 확인).
  응답이 끝난 뒤 브라우저·WorkBench 가 먼저 연결을 끊었을 때(탭 닫기·새로고침·화면 이동) Windows Python asyncio 가 정리 단계에서 남기는 기록이다.
  2026-10-20 부터 `app/main.py` 의 `_quiet_connection_reset` 가 이 한 종류만 걸러 [API] 로그에 남지 않는다(다른 예외는 그대로).
- **`logbook_test` 는 개발 PC 전용**이다. 145 운영 서버에는 만들 필요가 없다(위 SQL 참고, `create_db.py` 도 145 에서는 실행하지 않는다). 테스트는 개발 PC 에서만 돌린다.
- **145 는 Server Manager**(`Logbook_Server.bat`)가 API·Worker·보고서 색인 워커를 띄운다(41). 자동 시작은 로그온 때만이라, 145 를 재부팅하면 그 계정으로 한 번 로그온해야 한다. 작업 스케줄러 방식과 함께 쓰지 않는다 — `ops/README.md` 6절.
- **보고서 그림 속 글자(OCR) = 145 에 Tesseract 설치 필요**(2026-11-30). 없으면 보고서 색인 워커가 그림과 글자 없는 쪽을 건너뛰고 경고만 남긴다("이미지 속 글자 미색인"). 2026-11-30 까지 145 에 없어서 색인 261건 중 238건이 이 경고였고, PDF 126건 중 46건은 한글이 30자도 안 나왔다(글자를 윤곽선이나 그림으로 넣은 문서).
  - 설치 파일: UB Mannheim **5.3.3**(`tesseract-ocr-w64-setup-5.3.3.20231005.exe`, SHA256 `79AF1F91…ED674B21`, 서명 유효). 최신 5.4.0 은 서명 인증서가 서명 전에 만료돼 Windows 가 서명을 유효하지 않다고 본다 — 쓰지 않는다.
  - 기본 위치 `C:\Program Files\Tesseract-OCR` 에 설치한다(PATH 등록은 필요 없다 — `report_index/extractors.py` 가 이 경로를 직접 찾는다). 한국어 데이터 `kor.traineddata`(tesseract-ocr/tessdata, 15,317,715 바이트, SHA256 `9520BFE9…DD20595B`)를 그 아래 `tessdata` 폴더에 넣는다. 영어 `eng.traineddata` 는 설치 파일에 들어 있다.
  - 확인: `& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --list-langs` 에 `eng`, `kor` 가 보이면 된다. 다시 시작할 것은 없다 — 색인 워커가 다음 주기(5분)에 추출 조건이 바뀐 것을 보고 모든 보고서를 다시 뽑는다(OCR 때문에 몇 시간 걸린다). Tesseract 는 스레드 1개로 돌린다(`OMP_THREAD_LIMIT`, API 가 CPU 를 뺏기지 않게).
  - 문서 화면 본문 검색만 OCR 을 쓴다. 검색 화면의 자료 검색(올릴 때 본문 추출)은 OCR 을 하지 않는다.
  - 한국어 OCR 은 음절마다 띄어 써서 한글 음절 사이 공백을 붙여 저장한다(v4). 그래서 '입력 문구 그대로' 로 띄어 쓴 한글 문구는 OCR 본문에서 못 찾는다(기본 검색은 찾는다).
