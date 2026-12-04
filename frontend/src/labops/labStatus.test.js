import { describe, expect, it } from 'vitest';
import { addSums, groupBySection, isStalled, people, period, sectionOf, summarize, weekRange, weekSchedule, weekStart, weeklyText, timelineWindow, barOf, isLong, stackLanes, timelineRows } from './labStatus.js';

const REF = '2026-12-04';   // 목요일
const base = { name: '작업', bucket: '김윤환', status: '진행 중', category: '', note: '', changed_latest: false, new_latest: false };
const t = (o) => ({ ...base, ...o });

describe('labStatus', () => {
  it('기준일이 든 주의 월요일', () => {
    expect(weekStart(REF)).toBe('2026-11-30');
    expect(weekStart('2026-11-30')).toBe('2026-11-30');
    expect(weekStart('2026-12-06')).toBe('2026-11-30');
  });

  it('구역 나누기: 지연이 먼저, 고친 글, 진행, 시작 전, 이번 주 완료만', () => {
    expect(sectionOf(t({ due_on: '2026-12-01', changed_latest: true }), REF)).toBe('late');
    expect(sectionOf(t({ due_on: '2026-12-31', changed_latest: true }), REF)).toBe('changed');
    expect(sectionOf(t({ due_on: '2026-12-31', new_latest: true, status: '시작 안 함' }), REF)).toBe('changed');
    expect(sectionOf(t({ due_on: '2026-12-31' }), REF)).toBe('doing');
    expect(sectionOf(t({ status: '시작 안 함' }), REF)).toBe('todo');
    expect(sectionOf(t({ status: '완료', completed_on: '2026-12-01' }), REF)).toBe('done');
    expect(sectionOf(t({ status: '완료', completed_on: '2026-11-20' }), REF)).toBeNull();
  });

  it('휴가와 출장은 따로, 지난 완료는 숨김', () => {
    expect(sectionOf(t({ name: '[연차/출장/기타]', due_on: '2026-11-01' }), REF)).toBe('schedule');
    expect(sectionOf(t({ name: '일정', category: '휴가&출장', status: '완료', completed_on: '2026-10-01' }), REF)).toBeNull();
    expect(sectionOf(t({ name: '건강검진', category: '현업지원과제', labels: '현업지원과제;휴가&출장', due_on: '2026-11-01' }), REF)).toBe('schedule');
  });

  it('멈춤 = 진행 중인데 참고가 14일 동안 그대로', () => {
    expect(isStalled(t({ note_changed_on: '2026-11-20' }), REF)).toBe(true);
    expect(isStalled(t({ note_changed_on: '2026-11-21' }), REF)).toBe(false);
    expect(isStalled(t({ note_changed_on: '2026-11-01', status: '시작 안 함' }), REF)).toBe(false);
  });

  it('사람 목록은 버킷 순서에 작업에만 나온 이름을 더한다', () => {
    const list = people([{ name: '김윤환', title: '책임연구원' }], [t({ bucket: '권혁민' })]);
    expect(list.map((p) => p.name)).toEqual(['김윤환', '권혁민']);
    expect(list[0].title).toBe('책임연구원');
  });

  it('요약 숫자와 주간 보고 글', () => {
    const tasks = [
      t({ name: 'A', due_on: '2026-12-31', changed_latest: true, note: '1줄\n2줄', note_changed_on: REF, note_changed_known: true }),
      t({ name: 'B', due_on: '2026-12-01' }),
      t({ name: 'C', bucket: '권혁민', status: '완료', completed_on: '2026-12-02' }),
    ];
    const s = summarize(tasks, REF);
    expect([s.late, s.changed, s.doing, s.done]).toEqual([1, 1, 1, 1]);
    expect(s.lastChanged).toBe(REF);
    expect(summarize([t({ note_changed_on: REF })], REF).lastChanged).toBe('');   // 첫 파일에서 처음 본 날은 고친 날이 아니다
    const g = groupBySection(tasks, REF);
    expect(g.changed[0].name).toBe('A');
    const text = weeklyText('시스템솔루션팀', [{ name: '김윤환', title: '책임연구원' }], tasks, REF);
    expect(text).toContain('■ 김윤환 책임연구원');
    expect(text).toContain('  - A\n      1줄\n      2줄');
    expect(text).toContain('[지연]');
    expect(text).toContain('■ 권혁민\n  [이번 주 완료]\n  - C');
  });

  it('주 범위, 팀 숫자 더하기, 주간 보고의 휴가와 출장', () => {
    expect(weekRange('2026-11-30')).toBe('11/30 ~ 12/6');
    const s = addSums([{ late: 1, changed: 2, doing: 3, done: 0, todo: 0, stalled: 1, lastChanged: '2026-11-27' },
      { late: 0, changed: 1, doing: 1, done: 2, todo: 1, stalled: 0, lastChanged: '2026-12-04' }]);
    expect([s.late, s.changed, s.doing, s.done, s.stalled, s.lastChanged]).toEqual([1, 3, 4, 2, 1, '2026-12-04']);
    const trips = [t({ name: '[연차/출장/기타]', changed_latest: true }), t({ name: '[연차/출장/기타] 예전', id: 2 })];
    expect(weekSchedule(trips, REF, true).map((x) => x.name)).toEqual(['[연차/출장/기타]']);
    expect(weekSchedule(trips, REF, false)).toHaveLength(2);       // 처음 올린 파일이면 끝나지 않은 것 전부
  });

  it('기간 표기', () => {
    expect(period({ start_on: '2026-11-02', due_on: '2026-11-06' })).toBe('11/2 ~ 11/6');
    expect(period({ start_on: '2026-01-01', due_on: '2027-04-30' })).toBe('2026.01.01 ~ 2027.04.30');
    expect(period({ due_on: '2026-11-06' })).toBe('기한 11/6');
    expect(period({})).toBe('');
  });
});

