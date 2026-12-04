# LogBook — 작업 규칙

Hi-TESS LogBook(구조해석 자료 창고). 무엇·어떻게 쓰는지는 `README.md`, 설계는 `docs/specs/2026-09-28-logbook-design.md`, 기능별 계획·현황은 `docs/plans/`.
말하는 방식·커밋 원칙은 전역 규칙을 따른다.

## 구조
- `backend/` FastAPI + SQLAlchemy(MySQL) — 가상환경 `backend\.venv`, 관리 명령 `python -m app.cli <명령>`.
- `frontend/` React + Vite + Tailwind, 테스트 vitest, 관계 지도는 d3 캔버스.
  - **화면 이름(2026-11-18 설명회 전 결정)**: 메뉴 '살펴보기' → **자료 현황**, '선례 찾기' → **비슷한 모델 찾기**, '정리 대기' → **올리기와 확정**,
    탭 '내 배치' → **내가 올린 묶음**, '손볼 자료' → **보완할 자료**(문서 없는 모델 · 모델 없는 문서 · 검증 실패 · 분류 보완 · 서명 없음 다섯 종류),
    '주인 없는 배치' → **폴더에 직접 넣은 묶음**. 화면 글자의 '배치' 는 '묶음' 으로, 초안 **상태** 이름은 '확정 전'(장소 이름과 구분).
    옛 이름으로 되돌리지 말 것. 주석·서버 설명글·변경 이력(changelog.json)은 옛 이름 그대로 둔다(화면에 안 보임 · 과거 기록).
    탭 제목은 `lib/pageTitle.js` 한 곳 — 메뉴 이름을 바꾸면 같이. 설명회 데모는 `npm run demo` 로 다시 만든다(데모 메뉴 `demo/DemoShell.jsx`).
  - 같은 날 다듬기: 최근 비교는 계정 메뉴로(바구니가 비면 떠 있는 단추 없음) · 활동 코드 라벨 누락은 `labels.test.js` 가 서버 코드와 대조해 잡는다 ·
    BDF 범례는 1280px 미만이면 접힌 채로 연다 · 자료 검색이 비면 '문서 본문에서 찾기' 링크. 기록 `.impeccable/critique/2026-11-18T06-15-00Z__logbook-frontend.md`.
  - **올리기와 확정 = 목록 + 상세(68, 2026-11-23)**: 초안 상태(확정 가능, 확인 필요 등)는 서버 `entries/inbox_rows.py` 한 곳에서 정한다. 확정 규칙을 바꾸면 여기와 화면 `inboxStatus.js` 를 같이.
    담당자 권한: 사번 연결 담당자는 초안을 보고, 고치고, 첨부하고, 확정한다(`access.is_draft_assignee`). 버리기, 공개 범위, 초안 사이 옮기기와 합치기는 `can_own_entry`(올린 사람과 LV3) — 담당자에게 열면 공개 범위를 넓히는 길이 된다.
    확정 뒤에도 담당자는 고치고, 파일을 더하고 빼고, 이슈를 해결한다(75, `access.is_entry_assignee`). 확정 자료 휴지통은 `can_own_entry`. 보는 규칙은 넓히지 않는다(못 보는 자료는 못 고친다).
    파일 0개인 내 담당 초안은 메뉴 배지와 안내 줄의 '파일을 기다리는 내 과제'(`/api/batches/summary` `waiting_tasks`).
  - **나의 메모 탭(75, 2026-11-27)**: 메모, 받은 의견(`?tab=received`, 옛 '새 의견' 화면 `/comments` 는 넘김), 내가 쓴 의견(`?tab=comments`). 왼쪽 메뉴 '나의 메모' 숫자 = 새로 받은 의견 수, 받은 의견 탭을 열면 읽음.
    과제 엑셀 묶음(68 3단계)은 상태 `review`, staging 폴더의 `_task_import.json` 이 파일 없는 초안의 재구축 원천이다 — 그 폴더를 손으로 지우지 말 것.
    잘못 올린 파일은 파일 줄의 [빼기](휴지통 폴더로, 되돌리기 없음). 초안은 마지막 파일까지 뺄 수 있고 '파일 기다림' 초안으로 남는다(2026-11-26, 확정 자료는 여전히 last_file).
    과제 엑셀 미리보기는 과제 이름, 담당자로 찾아 그 행만 고른다(2026-11-25, `TaskSheetCard.matchRows`). 휴지통 자료가 같은 과제 열쇠를 쥔 행은 막지 않는다 — 고르면 새 초안이 열쇠를 가져가고 휴지통 쪽은 열쇠만 내려놓는다(`task_import._release_trashed_key`, 기록 `_task_import.json` 의 `key_released`). 휴지통 자료를 되돌리면 같은 과제가 두 건이 될 수 있다(사용자 결정).
  - **검색 결과 그림(2026-11-23)**: BDF·.inp·.fem 이 있는 자료는 3D 변환 전이나 실패여도 보고서 첫 쪽을 쓰지 않는다(모델 아이콘) — 보고서 그림은 모델 없는 자료만(`mysql_backend._entry_items`). .fem(OptiStruct)은 BDF 파서로 읽는 보기 전용 모델(`rules.is_viewer_only`, 계획 61 덧붙임).
  - **솔리드 요소 미리보기(2026-11-24)**: CTETRA, CPENTA, CHEXA, CPYRAM 은 다른 솔리드와 나누지 않는 겉면만 쉘처럼 lbm 에 넣는다(`bdf/solids.py`, 면의 EID, PID, 카드는 원래 솔리드 것). 요소 수, 연결 그룹, 해석 검증 구속, 절점 점검은 겉면이 아니라 솔리드 자체로 센다(`Model.solids`, `connected_nodes`, lbm 블록 `solid_nodes`). 예전에 '요소 없음'으로 건너뛴 모델은 `python -m app.cli enqueue-convert --no-elements` 로 다시 변환. 한계: EID 찾기와 선택만 보기는 면 하나, PID 목록 개수는 겉면 수.
  - 관계 지도 첫 열기 30초(2026-11-18 신고) = 서버 재시작 뒤 보고서 본문 특징(MinHash·평균 벡터, 메모리 캐시뿐)을 232건 모두 계산하던 것. 이제 서버 시작 5초 뒤 미리 계산한다(`report_index.features.warm`, `main._start_report_features_warmup`, 끄기 `LOGBOOK_GRAPH_WARMUP=0`). 재시작 직후 약 30초 안에 관계 지도를 열면 그만큼은 기다린다.
    **계산은 별도 프로세스에서 한다**(`features.CHILD_MIN` 8건 이상, `_run_child` spawn, 180초 넘기면 자식을 끝내고 이 프로세스에서 계산). 2026-11-23 Update 직후 흰 화면 신고 = API 프로세스 안 스레드에서 돌던 이 계산이 파이썬 잠금(GIL)을 쥐어, 같은 프로세스의 모든 요청이 느려진 것(145 측정: Update 60초 뒤 약 35초 동안 검색 0.25 → 27.8초, JS 0.11 → 3.0초). 이 계산을 다시 API 프로세스 안 스레드로 옮기지 말 것. 더 줄이려면 MinHash 를 한 순열 방식으로 바꾸는 안(약 10배)이 남아 있다 — 지도 결과 값이 조금 바뀌어 보류.
  - **파일 이름 검색 규칙(2026-11-18, 'post' 로 찾으면 권상 자료 28건이 나온 신고)**: 파일 이름은 부분 일치라 권상 보조 파일(`…_posture.json`, 종류 '기타')이 낱말 안에서 걸렸다. 이제 보조 파일(`.json`·`.csv`, `SIDECAR_EXTS`)의 이름 적중은 **파일 보기에서만** 찾고 자료 보기 결과에는 올리지 않는다(`search/mysql_backend.py` `_Hits.side`·`for_unit`). 종류 '기타' 전체로 넓히지 말 것 — `.hm`·`.fem`·`.inp`·`.stp`·`.zip` 이름으로 자료를 못 찾게 된다(커밋 전 리뷰). 자료 보기 행에는 이름이 맞은 파일을 `matched_files`(최대 3개)로 싣고 카드가 '파일 이름 …' 줄로 보인다(`ResultList.jsx`). 시험 `tests/test_search_sidecar_names.py`.
  - **새 자료 표시(72, 2026-11-25)**: '새 자료' 판정은 `news.condition` 한 곳(검색 `new=1`, 행 `is_new`, 메뉴 숫자가 같이 씀). 자료별 기록 표를 새로 만들면 `entries/service._clear_dangling_references` 에도 지우기를 넣는다(`entry_views` 처럼).
  - **팀 공간(74, 2026-11-25)**: 공개 범위 `team`(+`entries.team_id`)은 그 팀원과 LV3 만 본다. 판단은 `access.py` 한 곳 — 단계만으로 여는 조건은 `access.notin_(CLOSED_ACCESS)`(블록과 팀). `access != "blocked"` 로 쓰면 팀 자료가 모든 LV2 에게 샌다(권상 참조가 그랬다). 팀 자료에는 초안 담당자와 WB 실행자 열람 규칙을 쓰지 않는다. 팀원은 팀 자료에서 올린 사람과 같다. 팀과 팀원은 관리 › 팀(LV3), registry `teams` 와 entry.json `team` 이 재구축 원천. CAESAR 입력(`.c2`, `._A`)이 든 초안은 대상 '배관'(분류 목록에 있을 때). 숨김은 화면까지 — 공유 폴더 권한자는 파일을 직접 본다.
  - **선박 지도(73, 2026-11-25)**: 자료 현황 › 선박 지도(`/ship-map`). 구역 자리는 `lib/shipZones.js` 한 곳(`SHIP_ZONES` 이름, `COMPARTMENTS` 범위)이고 3D(`shipmap/shipScene.js`)와 2D(`ShipSide2D.jsx`)가 같이 쓴다. 구역 이름은 분류 목록의 대표 값과 글자가 같아야 한다 — 관리 화면에서 구역 이름을 바꾸거나 새로 만들면 그 자료는 '위치 없는 자료'로 빠지니 여기도 같이 고친다. 구역 칸만 뜻하므로 칸 안에 자료마다 핀을 흩어 놓지 말 것(프레임 위치로 읽힌다). 3D 를 눈으로 볼 때는 설치된 Chrome 에 `--headless=new --use-angle=swiftshader --enable-unsafe-swiftshader` 를 주면 WebGL 도 찍힌다(시점은 `?view=side|top|bow`, 구역은 `?zone=`). 색 규칙은 DESIGN.md '선박 지도(73)'.
  - **사용 설명서(2026-11-20)**: 웹판 = `frontend/public/manual/index.html`(한 파일 HTML). 위쪽 바 [설명서 보기] 단추와 계정 메뉴 '사용 설명서'는 새 탭이 아니라 **오른쪽 패널**(`ManualPanel.jsx`)로 연다. 처음 폭은 화면의 절반(30~85%, 비율로 기억, 사용자 결정 — 가려지면 닫고 본다). 패널 안에서는 폭과 상관없이 **웹판**으로 본다 — iframe 이 열리면 `ManualPanel.jsx` `WEB_LAYOUT_CSS` 를 넣어 A4 쪽 틀(`.page` 고정 크기, 절대 위치 header/main/footer, 표지)을 푼다(새 탭과 PDF 는 A4 그대로). 설명서를 다시 만들 때 이 클래스 구조, 760px 이하 배치와 `data-sec` 구역 이름, `postMessage({manualSection})` 를 지킬 것. 화면별 구역은 `TopBar.jsx` `manualSection`, PDF 는 따로 배포. 원본은 이 저장소가 아니라 WorkBench `outputs/LB-manual/source`(회사 PC 로컬, 설명서 전용 DB `logbook_manual` + 가상 자료로 찍음, `node make.mjs LB`). 화면 이름이나 올리기 절차를 바꾸면 설명서도 다시 만들고 이 파일을 갈아 끼운다. 내용은 핵심 위주로(사용자 지시).

