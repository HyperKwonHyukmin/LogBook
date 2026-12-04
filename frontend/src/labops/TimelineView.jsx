// 80 — 연구원 현황의 타임라인: 사람마다 한 줄, 작업을 Planner 의 시작일 ~ 기한 막대로 그린다(Team Planner 타임라인을 옮김, 편집 없음).
// 보이는 기간은 고른 주를 기준으로 6주, 분기, 반년. 막대 색 = 과제 구분(기술개발, 현업지원, 부서추진, 휴가와 출장), 모양 = 상태.
// 1/1 ~ 12/31 같은 긴 작업은 줄 전체를 덮지만 최근에는 그것이 지금 맡은 일이라 기본은 그리고, 숨길 수 있다.
// 막대가 좁으면(이름이 안 들어가면) 이름을 막대 오른쪽 밖에 쓰고 그만큼 줄 자리를 비운다.
import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, Check, X } from 'lucide-react';
import TaskCard from './TaskCard.jsx';
import { Segments, readPref, writePref } from './statusParts.jsx';
import {
  LONG_DAYS, TL_ZOOMS, addDays, barOf, daysBetween, isLong, isSchedule, period, shortDate, stackLanes, timelineRows, timelineWindow,
} from './labStatus.js';

const ZOOM_KEY = 'labops.status.tlzoom';
const HIDE_LONG_KEY = 'labops.status.tlhidelong';
const LANE = 24;
const BAR = 20;
const PAD = 6;
const ROW_MIN = 44;
const POINT_PX = 150;          // 막대 밖에 쓰는 이름의 폭
const NARROW_PX = 90;          // 이보다 좁은 막대는 이름을 밖에 쓴다

export function toneOf(t) {
  if (isSchedule(t)) return 'off';
  const c = t.category || '';
  if (c.includes('기술개발')) return 'rnd';
  if (c.includes('현업')) return 'ops';
  if (c.includes('부서')) return 'dept';
  return 'none';
}

const TONES = {
  rnd: { label: '기술개발과제', box: 'border-tl-rnd bg-tl-rnd-bg' },
  ops: { label: '현업지원과제', box: 'border-tl-ops bg-tl-ops-bg' },
  dept: { label: '부서추진과제', box: 'border-tl-dept bg-tl-dept-bg' },
  off: { label: '휴가와 출장', box: 'border-dashed border-n-400 bg-n-100' },
  none: { label: '구분 없음', box: 'border-n-300 bg-n-0' },
};

function isLateAt(t, ref) {
  return t.status !== '완료' && !!t.due_on && t.due_on < ref;
}

function StatusMark({ t, late }) {
  if (late) return <AlertCircle size={12} className="shrink-0 text-err" aria-hidden="true" />;
  if (t.status === '완료') return <Check size={12} strokeWidth={2.5} className="shrink-0 text-ok" aria-hidden="true" />;
  if (t.status === '진행 중') return <span className="size-1.5 shrink-0 rounded-full bg-brand" aria-hidden="true" />;
  return <span className="size-1.5 shrink-0 rounded-full border border-n-500" aria-hidden="true" />;
}

// 주 괘선(월요일)과 주말 칸을 배경 그림으로 그린다. 기간은 늘 월요일에 시작한다.
function gridStyle(days) {
  return {
    backgroundImage:
      'linear-gradient(to right, var(--color-n-200) 1px, transparent 1px), linear-gradient(to right, transparent calc(100% * 5 / 7), var(--color-n-50) calc(100% * 5 / 7))',
    backgroundSize: `calc(100% * 7 / ${days}) 100%`,
  };
}

function tipOf(t, late) {
  const note = (t.note || '').split('\n').filter((x) => x.trim()).slice(0, 4);
  return [t.name, `${t.status || '상태 없음'}, ${period(t)}${late ? ', 지연' : ''}`, t.category, ...note].filter(Boolean).join('\n');
}

