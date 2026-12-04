// 기술: 연구실이 계속 관리해 나갈 원천 기술. 목록(성숙도 순)과 기술 하나의 페이지(#task/<id>).
// 현업 문제가 쌓이는 곳이라 서랍이 아니라 페이지로 연다. 위쪽 '기술' 탭 안에서 [기술 | 업무영역] 으로 연구실 전략(StrategyView)과 오간다.
import { TASK_STAGES, TASK_STOPPED, byTaskStage, issuesOfTask, isIssueOpen, taskStage } from './opsFilters.js';
import { fmtD } from './format';
import { Due, Missing, TaskDot, Who } from './parts';
import { IssueDot, issueWhere } from './IssueView';

const issueCount = (db, t) => { const all = issuesOfTask(db, t.id); return { all: all.length, open: all.filter(isIssueOpen).length, list: all }; };
const areasOf = (db, t) => (t.area_ids || []).map((id) => db.byId.get(id)).filter((a) => a && a.kind === 'area');

/** 위쪽 '기술' 탭 안의 두 보기. 업무영역(연구실 전략)은 기술의 '적용한 앱과 과제'와 같은 목록이라 함께 둔다. */
export function TechTabs({ ctx, on }) {
  return (
    <div className="tabs pagetabs" role="tablist" aria-label="기술 보기">
      <button type="button" role="tab" aria-selected={on === 'task'} onClick={() => ctx.go('task')}>기술</button>
      <button type="button" role="tab" aria-selected={on === 'strat'} onClick={() => ctx.go('strat')}>업무영역</button>
    </div>
  );
}

export function TaskView({ ctx }) {
  const t = ctx.routeId && ctx.db.byId.get(ctx.routeId);
  if (t && t.kind === 'task') return <TaskPage ctx={ctx} t={t} />;
  return <TaskList ctx={ctx} />;
}

function TaskList({ ctx }) {
  const { db, today, ui, setUi } = ctx;
  const stage = ui.taskStage || '';
  const all = [...db.tasks].sort(byTaskStage);
  const list = stage ? all.filter((t) => taskStage(t) === stage) : all;
  const n = (s) => all.filter((t) => taskStage(t) === s).length;
  return (
    <>
      <div className="pagehead"><h1>기술<small>{all.length}건</small></h1><button type="button" className="btn primary" onClick={() => ctx.add('task')}>기술 추가</button></div>
      <TechTabs ctx={ctx} on="task" />
      <p className="pagesub">연구실이 계속 관리해 나갈 원천 기술입니다. 줄을 누르면 그 기술 페이지가 열립니다. 현업 문제에서 '관련 기술'로 고르면 그 기술에 문제가 쌓입니다.</p>
      <div className="filters">
        <div className="chips stagechips" role="group" aria-label="성숙도로 거르기">
          <button type="button" className="chip" aria-pressed={!stage} onClick={() => setUi({ taskStage: '' })}>전체<b>{all.length}</b></button>
          {TASK_STAGES.map((s, i) => <span key={s} className="stagechip">{i > 0 && <span className="arrow" aria-hidden="true">→</span>}
            <button type="button" className="chip" aria-pressed={stage === s} onClick={() => setUi({ taskStage: s })}>{s}<b>{n(s)}</b></button></span>)}
          {n(TASK_STOPPED) > 0 && <button type="button" className="chip" aria-pressed={stage === TASK_STOPPED} onClick={() => setUi({ taskStage: TASK_STOPPED })}>{TASK_STOPPED}<b>{n(TASK_STOPPED)}</b></button>}
        </div>
      </div>
      <section className="panel tablep"><table className="techlist">
        <colgroup><col className="c-title" /><col className="c-stage" /><col className="c-who" /><col className="c-goal" /><col className="c-apps" /><col className="c-iss" /><col className="c-block" /></colgroup>
        <thead><tr><th>기술</th><th>성숙도</th><th>담당</th><th>다음 고도화 목표와 기한</th><th>적용한 앱과 과제</th><th className="num">현업 문제</th><th>걸림돌</th></tr></thead>
        <tbody>{list.length ? list.map((t, i) => {
          const off = taskStage(t) === TASK_STOPPED;
          const c = issueCount(db, t);
          const apps = areasOf(db, t);
          return (
            <tr key={t.id} className={'click' + (off ? ' off' : '')} onClick={() => ctx.openTask(t.id)}>
              <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openTask(t.id); }}>{t.title}</button>{t.purpose && <div className="m">{t.purpose}</div>}</td>
              <td><TaskDot status={t.status} /></td>
              <td><Who db={db} id={t.owner_person_id} onMissing={() => ctx.edit(t, 'owner_person_id')} /></td>
              <td>{t.next_milestone ? <>{t.next_milestone}<div className="under"><Due s={t.milestone_due} done={off} today={today} onMissing={() => ctx.edit(t, 'milestone_due')} /></div></>
                : off ? <span className="na">-</span> : <Missing label="목표 미정" hint="눌러서 다음 고도화 목표 입력" onClick={() => ctx.edit(t, 'next_milestone')} />}</td>
              <td>{apps.length ? apps.map((a) => a.name).join(', ') : <span className="na">-</span>}</td>
              <td className="num">{c.all ? <>{c.all}{c.open > 0 && <div className="m">열림 {c.open}</div>}</> : <span className="na">-</span>}</td>
              <td>{t.blocker ? <span className="flag">{t.blocker}</span> : <span className="na">-</span>}</td>
            </tr>);
        }) : <tr><td colSpan={7} className="empty">{stage ? stage + ' 단계의 기술이 없습니다.' : '기술이 없습니다. 기술 추가로 첫 기술을 적습니다.'}</td></tr>}</tbody>
      </table></section>
    </>
  );
}

