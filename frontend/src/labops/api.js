// 80 — 연구실 운영 API. 본인 확인은 연구실 전용 쿠키(hitess_portal)라 Authorization 머리를 보내지 않는다.
export class LabApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : detail?.reason || detail?.message || `http_${status}`);
    this.status = status;
    this.detail = detail;
  }
}

// 401(연구실 전용 로그인이 끝남)을 화면 틀(LabOpsApp)에 알린다. 운영 기록을 쓰는 도중에 끝나도 같은 안내로 간다.
let onUnauthorized = null;
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

async function request(path, options = {}) {
  const res = await fetch(`/api/lab-ops${path}`, { credentials: 'same-origin', ...options });
  if (res.ok) return res;
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (res.status === 401 && onUnauthorized) onUnauthorized();
  throw new LabApiError(res.status, body?.detail ?? null);
}

async function call(path, options = {}) {
  const res = await request(path, options);
  try {
    return await res.json();
  } catch {
    return null;
  }
}

const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export const labApi = {
  me: () => call('/me'),
  status: (week) => call('/status' + (week ? `?week=${encodeURIComponent(week)}` : '')),
  imports: () => call('/imports'),
  /** upto = 보는 주의 기준일. 그날까지 내보낸 파일의 이력만(지난 주를 볼 때 그 뒤의 글이 섞이지 않게) */
  history: (taskId, upto) => call(`/tasks/${encodeURIComponent(taskId)}/history` + (upto ? `?upto=${encodeURIComponent(upto)}` : '')),
  upload: (file) => {
    const form = new FormData();
    form.append('file', file);
    return call('/imports', { method: 'POST', body: form });
  },
};

// 76 — 운영 기록(옛 LeaderBoard). 기록은 평문 JSON(data)으로 주고받는다. 409 면 err.detail = { code: 'conflict', current, deleted }.
const B = '/board';
const enc = encodeURIComponent;
async function bytes(path) {
  const res = await request(path);
  return new Uint8Array(await res.arrayBuffer());
}

export const boardApi = {
  access: () => call(`${B}/access`),
  listRecords: async () => (await call(`${B}/records`)).records,
  /** rev 0 = 새 기록. 돌려주는 값 { id, rev, updated_at } */
  putRecord: (id, data, rev) => call(`${B}/records/${enc(id)}`, json('PUT', { data, rev })),
  deleteRecord: (id, rev) => call(`${B}/records/${enc(id)}?rev=${enc(rev)}`, { method: 'DELETE' }),
  /** 파일 바이트를 그대로 올린다. 돌려주는 값 { id, size, sha256 }(지문은 서버가 계산) */
  uploadFile: (id, blob) => call(`${B}/files/${enc(id)}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: blob }),
  downloadFile: (id) => bytes(`${B}/files/${enc(id)}`),
  deleteFile: (id) => call(`${B}/files/${enc(id)}`, { method: 'DELETE' }),
  getShare: () => call(`${B}/share`),
  putShareViewers: (viewers) => call(`${B}/share/viewers`, json('PUT', { viewers })),
  deleteShare: () => call(`${B}/share`, { method: 'DELETE' }),
};

export class ReadOnlyError extends Error {
  constructor() {
    super('보기 전용이라 고칠 수 없습니다.');
    this.name = 'ReadOnlyError';
  }
}

/** 남의 기록을 보기 전용으로 읽는 길(useOpsData 의 source). 쓰기는 서버에 보내지 않고 막는다(서버에도 쓰기 길이 없다). */
export function sharedSource(owner) {
  const b = `${B}/shared/${enc(owner)}`;
  const readOnly = async () => {
    throw new ReadOnlyError();
  };
  return {
    readOnly: true,
    owner,
    listRecords: async () => (await call(`${b}/records`)).records,
    downloadFile: (id) => bytes(`${b}/files/${enc(id)}`),
    putRecord: readOnly,
    deleteRecord: readOnly,
    uploadFile: readOnly,
    deleteFile: readOnly,
  };
}

/** 서버 오류를 사람이 읽을 문구로. 기록 내용은 문구에 넣지 않는다. */
export function errorText(err, fallback = '서버에 연결하지 못했습니다.') {
  if (err instanceof LabApiError) {
    const d = err.detail;
    if (d && typeof d === 'object' && typeof d.message === 'string' && d.message) return d.message;
    if (err.status === 401) return '연구실 전용 본인 확인이 끝났습니다. 다시 확인해 주세요.';
    if (err.status === 403) return '이 기록을 다룰 권한이 없습니다.';
    if (err.status === 404) return '찾을 수 없습니다. 지워졌거나 보기 허용이 풀렸을 수 있습니다.';
    if (err.status === 413) return d === 'record_too_large' ? '기록 하나가 너무 큽니다(1MB 까지).' : '파일이 50MB 를 넘습니다.';
    if (err.status === 410) return '파일이 서버 폴더에 없습니다.';
    if (typeof d === 'string' && /[가-힣]/.test(d)) return d;
    return `서버 오류 ${err.status}`;
  }
  if (err instanceof TypeError) return fallback;      // fetch 가 응답 없이 실패(연결 끊김 등)
  return err?.message || fallback;
}