function Bar({ item, win, refDay, pxDay, lane, selected, onSelect }) {
  const { task: t, bar } = item;
  const late = isLateAt(t, refDay);
  const pct = (d) => (daysBetween(win.start, d) / win.days) * 100;
  const top = PAD + lane * LANE;
  const label = `${t.name}, ${t.status || '상태 없음'}, ${period(t)}${late ? ', 지연' : ''}`;
  const tone = TONES[toneOf(t)];
  // 오른쪽 끝 가까이에서는 이름을 왼쪽에 써서 틀 밖으로 나가지 않게 한다
  const flip = pct(bar.start) > 82;
  const side = (from, to) => (flip ? { right: `calc(${100 - pct(addDays(to, 1))}% + 2px)` } : { left: `calc(${pct(from)}% + 1px)` });
  if (bar.point) {
    return (
      <button type="button" onClick={() => onSelect(t)} aria-pressed={selected} aria-label={label} title={tipOf(t, late)}
        className={`absolute flex items-center gap-1.5 rounded px-0.5 text-meta text-n-800 hover:bg-n-0 ${flip ? 'flex-row-reverse text-right' : 'text-left'} ${selected ? 'ring-2 ring-brand-ring' : ''}`}
        style={{ ...side(bar.start, bar.start), top, height: BAR, maxWidth: POINT_PX }}>
        <span className={`size-2.5 shrink-0 rotate-45 border ${late ? 'border-err bg-err-bg' : tone.box}`} aria-hidden="true" />
        <span className="truncate">{t.name}</span>
      </button>
    );
  }
  const a = bar.start < win.start ? win.start : bar.start;
  const b = bar.end > win.end ? win.end : bar.end;
  const left = `calc(${pct(a)}% + 1px)`;
  const width = `calc(${((daysBetween(a, b) + 1) / win.days) * 100}% - 3px)`;
  if (item.narrow) {
    return (
      <button type="button" onClick={() => onSelect(t)} aria-pressed={selected} aria-label={label} title={tipOf(t, late)}
        className={`absolute flex items-center gap-1.5 rounded text-meta text-n-800 hover:bg-n-0 ${flip ? 'flex-row-reverse text-right' : 'text-left'} ${selected ? 'z-10 ring-2 ring-brand-ring' : 'hover:z-10'}`}
        style={{ ...side(a, b), top, height: BAR, maxWidth: POINT_PX + 40 }}>
        <span className={`grid h-full shrink-0 place-items-center rounded border ${late ? 'border-err bg-err-bg' : tone.box}`} style={{ width: Math.max(12, (daysBetween(a, b) + 1) * pxDay - 3) }}>
          <StatusMark t={t} late={late} />
        </span>
        <span className="truncate">{t.name}</span>
      </button>
    );
  }
  const cut = `${bar.start < win.start ? ' rounded-l-none' : ''}${bar.end > win.end ? ' rounded-r-none' : ''}`;
  return (
    <button type="button" onClick={() => onSelect(t)} aria-pressed={selected} aria-label={label} title={tipOf(t, late)}
      className={`absolute flex items-center gap-1 overflow-hidden rounded border px-1.5 text-left text-meta text-n-800${cut} ${late ? 'border-err bg-err-bg' : tone.box} ${selected ? 'z-10 ring-2 ring-brand-ring' : 'hover:z-10 hover:shadow-sm'}`}
      style={{ left, width, top, height: BAR }}>
      <StatusMark t={t} late={late} />
      <span className="truncate">{t.name}</span>
    </button>
  );
}

function PersonLine({ row, team, refDay, win, pxDay, reserve, selId, onSelect, onPerson }) {
  const items = useMemo(() => row.items.map((it) => {
    if (it.bar.point) return it;
    const a = it.bar.start < win.start ? win.start : it.bar.start;
    const b = it.bar.end > win.end ? win.end : it.bar.end;
    return { ...it, narrow: (daysBetween(a, b) + 1) * pxDay < NARROW_PX };
  }), [row.items, win, pxDay]);
  const { lane, count } = useMemo(() => stackLanes(items, reserve), [items, reserve]);
  const height = Math.max(ROW_MIN, PAD * 2 + count * LANE - (LANE - BAR));
  const refAt = refDay >= win.start && refDay <= win.end ? ((daysBetween(win.start, refDay) + 0.5) / win.days) * 100 : null;
  const open = row.items.filter((it) => it.task.status !== '완료').length;
  return (
    <div className="flex border-t border-n-150">
      <div className="w-[176px] shrink-0 px-3 py-2">
        <button type="button" onClick={() => onPerson(team.team, row.p.name)} className="text-ui font-semibold text-n-900 hover:text-brand hover:underline">
          {row.p.name}
        </button>
        <p className="text-meta text-n-500">
          {row.p.title}
          {row.p.title && open > 0 ? ', ' : ''}
          {open > 0 && `남은 작업 ${open}`}
        </p>
        {row.lateBefore.length > 0 && (
          <p className="text-meta text-err" title={row.lateBefore.map((t) => `${t.name} (기한 ${shortDate(t.due_on)})`).join('\n')}>
            이 기간 앞 지연 {row.lateBefore.length}
          </p>
        )}
      </div>
      <div className="relative min-w-0 flex-1 overflow-hidden border-l border-n-200" style={{ ...gridStyle(win.days), height }}>
        {refAt !== null && <div className="absolute inset-y-0 w-px bg-brand" style={{ left: `${refAt}%` }} aria-hidden="true" />}
        {items.map((it) => (
          <Bar key={it.task.id} item={it} win={win} refDay={refDay} pxDay={pxDay} lane={lane.get(it.task.id) || 0} selected={selId === it.task.id} onSelect={onSelect} />
        ))}
        {!row.items.length && <span className="absolute left-3 top-1/2 -translate-y-1/2 text-meta text-n-500">이 기간에 그린 작업이 없습니다</span>}
      </div>
    </div>
  );
}