describe('타임라인', () => {
  it('보이는 기간은 고른 주 뒤로 2주를 남기고 월요일에 시작한다', () => {
    expect(timelineWindow('2026-11-30', 6)).toEqual({ start: '2026-11-09', end: '2026-12-20', days: 42 });
    expect(timelineWindow('2026-11-30', 13).days).toBe(91);
  });

  it('막대 기간은 시작일 ~ 기한, 하나만 있으면 점, 둘 다 없으면 그리지 않는다', () => {
    expect(barOf({ start_on: '2026-11-30', due_on: '2026-12-04' })).toEqual({ start: '2026-11-30', end: '2026-12-04', point: false });
    expect(barOf({ due_on: '2026-11-20' })).toEqual({ start: '2026-11-20', end: '2026-11-20', point: true });
    expect(barOf({ start_on: '2026-12-10', due_on: '2026-12-01' }).end).toBe('2026-12-10');
    expect(barOf({})).toBeNull();
    expect(isLong({ start_on: '2026-01-01', due_on: '2026-12-31' })).toBe(true);
    expect(isLong({ start_on: '2026-11-30', due_on: '2026-12-04' })).toBe(false);
  });

  it('겹치는 막대는 다른 줄로, 점 작업은 이름 자리까지 비워 둔다', () => {
    const it = (id, s, e, point = false) => ({ task: { id }, bar: { start: s, end: e, point } });
    const r = stackLanes([it('a', '2026-11-30', '2026-12-04'), it('b', '2026-12-01', '2026-12-03'), it('c', '2026-12-07', '2026-12-11')]);
    expect([r.lane.get('a'), r.lane.get('b'), r.lane.get('c')]).toEqual([0, 1, 0]);
    expect(r.count).toBe(2);
    const p = stackLanes([it('p', '2026-11-30', '2026-11-30', true), it('q', '2026-12-02', '2026-12-04')], 5);
    expect(p.lane.get('q')).toBe(1);
    const n = stackLanes([{ ...it('n', '2026-11-30', '2026-11-30'), narrow: true }, it('m', '2026-12-02', '2026-12-04')], 5);
    expect(n.lane.get('m')).toBe(1);                       // 좁은 막대도 이름 자리를 비운다
    expect(stackLanes([{ ...it('n', '2026-11-30', '2026-11-30'), narrow: true }, it('m', '2026-12-02', '2026-12-04')], 1).lane.get('m')).toBe(0);
  });

  it('사람마다 기간 안의 작업만 싣고, 긴 작업과 날짜 없는 작업과 앞 기간 지연을 따로 센다', () => {
    const team = {
      members: [{ name: '김', title: '책임' }],
      tasks: [
        { id: '1', bucket: '김', status: '진행 중', start_on: '2026-11-30', due_on: '2026-12-04' },
        { id: '2', bucket: '김', status: '진행 중', start_on: '2026-01-01', due_on: '2026-12-31' },
        { id: '3', bucket: '김', status: '시작 안 함' },
        { id: '4', bucket: '김', status: '진행 중', start_on: '2026-10-01', due_on: '2026-10-10' },
        { id: '5', bucket: '김', status: '완료', start_on: '2026-10-01', due_on: '2026-10-10' },
      ],
    };
    const win = timelineWindow('2026-11-30', 6);
    const [row] = timelineRows(team, win, false);
    expect(row.items.map((x) => x.task.id)).toEqual(['1']);
    expect([row.longN, row.undated, row.lateBefore.map((t) => t.id)]).toEqual([1, 1, ['4']]);
    expect(timelineRows(team, win, true)[0].items.map((x) => x.task.id)).toEqual(['1', '2']);
  });
});
