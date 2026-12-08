import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { mockApi } from '../test/mockApi.js';
import ArchivePage from './ArchivePage.jsx';

const ROW = {
  entry_id: 'E000101', title: '9999 Unit 권상 해석', status: 'confirmed', access: 'owner_only', label: '나만 보기',
  analyses: [{ analysis_id: 8201, program: 'GroupModuleUnit', project: '9999 MU', created_at: '2026-12-01T10:00:00' }],
  files: 3, size: 2 * 1024 * 1024, hulls: ['9999'], confirmed_at: '2026-12-08T09:00:00', created_at: '2026-12-08T08:00:00',
};

function renderPage(api) {
  mockApi(api);
  render(<MemoryRouter><ArchivePage /></MemoryRouter>);
}

test('내 WB 자료를 표로 보이고 합계를 붙인다(나만 보기 배지)', async () => {
  renderPage({ 'GET /api/me/archive': { items: [ROW, { ...ROW, entry_id: 'E000102', status: 'draft', access: 'normal', label: null,
    analyses: [{ analysis_id: 8202, program: null, project: null, created_at: null }], confirmed_at: null }], count: 2, size: 4 * 1024 * 1024 } });
  const table = await screen.findByRole('table', { name: '내 보관함' });
  const rows = within(table).getAllByRole('row');
  expect(rows).toHaveLength(3);
  expect(within(rows[1]).getByRole('link', { name: 'E000101' })).toHaveAttribute('href', '/e/E000101');
  expect(within(rows[1]).getByText('나만 보기')).toBeInTheDocument();
  expect(within(rows[1]).getByText('WB #8201')).toBeInTheDocument();
  expect(within(rows[1]).getByText('9999 MU, 2026-12-01')).toBeInTheDocument();
  expect(within(rows[1]).getByText('3개, 2.0 MB')).toBeInTheDocument();
  expect(within(rows[2]).getByText('확정 전')).toBeInTheDocument();
  expect(screen.getByTestId('archive-total')).toHaveTextContent('2건, 파일 합계 4.0 MB');
});

test('비어 있으면 보내는 방법을 알린다', async () => {
  renderPage({ 'GET /api/me/archive': { items: [], count: 0, size: 0 } });
  expect(await screen.findByText('아직 보관한 해석이 없습니다')).toBeInTheDocument();
  expect(screen.queryByRole('table')).toBeNull();
});
