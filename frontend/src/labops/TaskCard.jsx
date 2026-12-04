// 80 — Planner 작업 한 장. 참고 글은 길면 6줄까지 보이고 펼친다. 이력은 누를 때 읽는다.
import { useContext, useState } from 'react';
import { isSchedule, isStalled, period, shortDate } from './labStatus.js';
import { labApi } from './api.js';
import { BoardLinkContext } from './boardLink.js';

// 운영 기록으로 넣기. 이미 넣었으면 그 기록을 연다.
const SEND = [['issue', '현업'], ['task', '기술']];

function SendButtons({ task, link }) {
  const mine = link.links?.get(task.id) || [];
  return (
    <span className="ml-auto flex items-center gap-3" role="group" aria-label="운영 기록에 넣기">
      {SEND.map(([kind, label]) => {
        const hit = mine.find((x) => x.kind === kind);
        return (
          <button key={kind} type="button" onClick={() => link.send(kind, task)}
            title={hit ? `이미 ${label}에 넣은 작업입니다. 누르면 그 기록을 엽니다.` : `이 작업으로 ${label} 기록을 만듭니다(저장 전에 칸을 확인합니다).`}
            className="font-medium text-brand hover:underline">
            {hit ? `${label}에서 보기` : `${label}에 넣기`}
          </button>
        );
      })}
    </span>
  );
}

const STATUS_STYLE = {
  '진행 중': 'bg-brand',
  '완료': 'bg-ok',
  '시작 안 함': 'bg-n-300',
};
const CLAMP = 6;

function Tag({ tone = 'plain', children, title }) {
  const tones = {
    plain: 'border-n-200 bg-n-25 text-n-600',
    brand: 'border-brand-muted bg-brand-subtle text-brand',
    wait: 'border-wait-line bg-wait-bg text-wait',
    err: 'border-err-line bg-err-bg text-err',
  };
  return (
    <span title={title} className={`inline-flex items-center rounded border px-1.5 text-meta ${tones[tone]}`}>
      {children}
    </span>
  );
}

export default function TaskCard({ task, refDate, showOwner = false }) {
  const link = useContext(BoardLinkContext);
  const [open, setOpen] = useState(false);
  const [hist, setHist] = useState(null);
  const [histErr, setHistErr] = useState('');
  const lines = (task.note || '').split('\n');
  const long = lines.length > CLAMP;
  const note = open || !long ? task.note : lines.slice(0, CLAMP).join('\n');
  const others = task.assignees.filter((a) => a !== task.bucket);
  const stalled = isStalled(task, refDate);
  const late = task.status !== '완료' && task.due_on && task.due_on < refDate;

  async function toggleHistory() {
    if (hist) {
      setHist(null);
      return;
    }
    setHistErr('');
    try {
      setHist((await labApi.history(task.id, refDate)).items);
    } catch {
      setHistErr('이력을 읽지 못했습니다.');
    }
  }

  return (
    <article className="rounded-md border border-n-200 bg-n-0 px-4 py-3">
      <header className="flex items-start gap-3">
        <h4 className="min-w-0 flex-1 text-body font-semibold text-n-900">
          {showOwner && <span className="mr-2 font-normal text-n-500">{task.bucket}</span>}
          {task.name}
        </h4>
        <span className="inline-flex shrink-0 items-center gap-1.5 text-meta text-n-600">
          <span className={`size-2 rounded-full ${STATUS_STYLE[task.status] || 'bg-n-300'}`} aria-hidden="true" />
          {task.status || '상태 없음'}
        </span>
      </header>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-meta text-n-500">
        {task.category && <Tag>{task.category}</Tag>}
        {task.request_depts.map((d) => (
          <Tag key={d} title="의뢰 부서">{d}</Tag>
        ))}
        {task.new_latest && <Tag tone="brand">새 작업</Tag>}
        {late && <Tag tone="err">기한 {shortDate(task.due_on)} 지남</Tag>}
        {stalled && <Tag tone="wait" title="진행 중인데 참고 글이 14일 넘게 그대로입니다">글 멈춤</Tag>}
        {period(task) && <span>{period(task)}</span>}
        {others.length > 0 && <span>함께: {others.join(', ')}</span>}
      </div>
      {task.note ? (
        <p className="mt-2 whitespace-pre-wrap break-words text-ui text-n-700">{note}</p>
      ) : (
        <p className="mt-2 text-ui text-n-500">참고 글 없음</p>
      )}
      <footer className="mt-2 flex flex-wrap items-center gap-3 text-meta text-n-500">
        {long && (
          <button type="button" onClick={() => setOpen(!open)} className="font-medium text-brand hover:underline">
            {open ? '접기' : `${lines.length - CLAMP}줄 더 보기`}
          </button>
        )}
        {task.note_changed_known && <span>글 고친 날 {shortDate(task.note_changed_on)}</span>}
        {task.completed_on && <span>완료 {shortDate(task.completed_on)}</span>}
        {task.history_n > 1 && (
          <button type="button" onClick={toggleHistory} aria-expanded={!!hist} className="font-medium text-brand hover:underline">
            {hist ? '이력 닫기' : `지난 글 ${task.history_n - 1}건`}
          </button>
        )}
        {histErr && <span className="text-err">{histErr}</span>}
        {link?.canWrite && !isSchedule(task) && <SendButtons task={task} link={link} />}
      </footer>
      {hist && (
        <ol className="mt-2 space-y-2 border-l-2 border-n-200 pl-3" aria-label="이 작업의 이력">
          {hist.slice(1).map((h, i) => (
            <li key={i}>
              <div className="text-meta text-n-500">
                {h.exported_on} 내보내기, {h.status}
                {h.due_on ? `, 기한 ${shortDate(h.due_on)}` : ''}
              </div>
              <p className="whitespace-pre-wrap break-words text-ui text-n-600">{h.note || '참고 글 없음'}</p>
            </li>
          ))}
        </ol>
      )}
    </article>
  );
}
