// 운영 기록(76, 옛 LeaderBoard) 화면 틀: 기록 머리줄(보기 전용 표시, 도움말, 사용법, 설정), 화면 본체, 상세 서랍, 고치기 창, 알림(되돌리기).
// 위쪽 탭(대시보드, 현업, 기술, 회의와 보고, 연구실 전략)은 연구실 운영 머리줄(LabOpsApp)에 있고, 둘 다 주소 # 로 같은 화면을 가리킨다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { CHOICE_KEYS, choices, replyPlan, reschedule, taskStage, todayKst } from './opsFilters.js';
import { boardApi, errorText, ReadOnlyError } from '../api.js';
import { ConflictError, useOpsData } from './useOpsData';
import ChoicesEditor from './ChoicesEditor';
import { RecordForm, blank, KIND_LABEL, NEW_VALUE, newNameKey, choiceFieldsOf } from './editors';
import { ActState, Who } from './parts';
import { fmtD, nowKst, withObj } from './format';
import { ActionDetail, HomeBand, HomeView, MeetView, PeopleList } from './views';
import { TaskView } from './TaskPage';
import { IssueDetail, IssueDot, IssueView } from './IssueView';
import GuideView from './GuideView';
import StrategyView from './StrategyView';
import ResultDialog from './ResultDialog';
import Coach, { COACH } from './Coach';
import { blank as blankRecord } from './editors';
import { newId } from './uuid.js';
import { BOARD_TABS } from './tabs.js';

const api = { ...boardApi, errorText, ReadOnlyError };

// 업무관리 위주라 '사람' 메뉴는 두지 않는다(담당자 목록은 설정 안에).
const TABS = BOARD_TABS;
// 현업 서랍의 상태 단추. 해결은 해결 방법이 비었으면 고치기 창으로(적어 두게).
const ISSUE_NEXT = {
  접수: [['대응 중', '대응 시작', 'primary'], ['보류', '보류']],
  '대응 중': [['해결', '해결', 'green'], ['보류', '보류']],
  보류: [['대응 중', '다시 대응', 'primary']],
  해결: [['대응 중', '다시 열기']],
};
// 이력에 남길 칸. 사람 번호는 이름으로, 날짜는 짧게 적는다.
const HISTORY_FIELDS = {
  action: [['work_status'], ['report_status'], ['owner_person_id', '담당'], ['due', '기한']],
  task: [['status', '성숙도'], ['owner_person_id', '담당'], ['milestone_due', '목표 기한']],
  meeting: [['status']],
  area: [['target_position', '목표 위치']],
  tactic: [['status'], ['due', '기한']],
  relation: [['type', '관계'], ['basis', '근거']],
  issue: [['status'], ['owner_person_id', '담당'], ['due', '답할 기한'], ['follow_on', '다시 볼 날']],
};

function readHash() {
  const [tab, id] = window.location.hash.slice(1).split('/');
  return { tab: TABS.some((t) => t[0] === tab) ? tab : 'home', id: id || null };
}

function Toast({ toast, onUndo }) {
  return (
    <div className={'toast' + (toast ? ' show' : '')} role="status" aria-live="polite">
      {toast && <><span>{toast.msg}</span>{toast.undo && <button type="button" onClick={onUndo}>되돌리기</button>}</>}
    </div>
  );
}

function SmallDialog({ title, children, onClose, onSubmit, submitLabel, busy, err }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="modalwrap" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <form className="modal" role="dialog" aria-modal="true" aria-label={title} onSubmit={(e) => { e.preventDefault(); onSubmit(); }} noValidate>
        <div className="dh"><h2>{title}</h2><button type="button" className="btn sm ghostnavy" onClick={onClose}>닫기</button></div>
        <div className="formbody">{children}</div>
        <div className="formfoot"><div className="err" role="alert">{err}</div>
          <button type="button" className="btn" onClick={onClose}>취소</button>
          <button type="submit" className="btn primary" disabled={busy}>{busy ? '처리하는 중…' : submitLabel}</button></div>
      </form>
    </div>
  );
}

function PostponeDialog({ meeting, onClose, onDone }) {
  const [to, setTo] = useState(meeting.starts_at || '');
  const [reason, setReason] = useState('');
  const [err, setErr] = useState('');
  return (
    <SmallDialog title="일정 변경" onClose={onClose} submitLabel="옮기기" err={err}
      onSubmit={() => { if (!to) { setErr('새 일시를 넣으세요.'); return; } if (to === meeting.starts_at) { setErr('지금 일시와 같습니다.'); return; } onDone(to, reason.trim() || null); }}>
      <p className="m">같은 회차의 일시만 바꾸고 이력을 남깁니다. 지금: {fmtD(meeting.starts_at)}</p>
      <div className="frow"><label htmlFor="pp-to">새 일시</label><input id="pp-to" type="datetime-local" value={to} onChange={(e) => setTo(e.target.value)} autoFocus /></div>
      <div className="frow"><label htmlFor="pp-r">이유</label><input id="pp-r" type="text" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
    </SmallDialog>
  );
}

