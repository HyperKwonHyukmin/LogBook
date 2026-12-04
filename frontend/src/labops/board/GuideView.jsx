// 사용법. 원문은 같은 폴더의 ops-user-guide.md(이 파일 하나만 고치면 화면이 바뀐다).
// 마크다운은 LogBook 나의 메모와 같은 변환기(marked + DOMPurify)와 글 모양(.md-body)을 쓴다.
import { renderMarkdown } from '../../lib/markdown.js';
import guide from './ops-user-guide.md?raw';

export default function GuideView() {
  return (
    <div className="limit narrow">
      <article className="panel guide md-body" dangerouslySetInnerHTML={{ __html: renderMarkdown(guide) }} />
    </div>
  );
}
