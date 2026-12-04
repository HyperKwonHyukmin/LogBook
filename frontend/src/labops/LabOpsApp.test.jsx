import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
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

beforeEach(() => {
  window.history.replaceState(null, '', '/');
  Element.prototype.scrollIntoView = vi.fn();
});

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

  it('운영 기록을 쓸 수 없고 보기 허용도 없으면 운영 기록 탭을 보이지 않는다', async () => {
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '연구원', can_edit: false }),
      '/api/lab-ops/status': () => reply(200, STATUS),
      '/api/lab-ops/board/access': () => reply(200, { can_write: false, employee_id: 'B1', name: '연구원', shared: [] }),
    });
    render(<LabOpsApp />);
    await screen.findByRole('table');
    expect(screen.queryByRole('button', { name: '대시보드' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '연구원 계정 메뉴' }));            // 이름 메뉴
    expect(screen.getByRole('menuitem', { name: '올린 파일' })).toBeInTheDocument();
    expect(screen.queryByRole('menuitem', { name: '사용법' })).not.toBeInTheDocument();
  });

  it('주소로 운영 기록을 열었는데 쓸 수 있는 기록이 없으면 안내한다', async () => {
    window.history.replaceState(null, '', '/#home');
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '연구원', can_edit: false }),
      '/api/lab-ops/status': () => reply(200, STATUS),
      '/api/lab-ops/board/access': () => reply(200, { can_write: false, employee_id: 'B1', name: '연구원', shared: [] }),
    });
    render(<LabOpsApp />);
    expect(await screen.findByText('쓸 수 있는 기록이 없습니다')).toBeInTheDocument();
  });

  it('쓸 수 있는 사람은 대시보드가 첫 화면이고, 사용법과 설정은 이름 메뉴에 있다', async () => {
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '실장', can_edit: false }),
      '/api/lab-ops/status': () => reply(200, STATUS),
      '/api/lab-ops/board/access': () => reply(200, { can_write: true, employee_id: 'A1', name: '실장', shared: [] }),
      '/api/lab-ops/board/records': () => reply(200, { records: [] }),
    });
    render(<LabOpsApp />);
    const tab = await screen.findByRole('button', { name: '대시보드' });
    await waitFor(() => expect(tab).toHaveAttribute('aria-current', 'page'));
    expect(window.location.hash).toBe('#home');
    const names = within(screen.getByRole('navigation', { name: '연구실 운영' })).getAllByRole('button').map((b) => b.textContent);
    expect(names).toEqual(['대시보드', '연구원 현황', '회의와 보고', '현업', '기술']);
    expect(await screen.findByRole('heading', { name: '대시보드' })).toBeInTheDocument();
    expect(screen.queryByText('내 운영 기록')).not.toBeInTheDocument();
    expect(screen.queryByText('주간업무보고 올리기')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '실장 계정 메뉴' }));
    await userEvent.click(screen.getByRole('menuitem', { name: '운영 기록 설정' }));
    expect(window.location.hash).toBe('#settings');
    expect(await screen.findByRole('heading', { name: '운영 기록 설정' })).toBeInTheDocument();
    // 업무영역은 기술 탭 안의 둘째 보기라 위쪽 탭은 '기술'이 켜진다
    window.location.hash = 'strat';
    window.dispatchEvent(new HashChangeEvent('hashchange'));
    expect(await screen.findByRole('button', { name: '기술' })).toHaveAttribute('aria-current', 'page');
  });

  it('보기만 허용받은 사람은 그 기록을 보기 전용으로 바로 연다(설정 없음)', async () => {
    window.history.replaceState(null, '', '/#home');
    const fetch = vi.fn((url) => {
      if (url.startsWith('/api/lab-ops/me')) return reply(200, { name: '연구원', can_edit: false });
      if (url.startsWith('/api/lab-ops/status')) return reply(200, STATUS);
      if (url.startsWith('/api/lab-ops/board/access')) return reply(200, { can_write: false, employee_id: 'B1', name: '연구원', shared: [{ employee_id: 'A1', name: '실장' }] });
      if (url.startsWith('/api/lab-ops/board/shared/A1/records')) return reply(200, { records: [] });
      return reply(404, { detail: 'not_found' });
    });
    vi.stubGlobal('fetch', fetch);
    render(<LabOpsApp />);
    expect(await screen.findByText('실장 님의 예제, 보기 전용')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '연구원 계정 메뉴' }));
    expect(screen.queryByRole('menuitem', { name: '운영 기록 설정' })).not.toBeInTheDocument();
    expect(fetch.mock.calls.some(([u]) => u === '/api/lab-ops/board/records')).toBe(false);
  });

  it('내 기록과 예제가 둘 다 있으면 어느 계정을 볼지 고른다', async () => {
    window.history.replaceState(null, '', '/#home');
    stub({
      '/api/lab-ops/me': () => reply(200, { name: '실장', can_edit: false }),
      '/api/lab-ops/status': () => reply(200, STATUS),
      '/api/lab-ops/board/access': () => reply(200, { can_write: true, employee_id: 'A1', name: '실장', shared: [{ employee_id: 'C1', name: '팀장' }] }),
      '/api/lab-ops/board/shared/C1/records': () => reply(200, { records: [] }),
    });
    render(<LabOpsApp />);
    expect(await screen.findByText('어느 계정을 볼까요?')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /팀장 님의 예제/ }));
    expect(await screen.findByText('팀장 님의 예제, 보기 전용')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: '다른 기록 보기' }));
    expect(screen.getByText('어느 계정을 볼까요?')).toBeInTheDocument();
  });
});
