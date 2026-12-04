// 80 — 연구원 현황 화면들이 같이 쓰는 조각: 고르기 단추 묶음과 고른 값 기억(localStorage).

export function readPref(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

export function writePref(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* 저장하지 못해도 화면은 그대로 쓴다 */
  }
}

const segBtn = (on) =>
  `rounded px-3 py-1 text-ui transition-colors duration-150 ${on ? 'bg-brand-subtle font-semibold text-brand' : 'text-n-700 hover:bg-n-50'}`;

export function Segments({ label, items, value, onChange }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md border border-n-250 bg-n-0 p-0.5">
      {items.map((it) => (
        <button key={it.key} type="button" aria-pressed={value === it.key} onClick={() => onChange(it.key)} className={segBtn(value === it.key)}>
          {it.label}
          {it.note && <span className="ml-1 font-normal text-n-500">{it.note}</span>}
        </button>
      ))}
    </div>
  );
}
