// 업무영역(옛 연구실 전략): 비교표와 영역별 보기. 위쪽 '기술' 탭 안의 둘째 보기(#strat). 규칙은 opsFilters.js 의 전략 함수.
// 2026-12-04 연구실 운영으로 바뀌며 덜어냄: 단계 × 조직 지도, 조직별 보기, 전술, 근거 구분, 강점과 제약. 옛 기록의 값은 지우지 않는다.
import { RELATION_UNKNOWN, choices, areaGroups, areaOrgRows, areaSummary, areaTrail, orgLabel } from './opsFilters.js';
import { fmtD } from './format';
import { ActState, Missing, Sec } from './parts';
import { NEW_VALUE } from './editors';
import { TechTabs } from './TaskPage';

const REL = {
  경쟁: ['', '#002554'], 협력: ['', '#008233'], 수요: ['hollow', '#004080'], '역할 조율': ['', '#64748b'], 미확인: ['hollow', '#94a3b8'],
};
export function RelDot({ type }) {
  const [cls, color] = REL[type] || (type ? ['', '#475569'] : REL[RELATION_UNKNOWN]);   // 사용자가 더한 관계 종류는 회색 점
  return <span className={'dot ' + cls + (type === RELATION_UNKNOWN || !type ? ' unk' : '')} style={{ '--c': color }}>{type || RELATION_UNKNOWN}</span>;
}

function Tabs({ ctx }) {
  const tab = ctx.ui.strat.tab;
  const set = (t) => ctx.setUi({ strat: { ...ctx.ui.strat, tab: t } });
  return (
    <div className="tabs pagetabs subtabs" role="tablist" aria-label="업무영역 보기">
      {[['table', '비교표'], ['map', '영역별']].map(([k, label]) => (
        <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => set(k)}>{label}</button>
      ))}
    </div>
  );
}

export default function StrategyView({ ctx }) {
  const tab = ctx.ui.strat.tab === 'map' ? 'map' : 'table';
  return (
    <>
      <div className="pagehead"><h1>기술</h1>
        <button type="button" className="btn primary" onClick={() => ctx.add('area')}>업무영역 등록</button></div>
      <TechTabs ctx={ctx} on="strat" />
      <p className="pagesub">우리 실의 앱과 과제(업무영역)마다 지금 역할과 목표, 같이 일하거나 겹치는 조직을 적습니다. 모르는 관계는 '미확인'으로 남겨 둡니다.</p>
      <StratSummary ctx={ctx} />
      <Tabs ctx={ctx} />
      {tab === 'table' ? <CompareTable ctx={ctx} /> : <MapView ctx={ctx} />}
    </>
  );
}


/** 목표 분포 한 줄. */
function StratSummary({ ctx }) {
  const { db } = ctx;
  if (!db.areas.length) return null;
  // 고르기 목록 순서대로, 목록 밖 값(예전에 쓰던 이름)도 빠뜨리지 않는다. 미정은 맨 뒤.
  const used = [...new Set(db.areas.map((a) => a.target_position || null))];
  const order = choices(db, 'target');
  const keys = [...order.filter((t) => used.includes(t)), ...used.filter((t) => t && !order.includes(t)), ...(used.includes(null) ? [null] : [])];
  const targets = keys.map((t) => [t, db.areas.filter((a) => (a.target_position || null) === t).length]);
  return (
    <p className="stratline">업무영역 {db.areas.length}곳의 목표: {targets.map(([t, n], i) => <span key={t || 'none'} className={t ? '' : 'na'}>{i > 0 && ', '}{t || '미정'} {n}</span>)}</p>
  );
}

// ── 영역별 ────────────────────────────────────────────────────────────────

