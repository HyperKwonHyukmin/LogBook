import { render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import SideNav from './SideNav.jsx';

const renderNav = (isAdmin, path = '/') => render(
  <MemoryRouter initialEntries={[path]}><SideNav isAdmin={isAdmin} storage={{ reachable: true }} /></MemoryRouter>,
);

test('일반 사용자에게는 관리 메뉴가 없다', () => {
  renderNav(false);
  expect(screen.getByRole('link', { name: '검색', exact: true })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /본문 검색/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /관리/ })).not.toBeInTheDocument();
});

test('관리자에게는 관리 메뉴가 보인다', () => {
  renderNav(true);
  expect(screen.getByRole('link', { name: /관리/ })).toHaveAttribute('href', '/admin/users');
});

test('현재 경로의 메뉴가 활성 표시된다', () => {
  renderNav(false, '/hulls');
  expect(screen.getByRole('link', { name: /호선/ })).toHaveAttribute('aria-current', 'page');
});

test('저장소 연결이 끊기면 경고를 보인다', () => {
  render(<MemoryRouter><SideNav isAdmin={false} storage={{ reachable: false }} /></MemoryRouter>);
  const status = screen.getByRole('status');
  expect(status).toHaveTextContent('999_LogBook');
  expect(status).toHaveTextContent('끊김');
});

test('호선 화면(/h/9999)에서도 호선 메뉴가 활성이다', () => {
  render(<MemoryRouter initialEntries={['/h/9999']}><SideNav isAdmin={false} storage={{ reachable: true }} /></MemoryRouter>);
  expect(screen.getByRole('link', { name: '호선' })).toHaveClass('bg-navy-700'); // 현재 메뉴 = 한 단계 밝은 네이비 채움
  expect(screen.getByRole('link', { name: '호선' })).toHaveAttribute('aria-current', 'page');
});

test('관리자 메뉴는 관리 하나이고 관리 화면 어디서나 활성이다(2026-11-05)', () => {
  renderNav(true, '/admin/wb-targets');
  const admin = screen.getByRole('link', { name: '관리' });
  expect(admin).toHaveAttribute('href', '/admin/users');
  expect(admin).toHaveAttribute('aria-current', 'page');
  expect(screen.queryByRole('link', { name: '운영' })).toBeNull();
  expect(screen.queryByRole('link', { name: 'WorkBench 연결 규칙' })).toBeNull();
});

test('48 — 분류·태그 동의어 화면은 검색 메뉴 아래다(분류 메뉴 없음)', () => {
  renderNav(false, '/tags/manage');
  expect(screen.queryByRole('link', { name: '분류' })).toBeNull();
  expect(screen.getByRole('link', { name: '검색' })).toHaveAttribute('aria-current', 'page');
});

test('즐겨찾기는 메뉴가 아니라 검색의 fav=1 이다 — 검색 메뉴가 활성(2026-11-05)', () => {
  renderNav(false, '/?fav=1');
  expect(screen.queryByRole('link', { name: '즐겨찾기' })).toBeNull();
  expect(screen.getByRole('link', { name: '검색' })).toHaveAttribute('aria-current', 'page');
});

test('찾아 쓰기·등록·정리 두 묶음, 메뉴 7개(2026-11-19 나의 메모, 2026-11-23 업무별 모음 추가, 2026-11-24 활동 로그는 관리로, 2026-11-30 비슷한 모델 찾기는 검색 탭으로)', () => {
  renderNav(false);
  const nav = screen.getByRole('navigation', { name: '주 메뉴' });
  for (const g of ['찾아 쓰기', '등록·정리']) expect(within(nav).getByText(g)).toBeInTheDocument();
  const links = screen.getAllByRole('link').map((a) => a.textContent);
  expect(links).toEqual(['검색', '호선', '업무별 모음', '자료 현황', '나의 메모', '올리기와 확정', '휴지통']);
});

test('2026-11-30 — 비슷한 모델 찾기(/similar)에서는 검색 메뉴가 활성이다', () => {
  renderNav(false, '/similar?file=12');
  expect(screen.queryByRole('link', { name: '비슷한 모델 찾기' })).toBeNull();
  expect(screen.getByRole('link', { name: '검색' })).toHaveAttribute('aria-current', 'page');
});

test('69 — 대상 화면(/t/Unit)에서도 업무별 모음 메뉴가 활성이다', () => {
  renderNav(false, '/t/Unit');
  expect(screen.getByRole('link', { name: '업무별 모음' })).toHaveAttribute('aria-current', 'page');
});

test('자료 현황는 갖춤 현황(/coverage)과 관계 지도(/graph) 모두에서 활성이다', () => {
  const { unmount } = renderNav(false, '/graph');
  expect(screen.getByRole('link', { name: '자료 현황' })).toHaveAttribute('aria-current', 'page');
  unmount();
  renderNav(false, '/coverage');
  expect(screen.getByRole('link', { name: '자료 현황' })).toHaveAttribute('aria-current', 'page');
});

test('48 — 문서 본문 검색(/reports)에서도 검색 메뉴가 활성, 비교 화면은 어느 메뉴도 아니다', () => {
  const { unmount } = renderNav(false, '/reports?q=abc');
  expect(screen.getByRole('link', { name: '검색' })).toHaveAttribute('aria-current', 'page');
  unmount();
  renderNav(false, '/compare?ids=1,2');
  expect(screen.queryByRole('link', { name: '최근 비교' })).toBeNull();
  expect(screen.getAllByRole('link').filter((a) => a.getAttribute('aria-current') === 'page')).toHaveLength(0);
});

test('75 — 나의 메모 메뉴에 새로 받은 의견 수가 붙는다', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ unread: 4 }) })));
  renderNav(false, '/');
  const link = screen.getByRole('link', { name: /나의 메모/ });
  await waitFor(() => expect(link).toHaveTextContent('새로 받은 의견 4건'));
  vi.unstubAllGlobals();
});

test('62 — 올리기와 확정 메뉴에 확정할 초안 수와 처리 중 표시가 붙는다', async () => {
  const { InboxSummaryContextForTest: Ctx } = await import('./InboxSummary.jsx');
  const at = (summary) => render(
    <MemoryRouter><Ctx.Provider value={{ summary, refresh: () => {} }}><SideNav isAdmin={false} storage={{ reachable: true }} /></Ctx.Provider></MemoryRouter>,
  );
  const { unmount } = at({ drafts: 3, staged: 1, uploading: 0, names: [] });
  const link = screen.getByRole('link', { name: /올리기와 확정/ });
  expect(link).toHaveTextContent('3');
  expect(link).toHaveTextContent('처리 중 1묶음, 확정할 초안 3건');
  unmount();
  // 75 — 파일을 기다리는 내 과제도 숫자에 더한다
  const second = at({ drafts: 1, waiting_tasks: 2, staged: 0, uploading: 0, names: [] });
  const withTasks = screen.getByRole('link', { name: /올리기와 확정/ });
  expect(withTasks).toHaveTextContent('3');
  expect(withTasks).toHaveTextContent('확정할 초안 1건, 파일을 기다리는 내 과제 2건');
  second.unmount();
  at({ drafts: 0, staged: 0, uploading: 0, names: [] });
  expect(screen.getByRole('link', { name: '올리기와 확정' })).toBeInTheDocument();
});
