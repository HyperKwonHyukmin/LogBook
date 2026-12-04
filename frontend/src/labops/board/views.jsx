// 화면 본체: 대시보드, 회의와 보고(회의 할 일 포함), 기술(과제), 담당자 목록. 현업(실무 문제)은 IssueView.jsx. 배치는 docs/plans/ops-prototype 시안을 따른다.
import {
  ACTION_KINDS, DAY_CHOICES, activeTasks, agendasOf, byDue, byStart, currentDecisions, daysFrom, filterActions,
  homeMeetings, isClosed, isOverdue, materialsOf, pastMeetings, filterIssues, issueCounts, isActiveTask,
} from './opsFilters.js';
import { addDays } from './opsFilters.js';
import { fmtD, fmtSize, rel } from './format';
import { ActionRow, Dot, Due, Missing, Sec, TaskDot, Who, WorkDot, meetingName, sourceText } from './parts';
import { IssueRow } from './IssueView';
import { useFileDrop, usePasteFile } from '../useFileDrop.js';
import AgendaFiles from './AgendaFiles';

const EMPTY = {
  open: '열린 할 일이 없습니다.',
  overdue: '기한이 지난 할 일이 없습니다.',
  closed: '끝낸 할 일이 없습니다.',
};

export function RangeSelect({ ctx, label = '기준' }) {
  return (
    <label className="lbfield">{label}
      <select value={ctx.range} onChange={(e) => ctx.setRange(Number(e.target.value))}>
        {DAY_CHOICES.map((d) => <option key={d} value={d}>{d}일</option>)}
      </select>
    </label>
  );
}

function Tab({ on, onClick, label, count, extra }) {
  return (
    <button type="button" role="tab" aria-selected={on} onClick={onClick}>
      {label}<b>{count}</b>{extra}
    </button>
  );
}

// ── 운영 홈 ──────────────────────────────────────────────────────────────

export function HomeBand({ ctx }) {
  const { db, today } = ctx;
  const { main: nx, others } = homeMeetings(db);
  if (!nx) {
    return (
      <section className="band" aria-label="주 보고 회의"><div className="wrap">
        <div className="when"><div className="date">예정된 회의가 없습니다</div>
          <div className="ser"><span>회의체를 등록하고 '홈에 띄우기'를 켜면 여기에 다음 회차가 보입니다. 처음이면 </span>
            <button type="button" className="link onnavy" onClick={() => ctx.go('guide')}>사용법</button><span>부터 보세요.</span></div></div>
        <div className="what" />
        <div className="cta"><button type="button" className="btn onnavy" onClick={() => ctx.go('meet')}>회의 등록하러 가기</button></div>
      </div></section>
    );
  }
  const mats = materialsOf(db, nx);
  const fact = (k, v) => <div><dt>{k}</dt><dd>{v}</dd></div>;
  return (
    <section className="band" aria-label="주 보고 회의"><div className="wrap">
      <div className="when">
        <div className="date">{fmtD(nx.starts_at)}<span className="dday">{rel(nx.starts_at, today)}</span></div>
        <div className="ser">{db.byId.get(nx.series_id)?.name}</div>
      </div>
      <div className="what">
        <div className="topic">{nx.topic || <Missing label="보고 주제 미정" hint="눌러서 주제 입력" onClick={() => ctx.edit(nx, 'topic')} />}</div>
        <dl>
          {fact('자료 제출', nx.material_due ? <>{fmtD(nx.material_due)}<span>{rel(nx.material_due, today)}</span></> : <Missing label="미정" hint="눌러서 제출일 입력" onClick={() => ctx.edit(nx, 'material_due')} />)}
          {fact('발표본', mats.submitted ? '제출함' : mats.all.length ? '참고 ' + mats.all.length + '건' : <Missing label="없음" hint="눌러서 발표본 올리기" onClick={() => ctx.upload(nx)} />)}
        </dl>
      </div>
      <div className="cta"><button type="button" className="btn onnavy" onClick={() => ctx.openMeeting(nx.id)}>회의 준비 열기</button></div>
      <div className="others"><h2>다른 회의</h2>
        {others.length ? others.map((m) => (
          <button type="button" key={m.id} className="plain" onClick={() => ctx.openMeeting(m.id)}>
            <span className="d">{fmtD(m.starts_at)}</span><span className="n">{db.byId.get(m.series_id)?.name}</span>
            <span className="r">{rel(m.starts_at, today)}</span>
          </button>
        )) : <span className="r">없음</span>}
      </div>
    </div></section>
  );
}

