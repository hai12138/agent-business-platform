import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EvaluationCaseConversation } from './EvaluationCaseConversation';
import type { CaseConversationItem, EvaluationResult } from '../data/routing-evaluation';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[], refs: [] as { current: unknown }[], refCursor: 0 }));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return {
    ...actual,
    useState: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = initial; return [h.slots[i], (v: unknown) => { h.slots[i] = typeof v === 'function' ? (v as (o: unknown) => unknown)(h.slots[i]) : v; }]; },
    useRef: (initial: unknown) => { const i = h.refCursor++; if (!h.refs[i]) h.refs[i] = { current: initial }; return h.refs[i]; },
    useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); },
    useCallback: (fn: unknown) => fn,
  };
});

type Props = Record<string, unknown>;
const elements = (node: ReactNode): ReactElement<Props>[] => Children.toArray(node).flatMap(child => isValidElement<Props>(child) ? [child, ...elements(child.props.children as ReactNode)] : []);
const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
const text = (node: ReactNode): string => Children.toArray(node).map(child => typeof child === 'string' || typeof child === 'number' ? String(child) : isValidElement<Props>(child) ? text(child.props.children as ReactNode) : '').join('');
const failed: EvaluationResult = { caseIndex: 2, verdict: 'failed', outcome: 'clarification_required', selectedPublicationIds: [], errorCode: null, presentedPublicationIds: [], category: 'clarification' };
const client = { conversation: vi.fn(), postMessage: vi.fn(), override: vi.fn() };
const props = (result: EvaluationResult, onChanged = vi.fn()) => ({ client: client as never, runId: 'r1', caseIndex: 2, utterance: '办理初试', result, onClose: vi.fn(), onChanged });
let current = props(failed);
const render = () => { h.cursor = 0; h.refCursor = 0; h.effects = []; return EvaluationCaseConversation(current); };
const mount = async () => { render(); for (const effect of h.effects) effect(); await flush(); return render(); };
const button = (tree: ReactNode, label: string) => elements(tree).find(item => item.props.onClick !== undefined && text(item.props.children as ReactNode) === label);
const input = (tree: ReactNode, label: string) => elements(tree).find(item => item.props['aria-label'] === label)!;
const turn = (over: Partial<CaseConversationItem>): CaseConversationItem => ({ turnId: 't1', kind: 'initial', userText: '办理初试', state: 'completed', responseText: '请补充', outcome: 'clarification_required', selectedNames: [], clarification: '哪一步？', ...over });

beforeEach(() => { h.slots = []; h.refs = []; client.conversation.mockReset(); client.postMessage.mockReset(); client.override.mockReset(); current = props(failed); });

describe('case conversation modal', () => {
  it('shows the user messages, replies, outcomes, selected names and the clarification in order', async () => {
    client.conversation.mockResolvedValue([turn({}), turn({ turnId: 't2', kind: 'follow_up', userText: '「初试」这一步我要批准', outcome: 'single_match', responseText: '已识别', clarification: null, selectedNames: ['办理「初试」·批准'] })]);
    const tree = await mount();
    const shown = text(tree);
    expect(shown).toContain('用户（首轮）：办理初试');
    expect(shown).toContain('要求补充信息');
    expect(shown).toContain('追问：哪一步？');
    expect(shown.indexOf('首轮')).toBeLessThan(shown.indexOf('补充）'));
    expect(shown).toContain('唯一匹配：办理「初试」·批准');
    expect(shown).toContain('每条消息调用一次模型');
    expect(client.conversation).toHaveBeenCalledWith('r1', 2, expect.objectContaining({ timeoutMs: 120000 }));
  });

  it('sends one message per click with a fresh key and reloads the conversation', async () => {
    client.conversation.mockResolvedValue([turn({})]);
    client.postMessage.mockResolvedValue('t3');
    let tree = await mount();
    expect(button(tree, '发送')!.props.disabled).toBe(true);
    (input(tree, '继续对话').props.onChange as (event: unknown) => void)({ target: { value: ' 继续 ' } });
    tree = render();
    await (button(tree, '发送')!.props.onClick as () => Promise<void>)();
    await flush();
    expect(client.postMessage).toHaveBeenCalledTimes(1);
    expect(client.postMessage.mock.calls[0].slice(0, 3)).toEqual(['r1', 2, ' 继续 ']);
    expect(String(client.postMessage.mock.calls[0][3])).toMatch(/^chat-/);
    expect(client.conversation).toHaveBeenCalledTimes(2);
  });

  it('shows progress and blocks sending while a chat turn is pending', async () => {
    client.conversation.mockResolvedValue([turn({}), turn({ turnId: 't9', kind: 'chat', state: 'pending', responseText: null, outcome: null, clarification: null })]);
    const tree = await mount();
    expect(text(tree)).toContain('智能体正在识别');
    expect(button(tree, '发送')!.props.disabled).toBe(true);
  });

  it('requires a reason for the manual pass, saves it once and refreshes the results', async () => {
    client.conversation.mockResolvedValue([turn({})]);
    client.override.mockResolvedValue(undefined);
    let tree = await mount();
    expect(button(tree, '人工判定通过')!.props.disabled).toBe(true);
    (input(tree, '人工判定理由').props.onChange as (event: unknown) => void)({ target: { value: '业务确认可用' } });
    tree = render();
    await (button(tree, '人工判定通过')!.props.onClick as () => Promise<void>)();
    await flush();
    expect(client.override).toHaveBeenCalledWith('r1', 2, 'pass', '业务确认可用', expect.stringMatching(/^chat-/));
    expect(current.onChanged).toHaveBeenCalledTimes(1);
  });

  it('offers a revoke for a manual pass and nothing for an automatic pass', async () => {
    client.conversation.mockResolvedValue([turn({})]);
    client.override.mockResolvedValue(undefined);
    current = props({ ...failed, verdictEffective: 'manual_passed', override: { id: 'o', caseIndex: 2, reason: '业务确认可用', createdAt: '2026-11-12', actorId: 'u' } });
    let tree = await mount();
    expect(button(tree, '人工判定通过')).toBeUndefined();
    expect(text(tree)).toContain('已人工判定通过：业务确认可用');
    await (button(tree, '撤销人工判定')!.props.onClick as () => Promise<void>)();
    await flush();
    expect(client.override).toHaveBeenCalledWith('r1', 2, 'revoke', '撤销人工判定', expect.any(String));
    h.slots = []; h.refs = [];
    current = props({ ...failed, verdict: 'passed', verdictEffective: 'passed' });
    tree = await mount();
    expect(button(tree, '人工判定通过')).toBeUndefined();
    expect(button(tree, '撤销人工判定')).toBeUndefined();
  });

  it('shows a backend refusal instead of changing the verdict', async () => {
    client.conversation.mockResolvedValue([turn({})]);
    client.override.mockRejectedValue(new Error('这条用例不能人工判定'));
    let tree = await mount();
    (input(tree, '人工判定理由').props.onChange as (event: unknown) => void)({ target: { value: '理由' } });
    tree = render();
    await (button(tree, '人工判定通过')!.props.onClick as () => Promise<void>)();
    await flush();
    expect(text(render())).toContain('这条用例不能人工判定');
    expect(current.onChanged).not.toHaveBeenCalled();
  });
});