## 검사
- 백엔드: `backend\.venv\Scripts\pytest.exe -q`(전체 약 15분). 고친 곳만 먼저 돌리고 전체는 끝에 한 번.
- 프런트: `cd frontend; npm test` → `npm run build`.

## 규칙
- **프런트를 고치면 `npm run build` 후 `frontend/dist` 도 커밋한다** — 145 에는 Node 가 없고 dist 를 그대로 쓴다.
- **테스트 DB `logbook_test` 는 모든 세션이 같이 쓴다.** 다른 세션이 pytest 를 돌리는 중이면 기다린다(동시에 돌리면 잠겨서 멈춘다). 같은 세션 안에서도 겹쳐 돌리지 말 것: pytest 는 시작할 때마다 표를 전부 지우고 다시 만든다(`conftest._test_schema`). DB 를 안 쓰는 시험 파일 하나만 따로 돌려도 그렇다(2026-11-24 전체 시험 도중 `test_serve.py` 를 따로 돌려 그 순간 돌던 `test_vocab.py` 가 DB 오류로 실패). 멈췄다고 중간에 끊으면 표 지우기가 반쯤 끝나 다음 실행이 `Can't DROP ...` 로 실패한다 → `SET FOREIGN_KEY_CHECKS=0` 후 `logbook_test` 의 표를 모두 DROP 하고 다시 돌린다(2026-10-19).
- **작업 폴더도 여러 세션이 같이 쓴다** — 커밋할 때 `git add -A` 금지, 이 세션이 고친 파일만 골라 add 하고 커밋 전에 `git status` 로 확인한다(2026-10-19 다른 세션의 39 미커밋 작업이 섞여 푸시됨).
  - **dist 도 섞인다** — 다른 세션의 미커밋 프런트 변경이 있으면 `npm run build` 결과에 그 코드가 들어가 145 에 배포된다. 그때는 `git worktree add --detach <scratchpad>\wt HEAD` 로 깨끗한 사본을 만들고 이 세션이 고친 파일만 복사해 거기서 테스트·빌드한 뒤 그 `frontend/dist` 를 가져와 커밋한다(node_modules 는 junction, 끝나면 junction 부터 지우고 `git worktree remove`)(2026-11-06, 55·56 배포 때).
