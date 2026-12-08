import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Archive } from 'lucide-react';
import { api } from '../api/client.js';
import { AccessBadge } from '../components/access/AccessPanel.jsx';
import Button from '../components/ui/Button.jsx';
import EmptyState from '../components/ui/EmptyState.jsx';
import { ErrorNote, Page, PageHeader } from '../components/ui/Page.jsx';
import { RowsSkeleton } from '../components/ui/Skeleton.jsx';
import { errorText, formatBytes } from '../lib/labels.js';

const th = 'sticky top-0 z-[1] h-9 border-b border-n-200 bg-n-50 px-2 text-left text-meta font-medium text-n-600 whitespace-nowrap';
const td = 'border-b border-n-200 px-2 py-1.5 align-top text-ui';

/**
 * 82 — 내 보관함: 내가 WorkBench 에서 보낸 해석 모델(LogBook 자료) 모음.
 * My Projects 는 한 달 보관이라, 오래 둘 해석만 골라 LogBook 으로 보내고 여기서 다시 찾는다.
 * 계정 메뉴에서 연다(사이드 메뉴를 늘리지 않는다). WorkBench 의 'LogBook 에 보관됨' 바로 가기도 이 주소(/archive)로 온다.
 */
export default function ArchivePage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    setError('');
    api('/me/archive')
      .then((d) => { if (alive) setData(d); })
      .catch((err) => { if (alive) setError(errorText(err, '보관함을 불러오지 못했습니다.')); });
    return () => { alive = false; };
  }, [attempt]);

  const items = data?.items;
  return (
    <Page>
      <PageHeader title="내 보관함"
                  description="WorkBench My Projects 에서 LogBook 으로 보낸 내 해석입니다. My Projects 는 한 달 뒤 지워지지만 여기 자료는 기간 제한 없이 남습니다.">
        {data && items.length > 0 && (
          <p className="mt-1 text-meta text-n-500" data-testid="archive-total">
            {items.length}건, 파일 합계 {formatBytes(data.size)}
          </p>
        )}
      </PageHeader>
      {error && (
        <ErrorNote className="mb-4"
                   action={<Button variant="ghost" size="sm" className="-my-1" onClick={() => setAttempt((n) => n + 1)}>다시 시도</Button>}>
          {error}
        </ErrorNote>
      )}
      {!data && !error && <RowsSkeleton rows={4} label="보관함을 불러오는 중" />}
      {items?.length === 0 && (
        <EmptyState icon={Archive} title="아직 보관한 해석이 없습니다">
          WorkBench My Projects 에서 오래 둘 해석을 골라 'LogBook 으로 보내기'를 누르면 여기에 모입니다.
          보낸 자료는 '올리기와 확정'에서 확정하면 보관이 끝납니다.
        </EmptyState>
      )}
      {items?.length > 0 && (
        <div className="overflow-auto rounded-lg border border-n-200">
          <table className="w-full border-collapse" aria-label="내 보관함">
            <thead>
              <tr>
                <th className={th}>자료</th><th className={th}>WorkBench 해석</th><th className={th}>호선</th>
                <th className={th}>파일</th><th className={th}>확정</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.entry_id} className="hover:bg-n-50">
                  <td className={`${td} min-w-[260px]`}>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Link to={`/e/${r.entry_id}`} className="font-mono text-meta font-medium text-brand hover:underline">{r.entry_id}</Link>
                      {r.status === 'draft' && <span className="text-meta text-wait">확정 전</span>}
                      <AccessBadge item={r} />
                    </div>
                    <div className="break-words text-n-900">{r.title}</div>
                  </td>
                  <td className={`${td} text-meta text-n-700`}>
                    {r.analyses.map((a) => (
                      <div key={a.analysis_id}>
                        <span className="font-mono">WB #{a.analysis_id}</span>
                        {a.program && <span className="ml-1.5">{a.program}</span>}
                        {(a.project || a.created_at) && (
                          <div className="text-n-500">{[a.project, a.created_at && a.created_at.slice(0, 10)].filter(Boolean).join(', ')}</div>
                        )}
                      </div>
                    ))}
                  </td>
                  <td className={`${td} font-mono whitespace-nowrap`}>{r.hulls.length ? r.hulls.join(', ') : '—'}</td>
                  <td className={`${td} whitespace-nowrap text-meta text-n-700`}>{r.files}개, {formatBytes(r.size)}</td>
                  <td className={`${td} font-mono text-meta whitespace-nowrap text-n-600`}>{r.confirmed_at ? r.confirmed_at.slice(0, 10) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}