function TaskRows({ ctx, list }) {
  const { db, today } = ctx;
  return list.map((t) => {
    const off = !isActiveTask(t);
    return (
      <tr key={t.id} className={'click' + (off ? ' off' : '')} onClick={() => ctx.openTask(t.id)}>
        <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openTask(t.id); }}>{t.title}</button>
          <div className="under"><TaskDot status={t.status} /></div></td>
        <td><Who db={db} id={t.owner_person_id} onMissing={() => ctx.edit(t, 'owner_person_id')} /></td>
        <td>{t.next_milestone ? <>{t.next_milestone}<div className="under"><Due s={t.milestone_due} done={off} today={today} onMissing={() => ctx.edit(t, 'milestone_due')} /></div></>
          : off ? <span className="na">-</span> : <Missing label="목표 미정" hint="눌러서 다음 고도화 목표 입력" onClick={() => ctx.edit(t, 'next_milestone')} />}</td>
        <td>{t.blocker ? <span className="flag">{t.blocker}</span> : <span className="na">-</span>}</td>
      </tr>
    );
  });
}

export function HomeView({ ctx }) {
  const { db, today, ui, setUi } = ctx;
  const homeIss = ui.homeIss || 'open';
  const icounts = issueCounts(db, { today });
  const issues = filterIssues(db, { kind: homeIss, today });
  const late = filterActions(db, { kind: 'overdue', today });
  const active = activeTasks(db);
  const recent = pastMeetings(db, { today }).slice(0, 4);

  return (
    <>
      <h1 className="sr">대시보드</h1>
      <div className="home">
        <section className="panel p-hist">
          <div className="ph"><h2>지난 회의와 보고<small>최근 {recent.length}회</small></h2>
            <button type="button" className="textbtn" onClick={() => { setUi({ meetMode: 'history' }); ctx.go('meet'); }}>지난 회의 전체</button></div>
          <div className="tablep"><table>
            <colgroup><col style={{ width: 148 }} /><col style={{ width: '15%' }} /><col /><col style={{ width: '26%' }} /><col style={{ width: 72 }} /><col style={{ width: '22%' }} /></colgroup>
            <thead><tr><th>날짜</th><th>회의체</th><th>보고 주제</th><th>정한 것</th><th className="num">할 일</th><th>발표자료</th></tr></thead>
            <tbody>{recent.length ? recent.map((r) => (
              <tr key={r.meeting.id} className={'click' + (r.meeting.status === '취소' ? ' off' : '')} onClick={() => ctx.openMeeting(r.meeting.id)}>
                <td>{fmtD(r.meeting.starts_at)}<div className="m">{r.meeting.status === '예정' ? <span className="flagtxt">결과 미입력</span> : rel(r.meeting.starts_at, today)}</div></td>
                <td>{r.series?.name || '-'}</td>
                <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openMeeting(r.meeting.id); }}>{r.meeting.topic || meetingName(db, r.meeting)}</button></td>
                <td>{r.decisions.length ? <><div className="dline">{r.decisions[0].text}</div>{r.decisions.length > 1 && <div className="m">외 {r.decisions.length - 1}건</div>}</> : <span className="na">-</span>}</td>
                <td className="num">{r.actions.length ? <>{r.actions.length}{r.openActions > 0 && <div className="m">열림 {r.openActions}</div>}</> : <span className="na">-</span>}</td>
                <td onClick={(e) => e.stopPropagation()}>{r.materials.length ? r.materials.slice(0, 2).map((m) => (
                  <button type="button" key={m.id} className="link filelink" title={m.file_name + ' 받기'} onClick={() => ctx.openFile(m)}>
                    {m.role === '제출본' ? '제출본' : '참고'} · {m.file_name}</button>)) : <span className="na">-</span>}
                  {r.materials.length > 2 && <div className="m">외 {r.materials.length - 2}건</div>}</td>
              </tr>)) : <tr><td colSpan={6} className="empty">지난 회의가 아직 없습니다. 회의가 끝나면 여기에 결정과 발표자료가 모입니다.</td></tr>}</tbody>
          </table></div>
        </section>
        <section className="panel p-act">
          <div className="ph"><h2>현업</h2><div className="tools">
            <button type="button" className="btn sm" onClick={() => ctx.add('issue')}>+ 문제 적기</button>
            <button type="button" className="textbtn" onClick={() => ctx.openIssues(homeIss)}>전체 목록</button></div></div>
          <div className="tabs" role="tablist" aria-label="현업 거르기">
            <Tab on={homeIss === 'open'} onClick={() => setUi({ homeIss: 'open' })} label="열린 문제" count={icounts.open} extra={icounts.overdue ? <i>기한 지남 {icounts.overdue}</i> : null} />
            <Tab on={homeIss === 'follow'} onClick={() => setUi({ homeIss: 'follow' })} label="다시 볼 것" count={icounts.follow} />
          </div>
          <div className="pb">{issues.length
            ? <ul className="rows two">{issues.map((x) => <IssueRow key={x.id} db={db} x={x} today={today} open={ctx.openIssue} follow={homeIss === 'follow'} />)}</ul>
            : <p className="empty">{homeIss === 'open' ? '열린 현업 문제가 없습니다.' : '일주일 안에 다시 볼 문제가 없습니다.'}</p>}</div>
        </section>

        <section className="panel p-dec">
          <div className="ph"><h2>기한 지난 할 일<small>{late.length}건</small></h2>
            <button type="button" className="textbtn" onClick={() => ctx.openActs('open')}>회의 할 일 전체</button></div>
          <div className="pb">
            {late.length ? <ul className="rows">{late.map((x) => <ActionRow key={x.id} db={db} x={x} today={today} open={ctx.openAction} edit={ctx.edit} />)}</ul>
              : <p className="empty">기한이 지난 회의 할 일이 없습니다.</p>}
          </div>
        </section>

        <section className="panel p-task">
          <div className="ph"><h2>주요 기술<small>중단 뺀 {active.length}건</small></h2>
            <button type="button" className="textbtn" onClick={() => ctx.go('task')}>기술 전체</button></div>
          <div className="tablep"><table>
            <colgroup><col style={{ width: '30%' }} /><col style={{ width: '14%' }} /><col style={{ width: '30%' }} /><col /></colgroup>
            <thead><tr><th>기술</th><th>담당</th><th>다음 고도화 목표와 기한</th><th>걸림돌</th></tr></thead>
            <tbody>{active.length ? <TaskRows ctx={ctx} list={active} /> : <tr><td colSpan={4} className="empty">진행 중인 기술이 없습니다.</td></tr>}</tbody>
          </table></div>
        </section>
      </div>
    </>
  );
}

