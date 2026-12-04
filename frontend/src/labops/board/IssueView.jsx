// 현업: 설계부 요청·실무에서 생긴 문제(트러블슈팅) 기록. 회의 할 일(action)과 따로 둔다.
// 해결해도 기록은 남고, 다시 볼 날로 다시 떠오르며, 갈라져 나온 문제는 parent_id 로 잇는다.
import { useState } from 'react';
import { ISSUE_KINDS, filterIssues, issueChain, issueCounts, issueTimeline, isIssueOpen } from './opsFilters.js';
import { fmtD } from './format';
import { Dot, Due, Missing, Sec, Who } from './parts';
import { RangeSelect } from './views';

const STATE = { 접수: ['hollow', '#64748b'], '대응 중': ['', '#004080'], 보류: ['', '#64748b'], 해결: ['done', ''] };
export const IssueDot = ({ status }) => { const [c, col] = STATE[status] || STATE.접수; return <Dot cls={c} color={col}>{status || '접수'}</Dot>; };

/** '선체설계1부 · S1203 호선 해치커버' */
export function issueWhere(db, x) {
  return [db.byId.get(x.org_id)?.name, x.target].filter(Boolean).join(' · ') || '요청처 없음';
}

/** 다음에 볼 날: 열린 문제는 답할 기한, 해결한 문제는 다시 볼 날. */
function NextDate({ x, today, edit }) {
  if (isIssueOpen(x)) return x.due ? <><Due s={x.due} today={today} /><div className="m">답할 기한</div></> : <span className="na">기한 없음</span>;
  if (x.follow_on) return <><Due s={x.follow_on} today={today} /><div className="m">다시 볼 날</div></>;
  return <Missing label="다시 볼 날 없음" hint="눌러서 다시 확인할 날 정하기" onClick={() => edit(x, 'follow_on')} />;
}

/** 대시보드의 한 줄. */
export function IssueRow({ db, x, today, open, follow }) {
  const kids = db.issues.filter((y) => y.parent_id === x.id).length;
  return (
    <li className="row" onClick={() => open(x.id)}>
      <div className="main"><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); open(x.id); }}>{x.title}</button>
        <div className="m"><IssueDot status={x.status} /><span className="sep"> · </span>{issueWhere(db, x)}{x.parent_id && ' · 이어진 문제'}{kids > 0 && ' · 이어진 문제 ' + kids + '건'}</div></div>
      <div className="when">{follow
        ? <><Due s={x.follow_on} today={today} /><div className="m">{x.follow_note || '다시 볼 날'}</div></>
        : x.due ? <><Due s={x.due} today={today} /><div className="m">답할 기한</div></> : <span className="na">{fmtD(x.received_on)} 접수</span>}</div>
    </li>
  );
}

export function IssueView({ ctx }) {
  const { db, today, range, ui, setUi } = ctx;
  const f = ui.iss || { kind: 'open', q: '' };
  const set = (patch) => setUi({ iss: { ...f, ...patch } });
  const counts = issueCounts(db, { today, days: range });
  const list = filterIssues(db, { kind: f.kind, today, days: range, q: f.q });
  return (
    <div className="limit">
      <div className="pagehead"><h1>현업</h1><button type="button" className="btn primary" data-coach="iss-add" onClick={() => ctx.add('issue')}>문제 적기</button></div>
      <p className="pagesub">설계부 요청이나 실무에서 생긴 문제를 접수부터 해결까지 적습니다. 해결해도 기록은 남고, '다시 볼 날'을 정하면 그날 다시 떠오릅니다. 갈라져 나온 문제는 '이어진 문제'로 잇습니다.</p>
      <div className="filters">
        <div className="chips" role="group" aria-label="거르기" data-coach="iss-chips">
          {Object.keys(ISSUE_KINDS).map((k) => (
            <button type="button" key={k} className="chip" aria-pressed={f.kind === k} onClick={() => set({ kind: k })}>{ISSUE_KINDS[k].label}<b>{counts[k]}</b></button>))}
        </div>
        <div className="tools">
          <input type="search" className="search" aria-label="현업 찾기" placeholder="찾기: 증상, 원인, 호선, 조직" value={f.q} onChange={(e) => set({ q: e.target.value })} />
          {f.kind === 'follow' && <RangeSelect ctx={ctx} label="다시 볼 날 기준" />}
        </div>
      </div>
      <section className="panel tablep"><table className="issues">
        <colgroup><col className="c-date" /><col /><col className="c-state" /><col className="c-who" /><col className="c-next" /><col className="c-log" /></colgroup>
        <thead><tr><th>접수일</th><th>문제</th><th>상태</th><th>담당</th><th>다음 확인</th><th className="num">경과</th></tr></thead>
        <tbody>{list.length ? list.map((x, i) => {
          const { before, after } = issueChain(db, x);
          return (
            <tr key={x.id} className={'click' + (isIssueOpen(x) ? '' : ' solved')} data-coach={i === 0 ? 'iss-row' : undefined} onClick={() => ctx.openIssue(x.id)}>
              <td>{x.received_on ? fmtD(x.received_on) : <span className="na">-</span>}</td>
              <td><button type="button" className="rowbtn" onClick={(e) => { e.stopPropagation(); ctx.openIssue(x.id); }}>{x.title}</button>
                <div className="m">{issueWhere(db, x)}{before.length > 0 && <span className="chainmark">앞선 문제에서 이어짐</span>}{after.length > 0 && <span className="chainmark">이어진 문제 {after.length}건</span>}</div></td>
              <td><IssueDot status={x.status} /></td>
              <td><Who db={db} id={x.owner_person_id} onMissing={() => ctx.edit(x, 'owner_person_id')} /></td>
              <td><NextDate x={x} today={today} edit={ctx.edit} /></td>
              <td className="num">{(x.log || []).length || <span className="na">-</span>}</td>
            </tr>);
        }) : <tr><td colSpan={6} className="empty">{f.q ? "'" + f.q + "'이(가) 들어간 문제가 없습니다." : f.kind === 'open' ? '열린 문제가 없습니다. 문제 적기로 새 요청을 적습니다.' : f.kind === 'follow' ? range + '일 안에 다시 볼 문제가 없습니다.' : '없습니다.'}</td></tr>}</tbody>
      </table></section>
    </div>
  );
}

