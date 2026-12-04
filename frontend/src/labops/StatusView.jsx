// 80 — 연구원 현황. 연구실의 세 팀(구조솔루션팀, 시스템솔루션팀, 하중구조솔루션팀)을 나눠 보고, 주차를 골라 그 주의 현황을 본다.
// 팀 = Teams 플랜 하나(서버 service.TEAMS 가 플랜 이름으로 가른다). 주차 = 올린 파일의 내보낸 날짜가 든 주.
// 보기 둘: 현황판(Team Planner 현황판을 옮김: 사람 목록과 팀 전체 묶음 또는 한 사람), 주간 보고(사람 × 고친 글, 완료, 지연, 휴가와 출장).
// 연구실 전체를 고르면 현황판은 팀별로 묶은 현황표(사람 × 숫자)다.
import { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import TaskCard from './TaskCard.jsx';
import {
  SECTIONS, addSums, groupBySection, isStalled, shortDate, tasksOf, teamSummary, weekRange, weekSchedule, weeklyText,
} from './labStatus.js';

const ALL = 'all';
const TEAM_KEY = 'labops.status.team';
const VIEW_KEY = 'labops.status.view';

function readPref(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}
function writePref(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* 저장하지 못해도 화면은 그대로 쓴다 */
  }
}

const segBtn = (on) =>
  `rounded px-3 py-1 text-ui transition-colors duration-150 ${on ? 'bg-brand-subtle font-semibold text-brand' : 'text-n-700 hover:bg-n-50'}`;

function Segments({ label, items, value, onChange }) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md border border-n-250 bg-n-0 p-0.5">
      {items.map((it) => (
        <button key={it.key} type="button" aria-pressed={value === it.key} onClick={() => onChange(it.key)} className={segBtn(value === it.key)}>
          {it.label}
          {it.note && <span className="ml-1 font-normal text-n-500">{it.note}</span>}
        </button>
      ))}
    </div>
  );
}

function WeekNav({ weeks, week, onWeek }) {
  const i = weeks.findIndex((w) => w.week === week);
  const older = weeks[i + 1];
  const newer = i > 0 ? weeks[i - 1] : null;
  const arrow = 'grid size-8 place-items-center rounded-md border border-n-250 bg-n-0 text-n-700 hover:bg-n-50 disabled:cursor-default disabled:bg-n-50 disabled:text-n-300';
  return (
    <div className="flex items-center gap-1">
      <button type="button" aria-label="지난 주" disabled={!older} onClick={() => onWeek(older.week)} className={arrow}>
        <ChevronLeft size={16} aria-hidden="true" />
      </button>
      <label>
        <span className="sr-only">주차</span>
        <select value={week} onChange={(e) => onWeek(e.target.value)} className="h-8 rounded-md border border-n-250 bg-n-0 px-2 text-ui font-semibold text-n-900">
          {weeks.map((w) => (
            <option key={w.week} value={w.week}>{w.label} ({weekRange(w.week)})</option>
          ))}
        </select>
      </label>
      <button type="button" aria-label="다음 주" disabled={!newer} onClick={() => onWeek(newer.week)} className={arrow}>
        <ChevronRight size={16} aria-hidden="true" />
      </button>
      {newer && (
        <button type="button" onClick={() => onWeek(weeks[0].week)} className="ml-1 text-ui font-medium text-brand hover:underline">
          최근 주로
        </button>
      )}
    </div>
  );
}

const SUM_ITEMS = [
  { key: 'late', label: '지연', tone: 'text-err' },
  { key: 'changed', label: '이번 주 고친 글' },
  { key: 'doing', label: '진행 중', filter: false },
  { key: 'done', label: '이번 주 완료' },
  { key: 'stalled', label: '글 멈춤', tone: 'text-wait', hint: '진행 중인데 참고 글이 14일 넘게 그대로인 작업' },
];
const ONLY_LABEL = { late: '지연', changed: '이번 주 고친 글', done: '이번 주 완료', stalled: '글 멈춤' };

