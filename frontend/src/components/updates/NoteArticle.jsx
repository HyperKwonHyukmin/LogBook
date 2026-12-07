import { Link2 } from 'lucide-react';
import { useState } from 'react';
import { buttonClass } from '../ui/Button.jsx';
import { copyText } from '../../lib/files.js';
import { noteUrl } from '../../lib/updateNotes.js';

// 안내 글은 메인 페이지 공개 페이지(backend/app/portal/lb_updates.py)가 그린다(2026-12-07). 여기에는 관리 화면이 쓰는 작은 조각만 남았다.

/** 70 — 안내 분류 칩. */
export function KindBadge({ kind }) {
  if (!kind) return null;
  const tone = kind === '새 기능' ? 'bg-brand-subtle text-brand' : 'bg-n-100 text-n-700';
  return <span className={`inline-flex h-[18px] shrink-0 items-center rounded-xs px-1.5 text-micro font-medium ${tone}`}>{kind}</span>;
}

/** 공유 주소(공개 페이지) 복사 단추 — 사내 http 주소는 clipboard API 가 막혀 있을 수 있어 실패하면 주소를 직접 쓰라고 알린다. */
export function CopyLinkButton({ id, label = '링크 복사', className = '' }) {
  const [msg, setMsg] = useState('');
  async function onClick() {
    const ok = await copyText(noteUrl(id));
    setMsg(ok ? '복사됨' : '주소 표시줄의 주소를 쓰세요');
    setTimeout(() => setMsg(''), 1800);
  }
  return (
    <button type="button" onClick={onClick} title={noteUrl(id)} className={buttonClass('secondary', 'sm', className)}>
      <Link2 size={14} aria-hidden="true" />{msg || label}
    </button>
  );
}
