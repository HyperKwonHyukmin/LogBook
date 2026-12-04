// 80 — 연구원 현황(Teams Planner 작업)을 운영 기록의 현업 문제(issue)나 기술(task)로 넣을 때의 칸 채우기.
// 넣은 기록에는 planner 칸(작업 ID, 이름, 팀, 연구원, 넣은 날)을 남긴다. 같은 작업을 두 번 넣지 않게 하고, 연구원 현황에 '넣음'을 보이는 데 쓴다.
// 채운 값은 고치기 창에 먼저 보이고, 사람이 확인하고 저장해야 기록이 된다.
import { NEW_VALUE, newNameKey } from './editors';
import { todayKst } from './opsFilters.js';

export const SEND_KINDS = {
  issue: { label: '현업', tab: 'act' },
  task: { label: '기술', tab: 'task' },
};

const same = (a, b) => (a || '').trim().toLowerCase() === (b || '').trim().toLowerCase();

/** 운영 기록 줄([{id, data}]) → Planner 작업 ID 별로 넣은 기록 [{kind, id, title}] */
export function plannerLinks(rows) {
  const out = new Map();
  for (const row of rows || []) {
    const d = row?.data;
    const key = d?.planner?.task_id;
    if (!key || !SEND_KINDS[d.kind]) continue;
    if (!out.has(key)) out.set(key, []);
    out.get(key).push({ kind: d.kind, id: row.id, title: d.title || '' });
  }
  return out;
}

/** 이미 넣은 기록(같은 종류). db = groupRecords 결과 */
export function linkedRecord(db, kind, taskId) {
  const list = kind === 'issue' ? db.issues : db.tasks;
  return list.find((r) => r.planner?.task_id === taskId) || null;
}

/** Planner 작업 하나 → 새 기록의 미리 채울 칸 */
export function fromPlanner(kind, t, team, db, today = todayKst()) {
  const owner = (db.people || []).find((p) => same(p.name, t.bucket));
  const note = (t.note || '').trim() || null;
  const open = t.status !== '완료';
  const planner = { task_id: t.id, name: t.name, team: team || '', bucket: t.bucket || '', linked_on: today };
  if (kind === 'issue') {
    const v = {
      title: t.name,
      symptom: note,
      owner_person_id: owner?.id || null,
      due: open ? t.due_on || null : null,
      received_on: t.created_on || t.start_on || today,
      planner,
    };
    const dept = (t.request_depts || [])[0] || '';
    const org = dept ? (db.orgs || []).find((o) => same(o.name, dept)) : null;
    if (org) v.org_id = org.id;
    else if (dept) {
      v.org_id = NEW_VALUE;               // 저장할 때 같은 이름의 조직을 만든다(고치기 창의 '+ 새 조직 만들기'와 같은 길)
      v[newNameKey('org_id')] = dept;
    }
    return v;
  }
  return {
    title: t.name,
    purpose: note,
    owner_person_id: owner?.id || null,
    milestone_due: open ? t.due_on || null : null,
    planner,
  };
}
