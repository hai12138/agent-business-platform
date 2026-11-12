import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ConversationRuntimeClient, type SessionTurnView } from '../data/conversation-runtime';
import { SessionTurnCards } from './SessionTurnCards';

const conversation = 'a1100000-0000-4000-8000-000000000001';
const turn = 'a1100000-0000-4000-8000-000000000002';
const offer = 'a1100000-0000-4000-8000-000000000003';

function render(view: SessionTurnView, canCancel = true, runtime = new ConversationRuntimeClient({ request: async () => ({}) })) {
  return renderToStaticMarkup(createElement(SessionTurnCards, { view, runtime, busy: false, canCancel, onCancel: () => undefined, onConfirmed: () => undefined }));
}

it('renders agent text, a query card with withheld fields and a pending action card in order', () => {
  const html = render({ isSession: true, runStatus: 'completed', items: [
    { kind: 'text', text: '请问要认领哪一步？' },
    { kind: 'tool', toolName: 'query_1', capabilityName: '查询我的待办', toolKind: 'Query', status: 'ok', result: { fields: [{ id: 'f1', label: '姓名', value: '张三' }, { id: 'f2', label: '手机', value: '已屏蔽' }], withheld: ['手机'] } },
    { kind: 'tool', toolName: 'offer_2', capabilityName: '认领初试', toolKind: 'Action', status: 'ok', result: undefined, offerId: offer, offerState: 'pending_confirmation' },
  ] });
  expect(html.indexOf('请问要认领哪一步？')).toBeLessThan(html.indexOf('查询结果'));
  expect(html.indexOf('查询结果')).toBeLessThan(html.indexOf('待确认的操作'));
  expect(html).toContain('查询结果：查询我的待办');
  expect(html).toContain('待确认的操作：认领初试');
  expect(html).not.toContain('query_1');
  expect(html).not.toContain('offer_2');
  expect(html).toContain('张三');
  expect(html).toContain('已屏蔽字段：手机');
  expect(html).toContain('需你在此确认后才会执行');
  expect(html).toContain('确认办理');
  expect(html).not.toContain('取消本轮');
});

it('shows 取消本轮 only while the run is active and labels failed and cancelled turns', () => {
  expect(render({ isSession: true, runStatus: 'running', items: [] })).toContain('取消本轮');
  expect(render({ isSession: true, runStatus: 'running', items: [] }, false)).not.toContain('取消本轮');
  expect(render({ isSession: true, runStatus: 'cancelled', items: [] })).toContain('本轮已取消');
  expect(render({ isSession: true, runStatus: 'failed', items: [] })).toContain('不会自动重试模型调用');
});

it('turns finite error codes into Chinese copy and never claims success for a missing offer', () => {
  const html = render({ isSession: true, runStatus: 'completed', items: [
    { kind: 'tool', toolName: 'offer_1', capabilityName: '认领初试', toolKind: 'Action', status: 'error', result: undefined, errorCode: 'action_task_revision_conflict' },
    { kind: 'tool', toolName: 'query_1', capabilityName: '查询我的待办', toolKind: 'Query', status: 'error', result: undefined, errorCode: 'session_result_egress_unconfigured' },
  ] });
  expect(html).toContain('任务已被更新，未生成提议');
  expect(html).toContain('查询结果暂不允许发送给模型');
  expect(html).not.toContain('确认办理');
});

it('decodes the session read model, the stored offer and cancels with the turn revision', async () => {
  const request = vi.fn(async (path: string): Promise<unknown> => {
    if (path.endsWith('/session')) return { is_session: true, run_status: 'running', items: [
      { kind: 'text', text: '好的' },
      { kind: 'tool', tool_name: 'offer_1', capability_name: '认领初试', tool_kind: 'Action', status: 'ok', result: null, error_code: null, offer_id: offer, offer_state: 'pending_confirmation' },
    ] };
    if (path.includes('/conversation-action-offers/')) return { id: offer, integrity_hash: 'a'.repeat(64), conversation_revision: 4, request: { fields: { x: 'y' }, comment: '备注' } };
    return {};
  });
  const runtime = new ConversationRuntimeClient({ request });
  const view = await runtime.sessionView(conversation, turn);
  expect(view.isSession && view.items.map(item => item.kind)).toEqual(['text', 'tool']);
  expect(view.items[1]).toMatchObject({ offerId: offer, offerState: 'pending_confirmation', capabilityName: '认领初试' });
  expect(await runtime.sessionOffer(offer)).toMatchObject({ conversationRevision: 4, comment: '备注' });
  await runtime.cancelTurn(conversation, turn, 2);
  expect(request).toHaveBeenLastCalledWith('/conversations/' + conversation + '/turns/' + turn + '/cancel', 'POST', { expected_revision: 2 });
  request.mockResolvedValueOnce({ is_session: false, items: [] });
  expect((await runtime.sessionView(conversation, turn)).isSession).toBe(false);
});
