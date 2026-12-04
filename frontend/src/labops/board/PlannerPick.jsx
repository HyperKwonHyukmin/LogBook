// 현업, 기술 고치기 창 맨 위 '연구원 현황에서 가져오기': 가장 최근 주의 Teams 작업(세 팀)을 팀과 연구원별로 보이고,
// 고르면 그 작업으로 칸을 채운다(fromPlanner). 이미 적은 칸은 덮지 않는다. 넣은 기록에는 planner 칸이 남아 연구원 현황에 '넣음'으로 보인다.
import { useEffect, useMemo, useState } from 'react';
import { labApi } from '../api.js';
import { isSchedule } from '../labStatus.js';
import { fromPlanner, linkedRecord } from './fromPlanner.js';

let cache = null;                 // 창을 열 때마다 서버에 묻지 않게(같은 화면 동안 한 번)
function loadTasks() {
  if (!cache) {
    cache = labApi.status(null).then((s) => (s.teams || []).flatMap((tm) => (tm.tasks || [])
      .filter((t) => !isSchedule(t))
      .map((t) => ({ t, team: tm.team }))));
    cache.catch(() => { cache = null; });
  }
  return cache;
}
export function resetPlannerCache() { cache = null; }

const empty = (x) => x == null || x === '' || (Array.isArray(x) && !x.length);

export default function PlannerPick({ id, kind, db, all, setAll }) {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState('');
  const [q, setQ] = useState('');
  useEffect(() => {
    let alive = true;
    loadTasks().then((r) => { if (alive) setRows(r); }, () => { if (alive) setErr('연구원 현황을 읽지 못했습니다.'); });
    return () => { alive = false; };
  }, []);
  const groups = useMemo(() => {
    const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hit = (r) => words.every((w) => [r.t.name, r.t.bucket, r.team].join(' ').toLowerCase().includes(w));
    const out = new Map();
    for (const r of (rows || []).filter(hit)) {
      const key = r.team + ', ' + (r.t.bucket || '버킷 없음');
      if (!out.has(key)) out.set(key, []);
      out.get(key).push(r);
    }
    return [...out.entries()];
  }, [rows, q]);

  if (all.planner) {
    return (
      <p className="plannerlink">
        <span className="lbl">Teams 작업</span>{all.planner.name}<span className="m"> ({[all.planner.team, all.planner.bucket].filter(Boolean).join(', ')})</span>
        <button type="button" className="link" onClick={() => setAll({ planner: null })}>연결 끊기</button>
      </p>
    );
  }
  const pick = (key) => {
    const r = (rows || []).find((x) => x.t.id === key);
    if (!r) return;
    const fill = fromPlanner(kind, r.t, r.team, db);
    // 이미 적은 칸은 그대로 둔다(제목을 먼저 적고 나서 고를 수도 있다).
    const patch = {};
    for (const [k, v] of Object.entries(fill)) if (k === 'planner' || k.startsWith('_new_') || empty(all[k])) patch[k] = v;
    if (patch.org_id === undefined) delete patch[Object.keys(patch).find((k) => k.startsWith('_new_'))];
    setAll(patch);
  };
  return (
    <div className="plannerpick">
      <input type="search" aria-label="연구원 현황 작업 찾기" placeholder="찾기: 작업 이름, 연구원" value={q} onChange={(e) => setQ(e.target.value)} />
      <select id={id} value="" onChange={(e) => pick(e.target.value)} disabled={!rows}>
        <option value="">{err || (!rows ? '읽는 중…' : groups.length ? '연구원 현황의 작업 고르기' : '맞는 작업이 없습니다')}</option>
        {groups.map(([label, list]) => (
          <optgroup key={label} label={label}>
            {list.map(({ t }) => {
              const done = linkedRecord(db, kind, t.id);
              return <option key={t.id} value={t.id} disabled={!!done}>{t.name}{t.status === '완료' ? ' (완료)' : ''}{done ? ' (이미 넣음)' : ''}</option>;
            })}
          </optgroup>))}
      </select>
    </div>
  );
}
