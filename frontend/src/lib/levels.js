/**
 * LogBook 등급(LV1~LV3)과 자료 공개 단계(15) — 화면 문구와 판단 한 곳.
 * 서버 규칙(backend/app/access.py · roles.py)과 같아야 한다. 화면은 버튼을 숨기거나 막을 뿐이고,
 * 실제 거부는 서버가 한다(공용 데이터 403 level2_required, 블록 403 level3_required, 볼 수 없는 자료 404).
 *
 * 사용자는 WorkBench 가입자다. 실효 등급 = WorkBench 관리자(wb_admin)면 3, 아니면 LogBook 에 저장한 등급.
 */

export const LEVELS = [1, 2, 3];

export const LEVEL_LABELS = { 1: '게스트', 2: '일반', 3: '관리자' };

/** 'LV2 일반' */
export const levelName = (lv) => (LEVEL_LABELS[lv] ? `LV${lv} ${LEVEL_LABELS[lv]}` : '');

/** 등급 설명(사용자 관리 도움말·선택지 설명). */
export const LEVEL_HELP = {
  1: '공유 자료와 열람을 허락받은 자료, 자기가 올린 자료만 봅니다. 올리고 자기 자료를 고치고 공유할 수 있습니다.',
  2: '공유·일반 자료를 모두 봅니다(관리자가 블록한 자료는 허락받았을 때만). 태그 동의어·호선 메모 같은 공용 정보를 고치고 해석 검증을 요청합니다.',
  3: '모든 자료를 보고 고칩니다. 자료 블록, 등급 지정, 분류 목록·운영을 관리합니다. WorkBench 관리자는 자동으로 LV3 입니다.',
};

/** 실효 등급 — WorkBench 관리자면 3. 로그인하지 않았으면 0. */
export function levelOf(user) {
  if (!user) return 0;
  if (user.wb_admin) return 3;
  return LEVELS.includes(user.level) ? user.level : 1;
}

export const isAdminLevel = (user) => levelOf(user) >= 3;
/** 올리기·자기 자료 수정 — 로그인한 누구나(LV1 이상). */
export const canWriteLevel = (user) => levelOf(user) >= 1;
/** 공용 정보(태그 동의어·호선 선종/메모)·남의 자료 해석 검증 — LV2 이상. */
export const canWriteShared = (user) => levelOf(user) >= 2;

/** 쓰기 자리에서 보는 이유 한 줄 — 15 부터는 로그인한 누구나 올리므로 실제로는 보이지 않는다(안전한 기본값). */
export const READ_ONLY_REASON = '로그인한 사용자만 올리고 고칠 수 있습니다.';

/** LV1 이 공용 정보 쓰기 자리에서 보는 이유 한 줄. */
export const SHARED_WRITE_REASON = 'LV1(게스트)은 공용 정보를 고칠 수 없습니다. 필요하면 관리자에게 등급 변경을 요청하세요.';

/**
 * 이 관리자가 대상 사용자에게 고를 수 있는 등급(빈 목록 = 바꿀 수 없음).
 * LV3 만, 자기 자신·WorkBench 관리자(자동 LV3)·WorkBench 비활성 사용자는 바꿀 수 없다.
 */
export function assignableLevels(me, target) {
  if (!isAdminLevel(me) || !target) return [];
  if (me && target.employee_id === me.employee_id) return [];
  if (target.wb_admin || target.wb_active === false) return [];
  return [...LEVELS];
}

// ---- 자료 공개 단계 ----

// 2026-11-20 — 선택지마다 볼 수 있는 등급(who)을 붙인다(사용자: "어느 정도의 보안인지 파악이 안 된다").
// 구조시스템연구실은 로그인하면 LV2(2026-11-19), 그 밖의 WorkBench 사용자는 LV1 이다.
export const ACCESS_OPTIONS = [
  { value: 'shared', label: '공유', who: 'LV1 이상',
    help: 'LV1 이상: 로그인한 모든 사용자(다른 부서 WorkBench 사용자 포함)가 봅니다.' },
  { value: 'normal', label: '일반', who: 'LV2 이상',
    help: 'LV2 이상: 구조시스템연구실과 관리자, 작성자, 열람을 허락받은 사람이 봅니다.' },
  { value: 'blocked', label: '블록', who: 'LV3만',
    help: 'LV3만: 관리자와 작성자, 관리자가 허락한 사람만 봅니다. 관리자만 지정하고 풉니다.' },
  // 74 — 팀 공간. 팀원과 관리자만 보고, 팀원 누구나 고치고 확정한다. 고르기 칸에는 팀마다 한 줄(teamOptionText)
  { value: 'team', label: '팀 전용', who: '팀원과 LV3',
    help: '팀원과 관리자, 열람을 허락받은 사람만 봅니다. 팀원 누구나 고치고 확정합니다. 다른 화면에서도 팀 밖 사람에게는 보이지 않습니다.' },
  // 82 — 나만 보기. 올린 사람과 관리자만 지정하고 푼다. 화면에서 숨기는 것이라 공유 폴더 권한자는 파일을 직접 본다
  { value: 'owner_only', label: '나만 보기', who: '올린 사람과 LV3',
    help: '올린 사람과 관리자, 열람을 허락받은 사람만 봅니다. 담당자로 붙은 사람도 허락 없이는 보지 못합니다. LogBook 화면에서 숨기는 것이라 공유 폴더 권한이 있는 사람은 파일을 직접 볼 수 있습니다.' },
];

