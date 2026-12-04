// 기록 고치기 창. 종류마다 칸 목록(SPECS)만 다르고 창은 하나다.
// 칸 이름은 계획서 '데이터' 절을 따른다.
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AREA_CATEGORIES, ISSUE_STATUSES, TACTIC_STATUSES, TASK_STAGES, TASK_STOPPED, byStart, choices, isClosed, orgLabel, todayKst,
} from './opsFilters.js';
import { fmtD } from './format';
import { newId } from './uuid.js';

const opt = (list) => list.map((v) => ({ value: v, label: v }));
export const WORK_STATUSES = ['미착수', '진행', '조치 완료'];
export const REPORT_STATUSES = ['회신 전', '회신 완료'];
export const TASK_STATUSES = [...TASK_STAGES, TASK_STOPPED];
export const MEETING_STATUSES = ['예정', '완료', '취소'];

export const KIND_LABEL = {
  person: '사람', series: '회의체', meeting: '회차', agenda: '안건', decision: '결정', action: '회의 할 일', task: '기술', material: '발표본',
  area: '업무영역', org: '관련 조직', relation: '관계', tactic: '전술', issue: '현업 문제',
};

const areaField = { name: 'area_ids', label: '업무영역', type: 'multi', options: (db) => db.areas.map((a) => ({ value: a.id, label: a.name })) };
const none = (label = '미정') => [{ value: '', label }];

const people = (db) => [{ value: '', label: '미정' }, ...db.people.map((p) => ({ value: p.id, label: p.name + (p.org ? ' · ' + p.org : '') }))];
const agendaLabel = (db, a) => {
  const m = db.byId.get(a.meeting_id);
  const s = m && db.byId.get(m.series_id);
  return (m ? fmtD(m.starts_at?.slice(0, 10)) + ' ' : '') + (s ? s.name + ' · ' : '') + (a.title || '(제목 없음)');
};

