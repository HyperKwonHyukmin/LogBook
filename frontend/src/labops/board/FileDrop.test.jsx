import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import FileDrop from './FileDrop.jsx';

function Box({ onFile }) {
  const [file, setFile] = useState(null);
  return <FileDrop id="f" file={file} onFile={(f) => { setFile(f); onFile(f); }} />;
}

describe('FileDrop', () => {
  it('창 어디에 끌어 놓아도 그 파일을 고르고 이름을 보인다', async () => {
    const onFile = vi.fn();
    render(<Box onFile={onFile} />);
    expect(screen.getByText('파일을 끌어 이 창에 놓거나, 캡처한 그림을 Ctrl+V 로 붙여 넣어도 됩니다.')).toBeInTheDocument();
    const file = new File(['abc'], '발표.pptx');
    fireEvent.dragOver(document.body, { dataTransfer: { types: ['Files'], files: [file] } });
    expect(screen.getByText('놓으면 이 파일을 고릅니다.')).toBeInTheDocument();
    fireEvent.drop(document.body, { dataTransfer: { types: ['Files'], files: [file] } });
    expect(onFile).toHaveBeenCalledWith(file);
    expect(await screen.findByText('고른 파일: 발표.pptx (3 B)')).toBeInTheDocument();
  });

  it('캡처 그림을 Ctrl+V 로 붙여 넣으면 캡처 이름을 붙여 고른다', async () => {
    const onFile = vi.fn();
    render(<Box onFile={onFile} />);
    const shot = new File(['png'], 'image.png', { type: 'image/png' });
    fireEvent.paste(document.body, { clipboardData: { items: [{ kind: 'file', getAsFile: () => shot }] } });
    const got = onFile.mock.calls[0][0];
    expect(got.name).toMatch(/^캡처-\d{8}-\d{6}\.png$/);
    expect(got.type).toBe('image/png');
    expect(await screen.findByText(/^고른 파일: 캡처-/)).toBeInTheDocument();
  });

  it('글자만 붙여 넣으면 건드리지 않고, 복사한 파일은 이름을 그대로 둔다', () => {
    const onFile = vi.fn();
    render(<Box onFile={onFile} />);
    fireEvent.paste(document.body, { clipboardData: { items: [{ kind: 'string', getAsFile: () => null }] } });
    expect(onFile).not.toHaveBeenCalled();
    const doc = new File(['x'], '보고.pdf', { type: 'application/pdf' });
    fireEvent.paste(document.body, { clipboardData: { items: [{ kind: 'file', getAsFile: () => doc }] } });
    expect(onFile).toHaveBeenCalledWith(doc);
  });

  it('글자나 화면 안 요소를 끄는 것은 받지 않는다', () => {
    const onFile = vi.fn();
    render(<Box onFile={onFile} />);
    fireEvent.drop(document.body, { dataTransfer: { types: ['text/plain'], files: [] } });
    expect(onFile).not.toHaveBeenCalled();
  });
});
