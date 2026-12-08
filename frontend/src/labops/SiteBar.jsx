// 사이트 메뉴(2026-12-08 사용자 요청: 화면마다 메뉴가 달라 길이 끊겼다). Hi-TESS 메인 페이지(80번)의 모든 화면과 같은 메뉴다.
// 원본은 backend/app/portal/views.py site_nav — 항목이나 문구를 바꾸면 둘을 같이 고친다.
// 연구실 운영을 연 사람은 서버가 연구실 구성원으로 확인한 사람이라 '연구실 전용'이 늘 펼쳐진다.

/** 메인 페이지(80번) 주소. 연구실 운영은 9095 에서 돌아서 포트 없는 같은 이름으로 돌아간다. */
export function portalUrl(path) {
  return `http://${window.location.hostname}${path}`;
}

// 협의체는 WorkBench 서버(https) 화면이라 새 탭으로 연다(Hi-TESS 탭은 그대로 남는다).
const LAB_MENU = [
  { path: '/lab/ops', label: '연구실 운영', desc: '연구원 현황, 회의와 보고, 현업과 기술' },
  { path: '/lab/strategy', label: '전략 지도', desc: 'Hi-TESS 의 철학부터 2030년의 모습까지' },
  { path: '/lab/council', label: '협의체 과제 관리', desc: 'WorkBench 화면, 새 탭에서 열림', newTab: true, wbAdmin: true },
];

const TOP = 'inline-flex items-center gap-1 whitespace-nowrap text-[14px] font-medium transition-colors duration-150';
const MUTED = `${TOP} text-on-navy-muted shadow-[inset_0_-2px_0_transparent] hover:text-on-navy`;
const CURRENT = `${TOP} text-on-navy shadow-[inset_0_-2px_0_var(--color-brand-mint)]`;

function Caret() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-3.5 w-3.5 opacity-75 transition-transform duration-150 group-hover:rotate-180 group-focus-within:rotate-180"
      fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m6 9 6 6 6-6" /></svg>
  );
}

function NewTab() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-[13px] w-[13px] text-n-500" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" /></svg>
  );
}

/** here = 지금 화면의 포털 주소(연구실 운영은 '/lab/ops'). me 가 없으면(본인 확인 전) 펼침 없이 링크만. */
export default function SiteBar({ me, here = '/lab/ops' }) {
  const items = LAB_MENU.filter((m) => !m.wbAdmin || me?.wb_admin);
  return (
    <div className="bg-navy-900 text-on-navy shadow-[0_1px_0_var(--color-navy-700)]">
      <div className="mx-auto flex h-[60px] max-w-[1440px] items-center gap-7 px-6">
        <a href={portalUrl('/')} className="flex items-center gap-2.5 whitespace-nowrap text-[18px] font-semibold text-on-navy">
          <img src={portalUrl('/mark.png')} alt="" width="26" height="26" />Hi-TESS
        </a>
        <nav aria-label="Hi-TESS" className="flex h-full items-stretch gap-6">
          <a href={portalUrl('/board')} className={MUTED}>사용자 게시판</a>
          {me ? (
            <div className="group relative flex">
              <a href={portalUrl('/lab')} aria-current="page" className={CURRENT}>연구실 전용<Caret /></a>
              <div className="invisible absolute left-[-14px] top-full z-40 min-w-[272px] -translate-y-1 rounded-[10px] bg-n-0 p-1.5 opacity-0 shadow-[0_14px_34px_rgba(0,22,51,.2),0_0_0_1px_rgba(0,22,51,.08)] transition duration-150 group-focus-within:visible group-focus-within:translate-y-0 group-focus-within:opacity-100 group-hover:visible group-hover:translate-y-0 group-hover:opacity-100">
                {items.map((m) => (
                  <a key={m.path} href={portalUrl(m.path)} aria-current={here === m.path ? 'page' : undefined}
                    {...(m.newTab ? { target: '_blank', rel: 'noopener' } : {})}
                    className={`block rounded-[7px] px-3 py-2.5 text-n-900 hover:bg-n-50 ${here === m.path ? 'bg-n-50 shadow-[inset_3px_0_0_var(--color-brand-mint)]' : ''}`}>
                    <b className="flex items-center gap-1.5 text-[14px] font-semibold">{m.label}{m.newTab && <NewTab />}</b>
                    <span className="mt-0.5 block text-[12.5px] text-n-500">{m.desc}</span>
                  </a>
                ))}
              </div>
            </div>
          ) : (
            <a href={portalUrl('/lab')} aria-current="page" className={CURRENT}>연구실 전용</a>
          )}
          <a href={portalUrl('/#download')} className={MUTED}>다운로드</a>
          {me?.is_admin && <a href={portalUrl('/cases')} className={MUTED}>문제 해결 사례</a>}
          {me?.wb_admin && <a href={portalUrl('/insights')} className={MUTED}>사용 통계</a>}
        </nav>
      </div>
    </div>
  );
}