- **사이드 메뉴를 늘리지 않는다** — 새 화면은 기존 메뉴 아래 위쪽 탭(`components/shell/SectionTabs.jsx`, 살펴보기·관리가 이 방식)이나 화면 안 단추로 넣는다. 메뉴는 9개 + 관리 1개(51, 2026-11-05 에 7개 → 2026-11-19 사용자 결정으로 '나의 메모'(64)를 더해 8개 — 날마다 따로 찾아 들어가는 개인 노트라 예외 → 2026-11-23 사용자 결정으로 '업무별 모음'(69)을 '호선' 아래에 더해 9개 — 호선처럼 목록에서 고르는 목적지 화면이라 탭으로 숨기면 처음 맡은 사람이 찾지 못한다 → 2026-11-24 사용자 결정으로 '활동 로그'를 관리 › 활동 로그(`/admin/log`, API `/api/audit` 도 관리자만)로 옮겨 8개 — 누가 언제 무엇을 했는지가 사번과 함께 다 보여서. 옛 주소 `/log` 는 넘긴다 → 2026-11-30 사용자 결정으로 '비슷한 모델 찾기'를 검색 화면의 셋째 탭 [자료 | 문서 본문 | 비슷한 모델](`SearchModeTabs.jsx`)로 옮겨 7개 — 모델 미리보기와 초안 카드에서 바로 들어가는 찾기 도구라 메뉴가 따로 필요 없다. `/similar` 에서는 '검색' 메뉴가 켜진다).
- **알려진 결함(2026-11-20 설명서 촬영 중 발견)**: ~~올린 직후 확정하면 MySQL 1213 교착으로 500~~ → **2026-11-23 고침**(68 0단계): 본문 추출 작업이 파일 행(외래 키 공유 잠금) → 자료 행 순서로 잠가 확정(자료 → 파일)과 엇갈렸다. 추출이 호선을 찾으면 자료 행부터 잠그고(`extract/job.run_extract`), 확정 API 와 자동 확정은 1213 이면 다시 시도한다(`service.with_deadlock_retry`, 파일 이동이 멱등이라 안전). 활동 기록에 검토 서명자가 사번으로 보이는 경우는 아직 원인 미확인.
- **휴지통은 버린 사람의 것(2026-11-25 사용자 결정)**: 목록은 자기가 버린 것만, LV3 은 [모두]로 전체(`GET /api/trash?scope=all`). 영구 삭제는 LV3 또는 자기가 버린 자기 자료(`DELETE /api/trash/{id}`, `entries/trash_owner.py`). 버린 사람은 감사 기록 `ENTRY_TRASH`, `DRAFT_DISCARD` 의 가장 최근 사람(없으면 올린 사람) — 휴지통으로 보내는 새 경로를 만들면 이 두 감사 동작 중 하나를 꼭 남길 것.
- 스키마를 바꾸는 테스트에는 `@pytest.mark.fresh_schema`(README '개발 PC' 끝).
  전체 시험이 출력 없이 멈추면 끊기 전에 `SHOW FULL PROCESSLIST` 를 본다 — 2026-11-30 `test_access_15` 에서 같은 pytest 프로세스의 쉬는 연결(트랜잭션 연 채)이 conftest 의 표 재생성(`drop_all`)을 'Waiting for table metadata lock' 으로 40분 막았다(재현 안 됨, 원인 미확정). 끊으면 기다리던 ALTER 가 실행돼 위 `Can't DROP` 상태가 된다.
