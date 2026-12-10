import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { tokenStore } from '../api/client.js';
import { mockApi } from '../test/mockApi.js';
import UpdateNotesPage from './UpdateNotesPage.jsx';

const LIST = [{ id: '2026-11-24-solid', date: '2026-11-24' }, { id: '2026-10-30-old', date: '2026-10-30' }];
const base = () => `${window.location.protocol}//${window.location.hostname}/lbupdates`;

function renderAt(url, go, api = { 'GET /api/update-notes': { items: LIST } }) {
  mockApi(api);
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/update-notes" element={<UpdateNotesPage go={go} />} />
        <Route path="/update-notes/:noteId" element={<UpdateNotesPage go={go} />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => localStorage.clear());   // 토큰도 localStorage 에 있어 각 시험이 넣기 전에 지운다
afterEach(() => tokenStore.clear());

test('로그인 안 한 사람은 바로 공개 페이지의 그 안내로(옛 공유 주소도 열린다)', async () => {
  tokenStore.clear();
  const go = vi.fn();
  renderAt('/update-notes/2026-10-30-old', go);
  await waitFor(() => expect(go).toHaveBeenCalledWith(`${base()}/2026-10-30-old`));
  expect(localStorage.getItem('logbook_update_notes_seen')).toBeNull();
  expect(screen.getByRole('link')).toHaveAttribute('href', `${base()}/2026-10-30-old`);
});

test('로그인한 사람은 최신 안내를 본 것으로 적고 넘어간다', async () => {
  tokenStore.set('tok');
  const go = vi.fn();
  renderAt('/update-notes', go);
  await waitFor(() => expect(go).toHaveBeenCalledWith(base()));
  // 지금 목록 전부를 본 묶음으로(계획 88: 같은 날 늦게 올라온 안내도 새 글로 세게)
  expect(JSON.parse(localStorage.getItem('logbook_update_notes_seen'))).toEqual(['2026-11-24-solid', '2026-10-30-old']);
  expect(go).toHaveBeenCalledTimes(1);
});

test('목록을 못 불러와도 넘어간다', async () => {
  tokenStore.set('tok');
  const go = vi.fn();
  renderAt('/update-notes', go, { 'GET /api/update-notes': { __status: 500, detail: 'boom' } });
  await waitFor(() => expect(go).toHaveBeenCalledWith(base()));
});
