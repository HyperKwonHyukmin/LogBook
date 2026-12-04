import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { api } from '../../api/client.js';
import Button from '../../components/ui/Button.jsx';
import EmptyState from '../../components/ui/EmptyState.jsx';
import { inputClass } from '../../components/ui/Field.jsx';
import { ErrorNote, Page, PageHeader } from '../../components/ui/Page.jsx';
import { RowsSkeleton } from '../../components/ui/Skeleton.jsx';
import { errorText } from '../../lib/labels.js';
import { reportLocatorLabel } from '../../lib/reportLocator.js';

/**
 * 79 — 관리 › 결론 초안(시범). 결론이 빈 자료의 보고서 발췌로 사내 AI 가 쓴 결론 한 줄과 주의점 초안을
 * 고쳐서 채택하거나 버린다. 채택하면 자료 고치기와 같은 길로 저장된다(감사, 버전 검사, 검토 서명 해제).
 * 초안은 서버 콘솔 `python -m app.cli conclusion-drafts` 가 만든다. 검토 시간은 카드를 처음 만진 때부터 정할 때까지.
 */
const DECIDED = { adopted: '그대로 채택', edited: '고쳐서 채택', rejected: '버림' };
const MAX = 300;
const PENDING = ['new', 'empty', 'deciding'];
// 서버 drafts.ground_caveats 의 reason
const DROP_REASON = {
  added_followup: '발췌에 없는 추가 검토 문구',
  low_overlap: '인용한 발췌와 겹치는 말이 적음',
  trimmed_followup: '추가 검토 꼬리만 자르고 앞부분은 주의점 칸에 남김',
  foreign_script: '한자(중국어)가 섞임',
};

export function summaryText(s) {
  if (!s || !s.total) return '';
  const c = s.counts || {};
  const parts = [`초안 ${s.total}건`, `정함 ${s.decided}건`];
  if (s.adopt_rate != null) parts.push(`채택률 ${Math.round(s.adopt_rate * 100)}%(그대로 ${c.adopted || 0}, 고쳐서 ${c.edited || 0}, 버림 ${c.rejected || 0})`);
  if (s.median_review_seconds != null) parts.push(`검토 시간 중앙값 ${Math.round(s.median_review_seconds)}초`);
  if (c.empty) parts.push(`근거 부족 ${c.empty}건`);
  return parts.join(', ');
}

/** 글 길이에 맞춰 늘어나는 입력 칸(고정 높이 h-8 이면 두 줄째부터 가려졌다, 2026-12-04 사용자 신고) */
function GrowArea({ value, onChange, minRows }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    if (el.scrollHeight > 0) el.style.height = `${el.scrollHeight + 2}px`;
  }, [value]);
  return (
    <textarea ref={ref} rows={minRows} value={value} onChange={(e) => onChange(e.target.value)}
      className={inputClass('mt-1 h-auto w-full resize-y py-1.5 text-body leading-relaxed')} />
  );
}

function Missing({ values }) {
  if (!values?.length) return null;
  return (
    <p className="mt-1 text-meta text-n-600" role="note">
      <span className="mr-1 rounded-sm bg-wait-bg px-1 text-wait">근거에서 못 찾음: {values.join(', ')}</span>
      인용한 발췌에 이 값이 없습니다. 원문을 확인하세요.
    </p>
  );
}

