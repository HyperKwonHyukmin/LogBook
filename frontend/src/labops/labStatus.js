// 80 — 연구실 운영: 연구원 현황의 구역 나누기(화면 규칙). 서버는 Planner 작업의 최신 값만 주고, 여기서 기준일로 나눈다.
// 기준일 = 마지막으로 올린 파일의 '내보낸 날짜'(오늘이 아니다. 주간업무보고 시점의 현황을 보이려고).
// '이번 주 고친 글' = 지난 올리기 뒤에 참고가 바뀐 작업. 6월부터 1/1~12/31 긴 작업에 참고 글을 덮어써서 기한으로는 주를 가를 수 없다.

export const STALL_DAYS = 14;

export const SECTIONS = [
  { key: 'late', label: '지연', hint: '기한이 지났는데 완료가 아닌 작업' },
  { key: 'changed', label: '이번 주 고친 글', hint: '지난번 올린 파일 뒤에 참고 글이 바뀌었거나 새로 생긴 작업' },
  { key: 'doing', label: '진행 중', hint: '이번 주에 참고 글이 바뀌지 않은 진행 중 작업' },
  { key: 'done', label: '이번 주 완료', hint: '기준일이 든 주(월요일부터)에 완료한 작업' },
  { key: 'todo', label: '시작 전', hint: '상태가 시작 안 함인 작업' },
  { key: 'schedule', label: '휴가와 출장', hint: '[연차/출장/기타] 작업' },
];

