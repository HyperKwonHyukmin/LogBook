// 80 — 연구실 운영 화면 틀: 위쪽 바(탭, 올리기, 사용자), 본인 확인 실패 안내, 빈 상태.
// 들어오는 길은 메인 페이지 연구실 전용(/lab/ops). 쿠키가 없으면 Windows 계정 확인(/portal/login?next=/lab/ops)으로 보낸다.
// 76 — 운영 기록(옛 LeaderBoard) 탭은 쓸 수 있거나 보기를 허용받은 사람에게만 보인다(board/BoardArea.jsx). 탭은 주소 # 로 고른다.
// 2026-12-04 탭 정리: 대시보드 | 연구원 현황 | 회의와 보고 | 현업 | 기술. 사용법, 설정, 올린 파일은 이름 메뉴로 옮겼다.
import { useCallback, useEffect, useRef, useState } from 'react';
import { boardApi, LabApiError, labApi, setUnauthorizedHandler } from './api.js';
import { IMPORT_ERRORS } from './labStatus.js';
import StatusView from './StatusView.jsx';
import ImportsView from './ImportsView.jsx';
import BoardArea, { boardChoices } from './board/BoardArea.jsx';
import { BOARD_KEYS, TOP_OF } from './board/tabs.js';
import { SEND_KINDS, plannerLinks } from './board/fromPlanner.js';
import { BoardLinkContext } from './boardLink.js';
import { useFileDrop } from './useFileDrop.js';
import SiteBar, { portalUrl } from './SiteBar.jsx';

const STATUS_TAB = { key: 'status', label: '연구원 현황' };
const BOARD_TOP = [['meet', '회의와 보고'], ['act', '현업'], ['task', '기술']].map(([key, label]) => ({ key, label }));

function visibleTabs(showBoard) {
  return showBoard ? [{ key: 'home', label: '대시보드' }, STATUS_TAB, ...BOARD_TOP] : [STATUS_TAB];
}

