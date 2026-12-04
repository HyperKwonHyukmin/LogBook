// 파일 끌어 놓기(80): 화면 어디에 놓아도 받는다. 브라우저가 놓은 파일을 열어 화면을 떠나 버리는 일도 막는다.
// over 는 파일을 끌고 화면 위에 있는 동안 true(dragover 가 200ms 끊기면 false, dragleave 는 자식마다 튀어서 쓰지 않는다).
import { useEffect, useRef, useState } from 'react';

const hasFiles = (e) => Array.from(e.dataTransfer?.types || []).includes('Files');

export function useFileDrop(onFiles, enabled = true) {
  const [over, setOver] = useState(false);
  const cb = useRef(onFiles);
  cb.current = onFiles;
  useEffect(() => {
    if (!enabled) { setOver(false); return undefined; }
    let timer = 0;
    const onOver = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      setOver(true);
      clearTimeout(timer);
      timer = setTimeout(() => setOver(false), 200);
    };
    const onDrop = (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      clearTimeout(timer);
      setOver(false);
      const files = Array.from(e.dataTransfer?.files || []);
      if (files.length) cb.current(files);
    };
    document.addEventListener('dragover', onOver);
    document.addEventListener('drop', onDrop);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('dragover', onOver);
      document.removeEventListener('drop', onDrop);
    };
  }, [enabled]);
  return over;
}

const pad = (n) => String(n).padStart(2, '0');

/** 붙여 넣은 것 중 첫 파일. 화면 캡처는 브라우저가 이름을 'image.png' 로 주므로 '캡처-날짜-시각' 이름을 붙인다. */
export function pastedFile(e, now = new Date()) {
  const item = Array.from(e.clipboardData?.items || []).find((i) => i.kind === 'file');
  const f = item?.getAsFile?.();
  if (!f) return null;
  if (f.name && !/^image\.\w+$/i.test(f.name)) return f;          // 탐색기에서 복사한 파일은 이름 그대로
  const ext = ((f.type || '').split('/')[1] || 'png').replace('jpeg', 'jpg');
  const stamp = now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate()) + '-' + pad(now.getHours()) + pad(now.getMinutes()) + pad(now.getSeconds());
  return new File([f], '캡처-' + stamp + '.' + ext, { type: f.type || 'image/png' });
}

/** Ctrl+V 로 붙여 넣은 그림(파일)을 받는다. 글자만 붙여 넣을 때는 건드리지 않는다. */
export function usePasteFile(onFile, enabled = true) {
  const cb = useRef(onFile);
  cb.current = onFile;
  useEffect(() => {
    if (!enabled) return undefined;
    const onPaste = (e) => {
      const f = pastedFile(e);
      if (!f) return;
      e.preventDefault();
      cb.current(f);
    };
    document.addEventListener('paste', onPaste);
    return () => document.removeEventListener('paste', onPaste);
  }, [enabled]);
}