/** 요약 숫자 한 줄. 팀 현황판에서는 숫자를 누르면 그 작업만 팀 전체로 본다(다시 누르면 풀림). */
function SummaryLine({ sum, only, onOnly }) {
  return (
    <p className="flex flex-wrap items-baseline gap-x-5 gap-y-1 text-ui text-n-600">
      {SUM_ITEMS.map((it) => {
        const n = sum[it.key] || 0;
        const num = <b className={`tabular-nums ${n ? it.tone || 'text-n-900' : 'text-n-500'}`}>{n}</b>;
        if (!onOnly || it.filter === false || !n) {
          return (
            <span key={it.key} title={it.hint}>
              {it.label} {num}
            </span>
          );
        }
        return (
          <button key={it.key} type="button" title={it.hint} aria-pressed={only === it.key} onClick={() => onOnly(only === it.key ? null : it.key)}
            className={`rounded px-1.5 py-0.5 -mx-1.5 hover:bg-n-100 ${only === it.key ? 'bg-brand-subtle text-brand' : ''}`}>
            {it.label} {num}
          </button>
        );
      })}
    </p>
  );
}

function Notice({ children }) {
  return <p className="rounded-md border border-n-200 bg-n-0 px-3 py-2 text-ui text-n-700">{children}</p>;
}

/* ---------- 연구실 전체 현황표 ---------- */
const COLS = [
  ['late', '지연'],
  ['changed', '이번 주 고친 글'],
  ['doing', '진행 중'],
  ['done', '이번 주 완료'],
  ['stalled', '글 멈춤'],
];

function NumCells({ sum, strong }) {
  return COLS.map(([k]) => (
    <td key={k} className={`px-3 py-2 text-right tabular-nums ${sum[k] ? (k === 'late' ? 'font-semibold text-err' : strong ? 'font-semibold text-n-900' : 'text-n-800') : 'text-n-300'}`}>
      {sum[k] || 0}
    </td>
  ));
}

function LabTable({ teams, summaries, onTeam, onPerson }) {
  return (
    <div className="overflow-hidden rounded-lg border border-n-200 bg-n-0">
      <table className="w-full text-ui">
        <thead className="bg-n-50 text-meta text-n-600">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-medium">팀과 연구원</th>
            {COLS.map(([k, label]) => (
              <th key={k} scope="col" className="w-[112px] px-3 py-2 text-right font-medium">{label}</th>
            ))}
            <th scope="col" className="w-[150px] px-3 py-2 text-right font-medium">마지막으로 글 고친 날</th>
          </tr>
        </thead>
        {teams.map((t) => {
          const s = summaries.find((x) => x.team.team === t.team);
          if (!s) {
            return (
              <tbody key={t.team} className="border-t-2 border-n-200">
                <tr className="bg-n-25">
                  <th scope="rowgroup" className="px-3 py-2 text-left font-semibold text-n-700">{t.team}</th>
                  <td colSpan={COLS.length + 1} className="px-3 py-2 text-n-500">이 주까지 올린 파일이 없습니다</td>
                </tr>
              </tbody>
            );
          }
          const { team, ref, rows, total } = s;
          return (
          <tbody key={team.team} className="border-t-2 border-n-200">
            <tr className="bg-n-25">
              <th scope="rowgroup" className="px-3 py-2 text-left">
                <button type="button" onClick={() => onTeam(team.team)} className="font-semibold text-n-900 hover:text-brand hover:underline">
                  {team.team}
                </button>
                <span className="ml-2 text-meta font-normal text-n-500">
                  {rows.length}명, {shortDate(ref)} 파일{team.stale ? '(이 주 파일 없음)' : ''}
                </span>
              </th>
              <NumCells sum={total} strong />
              <td className="px-3 py-2 text-right text-n-600">{team.previous ? shortDate(total.lastChanged) || '없음' : ''}</td>
            </tr>
            {rows.map(({ p, sum }) => (
              <tr key={p.name} className="border-t border-n-150 hover:bg-n-25">
                <th scope="row" className="py-2 pl-7 pr-3 text-left font-normal">
                  <button type="button" onClick={() => onPerson(team.team, p.name)} className="font-semibold text-n-900 hover:text-brand hover:underline">
                    {p.name}
                  </button>
                  {p.title && <span className="ml-2 text-meta text-n-500">{p.title}</span>}
                </th>
                <NumCells sum={sum} />
                <td className="px-3 py-2 text-right text-n-600">{team.previous ? shortDate(sum.lastChanged) || '없음' : ''}</td>
              </tr>
            ))}
          </tbody>
          );
        })}
      </table>
    </div>
  );
}