- **보고서 본문 색인 추출기(22, `report_index/extractors.py`)의 결과를 바꾸면 `VERSION` 을 올린다** — 캐시 폴더가 바뀌어 145 가 보고서 전부를 다시 뽑는다(OCR 포함 몇 시간, 2026-11-30 v4). 145 에는 Tesseract 5.3.3 + kor 가 있다(README 운영 참고).
- 계획 문서는 `docs/plans/YYYY-MM-DD-logbook-NN-<주제>.md`, 번호는 `docs/plans/README.md` 표에 올린다. 다른 계획이 미리 잡아 둔 번호(예: 32 가 33·34 예약)는 건너뛴다. 다른 세션이 커밋 전에 번호를 잡았을 수 있으니 문서를 만들기 직전에 `docs/plans` 폴더와 표를 다시 본다(2026-11-05 — 52 가 두 세션에서 겹쳐 결론·검토 서명을 53 으로 옮김).
- **개발 이력(업데이트 이력)** = `backend/app/changelog/changelog.json`, 관리자가 관리 › 업데이트 이력(`/admin/updates`)에서 본다(46).
  사용자가 **"변경사항 기록해" · "업데이트 이력 작성해" · "개발 이력에 등록해"** 라고 하면 지난 기록 뒤의 커밋을 보고 이 파일의 `items` 맨 앞에 더한다(2026-10-22 지시).
  - **큰 범주로만 적는다.** 한 항목 = 사용자가 체감하는 기능 하나·개선 묶음 하나(보통 하루 1~3건). 같은 기능의 후속 수정·문구 손질·버그 수정·리팩터링·테스트·문서·데모·빌드 커밋은 따로 적지 않고 그 기능 항목에 합친다(필요하면 `points` 한 줄).
  - 이미 있는 항목의 후속이면 새 항목 대신 그 항목의 `summary`·`points` 를 고친다. 제목은 주간 보고에 쓸 수준의 한 줄, `summary` 는 사용자에게 무엇이 좋아졌는지 한 문장.
  - 날짜는 실제 커밋일, 요청자가 있으면 `requester`, `status` 는 배포 뒤에도 실제로 남은 일(예: 145 `.env` 키)이 있을 때만. 화면 문구에 em dash 금지(테스트가 잡는다).
  - 끝나면 커밋·푸시 → 145 Update 로 반영(프런트 빌드 불필요). 요청 없이는 이 파일을 고치지 않는다.
