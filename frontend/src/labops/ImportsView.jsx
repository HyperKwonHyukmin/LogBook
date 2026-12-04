// 80 — 올린 파일 목록(누가 언제 어떤 내보내기를 올렸고 무엇이 바뀌었나).
import { useEffect, useState } from 'react';
import { labApi } from './api.js';

function Head() {
  return (
    <div className="mb-4">
      <h1 className="text-title font-semibold text-n-900">올린 파일</h1>
      <p className="mt-1 text-ui text-n-600">주간업무보고(Teams Planner 내보내기)를 누가 언제 올렸고, 지난 파일과 비교해 무엇이 바뀌었는지 봅니다.</p>
    </div>
  );
}

export default function ImportsView({ version }) {
  const [items, setItems] = useState(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    labApi.imports().then((r) => setItems(r.items), () => setErr('목록을 읽지 못했습니다.'));
  }, [version]);
  if (err) return <><Head /><p className="text-ui text-err">{err}</p></>;
  if (!items) return <><Head /><p className="text-ui text-n-500">읽는 중</p></>;
  if (!items.length) return <><Head /><p className="text-ui text-n-500">아직 올린 파일이 없습니다.</p></>;
  return (
    <>
    <Head />
    <div className="overflow-hidden rounded-lg border border-n-200">
      <table className="w-full text-ui">
        <thead className="bg-n-50 text-meta text-n-600">
          <tr>
            {['내보낸 날짜', '플랜', '파일', '작업', '새 작업', '바뀐 작업', '빠진 작업', '올린 사람', '올린 때'].map((h) => (
              <th key={h} scope="col" className="px-3 py-2 text-left font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id} className="border-t border-n-150">
              <td className="px-3 py-2 tabular-nums text-n-900">{i.exported_on}</td>
              <td className="px-3 py-2">{i.plan_name}</td>
              <td className="max-w-[220px] truncate px-3 py-2 text-n-600" title={i.file_name}>{i.file_name}</td>
              <td className="px-3 py-2 tabular-nums">{i.rows_total}</td>
              <td className="px-3 py-2 tabular-nums">{i.rows_new}</td>
              <td className="px-3 py-2 tabular-nums">{i.rows_changed}</td>
              <td className="px-3 py-2 tabular-nums">{i.rows_missing}</td>
              <td className="px-3 py-2 text-n-600">{i.uploaded_by}</td>
              <td className="px-3 py-2 tabular-nums text-n-600">{(i.uploaded_at || '').replace('T', ' ').slice(0, 16)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    </>
  );
}
