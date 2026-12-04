// 풍선 도움말: 화면을 처음 열면 중요한 곳을 차례로 가리키며 설명한다. 본 화면은 그 화면에 한 번만.
// 다시 보기 = 머리줄 '도움말'. 본 기록은 이 브라우저(localStorage)에 화면 이름만 남긴다(내용 없음).
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';

// 사람마다 따로(같은 브라우저에서 두 계정을 써도 섞이지 않게). 화면이 한 번 뜨면 바로 '본 화면'으로 친다 — 닫지 않고 다른 메뉴로 가도 다시 뜨지 않게.
const keyOf = (who) => 'ops_coach_seen_v2:' + (who || '');
const seen = (who) => { try { return JSON.parse(localStorage.getItem(keyOf(who)) || '[]'); } catch { return []; } };
const markSeen = (who, tab) => { try { localStorage.setItem(keyOf(who), JSON.stringify([...new Set([...seen(who), tab])])); } catch { /* 저장 못 해도 동작에는 지장 없음 */ } };

// 화면별 풍선. target = data-coach 이름. 없는 곳(빈 화면 등)은 건너뛴다.
export const COACH = {
  home: [
    ['start', '처음이면 여기 순서대로 하나씩 눌러 만들어요.'],
    ['band-cta', '다음 회의 준비 화면으로 가요. 답할 약속과 안건이 모여 있어요.'],
    ['act-tabs', '현업 문제예요. 열린 문제와, 해결한 뒤 다시 확인하기로 한 문제(다시 볼 것)를 골라 봐요.'],
    ['act-add', '설계부에서 온 요청이나 실무에서 생긴 문제를 바로 적어요.'],
    ['act-row', '줄을 누르면 오른쪽에 창이 열려요. 경과를 적고, 대응 시작 → 해결을 눌러요.'],
    ['home-hist', '최근에 끝난 회의예요. 그때 정한 것과 발표자료를 바로 열어요.'],
  ],
  meet: [
    ['meet-rail', '왼쪽 위에서 정기 회의를, 아래에서 날짜를 골라요. \'등록\'으로 새로 만들어요.'],
    ['agenda-add', '회의 전에 다룰 주제(안건)를 적어요.'],
    ['result', '회의가 끝나면 여기서 정한 것과 할 일, 실제 발표 자료를 한 번에 적어요.'],
    ['history-tab', '지난 회의와 보고는 여기서 날짜순으로 찾고, 그때 발표 자료를 바로 받아요.'],
    ['todo-tab', '회의에서 나온 할 일은 여기 모여요. 회신이 필요한 일도 여기서 챙겨요.'],
  ],
  task: [
    ['task-add', '연구실이 계속 관리할 기술을 적어요. 이름, 성숙도, 하는 일만 적어도 돼요.'],
    ['task-stages', '성숙도(연구 → 시범 적용 → 현업 적용 → 유지·고도화)로 골라 봐요.'],
    ['task-row', '줄을 누르면 그 기술 페이지가 열려요. 현업 문제, 보고한 회의, 이력이 한곳에 모여요.'],
    ['task-stagebar', '단계를 누르면 성숙도가 바뀌고 이력에 남아요.'],
  ],
  act: [
    ['iss-add', '설계부 요청이나 실무 문제를 적어요. 문제 한 줄과 요청한 곳만 적어도 돼요.'],
    ['iss-chips', '해결한 문제도 지우지 않고 남아요. 해결 목록과 찾기로 지난 문제를 다시 찾아요.'],
    ['iss-row', '줄을 누르면 경과를 적고, 해결한 뒤 다시 볼 날을 걸거나 이어진 문제를 만들어요.'],
  ],
  strat: [
    ['strat-table', '앱과 과제(업무영역) 전체를 묶음별로 한 줄씩 봐요. 줄을 누르면 그 영역이 열려요.'],
    ['strat-rail', '우리 실이 하는 일(업무영역)이에요. 하나를 고르면 지도가 열려요.'],
    ['strat-map', '이 영역과 얽힌 조직과 관계예요. 줄이나 칸을 누르면 고쳐요. 단계를 적은 영역은 단계 × 조직 격자로 보여요.'],
    ['strat-rel', '새 조직과의 관계는 여기서 더해요. 목록에 없는 조직이나 단계도 이 창에서 이름만 적어 바로 만들어요.'],
  ],
};

/** auto=false(개발자 계정)면 저절로 띄우지 않고 '도움말' 단추로만 연다. */
export default function Coach({ tab, ready, replay, onDone, who, auto = true }) {
  const steps = COACH[tab] || [];
  const [i, setI] = useState(-1);
  const [box, setBox] = useState(null);
  const bubble = useRef(null);

  const targetOf = useCallback((k) => document.querySelector('[data-coach="' + k + '"]'), []);
  const available = useCallback(() => steps.filter(([k]) => targetOf(k)), [steps, targetOf]);

  // 화면이 바뀌면(또는 다시 보기) 처음 보는 화면일 때만 연다.
  useEffect(() => {
    setI(-1);
    if (!ready || !steps.length) return undefined;
    if (!replay && (!auto || seen(who).includes(tab))) return undefined;
    const t = setTimeout(() => { if (available().length) { markSeen(who, tab); setI(0); } }, 400);
    return () => clearTimeout(t);
  }, [tab, ready, replay, who, auto]); // eslint-disable-line react-hooks/exhaustive-deps

  const list = i >= 0 ? available() : [];
  const cur = list[i];
  const close = useCallback(() => { markSeen(who, tab); setI(-1); setBox(null); onDone?.(); }, [who, tab, onDone]);

  useLayoutEffect(() => {
    if (!cur) return undefined;
    const el = targetOf(cur[0]);
    if (!el) return undefined;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const place = () => { const r = el.getBoundingClientRect(); setBox({ top: r.top, left: r.left, width: r.width, height: r.height }); };
    const t = setTimeout(place, 250);
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => { clearTimeout(t); window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true); };
  }, [cur, targetOf]);

  useEffect(() => {
    if (!cur) return undefined;
    bubble.current?.querySelector('button.primary')?.focus();
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [cur, close]);

  if (!cur || !box) return null;
  const below = box.top + box.height + 180 < window.innerHeight;
  const left = Math.max(12, Math.min(box.left, window.innerWidth - 332));
  const style = below ? { top: box.top + box.height + 12, left } : { top: Math.max(12, box.top - 12), left, transform: 'translateY(-100%)' };
  const last = i === list.length - 1;
  return (
    <>
      <div className="coachring" style={{ top: box.top - 4, left: box.left - 4, width: box.width + 8, height: box.height + 8 }} aria-hidden="true" />
      <div className={'coach ' + (below ? 'below' : 'above')} style={style} ref={bubble} role="dialog" aria-live="polite" aria-label="도움말">
        <p>{cur[1]}</p>
        <div className="coachfoot">
          <span className="m">{i + 1} / {list.length}</span>
          <button type="button" className="textbtn" onClick={close}>그만 보기</button>
          <button type="button" className="btn sm primary" onClick={() => (last ? close() : setI(i + 1))}>{last ? '알겠어요' : '다음'}</button>
        </div>
      </div>
    </>
  );
}
