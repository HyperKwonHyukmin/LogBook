// 내용 정리 창의 그림과 파일 칸: 캡처 그림 붙여 넣기(Ctrl+V), 끌어 놓기, 고르기로 여러 개를 담는다.
// 담은 파일은 저장할 때 이 내용 정리에 붙는다(OpsWorkspace onSave, 발표본 기록에 agenda_id).
import { useEffect, useState } from 'react';
import { useFileDrop, usePasteFile } from '../useFileDrop.js';
import { imageType } from './useOpsData.js';
import { fmtSize } from './format';

function Pending({ file, onRemove }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!imageType(file.name) || typeof URL.createObjectURL !== 'function') return undefined;
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return (
    <li>
      {url ? <img src={url} alt={file.name} /> : <span className="fdicon" aria-hidden="true">파일</span>}
      <span className="n">{file.name}<span className="m"> {fmtSize(file.size)}</span></span>
      <button type="button" className="link" onClick={onRemove} aria-label={file.name + ' 빼기'}>빼기</button>
    </li>
  );
}

export default function FilesDrop({ id, files, onChange, existing = 0 }) {
  const add = (list) => onChange([...(files || []), ...list]);
  const over = useFileDrop(add);
  usePasteFile((f) => add([f]));
  return (
    <div className={'filedrop' + (over ? ' over' : '')}>
      <input id={id} type="file" multiple onChange={(e) => { add(Array.from(e.target.files || [])); e.target.value = ''; }} />
      {files?.length > 0 && <ul className="fdlist">{files.map((f, i) => (
        <Pending key={i + f.name} file={f} onRemove={() => onChange(files.filter((_, k) => k !== i))} />))}</ul>}
      <p className="hint">{over ? '놓으면 이 내용에 붙입니다.' : '캡처한 그림을 Ctrl+V 로 붙여 넣거나 파일을 끌어 놓으세요. 저장하면 이 내용에 붙습니다.'}
        {existing > 0 && ' 이미 붙은 ' + existing + '개는 회의 화면에서 보고 뺍니다.'}</p>
    </div>
  );
}
