# 81 Hi-TESS 서버 콘솔 (145 의 두 서버를 창 하나로)

작성 2026-12-07, 상태: **145 반영**(2026-12-07, 콘솔로 두 서버 운영, 시작 프로그램은 콘솔 하나, `LogBookWatchdog` 과 `HiTessWatchdog` 등록. 콘솔 확장 `2036c8b`, 후속 `e65abe3` `be63e07`. 남은 것: 와치독이 죽은 관리 프로그램을 되살리는지 실측. WorkBench 쪽은 다른 세션의 커밋 `a722595` 에 함께 들어갔다), 관련: 41(Server Manager 가 Index 를 띄움), 77(Hi-TESS 메인 페이지, Portal)

## 배경
사용자 요청(2026-12-07): "WorkBench 서버와 LogBook 서버를 따로 실행하여 열어야 되고 창도 개별 창이니까 찾아서 배치해야 하고 등등의 문제가 너무 번거롭다. 서버를 합치자는 말은 아니다. 하나의 창에서 관리하고 싶다. 하나만 켜도 두 서버가 모두 켜지고, 이 창에서 각 서버의 상태를 확인할 수 있고, 이 창 하나만 보면 확인되도록."

지금 145 의 모습(2026-12-07 조사):

| | WorkBench (9091) | LogBook (9095) |
|---|---|---|
| 관리 창 | `HiTessWorkBenchBackEnd\server_manager.py`(981줄, `HiTESS_Server.bat`), uvicorn 하나 | `backend\server_manager.py`(778줄, `Logbook_Server.bat`), API, Worker, Index, Portal(80번) |
| 파이썬 | `WorkBenchEnv` | `backend\.venv`(3.11) |
| 창이 죽으면 | 작업 스케줄러 `HiTessWatchdog`(5분마다와 로그온 때, `server_watchdog.py`)가 `HiTESS_Server.bat` 를 다시 실행 | **살리는 것이 없다.** 80번 메인 페이지도 같이 꺼진다 |
| 업데이트 | 창의 ⟳ Update: 중지, pull, pip, 재시작 | 창의 ⟳ Update: pull(도는 채로), 중지, pip, 재시작 |
| 기록 | `logs\server_events.jsonl`, `server_manager.pid`, 날짜별 로그 | 같은 이름, 프로세스별 `logs\<subdir>\YYYYMMDD.log` |
| `serverguard/` | 7개 파일, 내용은 LogBook 과 갈라짐 | 7개 파일 |

번거로운 점: 두 창을 따로 켜고, 찾아서 배치하고, Update 와 상태 확인을 창마다 따로 한다.

## 목표
145 에서 **창 하나(서버 콘솔)**만 켜면 두 서버가 모두 켜지고, 그 창 하나에서 두 서버의 상태를 보고 Update 와 재시작을 한다.

