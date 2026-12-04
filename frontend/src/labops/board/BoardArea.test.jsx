import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BoardArea from './BoardArea.jsx';
import { BOARD_KEYS } from './tabs.js';

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
}

const OWNER = { can_write: true, employee_id: 'A1', name: '실장', shared: [] };
const RECORDS = [
  { id: 'p1', rev: 1, data: { kind: 'person', name: '김윤환' } },
  { id: 's1', rev: 1, data: { kind: 'series', name: '본부 주관 회의', lead: true } },
  { id: 't1', rev: 1, data: { kind: 'task', title: 'FE 모델 자동 생성', status: '연구' } },
  { id: 'i1', rev: 1, data: { kind: 'issue', title: '해치커버 응력', status: '접수' } },
  { id: 'a1', rev: 1, data: { kind: 'area', name: 'Model Builder', category: '해석 앱' } },
];

function stub(extra = {}) {
  const fetch = vi.fn((url) => {
    if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records: RECORDS });
    if (url.startsWith('/api/lab-ops/board/share')) return reply(200, extra.share || { viewers: [], candidates: [{ employee_id: 'B1', name: '연구원' }] });
    return reply(404, { detail: 'not_found' });
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

describe('운영 기록 화면(평문 기록)', () => {
  it.each(BOARD_KEYS)('%s 화면이 기록을 받아 그린다', async (key) => {
    window.history.replaceState(null, '', '/#' + key);
    stub();
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await waitFor(() => expect(screen.queryByText('기록을 받는 중…')).not.toBeInTheDocument());
    expect(screen.getAllByRole('heading').length).toBeGreaterThan(0);
    expect(screen.queryByText('내 운영 기록')).not.toBeInTheDocument();     // 내 기록 하나뿐이면 둘째 줄을 두지 않는다
    expect(screen.queryByText('기록을 받지 못했습니다')).not.toBeInTheDocument();
  });

  it('설정에서 볼 수 있는 사람을 골라 PUT /share/viewers 로 저장한다(암호 칸은 없다)', async () => {
    window.history.replaceState(null, '', '/#settings');
    const fetch = stub();
    fetch.mockImplementation((url, opt) => {
      if (url === '/api/lab-ops/board/share/viewers') return reply(200, { viewers: [{ employee_id: 'B1', name: '연구원' }], candidates: [{ employee_id: 'B1', name: '연구원' }] });
      if (url.startsWith('/api/lab-ops/board/share')) return reply(200, { viewers: [], candidates: [{ employee_id: 'B1', name: '연구원' }] });
      if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records: RECORDS });
      return reply(404, {});
    });
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('checkbox', { name: '연구원 (B1)' }));
    await userEvent.click(screen.getByRole('button', { name: '저장' }));
    const put = fetch.mock.calls.find(([u]) => u === '/api/lab-ops/board/share/viewers');
    expect(put[1].method).toBe('PUT');
    expect(JSON.parse(put[1].body)).toEqual({ viewers: ['B1'] });
    expect(await screen.findByText(/볼 수 있는 사람 1명/)).toBeInTheDocument();
    expect(document.querySelector('input[type=password]')).toBeNull();
  });

  it('보기 전용에서 고치기를 누르면 막혔다고 알리고 서버에 쓰지 않는다', async () => {
    window.history.replaceState(null, '', '/#act');
    const fetch = vi.fn((url) => (url.startsWith('/api/lab-ops/board/shared/A1/records') ? reply(200, { records: RECORDS }) : reply(404, {})));
    vi.stubGlobal('fetch', fetch);
    const viewer = { can_write: false, employee_id: 'B1', name: '연구원', shared: [{ employee_id: 'A1', name: '실장' }] };
    render(<BoardArea access={viewer} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('button', { name: '해치커버 응력' }));
    const edit = await screen.findByRole('button', { name: '고치기' });
    await userEvent.click(edit);
    expect(await screen.findByText('보기 전용입니다. 실장 님의 예제는 고칠 수 없습니다.')).toBeInTheDocument();
    expect(fetch.mock.calls.every(([, opt]) => !opt?.method)).toBe(true);
  });
});

// 145 는 http 라 보안 컨텍스트 전용 API 를 쓰면 화면이 멈춘다.
const SOURCES = import.meta.glob(['./*.js', './*.jsx', '!./*.test.*'], { query: '?raw', import: 'default', eager: true });
describe('http 에서 도는지', () => {
  it('crypto.randomUUID 와 crypto.subtle 을 쓰지 않는다', () => {
    const names = Object.keys(SOURCES);
    expect(names.length).toBeGreaterThan(10);
    for (const name of names) {
      const code = SOURCES[name].replace(/\/\/.*$/gm, '');
      expect(code, name).not.toMatch(/crypto\.(randomUUID|subtle)/);
    }
  });
});
