import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import BoardArea from './BoardArea.jsx';
import { imageType } from './useOpsData.js';

function reply(status, body) {
  return Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body), arrayBuffer: () => Promise.resolve(new ArrayBuffer(4)) });
}

const OWNER = { can_write: true, employee_id: 'A1', name: '실장', shared: [] };
const RECORDS = [
  { id: 's1', rev: 1, data: { kind: 'series', name: '본부 주관 회의', lead: true } },
  { id: 'm1', rev: 1, data: { kind: 'meeting', series_id: 's1', starts_at: '2026-12-10T09:00', status: '예정' } },
  { id: 'g1', rev: 1, data: { kind: 'agenda', meeting_id: 'm1', title: '권상 해석 결과', order: 1 } },
  { id: 'f1', rev: 1, data: { kind: 'material', meeting_id: 'm1', agenda_id: 'g1', file_id: 'F1', file_name: '응력 캡처.png', size: 4, role: '참고' } },
  { id: 'f2', rev: 1, data: { kind: 'material', meeting_id: 'm1', agenda_id: 'g1', file_id: 'F2', file_name: '결과표.xlsx', size: 2048, role: '참고' } },
  { id: 'f3', rev: 1, data: { kind: 'material', meeting_id: 'm1', file_id: 'F3', file_name: '발표.pptx', size: 10, role: '제출본', submitted_on: '2026-12-10' } },
];

let fetchMock;
beforeEach(() => {
  window.history.replaceState(null, '', '/#meet/m1');
  Element.prototype.scrollIntoView = vi.fn();
  URL.createObjectURL = vi.fn(() => 'blob:test');
  URL.revokeObjectURL = vi.fn();
  fetchMock = vi.fn((url, opt) => {
    if (url.startsWith('/api/lab-ops/board/files/') && opt?.method === 'POST') return reply(200, { id: 'f', size: 3, sha256: 'ab'.repeat(32) });
    if (url.startsWith('/api/lab-ops/board/files/')) return reply(200, {});
    if (url.startsWith('/api/lab-ops/board/records/') && opt?.method === 'PUT') return reply(200, { id: url.split('/').pop(), rev: 1, data: JSON.parse(opt.body).data });
    if (url.startsWith('/api/lab-ops/board/records')) return reply(200, { records: RECORDS });
    return reply(404, {});
  });
  vi.stubGlobal('fetch', fetchMock);
});

