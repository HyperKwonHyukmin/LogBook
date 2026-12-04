import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import LabOpsApp from './LabOpsApp.jsx';

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
}

const SYS = {
  team: '시스템솔루션팀',
  plan: { plan_id: 'P', plan_name: '시스템솔루션팀' },
  latest: { id: 2, exported_on: '2026-12-04' },
  previous: { id: 1, exported_on: '2026-11-27' },
  is_newest: true,
  stale: false,
  members: [{ name: '김윤환', title: '책임연구원' }],
  tasks: [
    { id: 'T2', name: 'Side P/W 권상', bucket: '김윤환', status: '진행 중', assignees: ['김윤환'], category: '', request_depts: ['기장설계부'],
      note: '하중 조건 정리', note_changed_on: '2026-11-01', changed_latest: false, new_latest: false, due_on: '2026-11-20', created_on: '2026-11-10', history_n: 1 },
  ],
};
const STATUS = { weeks: [{ week: '2026-11-30', label: '12월 1주' }], week: '2026-11-30', teams: [SYS] };

let records;
let fetchMock;

beforeEach(() => {
  window.history.replaceState(null, '', '/#status');
  localStorage.clear();
  Element.prototype.scrollIntoView = vi.fn();
  records = [
    { id: 'p1', rev: 1, data: { kind: 'person', name: '김윤환' } },
    { id: 'o1', rev: 1, data: { kind: 'org', name: '기장설계부' } },
  ];
  fetchMock = vi.fn((url, opt) => {
    if (url.startsWith('/api/lab-ops/me')) return reply(200, { name: '실장', can_edit: false });
    if (url.startsWith('/api/lab-ops/status')) return reply(200, STATUS);
    if (url.startsWith('/api/lab-ops/board/access')) return reply(200, { can_write: true, employee_id: 'A1', name: '실장', shared: [] });
    if (url.startsWith('/api/lab-ops/board/records/') && opt?.method === 'PUT') {
      const id = url.split('/').pop();
      const { data } = JSON.parse(opt.body);
      records = [...records.filter((r) => r.id !== id), { id, rev: 1, data }];
      return reply(200, { id, rev: 1, data });
    }
    if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records });
    return reply(404, { detail: 'not_found' });
  });
  vi.stubGlobal('fetch', fetchMock);
});

async function openPerson() {
  await screen.findByRole('group', { name: '팀' });
  const team = screen.queryByRole('button', { name: '시스템솔루션팀', pressed: false });   // 고른 팀은 기억되어 돌아오면 이미 눌려 있다
  if (team) await userEvent.click(team);
  await userEvent.click(within(screen.getByRole('navigation', { name: '연구원' })).getByRole('button', { name: /김윤환/ }));
  return screen.findByRole('group', { name: '운영 기록에 넣기' });
}

describe('연구원 현황 작업을 현업과 기술로 넣기', () => {
  it('[현업에 넣기]는 현업 탭에서 미리 채운 고치기 창을 열고, 저장하면 출처가 남고 카드는 [현업에서 보기]로 바뀐다', async () => {
    render(<LabOpsApp />);
    const group = await openPerson();
    await userEvent.click(within(group).getByRole('button', { name: '현업에 넣기' }));
    expect(window.location.hash).toBe('#act');
    const dialog = await screen.findByRole('dialog', { name: '현업에 넣기: Side P/W 권상' });
    expect(within(dialog).getByLabelText(/^문제/)).toHaveValue('Side P/W 권상');
    await userEvent.click(within(dialog).getByRole('button', { name: '저장' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u, o]) => u.startsWith('/api/lab-ops/board/records/') && o?.method === 'PUT')).toBe(true));
    const saved = records.find((r) => r.data.kind === 'issue').data;
    expect(saved).toMatchObject({ title: 'Side P/W 권상', symptom: '하중 조건 정리', owner_person_id: 'p1', org_id: 'o1', due: '2026-11-20' });
    expect(saved.planner).toMatchObject({ task_id: 'T2', team: '시스템솔루션팀', bucket: '김윤환' });

    await userEvent.click(screen.getByRole('button', { name: '연구원 현황' }));
    const again = await openPerson();
    expect(await within(again).findByRole('button', { name: '현업에서 보기' })).toBeInTheDocument();
    expect(within(again).getByRole('button', { name: '기술에 넣기' })).toBeInTheDocument();
  });

  it('이미 넣은 작업을 다시 넣으면 새로 만들지 않고 그 기록을 연다', async () => {
    records.push({ id: 'k1', rev: 1, data: { kind: 'task', title: 'Side P/W 권상', status: '연구', planner: { task_id: 'T2' } } });
    render(<LabOpsApp />);
    const group = await openPerson();
    await userEvent.click(await within(group).findByRole('button', { name: '기술에서 보기' }));
    await waitFor(() => expect(window.location.hash).toBe('#task/k1'));
    expect(await screen.findByRole('heading', { name: 'Side P/W 권상' })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, o]) => o?.method === 'PUT')).toBe(false);
  });

  it('운영 기록을 쓸 수 없는 사람에게는 넣기 단추가 없다', async () => {
    fetchMock.mockImplementation((url) => {
      if (url.startsWith('/api/lab-ops/me')) return reply(200, { name: '연구원', can_edit: false });
      if (url.startsWith('/api/lab-ops/status')) return reply(200, STATUS);
      if (url.startsWith('/api/lab-ops/board/access')) return reply(200, { can_write: false, employee_id: 'B1', name: '연구원', shared: [] });
      return reply(404, { detail: 'not_found' });
    });
    render(<LabOpsApp />);
    await userEvent.click(await screen.findByRole('button', { name: '시스템솔루션팀', pressed: false }));
    await userEvent.click(within(screen.getByRole('navigation', { name: '연구원' })).getByRole('button', { name: /김윤환/ }));
    expect(await screen.findByText('Side P/W 권상')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '현업에 넣기' })).not.toBeInTheDocument();
  });
});