function MapView({ ctx }) {
  const { db, ui, setUi } = ctx;
  const areas = db.areas;
  const cur = db.byId.get(ui.strat.area) || areas[0] || null;
  const pick = (id) => setUi({ strat: { ...ui.strat, area: id } });
  if (!areas.length) {
    return <section className="panel"><p className="empty" style={{ padding: 24 }}>업무영역이 없습니다. 오른쪽 위 '업무영역 등록'으로 우리 실의 앱과 과제를 하나씩 적습니다. 예: Model Builder, 권상, LogBook 자료관리.</p></section>;
  }
  return (
    <div className="split">
      <aside className="panel rail" aria-label="업무영역">
        {areaGroups(db).map(({ name: c, areas: list }) => {
          return (
            <div key={c} className="railgroup">
              <div className="rh"><h2>{c}</h2></div>
              {list.map((a) => (
                <button type="button" key={a.id} className={'plain item ser' + (cur?.id === a.id ? ' on' : '')} aria-pressed={cur?.id === a.id} onClick={() => pick(a.id)}>
                  <span className="n">{a.name}</span><span className="m">{a.target_position ? '목표 ' + a.target_position : '목표 미정'}</span>
                </button>
              ))}
            </div>
          );
        })}
      </aside>
      {cur && <AreaDetail ctx={ctx} area={cur} />}
    </div>
  );
}

function AreaDetail({ ctx, area }) {
  const { db } = ctx;
  const trail = areaTrail(db, area);
  const fact = (k, v, field) => <><dt>{k}</dt><dd>{v || <Missing label="미정" hint={'눌러서 ' + k + ' 입력'} onClick={() => ctx.edit(area, field)} />}</dd></>;
  const TRAIL = { agenda: '안건', decision: '결정', action: '할 일' };
  return (
    <section className="panel">
      <header className="mhead">
        <div><h2>{area.name}</h2>
          <p className="line"><span className="pill plain">{area.category || choices(db, 'category')[0]}</span>
            {area.design_depts && <span className="m">같이 일하는 설계부: {area.design_depts}</span>}</p></div>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => ctx.edit(area)}>고치기</button>
          <button type="button" className="btn primary" onClick={() => ctx.add('relation', { area_id: area.id })}>관계 추가</button>
        </div>
      </header>
      <div className="mmain">
        <div className="aim" aria-label="지금과 목표">
          <div className="aimbox now"><span className="lab">지금 우리 역할</span>
            <p>{area.current_role || <Missing label="미정" hint="눌러서 지금 역할 입력" onClick={() => ctx.edit(area, 'current_role')} />}</p></div>
          <span className="aimlink" aria-hidden="true" />
          <div className="aimbox goal"><span className="lab">목표 위치</span>
            <p>{area.target_position ? <b className="goalname">{area.target_position}</b> : <Missing label="미정" hint="눌러서 목표 위치 고르기" onClick={() => ctx.edit(area, 'target_position')} />}</p>
            {area.target_reason && <p className="m">{area.target_reason}</p>}</div>
          <div className="aimbox next"><span className="lab">다음 결정</span>
            <p>{area.next_decision || <Missing label="미정" hint="눌러서 다음에 정할 질문 입력" onClick={() => ctx.edit(area, 'next_decision')} />}</p></div>
        </div>

        <Sec title="관계"><OrgRows ctx={ctx} area={area} /></Sec>

        <Sec title="판단 기준과 근거">
          <dl className="kv">
            {fact('판단 기준', area.success_criteria, 'success_criteria')}
            <dt>확보한 근거</dt><dd>{area.secured_evidence || <Missing label="미확보" hint="눌러서 확보한 역할과 성과 입력" onClick={() => ctx.edit(area, 'secured_evidence')} />}</dd>
          </dl>
        </Sec>

        <Sec title="연결된 기술과 회의" count={trail.tasks.length ? '기술 ' + trail.tasks.length + '건' : ''}>
          {trail.tasks.length > 0 && <p className="m">기술: {trail.tasks.map((t, i) => <span key={t.id}>{i > 0 && ', '}<button type="button" className="link" onClick={() => ctx.openTask(t.id)}>{t.title}</button></span>)}</p>}
          {trail.items.length ? <ul className="trail">{trail.items.map((it) => (
            <li key={it.type + it.record.id}>
              <span className="d">{fmtD(it.date?.slice(0, 10)) || '날짜 미정'}</span><span className="k">{TRAIL[it.type]}</span>
              {it.type === 'agenda' && <button type="button" className="link" onClick={() => ctx.openMeeting(it.meeting?.id)}>{it.record.title || '(제목 없음)'} <span className="m">· {db.byId.get(it.meeting?.series_id)?.name}</span></button>}
              {it.type === 'decision' && <span>{it.record.text}{it.record.reason && <span className="m"> · 이유: {it.record.reason}</span>}</span>}
              {it.type === 'action' && <button type="button" className="link" onClick={() => ctx.openAction(it.record.id)}>{it.record.text}</button>}
              {it.type === 'action' && <span className="st"><ActState x={it.record} /></span>}
            </li>))}</ul> : <p className="empty">아직 이 영역을 다룬 회의가 없습니다. 기술이나 안건의 '업무영역' 칸에 이 영역을 넣으면 여기에 이어집니다.</p>}
        </Sec>
      </div>
    </section>
  );
}


