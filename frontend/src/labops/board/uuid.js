// 기록 번호(UUID v4, 소문자). 145 는 http(보안 컨텍스트 아님)라 crypto.randomUUID 가 없어 getRandomValues 로 만든다.
export function newId() {
  const b = new Uint8Array(16);
  crypto.getRandomValues(b);
  b[6] = (b[6] & 0x0f) | 0x40;          // 판 4
  b[8] = (b[8] & 0x3f) | 0x80;          // 변형 10xx
  const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