function MeetTabs({ ctx }) {
  const mode = ctx.ui.meetMode || 'by';
  return (
    <div className="tabs pagetabs" role="tablist" aria-label="회의와 보고 보기">
      <button type="button" role="tab" aria-selected={mode === 'by'} onClick={() => ctx.setUi({ meetMode: 'by' })}>회의별</button>
      <button type="button" role="tab" aria-selected={mode === 'history'} onClick={() => ctx.setUi({ meetMode: 'history' })}>지난 회의와 보고</button>
      <button type="button" role="tab" aria-selected={mode === 'todo'} onClick={() => ctx.setUi({ meetMode: 'todo' })}>회의 할 일</button>
    </div>
  );
}

const PERIODS = [['3m', '최근 3개월', 90], ['1y', '최근 1년', 365], ['all', '전체', null]];

/** 지난 회의와 보고: 지난 회차를 최근 것부터 한 표에. 결정·할 일·발표본을 바로 보고 받는다. */
function HistoryView({ ctx }) {
  const { db, today, ui, setUi } = ctx;
  const f = ui.hist || { series: '', period: '1y', q: '' };
  const set = (patch) => setUi({ hist: { ...f, ...patch } });
  const days = PERIODS.find((p) => p[0] === f.period)?.[2];
  const rows = pastMeetings(db, { today, series: f.series || null, since: days ? addDays(today, -days) : null, q: f.q });
  return (
    <>
      <div className="filters">
        <div className="tools">
          <label className="lbfield">회의체
            <select value={f.series} onChange={(e) => set({ series: e.target.value })}>
              <option value="">전체</option>{db.series.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select></label>
          <label className="lbfield">기간
            <select value={f.period} onChange={(e) => set({ period: e.target.value })}>{PERIODS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}</select></label>
          <label className="lbfield">찾기
            <input type="search" className="search" value={f.q} placeholder="주제, 안건, 결정, 자료 이름" onChange={(e) => set({ q: e.target.value })} /></label>
        </div>
        <span className="m">{rows.length}건</span>
      </div>
      <section className="panel tablep"><table>
        <colgroup><col style={{ width: 132 }} /><col style={{ width: '16%' }} /><col /><col style={{ width: '24%' }} /><col style={{ width: 96 }} /><col style={{ width: '20%' }} /></colgroup>
        <thead><tr><th>날짜</th><th>회의체</th><th>보고 주제 · 안건</th><th>정한 것</th><th className="num">할 일</th><th>발표자료</th></tr></thead>
        <tbody>{rows.length ? rows.map((r) => (
          <tr key={r.meeting.id} className={'click' + (r.meeting.status === '취소' ? ' off' : '')} onClick={() => ctx.openMeeting(r.meeting.id)}>
            <td>{fmtD(r.meeting.starts_at)}<div className="m">{r.meeting.status === '예정' ? <span className="flagtxt">결과 미입력</span> : r.meeting.status}</div></td>
            <td>{r.series?.name || '-'}</td>
            <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openMeeting(r.meeting.id); }}>{r.meeting.topic || meetingName(db, r.meeting)}</button>
              {r.agendas.length > 0 && <div className="m">{r.agendas.map((a) => a.title).join(' · ')}</div>}</td>
            <td>{r.decisions.length ? r.decisions.slice(0, 2).map((d) => <div key={d.id} className="dline">{d.text}</div>) : <span className="na">-</span>}
              {r.decisions.length > 2 && <div className="m">외 {r.decisions.length - 2}건</div>}</td>
            <td className="num">{r.actions.length ? <>{r.actions.length}{r.openActions > 0 && <div className="m">열림 {r.openActions}</div>}</> : <span className="na">-</span>}</td>
            <td onClick={(e) => e.stopPropagation()}>
              {r.materials.map((m) => (
                <button type="button" key={m.id} className="link filelink" title={m.file_name + ' 받기'} onClick={() => ctx.openFile(m)}>
                  {m.role === '제출본' ? '제출본' : '참고'} · {m.file_name}</button>))}
              <button type="button" className="textbtn" onClick={() => ctx.upload(r.meeting)}>+ 자료 올리기</button>
            </td>
          </tr>)) : <tr><td colSpan={6} className="empty">조건에 맞는 지난 회의가 없습니다.{f.period !== 'all' && ' 기간을 전체로 바꿔 보세요.'}</td></tr>}</tbody>
      </table></section>
    </>
  );
}

