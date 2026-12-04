// 2차 — 연구실 전략: 업무영역 지도(단계 × 조직), 비교표, 조직별 역조회. 규칙은 utils/opsFilters.js 의 전략 함수.
import {
  BASIS_JUDGMENT, RELATION_UNKNOWN, choices, areaGrid, areaGroups, areaOrgRows, areaSummary, areaTrail, orgLabel, orgLookup,
} from './opsFilters.js';
import { fmtD } from './format';
import { ActState, Due, Missing, Sec, Who } from './parts';
import { NEW_VALUE } from './editors';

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
    <div className="tabs pagetabs" role="tablist" aria-label="연구실 전략 보기">
      {[['table', '전체'], ['map', '업무영역'], ['org', '조직별']].map(([k, label]) => (
        <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => set(k)}>{label}</button>
      ))}
    </div>
  );
}

export default function StrategyView({ ctx }) {
  const { tab } = ctx.ui.strat;
  return (
    <>
      <div className="pagehead"><h1>연구실 전략</h1>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => ctx.add('org')}>조직 등록</button>
          <button type="button" className="btn primary" onClick={() => ctx.add('area')}>업무영역 등록</button>
        </div></div>
      <p className="pagesub">우리 실의 앱과 과제(업무영역)마다 지금 역할과 목표, 설계부와 다른 조직과의 관계를 적습니다. 모르는 관계는 '미확인'으로 남겨 둡니다.</p>
      <StratSummary ctx={ctx} />
      <Tabs ctx={ctx} />
      {tab === 'table' ? <CompareTable ctx={ctx} /> : tab === 'org' ? <OrgView ctx={ctx} /> : <MapView ctx={ctx} />}
    </>
  );
}


/** 전략 현황 한 줄: 목표 분포, 경쟁, 조사한 칸, 근거. 누르면 비교표로 간다. */
function StratSummary({ ctx }) {
  const { db } = ctx;
  if (!db.areas.length) return null;
  const noRel = db.areas.filter((a) => !db.relations.some((r) => r.area_id === a.id && r.type !== RELATION_UNKNOWN)).length;
  const rivals = db.relations.filter((r) => r.type === '경쟁' && db.byId.get(r.org_id) && db.byId.get(r.area_id));
  const rivalOrgs = new Set(rivals.map((r) => r.org_id)).size;
  const targets = [...choices(db, 'target'), null].map((t) => [t, db.areas.filter((a) => (a.target_position || null) === t).length]).filter(([, n]) => n);
  const noEvidence = db.areas.filter((a) => !a.secured_evidence).length;
  const toTable = () => ctx.setUi({ strat: { ...ctx.ui.strat, tab: 'table' } });
  return (
    <section className="stratsum" aria-label="전략 현황">
      <button type="button" className="plain sumitem" onClick={toTable}>
        <span className="lab">업무영역 {db.areas.length}곳의 목표</span>
        <span className="val">{targets.map(([t, n], i) => <span key={t || 'none'} className={t ? '' : 'na'}>{i > 0 && ' · '}{t || '미정'} {n}</span>)}</span>
      </button>
      <button type="button" className="plain sumitem" onClick={toTable}>
        <span className="lab">경쟁</span>
        <span className="val">{rivals.length ? rivals.length + '건 · 조직 ' + rivalOrgs + '곳' : <span className="na">확인된 경쟁 없음</span>}</span>
      </button>
      <button type="button" className="plain sumitem" onClick={toTable}>
        <span className="lab">관계를 모르는 영역</span>
        <span className={'val' + (noRel ? ' warnval' : '')}>{noRel ? noRel + '곳' : '없음'}</span>
      </button>
      <button type="button" className="plain sumitem" onClick={toTable}>
        <span className="lab">근거 미확보</span>
        <span className={'val' + (noEvidence ? ' warnval' : '')}>{noEvidence ? noEvidence + '곳' : '없음'}</span>
      </button>
    </section>
  );
}

