// LeaderBoard 에서 옮긴 시험(node:test 로 돌던 것을 vitest 로). 내용은 그대로.
import { test } from 'vitest';
import assert from 'node:assert/strict';
import {
  todayKst, daysFrom, addDays, groupRecords, filterActions, actionCounts, ACTION_KINDS,
  isClosed, isOverdue, isUnanswered, homeMeetings, reschedule, lastReschedule, openFromSeries, toAnswer, replyPlan,
  materialsOf, currentDecisions, pendingDecisions, supportRequests, weeksAhead, peopleSummary,
  areaGrid, areaSummary, orgLookup, orgLabel, areaTrail, agendaAreas, pastMeetings, areaOrgRows, areaGroups, choices, choiceUse,
  filterIssues, issueCounts, issueChain, issuesOfTask, issueTimeline, taskStage, byTaskStage, isActiveTask,
} from './opsFilters.js';

const TODAY = '2026-11-28';
const D = (n, hm) => addDays(TODAY, n) + (hm ? 'T' + hm : '');

// 가상 이름만 쓴다.
function sample() {
  return groupRecords([
    { kind: 'person', id: 'p1', name: '김가람' },
    { kind: 'person', id: 'p2', name: '이도윤' },
    { kind: 'series', id: 's1', name: '본부 주관 회의', watch: true, lead: true },
    { kind: 'series', id: 's2', name: '주간 운영회의', watch: true },
    { kind: 'series', id: 's3', name: '안 보는 회의', watch: false },
    { kind: 'meeting', id: 'm1', series_id: 's1', starts_at: D(-30, '10:00'), status: '완료', reschedules: [] },
    { kind: 'meeting', id: 'm2', series_id: 's1', starts_at: D(9, '10:00'), status: '예정', material_due: D(5), reschedules: [] },
    { kind: 'meeting', id: 'm3', series_id: 's2', starts_at: D(2, '09:00'), status: '예정', reschedules: [] },
    { kind: 'meeting', id: 'm4', series_id: 's3', starts_at: D(1, '09:00'), status: '예정', reschedules: [] },
    { kind: 'meeting', id: 'm5', series_id: 's2', starts_at: D(4, '09:00'), status: '취소', reschedules: [] },
    { kind: 'agenda', id: 'a1', meeting_id: 'm1', order: 1, needs_decision: true, carried_action_ids: [] },
    { kind: 'agenda', id: 'a2', meeting_id: 'm2', order: 1, needs_decision: true, carried_action_ids: ['x3'] },
    { kind: 'agenda', id: 'a3', meeting_id: 'm5', order: 1, needs_decision: true, carried_action_ids: [] },
    { kind: 'decision', id: 'd1', agenda_id: 'a1', text: '첫 결정' },
    { kind: 'decision', id: 'd2', agenda_id: 'a1', text: '바꾼 결정', supersedes_id: 'd1' },
    // x1 진행·3일 뒤 / x2 진행·2일 지남 / x3 조치 완료+회신 전·1일 지남 / x4 담당 없음 / x5 기한 없음
    // x6 종결(회신 불필요) / x7 18일 뒤 / x8 조치 완료+회신 완료 = 종결
    { kind: 'action', id: 'x1', source_agenda_id: 'a1', owner_person_id: 'p1', due: D(3), work_status: '진행', report_required: true, report_status: '회신 전' },
    { kind: 'action', id: 'x2', source_agenda_id: 'a1', owner_person_id: 'p2', due: D(-2), work_status: '진행', report_required: false, report_status: '해당 없음' },
    { kind: 'action', id: 'x3', source_agenda_id: 'a1', owner_person_id: 'p2', due: D(-1), work_status: '조치 완료', report_required: true, report_status: '회신 전' },
    { kind: 'action', id: 'x4', source_agenda_id: 'a1', owner_person_id: null, due: D(6), work_status: '미착수', report_required: false, report_status: '해당 없음' },
    { kind: 'action', id: 'x5', source_agenda_id: 'a1', owner_person_id: 'p1', due: null, work_status: '미착수', report_required: true, report_status: '회신 전' },
    { kind: 'action', id: 'x6', source_agenda_id: 'a1', owner_person_id: 'p1', due: D(-20), work_status: '조치 완료', report_required: false, report_status: '해당 없음' },
    { kind: 'action', id: 'x7', source_agenda_id: 'a1', owner_person_id: 'p1', due: D(18), work_status: '미착수', report_required: false, report_status: '해당 없음' },
    { kind: 'action', id: 'x8', source_agenda_id: 'a1', owner_person_id: 'p2', due: D(-3), work_status: '조치 완료', report_required: true, report_status: '회신 완료' },
    { kind: 'task', id: 't1', title: '과제 1', owner_person_id: 'p1', status: '진행', milestone_due: D(10), request: '인력 1명' },
    { kind: 'task', id: 't2', title: '과제 2', owner_person_id: 'p2', status: '보류', milestone_due: D(3), request: '장비' },
    { kind: 'task', id: 't3', title: '과제 3', owner_person_id: 'p1', status: '검토', milestone_due: D(2), request: null },
    { kind: 'material', id: 'f1', meeting_id: 'm1', role: '제출본', file_name: 'v3.pptx', submitted_on: D(-31) },
    { kind: 'material', id: 'f2', meeting_id: 'm2', role: '제출본', file_name: 'v4.pptx', submitted_on: D(-1) },
  ]);
}
const ids = (list) => list.map((r) => r.id);