// ── 회의와 보고 ─────────────────────────────────────────────────────────────

export function MeetView({ ctx }) {
  const { db, today, ui, setUi } = ctx;
  const series = [...db.series].sort((a, b) => (b.lead ? 1 : 0) - (a.lead ? 1 : 0) || (a.name || '').localeCompare(b.name || '', 'ko'));
  const linked = ui.meeting && db.byId.get(ui.meeting);
  const curSeries = db.byId.get(ui.series) ? ui.series : linked?.kind === 'meeting' ? linked.series_id : series[0]?.id || null;
  const ms = db.meetings.filter((m) => m.series_id === curSeries).sort((a, b) => -byStart(a, b));
  const cur = ms.find((m) => m.id === ui.meeting) || ms.filter((m) => m.status === '예정').sort(byStart)[0] || ms[0] || null;
  const openCount = (s) => db.actions.filter((x) => {
    if (isClosed(x)) return false;
    const a = db.byId.get(x.source_agenda_id);
    return a && db.byId.get(a.meeting_id)?.series_id === s.id;
  }).length;

  return (
    <>
      <div className="pagehead"><h1>회의와 보고</h1></div>
      <p className="pagesub">회의체 = 정기 회의(예: 주간 회의), 회차 = 그 회의의 날짜별 한 번. 회차마다 안건 → 정한 것(결정) → 할 일을 적습니다. 실무 문제는 위쪽 현업 탭에 따로 적습니다.</p>
      <MeetTabs ctx={ctx} />
      {ui.meetMode === 'todo' ? <ActView ctx={ctx} /> : ui.meetMode === 'history' ? <HistoryView ctx={ctx} /> : <div className="split">
        <aside className="panel rail" aria-label="회의체와 회차">
          <div className="rh"><h2>회의체</h2><button type="button" className="btn sm" onClick={() => ctx.add('series')}>등록</button></div>
          {series.length ? series.map((s) => {
            const n = openCount(s);
            return (
              <button type="button" key={s.id} className={'plain item ser' + (s.id === curSeries ? ' on' : '')} aria-pressed={s.id === curSeries}
                onClick={() => setUi({ series: s.id, meeting: null })}>
                <span className="n">{s.name}</span><span className="m">{s.cadence || '주기 미정'}{n ? ' · 열린 할 일 ' + n + '건' : ''}</span>
              </button>
            );
          }) : <p className="empty" style={{ padding: '8px 12px' }}>회의체가 없습니다. 등록을 눌러 '본부 주관 회의' 같은 묶음부터 만듭니다.</p>}
          {curSeries && <>
            <div className="rh second"><h2>회차</h2>
              <button type="button" className="btn sm" onClick={() => ctx.add('meeting', { series_id: curSeries })}>등록</button></div>
            {ms.length ? ms.map((o) => (
              <button type="button" key={o.id} className={'plain item ses' + (cur && o.id === cur.id ? ' on' : '')} aria-pressed={!!cur && o.id === cur.id}
                onClick={() => setUi({ meeting: o.id })}>
                <span className="n">{fmtD(o.starts_at)}</span><span className="m">{o.status}{o.status === '예정' ? ' · ' + rel(o.starts_at, today) : ''}</span>
              </button>
            )) : <p className="empty" style={{ padding: '8px 12px' }}>회차가 없습니다. 등록을 눌러 첫 회차를 만듭니다.</p>}
          </>}
        </aside>
        {cur ? <MeetingDetail ctx={ctx} m={cur} /> : <section className="panel"><p className="empty" style={{ padding: 24 }}>왼쪽에서 회차를 고르거나 새로 등록합니다.</p></section>}
      </div>}
    </>
  );
}