// 칸마다 예시 글자(ph)와 ? 풍선(help)
const HELP = {
 series: {
  name: [
   "예: 주간 운영회의",
   "매번 반복되는 회의의 이름입니다. 날짜는 다음 단계(회의 날짜)에서 따로 적어요."
  ],
  cadence: [
   "예: 매주 월요일",
   null
  ],
  watch: [
   null,
   "켜면 대시보드 위쪽에 이 회의의 다음 날짜가 보여요."
  ],
  lead: [
   null,
   "가장 중요한 회의 하나만 체크하세요. 대시보드 맨 위 큰 칸에 나와요."
  ]
 },
 meeting: {
  series_id: [
   null,
   "어느 정기 회의의 날짜인지 고르세요."
  ],
  starts_at: [
   null,
   "회의 날짜와 시간. 정한 뒤 바뀌면 회의 화면의 일정 변경을 써요."
  ],
  topic: [
   "예: 블록 3개 비교 결과 보고",
   "이 회의에서 보고할 큰 주제 한 줄. 대시보드 맨 위에 보여요."
  ],
  prep_person_id: [
   null,
   "자료를 준비하는 사람. 몰라도 비워 두세요."
  ],
  material_due: [
   null,
   "자료를 미리 내야 하는 날. 대시보드 4주 마감에 떠요."
  ]
 },
 agenda: {
  title: [
   "예: 권상 해석 표준화 진행",
   "회의에서 다룰 주제 하나. 주제마다 하나씩 만들어요."
  ],
  presenter_person_id: [
   null,
   "이 주제를 보고하는 사람."
  ],
  needs_decision: [
   null,
   "회의에서 정해야 할 것이 있으면 체크. 대시보드 '결정 대기'에 떠요."
  ],
  task_ids: [
   null,
   "이 주제와 관련된 기술을 고르면 그 기술에 보고 이력이 쌓여요."
  ],
  carried_action_ids: [
   null,
   "지난 회의에서 '다음에 답하겠다'고 한 일을 고르면, 이 회의에서 답할 목록에 들어가요."
  ]
 },
 decision: {
  text: [
   "예: 시험 블록을 3개로 넓혀 다시 비교한다",
   "회의에서 정한 내용을 한두 문장으로."
  ],
  reason: [
   "예: 블록 1개로는 근거가 부족",
   "왜 그렇게 정했는지. 나중에 결정을 바꿀 때 도움이 돼요."
  ]
 },
 action: {
  text: [
   "예: 비교 결과를 정리해 다음 회의에 보고",
   "해야 할 일을 회의에서 말한 그대로 적어요."
  ],
  source_agenda_id: [
   null,
   "몰라도 괜찮아요. 고르면 그 회의 화면에 함께 보여요."
  ],
  owner_person_id: [
   null,
   "누가 할지. 이름은 설정 → 담당자 목록에서 넣어요."
  ],
  due: [
   null,
   "언제까지. 비우면 대시보드 '담당이나 기한 미정'에 남아요."
  ],
  report_required: [
   null,
   "일을 끝낸 뒤 회의에 결과를 다시 알려야 하면 체크. 그러면 '회신 완료'까지 눌러야 끝나요."
  ]
 },
 task: {
  title: [
   "예: FE 모델 자동 생성",
   "우리 실이 계속 관리해 나갈 기술. 한 기술이 여러 앱에 쓰일 수 있어요."
  ],
  status: [
   null,
   "연구 → 시범 적용(일부 설계부에서 써 봄) → 현업 적용(설계부가 늘 씀) → 유지·고도화. 멈추면 중단."
  ],
  capability: [
   "예: STEP 곡면에서 해석용 판 요소를 바로 만드는 변환",
   "다른 조직이 쉽게 따라 하지 못하는, 우리 실이 가진 것."
  ],
  area_ids: [
   null,
   "이 기술이 들어간 앱과 과제. 연구실 전략의 업무영역과 같아요."
  ],
  successor_person_id: [
   null,
   "담당이 바뀌어도 기술이 이어지게, 함께 아는 사람."
  ],
  next_milestone: [
   "예: 블록 3개 비교 결과",
   "다음에 이룰 고도화 하나."
  ],
  milestone_due: [
   null,
   "그 목표의 예정일. 대시보드 4주 마감에 떠요."
  ],
  blocker: [
   "예: 시험 도면 수급 지연",
   "막혀 있는 것. 대시보드에 빨간 점으로 보여요."
  ],
  request: [
   "예: 도면 담당 1명 지원",
   "위에 요청할 지원."
  ]
 },
 area: {
  name: [
   "예: Model Builder, 권상, LogBook 자료관리",
   "앱이나 과제 하나 정도의 크기. WorkLog 의 세부 항목 하나와 비슷하게 잡으면 돼요."
  ],
  category: [
   null,
   "해석 앱: 설계부가 쓰는 해석 도구. 자료·플랫폼: 자료관리와 배포처럼 앱을 받치는 것. 선행 연구: 아직 현업에 안 나간 개발."
  ],
  current_role: [
   "예: STEP→BDF 자동 생성 개발",
   "지금 우리 실이 이 일에서 맡은 것."
  ],
  stages: [
   null,
   "꼭 안 적어도 돼요. 적으면 지도가 단계 × 조직 격자가 돼요. 예: 형상 변환 → 구조 이상화 → 검증 → 적용"
  ]
 },
 relation: {
  org_id: [
   null,
   "목록에 없으면 맨 아래 '+ 새 조직 만들기'를 골라 이름만 적어요. 소속과 메모는 나중에 조직별 탭에서 고쳐요."
  ],
  stage_id: [
   null,
   "보통은 '업무 전체'로 둬요. 단계마다 관계가 다를 때만 단계를 골라요. '+ 새 단계 만들기'는 이 업무영역 단계 맨 끝에 더해요."
  ],
  type: [
   null,
   "경쟁: 같은 일을 둘 다 함 · 협력: 같이 함 · 수요: 상대가 우리 결과를 씀 · 역할 조율: 누가 할지 정하는 중 · 미확인: 아직 모름"
  ],
  their_work: [
   "예: CAD → XML 변환 개발",
   "그 단계에서 상대 조직이 하는 일."
  ],
  basis: [
   null,
   "확인된 사실: 자료나 회의로 확인. 담당자 판단: 내 생각. 합의한 방향: 회의에서 정함"
  ]
 },
 issue: {
  title: [
   "예: 해치커버 모델 Nastran FATAL",
   "무슨 문제인지 한 줄. 목록에 이 줄이 보여요."
  ],
  org_id: [
   null,
   "문제를 가져온 조직. 목록에 없으면 '+ 새 조직 만들기'. 연구실 전략의 조직 목록과 같아요."
  ],
  requester: [
   "예: 김가람 책임",
   null
  ],
  target: [
   "예: S1203 호선 해치커버",
   "호선, 블록, 모델처럼 무엇에서 생긴 문제인지."
  ],
  symptom: [
   "예: 해석 시작하자마자 FATAL 4296, 요소 12개",
   "받은 그대로의 증상이나 요청."
  ],
  due: [
   null,
   "요청자에게 답하기로 한 날. 비워도 돼요."
  ],
  cause: [
   "예: 뒤틀린 CQUAD4 요소",
   "알아낸 원인. 같은 문제가 다시 오면 여기부터 봐요."
  ],
  resolution: [
   "예: 메시 정리 옵션을 켜고 모델 다시 생성",
   "어떻게 풀었는지. 다음에 그대로 따라 할 수 있게."
  ],
  follow_on: [
   null,
   "해결한 뒤에도 다시 확인할 날. 그날이 다가오면 대시보드 '다시 볼 것'에 떠요."
  ],
  follow_note: [
   "예: 다음 호선 같은 블록에서 재발하는지",
   null
  ],
  task_ids: [
   null,
   "이 문제와 이어진 우리 기술. 기술 화면에 문제가 쌓여 되풀이되는 곳이 보여요."
  ],
  parent_id: [
   null,
   "앞선 문제에서 이어지거나 갈라져 나온 문제면 골라요. 두 문제 화면에 서로 이어져 보여요."
  ]
 },
 tactic: {
  text: [
   "예: 같은 블록으로 두 조직 결과 비교",
   "목표로 가기 위해 실제로 할 일."
  ]
 },
 org: {
  name: [
   "예: ○○설계부",
   "같이 일하거나 겹치는 조직."
  ]
 },
 person: {
  name: [
   "예: 김가람",
   null
  ],
  org: [
   "예: 해석기술파트",
   null
  ]
 }
};