test('한국 날짜: PC 시간대와 상관없이 UTC+9 로 자른다', () => {
  assert.equal(todayKst(new Date('2026-11-27T15:00:00Z')), '2026-11-28');
  assert.equal(todayKst(new Date('2026-11-27T14:59:59Z')), '2026-11-27');
  assert.equal(daysFrom('2026-12-01T09:00', '2026-11-28'), 3);
  assert.equal(daysFrom('2026-11-27', '2026-11-28'), -1);
  assert.equal(addDays('2026-12-30', 3), '2027-01-02');
  assert.equal(daysFrom('2027-03-01', '2027-02-28'), 1);
});

test('묶기: 모르는 종류와 빈 값은 건너뛴다', () => {
  const db = groupRecords([null, { kind: 'action', id: 'x' }, { kind: 'secret', id: 'y' }, { kind: 'task' }]);
  assert.deepEqual(ids(db.actions), ['x']);
  assert.equal(db.byId.size, 1);
});

test('종결 규칙: 조치 완료 + (회신 불필요 또는 회신 완료)', () => {
  const db = sample();
  assert.deepEqual(ids(filterActions(db, { kind: 'closed', today: TODAY })).sort(), ['x6', 'x8']);
  // 조치 완료 + 회신 전 은 종결이 아니고 미회신 약속에 남는다
  const x3 = db.byId.get('x3');
  assert.equal(isClosed(x3), false);
  assert.equal(isUnanswered(x3), true);
  assert.ok(ids(filterActions(db, { kind: 'waiting', today: TODAY })).includes('x3'));
  assert.ok(ids(filterActions(db, { kind: 'open', today: TODAY })).includes('x3'));
});

test('기한 초과: 조치를 끝낸 건은 기한이 지나도 세지 않는다', () => {
  const db = sample();
  assert.equal(isOverdue(db.byId.get('x2'), TODAY), true);
  assert.equal(isOverdue(db.byId.get('x3'), TODAY), false);
  assert.equal(isOverdue(db.byId.get('x8'), TODAY), false);
  assert.equal(actionCounts(db, { today: TODAY }).overdue, 1);
  assert.ok(!ids(filterActions(db, { kind: 'due', today: TODAY })).includes('x3'));
});

