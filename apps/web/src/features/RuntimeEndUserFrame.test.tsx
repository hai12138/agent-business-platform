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

it.each([false, true])('shows the supplied current account with the complete stable ID in mobile=%s', mobile => {
  const id = 'a1100000-0000-4000-8000-000000000001';
  const html = renderToStaticMarkup(<RuntimeEndUserFrame title="业务服务" subjectId={id} subjectLabel="Synthetic login" mobile={mobile}><p>事实</p></RuntimeEndUserFrame>);
  expect(html).toContain('<strong title="' + id + '">Synthetic login</strong>');
  expect(html).toContain('平台用户 · ' + id.slice(0, 8));
  expect(html).toContain(mobile ? '/my-work?channel=h5' : '/my-work');
});
it('keeps an unavailable account distinct from identity verification and ignores names without a subject', () => {
  const id = 'a1100000-0000-4000-8000-000000000001';
  const unavailable = renderToStaticMarkup(<RuntimeEndUserFrame title="业务服务" subjectId={id}><p>事实</p></RuntimeEndUserFrame>);
  expect(unavailable).toContain('账号不可用 · ' + id.slice(0, 8)); expect(unavailable).toContain('title="' + id + '"');
  const pending = renderToStaticMarkup(<RuntimeEndUserFrame title="业务服务" subjectLabel="Stale login"><p>事实</p></RuntimeEndUserFrame>);
  expect(pending).toContain('身份核验中'); expect(pending).not.toContain('Stale login');
});
