# 87. 연구실 전용 Hi-TESS 영상

- 날짜: 2026-12-10
- 상태: 1단계 커밋, 푸시(`6cb841a` 2026-12-10). 145 에 코드는 올라감(`/lab/videos` 302 확인), 영상 행 '10편'과 실제 재생은 확인 안 함
- 관련: 80(연구실 운영), 83(문제 해결 사례의 영상 전송), 86(일정)

## 왜
WorkBench 의 'HiTESS Story 영상'(Dashboard › 도움말과 자료)은 WorkBench 앱을 켜야만 볼 수 있다.
연구실 구성원이 브라우저에서 바로 보고(회의와 설명 자리 포함), 주소로 영상 하나를 나눌 수 있게 한다.

## 정한 것 (사용자 결정 2026-12-10)
1. **자리**: 연구실 첫 화면(`/lab`) 목록의 한 행 → `/lab/videos`. 사이트 메뉴와 `SiteBar.jsx` 는 고치지 않는다(목적지는 `/lab` 목록에서 고른다는 규칙).
   볼 수 있는 사람은 `/lab` 과 같은 기준(구조시스템연구실 소속, Windows 계정 확인 쿠키).
2. **원본은 WorkBench 하나**: 145 WorkBench 백엔드의 `Videos/`(MP4 + `videos.json`)를 포털이 직접 읽는다(`portal.json` `lab.videos_dir`).
   복사본을 두지 않으니 영상 추가는 WorkBench 쪽에만 하면 두 곳에 같이 보인다. 목록 순서, 제목 규칙, 영상 id(파일 이름 sha1 앞 12자리)는 WorkBench `app/routers/videos.py` 와 같다.
   하위 폴더(`previews/`, 앱 카드 미리보기)는 목록에 넣지 않는다.
3. **화면**: 위에 큰 재생 칸, 아래에 분류별 목록(넓은 화면 두 칸). 10편 남짓이라 탭과 검색은 두지 않는다.
   행은 `?v=<id>` 링크(주소로 나눌 수 있음), 고른 영상은 자동 재생을 시도한다. 재생 시간은 MP4 머리(mvhd)에서 읽는다.
4. **보호 수준**: 브라우저는 Electron 창처럼 캡처와 내려받기를 막지 못한다. 내려받기 단추를 숨기고(`controlslist="nodownload nofullscreen"`, PiP 끔, 오른쪽 클릭 막음)
   보는 사람 이름과 사번을 영상 위에 겹쳐 보인다. 전체 화면은 영상이 아니라 틀을 키워(화면의 [전체 화면] 단추, 영상 두 번 누르기) 이름 표시가 남게 했다.
   연구실 전원만 열리는 곳이라 이 수준으로 정했다. 주소를 아는 것만으로는 받을 수 없다(파일 주소도 같은 관문).

## 구현
- `backend/app/portal/videos.py`: 목록 읽기(`load`), id 로 파일 찾기(`find`, 폴더 바로 아래 MP4 만), Range 해석(`byte_range`), 화면(`render`).
- `server.py`: `/lab/videos`, `/lab/videos/file/<id>` 를 `_lab` 이 받는다. 파일은 `_send_video` 가 요청 구간만 1MB 씩 읽어 보낸다
  (`_send_media` 는 통째로 읽어 수십 MB 영상의 건너뛰기마다 전체를 읽게 되므로 쓰지 않았다). `Cache-Control: no-store`.
  화면 열기는 `_count(go="videos")`(접속 통계 '연구실' 묶음).
- 커밋 전 Codex 검토(2026-12-10) 반영: 로그인 복귀 목록(`portal_auth.NEXTS`)에 `/lab/videos` 를 더했다(빠지면 확인 뒤 `/lab` 으로 돌아감).
  `_send_media` 도 `STREAM_MIN`(8MB)보다 큰 파일은 `_send_video` 로 구간만 보낸다(일정 자료 100MB 를 로그인 없이 받을 때 통째로 읽던 것).
- `views.lab_page`: 'Hi-TESS 영상' 행(상태 칸 = 편 수, 폴더를 못 읽으면 '아직 서버에 없음').
- 시험 `tests/test_portal_videos.py`(소속 관문, 목록 순서와 id, 구간 전송, 목록 밖 파일 404, 폴더 없음 안내).

## 영상 더하는 법
WorkBench 와 같다: 145 `C:\KHM\HiTessWorkbench\HiTessWorkBenchGit\HiTessWorkBenchBackEnd\Videos\` 에 MP4 를 넣고 `videos.json` 에
`{"file", "title", "subtitle", "category"}` 한 줄을 더한다. 재시작은 필요 없다.

## 배포 때 확인할 것
- 145 의 실제 `Videos` 경로가 위와 같은지(WorkBench `docs/OPERATIONS_GUIDE.md` 의 운영 경로로 적었다). 다르면 `portal.json` `lab.videos_dir` 을 고친다.
- Portal 프로세스 계정이 그 폴더를 읽을 수 있는지: `/lab` 의 영상 행이 '10편'으로 보이면 된다.
- 브라우저에서 재생, 건너뛰기, [전체 화면] 에서 이름 표시가 남는지.

## 남은 일
- 시청 기록(영상별 재생 횟수)은 세지 않는다. WorkBench 는 `VIDEO_PLAY` 를 남긴다. 필요해지면 파일 요청 중 Range 없음 또는 `bytes=0-` 만 센다.