- **업데이트 안내(70)** = `backend/app/update_notes/notes.json`(새 안내가 맨 앞, 그림은 같은 폴더 `img/`), 사용자 화면 `/update-notes/<id>` 가 곧 공유 주소, 관리 › 업데이트 안내에서 주소 복사.
  사용자가 **"업데이트 안내 써"** 라고 하면 사용 방법이 바뀐 기능만 한 건씩 맨 앞에 더한다(작은 수정은 업데이트 이력에만). 형식과 쓰는 법은 계획 70 '새 안내 쓰는 법', 가운뎃점과 em dash 금지(시험이 잡는다). 요청 없이는 이 파일을 고치지 않는다.
- 개발 PC 는 사내 PLM 에 닿지 않는다 — PLM 실제 조회는 145 에서 확인한다(README '사내 PLM 선박 정보 (30)').
- **로그인은 사번만(비밀번호 없음)으로 둔다** — WorkBench 도 사번만이라 LogBook 만 막아도 `/sso` 로 우회되고, 직접 주소 접속도 열어 둔다(2026-10-20 결정). 본인 확인을 붙이려면 Hi-TESS 전체(`hitess-core`)에서 다룬다.

## 배포 (145)
개발 PC 에서 커밋·푸시 → 145 Server Manager ⟳ Update(git pull · requirements 바뀌면 pip install · 재시작).
145 는 Server Manager 한 창이 API·Worker·보고서 색인 워커를 띄운다(작업 스케줄러 없음, 41). `server_manager.py`·`serverguard/` 를 바꾼 업데이트는 Update 뒤 **창을 X 로 닫고 다시 열도록** 알린다(Update 는 창 메모리의 옛 코드로 다시 띄운다).
주소는 `http://hitess.hd.com/logbook`(2026-11-30 DNS 변경, = 10.14.42.145). 80번은 **Hi-TESS 안내 페이지**(`app/portal`, Server Manager 'Portal')가 받아 메인 페이지를 보이고 `/logbook` 은 9095, `/wbdownload` 는 `/download/workbench`(회원 확인 뒤 9091 `/download`), `/wbupdates` 는 WorkBench 업데이트 안내(9091 `/updates/`)로 302 넘긴다. `/lab`(연구실 전용)은 구조시스템연구실만, 그 안의 협의체는 LV3 만 — 본인 확인은 LogBook `/portal/login`(Windows 계정)과 서명 쿠키 `hitess_portal`, 사번만 로그인으로 열지 말 것(`routers/portal_auth.py`). 사용자 게시판(`/board`)과 Download(`/download/<id>`)도 같은 확인으로 WorkBench 회원만, 미가입은 `/join`(계획 77). 게시판 저장 `backend/logs/portal/board.sqlite3` 는 MySQL 백업에 안 들어간다(넘길 곳은 `portal/portal.json`). API 는 9095 만 연다(`LOGBOOK_EXTRA_PORTS` 기본 없음 — 80 을 넣으면 안내 페이지와 다툰다). 예전 이름 `logbook.hd.com` 은 DNS 에 남아 있어 그 이름으로 온 요청은 `portal.json` `legacy_hosts` 가 경로째 9095 로 넘긴다 — 지우지 말 것(2026-11-30 사고: 80번을 넘긴 직후 예전 즐겨찾기, 공유 주소, `/sso` 가 모두 404). 넘기기를 역방향 프록시로, 또는 Windows 포트 전달(netsh portproxy)로 바꾸지 말 것(모든 사용자가 127.0.0.1 로 보여 Windows 로그인 제한기가 한 사람으로 센다 — README 맨 위).
**게시판 메일 알림(2026-12-03, `app/portal/mailer.py`)**: 새 글과 사용자 댓글을 EWS(`exmail.hd.com`, pywin32 sspi 인증)로 늘 `hitess@hd.com` 자신에게 보내고, 받는 사람은 그 메일함의 받은 편지함 규칙(보낸 사람 Hi-TESS + 제목에 `[Hi-TESS 게시판]` → 리디렉션)이 정한다(OWA 에서 Hi-TESS 사서함을 따로 연 창의 옵션 › 메일 › 자동 처리 › 받은 편지함 및 비우기 규칙, 받는 사람 조건은 넣지 않는다 — 알림은 Hi-TESS 자신에게 온다). 제목 머리 `SUBJECT_TAG` 를 바꾸면 규칙도 같이. 개발자 답변과 상태 변경은 게시판 화면과 메일에서 누가 했든 `board.ANSWER_NAME`(Hi-TESS)로만 보이고(2026-12-03 사용자 결정, 실제 답변자는 DB `replies.author_id` 에 남고 관리자 화면에만 괄호로 보인다. 사용자 화면과 메일에 넣지 말 것), 작성자 사번을 사내 주소록(EWS ResolveNames)에서 찾아 그 사람에게 보낸다(못 찾으면 보내지 않고 로그만). 메일 서명에는 소속과 바로 가기만 싣고 개인 이름, 메일 주소, 내선은 넣지 않는다(2026-12-03 사용자 결정, `mailer.signature_html`. `portal.json` `contact` 의 나머지 값은 메인 페이지 안내만 쓴다). 계정은 145 `.env` 의 `HITESS_MAIL_USER`, `HITESS_MAIL_PASSWORD`(없으면 알림만 꺼짐). 로그인이 한 번 거부되면 계정 잠김을 막으려고 Portal 재시작 전까지 보내지 않는다(기록 `backend/logs/portal/mail.log`). 끊겨도 모르는 일을 막으려고 관리자 게시판 화면에 발송 상태를 보인다(정상이면 목록 머리에 작은 한 줄, 실패나 멈춤이면 목록과 글 화면에 빨간 안내). 상태는 `mail-status.json`(같은 폴더), Portal 이 뜬 1분 뒤와 12시간마다 메일 없이 로그인만 점검한다(`Mailer.check_now`, 보내는 주소 ResolveNames). 시험은 `python -m app.portal.mailer --test --to <주소>`. **업데이트 안내 연결(78, 2026-12-04)**: 글 화면 옆 칸 '업데이트 안내 연결'은 `portal.json` `board.note_linkers` 사번만(관리자 전체가 아님, 사용자 결정). 연결 기록은 `board.sqlite3` `note_links`, 안내 파일(notes.json, updates.json)은 고치지 않는다. 연결해도 메일은 보내지 않는다(같은 날 사용자 결정). 포털은 WorkBench 안내 목록을 10분 저장해 쓰지만 연결 칸은 열 때 바로 다시 읽는다(`_note_choices`, Update 직후 새 안내가 없던 신고). 관리자 옆 칸 맨 위에 상태만 바꾸는 '처리 상태' 칸. **접속 통계 `/stats`(2026-12-04 재구성)**: 공개 그대로, 게시판 처리 현황만 관리자 쿠키일 때(`_peek_user`, 확인하러 보내지 않음). 서로 다른 PC 는 하루 안에서만 가린 수라 여러 날을 더하지 말고 평균만(`stats_model`). 새 짧은 주소는 `STATS_DOORS` 에 넣어야 이름이 붙고, 없으면 '그 밖'으로 모인다. LogBook 관리 탭 끝 '접속 통계'가 이 화면을 새 탭으로 연다(`SectionTabs` 의 `href` 탭). 게시판 그림(2026-12-03)은 `backend/logs/portal/board-files/`(MySQL 백업에 안 들어감, `board.sqlite3` 와 같이 복사), 종류는 파일 앞 바이트로만 정한다(SVG 금지).
`backend\.env` 는 git 밖이라 Update 로 바뀌지 않는다 — 새 설정 키가 생기면 145 `.env` 에 손으로 넣도록 알린다. 처음 설치·설정은 README '145 서버'.