export // 고칠 수 있는 고르기 목록(설정 › 고르기 목록). 지금 값이 목록에서 빠졌어도 그 기록에는 보이게 붙인다.
const NEW_CHOICE = { label: '+ 새 항목 만들기', ph: '새 항목 이름' };
const choiceOpts = (db, key, cur) => opt([...new Set([...choices(db, key), cur].filter((x) => x && x !== NEW_VALUE))]);
/** 이 종류의 기록에서 고르기 목록을 쓰는 칸들(저장할 때 '+ 새 항목'을 목록에 더한다). */
export const choiceFieldsOf = (kind) => (SPECS[kind] || []).filter((f) => f.choice);

const SPECS = {
  person: [
    { name: 'name', label: '이름', type: 'text', required: true },
    { name: 'org', label: '소속', type: 'text' },
    { name: 'note', label: '메모', type: 'textarea', more: true },
  ],
  series: [
    { name: 'name', label: '회의체 이름', type: 'text', required: true, hint: "예: '본부 주관 회의', '주간 운영회의'" },
    { name: 'host', label: '주관', type: 'text', more: true },
    { name: 'cadence', label: '주기', type: 'text', hint: '예: 월 1회, 매주 월요일' },
    { name: 'scope', label: '다루는 범위', type: 'textarea', more: true },
    { name: 'watch', label: '홈에 띄우기', type: 'check', default: true },
    { name: 'lead', label: '주 보고 회의(홈 맨 위). 한 회의체만', type: 'check' },
  ],
  meeting: [
    { name: 'series_id', label: '회의체', type: 'select', required: true, options: (db) => db.series.map((s) => ({ value: s.id, label: s.name })) },
    { name: 'title', label: '제목', type: 'text', hint: '비우면 회의체 이름으로 보입니다', more: true },
    { name: 'starts_at', label: '일시', type: 'datetime', required: true, lockedWhenSaved: true, hint: '저장한 뒤에는 일정 변경으로 옮깁니다(이력이 남습니다)' },
    { name: 'place', label: '장소', type: 'text', more: true },
    { name: 'status', label: '상태', type: 'select', options: () => opt(MEETING_STATUSES), default: '예정', more: true },
    { name: 'topic', label: '보고 주제', type: 'text' },
    { name: 'prep_person_id', label: '준비 담당', type: 'select', options: people },
    { name: 'material_due', label: '자료 제출일', type: 'date' },
    { name: 'summary', label: '회의 요약', type: 'textarea', more: true },
  ],
  agenda: [
    { name: 'title', label: '안건', type: 'text', required: true },
    { name: 'presenter_person_id', label: '보고 담당', type: 'select', options: people },
    { name: 'needs_decision', label: '결정이 필요한 안건', type: 'check' },
    { name: 'note', label: '지난 보고 이후 변화', type: 'textarea', more: true },
    { ...areaField, more: true },
    { name: 'task_ids', label: '관련 기술', type: 'multi', options: (db) => db.tasks.map((t) => ({ value: t.id, label: t.title })) },
    { name: 'carried_action_ids', label: '이 안건에서 답할 약속(열린 조치)', type: 'multi',
      options: (db, v) => db.actions.filter((x) => !isClosed(x) || (v.carried_action_ids || []).includes(x.id)).map((x) => ({ value: x.id, label: x.text })) },
  ],
  decision: [
    { name: 'text', label: '결정', type: 'textarea', required: true },
    { name: 'reason', label: '이유', type: 'textarea' },
    { name: 'decided_on', label: '결정일', type: 'date', default: () => todayKst(), more: true },
    { name: 'change_reason', label: '앞선 결정을 바꾼 이유', type: 'text', when: (v) => !!v.supersedes_id },
    { ...areaField, more: true },
  ],
  action: [
    { name: 'text', label: '조치(원문)', type: 'textarea', required: true },
    { name: 'source_agenda_id', label: '어느 회의에서 나왔나요', type: 'select',
      options: (db) => [{ value: '', label: '없음' }, ...db.agendas.map((a) => ({ a, m: db.byId.get(a.meeting_id) }))
        .sort((p, q) => -byStart(p.m || {}, q.m || {})).map(({ a }) => ({ value: a.id, label: agendaLabel(db, a) }))] },
    { name: 'owner_person_id', label: '담당', type: 'select', options: people },
    { name: 'due', label: '기한', type: 'date' },
    { name: 'work_status', label: '조치 상태', type: 'select', options: () => opt(WORK_STATUSES), default: '미착수', savedOnly: true },
    { name: 'report_required', label: '회의에 별도로 회신해야 함', type: 'check' },
    { name: 'report_status', label: '회신', type: 'select', options: () => opt(REPORT_STATUSES), default: '회신 전', when: (v) => !!v.report_required },
    { name: 'evidence', label: '근거와 결과', type: 'textarea', more: true },
  ],
  task: [
    { name: 'title', label: '기술', type: 'text', required: true, hint: '앱 이름보다 역량 이름으로. 예: FE 모델 자동 생성, 권상 해석 판정' },
    { name: 'status', label: '성숙도', type: 'select', options: () => opt(TASK_STATUSES), default: TASK_STAGES[0] },
    { name: 'purpose', label: '무엇을 하는 기술인가', type: 'textarea' },
    { name: 'capability', label: '핵심 역량(우리만 가진 것)', type: 'textarea' },
    { name: 'area_ids', label: '적용한 앱과 과제(업무영역)', type: 'multi', options: (db) => db.areas.map((a) => ({ value: a.id, label: a.name })) },
    { name: 'owner_person_id', label: '담당', type: 'select', options: people },
    { name: 'successor_person_id', label: '이어받을 사람', type: 'select', options: people, more: true },
    { name: 'next_milestone', label: '다음 고도화 목표', type: 'text' },
    { name: 'milestone_due', label: '목표 기한', type: 'date' },
    { name: 'change_note', label: '지난 보고 이후 변화', type: 'textarea', more: true },
    { name: 'blocker', label: '걸림돌', type: 'textarea', more: true },
    { name: 'request', label: '요청사항(지원 요청)', type: 'textarea', more: true },
  ],
  area: [
    { name: 'name', label: '업무영역', type: 'text', required: true, hint: '앱이나 과제 하나 크기. 예: Model Builder, 권상, LogBook 자료관리' },
    { name: 'category', label: '묶음', type: 'select', choice: 'category', create: NEW_CHOICE, options: (db, v) => choiceOpts(db, 'category', v.category), default: AREA_CATEGORIES[0] },
    { name: 'current_role', label: '지금 우리 실의 역할', type: 'textarea' },
    { name: 'target_position', label: '목표 위치', type: 'select', choice: 'target', create: NEW_CHOICE, options: (db, v) => [...none(), ...choiceOpts(db, 'target', v.target_position)] },
    { name: 'next_decision', label: '다음에 결정할 질문', type: 'textarea', more: true },
    { name: 'stages', label: '업무 단계(쓰고 싶을 때만)', type: 'stages', more: true, hint: '단계를 적으면 지도가 단계 × 조직 격자로 바뀝니다. 같은 조직이 앞 단계에선 경쟁, 뒤 단계에선 수요처럼 단계마다 관계가 다를 때만 쓰세요' },
    { name: 'target_structure', label: '대상 구조물', type: 'text', more: true },
    { name: 'design_depts', label: '같이 일하는 설계부', type: 'text', hint: '여러 곳이면 쉼표로', more: true },
    { name: 'handoff', label: '인수인계 지점', type: 'text', more: true },
    { name: 'final_judge', label: '최종 판정 주체', type: 'text', more: true },
    { name: 'target_reason', label: '목표 위치를 정한 이유', type: 'textarea', more: true },
    { name: 'success_criteria', label: '목표 달성 판단 기준', type: 'textarea', more: true },
    { name: 'secured_evidence', label: '실제 확보한 역할과 성과(근거)', type: 'textarea', hint: '비워 두면 비교표에 미확보로 보입니다', more: true },
  ],
  org: [
    { name: 'name', label: '조직 이름', type: 'text', required: true, hint: '이름을 바꾸면 예전 이름이 이력으로 남고 관계는 그대로 이어집니다' },
    { name: 'parent', label: '소속', type: 'text' },
    { name: 'note', label: '메모', type: 'textarea', more: true },
  ],
  relation: [
    { name: 'org_id', label: '관련 조직', type: 'select', required: true, create: { label: '+ 새 조직 만들기', ph: '새 조직 이름 (예: ○○설계부)' },
      options: (db) => [...db.orgs].sort((a, b) => orgLabel(a).localeCompare(orgLabel(b), 'ko')).map((o) => ({ value: o.id, label: orgLabel(o) })) },
    { name: 'stage_id', label: '업무 단계', type: 'select', create: { label: '+ 새 단계 만들기', ph: '새 단계 이름 (예: 결과 검증)' },
      options: (db, v) => [{ value: '', label: '업무 전체(단계 구분 없이)' }, ...(db.byId.get(v.area_id)?.stages || []).map((s) => ({ value: s.id, label: s.name }))] },
    { name: 'type', label: '관계', type: 'select', choice: 'relation', create: NEW_CHOICE, options: (db, v) => choiceOpts(db, 'relation', v.type), default: '미확인' },
    { name: 'their_work', label: '이 단계에서 상대가 하는 일', type: 'textarea' },
    { name: 'outputs', label: '양측 산출물과 쓰는 설계부', type: 'textarea', more: true },
    { name: 'status', label: '개발과 적용 현황', type: 'text', more: true },
    { name: 'our_strength', label: '우리 실 강점', type: 'textarea', more: true },
    { name: 'our_limit', label: '우리 실 제약', type: 'textarea', more: true },
    { name: 'their_strength', label: '상대 강점', type: 'textarea', more: true },
    { name: 'their_limit', label: '상대 제약', type: 'textarea', more: true },
    { name: 'basis', label: '근거 구분', type: 'select', choice: 'basis', create: NEW_CHOICE, options: (db, v) => [...none('고르세요'), ...choiceOpts(db, 'basis', v.basis)] },
    { name: 'source', label: '출처(자료, 회의, 면담)', type: 'text', more: true },
    { name: 'checked_on', label: '확인일', type: 'date', default: () => todayKst(), more: true },
  ],
  issue: [
    { name: 'title', label: '문제', type: 'text', required: true },
    { name: 'org_id', label: '요청한 곳', type: 'select', create: { label: '+ 새 조직 만들기', ph: '새 조직 이름 (예: ○○설계부)' },
      options: (db) => [{ value: '', label: '없음(내부에서 찾음)' }, ...[...db.orgs].sort((a, b) => orgLabel(a).localeCompare(orgLabel(b), 'ko')).map((o) => ({ value: o.id, label: orgLabel(o) }))] },
    { name: 'requester', label: '요청한 사람', type: 'text' },
    { name: 'target', label: '호선과 대상', type: 'text' },
    { name: 'symptom', label: '증상과 요청 내용', type: 'textarea' },
    { name: 'owner_person_id', label: '담당', type: 'select', options: people },
    { name: 'due', label: '답할 기한', type: 'date' },
    { name: 'status', label: '상태', type: 'select', options: () => opt(ISSUE_STATUSES), default: '접수', savedOnly: true },
    { name: 'cause', label: '원인', type: 'textarea', more: true },
    { name: 'resolution', label: '해결 방법', type: 'textarea', more: true },
    { name: 'follow_on', label: '다시 볼 날', type: 'date', more: true },
    { name: 'follow_note', label: '다시 볼 것', type: 'text', more: true },
    { name: 'task_ids', label: '관련 기술', type: 'multi', options: (db) => db.tasks.map((t) => ({ value: t.id, label: t.title })), more: true },
    { name: 'parent_id', label: '앞선 문제(이어진 경우)', type: 'select', more: true,
      options: (db, v) => [{ value: '', label: '없음' }, ...db.issues.filter((x) => x.id !== v.id)
        .sort((a, b) => ((b.received_on || '') < (a.received_on || '') ? -1 : 1)).map((x) => ({ value: x.id, label: (x.received_on ? fmtD(x.received_on) + ' ' : '') + x.title }))] },
    { name: 'received_on', label: '접수일', type: 'date', default: () => todayKst(), more: true },
    { ...areaField, more: true },
  ],
  tactic: [
    { name: 'text', label: '전술(실행 경로)', type: 'textarea', required: true, hint: '예: 같은 블록으로 두 조직 산출물 비교' },
    { name: 'owner_person_id', label: '담당', type: 'select', options: people },
    { name: 'due', label: '기한', type: 'date' },
    { name: 'status', label: '상태', type: 'select', options: () => opt(TACTIC_STATUSES), default: '계획' },
    { name: 'task_ids', label: '연결 기술', type: 'multi', options: (db) => db.tasks.map((t) => ({ value: t.id, label: t.title })), more: true },
    { name: 'result', label: '결과', type: 'textarea', more: true },
  ],
};