function DraftCard({ item, onDone }) {
  const pending = PENDING.includes(item.status);
  const [conclusion, setConclusion] = useState(item.conclusion_text || '');
  const [caveats, setCaveats] = useState(item.current_caveats || (item.caveats_text || []).join('\n'));
  const [busy, setBusy] = useState('');
  const tooLong = conclusion.length > MAX;   // 모델이 300자를 넘겨 쓴 초안은 줄여야 채택된다
  const [error, setError] = useState('');
  const started = useRef(null);
  const touch = () => { if (started.current == null) started.current = Date.now(); };
  const checks = Object.fromEntries((item.checks || []).map((c) => [c.line, c.missing]));
  const caveatMissing = (item.caveats_text || []).flatMap((_, i) => checks[i + 1] || []);
  const droppedConclusion = (item.dropped_text || []).some((d) => d.field === 'conclusion');

  async function decide(action) {
    setBusy(action); setError('');
    const seconds = started.current == null ? null : (Date.now() - started.current) / 1000;
    try {
      await api(`/admin/conclusion-drafts/${item.id}/decide`, { method: 'POST', body: {
        action, conclusion, caveats, version: item.version, review_seconds: seconds,
      } });
      onDone();
    } catch (err) {
      setError(errorText(err, '저장하지 못했습니다.'));
      setBusy('');
    }
  }

  return (
    <article className="rounded-lg border border-n-200 bg-white p-4" onPointerDownCapture={touch} onFocusCapture={touch}
      aria-label={item.title || item.entry_id}>
      <header className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <Link to={`/e/${item.entry_id}`} className="font-medium text-n-900 hover:text-brand">{item.title || '(지운 자료)'}</Link>
        <span className="font-mono text-meta text-n-500">{item.entry_id}</span>
        {item.stale && <span className="rounded-sm bg-wait-bg px-1.5 text-meta text-wait">옛 근거(보고서가 바뀜)</span>}
        {item.entry_status !== 'confirmed' && <span className="rounded bg-n-100 px-1.5 text-meta text-n-600">확정 자료 아님</span>}
        {!pending && <span className="ml-auto rounded bg-n-100 px-1.5 text-meta text-n-700">{DECIDED[item.status]}</span>}
      </header>
      {item.current_conclusion && pending && (
        <p className="mt-2 text-meta text-n-600">지금 결론: {item.current_conclusion} <span className="text-n-500">(채택하면 바뀝니다)</span></p>
      )}
      {pending ? (
        <div className="mt-3 space-y-3">
          <label className="block">
            <span className="text-meta font-medium text-n-700">결론 한 줄</span>
            {item.status === 'empty' && <span className="ml-2 text-meta text-n-500">{droppedConclusion
              ? 'AI 결론을 검사에서 뺐습니다(아래 이유). 직접 쓰거나 버리세요.'
              : 'AI 가 근거에서 결론을 찾지 못했습니다. 직접 쓰거나 버리세요.'}</span>}
            <GrowArea minRows={2} value={conclusion} onChange={setConclusion} />
            <span className={`text-meta ${tooLong ? 'text-err' : 'text-n-500'}`}>{conclusion.length}/{MAX}{tooLong ? ' 넘습니다. 줄여야 저장됩니다' : ''}</span>
            <Missing values={checks[0]} />
          </label>
          <label className="block">
            <span className="text-meta font-medium text-n-700">주의점</span>
            {item.current_caveats && <span className="ml-2 text-meta text-n-500">자료에 있던 주의점을 그대로 두었습니다. AI 초안은 아래 발췌 옆에 있습니다.</span>}
            <GrowArea minRows={3} value={caveats} onChange={setCaveats} />
            <Missing values={caveatMissing} />
          </label>
          {item.dropped_text?.length > 0 && (
            <details className="text-meta text-n-600">
              <summary className="cursor-pointer">검사에서 빼거나 자른 문장 {item.dropped_text.length}개</summary>
              <ul className="mt-1 list-disc pl-5">
                {item.dropped_text.map((d) => (
                  <li key={d.text}>{d.field === 'conclusion' ? '결론: ' : ''}{d.text} <span className="text-n-500">({DROP_REASON[d.reason] || d.reason})</span></li>
                ))}
              </ul>
            </details>
          )}
          {item.current_caveats && item.caveats_text?.length > 0 && (
            <ul className="list-disc pl-5 text-meta text-n-600">{item.caveats_text.map((c) => <li key={c}>AI 주의점: {c}</li>)}</ul>
          )}
          {error && <ErrorNote>{error}</ErrorNote>}
          <div className="flex gap-2">
            <Button size="sm" loading={busy === 'adopt'} disabled={!!busy || !conclusion.trim() || tooLong} onClick={() => decide('adopt')}>채택해 저장</Button>
            <Button size="sm" variant="secondary" loading={busy === 'reject'} disabled={!!busy} onClick={() => decide('reject')}>버리기</Button>
          </div>
        </div>
      ) : (
        <div className="mt-2 text-ui text-n-800">
          {item.final_conclusion && <p>{item.final_conclusion}</p>}
          <p className="mt-1 text-meta text-n-500">
            {item.decided_by}, {item.review_seconds != null ? `검토 ${Math.round(item.review_seconds)}초` : '검토 시간 없음'}
            {item.similarity != null && item.status === 'edited' ? `, 초안과 닮은 정도 ${Math.round(item.similarity * 100)}%` : ''}
          </p>
          {item.status === 'edited' && <p className="mt-1 text-meta text-n-500">AI 초안: {item.conclusion_text}</p>}
        </div>
      )}
      <details className="mt-3">
        <summary className="cursor-pointer text-meta text-n-600">근거 발췌 {item.excerpts.length}개(인용 {item.excerpts.filter((x) => x.cited).length}개)</summary>
        <ol className="mt-2 space-y-2">
          {item.excerpts.map((x) => (
            <li key={x.id} className={`rounded border p-2 text-meta ${x.cited ? 'border-brand/40' : 'border-n-200 text-n-500'}`}>
              <div className="font-medium text-n-700">[{x.id}] {x.name}, {reportLocatorLabel(x.locator)}{x.cited ? '' : ' (인용 안 함)'}</div>
              <p className="mt-1 whitespace-pre-wrap">{x.text}</p>
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}

export default function ConclusionDraftsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [show, setShow] = useState('pending');

  function load() {
    setError('');
    api('/admin/conclusion-drafts')
      .then(setData)
      .catch((err) => { setError(errorText(err, '결론 초안을 불러오지 못했습니다.')); setData({ items: [] }); });
  }
  useEffect(load, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const items = data?.items || [];
  const pending = items.filter((i) => PENDING.includes(i.status));
  const decided = items.filter((i) => !PENDING.includes(i.status));
  const list = show === 'pending' ? pending : decided;

  return (
    <Page className="max-w-[960px]">
      <PageHeader title="결론 초안(시범)"
        description="결론이 빈 자료의 보고서 발췌로 사내 AI 가 쓴 결론 한 줄과 주의점 초안입니다. 고쳐서 채택하면 그 자료에 저장되고, 버리면 기록만 남습니다. 숫자와 재질 기호는 인용한 발췌와 대조해 못 찾은 값을 알려 줍니다(정확하다는 확인은 아닙니다)." />
      {error && <ErrorNote className="mb-4" action={<Button size="sm" variant="secondary" onClick={load}>다시 시도</Button>}>{error}</ErrorNote>}
      {data === null && <RowsSkeleton rows={3} label="결론 초안을 불러오는 중" />}
      {data && data.available === false && <ErrorNote className="mb-4">초안 저장소를 열 수 없습니다. 서버 로그를 확인하세요.</ErrorNote>}
      {data && items.length === 0 && !error && (
        <EmptyState icon={Sparkles} title="아직 초안이 없습니다">서버 콘솔에서 python -m app.cli conclusion-drafts --limit 20 을 실행하면 결론이 빈 자료의 초안이 생깁니다.</EmptyState>
      )}
      {items.length > 0 && (
        <>
          <p className="mb-3 text-ui text-n-700">{summaryText(data.summary)}</p>
          <div className="mb-4 flex gap-2" role="group" aria-label="보기">
            <Button size="sm" variant={show === 'pending' ? 'primary' : 'secondary'} aria-pressed={show === 'pending'} onClick={() => setShow('pending')}>정할 것 {pending.length}</Button>
            <Button size="sm" variant={show === 'decided' ? 'primary' : 'secondary'} aria-pressed={show === 'decided'} onClick={() => setShow('decided')}>정한 것 {decided.length}</Button>
          </div>
          <div className="space-y-4">
            {list.map((it) => <DraftCard key={it.id} item={it} onDone={load} />)}
            {list.length === 0 && <p className="text-ui text-n-500">{show === 'pending' ? '정할 초안이 없습니다.' : '아직 정한 초안이 없습니다.'}</p>}
          </div>
        </>
      )}
    </Page>
  );
}
