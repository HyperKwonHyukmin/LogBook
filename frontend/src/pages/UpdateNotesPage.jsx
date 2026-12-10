import { useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { api, tokenStore } from '../api/client.js';
import { noteUrl, writeSeen } from '../lib/updateNotes.js';

/** 로그인한 사람이 앱에서 안내로 갈 때 '본 기록'을 남기고 넘길 때까지 기다리는 한도(서버가 느려도 오래 붙잡지 않게). */
export const SEEN_WAIT_MS = 1500;

/**
 * 70 — /update-notes, /update-notes/:noteId. 글은 메인 페이지 공개 페이지(hitess.hd.com/lbupdates, 로그인 없음)가 그린다
 * (2026-12-07 사용자 결정: WorkBench 안내처럼 로그인 밖으로, 공간은 따로). 이 화면은 그리로 넘기기만 한다.
 * 로그인한 사람이면 최신 안내를 본 것으로 적어 계정 메뉴의 '새 글' 숫자를 지운다. 옛 공유 주소(9095/update-notes/<id>)도 이 길로 열린다.
 */
export default function UpdateNotesPage({ go = (url) => window.location.replace(url) }) {
  const { noteId } = useParams();
  const target = noteUrl(noteId);

  useEffect(() => {
    let done = false;
    const leave = () => { if (!done) { done = true; go(target); } };
    if (!tokenStore.get()) { leave(); return undefined; }
    const timer = setTimeout(leave, SEEN_WAIT_MS);
    api('/update-notes')
      .then((r) => writeSeen((r?.items || []).map((it) => it.id)))   // 지금 목록 전부를 본 것으로(계획 88)
      .catch(() => {})
      .finally(() => { clearTimeout(timer); leave(); });
    return () => clearTimeout(timer);
  }, [target]);   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <main className="mx-auto max-w-[560px] px-6 py-16 text-body text-n-700">
      <p role="status">업데이트 안내로 이동합니다.</p>
      <p className="mt-2 text-meta text-n-600">
        넘어가지 않으면 <a className="text-brand underline underline-offset-2" href={target}>{target}</a> 을 여세요.
      </p>
    </main>
  );
}