// SPECS 에 HELP 를 붙인다(칸 정의와 설명을 따로 두어 읽기 쉽게).
for (const [kind, fields] of Object.entries(SPECS)) {
  for (const f of fields) {
    const h = HELP[kind]?.[f.name];
    if (h) { if (h[0] && !f.ph) f.ph = h[0]; if (h[1] && !f.help) f.help = h[1]; }
  }
}

/** 새 기록의 기본값. extra 는 미리 정한 칸(예: 안건의 meeting_id). */
export function blank(kind, extra = {}) {
  const v = { kind, area_ids: [], history: [] };
  for (const f of SPECS[kind] || []) {
    if (f.default !== undefined) v[f.name] = typeof f.default === 'function' ? f.default() : f.default;
    else if (f.type === 'multi') v[f.name] = [];
    else if (f.type === 'check') v[f.name] = false;
    else v[f.name] = null;
  }
  if (kind === 'meeting') v.reschedules = [];
  if (kind === 'area') v.stages = [];
  if (kind === 'org') v.former_names = [];
  if (kind === 'issue') v.log = [];
  return { ...v, ...extra };
}

/** 저장 전에 칸을 맞춘다: 빈 글자 → null, 회신이 필요 없으면 '해당 없음'. */
export function normalize(value) {
  const v = { ...value };
  for (const [k, x] of Object.entries(v)) if (typeof x === 'string' && !x.trim()) v[k] = null;
  if (v.kind === 'action') {
    if (!v.report_required) v.report_status = '해당 없음';
    else if (!REPORT_STATUSES.includes(v.report_status)) v.report_status = '회신 전';
  }
  if (v.kind === 'agenda' && v.order != null) v.order = Number(v.order) || 0;
  if (v.kind === 'area') v.stages = (value.stages || []).filter((s) => (s.name || '').trim()).map((s) => ({ ...s, name: s.name.trim(), our_role: (s.our_role || '').trim() || null }));
  return v;
}