function LogForm({ onAdd, today }) {
  const [text, setText] = useState('');
  const [on, setOn] = useState(today);
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (e.nativeEvent?.isComposing || !text.trim() || busy) return;
    setBusy(true);
    try { await onAdd({ on: on || today, text: text.trim() }); setText(''); } finally { setBusy(false); }
  };
  return (
    <form className="logform" onSubmit={submit}>
      <input type="date" aria-label="경과 날짜" value={on} onChange={(e) => setOn(e.target.value)} />
      <input type="text" aria-label="경과 내용" placeholder="예: 요청자와 통화, 모델 받아 재현함" value={text} onChange={(e) => setText(e.target.value)} />
      <button type="submit" className="btn sm" disabled={busy || !text.trim()}>{busy ? '적는 중…' : '경과 적기'}</button>
    </form>
  );
}

function Para({ text, label, hint, onMissing }) {
  return text ? <p className="para">{text}</p> : <Missing label={label} hint={hint} onClick={onMissing} />;
}

/** 서랍 본문. */
export function IssueDetail({ ctx, x }) {
  const { db, today } = ctx;
  const { before, after } = issueChain(db, x);
  const line = issueTimeline(x);
  const tasks = (x.task_ids || []).map((id) => db.byId.get(id)).filter(Boolean);
  const chainRow = (y, tag) => (
    <li key={y.id} className="row" onClick={() => ctx.openIssue(y.id)}>
      <div className="main"><button type="button" className="rowbtn">{y.title}</button><div className="m">{tag} · {issueWhere(db, y)}</div></div>
      <div className="when"><IssueDot status={y.status} /><div className="m">{fmtD(y.received_on)} 접수</div></div>
    </li>);
  return (
    <>
      <dl className="kv">
        <dt>요청</dt><dd>{db.byId.get(x.org_id)?.name || <span className="na">요청처 없음</span>}{x.requester && ' · ' + x.requester}</dd>
        <dt>대상</dt><dd>{x.target || <span className="na">-</span>}</dd>
        <dt>담당</dt><dd><Who db={db} id={x.owner_person_id} onMissing={() => ctx.edit(x, 'owner_person_id')} /></dd>
        <dt>접수일</dt><dd>{x.received_on ? fmtD(x.received_on) : <span className="na">-</span>}</dd>
        {isIssueOpen(x) && <><dt>답할 기한</dt><dd>{x.due ? <Due s={x.due} today={today} /> : <span className="na">없음</span>}</dd></>}
        <dt>다시 볼 날</dt><dd>{x.follow_on ? <><Due s={x.follow_on} today={today} />{x.follow_note && <div className="m">{x.follow_note}</div>}</>
          : <Missing label="정하지 않음" hint="눌러서 다시 확인할 날 정하기" onClick={() => ctx.edit(x, 'follow_on')} />}</dd>
        {tasks.length > 0 && <><dt>관련 기술</dt><dd>{tasks.map((t, i) => <span key={t.id}>{i > 0 && ', '}<button type="button" className="link" onClick={() => ctx.openTask(t.id)}>{t.title}</button></span>)}</dd></>}
      </dl>
      <Sec title="증상과 요청"><Para text={x.symptom} label="증상 미입력" hint="눌러서 증상 적기" onMissing={() => ctx.edit(x, 'symptom')} /></Sec>
      <Sec title="원인"><Para text={x.cause} label="원인 미입력" hint="눌러서 원인 적기" onMissing={() => ctx.edit(x, 'cause')} /></Sec>
      <Sec title="해결 방법"><Para text={x.resolution} label="해결 방법 미입력" hint="눌러서 해결 방법 적기" onMissing={() => ctx.edit(x, 'resolution')} /></Sec>
      <Sec title="경과" count={line.length ? line.length + '건' : ''}>
        <ol className="timeline">{line.length ? line.map((r, i) => (
          <li key={i} className={r.type}><span className="d">{fmtD(r.on)}</span><span className="t">{r.text}</span></li>))
          : <li className="m">아직 적은 경과가 없습니다.</li>}</ol>
        <LogForm today={today} onAdd={(entry) => ctx.addIssueLog(x, entry)} />
      </Sec>
      <Sec title="이어진 문제" count={before.length + after.length ? before.length + after.length + '건' : ''}
        tool={<button type="button" className="btn sm" onClick={() => ctx.addIssueChild(x)}>+ 이어진 문제 적기</button>}>
        {before.length + after.length ? <ul className="rows two">
          {[...before].reverse().map((y) => chainRow(y, '앞선 문제'))}
          {after.map((y) => chainRow(y, '여기서 이어짐'))}
        </ul> : <p className="empty">해결 뒤 새로 생긴 문제나 갈라져 나온 문제는 여기서 이어 적습니다.</p>}
      </Sec>
    </>
  );
}