function MeetingDetail({ ctx, m }) {
  const { db, today } = ctx;
  const ags = agendasOf(db, m);
  const mats = materialsOf(db, m);
  const agIds = new Set(ags.map((a) => a.id));
  const meetingFiles = mats.all.filter((f) => !agIds.has(f.agenda_id));   // 안건에 붙은 첨부는 그 안건 아래에 보인다
  const born = db.actions.filter((x) => agIds.has(x.source_agenda_id)).sort(byDue);
  const up = m.status === '예정';
  const reached = daysFrom(m.starts_at, today) <= 0;
  // 회차 화면에 파일을 끌어 놓으면 그 파일을 고른 채로 발표본 올리기 창을 연다(창, 서랍이 열려 있으면 그쪽이 받는다).
  const dropping = useFileDrop((files) => ctx.upload(m, files[0]), !ctx.readOnly && !ctx.overlay);
  // 캡처한 그림을 Ctrl+V 로 붙여 넣어도 같은 창이 열린다.
  usePasteFile((file) => ctx.upload(m, file), !ctx.readOnly && !ctx.overlay);
  const live = new Set(currentDecisions(db).map((d) => d.id));
  const rows = (list) => <ul className="rows">{list.map((x) => <ActionRow key={x.id} db={db} x={x} today={today} own open={ctx.openAction} edit={ctx.edit} />)}</ul>;
  const nextOrder = ags.reduce((n, a) => Math.max(n, a.order ?? 0), 0) + 1;

  const agendaBlock = ags.length ? <div>{ags.map((a, i) => {
    const ds = db.decisions.filter((d) => d.agenda_id === a.id).sort((p, q) => (p.decided_on || '') < (q.decided_on || '') ? -1 : 1);
    const need = a.needs_decision && !ds.some((d) => live.has(d.id));
    return (
      <div className="agenda" key={a.id}><div className="no">{i + 1}</div><div>
        <div className="h"><button type="button" className="t plain" onClick={() => ctx.edit(a)}>{a.title}</button>
          {need && <span className="pill info">결정 필요</span>}
          <span className="by">보고 <Who db={db} id={a.presenter_person_id} onMissing={() => ctx.edit(a, 'presenter_person_id')} /></span></div>
        {((a.task_ids || []).length > 0 || a.note) && <dl>
          {(a.task_ids || []).length > 0 && <><dt>관련 기술</dt><dd>{a.task_ids.map((t, k) => { const task = db.byId.get(t); return task ? <span key={t}>{k > 0 && ', '}<button type="button" className="link" onClick={() => ctx.openTask(t)}>{task.title}</button></span> : null; })}</dd></>}
          {a.note && <><dt>지난 보고 이후</dt><dd>{a.note}</dd></>}
        </dl>}
        {ds.map((d) => {
          const old = !live.has(d.id);
          return (
            <div key={d.id} className={'decision' + (old ? ' old' : '')}>
              <span className="lbl">{old ? '이전 결정' : '결정'}</span><span className="txt">{d.text}</span>
              <div className="why">{d.reason ? '이유: ' + d.reason : '이유 미기록'}{d.decided_on ? ' · ' + fmtD(d.decided_on) : ''}{d.supersedes_id ? ' · 앞선 결정을 바꿈' + (d.change_reason ? '(' + d.change_reason + ')' : '') : ''}
                {!old && <> · <button type="button" className="link" onClick={() => ctx.add('decision', { agenda_id: a.id, supersedes_id: d.id }, '결정 바꾸기')}>바꾸기</button></>}</div>
            </div>
          );
        })}
        <AgendaFiles ctx={ctx} files={mats.all.filter((f) => f.agenda_id === a.id)} />
        <div className="agtools">
          {!ds.some((d) => live.has(d.id)) && <button type="button" className="btn sm" onClick={() => ctx.add('decision', { agenda_id: a.id })}>+ 결정 기록</button>}
          <button type="button" className="btn sm" onClick={() => ctx.upload(m, null, a.id)} title="파일이나 캡처 그림을 이 안건에 붙입니다(창에서 Ctrl+V 로 붙여 넣기)">+ 첨부</button>
          <button type="button" className="btn sm" onClick={() => ctx.add('action', { source_agenda_id: a.id })}>+ 할 일 추가</button>
        </div>
      </div></div>
    );
  })}</div> : <p className="empty">안건이 없습니다. 안건 추가를 눌러 보고할 주제부터 적습니다.</p>;

  return (
    <section className="panel">
      <header className="mhead">
        <div><h2>{meetingName(ctx.db, m)}</h2>
          <p className="line"><b>{fmtD(m.starts_at)}</b>{up ? <span className="pill info">{rel(m.starts_at, today)}</span> : <span className="pill plain">{m.status}</span>}
            {m.place && <span className="place">{m.place}</span>}</p></div>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => ctx.edit(m)}>회차 고치기</button>
          {up && <button type="button" className={'btn' + (reached ? ' green' : '')} onClick={() => ctx.finishMeeting(m)}>회의 결과 입력</button>}
        </div>
      </header>
      <div className="mbody">
        <div className="mmain">
          <Sec title={up ? '안건' : '안건과 결정'} count={ags.length + '건'}
            tool={<button type="button" className="btn sm" onClick={() => ctx.add('agenda', { meeting_id: m.id, order: nextOrder })}>안건 추가</button>}>{agendaBlock}</Sec>
          {(!up || born.length > 0) && <Sec title={up ? '이 회의를 준비하는 할 일' : '이 회의에서 나온 할 일'} count={born.length + '건'}>
            {born.length ? rows(born) : <p className="empty">적은 할 일이 없습니다. 안건의 '+ 할 일 추가'로 담당과 기한을 정해 남깁니다.</p>}</Sec>}
        </div>
        <div className="mside">
          <Sec title={up ? '준비' : '기록'}>
            <dl className="kv">
              <dt>자료 제출</dt><dd>{m.material_due ? (up ? <Due s={m.material_due} today={today} /> : fmtD(m.material_due)) : up ? <Missing label="미정" hint="눌러서 제출일 입력" onClick={() => ctx.edit(m, 'material_due')} /> : <span className="na">-</span>}</dd>
              {m.topic && <><dt>보고 주제</dt><dd>{m.topic}</dd></>}
              {m.summary && <><dt>회의 요약</dt><dd>{m.summary}</dd></>}
            </dl>
          </Sec>
          <Sec title="발표본" count={meetingFiles.length + '건'} tool={<button type="button" className="btn sm" onClick={() => ctx.upload(m)}>발표본 올리기</button>}>
            {dropping && <p className="dropnote" role="status">놓으면 이 회차의 발표본으로 올립니다.</p>}
            {meetingFiles.length ? <div>{meetingFiles.map((f) => (
              <div className="file" key={f.id}>
                <div><div className="n">{f.file_name}</div>
                  <div className="m">{fmtSize(f.size)} · {f.role === '제출본' ? <Dot cls="done">제출본 {fmtD(f.submitted_on)}</Dot> : <Dot cls="hollow">{f.role || '참고'}</Dot>}</div></div>
                <button type="button" className="btn sm" onClick={() => ctx.openFile(f)}>열기</button>
              </div>))}</div>
              : <p className="empty">{up ? '아직 올린 자료가 없습니다.' : '제출본이 없습니다. 실제 발표본을 올려 두면 이 회차에서 계속 열립니다.'}</p>}
            <p className="note">제출본은 이 회차에 고정됩니다. 새 판은 다음 회차에 따로 올립니다. 파일을 이 화면에 끌어 놓거나 캡처한 그림을 Ctrl+V 로 붙여 넣어도 올릴 수 있습니다.</p>
          </Sec>
        </div>
      </div>
    </section>
  );
}

