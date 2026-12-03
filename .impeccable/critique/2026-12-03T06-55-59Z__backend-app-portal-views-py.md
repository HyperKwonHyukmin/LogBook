---
target: Hi-TESS 사용자 게시판
total_score: 27
max_score: 40
na_heuristics: 
p0_count: 1
p1_count: 4
target_identity: "file:C:\\Coding\\Logbook\\backend\\app\\portal\\views.py"
target_fingerprint: "sha256:64ab05c9025c24e7c43b14d8869306c34fd16de5ee8eb8103837dd54f5a720a8"
target_path: "C:\\Coding\\Logbook\\backend\\app\\portal\\views.py"
timestamp: 2026-12-03T06-55-59Z
slug: backend-app-portal-views-py
---
# Hi-TESS 사용자 게시판 critique (2026-12-03)
Method: dual-agent (A: 디자인 리뷰, B: 검출기와 브라우저 측정)

## 휴리스틱 27/40
1 시스템 상태 2: 상태만 바꿔도 '답변을 등록했습니다', 빈 답변 오류가 화면 밖, 글 지운 뒤 알림 없음
2 현실 세계 3: '(으)로 바꿨습니다', '다시 확인' 뜻 모호
3 통제와 자유 2: 자기 글과 덧붙임 고치기 없음
4 일관성 3: 목록 'Hi-TESS 답변' 표만 고정폭 글꼴, '답변 n개'에 덧붙임이 섞임
5 오류 예방 3: 대상이 WorkBench 로 미리 골라짐
6 알아보기 3: 내용 칸 질문 4줄이 placeholder
7 유연성 2: 활동순 정렬, 답변 기다림 거르기, 목록 키보드 이동 없음
8 미니멀 3: 글 화면에 상태 3번, 작성자 3번, 번호 2번
9 오류 회복 2: 서버 검증 오류가 화면 밖, 오류 뒤 그림 다시 붙여야 함
10 도움말 3: 버전 안내 없음

## 우선 문제
- [P0] 빈 답변이나 검증 오류가 화면 밖(y≈1840)에 뜨고 화면은 맨 위 — server.py:492 오류 화면에 #composer-title 앵커와 포커스
- [P1] 상태만 바꿔도 '답변을 등록했습니다' — server.py:431,502 done=status
- [P1] 관리자가 답할 차례인 글을 못 찾음(번호순, board.py:164) — '답변 기다림' 거르기 또는 활동순
- [P1] 요청 등록 질문 4줄이 placeholder(views.py:590), 대상 기본값 WorkBench(views.py:586)
- [P1] 찾기 중 상태 탭 숫자가 전체 기준(server.py:424) — counts 에 q
- [P2] devmark 고정폭 글꼴(views.py:127), 접수와 보류 알약 바탕이 거의 같음(views.py:95,99), '(으)로' 조사, 200% 확대에서 관리자 머리줄 가로 넘침(736>668), 포커스 링 #7F97B8 흰 바탕 2.99:1, 24px 미만 클릭 영역 4곳, 본문 바로가기 없음, input:focus{outline:none} 이 체크박스 포커스 링을 지움(views.py:82)

## 검출기
impeccable detect 14개 HTML 0건(대조 시험으로 검출기 동작 확인). 대비 미달 0, 콘솔 오류 0, alt 와 label 누락 0.
