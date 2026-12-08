import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import SiteBar from './SiteBar.jsx';

// 사이트 메뉴(2026-12-08): 포털 views.site_nav 와 같은 항목. 협의체는 WorkBench 관리자에게만 새 탭으로, 사례는 관리자에게만.
describe('SiteBar', () => {
  it('연구실 구성원에게 연구실 전용 아래 화면을 펼친다', () => {
    render(<SiteBar me={{ name: '연구원', wb_admin: false, is_admin: false }} />);
    const nav = screen.getByRole('navigation', { name: 'Hi-TESS' });
    expect(within(nav).getByRole('link', { name: /연구실 운영/ })).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: /전략 지도/ })).toHaveAttribute('href', `http://${window.location.hostname}/lab/strategy`);
    expect(within(nav).queryByRole('link', { name: /협의체/ })).toBeNull();
    expect(within(nav).queryByRole('link', { name: '문제 해결 사례' })).toBeNull();
    expect(within(nav).queryByRole('link', { name: '사용 통계' })).toBeNull();
  });

  it('WorkBench 관리자에게 협의체를 새 탭으로, 관리자에게 사례를 보인다', () => {
    render(<SiteBar me={{ name: '관리자', wb_admin: true, is_admin: true }} />);
    const council = screen.getByRole('link', { name: /협의체 과제 관리/ });
    expect(council).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: '문제 해결 사례' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '사용 통계' })).toHaveAttribute('href', `http://${window.location.hostname}/insights`);
  });

  it('본인 확인 전에는 펼침 없이 링크만', () => {
    render(<SiteBar />);
    expect(screen.getByRole('link', { name: '연구실 전용' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /전략 지도/ })).toBeNull();
  });
});
