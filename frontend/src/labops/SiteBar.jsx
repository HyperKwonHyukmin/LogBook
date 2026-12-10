// 사이트 메뉴(2026-12-08 사용자 결정). Hi-TESS 메인 페이지(80번)의 모든 화면과 같은 메뉴다.
// 원본은 backend/app/portal/views.py site_nav — 항목이나 문구를 바꾸면 둘을 같이 고친다.
// 왼쪽은 메인 페이지 구역 순서의 공개 메뉴, 오른쪽 열쇠 '연구실 전용'은 연구실 첫 화면(/lab)으로 가는 링크다
// (2026-12-09 사용자 결정: 펼침 목록을 없앴다, 목적지는 /lab 목록에서 고른다).
// 연구실 운영도 연구실 전용 안의 화면이라 열쇠는 늘 '지금 있는 곳' 표시를 한다.

/** 메인 페이지(80번) 주소. 연구실 운영은 9095 에서 돌아서 포트 없는 같은 이름으로 돌아간다. */
export function portalUrl(path) {
  return `http://${window.location.hostname}${path}`;
}

const PUBLIC_MENU = [
  { path: '/#programs', label: '프로그램 안내' },
  { path: '/#download', label: '다운로드' },
  { path: '/#updates', label: '업데이트 안내' },
  { path: '/#events', label: '일정' },
  { path: '/board', label: '사용자 게시판' },
];

const TOP = 'inline-flex items-center gap-1 whitespace-nowrap text-[14px] font-medium transition-colors duration-150';
const MUTED = `${TOP} text-on-navy-muted shadow-[inset_0_-2px_0_transparent] hover:text-on-navy`;
const CURRENT = `${TOP} text-on-navy shadow-[inset_0_-2px_0_var(--color-brand-mint)]`;

function Lock({ className = 'mr-0.5 h-3.5 w-3.5' }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={className} fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>
  );
}

export default function SiteBar() {
  return (
    <div className="bg-navy-900 text-on-navy shadow-[0_1px_0_var(--color-navy-700)]">
      <div className="mx-auto flex h-[60px] max-w-[1440px] items-center gap-7 px-6">
        <a href={portalUrl('/')} className="flex items-center gap-2.5 whitespace-nowrap text-[18px] font-semibold text-on-navy">
          <img src={portalUrl('/mark.png')} alt="" width="26" height="26" />Hi-TESS
        </a>
        <nav aria-label="Hi-TESS" className="flex h-full min-w-0 flex-1 items-stretch gap-6">
          {PUBLIC_MENU.map((m) => <a key={m.path} href={portalUrl(m.path)} className={MUTED}>{m.label}</a>)}
          <a href={portalUrl('/lab')} className={`${CURRENT} ml-auto`}><Lock />연구실 전용</a>
        </nav>
      </div>
    </div>
  );
}
