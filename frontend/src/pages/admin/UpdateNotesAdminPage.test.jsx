import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { mockApi } from '../../test/mockApi.js';
import UpdateNotesAdminPage from './UpdateNotesAdminPage.jsx';

test('안내마다 공개 페이지 주소와 복사 단추, 사용자 화면 링크(새 탭)', async () => {
  mockApi({ 'GET /api/update-notes': { items: [
    { id: '2026-11-24-solid', date: '2026-11-24', kind: '새 기능', title: '솔리드 미리보기', summary: '요약' },
  ] } });
  render(<MemoryRouter><UpdateNotesAdminPage /></MemoryRouter>);
  const row = (await screen.findByText('솔리드 미리보기')).closest('tr');
  const url = `${window.location.protocol}//${window.location.hostname}/lbupdates/2026-11-24-solid`;
  expect(within(row).getByText(url)).toBeInTheDocument();
  expect(within(row).getByRole('button', { name: /복사/ })).toBeInTheDocument();
  expect(within(row).getByRole('link', { name: '솔리드 미리보기' })).toHaveAttribute('href', url);
  const all = screen.getByRole('link', { name: '사용자 화면으로 보기' });
  expect(all).toHaveAttribute('href', `${window.location.protocol}//${window.location.hostname}/lbupdates`);
  expect(all).toHaveAttribute('target', '_blank');
});
