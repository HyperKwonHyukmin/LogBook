import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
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

  it('회차 화면에 파일을 끌어 놓으면 그 파일을 고른 채로 발표본 올리기 창이 열린다', async () => {
    window.history.replaceState(null, '', '/#meet/m1');
    const meeting = { id: 'm1', rev: 1, data: { kind: 'meeting', series_id: 's1', starts_at: '2026-12-10T09:00', status: '예정' } };
    const fetch = vi.fn((url, opt) => {
      if (url.startsWith('/api/lab-ops/board/files/') && opt?.method === 'POST') return reply(200, { id: 'f', size: 3, sha256: 'ab'.repeat(32) });
      if (url.startsWith('/api/lab-ops/board/records/') && opt?.method === 'PUT') return reply(200, { id: url.split('/').pop(), rev: 1, data: JSON.parse(opt.body).data });
      if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records: [...RECORDS, meeting] });
      return reply(404, {});
    });
    vi.stubGlobal('fetch', fetch);
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await screen.findByRole('button', { name: '발표본 올리기' });
    const file = new File(['abc'], '발표.pptx');
    fireEvent.dragOver(document.body, { dataTransfer: { types: ['Files'], files: [file] } });
    expect(await screen.findByText('놓으면 이 회차의 발표본으로 올립니다.')).toBeInTheDocument();
    fireEvent.drop(document.body, { dataTransfer: { types: ['Files'], files: [file] } });
    const dialog = await screen.findByRole('dialog', { name: '발표본 올리기' });
    expect(dialog).toHaveTextContent('고른 파일: 발표.pptx (3 B)');
    await userEvent.click(screen.getByRole('button', { name: '올리기' }));
    await waitFor(() => expect(fetch.mock.calls.some(([u, o]) => u.startsWith('/api/lab-ops/board/files/') && o?.method === 'POST')).toBe(true));
  });

  it('회차 화면에서 캡처 그림을 Ctrl+V 로 붙여 넣으면 그 그림을 고른 채로 발표본 올리기 창이 열린다', async () => {
    window.history.replaceState(null, '', '/#meet/m1');
    const meeting = { id: 'm1', rev: 1, data: { kind: 'meeting', series_id: 's1', starts_at: '2026-12-10T09:00', status: '예정' } };
    vi.stubGlobal('fetch', vi.fn((url) => (url.startsWith('/api/lab-ops/board/records') ? reply(200, { records: [...RECORDS, meeting] }) : reply(404, {}))));
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await screen.findByRole('button', { name: '발표본 올리기' });
    const shot = new File(['png'], 'image.png', { type: 'image/png' });
    fireEvent.paste(document.body, { clipboardData: { items: [{ kind: 'file', getAsFile: () => shot }] } });
    const dialog = await screen.findByRole('dialog', { name: '발표본 올리기' });
    expect(dialog).toHaveTextContent(/고른 파일: 캡처-\d{8}-\d{6}\.png/);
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
