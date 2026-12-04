// 연구실 운영 페이지(/ops/)의 화면 규칙.
// 홈의 숫자와 그 숫자를 눌렀을 때 열리는 목록이 같은 함수를 쓰도록 한곳에 모은다.
// 모든 함수는 순수 함수다: 풀어 놓은 기록 묶음(db)과 오늘 날짜(한국시간 'YYYY-MM-DD')를 받아 값을 돌려준다.
// 칸 이름은 docs/plans/2026-11-28-ops-page-plan.md 의 '데이터' 절을 따른다.

const DAY_MS = 864e5;
const KST_OFFSET_MS = 9 * 3600e3;
const LAST = '9999-12-31';

export const RECORD_KINDS = ['person', 'series', 'meeting', 'agenda', 'decision', 'action', 'task', 'material', 'area', 'org', 'relation', 'tactic', 'issue'];
const KIND_TO_LIST = {
  person: 'people', series: 'series', meeting: 'meetings', agenda: 'agendas',
  decision: 'decisions', action: 'actions', task: 'tasks', material: 'materials',
  area: 'areas', org: 'orgs', relation: 'relations', tactic: 'tactics', choices: 'choices', issue: 'issues',
};

export const WORK_DONE = '조치 완료';
export const REPORT_DONE = '회신 완료';
export const REPORT_WAITING = '회신 전';
export const REPORT_NONE = '해당 없음';
export const MEETING_PLANNED = '예정';
export const MEETING_DONE = '완료';
export const MEETING_CANCELLED = '취소';
// 기술 = 연구실이 계속 관리할 원천 기술. 상태 칸(status)에 성숙도를 적는다. 끝(종료)이 없고, 멈추면 '중단'.
export const TASK_STAGES = ['연구', '시범 적용', '현업 적용', '유지·고도화'];
export const TASK_STOPPED = '중단';
// 예전 과제 상태 → 성숙도(이미 적힌 기록을 그대로 읽기 위해).
const TASK_LEGACY = { 접수: '연구', 검토: '연구', 진행: '시범 적용', 보류: '중단', 종료: '유지·고도화' };
/** 기술의 성숙도. 예전 상태 값이면 바꿔 읽고, 모르면 '연구'. */
export const taskStage = (t) => ([...TASK_STAGES, TASK_STOPPED].includes(t?.status) ? t.status : TASK_LEGACY[t?.status] || TASK_STAGES[0]);
export const TASK_INACTIVE = [TASK_STOPPED];
export const DEFAULT_DAYS = 7;
export const DAY_CHOICES = [7, 14, 30];

// ── 날짜 ────────────────────────────────────────────────────────────────

/** 지금 시각의 한국 날짜 'YYYY-MM-DD'. PC 시간대와 상관없이 같다. */
export function todayKst(now = new Date()) {
  return new Date(now.getTime() + KST_OFFSET_MS).toISOString().slice(0, 10);
}

const dayNumber = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)) / DAY_MS;

/** s(날짜 또는 'YYYY-MM-DDTHH:mm')가 today 로부터 며칠 뒤인가. 지났으면 음수. 시각은 무시한다. */
export function daysFrom(s, today) {
  return Math.round(dayNumber(s) - dayNumber(today));
}

/** today 에서 n 일 뒤의 'YYYY-MM-DD'. */
export function addDays(today, n) {
  return new Date((dayNumber(today) + n) * DAY_MS).toISOString().slice(0, 10);
}

const byText = (key) => (a, b) => {
  const p = a[key] || LAST, q = b[key] || LAST;
  return p < q ? -1 : p > q ? 1 : 0;
};
export const byStart = byText('starts_at');
export const byDue = byText('due');

// ── 기록 묶기 ────────────────────────────────────────────────────────────