describe('안건 첨부', () => {
  it('그림 이름만 그림으로 본다(SVG 와 확장자 없는 이름은 아님)', () => {
    expect(imageType('캡처.PNG')).toBe('image/png');
    expect(imageType('a.jpeg')).toBe('image/jpeg');
    expect(imageType('도면.svg')).toBe('');
    expect(imageType('png')).toBe('');
  });

  it('안건 아래에 첨부가 보이고, 그림은 작게 보이다가 누르면 크게 본다. 발표본 칸에는 안건 첨부가 빠진다', async () => {
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    const box = await screen.findByLabelText('내용 정리 첨부');
    expect(within(box).getByText('결과표.xlsx')).toBeInTheDocument();
    const thumb = await within(box).findByRole('img', { name: '응력 캡처.png' });
    expect(thumb).toHaveAttribute('src', 'blob:test');
    expect(fetchMock.mock.calls.filter(([u]) => u === '/api/lab-ops/board/files/F1')).toHaveLength(1);
    expect(fetchMock.mock.calls.some(([u]) => u === '/api/lab-ops/board/files/F2')).toBe(false);   // 그림이 아닌 파일은 누를 때만 받는다
    await userEvent.click(within(box).getByRole('button', { name: '응력 캡처.png 크게 보기' }));
    const big = await screen.findByRole('dialog', { name: '응력 캡처.png' });
    await userEvent.keyboard('{Escape}');
    expect(big).not.toBeInTheDocument();
    const sec = screen.getByText('발표본').closest('section') || document.body;
    expect(within(sec).getByText('발표.pptx')).toBeInTheDocument();
    expect(screen.getAllByText('결과표.xlsx')).toHaveLength(1);
  });

  it('[+ 첨부]는 그 안건을 고른 채로 참고 자료 올리기 창을 열고, 올리면 agenda_id 가 남는다', async () => {
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('button', { name: '+ 첨부' }));
    const dialog = await screen.findByRole('dialog', { name: '내용 정리에 첨부' });
    expect(within(dialog).getByLabelText('내용 정리')).toHaveValue('g1');
    expect(within(dialog).getByLabelText('구분')).toHaveValue('참고');
    await userEvent.upload(within(dialog).getByLabelText('파일'), new File(['abc'], '새 캡처.png', { type: 'image/png' }));
    await userEvent.click(within(dialog).getByRole('button', { name: '올리기' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u, o]) => u.startsWith('/api/lab-ops/board/records/') && o?.method === 'PUT')).toBe(true));
    const put = fetchMock.mock.calls.find(([u, o]) => u.startsWith('/api/lab-ops/board/records/') && o?.method === 'PUT');
    expect(JSON.parse(put[1].body).data).toMatchObject({ kind: 'material', meeting_id: 'm1', agenda_id: 'g1', role: '참고', file_name: '새 캡처.png' });
    expect(await screen.findByText('내용 정리에 첨부했습니다.')).toBeInTheDocument();
  });

  it('내용 정리 창은 핵심 내용, 차후 진행, 그림 칸만 두고, 붙여 넣은 캡처는 저장한 내용에 붙는다', async () => {
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    await userEvent.click(await screen.findByRole('button', { name: '내용 정리 추가' }));
    const form = await screen.findByRole('dialog', { name: '내용 정리 추가' });
    expect(within(form).queryByText('보고 담당')).not.toBeInTheDocument();
    expect(within(form).queryByText('결정이 필요한 안건')).not.toBeInTheDocument();
    expect(within(form).queryByText('관련 기술')).not.toBeInTheDocument();
    expect(within(form).queryByText(/더 적기/)).not.toBeInTheDocument();
    await userEvent.type(within(form).getByLabelText(/핵심 내용/), '블록 3개 비교, 2곳 초과');
    await userEvent.type(within(form).getByLabelText('차후 진행 필요 사항'), '보강안 비교');
    const shot = new File(['png'], 'image.png', { type: 'image/png' });
    fireEvent.paste(document.body, { clipboardData: { items: [{ kind: 'file', getAsFile: () => shot }] } });
    expect(await within(form).findByText(/^캡처-\d{8}-\d{6}\.png$/)).toBeInTheDocument();
    await userEvent.click(within(form).getByRole('button', { name: '저장' }));
    const puts = () => fetchMock.mock.calls.filter(([u, o]) => u.startsWith('/api/lab-ops/board/records/') && o?.method === 'PUT').map(([, o]) => JSON.parse(o.body).data);
    await waitFor(() => expect(puts().some((d) => d.kind === 'material')).toBe(true));
    const agenda = puts().find((d) => d.kind === 'agenda');
    expect(agenda).toMatchObject({ meeting_id: 'm1', title: '블록 3개 비교, 2곳 초과', next_steps: '보강안 비교' });
    expect(agenda).not.toHaveProperty('_files');
    const agendaPut = fetchMock.mock.calls.find(([u, o]) => o?.method === 'PUT' && JSON.parse(o.body).data.kind === 'agenda');
    const agendaId = agendaPut[0].split('/').pop();
    expect(puts().find((d) => d.kind === 'material')).toMatchObject({ agenda_id: agendaId, meeting_id: 'm1', role: '참고' });
    expect(await screen.findByText('내용 정리를 저장했습니다. 파일 1개를 붙였습니다.')).toBeInTheDocument();
  });

  it('발표자료를 누르면 바로 받지 않고 보기 창을 연다. PDF 는 창 안에 보이고 [다운로드]를 눌러야 받는다', async () => {
    const pdf = { id: 'f4', rev: 1, data: { kind: 'material', meeting_id: 'm1', file_id: 'F4', file_name: '제안서.pdf', size: 11, role: '제출본', submitted_on: '2026-12-10' } };
    const base = fetchMock.getMockImplementation();
    fetchMock.mockImplementation((url, opt) => (url.startsWith('/api/lab-ops/board/records') && !opt?.method ? reply(200, { records: [...RECORDS, pdf] }) : base(url, opt)));
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    const row = (await screen.findByText('제안서.pdf')).closest('.file');
    await userEvent.click(within(row).getByRole('button', { name: '열기' }));
    const view = await screen.findByRole('dialog', { name: '제안서.pdf' });
    expect(await within(view).findByTitle('제안서.pdf')).toHaveAttribute('src', 'blob:test');
    expect(click).not.toHaveBeenCalled();
    await userEvent.click(within(view).getByRole('button', { name: '다운로드' }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    click.mockRestore();
  });

  it('미리 볼 수 없는 형식은 안내와 [다운로드]만 보인다', async () => {
    render(<BoardArea access={OWNER} choice={undefined} onChoose={() => {}} />);
    const row = (await screen.findByText('발표.pptx')).closest('.file');
    await userEvent.click(within(row).getByRole('button', { name: '열기' }));
    const view = await screen.findByRole('dialog', { name: '발표.pptx' });
    expect(within(view).getByText(/미리 볼 수 없습니다/)).toBeInTheDocument();
    expect(within(view).getByRole('button', { name: '다운로드' })).toBeInTheDocument();
  });
});
