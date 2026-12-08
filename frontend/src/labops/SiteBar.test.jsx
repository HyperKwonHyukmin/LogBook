import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import SiteBar from './SiteBar.jsx';

const url = (p) => `http://${window.location.hostname}${p}`;

describe('SiteBar', () => {
  it('공개 메뉴는 메인 페이지 구역 순서, 열쇠는 누르면 연구실 화면을 펼친다', () => {
    render(<SiteBar me={{ name: '연구원', wb_admin: false, is_admin: false }} />);
    const nav = screen.getByRole('navigation', { name: 'Hi-TESS' });
    const names = within(nav).getAllByRole('link').map((a) => a.textContent);
    expect(names).toEqual(['프로그램 안내', '다운로드', '업데이트 안내', '사용자 게시판']);   // 열쇠는 단추라 링크에 없다
    expect(within(nav).getByRole('link', { name: '프로그램 안내' })).toHaveAttribute('href', url('/#programs'));
    expect(within(nav).queryByRole('link', { name: /연구실 운영/ })).toBeNull();          // 닫힌 채로 시작
    const key = within(nav).getByRole('button', { name: /연구실 전용/ });
    fireEvent.click(key);
    expect(key).toHaveAttribute('aria-expanded', 'true');
    expect(within(nav).getByRole('link', { name: /연구실 운영/ })).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: /전략 지도/ })).toHaveAttribute('href', url('/lab/strategy'));
    expect(within(nav).queryByRole('link', { name: /협의체/ })).toBeNull();
    expect(within(nav).queryByText('관리자 전용')).toBeNull();
    expect(within(nav).queryByRole('link', { name: /연구실 전용 첫 화면/ })).toBeNull();
    expect(within(nav).queryByRole('link', { name: /문제 해결 사례/ })).toBeNull();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(within(nav).queryByRole('link', { name: /연구실 운영/ })).toBeNull();
  });

  it('관리자에게는 한 목록에 다섯 항목, 관리자만 여는 항목은 열쇠 표시', () => {
    render(<SiteBar me={{ name: '관리자', wb_admin: true, is_admin: true }} />);
    fireEvent.click(screen.getByRole('button', { name: /연구실 전용/ }));
    expect(screen.getByRole('link', { name: /협의체 과제 관리/ })).toHaveAttribute('target', '_blank');
    const panel = document.getElementById('sitebar-lab');
    expect(within(panel).getAllByRole('link').map((a) => a.querySelector('b').textContent))
      .toEqual(['연구실 운영', 'Hi-TESS 전략 지도', '협의체 과제 관리관리자 전용', '문제 해결 사례관리자 전용', '사용 통계관리자 전용']);
    expect(screen.getByRole('link', { name: /문제 해결 사례/ })).toHaveAttribute('href', url('/cases'));
    expect(screen.getByRole('link', { name: /사용 통계/ })).toHaveAttribute('href', url('/insights'));
  });

  it('본인 확인 전에는 열쇠가 확인하러 가는 링크', () => {
    render(<SiteBar />);
    expect(screen.getByRole('link', { name: '연구실 전용' })).toHaveAttribute('href', url('/lab'));
    expect(screen.queryByRole('button', { name: /연구실 전용/ })).toBeNull();
  });
});