/** 성숙도 단계 표시. 누르면 그 단계로 바꾼다(이력이 남는다). */
function StageBar({ ctx, t }) {
  const cur = taskStage(t);
  const at = TASK_STAGES.indexOf(cur);
  const set = (s) => ctx.change(t, { status: s }, () => '성숙도를 ' + s + '(으)로 바꿨습니다.');
  return (
    <ol className={'stagebar' + (cur === TASK_STOPPED ? ' stopped' : '')} aria-label="성숙도">
      {TASK_STAGES.map((s, i) => (
        <li key={s} className={i < at ? 'past' : i === at ? 'now' : ''}>
          <button type="button" className="plain" aria-current={i === at ? 'step' : undefined} disabled={i === at} onClick={() => set(s)} title={i === at ? '지금 단계' : s + '(으)로 바꾸기'}>
            <span className="n">{i + 1}</span><span className="l">{s}</span></button>
        </li>))}
    </ol>
  );
}

function TaskPage({ ctx, t }) {
  const { db, today } = ctx;
  const stage = taskStage(t);
  const stopped = stage === TASK_STOPPED;
  const c = issueCount(db, t);
  const apps = areasOf(db, t);
  const orgs = Object.entries(c.list.reduce((m, x) => { const n = db.byId.get(x.org_id)?.name; if (n) m[n] = (m[n] || 0) + 1; return m; }, {})).sort((a, b) => b[1] - a[1]);
  const line = (label, v, field, miss) => <><dt>{label}</dt><dd>{v || <Missing label={miss} hint="눌러서 적기" onClick={() => ctx.edit(t, field)} />}</dd></>;
  return (
    <div className="techpage">
      <button type="button" className="textbtn backlink" onClick={() => ctx.go('task')}>← 기술 목록</button>
      <div className="pagehead techhead">
        <div><h1>{t.title}</h1>
          <p className="m">담당 <Who db={db} id={t.owner_person_id} onMissing={() => ctx.edit(t, 'owner_person_id')} /></p></div>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => ctx.change(t, { status: stopped ? TASK_STAGES[0] : TASK_STOPPED }, () => (stopped ? '다시 시작했습니다(연구 단계).' : '중단으로 바꿨습니다. 기록은 남습니다.'))}>{stopped ? '다시 시작' : '중단'}</button>
          <button type="button" className="btn primary" onClick={() => ctx.edit(t)}>고치기</button>
        </div>
      </div>
      {stopped ? <p className="note">이 기술은 중단 상태입니다. 다시 시작하면 연구 단계부터 이어 갑니다.</p> : <StageBar ctx={ctx} t={t} />}

      <div className="techgrid">
        <section className="panel techcore">
          <div className="ph"><h2>기술 개요</h2></div>
          <dl className="kv wide">
            {line('하는 일', t.purpose, 'purpose', '미입력')}
            <dt>다음 고도화</dt><dd>{t.next_milestone ? <>{t.next_milestone}<div className="m"><Due s={t.milestone_due} done={stopped} today={today} onMissing={() => ctx.edit(t, 'milestone_due')} /></div></>
              : <Missing label="목표 미정" hint="눌러서 다음 고도화 목표 입력" onClick={() => ctx.edit(t, 'next_milestone')} />}</dd>
            <dt>걸림돌</dt><dd>{t.blocker ? <span className="flag">{t.blocker}</span> : <span className="na">없음</span>}</dd>
            {t.planner && <><dt>Teams 작업</dt><dd>{t.planner.name}<div className="m">{[t.planner.team, t.planner.bucket].filter(Boolean).join(', ')}{t.planner.linked_on && ', ' + fmtD(t.planner.linked_on) + ' 연구원 현황에서 넣음'}</div></dd></>}
          </dl>
        </section>
        <section className="panel techside">
          <div className="ph"><h2>적용한 앱과 과제</h2></div>
          {apps.length ? <ul className="applist">{apps.map((a) => <li key={a.id}><button type="button" className="link" onClick={() => ctx.openArea(a.id)}>{a.name}</button>{a.category && <span className="m"> · {a.category}</span>}</li>)}</ul>
            : <p className="empty"><Missing label="아직 고르지 않음" hint="눌러서 적용한 업무영역 고르기" onClick={() => ctx.edit(t, 'area_ids')} /></p>}
        </section>
      </div>

      <section className="panel tablep techissues">
        <div className="ph"><h2>현업 문제<small>{c.all}건{c.open > 0 && ' · 열림 ' + c.open}{orgs.length > 0 && ' · ' + orgs.map(([n, k]) => n + ' ' + k).join(', ')}</small></h2>
          <button type="button" className="btn sm" onClick={() => ctx.addIssueFor(t)}>+ 현업 문제 적기</button></div>
        <table className="issues">
          <colgroup><col className="c-date" /><col /><col className="c-state" /></colgroup>
          <thead><tr><th>접수일</th><th>문제</th><th>상태</th></tr></thead>
          <tbody>{c.list.length ? c.list.map((x) => (
            <tr key={x.id} className={'click' + (isIssueOpen(x) ? '' : ' solved')} onClick={() => ctx.openIssue(x.id)}>
              <td>{fmtD(x.received_on)}</td>
              <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openIssue(x.id); }}>{x.title}</button><div className="m">{issueWhere(db, x)}{x.cause && ' · 원인: ' + x.cause}</div></td>
              <td><IssueDot status={x.status} /></td>
            </tr>)) : <tr><td colSpan={3} className="empty">이 기술과 이어진 현업 문제가 없습니다. 문제를 적을 때 '관련 기술'로 고르면 여기에 쌓입니다.</td></tr>}</tbody>
        </table>
      </section>
    </div>
  );
}
