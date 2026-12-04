// 발표자료 보기 창: 누르면 바로 받지 않고 이 창에서 내용을 본다(PDF, 그림). [다운로드]를 눌러야 내려받는다.
// 미리 볼 수 없는 형식(pptx, xlsx 등)은 안내와 [다운로드]만 보인다.
import { useEffect, useState } from 'react';
import { previewType } from './useOpsData.js';
import { fmtSize } from './format';

export default function FileViewer({ f, fileUrl, onDownload, onClose }) {
  const type = previewType(f.file_name);
  const [url, setUrl] = useState('');
  const [bad, setBad] = useState(false);
  useEffect(() => {
    if (!type) return undefined;
    let alive = true;
    fileUrl(f).then((u) => { if (alive) setUrl(u); }, () => { if (alive) setBad(true); });
    return () => { alive = false; };
  }, [f.file_id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
  let body;
  if (!type) body = <p className="fvnote">이 형식은 화면에서 미리 볼 수 없습니다. [다운로드]로 내려받아 여세요.</p>;
  else if (bad) body = <p className="fvnote">파일을 읽지 못했습니다. [다운로드]로 내려받아 보세요.</p>;
  else if (!url) body = <p className="fvnote">불러오는 중…</p>;
  else if (type === 'application/pdf') body = <iframe className="fvpdf" src={url} title={f.file_name} />;
  else body = <div className="agview-body"><img src={url} alt={f.file_name} /></div>;
  return (
    <div className="modalwrap" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={'modal fileview' + (type === 'application/pdf' ? ' pdf' : '')} role="dialog" aria-modal="true" aria-label={f.file_name}>
        <div className="dh"><h2>{f.file_name}{Number.isFinite(f.size) && <small className="fvsize">{fmtSize(f.size)}</small>}</h2>
          <span className="agview-tools">
            <button type="button" className="btn sm onnavy" onClick={onDownload}>다운로드</button>
            <button type="button" className="btn sm ghostnavy" onClick={onClose} autoFocus>닫기</button>
          </span></div>
        {body}
      </div>
    </div>
  );
}
