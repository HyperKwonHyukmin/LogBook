import { describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { ConflictError, useOpsData } from './useOpsData.js';
import { LabApiError, ReadOnlyError } from '../api.js';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function fakeSource(over = {}) {
  return {
    listRecords: vi.fn(async () => []),
    putRecord: vi.fn(async (id, data, rev) => ({ id, rev: rev + 1, updated_at: 'x' })),
    deleteRecord: vi.fn(async (id) => ({ id, deleted: true })),
    uploadFile: vi.fn(async (id, blob) => ({ id, size: blob.size, sha256: 'ab'.repeat(32) })),
    downloadFile: vi.fn(async () => new Uint8Array([1, 2])),
    deleteFile: vi.fn(async (id) => ({ id, deleted: true })),
    ...over,
  };
}

async function setup(src) {
  const hook = renderHook(() => useOpsData(src));
  await act(() => hook.result.current.load());
  return hook;
}

describe('useOpsData(평문 기록)', () => {
  it('받은 data 를 그대로 쓰고, 모양이 틀린 기록은 수만 센다', async () => {
    const src = fakeSource({ listRecords: vi.fn(async () => [
      { id: 'p1', data: { kind: 'person', name: '김' }, rev: 3 },
      { id: 'p2', data: 'not-an-object', rev: 1 },
    ]) });
    const { result } = await setup(src);
    expect(result.current.get('p1')).toEqual({ kind: 'person', name: '김', id: 'p1' });
    expect(result.current.rev('p1')).toBe(3);
    expect(result.current.broken).toBe(1);
    expect(result.current.db.people.map((p) => p.name)).toEqual(['김']);
  });

  it('새 기록은 소문자 UUID v4 번호와 rev 0 으로 data 를 그대로 올린다', async () => {
    const src = fakeSource();
    const { result } = await setup(src);
    let saved;
    await act(async () => { saved = await result.current.save({ kind: 'person', name: '이' }); });
    expect(saved.id).toMatch(UUID);
    const [id, data, rev] = src.putRecord.mock.calls[0];
    expect(id).toBe(saved.id);
    expect(rev).toBe(0);
    expect(data).toMatchObject({ kind: 'person', name: '이', id: saved.id });
    expect(data.created_at).toBeTruthy();
    expect(result.current.rev(saved.id)).toBe(1);
  });

  it('같은 기록의 저장은 차례로 올라가고 앞 저장의 rev 위에 올린다', async () => {
    const src = fakeSource({ listRecords: vi.fn(async () => [{ id: 'a', data: { kind: 'person', name: '0' }, rev: 1 }]) });
    const { result } = await setup(src);
    await act(async () => {
      await Promise.all([result.current.save({ id: 'a', kind: 'person', name: '1' }), result.current.save({ id: 'a', kind: 'person', name: '2' })]);
    });
    expect(src.putRecord.mock.calls.map((c) => c[2])).toEqual([1, 2]);
    expect(result.current.get('a').name).toBe('2');
  });

  it('409 conflict 면 서버의 지금 값으로 바꾸고 ConflictError', async () => {
    const current = { id: 'a', data: { kind: 'person', name: '남이 고침' }, rev: 7, updated_at: 'y' };
    const src = fakeSource({
      listRecords: vi.fn(async () => [{ id: 'a', data: { kind: 'person', name: '처음' }, rev: 1 }]),
      putRecord: vi.fn(async () => { throw new LabApiError(409, { code: 'conflict', message: '먼저 고쳤습니다', current, deleted: false }); }),
    });
    const { result } = await setup(src);
    let err;
    await act(async () => { err = await result.current.save({ id: 'a', kind: 'person', name: '내 것' }).catch((e) => e); });
    expect(err).toBeInstanceOf(ConflictError);
    expect(err.message).toBe('먼저 고쳤습니다');
    expect(result.current.get('a').name).toBe('남이 고침');
    expect(result.current.rev('a')).toBe(7);
  });

  it('409 에서 지워졌다고 오면 기록을 뺀다(지우기도 같은 처리)', async () => {
    const gone = new LabApiError(409, { code: 'conflict', message: '지워짐', current: null, deleted: true });
    const src = fakeSource({
      listRecords: vi.fn(async () => [{ id: 'a', data: { kind: 'person', name: '처음' }, rev: 1 }]),
      deleteRecord: vi.fn(async () => { throw gone; }),
    });
    const { result } = await setup(src);
    let err;
    await act(async () => { err = await result.current.remove('a').catch((e) => e); });
    expect(err).toBeInstanceOf(ConflictError);
    expect(src.deleteRecord).toHaveBeenCalledWith('a', 1);
    expect(result.current.get('a')).toBeNull();
  });

  it('baseRev 가 지금 rev 와 다르면 보내지 않고 ConflictError(되돌리기, 고치기 창)', async () => {
    const src = fakeSource({ listRecords: vi.fn(async () => [{ id: 'a', data: { kind: 'person', name: '처음' }, rev: 4 }]) });
    const { result } = await setup(src);
    let err;
    await act(async () => { err = await result.current.save({ id: 'a', kind: 'person', name: 'x' }, { baseRev: 3 }).catch((e) => e); });
    expect(err).toBeInstanceOf(ConflictError);
    expect(src.putRecord).not.toHaveBeenCalled();
  });

  it('보기 전용 길이면 저장, 지우기, 올리기를 서버에 보내지 않고 막는다', async () => {
    const src = fakeSource({ readOnly: true, listRecords: vi.fn(async () => [{ id: 'a', data: { kind: 'person', name: '처음' }, rev: 1 }]) });
    const { result } = await setup(src);
    const file = new File(['abc'], 'a.pdf');
    let errs;
    await act(async () => {
      errs = await Promise.all([
        result.current.save({ id: 'a', kind: 'person', name: 'x' }).catch((e) => e),
        result.current.remove('a').catch((e) => e),
        result.current.uploadMaterial(file, { meeting_id: 'm' }).catch((e) => e),
      ]);
    });
    errs.forEach((e) => expect(e).toBeInstanceOf(ReadOnlyError));
    expect(src.putRecord).not.toHaveBeenCalled();
    expect(src.deleteRecord).not.toHaveBeenCalled();
    expect(src.uploadFile).not.toHaveBeenCalled();
  });

  it('발표본은 바이트를 그대로 올리고 서버가 준 지문을 material 기록에 넣는다', async () => {
    const src = fakeSource();
    const { result } = await setup(src);
    const file = new File(['hello'], '발표.pptx');
    let saved;
    await act(async () => { saved = await result.current.uploadMaterial(file, { meeting_id: 'm1', role: '제출본' }); });
    const [fileId, body] = src.uploadFile.mock.calls[0];
    expect(fileId).toMatch(UUID);
    expect(body).toBe(file);
    expect(saved).toMatchObject({ kind: 'material', meeting_id: 'm1', role: '제출본', file_id: fileId, file_name: '발표.pptx', size: 5, sha256: 'ab'.repeat(32) });
  });

  it('서버가 기록 저장을 거절하면(4xx) 올린 파일을 지운다', async () => {
    const src = fakeSource({ putRecord: vi.fn(async () => { throw new LabApiError(413, 'record_too_large'); }) });
    const { result } = await setup(src);
    await act(async () => { await result.current.uploadMaterial(new File(['x'], 'a.pdf'), {}).catch(() => {}); });
    expect(src.deleteFile).toHaveBeenCalledWith(src.uploadFile.mock.calls[0][0]);
  });

  it('응답이 끊기거나 서버 오류(5xx)면 저장됐을 수 있어 파일을 지우지 않는다', async () => {
    for (const fail of [new TypeError('Failed to fetch'), new LabApiError(502, null)]) {
      const src = fakeSource({ putRecord: vi.fn(async () => { throw fail; }) });
      const { result } = await setup(src);
      await act(async () => { await result.current.uploadMaterial(new File(['x'], 'a.pdf'), {}).catch(() => {}); });
      expect(src.deleteFile).not.toHaveBeenCalled();
    }
  });

  it('50MB 를 넘는 파일은 올리기 전에 막는다', async () => {
    const src = fakeSource();
    const { result } = await setup(src);
    const big = { size: 50 * 1024 * 1024 + 1, name: 'big.bin' };
    let err;
    await act(async () => { err = await result.current.uploadMaterial(big, {}).catch((e) => e); });
    expect(err.message).toMatch('50MB');
    expect(src.uploadFile).not.toHaveBeenCalled();
  });
});
