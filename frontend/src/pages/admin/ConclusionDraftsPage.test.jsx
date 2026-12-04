import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { calls, mockApi } from '../../test/mockApi.js';
import ConclusionDraftsPage, { summaryText } from './ConclusionDraftsPage.jsx';

const item = {
  id: 7, entry_id: 'E000012', title: '크레인 검토', entry_status: 'confirmed', version: 3,
  current_conclusion: '', current_caveats: '', status: 'new', stale: false,
  conclusion_text: '최대 응력 180 MPa', caveats_text: ['해치 코밍 강체 가정'],
  checks: [{ line: 0, missing: ['SM490A'] }],
  excerpts: [{ id: 'S1', file_id: 1, name: '크레인.pdf', locator: 'page:3', text: '응력 180 MPa', cited: true },
    { id: 'S2', file_id: 1, name: '크레인.pdf', locator: 'page:9', text: '기타', cited: false }],
};
const summary = { total: 1, decided: 0, counts: { new: 1 }, adopt_rate: null, median_review_seconds: null };

test('초안을 고쳐 채택하면 고친 글과 버전, 검토 시간을 보낸다', async () => {
  let posted = null;
  const fn = mockApi({
    'GET /api/admin/conclusion-drafts': { available: true, items: [item], summary },
    'POST /api/admin/conclusion-drafts/7/decide': (init) => { posted = JSON.parse(init.body); return { status: 'edited' }; },
  });
  render(<MemoryRouter><ConclusionDraftsPage /></MemoryRouter>);
  const box = await screen.findByDisplayValue('최대 응력 180 MPa');
  expect(screen.getByText(/근거에서 못 찾음: SM490A/)).toBeInTheDocument();
  expect(screen.getByDisplayValue('해치 코밍 강체 가정')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: '크레인 검토' })).toHaveAttribute('href', '/e/E000012');
  fireEvent.focus(box);
  fireEvent.change(box, { target: { value: '최대 응력 180 MPa, 허용 이내' } });
  fireEvent.click(screen.getByRole('button', { name: '채택해 저장' }));
  await waitFor(() => expect(posted).not.toBeNull());
  expect(posted).toMatchObject({ action: 'adopt', conclusion: '최대 응력 180 MPa, 허용 이내', caveats: '해치 코밍 강체 가정', version: 3 });
  expect(posted.review_seconds).toBeGreaterThanOrEqual(0);
  await waitFor(() => expect(calls(fn).filter((c) => c.startsWith('GET')).length).toBe(2));   // 정한 뒤 다시 읽는다
});

test('결론이 비면 채택 단추를 막고, 서버 오류 문구를 보인다', async () => {
  mockApi({
    'GET /api/admin/conclusion-drafts': { available: true, items: [{ ...item, status: 'empty', conclusion_text: '', checks: [] }], summary },
    'POST /api/admin/conclusion-drafts/7/decide': { __status: 409, detail: 'draft_decided' },
  });
  render(<MemoryRouter><ConclusionDraftsPage /></MemoryRouter>);
  expect(await screen.findByRole('button', { name: '채택해 저장' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: '버리기' }));
  expect(await screen.findByText(/이미 정한 초안/)).toBeInTheDocument();
});

test('검사에서 뺀 문장은 이유와 함께 접어서 보이고 입력 칸에는 넣지 않는다', async () => {
  mockApi({ 'GET /api/admin/conclusion-drafts': { available: true, summary, items: [{ ...item, dropped_text: [
    { text: '보강 효과는 추가적인 현장 검증이 필요하다', reason: 'added_followup' },
    { text: '실제 거동은 계측으로 확인해야 한다', reason: 'low_overlap' },
  ] }] } });
  render(<MemoryRouter><ConclusionDraftsPage /></MemoryRouter>);
  expect(await screen.findByText('검사에서 빼거나 자른 문장 2개')).toBeInTheDocument();
  expect(screen.getByText(/보강 효과는 추가적인 현장 검증이 필요하다/)).toBeInTheDocument();
  expect(screen.getByText(/발췌에 없는 추가 검토 문구/)).toBeInTheDocument();
  expect(screen.getByText(/인용한 발췌와 겹치는 말이 적음/)).toBeInTheDocument();
  expect(screen.getByDisplayValue('해치 코밍 강체 가정')).toBeInTheDocument();   // 남긴 주의점만 입력 칸에
});

test('한자가 섞여 뺀 결론은 결론이라고 표시하고 빈 결론 안내도 바꾼다', async () => {
  mockApi({ 'GET /api/admin/conclusion-drafts': { available: true, summary, items: [{ ...item, status: 'empty', conclusion_text: '', checks: [],
    dropped_text: [{ text: '최대應力为177 MPa', reason: 'foreign_script', field: 'conclusion' }] }] } });
  render(<MemoryRouter><ConclusionDraftsPage /></MemoryRouter>);
  expect(await screen.findByText(/결론: 최대應力为177 MPa/)).toBeInTheDocument();
  expect(screen.getByText(/한자\(중국어\)가 섞임/)).toBeInTheDocument();
  expect(screen.getByText(/AI 결론을 검사에서 뺐습니다/)).toBeInTheDocument();
});

test('요약 한 줄', () => {
  expect(summaryText({ total: 20, decided: 10, counts: { adopted: 3, edited: 5, rejected: 2, empty: 1 }, adopt_rate: 0.8, median_review_seconds: 41.6 }))
    .toBe('초안 20건, 정함 10건, 채택률 80%(그대로 3, 고쳐서 5, 버림 2), 검토 시간 중앙값 42초, 근거 부족 1건');
  expect(summaryText({ total: 0 })).toBe('');
});

test('300자를 넘는 초안은 줄일 때까지 채택하지 못한다', async () => {
  mockApi({ 'GET /api/admin/conclusion-drafts': { available: true, items: [{ ...item, conclusion_text: '가'.repeat(301) }], summary } });
  render(<MemoryRouter><ConclusionDraftsPage /></MemoryRouter>);
  expect(await screen.findByText(/301\/300 넘습니다/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '채택해 저장' })).toBeDisabled();
});