test('7일 기간: 기본은 7일, 지난 미결 건은 기간과 상관없이 남는다', () => {
  const db = sample();
  assert.deepEqual(ids(filterActions(db, { kind: 'due', today: TODAY })), ['x2', 'x1', 'x4']);
  assert.deepEqual(ids(filterActions(db, { kind: 'due', today: TODAY, days: 30 })), ['x2', 'x1', 'x4', 'x7']);
  // 기간 경계: 7일 뒤는 들어가고 8일 뒤는 빠진다
  const edge = groupRecords([
    { kind: 'action', id: 'e7', due: D(7), work_status: '진행' },
    { kind: 'action', id: 'e8', due: D(8), work_status: '진행' },
    { kind: 'action', id: 'old', due: D(-400), work_status: '미착수' },
  ]);
  assert.deepEqual(ids(filterActions(edge, { kind: 'due', today: TODAY })), ['old', 'e7']);
});

test('홈 숫자 = 그 숫자를 눌렀을 때 열리는 목록의 길이(모든 거르기·기간·담당)', () => {
  const db = sample();
  for (const days of [7, 14, 30]) {
    for (const owner of [null, 'p1', 'p2']) {
      const counts = actionCounts(db, { today: TODAY, days, owner });
      for (const kind of Object.keys(ACTION_KINDS)) {
        assert.equal(counts[kind], filterActions(db, { kind, today: TODAY, days, owner }).length, kind + '/' + days + '/' + owner);
      }
    }
  }
  assert.deepEqual(actionCounts(db, { today: TODAY }), { open: 6, due: 3, waiting: 3, missing: 2, closed: 2, overdue: 1 });
});

test('목록 순서: 기한 빠른 순, 기한 없는 건 맨 뒤', () => {
  const db = sample();
  assert.deepEqual(ids(filterActions(db, { kind: 'open', today: TODAY })), ['x2', 'x3', 'x1', 'x4', 'x7', 'x5']);
});

test('담당·기한 미정: 열린 조치만', () => {
  const db = sample();
  assert.deepEqual(ids(filterActions(db, { kind: 'missing', today: TODAY })), ['x4', 'x5']);
});

test('모르는 거르기와 today 없음은 오류', () => {
  const db = sample();
  assert.throws(() => filterActions(db, { kind: 'nope', today: TODAY }));
  assert.throws(() => filterActions(db, { kind: 'open' }));
});

test('홈 띠: lead 회의체가 주 보고 회의, 나머지는 지켜보는 예정 회의만 시간순', () => {
  const db = sample();
  const { main, others } = homeMeetings(db);
  assert.equal(main.id, 'm2');
  assert.deepEqual(ids(others), ['m3']); // m4 는 안 보는 회의체, m5 는 취소
});

test('연기된 회차: 같은 번호로 일시만 바뀌고 이력이 남는다, 원본은 그대로', () => {
  const db = sample();
  const m3 = db.byId.get('m3');
  const moved = reschedule(m3, D(12, '09:00'), { reason: '일정 겹침', at: TODAY });
  assert.equal(moved.id, 'm3');
  assert.equal(moved.starts_at, D(12, '09:00'));
  assert.deepEqual(lastReschedule(moved), { from: D(2, '09:00'), to: D(12, '09:00'), reason: '일정 겹침', at: TODAY });
  assert.equal(m3.starts_at, D(2, '09:00'));
  assert.equal(m3.reschedules.length, 0);
  assert.equal(reschedule(moved, moved.starts_at), moved);
  // 다시 묶으면 홈 순서와 4주 마감에 새 일시가 반영된다
  const db2 = groupRecords([...db.byId.values()].map((r) => (r.id === 'm3' ? { ...moved, material_due: D(10) } : r)));
  assert.deepEqual(ids(homeMeetings(db2).others), ['m3']);
  assert.equal(homeMeetings(db2).main.id, 'm2');
  const week1 = weeksAhead(db2, TODAY)[1].items.filter((i) => i.type === 'material');
  assert.deepEqual(week1.map((i) => i.record.id), ['m3']);
  assert.throws(() => reschedule(m3, ''));
});

