// 운영 기록을 메모리에 들고 있고, 바꿀 때마다 서버에 평문 JSON(data)으로 올린다(76, 브라우저 암호화는 없앴다).
// 이 화면이 사라지면 들고 있던 값도 함께 버린다.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { groupRecords } from './opsFilters.js';
import { boardApi, LabApiError, ReadOnlyError } from '../api.js';
import { nowKst } from './format';
import { newId } from './uuid.js';

export { newId };
export const MAX_FILE_BYTES = 50 * 1024 * 1024;

// 화면에 바로 보이는 그림(캡처). SVG 는 넣지 않는다(그림 안에 스크립트를 담을 수 있어서).
const IMAGE_TYPES = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp', bmp: 'image/bmp' };
export function imageType(name) {
  const ext = (name || '').split('.').pop().toLowerCase();
  return (name || '').includes('.') ? IMAGE_TYPES[ext] || '' : '';
}
/** 화면에서 미리 볼 수 있는 형식: 그림과 PDF. 나머지는 받기만 한다. */
export function previewType(name) {
  return imageType(name) || (/\.pdf$/i.test(name || '') ? 'application/pdf' : '');
}

export class ConflictError extends Error {
  constructor(message) { super(message); this.name = 'ConflictError'; }
}

class ClosedError extends Error {
  constructor() { super('화면을 닫아서 멈췄습니다.'); this.name = 'ClosedError'; }
}

const isConflict = (err) => err instanceof LabApiError && err.status === 409 && err.detail?.code === 'conflict';
const isRecord = (data) => data && typeof data === 'object' && !Array.isArray(data);