/** 풀어 놓은 기록 배열 → 종류별 배열과 번호 찾기. 모르는 종류와 빈 값은 건너뛴다. */
export function groupRecords(records) {
  const db = {
    people: [], series: [], meetings: [], agendas: [], decisions: [], actions: [], tasks: [], materials: [],
    areas: [], orgs: [], relations: [], tactics: [], choices: [], issues: [], byId: new Map(),
  };
  for (const r of records || []) {
    if (!r || typeof r !== 'object' || !r.id) continue;
    const list = KIND_TO_LIST[r.kind];
    if (!list) continue;
    db[list].push(r);
    db.byId.set(r.id, r);
  }
  return db;
}

const get = (db, id) => (id ? db.byId.get(id) || null : null);

// ── 후속조치 ─────────────────────────────────────────────────────────────

export const isWorkDone = (x) => x.work_status === WORK_DONE;

/** 종결 = 조치를 끝냈고, 회신이 필요하면 회신까지 끝남. */
export const isClosed = (x) => isWorkDone(x) && (!x.report_required || x.report_status === REPORT_DONE);

/** 회신이 필요한데 아직 회신하지 않은 약속. 조치를 끝냈어도 남는다. */
export const isUnanswered = (x) => !!x.report_required && x.report_status !== REPORT_DONE;

/** 기한 초과. 조치를 끝낸 건은 기한이 지나도 세지 않는다(남은 일은 회신뿐). */
export const isOverdue = (x, today) => !isWorkDone(x) && !!x.due && daysFrom(x.due, today) < 0;

/** 기한 임박, 초과: 조치가 남았고 기한이 days 일 안이거나 이미 지남. 지난 건은 기간과 상관없이 늘 들어간다. */
export const isDueSoon = (x, today, days = DEFAULT_DAYS) => !isWorkDone(x) && !!x.due && daysFrom(x.due, today) <= days;

export const ACTION_KINDS = {
  open: { label: '열린 조치', test: (x) => !isClosed(x) },
  due: { label: '기한 임박, 초과', test: (x, o) => isDueSoon(x, o.today, o.days) },
  waiting: { label: '미회신 약속', test: (x) => isUnanswered(x) },
  missing: { label: '담당이나 기한 미정', test: (x) => !isClosed(x) && (!x.owner_person_id || !x.due) },
  closed: { label: '종결', test: (x) => isClosed(x) },
};

function actionOptions(opts) {
  const kind = opts.kind || 'open';
  if (!ACTION_KINDS[kind]) throw new Error('모르는 거르기: ' + kind);
  if (!opts.today) throw new Error('today 가 필요합니다');
  return { kind, today: opts.today, days: opts.days || DEFAULT_DAYS, owner: opts.owner || null };
}