function UploadDialog({ db, meeting, onClose, onDone }) {
  const [file, setFile] = useState(null);
  const [role, setRole] = useState('제출본');
  const [agenda, setAgenda] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const ags = db.agendas.filter((a) => a.meeting_id === meeting.id);
  return (
    <SmallDialog title="발표본 올리기" onClose={onClose} submitLabel="올리기" busy={busy} err={err}
      onSubmit={async () => {
        if (!file) { setErr('파일을 고르세요.'); return; }
        setBusy(true); setErr('');
        try { await onDone(file, { meeting_id: meeting.id, agenda_id: agenda || null, role, submitted_on: role === '제출본' ? ((meeting.starts_at || '').slice(0, 10) < todayKst() ? meeting.starts_at.slice(0, 10) : todayKst()) : null }); } catch (e) { setErr(api.errorText(e, e?.message || '올리지 못했습니다.')); setBusy(false); }
      }}>
      <p className="m">파일은 서버 폴더에 그대로 올라갑니다. 50MB까지.</p>
      <div className="frow"><label htmlFor="up-f">파일</label><input id="up-f" type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} autoFocus /></div>
      <div className="frow"><label htmlFor="up-r">구분</label>
        <select id="up-r" value={role} onChange={(e) => setRole(e.target.value)}><option value="제출본">제출본(이 회차에 고정)</option><option value="참고">참고</option></select></div>
      {ags.length > 0 && <div className="frow"><label htmlFor="up-a">안건</label>
        <select id="up-a" value={agenda} onChange={(e) => setAgenda(e.target.value)}><option value="">회차 전체</option>{ags.map((a) => <option key={a.id} value={a.id}>{a.title}</option>)}</select></div>}
    </SmallDialog>
  );
}

const personText = (p) => (p.name ? p.name + ' (' + p.employee_id + ')' : p.employee_id);

/** 예제로 보여 주기: 볼 수 있는 사번을 고른다. 고른 사람은 보기 전용(서버에도 쓰기 길이 없다). */
function ShareSettings({ notify }) {
  const [st, setSt] = useState(null);
  const [sel, setSel] = useState([]);
  const [msg, setMsg] = useState('');
  const [loadErr, setLoadErr] = useState('');
  const [busy, setBusy] = useState('');
  const [q, setQ] = useState('');
  const take = (s) => { setSt(s); setSel((s.viewers || []).map((v) => v.employee_id)); };
  useEffect(() => {
    api.getShare().then(take).catch((e) => setLoadErr(api.errorText(e)));
  }, []);
  const run = async (which, job) => {
    if (busy) return;                               // 한 번에 하나(끄기 뒤에 앞선 저장이 되살리지 않게)
    setBusy(which); setMsg('');
    try { await job(); } catch (e) { setMsg(api.errorText(e, e?.message || '처리하지 못했습니다.')); } finally { setBusy(''); }
  };
  const toggle = (id) => setSel((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id].sort()));
  const saved = st ? st.viewers.map((v) => v.employee_id) : [];
  const changed = st && (sel.length !== saved.length || sel.some((x) => !saved.includes(x)));
  // 고른 사람이 후보 목록에서 빠졌어도(퇴사, 소속 변경) 보이고 뺄 수 있게 합쳐 보인다.
  const people = st ? [...st.viewers.filter((v) => !st.candidates.some((c) => c.employee_id === v.employee_id)), ...st.candidates] : [];
  const word = q.trim().toLowerCase();
  const shown = word ? people.filter((p) => sel.includes(p.employee_id) || (p.name || '').toLowerCase().includes(word) || p.employee_id.toLowerCase().includes(word)) : people;
  return (
    <div className="setblock lb-share">
      <h2>예제로 보여 주기</h2>
      <p className="m">고른 사람은 연구실 운영에서 '어느 계정을 볼까요?'로 내 기록을 골라 <b>보기만</b> 할 수 있습니다. 고치기, 지우기, 올리기는 서버에서 막힙니다. 발표본 받기는 됩니다.</p>
      <p className="m">기록은 서버에 평문으로 저장됩니다. 서버와 DB 관리자는 내용을 볼 수 있습니다.</p>
      <div className="err" role="alert">{loadErr}</div>
      {st && <>
        <p className={'lb-share-state' + (st.viewers.length ? ' on' : '')}>{st.viewers.length ? '볼 수 있는 사람 ' + st.viewers.length + '명: ' + st.viewers.map(personText).join(', ') : '아직 보여 주지 않습니다'}</p>
        <fieldset className="lb-share-ids">
          <legend>볼 수 있는 사람</legend>
          {people.length > 6 && <input type="search" className="lb-share-q" aria-label="이름이나 사번으로 찾기" placeholder="이름이나 사번으로 찾기" value={q} onChange={(e) => setQ(e.target.value)} />}
          {people.length === 0 && <p className="m">고를 수 있는 사람이 없습니다.</p>}
          {shown.map((p) => (
            <label key={p.employee_id} className="lb-share-id"><input type="checkbox" checked={sel.includes(p.employee_id)} onChange={() => toggle(p.employee_id)} />{personText(p)}</label>
          ))}
        </fieldset>
        <div className="err" role="alert">{msg}</div>
        <div className="toolbar">
          <button className="btn primary" type="button" disabled={!changed || !!busy} onClick={() => run('ids', async () => {
            const next = await api.putShareViewers(sel);
            take(next);
            notify(next.viewers.length ? '볼 수 있는 사람을 ' + next.viewers.length + '명으로 바꿨습니다.' : '볼 수 있는 사람을 모두 뺐습니다.');
          })}>{busy === 'ids' ? '저장하는 중…' : '저장'}</button>
          {st.viewers.length > 0 && <button className="btn" type="button" disabled={!!busy} onClick={() => {
            if (!window.confirm('보여 주기를 끕니다. 고른 사람이 모두 빠집니다. 계속할까요?')) return;
            run('off', async () => { take(await api.deleteShare()); notify('보여 주기를 껐습니다.'); });
          }}>보여 주기 끄기</button>}
        </div>
      </>}
    </div>
  );
}

