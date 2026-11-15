import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ConversationRuntimeClient } from '../data/conversation-runtime';
import { AgentTestChat } from './AgentTestChat';

const configuration = 'a1100000-0000-4000-8000-000000000001';
const conversation = 'a1100000-0000-4000-8000-000000000002';

it('renders the multi-turn test chat with Chinese copy and no turns yet', () => {
  const html = renderToStaticMarkup(createElement(AgentTestChat, { configurationId: configuration, channel: 'web' }));
  expect(html).toContain('多轮对话测试');
  expect(html).toContain('开始对话');
  expect(html).toContain('待确认提议');
  expect(html).not.toContain('取消本轮');
});

it('opens a candidate-test conversation through the test endpoint and accepts only that mode', async () => {
  const request = vi.fn(async (path: string, _method?: string, body?: unknown): Promise<unknown> => {
    if (path === '/agent-test-conversations') return { id: conversation, mode: 'candidate_test', channel: 'web', title: (body as { title: string }).title, revision: 1 };
    return { id: conversation, mode: 'runtime', channel: 'web', title: 'x', revision: 1 };
  });
  const runtime = new ConversationRuntimeClient({ request });
  const opened = await runtime.openTest({ configurationId: configuration, channel: 'web', title: '多轮对话测试', idempotencyKey: 'test-chat-1' });
  expect(opened).toEqual({ id: conversation, channel: 'web', title: '多轮对话测试', revision: 1 });
  expect(request).toHaveBeenCalledWith('/agent-test-conversations', 'POST', { configuration_id: configuration, channel: 'web', title: '多轮对话测试', idempotency_key: 'test-chat-1' });
  await expect(runtime.getTest(conversation)).rejects.toThrow();
});