function DateHeader({ win, trackRef, refDate }) {
  const months = [];
  const mondays = [];
  for (let i = 0; i < win.days; i += 1) {
    const d = addDays(win.start, i);
    const m = `${Number(d.slice(5, 7))}월`;
    if (months.at(-1)?.label === m) months.at(-1).n += 1;
    else months.push({ label: m, n: 1 });
    if (i % 7 === 0) mondays.push(d);
  }
  const refAt = refDate && refDate >= win.start && refDate <= win.end ? ((daysBetween(win.start, refDate) + 0.5) / win.days) * 100 : null;
  return (
    <div className="sticky top-0 z-20 flex border-b border-n-200 bg-n-0">
      <div className="flex w-[176px] shrink-0 items-end px-3 pb-1.5 text-meta font-medium text-n-600">연구원</div>
      <div ref={trackRef} className="relative min-w-0 flex-1 border-l border-n-200">
        <div className="flex h-6 border-b border-n-150 text-meta font-medium text-n-700">
          {months.map((m) => (
            <div key={m.label} className="truncate border-l border-n-200 px-1.5 leading-6 first:border-l-0" style={{ width: `${(m.n / win.days) * 100}%` }}>
              {m.label}
            </div>
          ))}
        </div>
        <div className="relative flex h-6 text-meta tabular-nums text-n-500">
          {mondays.map((d) => (
            <div key={d} className="truncate border-l border-n-200 px-1 leading-6 first:border-l-0" style={{ width: `${(7 / win.days) * 100}%` }}>
              {shortDate(d)}
            </div>
          ))}
          {refAt !== null && (
            <span className="absolute top-0 -translate-x-1/2 rounded bg-brand px-1 text-meta leading-5 text-n-0" style={{ left: `${refAt}%` }}>
              기준일
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div aria-label="범례" className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-meta text-n-600">
      {Object.entries(TONES).map(([k, v]) => (
        <span key={k} className="inline-flex items-center gap-1.5">
          <span className={`h-3 w-5 rounded-sm border ${v.box}`} aria-hidden="true" />
          {v.label}
        </span>
      ))}
      <span className="h-3 border-l border-n-250" aria-hidden="true" />
      <span className="inline-flex items-center gap-1"><Check size={12} strokeWidth={2.5} className="text-ok" aria-hidden="true" />완료</span>
      <span className="inline-flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-brand" aria-hidden="true" />진행 중</span>
      <span className="inline-flex items-center gap-1.5"><span className="size-1.5 rounded-full border border-n-500" aria-hidden="true" />시작 전</span>
      <span className="inline-flex items-center gap-1"><AlertCircle size={12} className="text-err" aria-hidden="true" />지연(빨간 테두리)</span>
      <span className="inline-flex items-center gap-1.5"><span className="size-2 rotate-45 border border-n-500" aria-hidden="true" />날짜가 하나뿐인 작업</span>
      <span className="inline-flex items-center gap-1.5"><span className="h-3 w-px bg-brand" aria-hidden="true" />기준일(올린 파일의 내보낸 날짜)</span>
    </div>
  );
}

export default function TimelineView({ summaries, week, grouped, onPerson }) {
  const [zoom, setZoom] = useState(() => {
    const z = readPref(ZOOM_KEY, '6w');
    return TL_ZOOMS.some((x) => x.key === z) ? z : '6w';
  });
  const [hideLong, setHideLong] = useState(() => readPref(HIDE_LONG_KEY, '') === '1');
  const showLong = !hideLong;
  const [selId, setSelId] = useState(null);
  const [trackW, setTrackW] = useState(0);
  const trackRef = useRef(null);

  useEffect(() => {
    const el = trackRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(() => setTrackW(el.clientWidth));
    ro.observe(el);
    setTrackW(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  const win = useMemo(() => timelineWindow(week, TL_ZOOMS.find((z) => z.key === zoom).weeks), [week, zoom]);
  const groups = useMemo(() => summaries.map((s) => ({ s, rows: timelineRows(s.team, win, showLong) })), [summaries, win, showLong]);
  const pxDay = trackW ? trackW / win.days : 24;
  const reserve = Math.ceil(POINT_PX / pxDay);
  const counts = useMemo(() => {
    let long = 0;
    let undated = 0;
    for (const { s } of groups) {
      for (const t of s.team.tasks) {
        const bar = barOf(t);
        if (!bar) undated += 1;
        else if (isLong(t) && bar.end >= win.start && bar.start <= win.end) long += 1;
      }
    }
    return { long, undated };
  }, [groups, win]);
  const refDate = summaries.reduce((acc, s) => (s.ref > acc ? s.ref : acc), '');

  let sel = null;
  for (const { s } of groups) {
    const t = s.team.tasks.find((x) => x.id === selId);
    if (t) sel = { task: t, ref: s.ref };
  }

  function chooseZoom(z) {
    setZoom(z);
    writePref(ZOOM_KEY, z);
  }
  function toggleHideLong(on) {
    setHideLong(on);
    writePref(HIDE_LONG_KEY, on ? '1' : '');
  }
  function select(t) {
    setSelId(selId === t.id ? null : t.id);
  }
  useEffect(() => {
    if (selId) document.getElementById('tl-picked')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [selId]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Segments label="기간" items={TL_ZOOMS} value={zoom} onChange={chooseZoom} />
        <span className="text-ui tabular-nums text-n-600">{shortDate(win.start)} ~ {shortDate(win.end)}</span>
        <label className="inline-flex items-center gap-1.5 text-ui text-n-700">
          <input type="checkbox" checked={hideLong} onChange={(e) => toggleHideLong(e.target.checked)} className="size-4 accent-brand" />
          두 달 넘는 긴 작업 숨기기
          {counts.long > 0 && <span className="text-n-500">({counts.long}건)</span>}
        </label>
      </div>

      <div role="region" aria-label="연구원별 타임라인" className="rounded-lg border border-n-200 bg-n-0">
        <DateHeader win={win} trackRef={trackRef} refDate={refDate} />
        {groups.map(({ s, rows }) => (
          <div key={s.team.team}>
            {grouped && (
              <div className="border-t-2 border-n-200 bg-n-25 px-3 py-2 text-ui font-semibold text-n-900">
                {s.team.team}
                <span className="ml-2 text-meta font-normal text-n-500">{shortDate(s.ref)} 파일{s.team.stale ? '(이 주 파일 없음)' : ''}</span>
              </div>
            )}
            {rows.map((row) => (
              <PersonLine key={row.p.name} row={row} team={s.team} refDay={s.ref} win={win} pxDay={pxDay} reserve={reserve} selId={selId}
                onSelect={select} onPerson={onPerson} />
            ))}
          </div>
        ))}
      </div>

      <Legend />
      {(counts.undated > 0 || (!showLong && counts.long > 0)) && (
        <p className="text-meta text-n-500">
          {!showLong && counts.long > 0 && `${LONG_DAYS}일 넘는 긴 작업 ${counts.long}건`}
          {!showLong && counts.long > 0 && counts.undated > 0 && '과 '}
          {counts.undated > 0 && `시작일과 기한이 모두 없는 작업 ${counts.undated}건`}
          은 막대로 그리지 않았습니다. 현황판에서 볼 수 있습니다.
        </p>
      )}

      {sel && (
        <section id="tl-picked" aria-label="고른 작업" className="scroll-mt-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-ui font-semibold text-n-900">고른 작업</h3>
            <button type="button" aria-label="고른 작업 닫기" onClick={() => setSelId(null)} className="grid size-7 place-items-center rounded text-n-600 hover:bg-n-100">
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          <TaskCard key={sel.task.id} task={sel.task} refDate={sel.ref} showOwner />
        </section>
      )}
    </div>
  );
}
