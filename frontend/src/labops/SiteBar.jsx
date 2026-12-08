// 사이트 메뉴(2026-12-08 사용자 결정). Hi-TESS 메인 페이지(80번)의 모든 화면과 같은 메뉴다.
// 원본은 backend/app/portal/views.py site_nav — 항목이나 문구를 바꾸면 둘을 같이 고친다.
// 왼쪽은 메인 페이지 구역 순서의 공개 메뉴, 오른쪽 열쇠 '연구실 전용'은 누르면 펼쳐지고 그 안의 '관리자 전용' 칸은 관리자에게만.
// 연구실 운영을 연 사람은 서버가 연구실 구성원으로 확인한 사람이라 열쇠 메뉴가 늘 펼쳐질 수 있다.
import { useEffect, useRef, useState } from 'react';

/** 메인 페이지(80번) 주소. 연구실 운영은 9095 에서 돌아서 포트 없는 같은 이름으로 돌아간다. */
export function portalUrl(path) {
  return `http://${window.location.hostname}${path}`;
}

const PUBLIC_MENU = [
  { path: '/#programs', label: '프로그램 안내' },
  { path: '/#download', label: '다운로드' },
  { path: '/#updates', label: '업데이트 안내' },
  { path: '/board', label: '사용자 게시판' },
];

// 협의체는 WorkBench 서버(https) 화면이라 새 탭으로 연다(Hi-TESS 탭은 그대로 남는다).
const LAB_MENU = [
  { path: '/lab', label: '연구실 전용 첫 화면', desc: '들어갈 수 있는 공간을 한눈에' },
  { path: '/lab/ops', label: '연구실 운영', desc: '연구원 현황, 회의와 보고, 현업과 기술' },
  { path: '/lab/strategy', label: '전략 지도', desc: 'Hi-TESS 의 철학부터 2030년의 모습까지' },
  { path: '/lab/council', label: '협의체 과제 관리', desc: 'WorkBench 화면, 새 탭에서 열림', newTab: true, need: 'wb_admin' },
];

// 관리자 전용: 사례는 LogBook 관리자(is_admin), 사용 통계는 WorkBench 관리자(wb_admin) — 각 화면의 관문과 같은 기준
const ADMIN_MENU = [
  { path: '/cases', label: '문제 해결 사례', desc: '현장 문제를 해석으로 푼 기록', need: 'is_admin' },
  { path: '/insights', label: '사용 통계', desc: 'WorkBench 와 LogBook 사용 현황', need: 'wb_admin' },
];

const TOP = 'inline-flex items-center gap-1 whitespace-nowrap text-[14px] font-medium transition-colors duration-150';
const MUTED = `${TOP} text-on-navy-muted shadow-[inset_0_-2px_0_transparent] hover:text-on-navy`;
const CURRENT = `${TOP} text-on-navy shadow-[inset_0_-2px_0_var(--color-brand-mint)]`;

function Lock() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="mr-0.5 h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
  );
}

function Caret({ open }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={`h-3.5 w-3.5 opacity-75 transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
      fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m6 9 6 6 6-6" /></svg>
  );
}

function NewTab() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="h-[13px] w-[13px] text-n-500" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" /></svg>
  );
}

function Item({ m, here }) {
  const current = here === m.path;
  return (
    <a href={portalUrl(m.path)} aria-current={current ? 'page' : undefined}
      {...(m.newTab ? { target: '_blank', rel: 'noopener' } : {})}
      className={`block rounded-[7px] px-3 py-2.5 text-n-900 hover:bg-n-50 ${current ? 'bg-n-50 shadow-[inset_3px_0_0_var(--color-brand-mint)]' : ''}`}>
      <b className="flex items-center gap-1.5 text-[14px] font-semibold">{m.label}{m.newTab && <NewTab />}</b>
      <span className="mt-0.5 block text-[12.5px] text-n-500">{m.desc}</span>
    </a>
  );
}

/** here = 지금 화면의 포털 주소(연구실 운영은 '/lab/ops'). me 가 없으면(본인 확인 전) 열쇠는 확인하러 가는 링크. */
export default function SiteBar({ me, here = '/lab/ops' }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const button = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    const onKey = (e) => { if (e.key === 'Escape') { setOpen(false); button.current?.focus(); } };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const lab = LAB_MENU.filter((m) => !m.need || me?.[m.need]);
  const admin = ADMIN_MENU.filter((m) => me?.[m.need]);
  return (
    <div className="bg-navy-900 text-on-navy shadow-[0_1px_0_var(--color-navy-700)]">
      <div className="mx-auto flex h-[60px] max-w-[1440px] items-center gap-7 px-6">
        <a href={portalUrl('/')} className="flex items-center gap-2.5 whitespace-nowrap text-[18px] font-semibold text-on-navy">
          <img src={portalUrl('/mark.png')} alt="" width="26" height="26" />Hi-TESS
        </a>
        <nav aria-label="Hi-TESS" className="flex h-full min-w-0 flex-1 items-stretch gap-6">
          {PUBLIC_MENU.map((m) => <a key={m.path} href={portalUrl(m.path)} className={MUTED}>{m.label}</a>)}
          {me ? (
            <div ref={box} className="relative ml-auto flex">
              <button ref={button} type="button" aria-expanded={open} aria-controls="sitebar-lab" onClick={() => setOpen((v) => !v)}
                className={`${CURRENT} cursor-pointer`}>
                <Lock />연구실 전용<Caret open={open} />
              </button>
              {open && (
                <div id="sitebar-lab" className="absolute right-[-10px] top-full z-40 min-w-[272px] rounded-[10px] bg-n-0 p-1.5 shadow-[0_14px_34px_rgba(0,22,51,.2),0_0_0_1px_rgba(0,22,51,.08)]">
                  {lab.map((m) => <Item key={m.path} m={m} here={here} />)}
                  {admin.length > 0 && (
                    <>
                      <p className="mx-3 mb-0.5 mt-1.5 border-t border-n-200 pt-2.5 text-[12px] font-semibold text-n-500">관리자 전용</p>
                      {admin.map((m) => <Item key={m.path} m={m} here={here} />)}
                    </>
                  )}
                </div>
              )}
            </div>
          ) : (
            <a href={portalUrl('/lab')} className={`${CURRENT} ml-auto`}><Lock />연구실 전용</a>
          )}
        </nav>
      </div>
    </div>
  );
}
