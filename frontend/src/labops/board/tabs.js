// 운영 기록(76) 화면 목록. 앞 다섯은 연구실 운영 머리줄의 탭, 설정과 사용법은 기록 머리줄의 작은 단추로 연다.
export const BOARD_TABS = [['home', '대시보드'], ['act', '현업'], ['task', '기술'], ['meet', '회의와 보고'], ['strat', '연구실 전략'], ['settings', '설정'], ['guide', '사용법']];
export const BOARD_TOP_TABS = BOARD_TABS.filter(([k]) => k !== 'settings' && k !== 'guide');
export const BOARD_KEYS = BOARD_TABS.map(([k]) => k);