## 결정
| | 내용 | 이유 |
|---|---|---|
| D1 | 서버(감시와 재시작)는 지금처럼 **서버마다 따로** 둔다. 콘솔은 보이는 창만 하나로 만든다 | 한쪽이 죽어도 다른 쪽은 산다. 두 서버는 파이썬 가상환경도 달라 한 프로세스로 묶을 수 없다 |
| D2 | 두 `server_manager.py` 에 창을 숨긴 채 도는 `--hidden` 을 더한다. 콘솔이 이 모드로 띄운다 | 감시, 재시작, Update 코드를 다시 짜지 않고 그대로 쓴다 |
| D3 | 콘솔과 관리 프로그램은 **파일로만** 주고받는다. 관리 프로그램이 `logs\control\status.json` 을 3초마다 쓰고, 콘솔은 `logs\control\req-*.json` 요청 파일을 놓는다 | 새 포트를 열지 않는다. 콘솔이 없어도 관리 프로그램은 그대로 돈다 |
| D4 | 콘솔을 닫아도 서버는 계속 돈다. 서버를 끄는 것은 콘솔의 [모두 끄기](확인 창) | 화면 정리하다 실수로 서버를 끄는 일을 막는다 |
| D5 | 콘솔 코드는 LogBook 저장소(`backend/server_console/`)에 둔다. 실행 파일 `HiTESS_Console.bat`(저장소 맨 위) | 145 에 이미 받아져 있어 LogBook Update 로 같이 갱신된다. 두 서버를 함께 다루는 Portal 도 이 저장소에 있다 |
| D6 | 145 의 경로(WorkBench 백엔드 폴더, 그 파이썬)는 git 밖 `backend/server_console/console.local.json` 에 둔다 | PC 마다 다른 값은 git 에 넣지 않는다 |
| D7 | 옛 실행 방법(`Logbook_Server.bat`, `HiTESS_Server.bat` 를 눌러 창으로 띄우기)은 그대로 남긴다 | 콘솔이 고장 나도 예전처럼 띄울 수 있다 |
| D8 | 콘솔은 `status.json` 이 없는 옛 관리 프로그램도 PID 파일과 헬스 주소로 '돌고 있음'까지는 보인다. 그 서버의 단추는 끈다 | WorkBench 쪽을 먼저 고치지 않아도 콘솔을 쓸 수 있다(반영 순서가 자유롭다). 옛 프로그램은 요청 파일을 읽지 못한다 |
| D9 | 되살리기(관리 프로그램이 죽었을 때 다시 띄우기)는 **서버마다 한 곳만** 맡는다. WorkBench 는 지금의 `HiTessWatchdog`, LogBook 은 1단계에서 같은 와치독을 들인다. 콘솔은 켤 때 없는 관리 프로그램을 띄우는 것 말고는 되살리지 않고, 꺼짐과 '관리 프로그램 없이 서버만 돎'을 빨갛게 보이고 [다시 띄우기] 단추만 둔다 | 두 곳이 같이 살리면 복구 횟수 제한이 겹치고 서로 띄운 것을 죽인다(Codex 검토 2026-12-07) |
| D10 | 중복 실행 막기는 PID 파일이 아니라 **이름 있는 뮤텍스**(`Global\\HiTESS-<서버>-manager`, 콘솔은 `...-console`)를 시작 직후 잡아 끝날 때까지 쥔다. PID 파일은 콘솔과 와치독이 읽는 용도로 남긴다 | PID 파일은 '검사하고 쓰기' 사이에 두 프로세스가 함께 통과할 수 있다. 로그온 때 콘솔과 와치독이 동시에 띄우는 경우가 바로 이것이다 |

## 화면

```
┌ Hi-TESS 서버 콘솔 ───────────────────────────────────────────────┐
│ WorkBench :9091                  │ LogBook :9095                │
│ ● API      정상  응답 0.08초      │ ● API     정상  응답 0.05초   │
│                                  │ ● Worker  정상               │
│ 해석 진행 중 2건 (대기 0)          │ ● Index   정상               │
│                                  │ ● Portal  정상  (80번)        │
│ 커밋 a1b2c3d                      │ 커밋 86b09ec                  │
│ [⟳ Update] [재시작] [로그 폴더]    │ [⟳ Update] [재시작] [로그 폴더]│
├──────────────────────────────────┴──────────────────────────────┤
│ 사건 기록 (두 서버 합침, 최신이 위)                                │
├─────────────────────────────────────────────────────────────────┤
│ 로그 [WorkBench 관리 | WB API | LB 관리 | LB API | Worker | Index | Portal] │
└─────────────────────────────────────────────────────────────────┘
메뉴: [모두 끄기] [모두 켜기] [관리 창 보기(문제 볼 때)]
```

- 점(●) 색: 초록 정상, 노랑 다시 띄우는 중이거나 헬스 의심, 빨강 멈춤이나 좀비, 회색 의도해서 끔.
- 서버 칸 머리에 관리 프로그램 상태: '정상', '응답 없음'(status.json 이 15초 넘게 안 바뀜), '꺼짐'(PID 가 없음), '옛 방식'(D8).
- WorkBench [⟳ Update] 와 [재시작]은 해석이 돌고 있으면 'N건이 끊깁니다' 확인 창을 먼저 띄운다.
- Update 가 도는 동안 그 칸에 단계(1/4 pull, 2/4 중지 ...)가 보이고, 끝나면 이전 커밋과 새 커밋.
- 로그 칸은 고른 파일의 끝 200줄을 2초마다 따라간다(날짜가 바뀌면 새 파일).

## 무엇

