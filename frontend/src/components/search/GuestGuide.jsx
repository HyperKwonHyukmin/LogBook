import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Info, Upload, X } from 'lucide-react';
import { buttonClass } from '../ui/Button.jsx';

/** 89 — LV1(게스트) 안내 줄. 숨긴 것은 이 브라우저에만 기억한다(서버 설정까지는 필요 없다). */
export const GUEST_GUIDE_KEY = 'logbook_guest_guide_hidden';

function hiddenNow() {
  try { return localStorage.getItem(GUEST_GUIDE_KEY) === '1'; } catch { return false; }
}

/**
 * LV1 은 공유 자료만 본다(2026-12-10 기준 12건). 남의 자료를 찾는 기능보다 '내 모델을 올려 점검하는 도구'가 쓸모 있어서
 * 그 길과 WorkBench 보내기를 알린다. level 이 1 이 아니면 아무것도 그리지 않는다.
 */
export default function GuestGuide({ level }) {
  const [hidden, setHidden] = useState(hiddenNow);
  if (level !== 1 || hidden) return null;
  const hide = () => {
    try { localStorage.setItem(GUEST_GUIDE_KEY, '1'); } catch { /* 기억 못 해도 이번에는 닫는다 */ }
    setHidden(true);
  };
  return (
    <div role="note" aria-label="게스트 안내"
         className="flex flex-wrap items-start gap-x-3 gap-y-2 border-b border-n-200 bg-n-25 px-5 py-3 text-meta text-n-700">
      <Info size={15} aria-hidden="true" className="mt-0.5 shrink-0 text-brand" />
      <div className="min-w-0 flex-1 space-y-1">
        <p className="text-ui font-medium text-n-900">게스트(LV1)는 공유된 자료만 봅니다. 구조시스템연구실 자료는 LV2 이상이 봅니다.</p>
        <p>내 BDF 를 올리면 3D 로 보고 절점 점검과 해석 검증까지 할 수 있습니다. 올린 자료는 '나만 보기'로 두면 나와 관리자, 따로 열람을 허락받은 사람만 봅니다.</p>
        <p>WorkBench 에서 돌린 해석은 WorkBench My Projects 에서 LogBook 으로 보내면 '올리기와 확정'에 들어옵니다.</p>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <Link to="/inbox" className={buttonClass('secondary', 'sm')}><Upload size={14} aria-hidden="true" />내 모델 올리기</Link>
        <button type="button" onClick={hide} aria-label="게스트 안내 닫기" title="다시 보지 않기"
                className="flex h-7 w-7 items-center justify-center rounded-sm text-n-500 transition-colors duration-150 hover:bg-n-100 hover:text-n-900">
          <X size={14} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
