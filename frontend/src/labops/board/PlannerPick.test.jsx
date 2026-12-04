import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BoardArea from './BoardArea.jsx';
import { resetPlannerCache } from './PlannerPick.jsx';

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
}

const OWNER = { can_write: true, employee_id: 'A1', name: '실장', shared: [] };
const RECORDS = [
  { id: 'p1', rev: 1, data: { kind: 'person', name: '김윤환' } },
  { id: 'i0', rev: 1, data: { kind: 'issue', title: '이미 넣은 문제', status: '접수', planner: { task_id: 'T2', name: 'Side P/W 권상' } } },
];
const STATUS = {
  weeks: [{ week: '2026-11-30', label: '12월 1주' }], week: '2026-11-30',
  teams: [{ team: '시스템솔루션팀', tasks: [
    { id: 'T1', name: '해치커버 FATAL 대응', bucket: '김윤환', status: '진행 중', note: '요소 12개 뒤틀림', due_on: '2026-12-20', request_depts: [] },
    { id: 'T2', name: 'Side P/W 권상', bucket: '김윤환', status: '진행 중', note: '', request_depts: [] },
    { id: 'T3', name: '연차', bucket: '김윤환', status: '완료', category: '휴가&출장' },
  ] }],
};

let fetchMock;
beforeEach(() => {
  resetPlannerCache();
  Element.prototype.scrollIntoView = vi.fn();
  fetchMock = vi.fn((url, opt) => {
    if (url.startsWith('/api/lab-ops/status')) return reply(200, STATUS);
    if (url.startsWith('/api/lab-ops/board/records/') && opt?.method === 'PUT') return reply(200, { id: url.split('/').pop(), rev: 1, data: JSON.parse(opt.body).data });
    if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records: RECORDS });
    return reply(404, {});
  });
  vi.stubGlobal('fetch', fetchMock);
});

describe('현업, 기술 창의 연구원 현황에서 가져오기', () => {
  it('현업 문제 적기 창에서 연구원 현황 작업을 고르면 칸이 채워지고, 저장하면 Teams 작업이 이어진다', async () => {
    window.history.replaceState(null, '', '/#act');
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('button', { name: '문제 적기' }));
    const form = await screen.findByRole('dialog', { name: '현업 문제 추가' });
    // 핵심 칸만
    for (const gone of ['요청한 사람', '호선과 대상', '원인', '다시 볼 날', '업무영역']) expect(within(form).queryByText(gone)).not.toBeInTheDocument();
    expect(within(form).queryByText(/더 적기/)).not.toBeInTheDocument();
    const pick = within(form).getByLabelText('연구원 현황에서 가져오기');
    await waitFor(() => expect(pick).not.toBeDisabled());
    expect(within(pick).getByRole('group', { name: '시스템솔루션팀, 김윤환' })).toBeInTheDocument();
    expect(within(pick).queryByRole('option', { name: /연차/ })).not.toBeInTheDocument();          // 휴가와 출장은 뺀다
    expect(within(pick).getByRole('option', { name: 'Side P/W 권상 (이미 넣음)' })).toBeDisabled();
    await userEvent.selectOptions(pick, 'T1');
    expect(within(form).getByLabelText(/^문제/)).toHaveValue('해치커버 FATAL 대응');
    expect(within(form).getByLabelText('내용')).toHaveValue('요소 12개 뒤틀림');
    expect(within(form).getByText('해치커버 FATAL 대응', { selector: '.plannerlink *, .plannerlink' })).toBeInTheDocument();
    await userEvent.click(within(form).getByRole('button', { name: '저장' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u, o]) => o?.method === 'PUT')).toBe(true));
    const put = fetchMock.mock.calls.find(([u, o]) => o?.method === 'PUT' && JSON.parse(o.body).data.kind === 'issue');
    const data = JSON.parse(put[1].body).data;
    expect(data).toMatchObject({ title: '해치커버 FATAL 대응', symptom: '요소 12개 뒤틀림', owner_person_id: 'p1', due: '2026-12-20', planner: { task_id: 'T1', team: '시스템솔루션팀' } });
    expect(data.received_on).toMatch(/^\d{4}-\d{2}-\d{2}$/);              // 숨긴 접수일은 오늘로 채운다
  });

  it('기술 추가 창도 핵심 칸만 두고 같은 목록에서 가져온다', async () => {
    window.history.replaceState(null, '', '/#task');
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('button', { name: '기술 추가' }));
    const form = await screen.findByRole('dialog', { name: '기술 추가' });
    for (const gone of ['적용한 앱과 과제(업무영역)', '다음 고도화 목표', '걸림돌']) expect(within(form).queryByText(gone)).not.toBeInTheDocument();
    const pick = within(form).getByLabelText('연구원 현황에서 가져오기');
    await waitFor(() => expect(pick).not.toBeDisabled());
    expect(within(pick).getByRole('option', { name: 'Side P/W 권상' })).not.toBeDisabled();       // 현업에 넣은 작업도 기술로는 넣을 수 있다
    await userEvent.selectOptions(pick, 'T2');
    expect(within(form).getByLabelText(/^기술/)).toHaveValue('Side P/W 권상');
  });
});