export function parseDay(s) {
  if (!s) return null;
  const [y, m, d] = s.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

export function daysBetween(a, b) {
  return Math.round((parseDay(b) - parseDay(a)) / 86400000);
}

export function weekStart(ref) {
  const d = parseDay(ref);
  const back = (d.getUTCDay() + 6) % 7;            // 월요일 = 0
  d.setUTCDate(d.getUTCDate() - back);
  return d.toISOString().slice(0, 10);
}

export function isSchedule(t) {
  return t.category === '휴가&출장' || (t.labels || '').split(';').includes('휴가&출장') || /연차|출장|휴가/.test(t.name || '');
}

export function isLate(t, ref) {
  return t.status !== '완료' && !!t.due_on && t.due_on < ref;
}

export function isStalled(t, ref) {
  return t.status === '진행 중' && !!t.note_changed_on && daysBetween(t.note_changed_on, ref) >= STALL_DAYS;
}

// 작업 하나 → 구역 이름(보이지 않을 오래된 완료는 null)
export function sectionOf(t, ref) {
  const done = t.status === '완료';
  const doneThisWeek = done && !!t.completed_on && t.completed_on >= weekStart(ref) && t.completed_on <= ref;
  if (isSchedule(t)) return done && !doneThisWeek ? null : 'schedule';
  if (done) return doneThisWeek ? 'done' : null;
  if (isLate(t, ref)) return 'late';
  if (t.changed_latest || t.new_latest) return 'changed';
  if (t.status === '진행 중') return 'doing';
  return 'todo';
}

export function groupBySection(tasks, ref) {
  const out = Object.fromEntries(SECTIONS.map((s) => [s.key, []]));
  for (const t of tasks) {
    const key = sectionOf(t, ref);
    if (key) out[key].push(t);
  }
  for (const key of Object.keys(out)) {
    out[key].sort((a, b) => (b.note_changed_on || '').localeCompare(a.note_changed_on || '') || a.name.localeCompare(b.name, 'ko'));
  }
  return out;
}

// 사람 목록: 버킷 순서 + 버킷에 없는데 작업에 나온 이름
export function people(members, tasks) {
  const names = members.map((m) => m.name);
  for (const t of tasks) if (t.bucket && !names.includes(t.bucket)) names.push(t.bucket);
  const info = Object.fromEntries(members.map((m) => [m.name, m]));
  return names.map((name) => ({ name, title: info[name]?.title || '', department: info[name]?.department || '' }));
}

export function summarize(tasks, ref) {
  const g = groupBySection(tasks, ref);
  const lastChanged = tasks.reduce((acc, t) => (t.note_changed_known && t.note_changed_on > acc ? t.note_changed_on : acc), '');
  return {
    late: g.late.length,
    changed: g.changed.length,
    doing: g.doing.length + g.changed.filter((t) => t.status === '진행 중').length,
    done: g.done.length,
    todo: g.todo.length,
    stalled: tasks.filter((t) => !isSchedule(t) && isStalled(t, ref)).length,
    lastChanged,
  };
}

export function tasksOf(tasks, name) {
  return tasks.filter((t) => t.bucket === name);
}

// 주간 보고 글(복사용). 사람마다 이번 주 고친 글과 이번 주 완료, 지연
export function weeklyText(plan, members, tasks, ref) {
  const lines = [`[${plan} 주간 현황] ${ref} 기준`, ''];
  for (const p of people(members, tasks)) {
    const g = groupBySection(tasksOf(tasks, p.name), ref);
    const blocks = [['이번 주 고친 글', g.changed], ['이번 주 완료', g.done], ['지연', g.late]].filter(([, list]) => list.length);
    if (!blocks.length) continue;
    lines.push(`■ ${p.name}${p.title ? ' ' + p.title : ''}`);
    for (const [label, list] of blocks) {
      lines.push(`  [${label}]`);
      for (const t of list) {
        lines.push(`  - ${t.name}`);
        for (const n of (t.note || '').split('\n').filter((x) => x.trim())) lines.push(`      ${n.trim()}`);
      }
    }
    lines.push('');
  }
  return lines.join('\n').trimEnd() + '\n';
}

export function addDays(s, n) {
  const d = parseDay(s);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// 주 머리 '2026-11-30' → '11/30 ~ 12/6'
export function weekRange(week) {
  return `${shortDate(week)} ~ ${shortDate(addDays(week, 6))}`;
}

// 팀 하나(서버 status 의 teams 한 칸) → 사람별 요약. 기준일은 그 팀이 그 주에 올린 마지막 파일의 내보낸 날짜.
export function teamSummary(team) {
  const ref = team.latest.exported_on;
  const list = people(team.members, team.tasks);
  return {
    team,
    ref,
    rows: list.map((p) => ({ p, sum: summarize(tasksOf(team.tasks, p.name), ref) })),
    total: summarize(team.tasks, ref),
  };
}

// 여러 팀의 요약 숫자를 더한다(연구실 전체). 마지막으로 글 고친 날은 가장 늦은 날.
export function addSums(sums) {
  const out = { late: 0, changed: 0, doing: 0, done: 0, todo: 0, stalled: 0, lastChanged: '' };
  for (const s of sums) {
    for (const k of ['late', 'changed', 'doing', 'done', 'todo', 'stalled']) out[k] += s[k];
    if (s.lastChanged > out.lastChanged) out.lastChanged = s.lastChanged;
  }
  return out;
}

// 주간 보고 표의 휴가와 출장 칸: 이번 주에 글이 바뀌었거나 새로 생긴 것(처음 올린 파일이면 끝나지 않은 것 전부)
export function weekSchedule(tasks, ref, compared) {
  return groupBySection(tasks, ref).schedule.filter((t) => !compared || t.changed_latest || t.new_latest);
}

export function shortDate(s) {
  if (!s) return '';
  const [, m, d] = s.split('-');
  return `${Number(m)}/${Number(d)}`;
}

export function period(t) {
  const a = shortDate(t.start_on);
  const b = shortDate(t.due_on);
  if (!a && !b) return '';
  if (t.start_on && t.due_on && t.start_on.slice(0, 4) !== t.due_on.slice(0, 4)) {
    return `${t.start_on.replaceAll('-', '.')} ~ ${t.due_on.replaceAll('-', '.')}`;
  }
  return a && b ? `${a} ~ ${b}` : a ? `${a} 시작` : `기한 ${b}`;
}

/* ---------- 타임라인(연구원별 일정) ---------- */
// 막대 기간은 Planner 의 시작일 ~ 기한. 하나만 있으면 그날 하루짜리 점이다.
// 1/1 ~ 12/31 같은 긴 작업은 줄 전체를 덮는다. 6월부터 주 단위 작업 대신 긴 작업의 참고 글을 고쳐 와서
// 최근 기간은 긴 작업이 곧 지금 맡은 일이라 기본은 그리고, 숨길 수 있게 한다.
export const TL_ZOOMS = [
  { key: '6w', label: '6주', weeks: 6 },
  { key: 'q', label: '분기', weeks: 13 },
  { key: 'h', label: '반년', weeks: 26 },
];
export const LONG_DAYS = 60;

// 보이는 기간: 고른 주(월요일) 뒤로 2주를 남기고, 앞으로 채운다. 늘 월요일에 시작해 일요일에 끝난다.
export function timelineWindow(week, weeks) {
  const start = addDays(week, -7 * (weeks - 3));
  const end = addDays(week, 7 * 2 + 6);
  return { start, end, days: daysBetween(start, end) + 1 };
}

export function barOf(t) {
  const a = t.start_on || t.due_on;
  const b = t.due_on || t.start_on;
  if (!a) return null;
  return { start: a, end: b < a ? a : b, point: !(t.start_on && t.due_on) };
}

export function isLong(t) {
  const bar = barOf(t);
  return !!bar && daysBetween(bar.start, bar.end) + 1 > LONG_DAYS;
}

// 겹치지 않게 줄(lane)을 나눈다. reserve = 이름을 막대 밖에 쓰는 작업(점, 좁은 막대)의 이름이 차지하는 날 수.
export function stackLanes(items, reserve = 0) {
  const ends = [];
  const lane = new Map();
  const sorted = [...items].sort((x, y) => x.bar.start.localeCompare(y.bar.start) || y.bar.end.localeCompare(x.bar.end));
  for (const it of sorted) {
    const named = it.bar.point || it.narrow ? addDays(it.bar.start, reserve) : '';
    const end = named > it.bar.end ? named : it.bar.end;
    let k = ends.findIndex((e) => e < it.bar.start);
    if (k < 0) k = ends.length;
    ends[k] = end;
    lane.set(it.task.id, k);
  }
  return { lane, count: Math.max(1, ends.length) };
}

// 팀 하나의 사람별 타임라인 줄
export function timelineRows(team, win, showLong) {
  return people(team.members, team.tasks).map((p) => {
    const mine = tasksOf(team.tasks, p.name);
    const items = [];
    let longN = 0;
    let undated = 0;
    for (const t of mine) {
      const bar = barOf(t);
      if (!bar) {
        undated += 1;
        continue;
      }
      if (bar.end < win.start || bar.start > win.end) continue;
      if (!showLong && isLong(t)) {
        longN += 1;
        continue;
      }
      items.push({ task: t, bar });
    }
    const lateBefore = mine.filter((t) => t.status !== '완료' && t.due_on && t.due_on < win.start);
    return { p, items, longN, undated, lateBefore };
  });
}

export const IMPORT_ERRORS = {
  upload_failed: '올리지 못했습니다.',
  not_xlsx: 'xlsx 파일이 아닙니다.',
  not_planner_export: 'Teams Planner 에서 내보낸 파일이 아닙니다. Planner 의 플랜 내보내기 파일을 올려 주세요.',
  older_export: '이미 올린 파일보다 내보낸 날짜가 앞선 파일입니다.',
  file_too_large: '파일이 너무 큽니다(20MB 까지).',
  empty_file: '빈 파일입니다.',
  lab_editor_only: '올리기 권한이 없습니다.',
};
