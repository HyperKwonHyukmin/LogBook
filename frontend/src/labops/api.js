// 80 — 연구실 운영 API. 본인 확인은 연구실 전용 쿠키(hitess_portal)라 Authorization 머리를 보내지 않는다.
export class LabApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : detail?.reason || `http_${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function call(path, options = {}) {
  const res = await fetch(`/api/lab-ops${path}`, { credentials: 'same-origin', ...options });
  let body = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (!res.ok) throw new LabApiError(res.status, body?.detail ?? null);
  return body;
}

export const labApi = {
  me: () => call('/me'),
  status: (plan) => call('/status' + (plan ? `?plan=${encodeURIComponent(plan)}` : '')),
  imports: () => call('/imports'),
  history: (taskId) => call(`/tasks/${encodeURIComponent(taskId)}/history`),
  upload: (file) => {
    const form = new FormData();
    form.append('file', file);
    return call('/imports', { method: 'POST', body: form });
  },
};