/** 고르기 칸 아래 한 줄 — 등급이 높을수록 아래 범위도 본다(2026-11-20 사용자 확인). */
export const ACCESS_LADDER = '등급이 높을수록 더 넓게 봅니다: LV1 은 공유만, LV2 는 공유와 일반, LV3 은 전부.';

/** 고르기 칸에 보이는 글자 — '일반 (LV2 이상)'. 배지는 짧게 label 만 쓴다. */
export const accessOptionText = (o) => `${o.label} (${o.who})`;

export const accessOf = (item) => (['shared', 'blocked', 'team', 'owner_only'].includes(item?.access) ? item.access : 'normal');

// ---- 74 팀 전용 ----
// 고르기 칸 값은 문자열 하나다 — 팀은 'team:<팀 번호>', 나머지는 단계 이름. 서버 본문은 parseAccess 로 {access, team_id}.

/** 자료의 지금 값(고르기 칸용). */
export const accessValue = (item) => (accessOf(item) === 'team' && item?.team?.id != null ? `team:${item.team.id}` : accessOf(item));

/** 고르기 칸 값 → 서버 본문 조각. */
export function parseAccess(v) {
  const m = /^team:(\d+)$/.exec(String(v || ''));
  return m ? { access: 'team', team_id: Number(m[1]) } : { access: v };
}

/** '팀 전용: 배관해석 (팀원과 LV3)' */
export const teamOptionText = (team) => `팀 전용: ${team.name} (팀원과 LV3)`;

/** 고를 수 있는 팀 — 관리자는 모든 팀(teams), 팀원은 자기 팀, 지금 자료가 다른 팀이면 그 팀도(보이기만). */
export function teamChoices(user, teams, item) {
  const out = isAdminLevel(user) ? [...(teams || [])] : (user?.team ? [user.team] : []);
  if (item?.team?.id != null && !out.some((t) => t.id === item.team.id)) out.push(item.team);
  return out;
}

/** 배지 문구 — 공유·블록만(일반은 기본이라 표시하지 않는다). */
export function accessLabel(item) {
  const a = accessOf(item);
  if (a === 'normal') return null;
  if (a === 'team' && item?.team?.name) return `팀 전용: ${item.team.name}`;   // 74
  return item?.label || ACCESS_OPTIONS.find((o) => o.value === a).label;
}

/** 서버 오류 코드 → 문구(labels.js 의 errorText 가 쓴다). */
export const LEVEL_ERRORS = {
  level2_required: 'LV2(일반) 이상만 할 수 있습니다. LV1 은 자기가 올린 자료만 해석 검증을 요청할 수 있습니다.',
  level3_required: '블록 지정·해제와 블록된 자료의 공개 범위·열람 허락은 관리자(LV3)만 바꿀 수 있습니다.',
  uploader_required: '나만 보기는 올린 사람과 관리자만 지정합니다.',   // 82
  wb_admin_locked: 'WorkBench 관리자는 LogBook 에서 자동으로 LV3 입니다(바꿀 수 없음).',
  wb_user_inactive: 'WorkBench 에서 활성 사용자가 아닙니다.',
  wb_unavailable: 'WorkBench 사용자 정보를 읽을 수 없습니다. 잠시 뒤 다시 시도하거나 관리자에게 알려 주세요.',
  wb_inactive: 'WorkBench 에서 비활성화된 계정입니다. WorkBench 관리자에게 문의하세요.',
  grant_user_inactive: 'WorkBench 에서 활성 사용자가 아니라 허락할 수 없습니다.',
  cannot_change_self: '자기 자신의 등급은 바꿀 수 없습니다.',
  invalid_level: '알 수 없는 등급입니다.',
  last_level3: '마지막 관리자(LV3)입니다. 다른 사람을 먼저 LV3 로 지정하세요.',
  // 74 — 팀 공간
  team_member_required: '팀 전용은 그 팀원과 관리자만 지정합니다. 다른 팀으로는 옮길 수 없습니다.',
  team_required: '팀 전용으로 둘 팀을 고르세요.',
  team_not_found: '없는 팀입니다. 화면을 새로 고쳐 주세요.',
  team_name_required: '팀 이름을 적으세요.',
  team_name_too_long: '팀 이름은 50자까지입니다.',
  team_name_taken: '같은 이름의 팀이 이미 있습니다.',
  team_has_entries: '팀 자료가 남아 있어 지울 수 없습니다. 자료의 공개 범위를 먼저 바꾸세요.',
  member_empty: '넣을 사람의 사번을 적으세요.',
  member_too_many: '한 번에 200명까지 넣습니다.',
  member_user_inactive: 'WorkBench 에서 활성 사용자가 아니라 넣을 수 없습니다.',
  member_in_other_team: '이미 다른 팀에 속한 사람입니다. 한 사람은 한 팀에만 들어갑니다. 먼저 그 팀에서 빼세요.',
  member_not_found: '이 팀의 팀원이 아닙니다.',
};