### 1단계. LogBook 관리 프로그램에 콘솔 연결 (이 저장소)
1. `serverguard/control.py`(새 파일, 두 저장소에 **같은 내용**으로 둔다. 머리에 `PROTOCOL = 1`)
   - `write_status(log_dir, data)`: 임시 파일에 쓰고 `os.replace`. 읽는 쪽이 파일을 쥐고 있어 실패하면 다음 주기에 다시 쓴다(예외를 밖으로 내지 않는다).
   - `read_status(log_dir)`: 깨졌거나 쓰는 중이면 None.
   - `put_request(log_dir, action, **args)`: `req-<시각>-<난수>.json` 을 임시 이름으로 쓰고 바꿔 단다.
   - `take_requests(log_dir, now)`: 오래된 순으로 꺼내 지운다. **2분 넘은 요청은 실행하지 않고 버린다**(관리 프로그램이 꺼져 있던 사이에 쌓인 Update 가 한참 뒤에 실행되지 않게). 버린 것은 사건 기록에 남긴다.
   - 요청 종류: `update`, `restart`(대상 all 이나 프로세스 이름), `stop_all`, `start_all`, `show_window`, `hide_window`, `quit`.
   - 요청마다 `id` 와 **대상 인스턴스**(`status.json` 의 `instance` = 관리 프로그램 PID + 시작 시각)를 싣는다. 인스턴스가 다르면 실행하지 않고 '다른 인스턴스'로 답한다(죽기 직전에 놓인 요청을 새로 뜬 관리 프로그램이 실행하지 않게).
   - 꺼낼 때 `req-*.json` 을 `taken-*.json` 으로 바꿔 달아 선점하고, 실행을 마치면 결과를 `status.json` 의 최근 요청 목록에 싣고 지운다. 시작할 때 남은 `taken-*` 는 실행하지 않고 '중단됨'으로 기록한다(실행 도중 죽었을 수 있어 다시 하지 않는다).
   - 파일 바꿔 달기(`os.replace`)가 읽는 쪽 때문에 실패하면 0.1초 간격 5번까지 다시 하고, 그래도 안 되면 다음 주기로 넘긴다. 읽는 쪽은 실패하면 마지막으로 읽은 상태를 쓰고 '판독 불가' 표시만 더한다.
