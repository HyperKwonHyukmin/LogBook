---
target: 연구실 운영 탭 구조와 세부 기능
total_score: 23
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 6
target_identity: "file:C:\\Coding\\Logbook\\frontend\\src\\labops"
timestamp: 2026-12-04T03-58-23Z
slug: frontend-src-labops
---
# 연구실 운영(frontend/src/labops) critique 2026-12-04

휴리스틱 23/40(보통). 인지 부하 높음(8개 중 4개 실패). 탐지기 소스 0건, 화면 low-contrast(.pagesub #64748b on #f5f7fa 4.4:1), flat-type-hierarchy.

## 탭
지금 7개(연구원 현황, 대시보드, 현업, 기술, 회의와 보고, 연구실 전략, 올린 파일) + 둘째 남색 줄. 추천: 대시보드 | 연구원 현황 | 회의와 보고 | 현업 | 기술(전략은 기술 안 하위 탭), 올린 파일은 연구원 현황 기준 줄 링크, 사용법과 설정은 위쪽 바 이름 메뉴.

## P1
1. 회의 결과 입력 창이 Esc와 바깥 클릭에 묻지 않고 닫힘(ResultDialog.jsx:23-27,44)
2. 결과 저장이 한 번에 되지 않아 다시 누르면 중복(OpsWorkspace.jsx:545-565)
3. '할 일'과 '조치' 용어 섞임(views.jsx:390,414,470, opsFilters.js:98)
4. 없는 화면('담당이나 기한 미정') 안내(ResultDialog.jsx:83, editors.jsx:120)
5. 머리줄 높이와 본문 폭이 탭마다 다름(ops.css:60-62)
6. 1366(125%)에서 대시보드 2.42화면, 첫 화면에 띠와 지난 회의만

## P2
- .pagesub 대비 4.4:1(ops.css:385)
- 기술 페이지 현업 문제 두 번(TaskPage.jsx:119-139)
- 연구원 현황과 올린 파일에 화면 제목 없음

## 덜어낼 후보
회신 2단계, 답할 약속, 준비 담당, 일정 변경 이력, 담당이나 기한 미정 거르기, 향후 4주 마감, 임박 기준, 시작하기, 관계 지도, 조직별 탭, 전술과 근거 구분, 기술 세부 칸 4개, 기술 보고 회의 패널과 변경 이력 패널, 이어진 문제.
