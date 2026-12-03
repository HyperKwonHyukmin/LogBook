---
target: Hi-TESS 메인 페이지 전체 구성 배치
total_score: 26
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 3
target_identity: "file:C:\\Coding\\Logbook\\backend\\app\\portal\\page.html"
target_fingerprint: "sha256:86dd5d1675890e731c2b33db51a9ccab49ca0ceb472ee9350c0f497e7ef2dbf8"
target_path: "C:\\Coding\\Logbook\\backend\\app\\portal\\page.html"
timestamp: 2026-11-30T23-23-33Z
slug: backend-app-portal-page-html
---
# Hi-TESS 메인 페이지 critique (2026-12-01)
Method: dual-agent (A: 디자인 리뷰 · B: 검사기와 브라우저 측정)

## Nielsen 점수 26/40
1 상태 가시성 3 · 2 현실 일치 3 · 3 사용자 통제 3 · 4 일관성 2 · 5 오류 예방 3 · 6 인식 3 · 7 유연성 3 · 8 미니멀 2 · 9 오류 복구 2 · 10 도움말 2

## 우선 문제
- (제외) 760px 이하 메뉴 숨김: 사용자 지시로 휴대폰은 범위 밖(사내망 PC 전용)
- [P1] 같은 문장 3회(401, about, 441), WorkBench 받기 단추 5곳, LogBook 열기 4곳, about 구역 중복 (427~436, 528~556)
- [P1] 문의처 없음: server.py:915 가 {{CONTACT}} 를 채우지만 page.html 에 자리 없음, 점검 시 안내 없음
- [P2] Download(03)가 업데이트(02) 뒤 3,842px, 01 구역 1,605px(390px 폭 3,089px), 관련 자료 표가 01 을 늘림
- [P2] 첫 화면 3D 영역 글자 11~11.5px(범례, 예시 문구, A.P./F.P.), WebGL 위 구역 칩 대비 1.9~2.8 측정
- [P3] 'Download' 와 '내려받기' 혼용, portal.json HiTESS BEAM 표기, 번호 머리와 h2 반복

## 검사기
page.html 0건(설정 없이도 0), views.py 는 정규식만, URL 모드는 헤드리스 Chromium 실패, 브라우저 주입 detect.js 0건, 콘솔 오류 0, 가로 넘침 0
