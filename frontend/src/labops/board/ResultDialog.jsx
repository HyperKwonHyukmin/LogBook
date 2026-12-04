// 회의 결과 입력: 안건마다 결정 한 줄 + 할 일 여러 줄, 맨 아래 회의 요약. 한 번에 저장한다.
// 저장 = 결정·조치 기록을 새로 만들고, 회차를 '완료'로 바꾼다(요약 포함).
import { useEffect, useState } from 'react';
import { agendasOf, currentDecisions } from './opsFilters.js';
import { fmtD } from './format';
import { meetingName } from './parts';
import { newId } from './uuid.js';

const newRow = () => ({ key: newId(), text: '', owner: '', due: '', report: false });

export default function ResultDialog({ db, meeting, onClose, onSave }) {
  const ags = agendasOf(db, meeting);
  const live = new Set(currentDecisions(db).map((d) => d.id));
  const [blocks, setBlocks] = useState(() => (ags.length ? ags : [{ id: null, title: '' }]).map((a) => ({
    agenda: a, title: a.title || '', decision: '', reason: '', rows: [newRow()],
    existing: a.id ? db.decisions.filter((d) => d.agenda_id === a.id && live.has(d.id)) : [],
  })));
  const [summary, setSummary] = useState(meeting.summary || '');
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const setBlock = (i, patch) => setBlocks((bs) => bs.map((b, k) => (k === i ? { ...b, ...patch } : b)));
  const setRow = (i, j, patch) => setBlocks((bs) => bs.map((b, k) => (k === i ? { ...b, rows: b.rows.map((r, m) => (m === j ? { ...r, ...patch } : r)) } : b)));

  const submit = async (e) => {
    e.preventDefault();
    if (e.nativeEvent?.isComposing) return;
    const bad = blocks.findIndex((b) => !b.agenda.id && (b.decision.trim() || b.rows.some((r) => r.text.trim())) && !b.title.trim());
    if (bad >= 0) { setErr('안건이 없는 회의입니다. 다룬 주제를 한 줄 적어 주세요.'); return; }
    setBusy(true); setErr('');
    try {
      await onSave({ blocks, summary: summary.trim() || null, file });
    } catch (ex) { setErr(ex?.message || '저장하지 못했습니다.'); setBusy(false); }
  };

  return (
    <div className="modalwrap" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="modal wide" role="dialog" aria-modal="true" aria-labelledby="restitle" onSubmit={submit} noValidate>
        <div className="dh"><h2 id="restitle">회의 결과 입력 · {meetingName(db, meeting)} {fmtD(meeting.starts_at)}</h2>
          <button type="button" className="btn sm ghostnavy" onClick={onClose}>닫기</button></div>
        <div className="formbody">
          <p className="m">안건마다 <b>정한 것</b>과 <b>할 일(누가, 언제까지)</b>을 적습니다. 빈 칸은 저장하지 않습니다.</p>
          {blocks.map((b, i) => (
            <section className="resblock" key={b.agenda.id || 'new'}>
              {b.agenda.id ? <h3>{i + 1}. {b.agenda.title}</h3> : (
                <div className="frow"><label htmlFor="res-title">다룬 주제</label>
                  <input id="res-title" type="text" value={b.title} onChange={(e) => setBlock(i, { title: e.target.value })} placeholder="예: 권상 표준화 진행 상황" /></div>
              )}
              {b.existing.map((d) => <p key={d.id} className="decision"><span className="lbl">이미 적은 결정</span>{d.text}</p>)}
              <div className="frow"><label htmlFor={'res-d-' + i}>정한 것</label>
                <textarea id={'res-d-' + i} rows={2} value={b.decision} onChange={(e) => setBlock(i, { decision: e.target.value })} placeholder={b.existing.length ? '더 정한 것이 있으면' : '예: 시험 블록을 3개로 넓혀 다시 비교한다'} /></div>
              {b.decision.trim() && <div className="frow"><label htmlFor={'res-r-' + i}>이유</label>
                <input id={'res-r-' + i} type="text" value={b.reason} onChange={(e) => setBlock(i, { reason: e.target.value })} /></div>}
              <div className="frow"><label>할 일</label>
                <div className="resrows">
                  {b.rows.map((r, j) => (
                    <div className="resrow" key={r.key}>
                      <input type="text" aria-label="할 일" placeholder="할 일" value={r.text} onChange={(e) => setRow(i, j, { text: e.target.value })} />
                      <select aria-label="담당" value={r.owner} onChange={(e) => setRow(i, j, { owner: e.target.value })}>
                        <option value="">담당 미정</option>{db.people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                      </select>
                      <input type="date" aria-label="기한" value={r.due} onChange={(e) => setRow(i, j, { due: e.target.value })} />
                      <label className="check"><input type="checkbox" checked={r.report} onChange={(e) => setRow(i, j, { report: e.target.checked })} /> 회신 필요</label>
                      {b.rows.length > 1 && <button type="button" className="btn sm" aria-label="이 줄 빼기" onClick={() => setBlock(i, { rows: b.rows.filter((_, m) => m !== j) })}>빼기</button>}
                    </div>
                  ))}
                  <button type="button" className="textbtn" onClick={() => setBlock(i, { rows: [...b.rows, newRow()] })}>+ 할 일 더하기</button>
                </div></div>
            </section>
          ))}
          <div className="frow"><label htmlFor="res-sum">회의 요약</label>
            <textarea id="res-sum" rows={3} value={summary} onChange={(e) => setSummary(e.target.value)} /></div>
          <div className="frow"><label htmlFor="res-file">실제로 발표한 자료(제출본)</label>
            <input id="res-file" type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            <p className="hint">선택. 이 회차에 고정되어, 나중에 최신본을 바꿔도 지난 회의에서는 이 파일이 열립니다. 50MB까지.</p></div>
          <p className="hint">저장하면 이 회의는 '완료'가 됩니다. 담당이나 기한을 비운 할 일은 홈의 '담당이나 기한 미정'에 남습니다.</p>
        </div>
        <div className="formfoot"><div className="err" role="alert">{err}</div>
          <button type="button" className="btn" onClick={onClose}>취소</button>
          <button type="submit" className="btn primary" disabled={busy}>{busy ? '저장하는 중…' : '결과 저장'}</button></div>
      </form>
    </div>
  );
}
