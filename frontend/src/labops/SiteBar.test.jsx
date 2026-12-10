import { describe, expect, it } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import SiteBar from './SiteBar.jsx';

const url = (p) => `http://${window.location.hostname}${p}`;

describe('SiteBar', () => {
  it('공개 메뉴는 메인 페이지 구역 순서, 열쇠는 연구실 첫 화면으로 가는 링크', () => {
    render(<SiteBar />);
    const nav = screen.getByRole('navigation', { name: 'Hi-TESS' });
    const names = within(nav).getAllByRole('link').map((a) => a.textContent);
    expect(names).toEqual(['프로그램 안내', '다운로드', '업데이트 안내', '일정', '사용자 게시판', '연구실 전용']);
    expect(within(nav).getByRole('link', { name: '프로그램 안내' })).toHaveAttribute('href', url('/#programs'));
    expect(within(nav).getByRole('link', { name: '연구실 전용' })).toHaveAttribute('href', url('/lab'));
    expect(within(nav).queryByRole('button')).toBeNull();          // 펼침 목록 없음(2026-12-09)
  });
});