/** 위쪽 바의 이름 단추. 누르면 사용법, 설정, 올린 파일이 펼쳐진다. Esc 나 바깥을 누르면 닫힌다. */
function AccountMenu({ name, items, current }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => { if (!box.current?.contains(e.target)) setOpen(false); };
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey); };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button type="button" aria-haspopup="menu" aria-expanded={open} aria-label={name + ' 계정 메뉴'} onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 rounded-md px-2 py-1.5 text-ui text-n-700 hover:bg-n-50 hover:text-n-900">
        {name}<span aria-hidden="true" className="text-meta">▾</span>
      </button>
      {open && (
        <ul role="menu" className="absolute right-0 top-full z-30 mt-1 min-w-[160px] rounded-md border border-n-200 bg-n-0 py-1 text-n-800 shadow-md">
          {items.map((it) => (
            <li key={it.key} role="none">
              <button type="button" role="menuitem" aria-current={current === it.key ? 'page' : undefined}
                onClick={() => { setOpen(false); it.onClick(); }}
                className={`block w-full px-3 py-2 text-left text-ui hover:bg-n-50 ${current === it.key ? 'font-semibold text-n-900' : ''}`}>
                {it.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** 주소 # 의 앞 토막 → 탭. 운영 기록은 '#meet/번호' 처럼 뒤에 번호가 붙는다. */
function tabFromHash() {
  const head = window.location.hash.slice(1).split('/')[0];
  if (head === 'imports' || BOARD_KEYS.includes(head)) return head;
  return 'status';
}

function deniedText(err) {
  if (err.status === 401) return null;
  if (err.detail === 'lab_not_lab_member') return '구조시스템연구실 구성원만 볼 수 있습니다.';
  if (err.detail === 'lab_not_member') return 'Hi-TESS 회원만 볼 수 있습니다. 가입하지 않았거나 승인을 기다리는 중입니다.';
  if (err.status === 503) return 'WorkBench 사용자 표에 연결하지 못해 회원 여부를 확인하지 못했습니다. 잠시 뒤 다시 열어 주세요.';
  return '화면을 열지 못했습니다. 잠시 뒤 다시 열어 주세요.';
}

function Notice({ title, children }) {
  return (
    <main className="mx-auto mt-24 max-w-md rounded-lg border border-n-200 bg-n-0 p-6 text-center">
      <h1 className="text-body font-semibold text-n-900">{title}</h1>
      <div className="mt-2 text-ui text-n-700">{children}</div>
    </main>
  );
}

export default function LabOpsApp() {
  const [me, setMe] = useState(null);
  const [error, setError] = useState(null);
  const [data, setData] = useState(null);
  const [tab, setTab] = useState(tabFromHash);
  const [access, setAccess] = useState(null);           // 운영 기록 GET /board/access
  const [accessError, setAccessError] = useState(null);
  const [choice, setChoice] = useState(undefined);      // 운영 기록에서 고른 계정(undefined 아직, null 내 기록, 사번 예제)
  const [pending, setPending] = useState(null);         // 연구원 현황에서 현업이나 기술로 넣으려고 고른 작업
  const [links, setLinks] = useState(null);             // Planner 작업 ID → 넣은 운영 기록
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const fileRef = useRef(null);

  const load = useCallback(async (w) => {
    try {
      setData(await labApi.status(w));
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    // 운영 기록을 쓰는 도중에 연구실 전용 확인이 끝나도(401) 같은 안내 화면으로.
    setUnauthorizedHandler(() => {
      setMe(null);
      setError(new LabApiError(401, 'lab_login_required'));
    });
    labApi.me().then(
      (m) => {
        setMe(m);
        load(null);
        boardApi.access().then(setAccess, (e) => setAccessError(e));
      },
      (e) => setError(e),
    );
    return () => setUnauthorizedHandler(null);
  }, [load]);

  // 운영 기록 화면 안의 이동(대시보드에서 회의로 가기 등)도 주소 # 를 바꾸므로 따라간다.
  useEffect(() => {
    const onHash = () => setTab(tabFromHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  function choose(key) {
    if (BOARD_KEYS.includes(key)) {
      window.location.hash = key;          // 운영 기록 화면도 이 주소를 읽는다
      setTab(key);
      return;
    }
    setTab(key);
    window.history.replaceState(null, '', key === 'status' ? window.location.pathname : '#' + key);
  }

  const showBoard = boardChoices(access).length > 0;

  // 연구원 현황을 열 때마다 내 운영 기록에서 Planner 작업과 이어진 것을 다시 읽는다(넣은 뒤 돌아오면 '보기'로 바뀌게).
  const canSend = !!access?.can_write;
  useEffect(() => {
    if (!canSend || tab !== 'status') return undefined;
    let alive = true;
    boardApi.listRecords().then((rows) => { if (alive) setLinks(plannerLinks(rows)); }, () => {});
    return () => { alive = false; };
  }, [canSend, tab]);

  // 작업 카드의 [현업에 넣기], [기술에 넣기]: 내 운영 기록의 그 탭으로 가서 미리 채운 고치기 창을 연다(이미 넣었으면 그 기록을 연다).
  function sendToBoard(kind, task) {
    const team = data?.teams.find((t) => (t.tasks || []).some((x) => x.id === task.id))?.team || '';
    setChoice(null);
    setPending({ kind, task, team, n: Date.now() });
    choose(SEND_KINDS[kind].tab);
  }
  const boardLink = canSend ? { canWrite: true, links, send: sendToBoard } : null;

  // 첫 화면은 대시보드(운영 기록을 볼 수 있는 사람). 주소에 # 가 있으면(링크로 온 경우) 그 화면을 그대로 연다.
  useEffect(() => {
    if (showBoard && !window.location.hash) {
      window.history.replaceState(null, '', '#home');
      setTab('home');
    }
  }, [showBoard]);
  const isBoard = BOARD_KEYS.includes(tab);
  const tabs = visibleTabs(showBoard);
  const topTab = TOP_OF[tab] || tab;
  const menu = [
    ...(showBoard ? [{ key: 'guide', label: '사용법', onClick: () => choose('guide') }] : []),
    ...(access?.can_write && !choice ? [{ key: 'settings', label: '운영 기록 설정', onClick: () => choose('settings') }] : []),
    { key: 'imports', label: '올린 파일', onClick: () => choose('imports') },
  ];

  // 세 팀 파일을 한 번에 골라 올릴 수 있다. 한 파일씩 차례로 올리고 결과를 파일마다 한 줄로 보인다.
  // skipped: 끌어 놓은 것 중 xlsx 가 아니라 뺀 파일 이름.
  async function upload(files, skipped = []) {
    const list = Array.from(files || []);
    if (!list.length) return;
    setBusy(true);
    setToast(null);
    const lines = skipped.map((name) => `${name}: xlsx 파일이 아니라 건너뛰었습니다.`);
    let failed = 0;
    let added = 0;
    for (const file of list) {
      try {
        const r = await labApi.upload(file);
        const i = r.import;
        if (r.duplicate) {
          lines.push(`${i.plan_name}: 이미 올린 파일입니다(${i.exported_on} 내보내기).`);
        } else {
          added += 1;
          lines.push(`${i.plan_name}: ${i.exported_on} 내보내기를 올렸습니다. 작업 ${i.rows_total}건 중 새 작업 ${i.rows_new}, 바뀐 작업 ${i.rows_changed}, 빠진 작업 ${i.rows_missing}.`);
        }
      } catch (e) {
        failed += 1;
        const reason = typeof e.detail === 'object' && e.detail ? e.detail.reason : e.detail;
        let text = IMPORT_ERRORS[reason] || IMPORT_ERRORS.upload_failed;
        if (reason === 'older_export' && e.detail?.detail) text += `(마지막으로 올린 파일: ${e.detail.detail})`;
        lines.push(`${file.name}: ${text}`);
      }
    }
    setToast({ tone: failed ? 'err' : added ? 'ok' : 'plain', lines });
    setVersion((v) => v + 1);
    if (BOARD_KEYS.includes(tab)) choose('status');     // 결과 알림은 연구원 현황 화면에 보인다
    await load(null);                                    // 올린 뒤에는 가장 최근 주를 본다
    setBusy(false);
    if (fileRef.current) fileRef.current.value = '';
  }

  // 연구원 현황(올린 파일 포함) 화면에 xlsx 를 끌어 놓으면 위쪽 [주간업무보고 올리기]와 같이 올린다. 운영 기록 탭은 회의 자료가 받는다.
  const dragging = useFileDrop((files) => {
    const xlsx = files.filter((f) => /\.xlsx$/i.test(f.name));
    if (!xlsx.length) {
      setToast({ tone: 'err', lines: ['xlsx 파일만 올릴 수 있습니다. Teams Planner 에서 내보낸 주간업무보고 파일을 끌어 놓아 주세요.'] });
      return;
    }
    upload(xlsx, files.filter((f) => !xlsx.includes(f)).map((f) => f.name));
  }, !!me?.can_edit && !isBoard && !busy);

  if (error && !me) {
    if (error.status === 401) {
      return (
        <>
        <SiteBar />
        <Notice title="본인 확인이 필요합니다">
          <p>연구실 운영은 Windows 계정으로 확인한 연구실 구성원만 봅니다.</p>
          <a href="/portal/login?next=/lab/ops" className="mt-4 inline-block rounded-md bg-brand px-4 py-2 text-ui font-medium text-white hover:bg-brand-hover">
            Windows 계정으로 확인
          </a>
        </Notice>
        </>
      );
    }
    return (
      <>
        <SiteBar />
        <Notice title="연구실 운영">
          <p>{deniedText(error)}</p>
          <a href={portalUrl('/')} className="mt-4 inline-block text-ui font-medium text-brand hover:underline">Hi-TESS 메인 페이지로</a>
        </Notice>
      </>
    );
  }

  return (
    <div className="min-h-screen bg-n-25">
      {dragging && (
        <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center p-6" style={{ background: 'rgba(0, 37, 84, 0.18)' }}>
          <div className="rounded-lg border-2 border-dashed border-brand bg-n-0 px-8 py-6 text-center shadow-md">
            <p className="text-body font-semibold text-n-900">놓으면 주간업무보고로 올립니다</p>
            <p className="mt-1 text-ui text-n-600">Teams Planner 에서 내보낸 xlsx 파일, 세 팀 파일을 한 번에 놓아도 됩니다.</p>
          </div>
        </div>
      )}
      <header>
        {/* 위: Hi-TESS 사이트 메뉴(모든 화면 공통), 아래: 연구실 운영 탭(2026-12-08) */}
        <SiteBar me={me} />
        <div className="border-b border-n-200 bg-n-0">
        <div className="mx-auto flex h-12 max-w-[1440px] items-center gap-6 px-6">
          <h1 className="text-body font-semibold text-n-900">연구실 운영</h1>
          <nav aria-label="연구실 운영" className="flex h-full items-stretch gap-5">
            {tabs.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => choose(t.key)}
                aria-current={topTab === t.key ? 'page' : undefined}
                className={`border-b-2 text-ui font-medium transition-colors duration-150 ${topTab === t.key ? 'border-brand text-n-900' : 'border-transparent text-n-600 hover:text-n-900'}`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            {me?.can_edit && (
              <>
                <input ref={fileRef} type="file" accept=".xlsx" multiple className="sr-only" id="lab-upload" onChange={(e) => upload(e.target.files)} />
                <label
                  htmlFor="lab-upload"
                  aria-disabled={busy}
                  title="xlsx 파일을 이 화면에 끌어 놓아도 올라갑니다"
                  className={`cursor-pointer rounded-md border border-n-300 px-3 py-1.5 text-ui font-medium text-n-800 hover:bg-n-50 ${busy ? 'pointer-events-none opacity-60' : ''}`}
                >
                  {busy ? '올리는 중' : '주간업무보고 올리기'}
                </label>
              </>
            )}
            {me && <AccountMenu name={me.name} items={menu} current={tab} />}
          </div>
        </div>
        </div>
      </header>
      {isBoard ? (
        <BoardArea access={access} accessError={accessError} choice={choice} onChoose={setChoice} pending={pending} onPending={() => setPending(null)} />
      ) : (
        <main className="mx-auto max-w-[1440px] px-6 py-6">
          {toast && (
            <p role="status" className={`mb-4 rounded-md border px-3 py-2 text-ui ${toast.tone === 'err' ? 'border-err-line bg-err-bg text-err' : toast.tone === 'ok' ? 'border-n-200 bg-ok-bg text-ok' : 'border-n-200 bg-n-50 text-n-700'}`}>
              {toast.lines.map((line, i) => (
                <span key={i} className="block">{line}</span>
              ))}
            </p>
          )}
          {error && me && <p className="text-ui text-err">{deniedText(error)}</p>}
          {tab === 'imports' && <ImportsView version={version} />}
          {tab === 'status' && <h1 className="sr-only">연구원 현황</h1>}
          {tab === 'status' && !data && !error && <p className="text-ui text-n-500">읽는 중</p>}
          {tab === 'status' && data && !data.week && (
            <div className="mx-auto mt-16 max-w-lg text-center">
              <h2 className="text-body font-semibold text-n-900">아직 올린 주간업무보고가 없습니다</h2>
              <p className="mt-2 text-ui text-n-600">
                {me?.can_edit
                  ? 'Teams Planner 에서 팀마다 플랜을 내보낸 xlsx 파일을 위쪽 [주간업무보고 올리기]로 올리거나 이 화면에 끌어 놓아 주세요. 세 팀 파일을 한 번에 골라도 됩니다.'
                  : '올리는 사람이 Teams 주간업무보고 파일을 올리면 여기에 연구원 현황이 보입니다.'}
              </p>
            </div>
          )}
          {tab === 'status' && data?.week && (
            <BoardLinkContext.Provider value={boardLink}>
              <StatusView
                data={data}
                onWeek={(w) => load(w)}
              />
            </BoardLinkContext.Provider>
          )}
        </main>
      )}
    </div>
  );
}