/* ---------- 팀 현황판 ---------- */
function PersonRow({ active, onClick, name, sub, sum }) {
  const cell = (n, late) => (
    <span className={`rounded px-1 text-center tabular-nums ${n ? (late ? 'bg-err-bg font-semibold text-err' : 'text-n-900') : 'text-n-300'}`}>{n}</span>
  );
  return (
    <button type="button" onClick={onClick} aria-current={active ? 'true' : undefined}
      className={`grid w-full grid-cols-[minmax(0,1fr)_36px_48px_36px] items-center gap-1 border-t border-n-150 px-3 py-2 text-left transition-colors duration-150 ${active ? 'bg-brand-subtle' : 'hover:bg-n-50'}`}>
      <span className="min-w-0">
        <span className={`block truncate text-ui font-semibold ${active ? 'text-brand' : 'text-n-900'}`}>{name}</span>
        {sub && <span className="block truncate text-meta text-n-500">{sub}</span>}
      </span>
      {cell(sum.late, true)}
      {cell(sum.changed)}
      {cell(sum.doing)}
    </button>
  );
}

function itemMeta(key, t) {
  if (key === 'late') return { text: `기한 ${shortDate(t.due_on)} 지남`, tone: 'text-err' };
  if (key === 'done') return { text: `완료 ${shortDate(t.completed_on)}`, tone: 'text-n-500' };
  if (key === 'stalled') return { text: `글 ${shortDate(t.note_changed_on)}`, tone: 'text-wait' };
  return { text: t.new_latest ? '새 작업' : '', tone: 'text-brand' };     // 고친 글은 구역 이름이 이미 말한다
}

const DIGEST = [['late', '지연'], ['changed', '이번 주 고친 글'], ['done', '이번 주 완료']];