/** 칸 이름 옆 ? 단추: 누르면 그 칸 설명 풍선이 열린다. */
export function HelpTip({ id, text }) {
  const [open, setOpen] = useState(false);
  if (!text) return null;
  return (
    <span className="helptip">
      <button type="button" className="helpq" aria-expanded={open} aria-controls={id + '-help'} aria-label="이 칸 설명" onClick={() => setOpen((o) => !o)}>?</button>
      {open && <span className="helpbubble" id={id + '-help'} role="note">{text}</span>}
    </span>
  );
}

/** 고르기 칸의 '+ 새로 만들기'. 고르면 이름 칸이 열리고, 저장할 때 그 기록을 먼저 만든다(OpsWorkspace). */
export const NEW_VALUE = '__new';
export const newNameKey = (name) => '_new_' + name;

function Input({ f, value, set, setAll, db, all, autoFocus }) {
  const id = 'f-' + f.name;
  const common = { id, autoFocus, 'aria-required': f.required || undefined, placeholder: f.ph || undefined };
  if (f.type === 'stages') {
    const list = value || [];
    const setAt = (i, patch) => set(list.map((s, k) => (k === i ? { ...s, ...patch } : s)));
    const move = (i, d) => { const next = [...list]; const [x] = next.splice(i, 1); next.splice(i + d, 0, x); set(next); };
    return (
      <>
        <div className="labelrow"><label>{f.label}</label><HelpTip id={id} text={f.help} /></div>
        <div className="stages" id={id}>
          {list.map((s, i) => (
            <div className="stagerow" key={s.id}>
              <span className="m">{i + 1}</span>
              <input type="text" aria-label={(i + 1) + '번 단계 이름'} placeholder="단계 이름" value={s.name || ''} onChange={(e) => setAt(i, { name: e.target.value })} />
              <input type="text" aria-label={(i + 1) + '번 단계에서 우리 실이 하는 일'} placeholder="우리 실이 하는 일" value={s.our_role || ''} onChange={(e) => setAt(i, { our_role: e.target.value })} />
              <button type="button" className="btn sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="위로">↑</button>
              <button type="button" className="btn sm" disabled={i === list.length - 1} onClick={() => move(i, 1)} aria-label="아래로">↓</button>
              <button type="button" className="btn sm danger" onClick={() => set(list.filter((_, k) => k !== i))} aria-label="빼기">빼기</button>
            </div>
          ))}
          <button type="button" className="textbtn" onClick={() => set([...list, { id: newId(), name: '', our_role: '' }])}>+ 단계 더하기</button>
        </div>
        {f.hint && <p className="hint">{f.hint}</p>}
      </>
    );
  }
  if (f.type === 'check') {
    return <div className="checkrow"><label className="check"><input type="checkbox" id={id} autoFocus={autoFocus} checked={!!value} onChange={(e) => set(e.target.checked)} /> {f.label}</label><HelpTip id={id} text={f.help} /></div>;
  }
  let control;
  if (f.type === 'textarea') control = <textarea {...common} rows={3} value={value || ''} onChange={(e) => set(e.target.value)} />;
  else if (f.type === 'select') {
    const options = f.options(db, all);
    control = (
      <select {...common} value={value || ''} onChange={(e) => set(e.target.value || null)}>
        {!options.some((o) => o.value === '') && <option value="">고르세요</option>}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        {f.create && <option value={NEW_VALUE}>{f.create.label}</option>}
      </select>
    );
    if (f.create && value === NEW_VALUE) {
      control = (
        <div className="createrow">{control}
          <input type="text" id={id + '-new'} aria-label={f.create.ph} placeholder={f.create.ph} autoFocus
            value={all[newNameKey(f.name)] || ''} onChange={(e) => setAll({ [newNameKey(f.name)]: e.target.value })} />
          <p className="hint">저장하면 이 이름으로 함께 만들어집니다.</p>
        </div>
      );
    }
  } else if (f.type === 'multi') {
    const options = f.options(db, all);
    const chosen = new Set(value || []);
    control = options.length ? (
      <div className="multi" id={id} role="group" aria-label={f.label}>
        {options.map((o) => (
          <label key={o.value} className="check"><input type="checkbox" checked={chosen.has(o.value)}
            onChange={(e) => { const next = new Set(chosen); if (e.target.checked) next.add(o.value); else next.delete(o.value); set([...next]); }} /> {o.label}</label>
        ))}
      </div>
    ) : <p className="m">고를 항목이 없습니다.</p>;
  } else {
    const type = f.type === 'datetime' ? 'datetime-local' : f.type === 'date' ? 'date' : f.type === 'number' ? 'number' : 'text';
    control = <input {...common} type={type} value={value ?? ''} onChange={(e) => set(e.target.value)} />;
  }
  return (
    <>
      <div className="labelrow"><label htmlFor={id}>{f.label}{f.required && <span className="req"> (필수)</span>}</label><HelpTip id={id} text={f.help} /></div>
      {control}
      {f.hint && <p className="hint">{f.hint}</p>}
    </>
  );
}

