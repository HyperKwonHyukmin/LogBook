import { describe, expect, it } from 'vitest';
import { fromPlanner, linkedRecord, plannerLinks } from './fromPlanner.js';
import { groupRecords } from './opsFilters.js';

const TASK = {
  id: 'T2', name: 'Side P/W 권상', bucket: '김윤환', status: '진행 중', note: '하중 조건 정리\n', due_on: '2026-11-20',
  start_on: '2026-11-16', created_on: '2026-11-10', request_depts: ['기장설계부'],
};

describe('연구원 현황 작업을 운영 기록으로', () => {
  const db = groupRecords([
    { kind: 'person', id: 'p1', name: '김윤환' },
    { kind: 'org', id: 'o1', name: '기장설계부' },
    { kind: 'issue', id: 'i1', title: '옛 문제', planner: { task_id: 'T9' } },
  ]);

  it('현업 문제: 제목, 증상(참고 글), 담당, 답할 기한, 접수일, 요청 조직을 채우고 출처를 남긴다', () => {
    const v = fromPlanner('issue', TASK, '시스템솔루션팀', db, '2026-12-04');
    expect(v).toMatchObject({
      title: 'Side P/W 권상', symptom: '하중 조건 정리', owner_person_id: 'p1', due: '2026-11-20', received_on: '2026-11-10', org_id: 'o1',
      planner: { task_id: 'T2', name: 'Side P/W 권상', team: '시스템솔루션팀', bucket: '김윤환', linked_on: '2026-12-04' },
    });
  });

  it('목록에 없는 의뢰 부서는 새 조직으로 만들 이름을 넣고, 완료한 작업은 기한을 비운다', () => {
    const v = fromPlanner('issue', { ...TASK, status: '완료', request_depts: ['선실설계부'], bucket: '없는 사람' }, '', db);
    expect(v.org_id).toBe('__new');
    expect(v._new_org_id).toBe('선실설계부');
    expect(v.due).toBeNull();
    expect(v.owner_person_id).toBeNull();
  });

  it('기술: 제목, 하는 일(참고 글), 담당, 목표 기한', () => {
    const v = fromPlanner('task', TASK, '시스템솔루션팀', db, '2026-12-04');
    expect(v).toMatchObject({ title: 'Side P/W 권상', purpose: '하중 조건 정리', owner_person_id: 'p1', milestone_due: '2026-11-20' });
    expect(v.planner.task_id).toBe('T2');
  });

  it('넣은 기록을 Planner 작업 ID 로 찾는다', () => {
    expect(linkedRecord(db, 'issue', 'T9').id).toBe('i1');
    expect(linkedRecord(db, 'task', 'T9')).toBeNull();
    const links = plannerLinks([
      { id: 'i1', data: { kind: 'issue', title: '옛 문제', planner: { task_id: 'T9' } } },
      { id: 'k1', data: { kind: 'task', title: '기술', planner: { task_id: 'T9' } } },
      { id: 'm1', data: { kind: 'meeting', planner: { task_id: 'T9' } } },
      { id: 'x', data: null },
    ]);
    expect(links.get('T9').map((x) => x.kind)).toEqual(['issue', 'task']);
  });
});