/** 업무영역의 관계: 조직마다 한 줄. */
function OrgRows({ ctx, area }) {
  const { db } = ctx;
  const rows = areaOrgRows(db, area);
  return (
    <div>
      {rows.length ? (
        <div className="tablep"><table className="orgrel">
          <colgroup><col style={{ width: '26%' }} /><col style={{ width: '18%' }} /><col /></colgroup>
          <thead><tr><th>조직</th><th>관계</th><th>상대가 하는 일</th></tr></thead>
          <tbody>{rows.flatMap(({ org, relations }) => relations.map((r, k) => (
            <tr key={r.id} className="click" onClick={() => ctx.edit(r)}>
              {k === 0 && <th scope="row" rowSpan={relations.length}>{orgLabel(org)}</th>}
              <td><RelDot type={r.type} /></td>
              <td>{r.their_work || <span className="na">-</span>}</td>
            </tr>)))}</tbody>
        </table></div>
      ) : <p className="empty">아직 적은 관계가 없습니다. 이 일을 요청하는 설계부, 같은 일을 하는 조직부터 적어 보세요.</p>}
      <p className="orgrelfoot"><button type="button" className="textbtn" onClick={() => ctx.add('relation', { area_id: area.id, org_id: NEW_VALUE })}>+ 조직 더하기</button></p>
    </div>
  );
}

// ── 비교표 ──────────────────────────────────────────────────────────────

function CompareTable({ ctx }) {
  const { db } = ctx;
  const groups = areaGroups(db).map((g) => ({ ...g, rows: g.areas.map((a) => areaSummary(db, a)) }));
  const open = (id) => ctx.setUi({ strat: { ...ctx.ui.strat, tab: 'map', area: id } });
  return (
    <section className="panel tablep"><table className="portfolio">
      <thead><tr><th className="c-name">업무영역</th><th className="c-role">지금 역할</th><th className="c-tgt">목표</th><th className="c-rel">관계</th><th className="c-riv">경쟁 조직</th><th>다음 결정</th><th className="c-ev">근거</th></tr></thead>
      {groups.length ? groups.map((g) => (
        <tbody key={g.name}>
          <tr className="grouprow"><th colSpan={7} scope="rowgroup">{g.name}<span className="m">{g.rows.length}곳</span></th></tr>
          {g.rows.map((s) => (
            <tr key={s.area.id} className="click" onClick={() => open(s.area.id)}>
              <td><button type="button" className="rowbtn">{s.area.name}</button></td>
              <td className="c-role">{s.area.current_role || <span className="na">-</span>}</td>
              <td>{s.area.target_position ? <b className="tgt">{s.area.target_position}</b> : <span className="na">미정</span>}</td>
              <td><div className="relcounts">{Object.keys(s.counts).filter((t) => t !== RELATION_UNKNOWN && s.counts[t]).map((t) => <span key={t}><RelDot type={t} /> {s.counts[t]}</span>)}
                {!Object.keys(s.counts).some((t) => t !== RELATION_UNKNOWN && s.counts[t]) && <span className="na">모름</span>}
</div></td>
              <td>{s.rivals.length ? s.rivals.map((o) => o.name).join(', ') : <span className="na">없음</span>}</td>
              <td>{s.area.next_decision || <span className="na">-</span>}</td>
              <td>{s.evidence === '확보' ? <span className="dot done">확보</span> : <span className="dot hollow">미확보</span>}</td>
            </tr>))}
        </tbody>)) : <tbody><tr><td colSpan={7} className="empty">업무영역이 없습니다. 오른쪽 위 '업무영역 등록'으로 시작합니다.</td></tr></tbody>}
    </table></section>
  );
}