test('답할 약속: 지난 회차의 열린 조치 + 안건에 연결한 조치, 종결은 빠진다', () => {
  const db = sample();
  const m2 = db.byId.get('m2');
  assert.deepEqual(ids(openFromSeries(db, m2)).sort(), ['x1', 'x2', 'x3', 'x4', 'x5', 'x7']);
  assert.deepEqual(ids(toAnswer(db, m2)), ['x2', 'x3', 'x1', 'x4', 'x7', 'x5']);
  // 회신 완료로 바꾸면 종결 → 두 회차 어디서 봐도 빠진다
  const done = groupRecords([...db.byId.values()].map((r) => (r.id === 'x3' ? { ...r, report_status: '회신 완료', reported_meeting_id: 'm2' } : r)));
  assert.ok(!ids(toAnswer(done, done.byId.get('m2'))).includes('x3'));
  assert.ok(ids(filterActions(done, { kind: 'closed', today: TODAY })).includes('x3'));
  assert.ok(!ids(filterActions(done, { kind: 'waiting', today: TODAY })).includes('x3'));
});

test('회신할 회의: 연결한 예정 회의, 없으면 null', () => {
  const db = sample();
  assert.equal(replyPlan(db, db.byId.get('x3')).id, 'm2');
  assert.equal(replyPlan(db, db.byId.get('x1')), null);
});

test('발표본: 새 판은 그 회차에만, 지난 회차는 당시 제출본', () => {
  const db = sample();
  assert.equal(materialsOf(db, db.byId.get('m1')).submitted.file_name, 'v3.pptx');
  assert.equal(materialsOf(db, db.byId.get('m2')).submitted.file_name, 'v4.pptx');
  assert.equal(materialsOf(db, db.byId.get('m3')).submitted, null);
});

test('결정 대기: 바꾼 결정은 유효, 취소된 회의는 뺀다', () => {
  const db = sample();
  assert.deepEqual(ids(currentDecisions(db)), ['d2']);
  assert.deepEqual(pendingDecisions(db).map((o) => o.agenda.id), ['a2']);
});

test('지원 요청과 4주 마감: 보류·종료 과제와 끝낸 조치는 뺀다', () => {
  const db = sample();
  assert.deepEqual(ids(supportRequests(db)), ['t1']);
  const weeks = weeksAhead(db, TODAY);
  assert.equal(weeks.length, 4);
  assert.deepEqual(weeks[0].items.map((i) => i.record.id), ['t3', 'x1', 'm2', 'x4']);
  assert.deepEqual(weeks[1].items.map((i) => i.record.id), ['t1']);
  assert.deepEqual(weeks[2].items.map((i) => i.record.id), ['x7']);
  assert.equal(weeks[0].from, TODAY);
  assert.equal(weeks[3].to, D(27));
});

test('사람: 열린 조치와 기간 안 마감은 후속조치 목록과 같은 조건', () => {
  const db = sample();
  const rows = peopleSummary(db, { today: TODAY });
  const p1 = rows.find((r) => r.person.id === 'p1');
  assert.deepEqual(ids(p1.tasks), ['t1', 't3']);
  assert.equal(p1.open, filterActions(db, { kind: 'open', today: TODAY, owner: 'p1' }).length);
  assert.equal(p1.open, 3);
  assert.equal(p1.dueSoon, 1);
  assert.equal(rows.find((r) => r.person.id === 'p2').dueSoon, 1);
});

