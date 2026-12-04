// 76 — 운영 기록(옛 LeaderBoard)을 연구실 운영 화면 안에 여는 틀: 쓸 수 있는지 확인, 볼 기록 고르기(내 기록, 보기 허용받은 예제), 화면.
// 브라우저 암호화는 없앴다(2026-11-30 사용자 결정). 기록은 서버에 평문 JSON 으로 저장된다.
import { useMemo } from 'react';
import { sharedSource } from '../api.js';
import OpsWorkspace from './OpsWorkspace.jsx';
import './ops.css';

function Card({ title, children }) {
  return (
    <div className="lb-root">
      <div className="lockwrap"><div className="lockcard"><h1>{title}</h1>{children}</div></div>
    </div>
  );
}

/** 고를 수 있는 기록: 내 기록(쓸 수 있을 때)과 나에게 보기를 허용한 사람의 기록. */
export function boardChoices(access) {
  if (!access) return [];
  const own = access.can_write ? [{ owner: null, label: '내 기록' }] : [];
  const shared = (access.shared || []).map((s) => ({ owner: s.employee_id, label: (s.name || s.employee_id) + ' 님의 예제 보기(보기 전용)' }));
  return [...own, ...shared];
}

/**
 * access = GET /board/access 결과(없으면 읽는 중), accessError = 그 오류.
 * choice = 고른 기록(undefined = 아직 안 고름, null = 내 기록, 사번 = 그 사람의 예제). 탭을 오가도 유지되게 LabOpsApp 이 들고 있다.
 */
export default function BoardArea({ access, accessError, choice, onChoose, pending = null, onPending = null }) {
  const options = boardChoices(access);
  const picked = choice !== undefined ? choice : options.length === 1 ? options[0].owner : undefined;
  const source = useMemo(() => (picked ? sharedSource(picked) : null), [picked]);

  if (accessError) return <Card title="운영 기록을 열지 못했습니다"><p>잠시 뒤 다시 열어 주세요.</p></Card>;
  if (!access) return <Card title="운영 기록"><p>확인하는 중</p></Card>;
  if (!options.length) {
    return (
      <Card title="쓸 수 있는 기록이 없습니다">
        <p>운영 기록은 쓰기를 허용받은 사람과, 그 사람이 보기를 허용한 사람만 엽니다.</p>
      </Card>
    );
  }
  const valid = picked === null ? access.can_write : options.some((o) => o.owner === picked);
  if (picked === undefined || !valid) {
    return (
      <Card title="어느 계정을 볼까요?">
        <p>다른 사람이 예제로 보여 주는 기록은 <b>보기만</b> 할 수 있습니다.</p>
        <div className="lb-account-list">
          {options.map((o) => (
            <button type="button" key={o.owner || 'own'} className={'btn' + (o.owner ? '' : ' primary')} onClick={() => onChoose(o.owner)}>{o.label}</button>
          ))}
        </div>
      </Card>
    );
  }
  const onSwitch = options.length > 1 ? () => onChoose(undefined) : null;
  if (picked) {
    const owner = access.shared.find((s) => s.employee_id === picked);
    return <OpsWorkspace key={'view-' + picked} source={source} readOnly viewOwner={owner?.name || picked} onSwitch={onSwitch} who={access.employee_id} />;
  }
  return <OpsWorkspace key="own" onSwitch={onSwitch} who={access.employee_id} pending={pending} onPending={onPending} />;
}