/** 고치기 창. initial 에 id 가 있으면 고치기, 없으면 새로 만들기. */
export function RecordForm({ initial, db, focus, onSave, onCancel, onDelete, title, notice }) {
  const [v, setV] = useState(initial);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const box = useRef(null);
  const saved = !!db.byId.get(initial.id);
  const fields = useMemo(() => (SPECS[initial.kind] || []).filter((f) => (!f.when || f.when(v)) && (!f.savedOnly || saved)), [initial.kind, v, saved]);
  const filled = (f) => { const x = initial[f.name]; return Array.isArray(x) ? x.length > 0 : x != null && x !== '' && x !== false; };
  // 덜 쓰는 칸은 접어 둔다. 고칠 칸으로 불렀거나 이미 적힌 값이 있으면 펼친다.
  // 새 기록은 기본값(오늘 날짜 등)이 들어 있어도 접어 둔다.
  const [showMore, setShowMore] = useState(() => (SPECS[initial.kind] || []).some((f) => f.more && (f.name === focus || (saved && filled(f)))));
  const main = fields.filter((f) => !f.more);
  const extra = fields.filter((f) => f.more);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onCancel(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onCancel]);

  const submit = async (e) => {
    e.preventDefault();
    if (e.nativeEvent?.isComposing) return;
    const missing = fields.find((f) => f.required && (v[f.name] == null || String(v[f.name]).trim() === ''));
    if (missing) { setErr("'" + missing.label + "' 칸을 채우세요."); box.current?.querySelector('#f-' + missing.name)?.focus(); return; }
    const noName = fields.find((f) => f.create && v[f.name] === NEW_VALUE && !(v[newNameKey(f.name)] || '').trim());
    if (noName) { setErr("새로 만들 '" + noName.label + "' 이름을 적으세요."); box.current?.querySelector('#f-' + noName.name + '-new')?.focus(); return; }
    setBusy(true);
    setErr('');
    try { await onSave(normalize(v)); } catch (ex) { setErr(ex?.message || '저장하지 못했습니다.'); setBusy(false); }
  };

  return (
    <div className="modalwrap" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onCancel(); }}>
      <form className="modal" role="dialog" aria-modal="true" aria-labelledby="formtitle" ref={box} onSubmit={submit} noValidate>
        <div className="dh"><h2 id="formtitle">{title || (KIND_LABEL[initial.kind] + (saved ? ' 고치기' : ' 추가'))}</h2>
          <button type="button" className="btn sm ghostnavy" onClick={onCancel}>닫기</button></div>
        <div className="formbody">
          {notice && <p className="notice" role="alert">{notice}</p>}
          {(showMore ? [...main, ...extra] : main).map((f) => (
            <div className={'frow' + (f.more ? ' extra' : '')} key={f.name}>
              {f.lockedWhenSaved && saved
                ? <><label>{f.label}</label><p className="fixedval">{fmtD(v[f.name])} <span className="m">{f.hint}</span></p></>
                : <Input f={f} value={v[f.name]} all={v} db={db} autoFocus={focus ? focus === f.name : f === fields[0]}
                    set={(x) => setV((p) => ({ ...p, [f.name]: x }))} setAll={(patch) => setV((p) => ({ ...p, ...patch }))} />}
            </div>
          ))}
          {extra.length > 0 && !showMore && (
            <button type="button" className="textbtn more" onClick={() => setShowMore(true)}>+ 더 적기 ({extra.map((f) => f.label.replace(/\(.*\)/, '')).slice(0, 3).join(', ')}{extra.length > 3 ? ' 등 ' + extra.length + '칸' : ''})</button>
          )}
        </div>
        <div className="formfoot">
          <div className="err" role="alert">{err}</div>
          {saved && onDelete && <button type="button" className="btn danger" onClick={onDelete} disabled={busy}>지우기</button>}
          <button type="button" className="btn" onClick={onCancel}>취소</button>
          <button type="submit" className="btn primary" disabled={busy}>{busy ? '저장하는 중…' : '저장'}</button>
        </div>
      </form>
    </div>
  );
}