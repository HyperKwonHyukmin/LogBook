import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { parseAnswer } from '../../lib/reportAnswer.js';
import { reportLocatorLabel } from '../../lib/reportLocator.js';

/** 칩에 쓸 짧은 위치('3쪽', '슬라이드 4') — ' · 이미지 본문' 같은 꼬리는 발췌 목록에서만 보인다. */
const shortLabel = (c) => reportLocatorLabel(c.locator).split(' · ')[0];

/**
 * 근거 요약 답변(2026-12-03). 구역 제목 + 항목 목록으로 보이고, 출처는 항목 끝의 쪽 칩이다.
 * 칩을 누르면 아래 '근거 발췌'가 열리고 그 발췌가 펼쳐진다. 발췌는 OCR 원문이라 처음엔 접어 둔다.
 */
export default function SummaryAnswer({ answer, citations = [], checks = [] }) {
  const sections = useMemo(() => parseAnswer(answer), [answer]);
  // 36 D — 서버가 줄마다 '인용한 발췌에서 못 찾은 숫자와 재질 기호'를 준다(정확성 인증이 아니다)
  const missingByLine = useMemo(() => new Map((checks || []).map((c) => [c.line, c.missing])), [checks]);
  const anyMissing = (checks || []).some((c) => c.missing?.length);
  const byId = useMemo(() => new Map(citations.map((c) => [c.id, c])), [citations]);
  const multiFile = new Set(citations.map((c) => c.file_id)).size > 1;
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(() => new Set());
  const listRef = useRef(null);
  const [focusId, setFocusId] = useState(null);

  useEffect(() => {
    if (!focusId) return;
    listRef.current?.querySelector(`[data-source="${focusId}"]`)?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }, [focusId]);

  function show(ids) {
    setOpen(true);
    setActive(new Set(ids));
    setFocusId(ids[0]);
  }
  function toggle(id) {
    setActive((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  }

  return (
    <div className="space-y-3">
      <div className="space-y-3 rounded-md bg-n-50 px-3.5 py-3">
        {sections.map((s, i) => (
          <section key={i} aria-label={s.title || '요약'}>
            {s.title && <h4 className="mb-1 text-ui font-semibold text-n-900">{s.title}<Missing values={missingByLine.get(s.line)} /></h4>}
            <ul className="space-y-1">
              {s.items.map((it, j) => (
                <li key={j} className={`text-ui leading-relaxed text-n-800 ${s.title || it.bullet ? 'relative pl-3.5 before:absolute before:left-0.5 before:top-[0.6em] before:h-1 before:w-1 before:rounded-full before:bg-n-400' : ''}`}>
                  {it.text}
                  <Refs ids={it.refs} byId={byId} onShow={show} />
                  <Missing values={missingByLine.get(it.line)} />
                </li>
              ))}
            </ul>
          </section>
        ))}
        {anyMissing && (
          <p className="border-t border-n-200 pt-2 text-meta text-n-600">
            <span className="mr-1 rounded-sm bg-wait-bg px-1 text-wait">근거에서 못 찾음</span>
            표시는 그 문장이 인용한 발췌에 같은 숫자나 재질 기호가 없다는 뜻입니다. 원문에서 확인하세요.
          </p>
        )}
      </div>
      {citations.length > 0 && (
        <div>
          <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
                  className="inline-flex items-center gap-1 rounded-sm text-meta font-medium text-n-600 hover:text-n-900">
            {open ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
            근거 발췌 <span className="font-mono">{citations.length}</span>개
          </button>
          {open && (
            <ul ref={listRef} aria-label="요약 근거" className="mt-2 space-y-1.5">
              {citations.map((c) => {
                const on = active.has(c.id);
                return (
                  <li key={c.id} data-source={c.id}
                      className={`rounded-md border px-3 py-2 transition-colors ${on ? 'border-brand-ring bg-brand-subtle' : 'border-n-200'}`}>
                    <button type="button" aria-expanded={on} onClick={() => toggle(c.id)} title={c.locator}
                            className="flex w-full items-center gap-2 text-left text-meta font-medium text-n-700">
                      <span className="shrink-0">{reportLocatorLabel(c.locator)}</span>
                      {multiFile && <span className="min-w-0 truncate font-normal text-n-500">{c.name}</span>}
                    </button>
                    <p className={`mt-1 text-meta leading-relaxed text-n-600 ${on ? '' : 'line-clamp-2'}`}>{c.text}</p>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

/** 인용한 발췌에서 못 찾은 값 — 틀렸다는 판정이 아니라 원문을 확인하라는 표시. */
function Missing({ values }) {
  if (!values?.length) return null;
  return (
    <span className="ml-1.5 inline-block rounded-sm bg-wait-bg px-1.5 align-[1px] text-[11px] leading-[18px] text-wait"
          title="이 문장이 인용한 발췌에 이 값이 없습니다. 원문에서 확인하세요.">
      근거에서 못 찾음: {values.join(', ')}
    </span>
  );
}

/** 항목 끝 출처 칩 — 같은 쪽(본문과 이미지 본문)은 칩 하나로 묶는다. */
function Refs({ ids, byId, onShow }) {
  const groups = [];
  for (const id of ids) {
    const c = byId.get(id);
    if (!c) continue;
    const label = shortLabel(c);
    const g = groups.find((x) => x.label === label);
    if (g) g.ids.push(id); else groups.push({ label, ids: [id] });
  }
  if (!groups.length) return null;
  return (
    <span className="ml-1.5 inline-flex flex-wrap gap-1 align-[1px]">
      {groups.map((g) => (
        <button key={g.label} type="button" onClick={() => onShow(g.ids)} aria-label={`근거 ${g.label} 보기`}
                className="rounded-sm bg-n-0 px-1.5 text-[11px] leading-[18px] text-n-600 ring-1 ring-n-200 hover:bg-brand-subtle hover:text-brand hover:ring-brand-ring">
          {g.label}
        </button>
      ))}
    </span>
  );
}
