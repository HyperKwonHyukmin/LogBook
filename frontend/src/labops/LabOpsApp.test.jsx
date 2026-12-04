import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import LabOpsApp from './LabOpsApp.jsx';

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
}

const STATUS = {
  plans: [{ plan_id: 'P', plan_name: '시스템솔루션팀', exported_on: '2026-12-04' }],
  plan: { plan_id: 'P', plan_name: '시스템솔루션팀' },
  latest: { id: 2, exported_on: '2026-12-04' },
  previous: { id: 1, exported_on: '2026-11-27' },
  members: [{ name: '김윤환', title: '책임연구원' }, { name: '권혁민', title: '책임연구원' }],
  tasks: [
    { id: 'T1', name: '풍저항 저감 구조 개발', bucket: '김윤환', status: '진행 중', assignees: ['김윤환'], category: "'26 기술개발과제",
      request_depts: [], note: '이번 주 진행', note_changed_on: '2026-12-04', changed_latest: true, new_latest: false,
      due_on: '2026-12-31', start_on: '2026-01-01', history_n: 2 },
    { id: 'T2', name: 'Side P/W 권상', bucket: '김윤환', status: '진행 중', assignees: ['김윤환'], category: '', request_depts: ['기장설계부'],
      note: '', note_changed_on: '2026-11-01', changed_latest: false, new_latest: false, due_on: '2026-11-20', history_n: 1 },
  ],
};

function stub(routes) {
  vi.stubGlobal('fetch', vi.fn((url) => {
    const key = Object.keys(routes).find((k) => url.startsWith(k));
    return key ? routes[key]() : reply(404, { detail: 'not_found' });
  }));
}

describe('LabOpsApp', () => {
  it('쿠키가 없으면 Windows 계정 확인으로 안내한다', async () => {
    stub({ '/api/lab-ops/me': () => reply(401, { detail: 'lab_login_required' }) });
    render(<LabOpsApp />);
    expect(await screen.findByText('본인 확인이 필요합니다')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Windows 계정으로 확인' })).toHaveAttribute('href', '/portal/login?next=/lab/ops');
  });

  it('연구실 밖 소속은 막는다', async () => {
    stub({ '/api/lab-ops/me': () => reply(403, { detail: 'lab_not_lab_member' }) });
    render(<LabOpsApp />);
    expect(await screen.findByText('구조시스템연구실 구성원만 볼 수 있습니다.')).toBeInTheDocument();
  });

  it('팀 표에서 연구원을 고르면 구역별 작업이 보인다', async () => {
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '연구원', can_edit: false }),
      '/api/lab-ops/status': () => reply(200, STATUS),
    });
    render(<LabOpsApp />);
    const table = await screen.findByRole('table');
    const row = within(table).getByRole('row', { name: /김윤환/ });
    expect(within(row).getAllByRole('cell')[0]).toHaveTextContent('1');          // 지연 1
    expect(screen.queryByText('주간업무보고 올리기')).not.toBeInTheDocument();     // 올리기는 편집자만
    await userEvent.click(within(table).getByRole('button', { name: '김윤환' }));
    expect(screen.getByRole('heading', { name: /이번 주 고친 글/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /^지연/ })).toBeInTheDocument();
    expect(screen.getByText('이번 주 진행')).toBeInTheDocument();
    expect(screen.getByText('기한 11/20 지남')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '지난 글 1건' })).toBeInTheDocument();
  });

  it('편집자는 올리기 단추를 보고, 빈 상태 안내를 받는다', async () => {
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '편집자', can_edit: true }),
      '/api/lab-ops/status': () => reply(200, { plans: [], plan: null, members: [], tasks: [] }),
    });
    render(<LabOpsApp />);
    expect(await screen.findByText('아직 올린 주간업무보고가 없습니다')).toBeInTheDocument();
    expect(screen.getByText('주간업무보고 올리기')).toBeInTheDocument();
  });
});