/** source = 기록을 읽고 쓰는 길(기본 = 내 기록). 보기 전용이면 api.sharedSource(주인 사번). */
export function useOpsData(source = null) {
  const src = source || boardApi;
  const store = useRef(new Map());          // id → { value, rev }
  const queues = useRef(new Map());         // id → 앞선 저장(같은 기록은 차례로 올려 내 저장끼리 부딪히지 않게)
  const [version, setVersion] = useState(0);
  const [broken, setBroken] = useState(0);
  const bump = () => setVersion((v) => v + 1);
  // 이 화면이 사라지면 진행 중이던 조회, 저장, 받기를 그 자리에서 멈춘다.
  const alive = useRef(true);
  const urls = useRef(new Set());
  useEffect(() => {
    alive.current = true;
    const made = urls.current;
    return () => {
      alive.current = false;
      store.current = new Map();
      for (const url of made) URL.revokeObjectURL(url);
      made.clear();
    };
  }, []);
  const live = () => { if (!alive.current) throw new ClosedError(); };

  const load = useCallback(async () => {
    const rows = await src.listRecords();
    live();
    const next = new Map();
    let bad = 0;
    for (const row of rows || []) {
      if (!isRecord(row.data)) { bad += 1; continue; }       // 모양이 틀린 기록은 건너뛰고 수만 알린다
      next.set(row.id, { value: { ...row.data, id: row.id }, rev: row.rev });
    }
    store.current = next;
    setBroken(bad);
    bump();
  }, [src]); // eslint-disable-line react-hooks/exhaustive-deps

  const takeCurrent = useCallback((id, detail) => {
    if (detail?.current && isRecord(detail.current.data)) {
      store.current.set(id, { value: { ...detail.current.data, id }, rev: detail.current.rev });
    } else if (detail?.deleted || detail?.current === null) {
      store.current.delete(id);
    }
    bump();
  }, []);

  const enqueue = (id, job) => {
    const prev = queues.current.get(id) || Promise.resolve();
    const run = prev.catch(() => {}).then(job);
    queues.current.set(id, run);
    return run;
  };

  /**
   * 기록 하나 저장(새로 만들기 포함). 돌려주는 값 = 저장한 값. 409 면 지금 값으로 바꾸고 ConflictError.
   * baseRev = 이 값을 만들 때 본 rev. 그사이 (내 다른 저장으로라도) 바뀌었으면 보내지 않고 ConflictError(고치기 창, 되돌리기가 쓴다).
   */
  const save = useCallback((value, { baseRev } = {}) => {
    const id = value.id || newId();
    return enqueue(id, async () => {
      live();
      if (src.readOnly) throw new ReadOnlyError();
      const prev = store.current.get(id);
      if (baseRev !== undefined && (prev?.rev || 0) !== baseRev) {
        throw new ConflictError('그사이 이 기록이 바뀌었습니다. 지금 값을 확인한 뒤 다시 하세요.');
      }
      const stamp = nowKst();
      const next = { ...value, id, created_at: value.created_at || prev?.value.created_at || stamp, updated_at: stamp };
      try {
        const res = await src.putRecord(id, next, prev?.rev || 0);
        if (!alive.current) return next;
        store.current.set(id, { value: next, rev: res.rev });
        bump();
        return next;
      } catch (err) {
        if (isConflict(err)) {
          takeCurrent(id, err.detail);
          throw new ConflictError(err.detail.message || '다른 곳에서 먼저 고쳤습니다. 지금 값을 확인한 뒤 다시 하세요.');
        }
        throw err;
      }
    });
  }, [takeCurrent, src]); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = useCallback((id) => enqueue(id, async () => {
    live();
    if (src.readOnly) throw new ReadOnlyError();
    const prev = store.current.get(id);
    if (!prev) return;
    try {
      await src.deleteRecord(id, prev.rev);
    } catch (err) {
      if (isConflict(err)) {
        takeCurrent(id, err.detail);
        throw new ConflictError(err.detail.message || '다른 곳에서 먼저 고쳤습니다. 지금 값을 확인한 뒤 다시 하세요.');
      }
      throw err;
    }
    store.current.delete(id);
    bump();
  }), [takeCurrent, src]); // eslint-disable-line react-hooks/exhaustive-deps

  /** 발표본 올리기: 파일 바이트를 그대로 올리고, 이름과 크기와 서버가 계산한 지문은 기록(material)에 둔다. */
  const uploadMaterial = useCallback(async (file, meta) => {
    if (src.readOnly) throw new ReadOnlyError();
    if (file.size > MAX_FILE_BYTES) throw new Error('파일이 ' + MAX_FILE_BYTES / 1024 / 1024 + 'MB 를 넘습니다.');
    live();
    const fileId = newId();
    const res = await src.uploadFile(fileId, file);
    live();
    try {
      return await save({ kind: 'material', ...meta, file_id: fileId, file_name: file.name, size: res?.size ?? file.size, sha256: res?.sha256 || null });
    } catch (err) {
      // 서버가 저장을 거절한 것이 확실할 때만 주인 없는 파일을 지운다. 응답만 끊긴 경우(저장은 됐을 수 있음)에 지우면
      // 기록은 남고 첨부만 사라진다(Codex 검토 2026-12-04).
      const rejected = err instanceof ConflictError || (err instanceof LabApiError && err.status >= 400 && err.status < 500);
      if (rejected) src.deleteFile(fileId).catch(() => {});
      throw err;
    }
  }, [save, src]); // eslint-disable-line react-hooks/exhaustive-deps

  /** 그림 첨부를 화면에 보이기: 받은 바이트로 주소를 만들어 두고(같은 파일은 한 번만 받음) 화면이 사라질 때 버린다. */
  const shown = useRef(new Map());          // file_id → Promise<주소>
  const materialUrl = useCallback((material) => {
    const key = material.file_id;
    if (!shown.current.has(key)) {
      const job = src.downloadFile(key).then((data) => {
        live();
        const url = URL.createObjectURL(new Blob([data], { type: previewType(material.file_name) || 'application/octet-stream' }));
        urls.current.add(url);
        return url;
      });
      job.catch(() => shown.current.delete(key));   // 실패하면 다음에 다시 받는다
      shown.current.set(key, job);
    }
    return shown.current.get(key);
  }, [src]); // eslint-disable-line react-hooks/exhaustive-deps

  /** 발표본 받기: 서버에서 받은 바이트를 그대로 내려받게 한다. */
  const openMaterial = useCallback(async (material) => {
    const data = await src.downloadFile(material.file_id);
    live();
    const url = URL.createObjectURL(new Blob([data]));
    urls.current.add(url);
    const a = document.createElement('a');
    a.href = url;
    a.download = material.file_name || 'file';
    document.body.appendChild(a);
    a.click();
    a.remove();
    // 내려받기가 시작되면 주소는 곧 버린다(화면이 사라지면 그 전에라도 버린다).
    setTimeout(() => { URL.revokeObjectURL(url); urls.current.delete(url); }, 3000);
  }, [src]); // eslint-disable-line react-hooks/exhaustive-deps

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const db = useMemo(() => groupRecords([...store.current.values()].map((r) => r.value)), [version]);

  /** 지금 값(되돌리기처럼 나중에 부르는 곳에서 쓴다). */
  const get = useCallback((id) => store.current.get(id)?.value || null, []);
  const rev = useCallback((id) => (id ? store.current.get(id)?.rev || 0 : 0), []);

  return { db, broken, get, rev, load, save, remove, uploadMaterial, openMaterial, materialUrl };
}