// ── 지도 ────────────────────────────────────────────────────────────────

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
      <aside className="panel rail" aria-label="업무영역" data-coach="strat-rail">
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
  const { db, today } = ctx;
  const grid = areaGrid(db, area);
  const trail = areaTrail(db, area);
  const fact = (k, v, field) => <><dt>{k}</dt><dd>{v || <Missing label="미정" hint={'눌러서 ' + k + ' 입력'} onClick={() => ctx.edit(area, field)} />}</dd></>;
  const TRAIL = { agenda: '안건', decision: '결정', action: '조치' };
  return (
    <section className="panel">
      <header className="mhead">
        <div><h2>{area.name}</h2>
          <p className="line"><span className="pill plain">{area.category || choices(db, 'category')[0]}</span>
            {area.design_depts && <span className="m">같이 일하는 설계부: {area.design_depts}</span>}</p></div>
        <div className="toolbar">
          <button type="button" className="btn" onClick={() => ctx.edit(area)}>고치기</button>
          <button type="button" className="btn primary" data-coach="strat-rel" onClick={() => ctx.add('relation', { area_id: area.id })}>관계 추가</button>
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
        <dl className="kv wide">
          {fact('대상 구조물', area.target_structure, 'target_structure')}
          {fact('인수인계 지점', area.handoff, 'handoff')}
          {fact('최종 판정 주체', area.final_judge, 'final_judge')}
        </dl>

        <Sec title={grid.stages.length ? '단계별 관계' : '관계'} count={grid.orgs.length ? '조직 ' + grid.orgs.length + '곳' : ''}
          tool={<button type="button" className="textbtn" onClick={() => ctx.edit(area, 'stages')}>{grid.stages.length ? '단계 고치기' : '단계로 나눠 보기'}</button>}>
          {!grid.stages.length ? <OrgRows ctx={ctx} area={area} /> : (
            <div className="mapwrap" data-coach="strat-map">
              <table className="map flow">
                <thead><tr><th scope="col" className="lane">조직 · 단계</th>
                  {grid.stages.map((st, i) => <th scope="col" key={st.id} className="stg"><span className="chev"><span className="no">{i + 1}</span>{st.name}</span></th>)}</tr></thead>
                <tbody>
                  <tr className="ours"><th scope="row">우리 실</th>
                    {grid.stages.map((st) => <td key={st.id}>{st.our_role || <span className="na">-</span>}</td>)}</tr>
                  {grid.orgs.map((o, j) => (
                    <tr key={o.id}>
                      <th scope="row"><button type="button" className="plain thbtn" onClick={() => ctx.openOrg(o.id)} title="이 조직이 얽힌 업무 보기">{orgLabel(o)}</button></th>
                      {grid.rows.map(({ stage, cells }) => { const cell = cells[j]; return (
                        <td key={stage.id} className={cell.unknown ? 'unkcell' : ''}>
                          {cell.relations.length ? cell.relations.map((r) => (
                            <button type="button" key={r.id} className="plain relbtn" onClick={() => ctx.edit(r)}>
                              <RelDot type={r.type} />{r.basis === BASIS_JUDGMENT && <span className="pill judge" title="근거가 담당자 판단뿐입니다">판단</span>}
                              {r.their_work && <span className="rw">{r.their_work}</span>}
                            </button>
                          )) : (
                            <button type="button" className="plain relbtn" onClick={() => ctx.add('relation', { area_id: area.id, stage_id: stage.id, org_id: o.id })} title="조사하면 눌러서 적기">
                              <RelDot type={RELATION_UNKNOWN} />
                            </button>
                          )}
                        </td>); })}
                    </tr>
                  ))}
                  <tr className="addrow"><th scope="row" colSpan={grid.stages.length + 1}>
                    <button type="button" className="textbtn" onClick={() => ctx.add('relation', { area_id: area.id, org_id: NEW_VALUE })} title="이 지도에 새 조직 줄을 더합니다">+ 조직 더하기</button></th></tr>
                </tbody>
              </table>
              {grid.general.length > 0 && <p className="note">업무 전체 관계 {grid.general.length}건: {grid.general.map((r) => <button key={r.id} type="button" className="link" onClick={() => ctx.edit(r)}>{orgLabel(db.byId.get(r.org_id))} · {r.type}</button>)}</p>}
              {grid.loose.length > 0 && <p className="note">단계가 지워진 관계 {grid.loose.length}건: {grid.loose.map((r) => <button key={r.id} type="button" className="link" onClick={() => ctx.edit(r)}>{orgLabel(db.byId.get(r.org_id))} · {r.type}</button>)}</p>}
              <p className="legend">{choices(db, 'relation').map((t) => <RelDot key={t} type={t} />)}<span className="pill judge">판단</span> = 근거가 담당자 판단뿐</p>
            </div>
          )}
        </Sec>

        <div className="twocol">
          <Sec title="판단 기준과 근거">
            <dl className="kv">
              {fact('판단 기준', area.success_criteria, 'success_criteria')}
              <dt>확보한 근거</dt><dd>{area.secured_evidence || <Missing label="미확보" hint="눌러서 확보한 역할과 성과 입력" onClick={() => ctx.edit(area, 'secured_evidence')} />}</dd>
            </dl>
          </Sec>
          <Sec title="전술" count={trail.tactics.length + '건'} tool={<button type="button" className="btn sm" onClick={() => ctx.add('tactic', { area_id: area.id })}>전술 추가</button>}>
            {trail.tactics.length ? <ul className="rows two">{trail.tactics.map((t) => (
              <li key={t.id} className="row" onClick={() => ctx.edit(t)}>
                <div className="main"><button type="button" className="rowbtn">{t.text}</button>
                  <div className="m">{t.status || '계획'} · <Who db={db} id={t.owner_person_id} onMissing={() => ctx.edit(t, 'owner_person_id')} />
                    {(t.task_ids || []).length > 0 && ' · 기술 ' + t.task_ids.map((id) => db.byId.get(id)?.title).filter(Boolean).join(', ')}</div></div>
                <div className="when"><Due s={t.due} done={t.status === '완료' || t.status === '중단'} today={today} onMissing={() => ctx.edit(t, 'due')} /></div>
              </li>))}</ul> : <p className="empty">전술이 없습니다. 목표 위치로 가는 실행 경로(시험 적용, 공동 비교, 역할 협의 등)를 적습니다.</p>}
          </Sec>
        </div>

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


/** 단계 없는 업무영역: 조직마다 한 줄. */
function OrgRows({ ctx, area }) {
  const { db } = ctx;
  const rows = areaOrgRows(db, area);
  const stageName = (id) => (area.stages || []).find((s) => s.id === id)?.name;
  return (
    <div data-coach="strat-map">
      {rows.length ? (
        <div className="tablep"><table className="orgrel">
          <colgroup><col style={{ width: '24%' }} /><col style={{ width: '16%' }} /><col /><col style={{ width: '18%' }} /></colgroup>
          <thead><tr><th>조직</th><th>관계</th><th>상대가 하는 일</th><th>근거</th></tr></thead>
          <tbody>{rows.flatMap(({ org, relations }) => relations.map((r, k) => (
            <tr key={r.id} className="click" onClick={() => ctx.edit(r)}>
              {k === 0 && <th scope="row" rowSpan={relations.length}><button type="button" className="plain thbtn" onClick={(e) => { e.stopPropagation(); ctx.openOrg(org.id); }} title="이 조직이 얽힌 업무 보기">{orgLabel(org)}</button></th>}
              <td><RelDot type={r.type} />{stageName(r.stage_id) && <div className="m">{stageName(r.stage_id)}</div>}</td>
              <td>{r.their_work || <span className="na">-</span>}</td>
              <td>{r.basis ? <span className={r.basis === BASIS_JUDGMENT ? 'pill judge' : 'm'}>{r.basis}</span> : <span className="na">근거 미정</span>}</td>
            </tr>)))}</tbody>
        </table></div>
      ) : <p className="empty">아직 적은 관계가 없습니다. 이 일을 요청하는 설계부, 같은 일을 하는 조직부터 적어 보세요.</p>}
      <p className="orgrelfoot"><button type="button" className="textbtn" onClick={() => ctx.add('relation', { area_id: area.id, org_id: NEW_VALUE })}>+ 조직 더하기</button>
        <span className="m">같은 조직이 단계마다 다른 관계라면 '단계로 나눠 보기'로 단계를 적으세요.</span></p>
    </div>
  );
}

// ── 비교표 ──────────────────────────────────────────────────────────────

function CompareTable({ ctx }) {
  const { db } = ctx;
  const groups = areaGroups(db).map((g) => ({ ...g, rows: g.areas.map((a) => areaSummary(db, a)) }));
  const open = (id) => ctx.setUi({ strat: { ...ctx.ui.strat, tab: 'map', area: id } });
  return (
    <section className="panel tablep" data-coach="strat-table"><table className="portfolio">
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
                {s.judgmentOnly > 0 && <span className="pill judge">판단 {s.judgmentOnly}</span>}</div></td>
              <td>{s.rivals.length ? s.rivals.map((o) => o.name).join(', ') : <span className="na">없음</span>}</td>
              <td>{s.area.next_decision || <span className="na">-</span>}</td>
              <td>{s.evidence === '확보' ? <span className="dot done">확보</span> : <span className="dot hollow">미확보</span>}</td>
            </tr>))}
        </tbody>)) : <tbody><tr><td colSpan={7} className="empty">업무영역이 없습니다. 오른쪽 위 '업무영역 등록'으로 시작합니다.</td></tr></tbody>}
    </table></section>
  );
}

