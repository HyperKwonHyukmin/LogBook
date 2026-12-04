import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ResultDialog from './ResultDialog.jsx';

const meeting = { id: 'm1', kind: 'meeting', title: '본부 회의', starts_at: '2026-12-04T09:00', status: '예정' };
const db = {
  agendas: [{ id: 'g1', kind: 'agenda', meeting_id: 'm1', order: 1, title: '권상 표준화' }],
  decisions: [],
  people: [{ id: 'p1', name: '김윤환' }],
  byId: new Map(),
};

describe('회의 결과 입력', () => {
  it('저장하다 실패하면 이미 저장한 것은 칸에서 빠져, 다시 눌러도 두 번 만들지 않는다', async () => {
    const saved = [];
    let fail = true;
    const onSave = vi.fn(async ({ blocks }, done) => {
      for (const [i, b] of blocks.entries()) {
        if (b.decision.trim()) { saved.push('결정:' + b.decision); done.decision(i, { id: 'd' + saved.length, text: b.decision }); }
        for (const r of b.rows.filter((x) => x.text.trim())) {
          if (fail && r.text === '둘째') { fail = false; throw new Error('서버 오류'); }
          saved.push('할 일:' + r.text); done.row(i, r.key);
        }
      }
    });
    render(<ResultDialog db={db} meeting={meeting} onClose={() => {}} onSave={onSave} />);
    await userEvent.type(screen.getByLabelText('정한 것'), '세 블록으로 넓힌다');
    await userEvent.type(screen.getByLabelText('할 일'), '첫째');
    await userEvent.click(screen.getByRole('button', { name: '+ 할 일 더하기' }));
    await userEvent.type(screen.getAllByLabelText('할 일')[1], '둘째');
    await userEvent.click(screen.getByRole('button', { name: '결과 저장' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('다시 누르면 남은 것만 저장합니다');
    expect(screen.getByText('세 블록으로 넓힌다')).toBeInTheDocument();          // 이미 적은 결정으로 보인다
    await userEvent.click(screen.getByRole('button', { name: '결과 저장' }));
    expect(saved).toEqual(['결정:세 블록으로 넓힌다', '할 일:첫째', '할 일:둘째']);
  });

  it('적은 것이 있으면 닫기 전에 묻고, 아니라고 하면 닫지 않는다', async () => {
    const onClose = vi.fn();
    const ask = vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<ResultDialog db={db} meeting={meeting} onClose={onClose} onSave={vi.fn()} />);
    await userEvent.click(screen.getByRole('button', { name: '취소' }));
    expect(ask).not.toHaveBeenCalled();
    expect(onClose).toHaveBeenCalledTimes(1);
    await userEvent.type(screen.getByLabelText('할 일'), '모델 받기');
    await userEvent.keyboard('{Escape}');
    expect(ask).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
    ask.mockRestore();
  });
});
