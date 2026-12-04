// 80 — 연구원 현황: 왼쪽 연구원 목록(팀 전체 + 사람), 오른쪽 팀 표 또는 그 사람의 구역별 작업(Team Planner 현황판을 옮김).
import { useMemo, useState } from 'react';
import TaskCard from './TaskCard.jsx';
import { SECTIONS, groupBySection, people, shortDate, summarize, tasksOf, weeklyText } from './labStatus.js';

function Count({ n, tone, label }) {
  if (!n) return null;
  const tones = { err: 'text-err', brand: 'text-brand', plain: 'text-n-600', wait: 'text-wait' };
  return (
    <span className={`tabular-nums ${tones[tone]}`} title={label}>
      {label} {n}
    </span>
  );
}

function PersonButton({ active, onClick, name, title, sum }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? 'true' : undefined}
      className={`w-full rounded-md px-3 py-2 text-left transition-colors duration-150 ${active ? 'bg-brand-subtle' : 'hover:bg-n-50'}`}
    >
      <span className="flex items-baseline gap-2">
        <span className={`text-ui font-semibold ${active ? 'text-brand' : 'text-n-900'}`}>{name}</span>
        {title && <span className="text-meta text-n-500">{title}</span>}
      </span>
      {sum && (
        <span className="mt-0.5 flex flex-wrap gap-x-2 text-meta">
          <Count n={sum.late} tone="err" label="지연" />
          <Count n={sum.changed} tone="brand" label="고친 글" />
          <Count n={sum.doing} tone="plain" label="진행" />
          <Count n={sum.stalled} tone="wait" label="멈춤" />
        </span>
      )}
    </button>
  );
}

function TeamTable({ rows, onPick, compared }) {
  const cols = [
    ['late', '지연'],
    ['changed', '이번 주 고친 글'],
    ['doing', '진행 중'],
    ['done', '이번 주 완료'],
    ['stalled', '글 멈춤'],
  ];
  return (
    <div className="overflow-hidden rounded-lg border border-n-200">
      <table className="w-full text-ui">
        <thead className="bg-n-50 text-meta text-n-600">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-medium">연구원</th>
            {cols.map(([k, label]) => (
              <th key={k} scope="col" className="px-3 py-2 text-right font-medium">{label}</th>
            ))}
            {compared && <th scope="col" className="px-3 py-2 text-right font-medium">마지막으로 글 고친 날</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ p, sum }) => (
            <tr key={p.name} className="border-t border-n-150 hover:bg-n-25">
              <th scope="row" className="px-3 py-2 text-left font-normal">
                <button type="button" onClick={() => onPick(p.name)} className="font-semibold text-n-900 hover:text-brand hover:underline">
                  {p.name}
                </button>
                {p.title && <span className="ml-2 text-meta text-n-500">{p.title}</span>}
              </th>
              {cols.map(([k]) => (
                <td key={k} className={`px-3 py-2 text-right tabular-nums ${sum[k] ? (k === 'late' ? 'text-err font-semibold' : 'text-n-800') : 'text-n-300'}`}>
                  {sum[k] || 0}
                </td>
              ))}
              {compared && <td className="px-3 py-2 text-right text-n-600">{shortDate(sum.lastChanged) || '없음'}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PersonDetail({ person, tasks, refDate }) {
  const groups = groupBySection(tasks, refDate);
  const shown = SECTIONS.filter((s) => groups[s.key].length);
  return (
    <div className="space-y-6">
      <h2 className="flex items-baseline gap-2 text-title font-semibold text-n-900">
        {person.name}
        {person.title && <span className="text-body font-normal text-n-500">{person.title}</span>}
      </h2>
      {shown.length === 0 && <p className="text-ui text-n-500">이번 주에 보일 작업이 없습니다.</p>}
      {shown.map((s) => (
        <section key={s.key} aria-labelledby={`sec-${s.key}`}>
          <h3 id={`sec-${s.key}`} className={`mb-2 flex items-baseline gap-2 text-ui font-semibold ${s.key === 'late' ? 'text-err' : 'text-n-800'}`}>
            {s.label}
            <span className="tabular-nums text-n-500">{groups[s.key].length}</span>
            <span className="text-meta font-normal text-n-500">{s.hint}</span>
          </h3>
          <div className="space-y-2">
            {groups[s.key].map((t) => (
              <TaskCard key={t.id} task={t} refDate={refDate} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

export default function StatusView({ data, onPlan }) {
  const [picked, setPicked] = useState(null);
  const [copied, setCopied] = useState('');
  const refDate = data.latest.exported_on;
  const list = useMemo(() => people(data.members, data.tasks), [data]);
  const rows = useMemo(() => list.map((p) => ({ p, sum: summarize(tasksOf(data.tasks, p.name), refDate) })), [list, data, refDate]);
  const total = useMemo(() => summarize(data.tasks, refDate), [data, refDate]);
  const person = list.find((p) => p.name === picked);

  async function copyWeekly() {
    try {
      await navigator.clipboard.writeText(weeklyText(data.plan.plan_name, data.members, data.tasks, refDate));
      setCopied('주간 보고 글을 복사했습니다.');
    } catch {
      setCopied('복사하지 못했습니다. 브라우저가 클립보드를 막았습니다.');
    }
  }

  return (
    <div className="grid grid-cols-[240px_minmax(0,1fr)] gap-6">
      <nav aria-label="연구원" className="space-y-1">
        <PersonButton active={!person} onClick={() => setPicked(null)} name="팀 전체" title={data.plan.plan_name} sum={total} />
        <div className="my-2 border-t border-n-150" />
        {rows.map(({ p, sum }) => (
          <PersonButton key={p.name} active={person?.name === p.name} onClick={() => setPicked(p.name)} name={p.name} title={p.title} sum={sum} />
        ))}
      </nav>
      <div className="min-w-0 space-y-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-ui text-n-600">
          {data.plans.length > 1 ? (
            <label className="flex items-center gap-2">
              <span className="sr-only">플랜</span>
              <select
                value={data.plan.plan_id}
                onChange={(e) => {
                  setPicked(null);
                  onPlan(e.target.value);
                }}
                className="rounded-md border border-n-250 bg-n-0 px-2 py-1 text-ui text-n-900"
              >
                {data.plans.map((p) => (
                  <option key={p.plan_id} value={p.plan_id}>{p.plan_name}</option>
                ))}
              </select>
            </label>
          ) : (
            <span className="font-semibold text-n-900">{data.plan.plan_name}</span>
          )}
          <span>
            기준 {data.latest.exported_on} 내보내기
            {data.previous ? `, 지난번 ${data.previous.exported_on}과 비교` : ''}
          </span>
          {!person && (
            <button type="button" onClick={copyWeekly} className="ml-auto rounded-md border border-n-250 bg-n-0 px-3 py-1 text-ui font-medium text-n-800 hover:bg-n-50">
              주간 보고 글 복사
            </button>
          )}
        </div>
        {copied && <p role="status" className="text-meta text-n-600">{copied}</p>}
        {!data.previous && (
          <p className="rounded-md border border-n-200 bg-n-25 px-3 py-2 text-ui text-n-700">
            처음 올린 파일이라 이번 주에 고친 글을 가릴 수 없습니다. 다음 주 파일을 올리면 지난번과 비교해 고친 글이 따로 보입니다.
          </p>
        )}
        {person ? (
          <PersonDetail person={person} tasks={tasksOf(data.tasks, person.name)} refDate={refDate} />
        ) : (
          <TeamTable rows={rows} onPick={setPicked} compared={!!data.previous} />
        )}
      </div>
    </div>
  );
}