// ── 회의 할 일(회의와 보고 안 탭) ─────────────────────────────────────────────────────────────

export function ActView({ ctx }) {
  const { db, today, ui, setUi } = ctx;
  const f = ACTION_KINDS[ui.act.kind] ? ui.act : { ...ui.act, kind: 'open' };
  const list = filterActions(db, { kind: f.kind, today, owner: f.owner });
  const owner = f.owner && db.byId.get(f.owner);
  return (
    <div className="limit">
      <div className="subhead"><p className="pagesub">회의에서 나온 할 일입니다. 조치 완료로 바꾸면 끝납니다. 실무 문제는 위쪽 현업 탭에 적습니다.</p>
        <button type="button" className="btn primary" onClick={() => ctx.add('action')}>할 일 추가</button></div>
      <div className="filters">
        <div className="chips" role="group" aria-label="거르기">
          {Object.keys(ACTION_KINDS).map((k) => (
            <button type="button" key={k} className="chip" aria-pressed={f.kind === k} onClick={() => setUi({ act: { ...f, kind: k } })}>
              {ACTION_KINDS[k].label}<b>{filterActions(db, { kind: k, today, owner: f.owner }).length}</b>
            </button>))}
        </div>
        <div className="tools">
          <label className="lbfield">담당
            <select value={f.owner || ''} onChange={(e) => setUi({ act: { ...f, owner: e.target.value || null } })}>
              <option value="">전체</option>{db.people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select></label>
        </div>
      </div>
      <section className="panel tablep"><table>
        <colgroup><col style={{ width: 176 }} /><col /><col style={{ width: 120 }} /><col style={{ width: 120 }} /></colgroup>
        <thead><tr><th>기한</th><th>할 일</th><th>담당</th><th>상태</th></tr></thead>
        <tbody>{list.length ? list.map((x) => (
          <tr key={x.id} className="click" onClick={() => ctx.openAction(x.id)}>
            <td><Due s={x.due} done={x.work_status === '조치 완료'} today={today} onMissing={() => ctx.edit(x, 'due')} /></td>
            <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openAction(x.id); }}>{x.text}</button><div className="m">{sourceText(db, x)}</div></td>
            <td><Who db={db} id={x.owner_person_id} onMissing={() => ctx.edit(x, 'owner_person_id')} /></td>
            <td><WorkDot x={x} /></td>
          </tr>))
          : <tr><td colSpan={4} className="empty">{EMPTY[f.kind]}{owner ? ' (' + owner.name + ' 담당 기준)' : ''}</td></tr>}</tbody>
      </table></section>
    </div>
  );
}

