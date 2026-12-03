import { parseAnswer, splitRefs } from './reportAnswer.js';

test('묶음 출처를 글에서 빼고 목록으로 옮긴다(강재 기호 [S355] 는 남긴다)', () => {
  expect(splitRefs('Frame 351.5 MPa 로 초과 [S5, S6, S9]')).toEqual({ text: 'Frame 351.5 MPa 로 초과', refs: ['S5', 'S6', 'S9'] });
  expect(splitRefs('재질 [S355] 사용 [S2].')).toEqual({ text: '재질 [S355] 사용.', refs: ['S2'] });
});

test('145 실제 답 모양: 머리말과 맺음말을 버리고 번호 제목 아래 항목으로 나눈다', () => {
  const answer = [
    '이 문서의 목적, 주요 결과와 제한사항을 요약하면 다음과 같습니다:', '',
    '1. 목적:', '   - 4-Roller Fairlead 구조 해석 수행 [S1, S2]', '',
    '2. 주요 결과:', '   - Frame 계산응력 351.5 MPa 로 허용응력 초과 [S11]', '   - Seat 도 초과 [S13]', '',
    '3. 제한사항:', '   - 요소 크기 40mm x 40mm [S5]', '',
    '이 요약은 제공된 발췌문을 기반으로 한 것이며, 추가 정보나 추론은 포함하지 않았습니다.',
  ].join('\n');
  expect(parseAnswer(answer)).toMatchObject([
    { title: '목적', items: [{ text: '4-Roller Fairlead 구조 해석 수행', refs: ['S1', 'S2'], bullet: true, line: 3 }] },
    { title: '주요 결과', items: [
      { text: 'Frame 계산응력 351.5 MPa 로 허용응력 초과', refs: ['S11'], bullet: true, line: 6 },
      { text: 'Seat 도 초과', refs: ['S13'], bullet: true }] },
    { title: '제한사항', items: [{ text: '요소 크기 40mm x 40mm', refs: ['S5'], bullet: true }] },
  ]);
});

test('## 제목, 굵은 제목, "제목: 본문" 한 줄 모양도 받는다', () => {
  expect(parseAnswer('## 목적\n- A [S1]\n**주요 결과**\n- B [S2]\n제한사항: C. [S3]').map((s) => [s.title, s.items.map((i) => i.text)]))
    .toEqual([['목적', ['A']], ['주요 결과', ['B']], ['제한사항', ['C.']]]);
});

test('제목에도 줄 번호가 붙는다(제목 줄의 숫자 대조 결과를 보이려고)', () => {
  expect(parseAnswer('## SM490A 결과\n- 응력 315 [S1]').map((s) => [s.title, s.line, s.items[0].line])).toEqual([['SM490A 결과', 0, 1]]);
});

test('출처가 붙은 문장은 머리말처럼 보여도 버리지 않는다', () => {
  expect(parseAnswer('발췌문을 근거로 보면 허용응력 이내다 [S1]')[0].items[0].text).toBe('발췌문을 근거로 보면 허용응력 이내다');
});
