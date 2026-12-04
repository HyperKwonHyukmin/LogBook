import { afterEach, describe, expect, it, vi } from 'vitest';
import { boardApi, errorText, LabApiError, ReadOnlyError, setUnauthorizedHandler, sharedSource } from '../api.js';
import { newId } from './uuid.js';

function reply(status, body, raw) {
  return Promise.resolve({
    ok: status < 400, status,
    json: () => (body === undefined ? Promise.reject(new Error('no json')) : Promise.resolve(body)),
    arrayBuffer: () => Promise.resolve(raw || new ArrayBuffer(0)),
  });
}

afterEach(() => setUnauthorizedHandler(null));

describe('운영 기록 API(연구실 전용 쿠키)', () => {
  it('기록 저장은 PUT JSON { data, rev } 를 같은 출처 쿠키로 보낸다', async () => {
    const fetch = vi.fn(() => reply(200, { id: 'a', rev: 1, updated_at: 't' }));
    vi.stubGlobal('fetch', fetch);
    const r = await boardApi.putRecord('a', { kind: 'person', name: '김' }, 0);
    expect(r.rev).toBe(1);
    const [url, opt] = fetch.mock.calls[0];
    expect(url).toBe('/api/lab-ops/board/records/a');
    expect(opt).toMatchObject({ method: 'PUT', credentials: 'same-origin' });
    expect(opt.headers['Content-Type']).toBe('application/json');
    expect(opt.headers.Authorization).toBeUndefined();
    expect(JSON.parse(opt.body)).toEqual({ data: { kind: 'person', name: '김' }, rev: 0 });
  });

  it('409 는 detail 객체(code, current)를 그대로 담은 LabApiError', async () => {
    const detail = { code: 'conflict', message: '먼저 고쳤습니다', current: { id: 'a', data: {}, rev: 3 }, deleted: false };
    const fetch = vi.fn(() => reply(409, { detail }));
    vi.stubGlobal('fetch', fetch);
    const err = await boardApi.deleteRecord('a', 2).catch((e) => e);
    expect(err).toBeInstanceOf(LabApiError);
    expect(err.status).toBe(409);
    expect(err.detail).toEqual(detail);
    expect(errorText(err)).toBe('먼저 고쳤습니다');
    expect(fetch.mock.calls[0][0]).toBe('/api/lab-ops/board/records/a?rev=2');
  });

  it('파일은 바이트를 octet-stream 으로 올리고, 받기는 Uint8Array', async () => {
    const fetch = vi.fn((url, opt) => (opt?.method === 'POST' ? reply(200, { id: 'f', size: 3, sha256: 'cd' }) : reply(200, undefined, new Uint8Array([7, 8]).buffer)));
    vi.stubGlobal('fetch', fetch);
    const blob = new Blob(['abc']);
    await boardApi.uploadFile('f', blob);
    expect(fetch.mock.calls[0][1]).toMatchObject({ method: 'POST', body: blob, headers: { 'Content-Type': 'application/octet-stream' } });
    expect(Array.from(await boardApi.downloadFile('f'))).toEqual([7, 8]);
  });

  it('보기 전용 길은 읽기만 서버로 가고 쓰기는 보내지 않고 막는다', async () => {
    const fetch = vi.fn(() => reply(200, { records: [{ id: 'a', data: {}, rev: 1 }] }));
    vi.stubGlobal('fetch', fetch);
    const src = sharedSource('A123456');
    expect(src.readOnly).toBe(true);
    expect((await src.listRecords()).length).toBe(1);
    expect(fetch.mock.calls[0][0]).toBe('/api/lab-ops/board/shared/A123456/records');
    for (const write of [() => src.putRecord('a', {}, 1), () => src.deleteRecord('a', 1), () => src.uploadFile('f', new Blob()), () => src.deleteFile('f')]) {
      await expect(write()).rejects.toBeInstanceOf(ReadOnlyError);
    }
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('401 이면 화면 틀에 알린다', async () => {
    vi.stubGlobal('fetch', vi.fn(() => reply(401, { detail: 'lab_login_required' })));
    const seen = vi.fn();
    setUnauthorizedHandler(seen);
    await boardApi.listRecords().catch(() => {});
    expect(seen).toHaveBeenCalledTimes(1);
  });

  it('번호는 crypto.randomUUID 없이(http) 소문자 UUID v4 로 만든다', () => {
    vi.stubGlobal('crypto', { getRandomValues: (b) => { for (let i = 0; i < b.length; i += 1) b[i] = 255; return b; } });
    const id = newId();
    expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(id).toBe('ffffffff-ffff-4fff-bfff-ffffffffffff');
  });
});
