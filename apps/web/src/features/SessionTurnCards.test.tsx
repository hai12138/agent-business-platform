import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { ConversationRuntimeClient, type SessionTurnView } from '../data/conversation-runtime';
import { HttpResponseError } from '../data/contracts';
import { HttpRepository } from '../data/http';
import cardSource from './SessionTurnCards.tsx?raw';
import { executionLabels, followReceipt, RECEIPT_POLL_LIMIT_MS, RECEIPT_POLL_MS, OfferContextView, SessionTurnCards } from './SessionTurnCards';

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
  expect(html).toContain('以下字段按数据外发规则没有发给智能体：手机。');
  expect(html).not.toContain('已屏蔽');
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

describe('offer execution receipt polling', () => {
  const receipt = (state: string) => ({ invocationId: 'i', state }) as never;
  const run = async (answers: (() => unknown)[], active = () => true) => {
    const states: string[] = [], waits: number[] = [];
    const runtime = { receipt: vi.fn(async () => { const next = answers.shift(); if (!next) throw new HttpResponseError(404, 'not_found', 'x'); return next() as never; }) };
    await followReceipt(runtime, 'i', state => states.push(state), active, async ms => { waits.push(ms); });
    return { states, waits, runtime };
  };
  it('treats 404 and 409 as pending, polls every 2 s and stops at a final state', async () => {
    const { states, waits, runtime } = await run([() => { throw new HttpResponseError(404, 'not_found', 'x'); }, () => { throw new HttpResponseError(409, 'conflict', 'x'); }, () => receipt('dispatching'), () => receipt('succeeded')]);
    expect(states).toEqual(['pending', 'succeeded']);
    expect(waits).toEqual([2000, 2000, 2000, 2000]);
    expect(runtime.receipt).toHaveBeenCalledTimes(4);
  });
  it.each([['failed'], ['outcome_unknown']])('publishes %s as a final state', async state => {
    expect((await run([() => receipt(state)])).states).toEqual(['pending', state]);
  });
  it('gives up after 60 seconds without a result', async () => {
    const { states, runtime } = await run([]);
    expect(states).toEqual(['pending', 'timeout']);
    expect(runtime.receipt).toHaveBeenCalledTimes(RECEIPT_POLL_LIMIT_MS / RECEIPT_POLL_MS);
  });
  it('stops on an unreadable error and when the card is gone', async () => {
    expect((await run([() => { throw new HttpResponseError(500, 'network', 'x'); }])).states).toEqual(['pending', 'unreadable']);
    const gone = await run([() => receipt('succeeded')], () => false);
    expect(gone.states).toEqual(['pending']);
  });
  it('labels every state in Chinese', () => {
    expect(Object.values(executionLabels)).toEqual(['执行中', '已完成', '执行失败', '结果待核实', '执行中，暂未得到结果，请稍后刷新查看', '执行状态暂时无法读取，请稍后刷新查看']);
  });
});

it('shows the applicant and the application above what an offer submits, and says so when it cannot be read', () => {
  const html = renderToStaticMarkup(<OfferContextView failed={false} context={{ applicantName: '张三', fields: [
    { id: offer, label: '事项', value: '采购笔记本', fileName: null, isFile: false },
    { id: offer.replace(/.$/, '1'), label: '合同', value: offer, fileName: null, isFile: true },
    { id: offer.replace(/.$/, '2'), label: '报价单', value: offer, fileName: 'q.pdf', isFile: true },
    { id: offer.replace(/.$/, '3'), label: '加急', value: true, fileName: null, isFile: false },
  ] }} />);
  for (const text of ['申请人：张三', '申请内容', '采购笔记本', '已附加文件', 'q.pdf', '是', '本次提交']) expect(html).toContain(text);
  expect(html).not.toContain(offer);
  expect(renderToStaticMarkup(<OfferContextView failed context={undefined} />)).toContain('申请内容暂时无法读取，请到待办页查看。');
  expect(renderToStaticMarkup(<OfferContextView failed={false} context={{ applicantName: null, fields: [] }} />)).toBe('');
});

it('decodes the offer context strictly', async () => {
  const offerId = 'a1100000-0000-4000-8000-000000000041';
  const client = (body: unknown) => new ConversationRuntimeClient(new HttpRepository('/api', async input => {
    expect(String(input)).toBe('/api/v1/conversation-action-offers/' + offerId + '/context');
    return Response.json(body);
  }));
  await expect(client({ applicant_name: null, fields: [{ id: offerId, label: '事项', value: 1, is_file: false, file_name: null }] }).sessionOfferContext(offerId))
    .resolves.toEqual({ applicantName: null, fields: [{ id: offerId, label: '事项', value: 1, fileName: null, isFile: false }] });
  await expect(client({ applicant_name: 2, fields: [] }).sessionOfferContext(offerId)).rejects.toMatchObject({ code: 'validation' });
  await expect(client({ applicant_name: null, fields: [{ id: offerId, label: 1, value: 1 }] }).sessionOfferContext(offerId)).rejects.toMatchObject({ code: 'validation' });
});

it('shows why the task came back above the application on the confirmation card', async () => {
  const returned = { node_id: 'approve', node_name: '方案部审批', action: 'reject' as const, outcome: null, items: [{ handler_name: '王经理', comment: '利率太少', at: '2026-12-23T08:00:00Z' }] };
  const html = renderToStaticMarkup(<OfferContextView failed={false} context={{ returned, applicantName: '张三', fields: [{ id: offer, label: '事项', value: '采购', fileName: null, isFile: false }] }} />);
  expect(html.indexOf('退回原因：利率太少')).toBeGreaterThan(-1);
  expect(html.indexOf('退回原因：利率太少')).toBeLessThan(html.indexOf('申请内容'));
  expect(renderToStaticMarkup(<OfferContextView failed={false} context={{ returned, applicantName: null, fields: [] }} />)).toContain('已被退回：方案部审批');
  const offerId = 'a1100000-0000-4000-8000-000000000042';
  const client = new ConversationRuntimeClient(new HttpRepository('/api', async () => Response.json({ applicant_name: null, fields: [], returned })));
  await expect(client.sessionOfferContext(offerId)).resolves.toEqual({ applicantName: null, fields: [], returned });
});

it('tells the page when a confirmed action has been executed', () => {
  expect(cardSource).toContain("state => { setExecution(state); if (state === 'succeeded') executed.current?.(); }");
  expect(cardSource).toContain('onConfirmed={onConfirmed} onExecuted={onExecuted}');
});