// ── 기술(과제) · 담당자 ──────────────────────────────────────────────────────────


/** 담당자 목록(설정 안). 업무관리 위주라 사람별 부담·마감 집계는 두지 않는다 — 할 일·기술의 '담당'으로 고를 이름만. */
export function PeopleList({ ctx }) {
  const rows = [...ctx.db.people].sort((a, b) => (a.name || '').localeCompare(b.name || '', 'ko'));
  return (
    <div className="setblock">
      <div className="shrow"><h2>담당자 목록<small className="m"> {rows.length}명</small></h2>
        <button type="button" className="btn sm" onClick={() => ctx.add('person')}>담당자 추가</button></div>
      <p className="m">할 일과 기술의 '담당'으로 고를 이름입니다.</p>
      {rows.length ? <ul className="plist">{rows.map((p) => (
        <li key={p.id}><b>{p.name}</b><span className="m">{p.org || '소속 미정'}</span>
          <button type="button" className="textbtn" onClick={() => ctx.edit(p)}>고치기</button></li>))}</ul>
        : <p className="empty">아직 없습니다. 담당을 '미정'으로 두어도 됩니다.</p>}
    </div>
  );
}

// ── 상세 서랍 내용 ────────────────────────────────────────────────────────

export function ActionDetail({ ctx, x }) {
  const { db, today } = ctx;
  const a = db.byId.get(x.source_agenda_id);
  const m = a && db.byId.get(a.meeting_id);
  const done = x.work_status === '조치 완료';
  return (
    <>
      <dl className="kv">
        <dt>담당</dt><dd><Who db={db} id={x.owner_person_id} onMissing={() => ctx.edit(x, 'owner_person_id')} /></dd>
        <dt>기한</dt><dd><Due s={x.due} done={done} today={today} onMissing={() => ctx.edit(x, 'due')} />{isOverdue(x, today) && <span className="sr"> 기한 지남</span>}</dd>
        <dt>나온 회의</dt><dd>{m ? <><button type="button" className="link" onClick={() => ctx.openMeeting(m.id)}>{fmtD(m.starts_at?.slice(0, 10))} {db.byId.get(m.series_id)?.name}</button> · {a.title}</> : <span className="na">출처 없음</span>}</dd>
        {x.evidence && <><dt>근거와 결과</dt><dd>{x.evidence}</dd></>}
      </dl>
      <History list={x.history} />
    </>
  );
}

function History({ list }) {
  const items = [...(list || [])].reverse();
  return (
    <Sec title="변경 이력">
      <ul className="hist">{items.length ? items.map((h, i) => <li key={i}>{h.text}<span className="m">{fmtD(h.at)}</span></li>) : <li className="m">없음</li>}</ul>
    </Sec>
  );
}

export { addDays };