/** 팀 전체: 사람마다 이번 주에 볼 것(지연, 고친 글, 완료)만 짧게. Team Planner 의 팀 전체 묶음. */
function TeamDigest({ summary, only, onPick }) {
  const { team, ref, rows } = summary;
  const blocks = rows.map(({ p, sum }) => {
    const mine = tasksOf(team.tasks, p.name);
    const g = groupBySection(mine, ref);
    const secs = only
      ? [[only, ONLY_LABEL[only], only === 'stalled' ? mine.filter((t) => isStalled(t, ref)) : g[only]]]
      : DIGEST.map(([k, label]) => [k, label, g[k]]);
    return { p, sum, secs: secs.filter(([, , list]) => list.length) };
  }).filter((b) => !only || b.secs.length);
  if (!blocks.length) return <p className="text-ui text-n-500">이 조건에 맞는 작업이 없습니다.</p>;
  return (
    <div className="divide-y divide-n-200 overflow-hidden rounded-lg border border-n-200 bg-n-0">
      {blocks.map(({ p, sum, secs }) => (
        <section key={p.name} aria-label={p.name} className="grid grid-cols-[150px_minmax(0,1fr)] gap-4 px-4 py-3">
          <div className="min-w-0">
            <button type="button" onClick={() => onPick(p.name)} className="text-ui font-semibold text-n-900 hover:text-brand hover:underline">
              {p.name}
            </button>
            {p.title && <p className="text-meta text-n-500">{p.title}</p>}
          </div>
          <div className="min-w-0 space-y-2">
            {secs.length === 0 && (
              <p className="text-ui text-n-500">
                이번 주에 고친 글이 없습니다{sum.doing ? `. 진행 중 ${sum.doing}건` : ''}
              </p>
            )}
            {secs.map(([k, label, list]) => (
              <div key={k}>
                <p className={`text-meta font-semibold ${k === 'late' ? 'text-err' : 'text-n-600'}`}>
                  {label} <span className="tabular-nums">{list.length}</span>
                </p>
                <ul className="mt-0.5">
                  {list.map((t) => {
                    const m = itemMeta(k, t);
                    return (
                      <li key={t.id} className="flex items-baseline gap-3 py-0.5 text-ui">
                        <span className={`min-w-0 flex-1 truncate ${k === 'late' ? 'text-err' : 'text-n-800'}`} title={t.name}>{t.name}</span>
                        {m.text && <span className={`shrink-0 text-meta tabular-nums ${m.tone}`}>{m.text}</span>}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </section>
      ))}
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
      {shown.length === 0 && <p className="text-ui text-n-500">이 주에 보일 작업이 없습니다.</p>}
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

function TeamBoard({ summary, picked, onPick, only }) {
  const { team, ref, rows, total } = summary;
  const person = rows.find((r) => r.p.name === picked)?.p;
  return (
    <div className="grid grid-cols-[260px_minmax(0,1fr)] gap-6">
      <nav aria-label="연구원" className="self-start overflow-hidden rounded-lg border border-n-200 bg-n-0">
        <div aria-hidden="true" className="grid grid-cols-[minmax(0,1fr)_36px_48px_36px] gap-1 bg-n-50 px-3 py-1.5 text-meta text-n-600">
          <span>연구원</span>
          <span className="text-center">지연</span>
          <span className="text-center">고친 글</span>
          <span className="text-center">진행</span>
        </div>
        <PersonRow active={!person} onClick={() => onPick(null)} name="팀 전체" sub={`${team.team}, ${rows.length}명`} sum={total} />
        {rows.map(({ p, sum }) => (
          <PersonRow key={p.name} active={person?.name === p.name} onClick={() => onPick(p.name)} name={p.name} sub={p.title} sum={sum} />
        ))}
      </nav>
      <div className="min-w-0">
        {person ? (
          <PersonDetail person={person} tasks={tasksOf(team.tasks, person.name)} refDate={ref} />
        ) : (
          <TeamDigest summary={summary} only={only} onPick={onPick} />
        )}
      </div>
    </div>
  );
}

/* ---------- 주간 보고 표 ---------- */
function NoteItems({ list, tone }) {
  if (!list.length) return <span className="text-n-300">—</span>;
  return (
    <ul className="space-y-2">
      {list.map((t) => (
        <li key={t.id}>
          <p className={`text-ui font-semibold ${tone || 'text-n-900'}`}>{t.name}</p>
          {t.note && <p className="line-clamp-3 whitespace-pre-line break-words text-meta text-n-600">{t.note}</p>}
        </li>
      ))}
    </ul>
  );
}

function NameItems({ list, meta, tone }) {
  if (!list.length) return <span className="text-n-300">—</span>;
  return (
    <ul className="space-y-1">
      {list.map((t) => (
        <li key={t.id} className="text-ui">
          <span className={tone || 'text-n-800'}>{t.name}</span>
          <span className="ml-1.5 whitespace-nowrap text-meta tabular-nums text-n-500">{meta(t)}</span>
        </li>
      ))}
    </ul>
  );
}

function WeeklyTable({ summaries, grouped, onPerson }) {
  return (
    <div className="overflow-hidden rounded-lg border border-n-200 bg-n-0">
      <table className="w-full table-fixed text-ui">
        <colgroup>
          <col className="w-[150px]" />
          <col />
          <col className="w-[19%]" />
          <col className="w-[17%]" />
          <col className="w-[19%]" />
        </colgroup>
        <thead className="bg-n-50 text-meta text-n-600">
          <tr>
            {['연구원', '이번 주 고친 글', '이번 주 완료', '지연', '휴가와 출장'].map((h) => (
              <th key={h} scope="col" className="px-3 py-2 text-left font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        {summaries.map(({ team, ref, rows }) => (
          <tbody key={team.team} className="border-t-2 border-n-200">
            {grouped && (
              <tr className="bg-n-25">
                <th scope="rowgroup" colSpan={5} className="px-3 py-2 text-left font-semibold text-n-900">
                  {team.team}
                  <span className="ml-2 text-meta font-normal text-n-500">{shortDate(ref)} 파일{team.stale ? '(이 주 파일 없음)' : ''}</span>
                </th>
              </tr>
            )}
            {rows.map(({ p }) => {
              const mine = tasksOf(team.tasks, p.name);
              const g = groupBySection(mine, ref);
              return (
                <tr key={p.name} className="border-t border-n-150 align-top">
                  <th scope="row" className="px-3 py-3 text-left font-normal">
                    <button type="button" onClick={() => onPerson(team.team, p.name)} className="font-semibold text-n-900 hover:text-brand hover:underline">
                      {p.name}
                    </button>
                    {p.title && <p className="text-meta text-n-500">{p.title}</p>}
                  </th>
                  <td className="px-3 py-3"><NoteItems list={g.changed} /></td>
                  <td className="px-3 py-3"><NameItems list={g.done} meta={(t) => shortDate(t.completed_on)} /></td>
                  <td className="px-3 py-3"><NameItems list={g.late} tone="text-err" meta={(t) => `기한 ${shortDate(t.due_on)}`} /></td>
                  <td className="px-3 py-3"><NoteItems list={weekSchedule(mine, ref, !!team.previous)} tone="text-n-800" /></td>
                </tr>
              );
            })}
          </tbody>
        ))}
      </table>
    </div>
  );
}

/* ---------- 화면 ---------- */
export default function StatusView({ data, onWeek }) {
  const [teamKey, setTeamKey] = useState(() => readPref(TEAM_KEY, ALL));
  const [view, setView] = useState(() => (readPref(VIEW_KEY, 'board') === 'weekly' ? 'weekly' : 'board'));
  const [picked, setPicked] = useState(null);
  const [only, setOnly] = useState(null);
  const [copied, setCopied] = useState('');

  const summaries = useMemo(() => data.teams.filter((t) => t.plan).map(teamSummary), [data]);
  const scope = data.teams.some((t) => t.team === teamKey) ? teamKey : ALL;
  const current = summaries.find((s) => s.team.team === scope);
  const shown = scope === ALL ? summaries : current ? [current] : [];
  const total = useMemo(() => addSums(shown.map((s) => s.total)), [shown]);

  function chooseTeam(key, person = null) {
    setTeamKey(key);
    writePref(TEAM_KEY, key);
    setPicked(person);
    setOnly(null);
  }
  function chooseView(v) {
    setView(v);
    writePref(VIEW_KEY, v);
    setOnly(null);
  }
  function openPerson(team, name) {
    chooseTeam(team, name);
    chooseView('board');
  }

  async function copyWeekly() {
    const text = shown.map((s) => weeklyText(s.team.team, s.team.members, s.team.tasks, s.ref)).join('\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopied('주간 보고 글을 복사했습니다.');
    } catch {
      setCopied('복사하지 못했습니다. 브라우저가 클립보드를 막았습니다.');
    }
  }

  const teamItems = [
    { key: ALL, label: '연구실 전체' },
    ...data.teams.map((t) => ({ key: t.team, label: t.team, note: t.plan ? '' : '파일 없음' })),
  ];
  const week = data.weeks.find((w) => w.week === data.week);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <Segments label="팀" items={teamItems} value={scope} onChange={(k) => chooseTeam(k)} />
        <WeekNav weeks={data.weeks} week={data.week} onWeek={(w) => { setOnly(null); onWeek(w); }} />
        <div className="ml-auto flex items-center gap-3">
          <Segments label="보기" items={[{ key: 'board', label: '현황판' }, { key: 'weekly', label: '주간 보고' }]} value={view} onChange={chooseView} />
          {shown.length > 0 && (
            <button type="button" onClick={copyWeekly} className="h-8 rounded-md border border-n-250 bg-n-0 px-3 text-ui font-medium text-n-800 hover:bg-n-50">
              주간 보고 글 복사
            </button>
          )}
        </div>
      </div>
      {copied && <p role="status" className="text-meta text-n-600">{copied}</p>}

      {scope !== ALL && !current ? (
        <Notice>
          {scope}은 {week?.label}까지 올린 파일이 없습니다. 이 팀의 Teams 플랜을 내보내 위쪽 [주간업무보고 올리기]로 올리면 보입니다.
        </Notice>
      ) : (
        <>
          <div className="space-y-1">
            {current ? (
              <p className="text-meta text-n-600">
                기준 {current.ref} 내보내기{current.team.previous ? `, 지난번 ${current.team.previous.exported_on}과 비교` : ''}
              </p>
            ) : (
              <p className="text-meta text-n-600">팀마다 그 주에 올린 마지막 파일로 셉니다.</p>
            )}
            <SummaryLine sum={total} only={only} onOnly={current && view === 'board' && !picked ? setOnly : null} />
          </div>
          {current?.team.stale && <Notice>{week?.label}에 올린 이 팀 파일이 없어 {current.ref} 파일로 봅니다.</Notice>}
          {current && !current.team.previous && (
            <Notice>이 팀이 처음 올린 파일이라 이번 주에 고친 글을 가릴 수 없습니다. 다음 주 파일을 올리면 지난번과 비교해 고친 글이 따로 보입니다.</Notice>
          )}
          {only && current && view === 'board' && !picked && (
            <p className="text-ui text-n-700">
              <b>{ONLY_LABEL[only]}</b> 작업만 보는 중
              <button type="button" onClick={() => setOnly(null)} className="ml-3 font-medium text-brand hover:underline">모두 보기</button>
            </p>
          )}
          {view === 'weekly' ? (
            <WeeklyTable summaries={shown} grouped={scope === ALL} onPerson={openPerson} />
          ) : current ? (
            <TeamBoard summary={current} picked={picked} onPick={setPicked} only={only} />
          ) : (
            <LabTable teams={data.teams} summaries={summaries} onTeam={(k) => chooseTeam(k)} onPerson={(team, name) => chooseTeam(team, name)} />
          )}
        </>
      )}
    </div>
  );
}
