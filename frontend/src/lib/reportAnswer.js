/**
 * 근거 요약(RAG) 답변 글을 화면용 구조로 나눈다(2026-12-03 — 줄글 그대로 찍어 읽기 어렵던 것).
 * 모델(qwen2.5)은 형식을 정해 줘도 '1. 목적:', '## 목적', '목적: …' 처럼 제각각 쓰므로 여러 모양을 받는다.
 * - 제목 줄 → 구역, '-'·'1.' 줄 → 항목, 그 밖의 줄 → 문단 항목
 * - 대괄호 안의 S번호([S1], [S5, S6, S9])는 글에서 빼고 항목의 출처 목록으로 옮긴다(서버 reports.cited_ids 와 같은 규칙:
 *   한두 자리만 — [S355] 같은 강재 기호는 출처가 아니다)
 * - 출처가 없는 머리말·맺음말('다음과 같습니다', '이 요약은 … 발췌문 …')은 버린다. 출처가 붙은 줄은 버리지 않는다.
 */
const BRACKET = /\[([^[\]]{1,80})\]/g;
const SOURCE_ID = /(?<![A-Za-z0-9])S(\d{1,2})(?!\d)/g;
const BULLET = /^(?:[-*•·]|\d{1,2}[.)])\s+/;
const FILLER = [/다음과 같습니다[.:：]?$/, /^(?:이|위|본)\s*(?:요약|답변)은/, /발췌문을?\s*(?:기반|근거|바탕)/];

export function splitRefs(line) {
  const refs = [];
  const text = String(line).replace(BRACKET, (whole, inner) => {
    const ids = [...inner.matchAll(SOURCE_ID)].map((m) => `S${Number(m[1])}`);
    if (!ids.length) return whole;
    refs.push(...ids);
    return '';
  });
  return { text: tidy(text), refs: [...new Set(refs)] };
}

function tidy(s) {
  return s.replace(/\*\*/g, '').replace(/\s+([.,;:])/g, '$1').replace(/\s{2,}/g, ' ').trim();
}

/** 제목 줄이면 { title, rest } — '## 목적', '1. 목적:', '**목적**', '목적: 본문 [S1]' */
function headingOf(line) {
  const md = /^#{1,6}\s*(.+)$/.exec(line);
  if (md) return { title: tidy(md[1]).replace(/[:：]$/, ''), rest: '' };
  const numbered = /^\d{1,2}[.)]\s*/.test(line);
  const body = line.replace(/^\d{1,2}[.)]\s*/, '');
  const bold = /^\*\*([^*]{1,20})\*\*\s*[:：]?\s*(.*)$/.exec(body);
  if (bold) return { title: tidy(bold[1]).replace(/[:：]$/, ''), rest: bold[2] };
  const label = /^([^:：[\]]{1,15})[:：]\s*(.*)$/.exec(body);
  if (label && (numbered || !BULLET.test(line))) return { title: tidy(label[1]), rest: label[2] };
  return null;
}

/** → [{ title: string|null, line, items: [{ text, refs, bullet, line }] }] — line = 답의 줄 번호(0부터, 서버 숫자 대조 checks 와 같은 기준) */
export function parseAnswer(answer) {
  const sections = [{ title: null, line: -1, items: [] }];
  let lineNo = -1;
  const add = (raw, bullet) => {
    const { text, refs } = splitRefs(raw);
    if (!text && !refs.length) return;
    if (!refs.length && FILLER.some((re) => re.test(text))) return;
    if (!text) {   // 출처만 따로 한 줄 — 바로 앞 항목에 붙인다
      const last = sections.at(-1).items.at(-1);
      if (last) last.refs = [...new Set([...last.refs, ...refs])];
      return;
    }
    sections.at(-1).items.push({ text, refs, bullet, line: lineNo });
  };
  for (const [i, rawLine] of String(answer || '').split(/\r?\n/).entries()) {
    lineNo = i;
    const line = rawLine.trim();
    if (!line) continue;
    const isBullet = /^[-*•·]\s+/.test(line);
    const head = isBullet ? null : headingOf(line);
    if (head && head.title) {
      sections.push({ title: head.title, line: i, items: [] });
      if (head.rest) add(head.rest, false);
      continue;
    }
    if (BULLET.test(line)) add(line.replace(BULLET, ''), true);
    else add(line, false);
  }
  return sections.filter((s) => s.items.length);
}
