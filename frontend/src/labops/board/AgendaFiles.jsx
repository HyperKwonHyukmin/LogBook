// 내용 정리(옛 안건) 첨부: 내용 정리에 붙인 파일과 캡처 그림. 그림은 작게 보이고 누르면 크게 본다. 다른 파일은 받기.
// 파일은 발표본(material) 기록에 agenda_id 를 단 것이다(올리기 창의 '안건' 칸과 같은 길).
import { useEffect, useState } from 'react';
import { imageType } from './useOpsData.js';
import { fmtSize } from './format';

function Thumb({ ctx, f, onOpen }) {
  const [url, setUrl] = useState('');
  const [bad, setBad] = useState(false);
  useEffect(() => {
    let alive = true;
    ctx.fileUrl(f).then((u) => { if (alive) setUrl(u); }, () => { if (alive) setBad(true); });
    return () => { alive = false; };
  }, [f.file_id]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <button type="button" className="agthumb" onClick={() => url && onOpen({ f, url })} disabled={!url} aria-label={f.file_name + ' 크게 보기'}>
      {url ? <img src={url} alt={f.file_name} /> : <span className="m">{bad ? '그림을 읽지 못했습니다' : '불러오는 중…'}</span>}
    </button>
  );
}

function Viewer({ big, onClose, onDownload }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="modalwrap" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal agview" role="dialog" aria-modal="true" aria-label={big.f.file_name}>
        <div className="dh"><h2>{big.f.file_name}</h2>
          <span className="agview-tools">
            <button type="button" className="btn sm ghostnavy" onClick={onDownload}>받기</button>
            <button type="button" className="btn sm ghostnavy" onClick={onClose}>닫기</button>
          </span></div>
        <div className="agview-body"><img src={big.url} alt={big.f.file_name} /></div>
      </div>
    </div>
  );
}

export default function AgendaFiles({ ctx, files }) {
  const [big, setBig] = useState(null);
  if (!files.length) return null;
  const pics = files.filter((f) => imageType(f.file_name));
  const docs = files.filter((f) => !imageType(f.file_name));
  const remove = ctx.readOnly ? null : (f) => ctx.removeFile(f);
  return (
    <div className="agfiles" aria-label="내용 정리 첨부">
      {pics.length > 0 && <div className="agthumbs">{pics.map((f) => (
        <figure key={f.id}>
          <Thumb ctx={ctx} f={f} onOpen={setBig} />
          <figcaption><span className="n">{f.file_name}</span>
            {remove && <button type="button" className="link" onClick={() => remove(f)}>빼기</button>}</figcaption>
        </figure>))}</div>}
      {docs.map((f) => (
        <div className="file" key={f.id}>
          <div><div className="n">{f.file_name}</div><div className="m">{fmtSize(f.size)}{f.role === '제출본' ? ', 제출본' : ''}</div></div>
          <span className="agview-tools">
            <button type="button" className="btn sm" onClick={() => ctx.openFile(f)}>열기</button>
            {remove && <button type="button" className="btn sm" onClick={() => remove(f)}>빼기</button>}
          </span>
        </div>))}
      {big && <Viewer big={big} onClose={() => setBig(null)} onDownload={() => ctx.download(big.f)} />}
    </div>
  );
}
