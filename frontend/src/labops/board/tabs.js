// 운영 기록(76) 화면 목록. 위쪽 탭은 TOP_TABS(대시보드는 LabOpsApp 이 맨 앞에, 연구원 현황은 그다음에 둔다).
// 업무영역(strat)은 기술 탭 안의 둘째 보기라 위쪽 탭은 '기술'이 켜진다. 설정과 사용법은 위쪽 바의 이름 메뉴로 연다.
export const BOARD_TABS = [['home', '대시보드'], ['meet', '회의와 보고'], ['act', '현업'], ['task', '기술'], ['strat', '업무영역'], ['settings', '설정'], ['guide', '사용법']];
export const BOARD_KEYS = BOARD_TABS.map(([k]) => k);
/** 위쪽 탭이 켜지는 기준(없으면 자기 자신). */
export const TOP_OF = { strat: 'task' };
