// 발표본 파일 칸: 파일 고르기 + 끌어 놓기 + 캡처 그림 붙여 넣기(Ctrl+V).
// 창이 열린 동안은 화면 어디에 놓거나 붙여 넣어도 이 칸에 담긴다(useFileDrop, usePasteFile).
import { useEffect, useRef, useState } from 'react';
import { useFileDrop, usePasteFile } from '../useFileDrop.js';
import { fmtSize } from './format';

export default function FileDrop({ id, file, onFile, autoFocus = false }) {
  const input = useRef(null);
  const over = useFileDrop((files) => onFile(files[0]));
  usePasteFile(onFile);
  // 끌어 놓거나 붙여 넣은 파일도 고르기 칸에 이름이 보이게 칸의 파일을 바꾼다(되지 않는 브라우저면 아래 줄로만 보인다).
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    if (!file) { el.value = ''; return; }
    if (el.files?.[0] === file) return;
    try { const dt = new DataTransfer(); dt.items.add(file); el.files = dt.files; } catch { /* 그대로 둔다 */ }
  }, [file]);
  // 그림이면 작게 미리 보여 준다(붙여 넣은 캡처가 맞는지 확인하게).
  const [preview, setPreview] = useState('');
  useEffect(() => {
    if (!file || !/^image\//.test(file.type || '') || typeof URL.createObjectURL !== 'function') { setPreview(''); return undefined; }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <div className={'filedrop' + (over ? ' over' : '')}>
      <input ref={input} id={id} type="file" autoFocus={autoFocus} onChange={(e) => onFile(e.target.files?.[0] || null)} />
      {preview && <img className="fdpreview" src={preview} alt={'고른 그림 ' + file.name} />}
      <p className="hint">{over ? '놓으면 이 파일을 고릅니다.' : file ? '고른 파일: ' + file.name + ' (' + fmtSize(file.size) + ')' : '파일을 끌어 이 창에 놓거나, 캡처한 그림을 Ctrl+V 로 붙여 넣어도 됩니다.'}</p>
    </div>
  );
}