// ── 조직별 ──────────────────────────────────────────────────────────────

function OrgView({ ctx }) {
  const { db, ui, setUi } = ctx;
  const orgs = [...db.orgs].sort((a, b) => (a.name || '').localeCompare(b.name || '', 'ko'));
  const cur = db.byId.get(ui.strat.org) || orgs[0] || null;
  if (!orgs.length) return <section className="panel"><p className="empty" style={{ padding: 24 }}>관련 조직이 없습니다. '조직 등록'으로 같이 일하거나 겹치는 조직을 적습니다.</p></section>;
  const rows = cur ? orgLookup(db, cur) : [];
  const areasCount = new Set(rows.map((r) => r.area.id)).size;
  return (
    <div className="split">
      <aside className="panel rail" aria-label="관련 조직">
        <div className="rh"><h2>관련 조직</h2></div>
        {orgs.map((o) => { const n = db.relations.filter((r) => r.org_id === o.id).length; return (
          <button type="button" key={o.id} className={'plain item ser' + (cur?.id === o.id ? ' on' : '')} aria-pressed={cur?.id === o.id} onClick={() => setUi({ strat: { ...ui.strat, org: o.id } })}>
            <span className="n">{o.name}</span><span className="m">{[o.parent, n ? '관계 ' + n + '건' : '관계 없음'].filter(Boolean).join(' · ')}</span>
          </button>); })}
      </aside>
      {cur && (
        <section className="panel">
          <header className="mhead"><div><h2>{orgLabel(cur)}</h2><p className="line"><span className="m">{[cur.parent, '업무영역 ' + areasCount + '곳'].filter(Boolean).join(' · ')}</span></p></div>
            <div className="toolbar"><button type="button" className="btn" onClick={() => ctx.edit(cur)}>고치기</button></div></header>
          <div className="tablep"><table>
            <colgroup><col style={{ width: '22%' }} /><col style={{ width: '14%' }} /><col style={{ width: '12%' }} /><col /><col style={{ width: '18%' }} /></colgroup>
            <thead><tr><th>업무영역</th><th>단계</th><th>관계</th><th>상대가 하는 일</th><th>근거</th></tr></thead>
            <tbody>{rows.length ? rows.map(({ relation: r, area, stage }) => (
              <tr key={r.id} className="click" onClick={() => ctx.edit(r)}>
                <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); setUi({ strat: { ...ui.strat, tab: 'map', area: area.id } }); }}>{area.name}</button></td>
                <td>{stage?.name || (r.stage_id ? <span className="na">단계 지워짐</span> : <span className="m">업무 전체</span>)}</td>
                <td><RelDot type={r.type} /></td>
                <td>{r.their_work || <span className="na">-</span>}</td>
                <td>{r.basis ? <span className={r.basis === BASIS_JUDGMENT ? 'pill judge' : 'm'}>{r.basis}</span> : <span className="na">근거 미정</span>}{r.checked_on && <div className="m">{fmtD(r.checked_on)} 확인</div>}</td>
              </tr>)) : <tr><td colSpan={5} className="empty">이 조직과 이어진 업무가 없습니다. 지도에서 '관계 추가'로 잇습니다.</td></tr>}</tbody>
          </table></div>
        </section>
      )}
    </div>
  );
}