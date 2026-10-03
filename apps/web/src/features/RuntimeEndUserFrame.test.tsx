import { expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { RuntimeEndUserFrame } from './RuntimeEndUserFrame';

it('renders current platform identity and real history without preview actor or mock submission labels', () => {
  const id = 'a1100000-0000-4000-8000-000000000001';
  const html = renderToStaticMarkup(<RuntimeEndUserFrame title="业务服务" subjectId={id}
    recent={[{ id, agentId: id, title: '保存的实际会话' }]}><p>当前业务事实</p></RuntimeEndUserFrame>);
  expect(html).toContain(id);
  expect(html).toContain('保存的实际会话');
  expect(html).toContain('当前业务事实');
  expect(html).not.toMatch(/张三|研发部|未登录|交互预览|无真实提交/);
});