// ── 2차: 전략 지도 ──────────────────────────────────────────────────────
function strategy() {
  return groupRecords([
    { kind: 'area', id: 'ar1', name: 'CAD 기반 모델 생성', stages: [{ id: 'st1', name: '형상 변환' }, { id: 'st2', name: '구조 이상화' }, { id: 'st3', name: '검증' }], secured_evidence: null },
    { kind: 'area', id: 'ar2', name: '권상 해석', stages: [{ id: 'sq1', name: '해석' }], secured_evidence: '표준 절차 승인' },
    { kind: 'org', id: 'o1', name: '가람기술부', former_names: [{ name: '가람기획팀', until: D(-100) }] },
    { kind: 'org', id: 'o2', name: '누리설계부' },
    { kind: 'org', id: 'o3', name: '조사 안 한 조직' },
    { kind: 'relation', id: 'r1', area_id: 'ar1', stage_id: 'st1', org_id: 'o1', type: '경쟁', basis: '확인된 사실' },
    { kind: 'relation', id: 'r2', area_id: 'ar1', stage_id: 'st2', org_id: 'o1', type: '협력', basis: '담당자 판단' },
    { kind: 'relation', id: 'r3', area_id: 'ar1', stage_id: 'st1', org_id: 'o2', type: '수요', basis: null },
    { kind: 'relation', id: 'r4', area_id: 'ar2', stage_id: 'sq1', org_id: 'o1', type: '역할 조율', basis: '합의한 방향' },
    { kind: 'relation', id: 'r5', area_id: 'ar1', stage_id: 'gone', org_id: 'o2', type: '협력', basis: '확인된 사실' },
    { kind: 'tactic', id: 'tc1', area_id: 'ar1', text: '같은 블록으로 산출물 비교', due: D(5), status: '진행' },
    { kind: 'tactic', id: 'tc2', area_id: 'ar1', text: '끝난 전술', due: D(3), status: '완료' },
    { kind: 'task', id: 't1', title: 'STEP→BDF', status: '진행', area_ids: ['ar1'] },
    { kind: 'series', id: 's1', name: '분기 전략회의', watch: true },
    { kind: 'meeting', id: 'm1', series_id: 's1', starts_at: D(-10, '10:00'), status: '완료' },
    { kind: 'meeting', id: 'm2', series_id: 's1', starts_at: D(12, '10:00'), status: '예정' },
    { kind: 'agenda', id: 'a1', meeting_id: 'm1', task_ids: ['t1'], needs_decision: true, carried_action_ids: [] },
    { kind: 'agenda', id: 'a2', meeting_id: 'm2', area_ids: ['ar1'], task_ids: [], needs_decision: true, carried_action_ids: [] },
    { kind: 'decision', id: 'd1', agenda_id: 'a1', text: '비교 대상 확정', decided_on: D(-10) },
    { kind: 'action', id: 'x1', source_agenda_id: 'a1', due: D(4), work_status: '진행' },
  ]);
}

test('전략 지도: 행 = 단계 순서, 열 = 관계가 있는 조직만, 빈 칸은 미확인', () => {
  const db = strategy();
  const g = areaGrid(db, db.byId.get('ar1'));
  assert.deepEqual(g.stages.map((s) => s.id), ['st1', 'st2', 'st3']);
  assert.deepEqual(g.orgs.map((o) => o.id).sort(), ['o1', 'o2']);   // o3 는 관계가 없어 열이 없다
  const cell = (s, o) => g.rows.find((r) => r.stage.id === s).cells.find((c) => c.org.id === o);
  assert.equal(cell('st1', 'o1').relations[0].id, 'r1');
  assert.equal(cell('st1', 'o1').unknown, false);
  assert.equal(cell('st3', 'o1').unknown, true);
  assert.deepEqual(g.loose.map((r) => r.id), ['r5']);              // 지운 단계의 관계는 따로
});

