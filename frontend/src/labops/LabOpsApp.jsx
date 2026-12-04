// 80 — 연구실 운영 화면 틀: 위쪽 바(탭, 올리기, 사용자), 본인 확인 실패 안내, 빈 상태.
// 들어오는 길은 메인 페이지 연구실 전용(/lab/ops). 쿠키가 없으면 Windows 계정 확인(/portal/login?next=/lab/ops)으로 보낸다.
import { useCallback, useEffect, useRef, useState } from 'react';
import { labApi } from './api.js';
import { IMPORT_ERRORS } from './labStatus.js';
import StatusView from './StatusView.jsx';
import ImportsView from './ImportsView.jsx';

const TABS = [
  { key: 'status', label: '연구원 현황' },
  { key: 'imports', label: '올린 파일' },
];

export function portalUrl(path) {
  return `http://${window.location.hostname}${path}`;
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
  const [plan, setPlan] = useState(null);
  const [tab, setTab] = useState(() => (window.location.hash === '#imports' ? 'imports' : 'status'));
  const [toast, setToast] = useState(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const fileRef = useRef(null);

  const load = useCallback(async (p) => {
    try {
      setData(await labApi.status(p));
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    labApi.me().then(
      (m) => {
        setMe(m);
        load(null);
      },
      (e) => setError(e),
    );
  }, [load]);

  function choose(key) {
    setTab(key);
    window.history.replaceState(null, '', key === 'status' ? window.location.pathname : '#' + key);
  }

  async function upload(file) {
    if (!file) return;
    setBusy(true);
    setToast(null);
    try {
      const r = await labApi.upload(file);
      const i = r.import;
      setToast(r.duplicate
        ? { tone: 'plain', text: `이미 올린 파일입니다(${i.exported_on} 내보내기).` }
        : { tone: 'ok', text: `${i.exported_on} 내보내기를 올렸습니다. 작업 ${i.rows_total}건 중 새 작업 ${i.rows_new}, 바뀐 작업 ${i.rows_changed}, 빠진 작업 ${i.rows_missing}.` });
      setVersion((v) => v + 1);
      await load(plan);
    } catch (e) {
      const reason = typeof e.detail === 'object' && e.detail ? e.detail.reason : e.detail;
      let text = IMPORT_ERRORS[reason] || '올리지 못했습니다.';
      if (reason === 'older_export' && e.detail?.detail) text += `(마지막으로 올린 파일: ${e.detail.detail})`;
      setToast({ tone: 'err', text });
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  }

  if (error && !me) {
    if (error.status === 401) {
      return (
        <Notice title="본인 확인이 필요합니다">
          <p>연구실 운영은 Windows 계정으로 확인한 연구실 구성원만 봅니다.</p>
          <a href="/portal/login?next=/lab/ops" className="mt-4 inline-block rounded-md bg-brand px-4 py-2 text-ui font-medium text-white hover:bg-brand-hover">
            Windows 계정으로 확인
          </a>
        </Notice>
      );
    }
    return (
      <Notice title="연구실 운영">
        <p>{deniedText(error)}</p>
        <a href={portalUrl('/')} className="mt-4 inline-block text-ui font-medium text-brand hover:underline">Hi-TESS 메인 페이지로</a>
      </Notice>
    );
  }

  return (
    <div className="min-h-screen bg-n-25">
      <header className="bg-navy-900 text-on-navy">
        <div className="mx-auto flex h-14 max-w-[1440px] items-center gap-6 px-6">
          <a href={portalUrl('/lab')} className="text-ui text-on-navy-muted hover:text-on-navy">연구실 전용</a>
          <h1 className="text-body font-semibold">연구실 운영</h1>
          <nav aria-label="연구실 운영" className="flex h-full items-stretch gap-5">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => choose(t.key)}
                aria-current={tab === t.key ? 'page' : undefined}
                className={`border-b-2 text-ui font-medium transition-colors duration-150 ${tab === t.key ? 'border-brand-mint text-on-navy' : 'border-transparent text-on-navy-muted hover:text-on-navy'}`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            {me?.can_edit && (
              <>
                <input ref={fileRef} type="file" accept=".xlsx" className="sr-only" id="lab-upload" onChange={(e) => upload(e.target.files?.[0])} />
                <label
                  htmlFor="lab-upload"
                  aria-disabled={busy}
                  className={`cursor-pointer rounded-md border border-navy-600 px-3 py-1.5 text-ui font-medium hover:bg-navy-800 ${busy ? 'pointer-events-none opacity-60' : ''}`}
                >
                  {busy ? '올리는 중' : '주간업무보고 올리기'}
                </label>
              </>
            )}
            {me && <span className="text-ui text-on-navy-muted">{me.name}</span>}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1440px] px-6 py-6">
        {toast && (
          <p role="status" className={`mb-4 rounded-md border px-3 py-2 text-ui ${toast.tone === 'err' ? 'border-err-line bg-err-bg text-err' : toast.tone === 'ok' ? 'border-n-200 bg-ok-bg text-ok' : 'border-n-200 bg-n-50 text-n-700'}`}>
            {toast.text}
          </p>
        )}
        {error && me && <p className="text-ui text-err">{deniedText(error)}</p>}
        {tab === 'imports' && <ImportsView version={version} />}
        {tab === 'status' && !data && !error && <p className="text-ui text-n-500">읽는 중</p>}
        {tab === 'status' && data && !data.plan && (
          <div className="mx-auto mt-16 max-w-lg text-center">
            <h2 className="text-body font-semibold text-n-900">아직 올린 주간업무보고가 없습니다</h2>
            <p className="mt-2 text-ui text-n-600">
              {me?.can_edit
                ? 'Teams Planner 에서 플랜을 내보낸 xlsx 파일을 위쪽 [주간업무보고 올리기]로 올려 주세요.'
                : '올리는 사람이 Teams 주간업무보고 파일을 올리면 여기에 연구원 현황이 보입니다.'}
            </p>
          </div>
        )}
        {tab === 'status' && data?.plan && (
          <StatusView
            data={data}
            onPlan={(p) => {
              setPlan(p);
              load(p);
            }}
          />
        )}
      </main>
    </div>
  );
}
