// 여러 화면이 같이 쓰는 표시 조각(시안의 who, due, dot, actionRow 에 해당).
import {
  daysFrom, isClosed, isUnanswered, isWorkDone, replyPlan, taskStage,
} from './opsFilters.js';
import { fmtD, rel } from './format';

/** 빈 값: 회색 밑줄 단추. 누르면 그 칸만 고치는 창이 열린다. */
export function Missing({ label, hint, onClick }) {
  return <button type="button" className="missing" title={hint} onClick={(e) => { e.stopPropagation(); onClick?.(); }}>{label}</button>;
}

export function Dot({ cls = '', color, children }) {
  return <span className={'dot ' + cls} style={color ? { '--c': color } : undefined}>{children}</span>;
}

// 성숙도: 연구(빈 점) → 시범 적용 → 현업 적용 → 유지·고도화(초록). 중단은 회색.
const TASK = { 연구: ['hollow', '#004080'], '시범 적용': ['', '#2563eb'], '현업 적용': ['', '#004080'], '유지·고도화': ['', '#008233'], 중단: ['', '#64748b'] };
const WORK = { 미착수: ['hollow', '#64748b'], 진행: ['', '#004080'], '조치 완료': ['done', ''] };
export const TaskDot = ({ status }) => { const s = taskStage({ status }); const [c, col] = TASK[s]; return <Dot cls={c} color={col}>{s}</Dot>; };
export const WorkDot = ({ x }) => { const [c, col] = WORK[x.work_status] || ['hollow', '#64748b']; return <Dot cls={c} color={col}>{x.work_status || '미착수'}</Dot>; };
export const ReplyDot = ({ x }) => (x.report_status === '회신 완료' ? <Dot cls="done">회신 완료</Dot> : <Dot cls="hollow wait">회신 전</Dot>);

export function ActState({ x }) {
  if (isClosed(x)) return <Dot cls="done">종결</Dot>;
  return <><WorkDot x={x} />{x.report_required && <><span className="sep"> · </span><ReplyDot x={x} /></>}</>;
}

export function Who({ db, id, onMissing }) {
  const p = id && db.byId.get(id);
  return p ? <>{p.name}</> : <Missing label="담당 미정" hint="눌러서 담당 지정" onClick={onMissing} />;
}

export function Due({ s, done, today, onMissing }) {
  if (!s) return <Missing label="기한 미정" hint="눌러서 기한 입력" onClick={onMissing} />;
  if (done) return <>{fmtD(s)}</>;
  const n = daysFrom(s, today);
  const cls = n < 0 ? 'pill bad' : n <= 2 ? 'pill soon' : 'rel';
  return <>{fmtD(s)} <span className={cls}>{rel(s, today)}</span></>;
}

export function meetingName(db, m) {
  if (!m) return '';
  return m.title || db.byId.get(m.series_id)?.name || '회의';
}

/** '12/3(수) 본부 주관 회의' — 조치가 나온 회의 */
export function sourceText(db, x) {
  const a = db.byId.get(x.source_agenda_id);
  const m = a && db.byId.get(a.meeting_id);
  if (!m) return '출처 없음';
  return fmtD(m.starts_at?.slice(0, 10)) + ' ' + (db.byId.get(m.series_id)?.name || '');
}

export function PlanText({ db, x }) {
  const m = replyPlan(db, x);
  return m ? <>{fmtD(m.starts_at.slice(0, 10))} 회의에서 회신</> : <span className="flagtxt">회신할 회의 미정</span>;
}

/** 후속조치 한 줄. meeting = 회의 준비 화면에서 이 회의의 어느 안건에서 다루는지, own = 이 회의에서 나온 조치 목록 */
export function ActionRow({ db, x, today, meeting, own, open, edit }) {
  let sub = sourceText(db, x);
  let subNode = null;
  if (own) {
    sub = '';
    if (isUnanswered(x)) subNode = <PlanText db={db} x={x} />;
  } else if (meeting) {
    const ags = db.agendas.filter((a) => a.meeting_id === meeting.id).sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    const i = ags.findIndex((a) => (a.carried_action_ids || []).includes(x.id));
    const other = replyPlan(db, x);
    subNode = <>{sub} · {i >= 0 ? '안건 ' + (i + 1) + '에서 다룸'
      : other && other.id !== meeting.id ? fmtD(other.starts_at.slice(0, 10)) + ' ' + (db.byId.get(other.series_id)?.name || '') + '에서 회신'
        : isUnanswered(x) ? <span className="flagtxt">다룰 안건 없음</span> : '안건에 연결 안 함'}</>;
  } else if (isUnanswered(x)) {
    subNode = <>{sub} · <PlanText db={db} x={x} /></>;
  } else subNode = sub;
  return (
    <li className="row" onClick={() => open(x.id)}>
      <div className="main"><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); open(x.id); }}>{x.text}</button>
        {subNode && <div className="m">{subNode}</div>}</div>
      <div className="own"><Who db={db} id={x.owner_person_id} onMissing={() => edit(x, 'owner_person_id')} /></div>
      <div className="when"><Due s={x.due} done={isWorkDone(x)} today={today} onMissing={() => edit(x, 'due')} /></div>
      <div className="st"><ActState x={x} /></div>
    </li>
  );
}

export function Sec({ title, count, tool, children }) {
  return (
    <section className="sec">
      <div className="shrow"><h3 className="sh">{title}{count != null && count !== '' && <small>{count}</small>}</h3>{tool}</div>
      {children}
    </section>
  );
}