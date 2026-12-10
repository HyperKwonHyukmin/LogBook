/**
 * 70 업데이트 안내(Update Note) — 공유 주소, 달 묶음, 새 안내 표시.
 * 내용은 서버 app/update_notes/notes.json(GET /api/update-notes). 글은 메인 페이지 공개 페이지(80 /lbupdates, 로그인 없음,
 * backend/app/portal/lb_updates.py)가 그린다(2026-12-07). 앱에는 안 본 안내 숫자와 관리 화면 목록만 남는다.
 */
export const SEEN_KEY = 'logbook_update_notes_seen';
/** 본 기록이 바뀌면 같은 탭의 계정 메뉴가 새 글 수를 다시 센다. */
export const SEEN_EVENT = 'logbook:update-notes-seen';

/** 앱 안 경로 — 공개 페이지로 넘기는 화면(옛 공유 주소도 이 경로라 그대로 열린다). */
export const notePath = (id) => (id ? `/update-notes/${encodeURIComponent(id)}` : '/update-notes');

/**
 * 공개 페이지 주소. 메인 페이지(80번)는 LogBook(9095)과 같은 이름의 기본 포트에 있다 — 접속한 이름 그대로 쓴다
 * (hitess.hd.com:9095 → hitess.hd.com, 10.14.42.145:9095 → 10.14.42.145).
 */
export function noteUrl(id, loc = window.location) {
  const base = `${loc.protocol}//${loc.hostname}/lbupdates`;
  return id ? `${base}/${encodeURIComponent(id)}` : base;
}

/** 목록(최근 순) → [{ month: 'YYYY-MM', label: 'YYYY년 M월', items }]. */
export function groupByMonth(items) {
  const out = [];
  for (const it of items || []) {
    const month = (it.date || '').slice(0, 7);
    let g = out[out.length - 1];
    if (!g || g.month !== month) {
      g = { month, label: `${month.slice(0, 4)}년 ${Number(month.slice(5, 7))}월`, items: [] };
      out.push(g);
    }
    g.items.push(it);
  }
  return out;
}

export function readSeen() {
  try { return localStorage.getItem(SEEN_KEY) || ''; } catch { return ''; }
}

/**
 * 본 기록 쓰기. 목록(id 배열)을 주면 그 id 묶음을 JSON 으로(2026-12-10, 계획 88: 관리자가 직접 쓴 안내와 git 안내가 같은 날
 * 섞이면 '읽은 id 앞의 수'로는 늦게 올라온 쪽을 놓친다 — Codex 검토). 글자 하나면 예전처럼 그 id 만.
 */
export function writeSeen(ids) {
  const value = Array.isArray(ids) ? JSON.stringify(ids.filter(Boolean)) : ids;   // 자르지 않는다(목록 API 가 전부를 주므로 셈과 범위를 맞춘다)
  if (!value || value === '[]') return;
  try { localStorage.setItem(SEEN_KEY, value); } catch { /* 저장 못 해도 화면은 그대로 */ }
  window.dispatchEvent(new Event(SEEN_EVENT));
}

/** 이 브라우저에서 아직 안 본 안내 수. 본 묶음이 있으면 그 밖의 것, 예전 형식(id 하나)이면 그 안내 앞의 것, 처음이면 최근 14일 안의 것. */
function seenSet(seen) {
  if (!seen.startsWith('[')) return null;
  try {
    const list = JSON.parse(seen);
    return Array.isArray(list) ? new Set(list.map(String)) : null;
  } catch { return null; }
}

export function unseenCount(items, seen, today = new Date()) {
  if (!items?.length) return 0;
  const set = seen ? seenSet(seen) : null;
  if (set) return items.filter((it) => !set.has(it.id)).length;   // 본 묶음에 없는 안내(순서와 상관없이)
  if (seen) {
    const i = items.findIndex((it) => it.id === seen);
    return i < 0 ? items.length : i;
  }
  const limit = new Date(today.getTime() - 14 * 86400000).toISOString().slice(0, 10);
  return items.filter((it) => it.date >= limit).length;
}