2. `server_manager.py`
   - `--hidden`: 시작할 때 `root.withdraw()`. 중복 실행 경고(`messagebox.showwarning`, 이 파일의 유일한 메시지 상자)는 숨김 모드에서는 띄우지 않고 사건 기록만 남기고 끝낸다(보이지 않는 창이 확인을 기다리며 멈추지 않게).
   - 3초마다 `status.json`: 관리 프로그램 PID, 시작 시각, 숨김 여부, 프로세스별(이름, 상태, PID, 시작 시각, 오늘 재시작 횟수, 다음 재시작 예정 시각), 헬스(상태, 마지막 정상 시각, 응답 시간), 커밋, Update 중인지와 단계, 마지막 Update 결과(시각, 성공, 이전과 이후 커밋, **관리 프로그램 코드가 바뀌었는지**), 최근 요청 10건의 결과.
   - 2초마다 `take_requests` 를 읽어 실행한다. **`_toggle_all` 은 쓰지 않는다**(중복된 `stop_all` 이 서버를 다시 켠다). 멱등인 `start_all()`, `stop_all()` 을 새로 두고 창의 단추도 이것을 부른다. `stop_all` 은 예약된 자동 재시작도 취소한다.
   - 요청은 한 번에 하나씩: Update 가 도는 동안 온 요청은 'Update 진행 중'으로 답하고 버린다(Update 마지막 단계가 중지 요청을 덮어 다시 켜는 일을 막는다).
   - `_on_ui_and_wait` 가 시간을 넘기거나 화면 스레드 함수가 실패하면 Update 를 거기서 멈추고 실패로 남긴다(지금은 넘겨도 pip 와 재시작으로 진행한다).
   - 창의 로그 줄(`_log`)을 `logs\manager\YYYYMMDD.log` 에도 쓴다(숨김 모드에서 Update 진행을 콘솔이 보이게).
   - 숨김 모드는 `pythonw.exe` 로 돌아 표준 오류가 없다. `sys.stderr` 와 `sys.excepthook`, `threading.excepthook`, Tk 의 `report_callback_exception` 을 `logs\manager\` 파일로 돌린다.
   - `status.json` 은 화면 스레드(`root.after`)에서 쓴다. 그래서 화면 스레드가 막히면 `status.json` 이 멈추고, 콘솔은 15초 뒤 '응답 없음'으로 알아챈다.
   - 뮤텍스(D10)로 중복 실행을 막는다.
   - LogBook 와치독: WorkBench `server_watchdog.py` 를 옮겨 오고 작업 스케줄러 작업 `LogBookWatchdog`(5분마다와 로그온 때)를 등록하는 스크립트를 둔다(D9). 판정은 아래 '고칠 기존 결함'을 반영한 것으로.
   - Update 가 `server_manager.py` 나 `serverguard/` 를 바꿨으면 결과에 표시한다(지금도 '창을 X 로 닫고 다시 열어야' 반영된다). 콘솔은 이것을 보고 안내와 [관리 프로그램 다시 띄우기] 단추를 보인다.
3. 시험: `control.py` 의 순수 함수(오래된 요청 버리기, 깨진 파일, 동시 쓰기)와 요청을 함수로 잇는 부분. tkinter 창은 띄우지 않는다.

#### 1단계 결과 (2026-12-07)
- 만든 것: `serverguard/control.py`(파일 약속, 관리 프로그램 판정 `is_manager_of`), `serverguard/singleton.py`(뮤텍스), `server_manager.py`(숨김 모드, status.json, 요청, 멱등 `_start_all`/`_stop_all`, Update 중지 실패 시 멈춤, `logs\manager\`), `server_watchdog.py`(WorkBench 것을 옮기고 판정과 되살리기를 고침), `ops/install-watchdog.ps1`(작업 `LogBookWatchdog`).
- **기존 결함 둘을 같이 고쳤다.**
  1. 관리 프로그램이 `mainloop` 전에 자식을 띄워, 그 사이 출력이 나오면 로그를 읽는 스레드가 `main thread is not in main loop` 로 죽었다. 그 자식의 출력을 아무도 읽지 않으니 파이프가 차면 자식이 멈출 수 있다(API 라면 3분 뒤 좀비 재시작). 이제 `mainloop` 가 돈 뒤에 띄운다. 145 에서 실제로 이 일이 있었는지는 확인 안 함(사건 기록에서 `manager_start` 몇 분 뒤 `zombie_detected` 가 있으면 이것).
  2. 남은 프로세스 훑기(`_kill_strays`)가 한 번에 약 3초(개발 PC, 프로세스 454개)인데 자식마다 따로 훑어 시작과 Update 마다 화면이 약 9초 더 멈췄다. 이제 한 번에 훑는다.
- 확인: 시험 73개 통과(`test_serverguard_control.py`, `test_server_manager_update.py`, `test_server_watchdog.py`). 관리 프로그램을 임시 폴더에 복사해 가짜 API(19095)와 가짜 자식으로 숨김 모드를 실제로 돌려 시작, 중복 실행 차단(경고 창 없이 끝남), API 재시작, 모두 끄기 두 번, 모두 켜기, 이전 인스턴스 요청 버림, Update 실패 기록, 끝내기(남은 프로세스 0개, `stderr.log` 비어 있음)를 봤다.
- 확인 안 한 것: 창 모드를 눈으로 보기(같은 코드에 창만 보임), 작업 스케줄러에서 와치독이 실제로 되살리기, Update 가 도는 동안 온 요청을 거절하는 것(코드만).

### 2단계. 서버 콘솔 (이 저장소)
- `backend/server_console/`: `__main__.py`(시작), `config.py`(`console.local.json` 읽기, 없으면 LogBook 만 보이고 WorkBench 칸에 '경로 설정 필요'), `servers.py`(관리 프로그램 찾기, 띄우기, 상태 읽기, 요청 보내기), `ui.py`(tkinter 화면, 지금 관리 창과 같은 어두운 색).
- 실행: `HiTESS_Console.bat` → `backend\.venv\Scripts\pythonw.exe -m server_console`(콘솔 창 없음). 콘솔 자체도 PID 파일로 하나만 뜨고, 두 번째로 켜면 떠 있는 창을 앞으로 가져온다.
- 켤 때: 서버마다 관리 프로그램이 살아 있으면(PID 파일 + 프로세스 명령줄에 `server_manager.py`, WorkBench 와치독과 같은 판정) 붙고, 없으면 그 서버의 파이썬으로 `server_manager.py --hidden` 을 띄운다. 콘솔과 떨어진 프로세스로 띄운다(`DETACHED_PROCESS`, 가능하면 `CREATE_BREAKAWAY_FROM_JOB`, WorkBench 와치독 `revive` 와 같은 방식). 그래야 콘솔을 닫아도 서버가 산다.
- 켜져 있는 동안: 되살리지 않는다(D9). 관리 프로그램 꺼짐, '관리 프로그램 없이 서버만 돎'(고아), 와치독 포기(`watchdog_giveup`)를 빨갛게 보이고 [다시 띄우기]를 둔다. 고아 상태에서 다시 띄우면 새 관리 프로그램이 그 포트의 프로세스를 끝내고 띄우므로, WorkBench 는 해석 수를 먼저 확인 창으로 보인다.
- 해석 수: WorkBench 의 로컬 전용 주소(3단계)를 5초마다. 없으면 그 줄을 숨긴다.
- 사건 기록: 두 `server_events.jsonl` 의 최근 50줄을 시각으로 합친다. 사건 이름은 한국어로 바꿔 보인다(모르는 이름은 그대로).

#### 2단계 결과 (2026-12-07)
- 만든 것: `backend/server_console/`(`config.py` 설정, `servers.py` 상태 모으기와 조작, `ui.py` 화면, `__main__.py` 시작점), `HiTESS_Console.bat`(저장소 맨 위), `console.local.example.json`(145 에서 `console.local.json` 으로 복사, git 밖).
- 켤 때 띄우기는 '관리 프로그램도 없고 서버도 응답하지 않는' 서버만 한다. 서버만 응답하면(고아) 띄우지 않는다(새 관리 프로그램이 그 서버를 끄므로). 이때와 꺼짐, 응답 없음(status.json 멈춤), 옛 방식(창 모드) 상태에서 [관리 프로그램 다시 띄우기]가 켜진다(확인 창).
- 콘솔을 두 번 켜면 두 번째는 떠 있는 창을 앞으로 불러내고 끝난다(뮤텍스 + `logs/control/console-raise`). 콘솔 코드가 바뀌면(Update) 위에 [콘솔 다시 열기].
- `HiTESS_Console.bat` 에 `chcp` 를 넣지 말 것: 넣었더니 파일을 읽는 도중 코드 페이지가 바뀌어 뒤 줄을 엇갈려 읽었다(한글 줄이 명령으로 실행됨).
- 확인: 시험 82개 통과(`test_server_console.py` 9개 더함). 가짜 WorkBench(19091, 해석 2건)와 가짜 LogBook(19095)을 임시 폴더에 두고 콘솔을 실제로 켜서 창을 찍었다. 두 관리 프로그램을 숨김 모드로 띄움, 콘솔을 닫아도 서버가 삶, 다시 켜면 새로 띄우지 않고 붙음, 꺼 둠과 꺼짐 표시, bat 실행(pythonw, 오류 기록 없음)을 봤다.
- 확인 안 한 것: 단추를 실제로 눌러 보기(요청 파일 경로는 1단계에서 확인), '서버만 돎' 화면(시험에서 관리 프로그램을 죽이자 가짜 API 도 출력 파이프가 끊겨 같이 끝났다. 판정은 단위 시험으로만), 콘솔 다시 열기.
- 시험이 실제 `backend/logs` 에 사건을 쓰던 것을 고쳤다(`test_stop_failure_aborts_before_pip`, 개발 PC 기록 4줄은 지움).

### 3단계. WorkBench 쪽 (WorkBench 저장소, 따로 커밋)
- `serverguard/control.py` 를 1단계와 **같은 파일**로 복사, `server_manager.py` 에 1단계 2번과 같은 변경.
- `server_watchdog.py` 의 되살리기를 **pythonw 로 `server_manager.py --hidden` 을 직접** 띄우게 바꾼다(bat 을 `start` 로 띄우면 cmd 창이 남는다). 콘솔과 와치독이 동시에 띄우면 뮤텍스(D10)가 하나를 조용히 끝낸다.
- breakaway 가 막혀 콘솔 분리만으로 다시 띄운 경우 그 관리 프로그램이 작업 스케줄러 작업에 묶인 채 남아 실행 시간 제한(5분)에 같이 끝날 수 있다. 4단계에서 와치독으로 되살린 관리 프로그램이 10분 넘게 사는지 본다.
- `/api/system/local-status`: **127.0.0.1 에서 온 요청만** 받고 실행 중, 대기 해석 수만 돌려준다(로그인 없음, 사번과 작업 내용 없음). 지금의 `/system/queue-status` 는 로그인이 필요해 콘솔이 못 쓴다. Portal 은 넘기기만 하고 내용을 나르지 않으므로 바깥 요청이 127.0.0.1 로 보이는 길은 없다(역방향 프록시를 넣으면 이 전제가 깨진다, 넣지 말 것은 이미 규칙).
- `HiTESS_Server.bat` 가 인자를 넘기게(`python server_manager.py %*`).

#### 3단계 결과 (2026-12-07, WorkBench 저장소)
- `serverguard/control.py`, `singleton.py` 를 LogBook 것과 같은 파일로 복사(cmp 로 같음 확인). `serverguard/events.py` 의 `prune_uvicorn_logs` 에 `subdir` 인자(manager 로그 정리용).
- `server_manager.py`: `--hidden`, 뮤텍스(`HiTESS-workbench-server-manager`), status.json 과 요청 처리, X 는 숨김 모드에서 창만 숨김, 서버는 mainloop 뒤에 띄움, 다른 백엔드의 관리 프로그램을 중복으로 보지 않음. Update 는 WorkBench 순서(먼저 끄고 pull)를 지키되 **중지를 기다리고, pull 이 실패하면 옛 코드로 다시 켠다**(예전에는 꺼진 채 남았다).
- `server_watchdog.py`: LogBook 판과 같은 판정(이 백엔드의 관리 프로그램인지 경로까지)과 되살리기(pythonw `server_manager.py --hidden`). 콘솔이 없으면 되살린 관리 프로그램이 보이지 않으므로 145 에는 4단계와 함께 반영한다.
- `/api/system/local-status`(127.0.0.1 만, 건수만), `HiTESS_Server.bat` 가 `%*` 를 넘김. 운영 문서 `docs/operations/backend-watchdog-operations-guide.md` 맨 위에 바뀐 점.
- 확인: WorkBench 시험 153개(배선, 와치독, control, local-status, events, runtime health) 통과. 실제 WorkBench 관리 프로그램 사본(포트만 19091, 가짜 API)을 콘솔이 숨김 모드로 띄우고 요청으로 재시작(새 PID), Update(git 없는 폴더라 pull 실패 → 서버 다시 켬), 끄기 두 번, 켜기, 끝내기를 확인했다. 와치독 판정은 떠 있는 두 사본에서 각자 자기 것만 찾았다.
- 확인 안 한 것: 작업 스케줄러에서 와치독이 실제로 되살리는 것(4단계), 실제 uvicorn 과 MySQL 로 도는 관리 프로그램.

### 4단계. 145 에 반영
1. 두 저장소 Update 뒤, **두 관리 창을 X 로 닫는다**(관리 프로그램 코드가 바뀌어 창을 다시 열어야 한다. 이때 서버가 잠깐 멈춘다, 사용자가 적은 시간에).
2. `console.local.json` 에 WorkBench 백엔드 폴더와 `WorkBenchEnv\Scripts\pythonw.exe` 경로를 적는다(145 실제 경로는 그때 확인).
3. `HiTESS_Console.bat` 실행 → 두 서버가 숨김 모드로 뜨는지, 화면에 둘 다 정상으로 보이는지.
4. 시작 프로그램을 콘솔 하나로: `install-autostart.ps1` 이 'Hi-TESS 서버 콘솔' 바로가기를 만들고 옛 'Hi-TESS LogBook' 바로가기를 지운다. WorkBench 쪽에 시작 프로그램 바로가기가 따로 있으면 그것도 뺀다(`shell:startup` 을 보고). `HiTessWatchdog` 작업은 그대로 둔다.
5. 확인: 콘솔에서 LogBook Update, WorkBench 재시작, 콘솔 닫았다 다시 열기(서버는 그대로), 관리 프로그램 하나를 작업 관리자로 끝내기(콘솔이 다시 띄움).
6. 문서: `ops/README.md` 6절, 이 저장소 `CLAUDE.md` '배포 (145)', WorkBench 운영 문서.

#### 4단계 결과 (2026-12-07)
- 145 WorkBench Update 첫 시도는 `HiTESS_Server.bat` 이 '수정됨'이라 pull 이 거부됐다. 내용 차이는 없고 줄바꿈 표시만 달랐다(`git diff` 빈 결과) → `git checkout -- HiTessWorkBenchBackEnd/HiTESS_Server.bat` 후 다시 Update. 옛 관리 프로그램이라 그 사이 서버가 꺼진 채 남았다(3단계에서 고친 결함 그대로).
- 145 경로: WorkBench `C:\KHM\HiTessWorkbench\HiTessWorkBenchGit`, LogBook `C:\KHM\Logbook`. WorkBenchEnv 는 백엔드 안쪽과 한 단계 위 둘 다 있다(관리 프로그램, 와치독, 콘솔 모두 안쪽을 쓴다).
- 콘솔을 처음 켰을 때 WorkBench 가 '옛 방식(창 모드)'이었다(Update 전 옛 코드는 `--hidden` 을 무시하고 창으로 뜬다). Update 뒤 창을 닫고 [관리 프로그램 다시 띄우기] → 두 서버 정상(WorkBench `9b6373e`, 해석 수 표시로 local-status 동작 확인, LogBook `34eadd0`).
- `install-autostart.ps1` 을 콘솔 바로가기로 바꿈(옛 `Logbook_Server.bat`, `HiTESS_Server.bat` 바로가기는 대상 이름으로 찾아 지움). 가짜 시작 폴더로 시험.
- 145 `install-autostart.ps1` 실행(15:45): 옛 바로가기 이름은 예상한 'Hi-TESS LogBook.lnk' 가 아니라 'Logbook_Server.bat - 바로 가기.lnk', 'HiTESS_Server.bat - 바로 가기.lnk' 였다. 대상 파일 이름으로 찾게 해 두어 둘 다 지워지고 'Hi-TESS 서버 콘솔.lnk' 하나만 남았다.
- 145 `LogBookWatchdog` 등록(실행 계정 CF40Admin, 5분 반복 + 로그온 시). WorkBench `HiTessWatchdog` 은 그대로(이번 Update 로 숨김 모드로 되살린다).
- 콘솔 확장(2036c8b)을 145 에서 확인: LogBook 로컬 전용 주소(작업 대기, Worker 신호, 보고서 색인 264/실패 6, 공유 폴더), 웹페이지 칸(PC 8대, 게시판, 메일 정상) 모두 실제 값으로 보였다.
  그때 사건 기록에서 찾은 콘솔 결함: LogBook Update 중에 [모두 켜기]를 누르면 거절된 요청이 '문제'로 세이고, 이미 켜진 서버에도 켜기를 보냈다 → 꺼 둔 서버나 꺼진 프로세스가 있는 서버에만 보내고, 'Update 중이라 받지 않음' 같은 거절은 문제에서 뺐다.
- 와치독 수동 실행(15:47) 결과 0(관리 프로그램이 떠 있어 할 일 없음). 145 에서 Update 뒤 [콘솔 다시 열기]로 새 콘솔 코드 반영도 확인(15:53, '오늘 문제 1' → 없음).
- 로그 탭을 처음 열면 맨 위가 보이던 것(숨긴 탭에 채운 글은 see 가 먹지 않음) → 탭을 열 때 끝으로 내림(`be63e07`, 145 는 다음 Update 때).
- 남은 것: 와치독으로 되살린 관리 프로그램이 10분 넘게 사는지(관리 프로그램을 작업 관리자로 끝내거나 재부팅해서, 사용자가 적은 시간에), 콘솔 [재시작] 단추 한 번.

#### 콘솔 확장: 정보와 기록 (2026-12-07, 사용자 요청 '더 많은 정보와 정확한 로그, 웹페이지 정보')
- 배치: 맨 위 한 줄 판정(모두 정상 / 문제 n건 / 살펴볼 것 n건, 그 아래 목록) → 세 칸 [WorkBench | LogBook | Hi-TESS 웹페이지] → 아래 탭 [사건 기록 | 로그 | 오늘 추이].
  판정 규칙은 `server_console/verdict.py` 한 곳(문제 = 지금 못 쓰거나 곧 못 쓰게 됨, 살펴볼 것 = 사람이 할 일).
- 서버 칸: 프로세스마다 켜진 시간과 PID, 응답 시간과 최근 1시간 가장 느린 값, 오늘 자동 재시작과 비정상 종료 수, 코드와 마지막 Update.
  WorkBench 는 해석 수와 DB 연결, LogBook 은 공유 폴더 연결, 작업 대기(종류별), 실패한 작업, Worker 신호, 보고서 색인 건수.
- LogBook 에 `GET /api/system/local-status`(127.0.0.1 만, 건수만, 콘솔이 15초마다)를 더했다. WorkBench 의 같은 이름 주소와 짝.
- 웹페이지 칸(`server_console/portal.py`): 80번 `/healthz` 응답, 오늘 들어온 PC와 열람 수(지난 7일 평균), 많이 간 곳 3개, 예전 주소 접속,
  게시판 답변 기다림(가장 오래된 날), 메일 알림 상태. Portal 이 남긴 파일(`logs/portal/stats.json`, `board.sqlite3` 읽기 전용, `mail-status.json`)을 직접 읽어
  웹페이지가 죽어도 마지막 숫자가 보인다(접속 수는 Portal 이 30초마다 저장해 그만큼 늦다). 바로 가기 [메인 페이지] [접속 통계] [게시판].
- 콘솔이 쌓는 기록(`server_console/history.py`, `backend/logs/console/`): 조작과 결과(`날짜.log`, 로그 탭 '콘솔 기록', `events.jsonl` 로 사건 기록에 섞임),
  1분 표본(`samples/날짜.jsonl`, 30일 보관, '오늘 추이' 그래프와 응답한 비율의 원천). 콘솔이 꺼져 있던 때는 표본이 없다.
- 사건 기록은 무게(문제, 평상시)로 칠하고 [문제만] 거르기, 로그 탭은 오늘 오류 줄 수와 [오류만] 거르기(새로 붙은 부분만 세어 큰 로그도 매번 다 읽지 않는다).
- 평소 꺼져 있던 [관리 프로그램 다시 띄우기]는 필요할 때만 보이고, [관리 창]과 [로그 폴더]는 [더 보기] 메뉴로 묶었다.
- 확인: 시험 `test_server_console_info.py`(판정, 웹페이지 파일 읽기, 기록), `test_system_api.py`(로컬 전용 주소). 화면은 가짜 상태(정상, 문제)로 1360x900 과 1120x820 을 찍어 봤다. 145 실제 값으로는 아직 안 봄.

### 나중에 (써 보고 정한다)
- GitHub 보다 몇 커밋 뒤처졌는지(콘솔이 10분마다 `git fetch`, Update 중에는 하지 않음).
- [모두 Update]: LogBook 먼저, 그다음 WorkBench(LogBook 을 먼저 반영해야 하는 경우가 있다).
- Update 가 관리 프로그램 코드를 바꿨으면 콘솔이 관리 프로그램을 다시 띄우기(지금의 '창을 X 로 닫고 다시 열기'를 없앰). 1단계는 '코드가 바뀜, [관리 프로그램 다시 띄우기]' 안내와 단추까지만.
- LogBook 작업 대기 수(변환, 추출, 보고서 색인)를 같은 로컬 전용 주소로.
- 같은 상태를 웹(메인 페이지 관리자 화면)에서도 보기. 원격 접속 없이 확인하려면 이것이 다음 단계다.

## 고칠 기존 결함 (조사 중 발견, 2026-12-07)
- **WorkBench 와치독이 LogBook 관리 프로그램을 WorkBench 것으로 잘못 본다.** `server_watchdog.py` 의 판정(`classify_manager`, `find_manager_by_scan`)은 명령줄에 `"server_manager.py"` 이 들어 있는지만 본다. 145 에서는 LogBook 관리 프로그램 명령줄에도 이 글자가 있어, WorkBench 관리 프로그램이 죽어 PID 파일이 맞지 않으면 훑기에서 LogBook 것을 찾아 '살아 있음'으로 판정하고 되살리지 않는다. PID 가 재활용돼 LogBook 것을 가리켜도 같다(Codex 검토로 찾고 코드로 확인함, 145 에서 실제로 일어났는지는 확인 안 함). 고침: 명령줄의 스크립트 경로가 **자기 백엔드 폴더의** `server_manager.py` 인지까지 본다. 3단계에서 고치고, LogBook 와치독도 같은 판정을 쓴다.

## 일부러 뺀 것
1. **두 서버를 한 프로세스로 합치기**: 한쪽 고장이 다른 쪽으로 번지고, 가상환경이 달라 묶을 수도 없다(D1).
2. **콘솔이 서버 프로세스를 직접 띄우고 감시하기**: 감시 코드가 셋째 사본이 된다. 지금 관리 프로그램을 숨겨서 쓴다(D2).
3. **콘솔에서 `.env` 고치기**: 비밀값이 화면에 나온다.
4. **웹에서 Update 누르기**: 이번 목표(145 의 창 정리)와 다르다. 나중에 따로 본다.
5. **`serverguard/` 전체를 하나로 맞추기**: 이번에 새로 만드는 `control.py` 만 같은 파일로 둔다. 나머지는 갈라진 채 잘 돌고 있다.

## 위험과 확인할 것
- **숨김 모드에서 멈춘 창**: 보이지 않는 창이 무엇을 기다리면 아무도 모른다. 메시지 상자는 중복 실행 경고 하나뿐임을 확인했다(두 파일 모두, 2026-12-07). 새로 넣지 말 것. 문제를 볼 때는 콘솔의 [관리 창 보기].
- **WorkBench 를 가상환경 활성화 없이 띄우기**: 지금 bat 은 `activate` 를 거친다. 그 파이썬을 바로 실행해도 uvicorn 과 엔진 exe 가 같은 경로를 찾는지 3단계에서 확인한다.
- **로그온과 동시에 콘솔과 와치독이 같이 띄우기**: 뮤텍스(D10)가 하나만 남긴다. 4단계 5번에서 재부팅으로 한 번 확인한다.
- **원격 데스크톱 연결이 끊긴 세션**: 지금 관리 창도 이 상태로 돌고 있어 같은 조건이다.
- 설계 검토: Codex(2026-12-07)가 짚은 10건 중 중복 실행(D10), 와치독 오인(위 결함), 토글 요청, 요청 선점과 인스턴스, 화면 스레드 대기 실패, 되살리기 주체(D9), pythonw 오류 기록, 파일 바꿔 달기 재시도를 이 문서에 반영했다.
- 콘솔 시험은 `backend/tests/` 에 두지만 pytest 는 시작할 때 시험 DB 표를 다시 만든다(CLAUDE.md '검사'). 다른 세션의 pytest 와 겹치지 않게 돌린다.