## 145 데이터 검증 (사용자가 요청할 때만)
"145 데이터 검증해 / 분류 제대로 됐는지 봐" 같은 요청이면 개발 PC 에서 145 운영 자료를 점검·정리한다(2026-11-05 첫 실행 — 분류 5건 채움, 중복 1건 휴지통).
- **API 로만 한다** `http://10.14.42.145:9095` — 관리자 사번 `/api/auth/login`(사번만) → Bearer 토큰 → 끝나면 `/api/auth/logout`. MySQL 직접 수정 금지(145 계정은 localhost 전용이라 접속도 안 되고, 고치면 `entry.json`·감사 기록과 어긋난다). 공유 폴더도 손대지 않는다.
- **읽기**: `/api/search?drafts=true&limit=200`(전체 자료) · `/api/vocab?kind=zone|target`(분류 목록) · `/api/vocab/unlisted?kind=…`(목록 밖 값) · `/api/admin/cleanup/titles`(제목 정리 후보) · `/api/entries/{id}`(파일·sha256).
- **볼 것**: 호선 없음인데 공용(`no_hull`) 아님 · 구역/대상 빠짐 · 목록 밖 분류 값 · 같은 sha256 파일의 중복 자료 · 제목과 분류 어긋남 · PLM 선종 빈 호선. `/api/admin/cleanup/missing` 은 BDF 자료의 호선만 보므로 이것만 믿지 않는다.
- **분류 관례(2026-12-03 재검토 결정)**: 위치와 상관없는 자료(공용 기초 자료, 배관 서포트, 해석 기법)는 구역을 비운다. 구역 '기타'는 목록에 없는 실제 위치에만 쓴다(구역은 43부터 선택 칸, 선박 지도도 빈 칸을 '위치 없는 자료'로 본다 — '해당 없음' 값을 따로 만들지 않는다). 대상 동의어는 번역과 하위 종류(Chock, Seat 등)가 섞여 있어 제목 구별자에서 지우지 않는다(`quality.TitleContext.phrases`). 새 대상 용어를 만들면 한글과 영어 표기를 동의어로 같이 넣는다(과제 엑셀 대상 원문 자동 맞춤과 검색이 동의어로만 맞춘다). 이 정리 뒤 구역: 빈 칸 74, 상갑판 43, 선미부 20, 화물창 13, 기관실 12, 선저부 9.
- **고치기**: 결과를 표로 보고하고 승인받은 뒤 `POST /api/entries/bulk-classify` — 먼저 `dry_run: true`, 적용 뒤 다시 읽어 확인. 중복은 sha256 재확인 후 `DELETE /api/entries/{id}`(휴지통, 복원 가능). 영구 삭제는 하지 않는다. 임시 스크립트는 scratchpad 에 둔다.
