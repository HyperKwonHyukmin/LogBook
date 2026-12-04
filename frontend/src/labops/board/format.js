// 화면 표시용 날짜·문구 조각. 규칙(무엇을 셀지)은 utils/opsFilters.js 에 있다.
import { daysFrom } from './opsFilters.js';

const WD = ['일', '월', '화', '수', '목', '금', '토'];
const toDate = (s) => new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)));

/** '12/3(수)' 또는 '12/3(수) 10:00'. 빈 값은 ''. */
export function fmtD(s) {
  if (!s) return '';
  const d = toDate(s);
  return (d.getUTCMonth() + 1) + '/' + d.getUTCDate() + '(' + WD[d.getUTCDay()] + ')' + (s.length > 10 ? ' ' + s.slice(11, 16) : '');
}

export const fmtMD = (s) => { const d = toDate(s); return (d.getUTCMonth() + 1) + '/' + d.getUTCDate(); };

/** '오늘', '3일 뒤', '2일 지남' */
export function rel(s, today) {
  const n = daysFrom(s, today);
  return n === 0 ? '오늘' : n > 0 ? n + '일 뒤' : (-n) + '일 지남';
}

/** 받침에 맞춘 목적격 조사: '과제를', '후속조치를', '안건을'. */
export function withObj(word) {
  const last = word?.charCodeAt(word.length - 1);
  if (!last || last < 0xac00 || last > 0xd7a3) return word + '을(를)';
  return word + ((last - 0xac00) % 28 ? '을' : '를');
}

/** 여러 줄 글의 첫 줄을 n 글자까지(고르기 목록, 표 칸에 쓴다). */
export function clipText(s, n = 40) {
  const line = String(s || '').split('\n').map((x) => x.trim()).find(Boolean) || '(내용 없음)';
  return line.length > n ? line.slice(0, n - 1) + '…' : line;
}

export function fmtSize(bytes) {
  if (!Number.isFinite(bytes)) return '';
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + ' KB';
  return (bytes / 1024 / 1024).toFixed(1) + ' MB';
}

/** 지금 한국시각 'YYYY-MM-DDTHH:mm'. 이력의 at 칸에 쓴다. */
export function nowKst(now = new Date()) {
  return new Date(now.getTime() + 9 * 3600e3).toISOString().slice(0, 16);
}