test('같은 조직이 두 업무에서 다른 관계', () => {
  const db = strategy();
  const rows = orgLookup(db, db.byId.get('o1'));
  // 영역 이름순(한글 정렬), 영역 안에서는 단계 순서
  assert.deepEqual(rows.map((x) => [x.area.id, x.relation.type]), [['ar2', '역할 조율'], ['ar1', '경쟁'], ['ar1', '협력']]);
  assert.equal(rows[1].stage.name, '형상 변환');
  assert.equal(orgLabel(db.byId.get('o1')), '가람기술부 (옛 가람기획팀)');
  assert.equal(orgLabel(null), '(지운 조직)');
});

test('비교표: 조사 안 한 칸은 미확인으로 세고 경쟁 없음과 섞지 않는다, 담당자 판단 따로', () => {
  const db = strategy();
  const s = areaSummary(db, db.byId.get('ar1'));
  assert.equal(s.emptyCells, 3);                      // st2·o2, st3·o1, st3·o2
  assert.equal(s.counts['미확인'], 3);
  assert.equal(s.counts['경쟁'], 1);
  assert.equal(s.counts['협력'], 2);                  // r2 + 단계 밖 r5
  assert.equal(s.judgmentOnly, 1);
  assert.equal(s.noBasis, 1);
  assert.deepEqual(s.rivals.map((o) => o.id), ['o1']);
  assert.equal(s.activeTactics, 1);
  assert.equal(s.evidence, '미확보');
  assert.equal(areaSummary(db, db.byId.get('ar2')).evidence, '확보');
});

test('업무영역 추적: 과제 → 안건 → 결정·조치 시간순, 전술', () => {
  const db = strategy();
  const tr = areaTrail(db, db.byId.get('ar1'));
  assert.deepEqual(tr.tasks.map((t) => t.id), ['t1']);
  assert.deepEqual(tr.items.map((i) => i.type + ':' + i.record.id), ['agenda:a1', 'decision:d1', 'action:x1', 'agenda:a2']);
  assert.deepEqual(tr.tactics.map((t) => t.id), ['tc2', 'tc1']);
});

test('홈 연결: 결정 대기에 영역 이름, 4주 마감에 진행 중 전술만', () => {
  const db = strategy();
  const pend = pendingDecisions(db);
  assert.deepEqual(pend.map((p) => [p.agenda.id, p.areas.map((a) => a.id)]), [['a2', ['ar1']]]);
  assert.deepEqual(agendaAreas(db, db.byId.get('a1')).map((a) => a.id), ['ar1']);   // 과제를 거쳐
  const items = weeksAhead(db, TODAY)[0].items.filter((i) => i.type === 'tactic');
  assert.deepEqual(items.map((i) => i.record.id), ['tc1']);
});

