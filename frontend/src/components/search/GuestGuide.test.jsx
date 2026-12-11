import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, test } from 'vitest';
import GuestGuide, { GUEST_GUIDE_KEY } from './GuestGuide.jsx';

const show = (level) => render(<MemoryRouter><GuestGuide level={level} /></MemoryRouter>);
afterEach(() => localStorage.clear());

test('LV1 에게만 보인다', () => {
  const { unmount } = show(2);
  expect(screen.queryByRole('note', { name: '게스트 안내' })).toBeNull();
  unmount();
  show(1);
  expect(screen.getByRole('note', { name: '게스트 안내' })).toBeTruthy();
  expect(screen.getByRole('link', { name: /내 모델 올리기/ }).getAttribute('href')).toBe('/inbox');
});

test('닫으면 다시 보이지 않는다', () => {
  const { unmount } = show(1);
  fireEvent.click(screen.getByRole('button', { name: '게스트 안내 닫기' }));
  expect(screen.queryByRole('note', { name: '게스트 안내' })).toBeNull();
  expect(localStorage.getItem(GUEST_GUIDE_KEY)).toBe('1');
  unmount();
  show(1);
  expect(screen.queryByRole('note', { name: '게스트 안내' })).toBeNull();
});
