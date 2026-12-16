import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { HttpResponseError } from '../data/contracts';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[] }));
vi.mock('react', async original => ({
  ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const i = h.cursor++;
    if (!(i in h.slots)) h.slots[i] = initial;
    return [h.slots[i], (value: unknown) => { h.slots[i] = value; }];
  },
  useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; },
  useEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useLayoutEffect: (effect: () => void | (() => void)) => h.effects.push(effect),
  useContext: () => ({ notice: null, blocked: () => false }),
  useId: () => 'test-id',
  useMemo: (factory: () => unknown) => factory(),
  useCallback: (fn: unknown) => fn,
}));

import { DeleteAgentDialog, deleteAgentError } from './DeleteAgentDialog';

const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
const render = (tree: () => ReactNode) => { h.cursor = 0; h.effects = []; return renderToStaticMarkup(<>{tree()}</>); };
async function open(client: { usages: () => Promise<unknown[]>; remove: () => Promise<void> }) {
  h.slots = [];
  const element = () => <DeleteAgentDialog client={client as never} agentId="a1" name="采购助手" onClose={vi.fn()} onDeleted={vi.fn()} />;
  render(element);
  for (const effect of h.effects) effect();
  await flush();
  return { page: () => render(element) };
}

describe('delete agent dialog', () => {
  it('lists where an agent is still used, offers no delete, and never calls it', async () => {
    const remove = vi.fn(async () => undefined);
    const { page } = await open({ usages: async () => [{ kind: 'release_channel', label: '发布渠道：web（TEST）' }, { kind: 'wechat_binding', label: '微信 ClawBot：1 个绑定正在使用' }], remove });
    const html = page();
    expect(html).toContain('该智能体仍在使用，不能删除');
    expect(html).toContain('请先在「发布与运行」中取消发布');
    expect(html).toContain('发布渠道：web（TEST）');
    expect(html).toContain('微信 ClawBot：1 个绑定正在使用');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>删除智能体/);
    expect(remove).not.toHaveBeenCalled();
  });
  it('asks for a clear confirmation, with the consequences, when nothing uses the agent', async () => {
    const { page } = await open({ usages: async () => [], remove: async () => undefined });
    const html = page();
    expect(html).toContain('删除智能体 · 采购助手');
    expect(html).toContain('已有的版本、对话记录、审计和计量会保留');
    expect(html).toContain('我已确认删除该智能体');
    expect(html).toMatch(/<button[^>]*disabled[^>]*>删除智能体/);
  });
  it('words the failures', () => {
    expect(deleteAgentError(new HttpResponseError(403, 'permission', 'x'))).toContain('无权');
    expect(deleteAgentError(new HttpResponseError(409, 'conflict', 'x'))).toContain('仍在使用');
    expect(deleteAgentError(new Error('boom'))).toContain('删除未完成');
  });
});
