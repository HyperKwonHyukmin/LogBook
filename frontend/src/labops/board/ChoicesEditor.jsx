// 설정 › 고르기 목록: 업무영역 묶음, 목표 위치, 관계 종류를 직접 고친다(근거 구분은 2026-12-04 화면에서 뺐다).
// 이름을 바꾸면 그 값을 쓰는 기록도 같이 바뀐다. 빼도 이미 그 값을 쓰는 기록은 그대로다(고칠 때 목록 밖 값으로 보임).
import { useState } from 'react';
import { CHOICE_KEYS, choiceUse, choices } from './opsFilters.js';

function ChoiceList({ ctx, k, notify }) {
  const def = CHOICE_KEYS[k];
  const saved = choices(ctx.db, k);
  const [items, setItems] = useState(null);       // null = 고치는 중 아님
  const [add, setAdd] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const list = items || saved;
  const editing = !!items;
  const start = () => { setItems(saved.map((name) => ({ name, from: name }))); setErr(''); };
  const cancel = () => { setItems(null); setAdd(''); setErr(''); };
  const set = (i, name) => setItems(items.map((x, j) => (j === i ? { ...x, name } : x)));
  const move = (i, d) => { const next = [...items]; const [x] = next.splice(i, 1); next.splice(i + d, 0, x); setItems(next); };
  const remove = (i) => setItems(items.filter((_, j) => j !== i));
  const append = () => { const n = add.trim(); if (!n) return; if (items.some((x) => x.name.trim() === n)) { setErr("'" + n + "' 은 이미 있습니다."); return; } setItems([...items, { name: n, from: null }]); setAdd(''); setErr(''); };
  const save = async () => {
    const names = items.map((x) => x.name.trim());
    if (names.some((n) => !n)) { setErr('빈 이름이 있습니다.'); return; }
    if (new Set(names).size !== names.length) { setErr('같은 이름이 두 번 있습니다.'); return; }
    const ren = items.filter((x) => x.from && x.from !== x.name.trim()).map((x) => [k, x.from, x.name.trim()]);
    setBusy(true); setErr('');
    try {
      const changed = await ctx.saveChoices({ [k]: names }, ren);
      setItems(null);
      notify(def.label + ' 목록을 저장했습니다.' + (changed ? ' 바꾼 이름을 쓰던 기록 ' + changed + '건도 고쳤습니다.' : ''));
    } catch (e) { setErr(e?.message || '저장하지 못했습니다.'); } finally { setBusy(false); }
  };
  return (
    <div className="choicelist">
      <div className="choicehead"><h3>{def.label}</h3>
        {!editing && <button type="button" className="textbtn" onClick={start}>고치기</button>}</div>
      {!editing ? (
        <p className="choiceview">{saved.map((n) => <span key={n} className="pill plain">{n}</span>)}</p>
      ) : (
        <>
          <ul className="choiceedit">{list.map((x, i) => {
            const fixed = def.fixed.includes(x.from);
            const used = x.from ? choiceUse(ctx.db, k, x.from) : 0;
            return (
              <li key={(x.from || 'new') + i}>
                <input type="text" aria-label={(i + 1) + '번 항목 이름'} value={x.name} disabled={fixed} onChange={(e) => set(i, e.target.value)} />
                <span className="m">{fixed ? '고정' : used ? used + '건 사용' : ''}</span>
                <button type="button" className="btn sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="위로">↑</button>
                <button type="button" className="btn sm" disabled={i === list.length - 1} onClick={() => move(i, 1)} aria-label="아래로">↓</button>
                <button type="button" className="btn sm danger" disabled={fixed} onClick={() => remove(i)}
                  title={used ? '빼도 이미 쓰는 ' + used + '건은 값이 그대로 남습니다' : ''}>빼기</button>
              </li>);
          })}</ul>
          <div className="choiceadd">
            <input type="text" aria-label={def.label + ' 새 항목'} placeholder="새 항목 이름" value={add} onChange={(e) => setAdd(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); append(); } }} />
            <button type="button" className="btn sm" onClick={append}>더하기</button>
          </div>
          {def.fixed.length > 0 && <p className="hint">고정 항목은 화면 규칙(색, 경쟁 집계, 미확인 표시)이 기대고 있어 빼거나 이름을 바꿀 수 없습니다. 새 항목은 더할 수 있습니다.</p>}
          <div className="err" role="alert">{err}</div>
          <div className="choicefoot"><button type="button" className="btn" onClick={cancel} disabled={busy}>취소</button>
            <button type="button" className="btn primary" onClick={save} disabled={busy}>{busy ? '저장하는 중…' : '저장'}</button></div>
        </>
      )}
    </div>
  );
}

const SHOWN = Object.keys(CHOICE_KEYS).filter((k) => k !== 'basis');

export default function ChoicesEditor({ ctx, notify }) {
  return (
    <div className="setblock">
      <h2>고르기 목록</h2>
      <p className="m">업무영역과 관계의 고르기 칸에 나오는 항목입니다. 고치기 창에서 '+ 새 항목 만들기'로 바로 더할 수도 있습니다. 이름을 바꾸면 그 값을 쓰던 기록도 함께 바뀝니다.</p>
      {SHOWN.map((k) => <ChoiceList key={k} ctx={ctx} k={k} notify={notify} />)}
    </div>
  );
}