function SettingsView({ ctx, notify }) {
  return (
    <div className="limit narrow">
      <div className="pagehead"><h1>설정</h1></div>
      <section className="panel settings">
        <PeopleList ctx={ctx} />
        <ChoicesEditor ctx={ctx} notify={notify} />
        <ShareSettings notify={notify} />
      </section>
    </div>
  );
}

/** source/readOnly/viewOwner = 남의 기록을 볼 때(보기 전용). who = 풍선 도움말 '본 화면' 기록을 사람마다 나누는 열쇠(사번). */
export default function OpsWorkspace({ onSwitch = null, who = '', source = null, readOnly = false, viewOwner = null }) {
  const data = useOpsData(source);
  const { db } = data;
  const [loadErr, setLoadErr] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [{ tab: hashTab, id: routeId }, setRoute] = useState(readHash);
  const tab = readOnly && hashTab === 'settings' ? 'home' : hashTab;
  const [range, setRange] = useState(7);
  const [ui, setUiState] = useState(() => ({ homeAct: 'due', homeTodo: 'decide', weekOpen: null, act: { kind: 'open', owner: null }, iss: { kind: 'open', q: '' }, series: null, meeting: readHash().tab === 'meet' ? readHash().id : null, strat: { tab: 'table', area: null, org: null }, meetMode: 'by', hist: { series: '', period: '1y', q: '' } }));
  const [drawer, setDrawer] = useState(null);           // { type: 'action'|'task'|'issue', id }
  const [form, setForm] = useState(null);               // { initial, focus, title }
  const [dialog, setDialog] = useState(null);           // { type: 'postpone'|'upload', meeting }
  const formReturn = useRef(null);                     // 고치기 창을 닫으면 초점을 돌려줄 곳(서랍 안의 단추일 수도 있다)
  const [toast, setToast] = useState(null);
  const [coachReplay, setCoachReplay] = useState(0);
  useEffect(() => { setCoachReplay(0); }, [tab]);   // 다시 보기는 그 화면에서 한 번만
  const toastTimer = useRef(0);
  const back = useRef(null);
  const lastFocus = useRef(null);
  const today = todayKst();

  const setUi = useCallback((patch) => setUiState((u) => ({ ...u, ...patch })), []);

  const load = useCallback(async () => {
    setLoadErr('');
    try { await data.load(); setLoaded(true); } catch (e) { setLoadErr(api.errorText(e)); }
  }, [data.load]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const onHash = () => {
      const next = readHash();
      setRoute(next);
      if (next.tab === 'meet' && next.id) setUiState((u) => ({ ...u, meeting: next.id, series: null }));
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const go = useCallback((t, id) => {
    window.location.hash = t + (id ? '/' + id : '');
    setRoute({ tab: t, id: id || null });
    setDrawer(null);
    window.scrollTo(0, 0);
  }, []);

  const notify = useCallback((msg, undo) => {
    clearTimeout(toastTimer.current);
    setToast({ msg, undo: undo || null });
    toastTimer.current = setTimeout(() => setToast(null), undo ? 7000 : 2800);
  }, []);

  useEffect(() => () => clearTimeout(toastTimer.current), []);

  const fail = useCallback((e) => {
    notify(e instanceof ConflictError ? e.message : api.errorText(e, e?.message || '저장하지 못했습니다.'));
  }, [notify]);

  // 뒤 화면은 서랍·창이 열린 동안 초점을 받지 않는다.
  const overlay = !!(drawer || form || dialog);
  useEffect(() => {
    if (!back.current) return;
    if (overlay) back.current.setAttribute('inert', ''); else back.current.removeAttribute('inert');
  }, [overlay]);
  const drawerRef = useRef(null);
  useEffect(() => {
    const el = drawerRef.current;
    if (!el) return;
    if (form || dialog) el.setAttribute('inert', ''); else el.removeAttribute('inert');
  }, [form, dialog]);
  const remember = () => { if (!overlay) lastFocus.current = document.activeElement; };
  const restore = () => { const el = lastFocus.current; setTimeout(() => { if (el && document.contains(el)) el.focus(); }, 0); };

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && drawer && !form && !dialog) { setDrawer(null); restore(); } };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [drawer, form, dialog]);

  /** 상태 칸이 바뀌면 이력을 붙인다. */
  const show = (field, v) => {
    if (v == null || v === '') return '미정';
    if (field.endsWith('_person_id')) return db.byId.get(v)?.name || '(지운 사람)';
    if (field === 'due' || field.endsWith('_due')) return fmtD(v);
    return v;
  };
  const withHistory = (prev, next) => {
    const fields = HISTORY_FIELDS[next.kind] || [];
    const changes = prev
      ? fields.filter(([f]) => (prev[f] ?? null) !== (next[f] ?? null) && !(f === 'report_status' && !next.report_required))
        .map(([f, label]) => (label ? label + ' ' : '') + show(f, prev[f]) + ' → ' + show(f, next[f]))
      : (HISTORY_FIELDS[next.kind] || next.kind === 'decision' ? [next.supersedes_id ? '앞선 결정을 바꿈' : '생성'] : []);
    if (next.kind === 'org' && prev && prev.name && prev.name !== next.name) {
      next = { ...next, former_names: [...(next.former_names || []), { name: prev.name, until: today }] };
    }
    if (!changes.length) return next;
    return { ...next, history: [...(next.history || []), ...changes.map((text) => ({ at: today, text }))] };
  };

  const dbRef = useRef(db);
  dbRef.current = db;

  const saveRecord = useCallback(async (value, baseRev) => {
    const prev = value.id ? db.byId.get(value.id) : null;
    const saved = await data.save(withHistory(prev, value), { baseRev });
    // 주 보고 회의(lead)는 한 회의체만.
    // 본 저장은 이미 끝났다. 여기서 실패해도 저장 실패로 보이면 안 되므로 따로 알린다.
    if (saved.kind === 'series' && saved.lead) {
      const others = db.series.filter((s) => s.id !== saved.id && s.lead);
      const results = await Promise.allSettled(others.map((s) => data.save({ ...s, lead: false }, { baseRev: data.rev(s.id) })));
      if (results.some((r) => r.status === 'rejected')) {
        notify('저장했습니다. 다만 다른 회의체의 "주 보고 회의" 표시를 끄지 못했습니다. 그 회의체를 열어 직접 끄세요.');
      }
    }
    return saved;
  }, [data, db]); // eslint-disable-line react-hooks/exhaustive-deps

  // 관계 창에서 '+ 새로 만들기'를 고른 칸: 같은 이름이 이미 있으면 그것을 쓰고, 없으면 먼저 만든다.
  // (저장이 중간에 실패해 다시 눌러도 같은 이름을 다시 만들지 않는다.)
  const makeNew = useCallback(async (value) => {
    const v = { ...value };
    const same = (a, b) => (a || '').trim().toLowerCase() === (b || '').trim().toLowerCase();
    if ((v.kind === 'relation' || v.kind === 'issue') && v.org_id === NEW_VALUE) {
      const name = v[newNameKey('org_id')].trim();
      const hit = db.orgs.find((o) => same(o.name, name));
      v.org_id = hit ? hit.id : (await saveRecord(blank('org', { name }))).id;
    }
    if (v.kind === 'relation' && v.stage_id === NEW_VALUE) {
      const name = v[newNameKey('stage_id')].trim();
      const area = data.get(v.area_id);
      const hit = (area?.stages || []).find((s) => same(s.name, name));
      if (hit) v.stage_id = hit.id;
      else {
        const st = { id: newId(), name, our_role: null };
        await saveRecord({ ...area, stages: [...(area.stages || []), st] }, data.rev(area.id));
        v.stage_id = st.id;
      }
    }
    // 고르기 목록의 '+ 새 항목': 목록 끝에 더하고(이미 있으면 그대로) 그 이름을 값으로.
    const lists = {};
    for (const f of choiceFieldsOf(v.kind)) {
      if (v[f.name] !== NEW_VALUE) continue;
      const name = (v[newNameKey(f.name)] || '').trim();
      const cur = lists[f.choice] || choices(db, f.choice);
      const hit = cur.find((c) => same(c, name));
      v[f.name] = hit || name;
      if (!hit) lists[f.choice] = [...cur, name];
    }
    if (Object.keys(lists).length) await saveChoices(lists);
    for (const k of Object.keys(v)) if (k.startsWith('_new_')) delete v[k];
    return v;
  }, [db, data, saveRecord]); // eslint-disable-line react-hooks/exhaustive-deps

  /** 고르기 목록 저장(choices 기록 하나). renames = [[key, 옛 이름, 새 이름]] 이면 그 값을 쓰는 기록도 바꾼다. */
  const saveChoices = async (lists, renames = []) => {
    const db = dbRef.current;   // 설정 화면에서 부를 때도 지금 값으로
    const rec = db.choices[0] || blank('choices', { lists: {} });
    const cur = data.get(rec.id) || rec;
    await saveRecord({ ...cur, lists: { ...(cur.lists || {}), ...lists } }, data.rev(rec.id));
    let changed = 0;
    for (const [key, from, to] of renames) {
      const def = CHOICE_KEYS[key];
      const list = def.kind === 'area' ? db.areas : db.relations;
      for (const r of list.filter((x) => x[def.field] === from)) { await saveRecord({ ...(data.get(r.id) || r), [def.field]: to }, data.rev(r.id)); changed += 1; }
    }
    return changed;
  };

  // 보기 전용: 고치기 창, 상태 바꾸기, 일정 변경, 올리기를 열지 않고 알린다(서버에도 쓰기 길이 없다).
  const viewOnly = useCallback(() => { notify('보기 전용입니다. ' + viewOwner + ' 님의 예제는 고칠 수 없습니다.'); }, [notify, viewOwner]);
  const edit = useCallback((record, focus, title) => {
    if (readOnly) { viewOnly(); return; }
    remember();
    formReturn.current = document.activeElement;
    // 예전 과제 상태(진행·종료 등)는 성숙도로 바꿔 채운다.
    const initial = record.kind === 'task' ? { ...record, status: taskStage(record) } : record;
    setForm({ initial, focus: focus || null, title, baseRev: data.rev(record.id), n: Date.now() });
  }, [overlay, data]); // eslint-disable-line react-hooks/exhaustive-deps
  const add = useCallback((kind, extra, title) => edit(blank(kind, extra), null, title), [edit]);
  const closeForm = useCallback(() => {
    setForm(null);
    const el = formReturn.current;
    // 서랍의 inert 는 다음 렌더에서 풀린다. 먼저 풀어야 서랍 안 단추로 초점을 돌려줄 수 있다.
    setTimeout(() => {
      drawerRef.current?.removeAttribute('inert');
      if (el && document.contains(el)) el.focus(); else if (!drawer) restore();
    }, 0);
  }, [drawer]); // eslint-disable-line react-hooks/exhaustive-deps

  const openAction = useCallback((id) => { remember(); setForm(null); setDrawer({ type: 'action', id }); }, [overlay]); // eslint-disable-line react-hooks/exhaustive-deps
  // 기술은 서랍이 아니라 페이지(#task/<id>): 쌓이는 것이 많고 주소로 바로 열 수 있게.
  const openTask = useCallback((id) => { setForm(null); go('task', id); }, [go]);
  const openMeeting = useCallback((id) => {
    const m = db.byId.get(id);
    setUi({ series: m?.series_id || null, meeting: id, meetMode: 'by' });
    go('meet', id);
  }, [db, go, setUi]);
  const openIssue = useCallback((id) => { remember(); setForm(null); setDrawer({ type: 'issue', id }); }, [overlay]); // eslint-disable-line react-hooks/exhaustive-deps
  // 회의 할 일 목록은 회의와 보고 안 '회의 할 일' 탭.
  const openActs = useCallback((kind, owner = null) => { setUi({ act: { kind, owner }, meetMode: 'todo' }); go('meet'); }, [go, setUi]);
  const openIssues = useCallback((kind) => { setUi({ iss: { kind, q: '' } }); go('act'); }, [go, setUi]);

  /** 상태를 바꾸고 7초 동안 되돌리기. */
  const change = useCallback(async (record, patch, msg) => {
    if (readOnly) { viewOnly(); return; }
    try {
      const saved = await saveRecord({ ...record, ...patch }, data.rev(record.id));
      const savedRev = data.rev(record.id);
      // 되돌리기는 내가 바꾼 그 판 위에서만: 그사이 다시 바뀌었으면 덮지 않는다.
      notify(msg(saved), async () => {
        const cur = data.get(record.id) || saved;
        try {
          await data.save({ ...cur, ...Object.fromEntries(Object.keys(patch).map((k) => [k, record[k] ?? null])), history: record.history || [] }, { baseRev: savedRev });
          notify('되돌렸습니다.');
        } catch (e) { fail(e); }
      });
    } catch (e) { fail(e); }
  }, [saveRecord, notify, fail, data]);

  const ctx = {
    db, today, range, setRange, ui, setUi, go, edit, add, change, routeId, openAction,
    addIssueFor: (t) => add('issue', { task_ids: [t.id], area_ids: [...(t.area_ids || [])] }, '현업 문제 적기: ' + t.title + ' 관련'), openTask, openMeeting, openActs, openIssue, openIssues, saveChoices,
    addIssueLog: async (x, entry) => {
      if (readOnly) { viewOnly(); throw new api.ReadOnlyError(); }
      const cur = data.get(x.id) || x;
      try { await saveRecord({ ...cur, log: [...(cur.log || []), { id: newId(), ...entry }] }, data.rev(x.id)); notify('경과를 적었습니다.'); } catch (e) { fail(e); throw e; }
    },
    addIssueChild: (x) => add('issue', { parent_id: x.id, org_id: x.org_id || null, requester: x.requester || null, target: x.target || null,
      task_ids: [...(x.task_ids || [])], area_ids: [...(x.area_ids || [])], owner_person_id: x.owner_person_id || null }, '이어진 문제 적기'),
    openOrg: (id) => { setUi({ strat: { tab: 'org', area: null, org: id } }); go('strat'); },
    openArea: (id) => { setUi({ strat: { tab: 'map', area: id, org: null } }); go('strat'); },
    postpone: (m) => { if (readOnly) { viewOnly(); return; } remember(); setDialog({ type: 'postpone', meeting: m }); },
    upload: (m) => { if (readOnly) { viewOnly(); return; } remember(); setDialog({ type: 'upload', meeting: m }); },
    finishMeeting: (m) => { if (readOnly) { viewOnly(); return; } remember(); setDialog({ type: 'result', meeting: m }); },
    readOnly,
    openFile: async (f) => { try { notify('받는 중…'); await data.openMaterial(f); notify('내려받았습니다: ' + f.file_name); } catch (e) { fail(e); } },
  };

  const deleteRecord = async (record) => {
    const label = KIND_LABEL[record.kind] || '기록';
    if (!window.confirm(withObj(label) + ' 지웁니다. 되돌릴 수 없습니다. 계속할까요?')) return;
    try {
      await data.remove(record.id);
      if (record.kind === 'material' && record.file_id) await api.deleteFile(record.file_id).catch(() => {});
      setForm(null); setDrawer(null); notify(withObj(label) + ' 지웠습니다.');
    } catch (e) { fail(e); }
  };

  const dr = drawer && db.byId.get(drawer.id);
  let drawerBody = null;
  if (dr && drawer.type === 'action') {
    const step = dr.work_status === '미착수' ? ['진행', '진행 시작'] : dr.work_status === '진행' ? ['조치 완료', '조치 완료'] : null;
    const canReply = dr.work_status === '조치 완료' && dr.report_required && dr.report_status !== '회신 완료';
    drawerBody = {
      title: dr.text, label: '회의 할 일 상세',
      strip: <><div><ActState x={dr} /></div><div className="toolbar">
        {step && <button type="button" className="btn primary" onClick={() => change(dr, { work_status: step[0] }, (s) => (s.work_status === '조치 완료'
          ? (s.report_required && s.report_status !== '회신 완료' ? '조치 완료로 바꿨습니다. 회신 전이라 미회신 약속에 남습니다.' : '조치 완료로 바꿔 종결했습니다.')
          : '진행으로 바꿨습니다.'))}>{step[1]}</button>}
        {canReply && <button type="button" className="btn green" onClick={() => change(dr, { report_status: '회신 완료', reported_meeting_id: replyPlan(db, dr)?.id || null }, () => '회신 완료로 바꿔 종결했습니다.')}>회신 완료</button>}
        <button type="button" className="btn" onClick={() => edit(dr)}>고치기</button></div></>,
      body: <ActionDetail ctx={ctx} x={dr} />,
    };
  } else if (dr && drawer.type === 'issue') {
    drawerBody = {
      title: dr.title, label: '현업 문제 상세',
      strip: <><div><IssueDot status={dr.status} /><span className="sep"> · </span>{db.byId.get(dr.owner_person_id) && '담당 '}<Who db={db} id={dr.owner_person_id} onMissing={() => edit(dr, 'owner_person_id')} /></div>
        <div className="toolbar">
          {(ISSUE_NEXT[dr.status] || ISSUE_NEXT.접수).map(([to, label, cls]) => (
            <button type="button" key={to} className={'btn ' + (cls || '')} onClick={() => (to === '해결' && !dr.resolution
              ? edit({ ...dr, status: '해결' }, 'resolution', '해결로 바꾸기: 해결 방법을 적어 두세요')
              : change(dr, { status: to }, () => (to === '해결' ? '해결로 바꿨습니다. 기록은 해결 목록에 남습니다.' : '상태를 ' + to + '(으)로 바꿨습니다.')))}>{label}</button>
          ))}
          <button type="button" className="btn" onClick={() => edit(dr)}>고치기</button></div></>,
      body: <IssueDetail ctx={ctx} x={dr} />,
    };
  }
  const closeDrawer = () => { setDrawer(null); restore(); };

  let view;
  if (!loaded) {
    view = <div className="pagehead"><h1>{loadErr ? '기록을 받지 못했습니다' : '기록을 받는 중…'}</h1>{loadErr && <button type="button" className="btn" onClick={load}>다시 시도</button>}</div>;
  } else if (tab === 'meet') view = <MeetView ctx={ctx} />;
  else if (tab === 'act') view = <IssueView ctx={ctx} />;
  else if (tab === 'task') view = <TaskView ctx={ctx} />;
  else if (tab === 'guide') view = <GuideView />;
  else if (tab === 'strat') view = <StrategyView ctx={ctx} />;
  else if (tab === 'settings') view = <SettingsView ctx={ctx} notify={notify} />;
  else view = <HomeView ctx={ctx} />;

  return (
    <div className="lb-root">
      <div ref={back}>
        <div className="lbbar"><div className="wrap">
          <span className={'badge' + (readOnly ? ' lb-viewonly-badge' : '')}>{readOnly ? viewOwner + ' 님의 예제, 보기 전용' : '내 운영 기록'}</span>
          <span className="today">{fmtD(today)}</span>
          <div className="who">
            {COACH[tab] && <button type="button" className="lockbtn" onClick={() => setCoachReplay((n) => n + 1)} title="이 화면의 풍선 도움말을 다시 봅니다">도움말</button>}
            <button type="button" className={'lockbtn' + (tab === 'guide' ? ' on' : '')} aria-current={tab === 'guide' ? 'page' : undefined} onClick={() => go('guide')}>사용법</button>
            {!readOnly && <button type="button" className={'lockbtn' + (tab === 'settings' ? ' on' : '')} aria-current={tab === 'settings' ? 'page' : undefined} onClick={() => go('settings')}>설정</button>}
            {onSwitch && <button type="button" className="lockbtn" onClick={onSwitch} title="내 기록이나 다른 사람의 예제를 고릅니다">다른 기록 보기</button>}
          </div>
        </div></div>
        {loaded && tab === 'home' && <HomeBand ctx={ctx} />}
        <main>
          {loaded && data.broken > 0 && <p className="flagtxt" role="status">모양이 맞지 않아 읽지 못한 기록 {data.broken}건은 건너뛰었습니다.</p>}
          {view}
        </main>
      </div>

      <div className={'shade' + (drawerBody ? ' open' : '')} onClick={closeDrawer} aria-hidden="true" />
      <aside ref={drawerRef} className={'drawer' + (drawerBody ? ' open' : '')} role="dialog" aria-modal="true" aria-label={drawerBody?.label || '상세'}>
        {drawerBody && <>
          <div className="dh"><h2>{drawerBody.title}</h2><button type="button" className="btn sm ghostnavy" onClick={closeDrawer} autoFocus>닫기</button></div>
          <div className="dstate">{drawerBody.strip}</div>
          <div className="db">{drawerBody.body}</div>
        </>}
      </aside>

      {form && <RecordForm key={(form.initial.id || 'new') + form.n} initial={form.initial} focus={form.focus} title={form.title} db={db} notice={form.notice}
        onCancel={closeForm}
        onDelete={() => deleteRecord(form.initial)}
        onSave={async (v) => {
          try {
            const saved = await saveRecord(await makeNew(v), form.baseRev);
            setForm(null);
            notify(withObj(KIND_LABEL[saved.kind]) + ' 저장했습니다.');
            if (!form.initial.id && saved.kind === 'meeting') setUi({ series: saved.series_id, meeting: saved.id });
            if (!form.initial.id && saved.kind === 'series') setUi({ series: saved.id, meeting: null });
            if (!drawer) restore();
          } catch (e) {
            if (e instanceof ConflictError) {
              // 다른 곳에서 먼저 고쳤다: 창을 지금 값으로 다시 채운다(내 입력으로 덮어쓰지 않게).
              const cur = form.initial.id ? data.get(form.initial.id) : null;
              if (form.initial.id && !cur) { setForm(null); notify('다른 곳에서 이 기록을 지웠습니다.'); return; }
              setForm({ ...form, initial: cur || form.initial, baseRev: data.rev(form.initial.id), n: Date.now(), notice: '다른 곳에서 먼저 고쳐서 지금 값으로 다시 불러왔습니다. 확인한 뒤 다시 저장하세요.' });
              return;
            }
            throw new Error(api.errorText(e, e?.message || '저장하지 못했습니다.'));
          }
        }} />}

      {dialog?.type === 'postpone' && <PostponeDialog meeting={dialog.meeting} onClose={() => { setDialog(null); restore(); }}
        onDone={async (to, reason) => {
          const m = dialog.meeting;
          setDialog(null); restore();
          try {
            const base = data.get(m.id) || m;
            await data.save(reschedule(base, to, { reason, at: nowKst() }), { baseRev: data.rev(m.id) });
            const savedRev = data.rev(m.id);
            notify('같은 회차의 일정을 ' + fmtD(to) + '로 옮기고 이력을 남겼습니다.', async () => {
              const cur = data.get(m.id) || m;
              try { await data.save({ ...cur, starts_at: m.starts_at, reschedules: m.reschedules || [] }, { baseRev: savedRev }); notify('되돌렸습니다.'); } catch (e) { fail(e); }
            });
          } catch (e) { fail(e); }
        }} />}

      {dialog?.type === 'result' && <ResultDialog db={db} meeting={dialog.meeting} onClose={() => { setDialog(null); restore(); }}
        onSave={async ({ blocks, summary, file }) => {
          const m = dialog.meeting;
          let decisions = 0, actions = 0;
          let order = db.agendas.filter((a) => a.meeting_id === m.id).reduce((n, a) => Math.max(n, a.order ?? 0), 0);
          for (const b of blocks) {
            const rows = b.rows.filter((r) => r.text.trim());
            if (!b.decision.trim() && !rows.length) continue;
            let agendaId = b.agenda.id;
            if (!agendaId) {
              order += 1;
              agendaId = (await saveRecord(blankRecord('agenda', { meeting_id: m.id, order, title: b.title.trim() }))).id;
            }
            if (b.decision.trim()) {
              await saveRecord(blankRecord('decision', { agenda_id: agendaId, text: b.decision.trim(), reason: b.reason.trim() || null, decided_on: m.starts_at?.slice(0, 10) || today }));
              decisions += 1;
            }
            for (const r of rows) {
              await saveRecord(blankRecord('action', { source_agenda_id: agendaId, text: r.text.trim(), owner_person_id: r.owner || null, due: r.due || null,
                report_required: r.report, report_status: r.report ? '회신 전' : '해당 없음' }));
              actions += 1;
            }
          }
          if (file) await data.uploadMaterial(file, { meeting_id: m.id, agenda_id: null, role: '제출본', submitted_on: m.starts_at?.slice(0, 10) || today });
          const cur = data.get(m.id) || m;
          await saveRecord({ ...cur, status: '완료', summary: summary ?? cur.summary ?? null }, data.rev(m.id));
          setDialog(null); restore();
          notify('회의 결과를 저장했습니다. 결정 ' + decisions + '건, 할 일 ' + actions + '건' + (file ? ', 발표본 1개' : '') + '.');
        }} />}

      {dialog?.type === 'upload' && <UploadDialog db={db} meeting={dialog.meeting} onClose={() => { setDialog(null); restore(); }}
        onDone={async (file, meta) => { await data.uploadMaterial(file, meta); setDialog(null); restore(); notify('발표본을 올렸습니다.'); }} />}

      {!overlay && <Coach tab={tab} ready={loaded} replay={coachReplay} who={who} />}

      <Toast toast={toast} onUndo={() => { const u = toast?.undo; setToast(null); u?.(); }} />
    </div>
  );
}