/** 후속조치 목록. 홈의 숫자도 이 함수의 길이로 센다. 기한 순(기한 없는 건 맨 뒤). */
export function filterActions(db, opts) {
  const o = actionOptions(opts);
  const test = ACTION_KINDS[o.kind].test;
  return db.actions
    .filter((x) => test(x, o) && (!o.owner || x.owner_person_id === o.owner))
    .sort((a, b) => byDue(a, b) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}

/** 거르기 단추에 붙는 건수. 각 숫자는 filterActions(같은 조건).length 와 같다. */
export function actionCounts(db, { today, days = DEFAULT_DAYS, owner = null }) {
  const out = {};
  for (const kind of Object.keys(ACTION_KINDS)) out[kind] = filterActions(db, { kind, today, days, owner }).length;
  out.overdue = filterActions(db, { kind: 'due', today, days, owner }).filter((x) => isOverdue(x, today)).length;
  return out;
}

// ── 회의 ────────────────────────────────────────────────────────────────

const meetingOf = (db, x) => {
  const agenda = get(db, x.source_agenda_id);
  return agenda ? get(db, agenda.meeting_id) : null;
};

/** 홈 띠: 지켜보는 회의체의 예정 회차. lead 회의체의 가장 빠른 회차가 주 보고 회의, 나머지는 시간순. */
export function homeMeetings(db, { others = 3 } = {}) {
  const up = db.meetings
    .filter((m) => m.status === MEETING_PLANNED && m.starts_at && get(db, m.series_id)?.watch)
    .sort(byStart);
  const main = up.find((m) => get(db, m.series_id)?.lead) || up[0] || null;
  return { main, others: up.filter((m) => m !== main).slice(0, others) };
}

/** 연기: 같은 회차의 일시를 바꾸고 이력을 남긴 새 객체를 돌려준다(원본은 그대로). */
export function reschedule(meeting, to, { reason = null, at } = {}) {
  if (!to) throw new Error('새 일시가 필요합니다');
  if (to === meeting.starts_at) return meeting;
  const entry = { from: meeting.starts_at, to, reason, at: at || null };
  return { ...meeting, starts_at: to, reschedules: [...(meeting.reschedules || []), entry] };
}

/** 마지막 연기 기록(없으면 null). 홈 띠의 'x/y에서 연기' 표시에 쓴다. */
export const lastReschedule = (meeting) => (meeting.reschedules?.length ? meeting.reschedules[meeting.reschedules.length - 1] : null);

/** 같은 회의체의 지난 회차(시작 시각이 앞선 회차)에서 나와 아직 열린 조치. */
export function openFromSeries(db, meeting) {
  const prev = new Set(db.meetings
    .filter((o) => o.id !== meeting.id && o.series_id === meeting.series_id && o.starts_at && o.starts_at < meeting.starts_at)
    .map((o) => o.id));
  return db.actions.filter((x) => !isClosed(x) && prev.has(meetingOf(db, x)?.id));
}

export const agendasOf = (db, meeting) => db.agendas
  .filter((a) => a.meeting_id === meeting.id)
  .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

/** 이 회의에서 답할 약속 = 지난 회차의 열린 조치 + 이 회의 안건에 연결한 열린 조치. */
export function toAnswer(db, meeting) {
  const ids = new Set(openFromSeries(db, meeting).map((x) => x.id));
  for (const a of agendasOf(db, meeting)) {
    for (const id of a.carried_action_ids || []) {
      const x = get(db, id);
      if (x && x.kind === 'action' && !isClosed(x)) ids.add(id);
    }
  }
  return db.actions.filter((x) => ids.has(x.id)).sort(byDue);
}

/** 이 조치를 어느 예정 회의에서 회신하기로 했나(가장 빠른 회의). 없으면 null. */
export function replyPlan(db, action) {
  const planned = db.agendas
    .filter((a) => (a.carried_action_ids || []).includes(action.id))
    .map((a) => get(db, a.meeting_id))
    .filter((m) => m && m.status === MEETING_PLANNED)
    .sort(byStart);
  return planned[0] || null;
}

/** 회차의 발표본. 제출본은 회차에 고정되므로 이 회차에 걸린 기록만 본다(다른 회차의 새 판은 섞이지 않는다). */
export function materialsOf(db, meeting) {
  const list = db.materials.filter((f) => f.meeting_id === meeting.id);
  const submitted = list.filter((f) => f.role === '제출본').sort(byText('submitted_on'));
  return { all: list, submitted: submitted[submitted.length - 1] || null, references: list.filter((f) => f.role !== '제출본') };
}

// ── 결정 ────────────────────────────────────────────────────────────────

/** 다른 결정이 supersedes_id 로 대신하지 않은 결정. */
export function currentDecisions(db) {
  const replaced = new Set(db.decisions.map((d) => d.supersedes_id).filter(Boolean));
  return db.decisions.filter((d) => !replaced.has(d.id));
}

/** 결정 대기: 결정이 필요한 안건 중 지금 유효한 결정이 없는 것. 취소된 회의는 뺀다. 회의 시간순. areas = 이어진 업무영역. */
export function pendingDecisions(db) {
  const decided = new Set(currentDecisions(db).map((d) => d.agenda_id));
  return db.agendas
    .filter((a) => a.needs_decision && !decided.has(a.id))
    .map((a) => ({ agenda: a, meeting: get(db, a.meeting_id), areas: agendaAreas(db, a) }))
    .filter((o) => o.meeting && o.meeting.status !== MEETING_CANCELLED)
    .sort((p, q) => byStart(p.meeting, q.meeting));
}

// ── 과제 ────────────────────────────────────────────────────────────────

export const isActiveTask = (t) => taskStage(t) !== TASK_STOPPED;
/** 기술 목록 순서: 성숙도(연구 → 유지·고도화, 중단은 끝), 같은 단계는 이름 순. */
export const byTaskStage = (a, b) => [...TASK_STAGES, TASK_STOPPED].indexOf(taskStage(a)) - [...TASK_STAGES, TASK_STOPPED].indexOf(taskStage(b)) || (a.title || '').localeCompare(b.title || '', 'ko');
export const activeTasks = (db) => db.tasks.filter(isActiveTask);

/** 지원 요청: 요청사항이 적힌 진행 중 과제. 이정표 기한 순. */
export function supportRequests(db) {
  return db.tasks
    .filter((t) => t.request && isActiveTask(t))
    .sort(byText('milestone_due'));
}

// ── 현업(실무 문제 대응) ──────────────────────────────────────────────────
// 회의 할 일(action)과 따로: 설계부 요청·실무에서 생긴 문제를 접수부터 해결, 그 뒤 다시 볼 것까지 남긴다.
// 해결해도 지우지 않는다(기록). 다시 볼 날(follow_on)은 해결한 문제에도 걸 수 있고, 이어진 문제는 parent_id 로 잇는다.

export const ISSUE_STATUSES = ['접수', '대응 중', '해결', '보류'];
export const ISSUE_SOLVED = '해결';
/** 열린 문제 = 해결 전(보류도 열림: 잊지 않게). */
export const isIssueOpen = (x) => x.status !== ISSUE_SOLVED;
/** 다시 볼 날이 days 일 안이거나 지남. 해결한 문제도 들어간다. */
export const isFollowDue = (x, today, days = DEFAULT_DAYS) => !!x.follow_on && daysFrom(x.follow_on, today) <= days;

export const ISSUE_KINDS = {
  open: { label: '열린 문제', test: (x) => isIssueOpen(x) },
  follow: { label: '다시 볼 것', test: (x, o) => isFollowDue(x, o.today, o.days) },
  solved: { label: '해결', test: (x) => !isIssueOpen(x) },
  all: { label: '전체', test: () => true },
};

const issueWords = (db, x) => [x.title, x.symptom, x.cause, x.resolution, x.target, x.requester, x.follow_note,
  get(db, x.org_id)?.name, ...(x.log || []).map((l) => l.text)].filter(Boolean).join(' ').toLowerCase();

/** 현업 목록. 다시 볼 것은 날짜 빠른 순, 나머지는 접수일 최근 순. q = 띄어 쓴 낱말이 모두 들어간 것. */
export function filterIssues(db, { kind = 'open', today, days = DEFAULT_DAYS, q = '' } = {}) {
  if (!ISSUE_KINDS[kind]) throw new Error('모르는 거르기: ' + kind);
  if (!today) throw new Error('today 가 필요합니다');
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const o = { today, days };
  const list = db.issues.filter((x) => ISSUE_KINDS[kind].test(x, o) && (!words.length || words.every((w) => issueWords(db, x).includes(w))));
  const newest = (a, b) => -byText('received_on')(a, b) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  return list.sort(kind === 'follow' ? (a, b) => byText('follow_on')(a, b) || newest(a, b) : newest);
}

export function issueCounts(db, { today, days = DEFAULT_DAYS }) {
  const out = {};
  for (const kind of Object.keys(ISSUE_KINDS)) out[kind] = filterIssues(db, { kind, today, days }).length;
  out.overdue = db.issues.filter((x) => isIssueOpen(x) && x.due && daysFrom(x.due, today) < 0).length;
  return out;
}

/** 이어진 문제: 앞선 문제들(가까운 것부터, 고리가 있어도 멈춘다)과 바로 이어진 문제들(접수일 순). */
export function issueChain(db, issue) {
  const before = [];
  const seen = new Set([issue.id]);
  let p = get(db, issue.parent_id);
  while (p && p.kind === 'issue' && !seen.has(p.id)) { before.push(p); seen.add(p.id); p = get(db, p.parent_id); }
  const after = db.issues.filter((x) => x.parent_id === issue.id && x.id !== issue.id).sort(byText('received_on'));
  return { before, after };
}

/** 이 기술과 이어진 현업 문제(최근 것부터). 같은 기술에서 문제가 되풀이되는지 본다. */
export const issuesOfTask = (db, taskId) => db.issues.filter((x) => (x.task_ids || []).includes(taskId))
  .sort((a, b) => -byText('received_on')(a, b));

/** 경과 = 직접 적은 경과(log) + 상태·담당 등의 바뀜(history), 날짜 순. 같은 날은 적은 순서대로. */
export function issueTimeline(issue) {
  const rows = [
    ...(issue.log || []).map((l, i) => ({ on: l.on, text: l.text, type: 'log', id: l.id, n: i })),
    ...(issue.history || []).filter((h) => h.text !== '생성').map((h, i) => ({ on: h.at, text: h.text, type: 'change', n: 1000 + i })),   // 생성은 접수일과 겹친다
  ];
  return rows.sort((a, b) => ((a.on || '') < (b.on || '') ? -1 : (a.on || '') > (b.on || '') ? 1 : a.n - b.n));
}

// ── 향후 몇 주 마감 ──────────────────────────────────────────────────────

/** 오늘부터 7일씩 끊은 주마다 조치 기한, 과제 이정표, 자료 제출일. 끝낸 조치·쉬는 과제·예정 아닌 회의는 뺀다. */
export function weeksAhead(db, today, weeks = 4) {
  return Array.from({ length: weeks }, (_, w) => {
    const lo = w * 7, hi = lo + 6;
    const inWeek = (s) => !!s && daysFrom(s, today) >= lo && daysFrom(s, today) <= hi;
    const items = [
      ...db.actions.filter((x) => !isWorkDone(x) && inWeek(x.due)).map((x) => ({ type: 'action', date: x.due, record: x })),
      ...db.tasks.filter((t) => isActiveTask(t) && inWeek(t.milestone_due)).map((t) => ({ type: 'milestone', date: t.milestone_due, record: t })),
      ...db.meetings.filter((m) => m.status === MEETING_PLANNED && inWeek(m.material_due)).map((m) => ({ type: 'material', date: m.material_due, record: m })),
      ...(db.tactics || []).filter((t) => isActiveTactic(t) && inWeek(t.due)).map((t) => ({ type: 'tactic', date: t.due, record: t })),
      ...(db.issues || []).filter((x) => isIssueOpen(x) && inWeek(x.due)).map((x) => ({ type: 'issue', date: x.due, record: x })),
      ...(db.issues || []).filter((x) => inWeek(x.follow_on)).map((x) => ({ type: 'follow', date: x.follow_on, record: x })),
    ].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    return { week: w, from: addDays(today, lo), to: addDays(today, hi), items };
  });
}

// ── 사람 ────────────────────────────────────────────────────────────────

/** 사람 화면의 한 줄: 맡은 진행 과제, 열린 조치 수, 기간 안 마감 수(기한 임박, 초과와 같은 조건). */
export function peopleSummary(db, { today, days = DEFAULT_DAYS }) {
  return db.people.map((p) => ({
    person: p,
    tasks: activeTasks(db).filter((t) => t.owner_person_id === p.id),
    open: filterActions(db, { kind: 'open', today, owner: p.id }).length,
    dueSoon: filterActions(db, { kind: 'due', today, days, owner: p.id }).length,
  }));
}

// ── 2차: 연구실 전략 지도 ────────────────────────────────────────────────

export const RELATION_TYPES = ['경쟁', '협력', '수요', '역할 조율', '미확인'];
export const RELATION_UNKNOWN = '미확인';
export const BASIS_TYPES = ['확인된 사실', '담당자 판단', '합의한 방향'];
export const BASIS_JUDGMENT = '담당자 판단';
// 업무영역 묶음(포트폴리오). 예전 분류 값(상시 수행 등)이 남은 기록도 areaGroups 가 따로 묶어 보여 준다.
export const AREA_CATEGORIES = ['해석 앱', '자료·플랫폼', '선행 연구'];
export const TARGET_POSITIONS = ['유지', '주도 강화', '공동개발', '기존 성과 활용', '신규 진입'];
export const TACTIC_STATUSES = ['계획', '진행', '완료', '중단'];

/**
 * 사용자가 고칠 수 있는 고르기 목록. 저장은 choices 기록 하나(lists[key] = 순서대로 이름).
 * fixed 는 화면 규칙이 기대는 값이라 빠지지 않는다(관계 5종: 색·경쟁 집계·미확인 칸, 근거의 '담당자 판단': 판단 표시).
 * field: 이 목록을 쓰는 기록 칸(이름을 바꾸면 그 칸 값도 같이 바꾼다).
 */
export const CHOICE_KEYS = {
  category: { label: '업무영역 묶음', base: AREA_CATEGORIES, fixed: [], kind: 'area', field: 'category' },
  target: { label: '목표 위치', base: TARGET_POSITIONS, fixed: [], kind: 'area', field: 'target_position' },
  relation: { label: '관계 종류', base: RELATION_TYPES, fixed: RELATION_TYPES, kind: 'relation', field: 'type' },
  basis: { label: '근거 구분', base: BASIS_TYPES, fixed: [BASIS_JUDGMENT], kind: 'relation', field: 'basis' },
};

export function choices(db, key) {
  const def = CHOICE_KEYS[key];
  const saved = db?.choices?.[0]?.lists?.[key];
  const list = Array.isArray(saved) ? saved.filter((s) => typeof s === 'string' && s.trim()).map((s) => s.trim()) : [...def.base];
  for (const f of def.fixed) if (!list.includes(f)) list.push(f);
  return [...new Set(list)];
}

/** 이 값을 쓰는 기록 수(목록에서 빼거나 이름을 바꿀 때 알려 준다). */
export function choiceUse(db, key, value) {
  const def = CHOICE_KEYS[key];
  const list = def.kind === 'area' ? db.areas : db.relations;
  return list.filter((r) => r[def.field] === value).length;
}
export const isActiveTactic = (t) => t.status !== '완료' && t.status !== '중단';

const idsOf = (r) => r?.area_ids || [];

/** 안건이 이어진 업무영역: 안건에 직접 단 것 + 안건의 관련 과제에 단 것. */
export function agendaAreas(db, agenda) {
  const ids = new Set(idsOf(agenda));
  for (const t of agenda.task_ids || []) for (const id of idsOf(get(db, t))) ids.add(id);
  return [...ids].map((id) => get(db, id)).filter((a) => a && a.kind === 'area');
}

/** 이 영역에 등록된 조직 = 관계가 하나라도 있는 조직. 이름순. */
export function areaOrgs(db, area) {
  const ids = new Set(db.relations.filter((r) => r.area_id === area.id).map((r) => r.org_id));
  return db.orgs.filter((o) => ids.has(o.id)).sort((a, b) => (a.name || '').localeCompare(b.name || '', 'ko'));
}

/**
 * 지도 격자: 행 = 영역의 단계(정한 순서), 열 = 등록된 조직.
 * 칸 = 그 단계·조직의 관계들. 비어 있으면 unknown(조사 안 됨 = '미확인'). '경쟁 없음'으로 세지 않는다.
 * 단계 없이 적은 관계(업무 전체)는 general, 지운 단계를 가리키는 관계는 loose 로 따로 돌려준다.
 */
export function areaGrid(db, area) {
  const stages = area.stages || [];
  const orgs = areaOrgs(db, area);
  const rels = db.relations.filter((r) => r.area_id === area.id);
  const stageIds = new Set(stages.map((s) => s.id));
  const rows = stages.map((stage) => ({
    stage,
    cells: orgs.map((org) => {
      const relations = rels.filter((r) => r.stage_id === stage.id && r.org_id === org.id);
      return { org, relations, unknown: relations.length === 0 || relations.every((r) => r.type === RELATION_UNKNOWN) };
    }),
  }));
  return { stages, orgs, rows, general: rels.filter((r) => !r.stage_id), loose: rels.filter((r) => r.stage_id && !stageIds.has(r.stage_id)) };
}

/** 단계 없이 보는 관계: 조직마다 한 줄(조직 이름순), 그 조직과의 관계 전부(단계가 있으면 단계 순서). */
export function areaOrgRows(db, area) {
  const order = (r) => { const i = (area.stages || []).findIndex((s) => s.id === r.stage_id); return i < 0 ? -1 : i; };
  return areaOrgs(db, area).map((org) => ({
    org,
    relations: db.relations.filter((r) => r.area_id === area.id && r.org_id === org.id).sort((a, b) => order(a) - order(b)),
  }));
}

/** 묶음별 업무영역. 정한 묶음 순서, 그 밖의 값(예전 분류)은 뒤에, 비면 첫 묶음으로. */
export function areaGroups(db) {
  const names = choices(db, 'category');
  for (const a of db.areas) if (a.category && !names.includes(a.category)) names.push(a.category);
  return names.map((name) => ({ name, areas: db.areas.filter((a) => (a.category || names[0]) === name) })).filter((g) => g.areas.length);
}

/** 비교표 한 줄: 관계 종류별 수(빈 칸의 미확인 포함), 담당자 판단뿐인 관계 수, 주요 경쟁 조직, 진행 중 전술 수. */
export function areaSummary(db, area) {
  const grid = areaGrid(db, area);
  const counts = Object.fromEntries(choices(db, 'relation').map((t) => [t, 0]));
  const add = (t) => { const k = t || RELATION_UNKNOWN; counts[k] = (counts[k] || 0) + 1; };
  let emptyCells = 0;
  for (const row of grid.rows) {
    for (const cell of row.cells) {
      if (!cell.relations.length) { emptyCells += 1; counts[RELATION_UNKNOWN] += 1; }
      for (const r of cell.relations) add(r.type);
    }
  }
  for (const r of [...grid.general, ...grid.loose]) add(r.type);
  const rels = db.relations.filter((r) => r.area_id === area.id);
  const rivalIds = new Set(rels.filter((r) => r.type === '경쟁').map((r) => r.org_id));
  const tactics = db.tactics.filter((t) => t.area_id === area.id);
  return {
    area,
    counts,
    emptyCells,
    judgmentOnly: rels.filter((r) => r.type !== RELATION_UNKNOWN && r.basis === BASIS_JUDGMENT).length,
    noBasis: rels.filter((r) => r.type !== RELATION_UNKNOWN && !r.basis).length,
    rivals: grid.orgs.filter((o) => rivalIds.has(o.id)),
    activeTactics: tactics.filter(isActiveTactic).length,
    evidence: area.secured_evidence ? '확보' : '미확보',
  };
}

/** 조직 역조회: 이 조직이 얽힌 업무영역·단계·관계. 영역 이름, 단계 순서대로. */
export function orgLookup(db, org) {
  const order = (area, stageId) => (area?.stages || []).findIndex((s) => s.id === stageId);
  return db.relations
    .filter((r) => r.org_id === org.id)
    .map((r) => {
      const area = get(db, r.area_id);
      return { relation: r, area, stage: (area?.stages || []).find((s) => s.id === r.stage_id) || null };
    })
    .filter((x) => x.area)
    .sort((p, q) => (p.area.name || '').localeCompare(q.area.name || '', 'ko') || order(p.area, p.relation.stage_id) - order(q.area, q.relation.stage_id));
}

/** 조직 이름: 바뀐 이름 이력이 있으면 지금 이름 뒤에 '(옛 이름)' 을 함께. */
export function orgLabel(org) {
  if (!org) return '(지운 조직)';
  const old = (org.former_names || []).map((f) => f.name).filter(Boolean);
  return old.length ? org.name + ' (옛 ' + old.join(', ') + ')' : org.name;
}

/**
 * 업무영역 추적: 이 영역에 이어진 과제 → 그 과제·영역을 다룬 안건(회의) → 그 안건의 결정·조치, 그리고 전술.
 * 시간순(회의 일시, 결정일, 조치 기한)으로 한 줄씩. 원문 2차 '시험 적용 결과와 결정까지 추적'.
 */
export function areaTrail(db, area) {
  const tasks = db.tasks.filter((t) => idsOf(t).includes(area.id));
  const taskIds = new Set(tasks.map((t) => t.id));
  const agendas = db.agendas.filter((a) => idsOf(a).includes(area.id) || (a.task_ids || []).some((t) => taskIds.has(t)));
  const agendaIds = new Set(agendas.map((a) => a.id));
  const decisions = db.decisions.filter((d) => idsOf(d).includes(area.id) || agendaIds.has(d.agenda_id));
  const actions = db.actions.filter((x) => agendaIds.has(x.source_agenda_id));
  const items = [
    ...agendas.map((a) => { const m = get(db, a.meeting_id); return { type: 'agenda', date: m?.starts_at || null, record: a, meeting: m }; }),
    ...decisions.map((d) => ({ type: 'decision', date: d.decided_on || null, record: d })),
    ...actions.map((x) => ({ type: 'action', date: x.due || null, record: x })),
  ];
  // 같은 날이면 안건 → 결정 → 조치(회의에서 다루고, 정하고, 할 일이 나온다)
  const rank = { agenda: 0, decision: 1, action: 2 };
  const day = (i) => (i.date || LAST).slice(0, 10);
  items.sort((p, q) => (day(p) < day(q) ? -1 : day(p) > day(q) ? 1 : rank[p.type] - rank[q.type]));
  return { tasks, tactics: db.tactics.filter((t) => t.area_id === area.id).sort(byDue), items };
}

// ── 지난 회의와 보고 이력 ──────────────────────────────────────────────────

/**
 * 지난 회의와 보고: 이미 열린 회차(일시가 오늘보다 앞) 또는 완료·취소된 회차. 최근 것부터.
 * opts: series(회의체 번호), since('YYYY-MM-DD' 이후만), q(주제·제목·안건·결정·요약 글자 찾기).
 * 줄마다 결정 수, 할 일(전체·열린), 발표본(제출본 먼저)을 붙인다.
 */
export function pastMeetings(db, { today, series = null, since = null, q = '' } = {}) {
  const live = new Set(currentDecisions(db).map((d) => d.id));
  const needle = (q || '').trim().toLowerCase();
  return db.meetings
    .filter((m) => m.starts_at && (m.status !== MEETING_PLANNED || daysFrom(m.starts_at, today) < 0))
    .filter((m) => !series || m.series_id === series)
    .filter((m) => !since || m.starts_at.slice(0, 10) >= since)
    .map((m) => {
      const ags = agendasOf(db, m);
      const agIds = new Set(ags.map((a) => a.id));
      const decisions = db.decisions.filter((d) => agIds.has(d.agenda_id) && live.has(d.id));
      const actions = db.actions.filter((x) => agIds.has(x.source_agenda_id));
      const mats = materialsOf(db, m).all.slice().sort((a, b) => (a.role === '제출본' ? 0 : 1) - (b.role === '제출본' ? 0 : 1));
      return { meeting: m, series: get(db, m.series_id), agendas: ags, decisions, actions, openActions: actions.filter((x) => !isClosed(x)).length, materials: mats };
    })
    .filter((row) => {
      if (!needle) return true;
      const hay = [row.meeting.topic, row.meeting.title, row.meeting.summary, row.series?.name,
        ...row.agendas.map((a) => a.title), ...row.decisions.map((d) => d.text), ...row.materials.map((f) => f.file_name)]
        .filter(Boolean).join(' ').toLowerCase();
      return hay.includes(needle);
    })
    .sort((a, b) => -byStart(a.meeting, b.meeting));
}