test('지난 회의 이력: 지난 날짜·완료·취소만, 최근 것부터, 결정·할 일·발표본 묶음, 찾기', () => {
  const db = sample();
  const rows = pastMeetings(db, { today: TODAY });
  assert.deepEqual(rows.map((r) => r.meeting.id), ['m5', 'm1']);       // m5 취소(앞날이라도 끝난 회차), m1 완료. 예정 m2·m3·m4 는 빠짐
  const m1 = rows.find((r) => r.meeting.id === 'm1');
  assert.deepEqual(m1.decisions.map((d) => d.id), ['d2']);              // 바뀐 결정은 지금 것만
  assert.equal(m1.actions.length, 8);
  assert.equal(m1.openActions, 6);
  assert.equal(m1.materials[0].file_name, 'v3.pptx');
  assert.deepEqual(pastMeetings(db, { today: TODAY, series: 's2' }).map((r) => r.meeting.id), ['m5']);
  assert.deepEqual(pastMeetings(db, { today: TODAY, q: 'V3' }).map((r) => r.meeting.id), ['m1']);   // 발표본 이름으로도 찾는다
  assert.deepEqual(pastMeetings(db, { today: TODAY, since: D(-5) }).map((r) => r.meeting.id), ['m5']);
  // 예정이지만 날짜가 지난 회차(결과 미입력)도 지난 회의로 보인다
  const late = groupRecords([{ kind: 'meeting', id: 'mx', series_id: 's1', starts_at: D(-1, '10:00'), status: '예정' }]);
  assert.deepEqual(pastMeetings(late, { today: TODAY }).map((r) => r.meeting.id), ['mx']);
});
test('단계 없이 적는 관계와 묶음: 업무 전체 관계는 general, 조직마다 한 줄, 예전 분류는 따로 묶음', () => {
  const db = groupRecords([
    { kind: 'area', id: 'a1', name: 'Mooring', category: '해석 앱', stages: [] },
    { kind: 'area', id: 'a2', name: '옛 영역', category: '상시 수행', stages: [{ id: 's1', name: '해석' }] },
    { kind: 'area', id: 'a3', name: '묶음 없음' },
    { kind: 'org', id: 'o1', name: '나래설계부' },
    { kind: 'org', id: 'o2', name: '가온설계부' },
    { kind: 'relation', id: 'r1', area_id: 'a1', stage_id: null, org_id: 'o1', type: '수요' },
    { kind: 'relation', id: 'r2', area_id: 'a1', stage_id: null, org_id: 'o2', type: '협력' },
    { kind: 'relation', id: 'r3', area_id: 'a2', stage_id: null, org_id: 'o1', type: '경쟁' },
    { kind: 'relation', id: 'r4', area_id: 'a2', stage_id: 's1', org_id: 'o1', type: '수요' },
  ]);
  const g = areaGrid(db, db.byId.get('a2'));
  assert.deepEqual(g.general.map((r) => r.id), ['r3']);
  assert.deepEqual(g.loose, []);
  assert.deepEqual(areaOrgRows(db, db.byId.get('a1')).map((x) => [x.org.id, x.relations.map((r) => r.id)]), [['o2', ['r2']], ['o1', ['r1']]]);
  assert.deepEqual(areaOrgRows(db, db.byId.get('a2'))[0].relations.map((r) => r.id), ['r3', 'r4']);   // 업무 전체 먼저, 그다음 단계 순서
  assert.equal(areaSummary(db, db.byId.get('a2')).counts['경쟁'], 1);
  assert.deepEqual(areaGroups(db).map((x) => [x.name, x.areas.map((a) => a.id)]), [['해석 앱', ['a1', 'a3']], ['상시 수행', ['a2']]]);
});
test('고르기 목록: 저장한 순서를 쓰고, 고정 항목은 빠지지 않고, 더한 관계 종류도 센다', () => {
  const base = groupRecords([]);
  assert.deepEqual(choices(base, 'category'), ['해석 앱', '자료·플랫폼', '선행 연구']);
  const db = groupRecords([
    { kind: 'choices', id: 'c1', lists: { category: ['선행 개발', '해석 앱'], relation: ['기술 이전', '협력'], basis: ['자료 확인'] } },
    { kind: 'area', id: 'a1', name: 'A', category: '선행 개발', stages: [] },
    { kind: 'area', id: 'a2', name: 'B', category: '선행 연구', stages: [] },
    { kind: 'org', id: 'o1', name: '가' },
    { kind: 'relation', id: 'r1', area_id: 'a1', org_id: 'o1', stage_id: null, type: '기술 이전' },
  ]);
  assert.deepEqual(choices(db, 'category'), ['선행 개발', '해석 앱']);
  assert.deepEqual(choices(db, 'relation'), ['기술 이전', '협력', '경쟁', '수요', '역할 조율', '미확인']);   // 기본 5종은 고정
  assert.deepEqual(choices(db, 'basis'), ['자료 확인', '담당자 판단']);
  assert.deepEqual(areaGroups(db).map((g) => g.name), ['선행 개발', '선행 연구']);   // 목록에서 빠진 값도 따로 묶임
  assert.equal(areaSummary(db, db.byId.get('a1')).counts['기술 이전'], 1);
  assert.equal(choiceUse(db, 'category', '선행 개발'), 1);
});
test('현업 문제: 해결해도 남고, 다시 볼 날은 해결한 문제에도, 찾기는 조직·경과까지', () => {
  const db = groupRecords([
    { kind: 'org', id: 'o1', name: '가온선체설계부' },
    { kind: 'task', id: 't1', title: '모델 자동 생성' },
    { kind: 'issue', id: 'i1', title: '모델 FATAL', status: '해결', org_id: 'o1', received_on: D(-20), follow_on: D(5), task_ids: ['t1'],
      log: [{ id: 'l1', on: D(-19), text: '요소 뒤틀림 확인' }], history: [{ at: D(-18), text: '접수 → 해결' }] },
    { kind: 'issue', id: 'i2', title: '옵션 기본값 바꾸기', status: '대응 중', parent_id: 'i1', received_on: D(-10), due: D(-1), task_ids: ['t1'] },
    { kind: 'issue', id: 'i3', title: '단위 혼동', status: '보류', received_on: D(-3), follow_on: D(20) },
    { kind: 'issue', id: 'i4', title: '이어진 고리', status: '접수', parent_id: 'i5', received_on: D(-1) },
    { kind: 'issue', id: 'i5', title: '고리 반대편', status: '접수', parent_id: 'i4', received_on: D(-2) },
  ]);
  assert.deepEqual(ids(filterIssues(db, { kind: 'open', today: TODAY })), ['i4', 'i5', 'i3', 'i2']);
  assert.deepEqual(ids(filterIssues(db, { kind: 'solved', today: TODAY })), ['i1']);
  assert.deepEqual(ids(filterIssues(db, { kind: 'follow', today: TODAY })), ['i1']);
  assert.deepEqual(ids(filterIssues(db, { kind: 'follow', today: TODAY, days: 30 })), ['i1', 'i3']);
  assert.deepEqual(ids(filterIssues(db, { kind: 'all', today: TODAY, q: '가온 뒤틀림' })), ['i1']);
  const c = issueCounts(db, { today: TODAY });
  assert.equal(c.open, 4); assert.equal(c.overdue, 1); assert.equal(c.all, 5);
  assert.deepEqual(ids(issueChain(db, db.byId.get('i2')).before), ['i1']);
  assert.deepEqual(ids(issueChain(db, db.byId.get('i1')).after), ['i2']);
  assert.deepEqual(ids(issueChain(db, db.byId.get('i4')).before), ['i5']);   // 고리가 있어도 멈춘다
  assert.deepEqual(ids(issuesOfTask(db, 't1')), ['i2', 'i1']);
  assert.deepEqual(issueTimeline(db.byId.get('i1')).map((r) => r.type), ['log', 'change']);
  const w = weeksAhead(db, TODAY, 2);
  assert.deepEqual(w[0].items.map((it) => it.type + ':' + it.record.id), ['follow:i1']);
  assert.throws(() => filterIssues(db, { kind: 'x', today: TODAY }));
});
test('기술 성숙도: 예전 상태는 바꿔 읽고, 중단만 쉬는 기술, 목록은 성숙도 순', () => {
  assert.equal(taskStage({ status: '진행' }), '시범 적용');
  assert.equal(taskStage({ status: '종료' }), '유지·고도화');
  assert.equal(taskStage({ status: '보류' }), '중단');
  assert.equal(taskStage({ status: '현업 적용' }), '현업 적용');
  assert.equal(taskStage({}), '연구');
  assert.equal(isActiveTask({ status: '종료' }), true);     // 끝난 기술은 없다: 유지·고도화
  assert.equal(isActiveTask({ status: '중단' }), false);
  const list = [{ title: '나', status: '중단' }, { title: '가', status: '유지·고도화' }, { title: '다', status: '연구' }, { title: '라', status: '접수' }].sort(byTaskStage);
  assert.deepEqual(list.map((t) => t.title), ['다', '라', '가', '나']);
});
