// 80 — 연구원 현황의 작업 카드에서 운영 기록(현업, 기술)으로 넣기. LabOpsApp 이 값을 주고 TaskCard 가 읽는다.
// value = { canWrite, links: Map(Planner 작업 ID → [{kind, id, title}]), send(kind, task) } 또는 null(넣을 수 없음)
import { createContext } from 'react';

export const BoardLinkContext = createContext(null);
