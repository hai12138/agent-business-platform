import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { BusinessVersion } from '../data/business-modeling-contract';
import type { RuntimeField, TaskInteraction } from '../data/workflow-runtime-contract';
import { RuntimeFields } from './RuntimeInteraction';
import { BusinessActionTest, CandidateTest, VersionPublication } from './RealBusinessPublication';
import { BusinessActionRecoveryStore, BusinessTestPublicationClient, type BusinessActionInput, type BusinessActionReceipt, type BusinessTestCandidate } from '../data/business-test-publication';
import { accessToken } from '../data/access';
import type { AccountLabel } from '../data/account-labels';
import { PublicationPendingJournal } from '../data/business-publication-pending';
import { DataError, HttpResponseError } from '../data/contracts';
import { runtimeClient } from '../data/runtime-client';
import { Alert, Button, Checkbox, Input, Select, Textarea } from '../ui/components';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => (() => void))[], labels: vi.fn<(ids: readonly string[], enabled?: boolean) => ReadonlyMap<string, AccountLabel>>() }));
vi.mock('../ui/router', async original => ({ ...await original<typeof import('../ui/router')>(), navigate: vi.fn() }));
vi.mock('../ui/use-account-labels', () => ({ useAccountLabels: h.labels }));
vi.mock('react', async original => ({ ...await original<typeof import('react')>(), useState: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = typeof initial === 'function' ? initial() : initial; return [h.slots[i], (value: unknown) => { h.slots[i] = value; }]; }, useRef: (initial: unknown) => { const i = h.cursor++; if (!(i in h.slots)) h.slots[i] = { current: initial }; return h.slots[i]; }, useEffect: (effect: () => () => void) => { h.effects.push(effect); }, useCallback: (callback: unknown) => callback }));
vi.mock('./RuntimeInteraction', async original => ({ ...await original<typeof import('./RuntimeInteraction')>(), useRuntimeRead: () => ({ data: [], loading: false, reload: vi.fn() }) }));
const id = (n: number) => 'a5200000-0000-4000-8000-' + String(n).padStart(12, '0');
const owner = id(3), now = '2026-10-10T00:00:00Z';
function candidate(kind: 'Query' | 'Action' = 'Action'): BusinessTestCandidate {
  return { id: id(7), mapping: { business_id: id(1), business_version_id: id(2), capability_id: id(4), operation: kind === 'Query' ? 'instances' : 'start', node_id: null, task_action: null }, declaration: { id: id(4), name: 'TEST capability', version: '1', kind, input_fields: [], output_fields: [], semantics: 'Test', side_effects: '', intent: 'async', capability_requirement_ids: [], authorization_requirement: { resource_type: 'business_capability', action: kind === 'Query' ? 'query' : 'action', any_of_roles: [{ resource_id: id(5), version: '1' }], scope: 'all', resource_ids: [], ...(kind === 'Action' ? { workflow_operation: 'start' as const } : {}) } }, business_hash: 'a'.repeat(64), digest: 'b'.repeat(64), created_by: owner, created_at: now };
}
function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] { return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child) ? [child, ...elements(child.props.children as ReactNode)] : []); }
function button(node: ReactNode, label: string) { const result = elements(node).find(e => e.type === Button && e.props.children === label); if (!result) throw new Error('missing ' + label); return result; }
function click(node: ReactNode, label: string) { return (button(node, label).props.onClick as () => void)(); }
function choose(node: ReactNode, value: string) { const element = elements(node).find(e => e.type === Select)!; (element.props.onChange as (event: unknown) => void)({ target: { value } }); }
function confirm(node: ReactNode) { const element = elements(node).find(e => e.type === Checkbox)!; (element.props.onChange as (event: unknown) => void)({ target: { checked: true } }); }
async function flush() { for (let i = 0; i < 15; i++) await Promise.resolve(); }
function memoryStore() { const map = new Map<string, string>(); return { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); }, removeItem: (key: string) => { map.delete(key); } }; }
let cleanups: (() => void)[] = [];
function mount() { cleanups = h.effects.map(effect => effect()); }
function resetHooks() { cleanups.forEach(fn => fn()); cleanups = []; h.slots = []; h.cursor = 0; h.effects = []; }
beforeEach(() => { resetHooks(); h.labels.mockReset().mockReturnValue(new Map()); accessToken.accept('synthetic-business-ui', 600); vi.stubGlobal('window', { sessionStorage: memoryStore(), localStorage: memoryStore() }); });
afterEach(() => { resetHooks(); vi.restoreAllMocks(); vi.unstubAllGlobals(); accessToken.clear(); });
function frozenVersion(current: BusinessTestCandidate): BusinessVersion {
  return { id: current.mapping.business_version_id, business_id: current.mapping.business_id, status: 'Frozen', revision: 2, integrity_hash: current.business_hash, actor_id: owner, trace_id: id(6), frozen_at: now, dependencies: [], readiness: { facts: [], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'authoritative' }, blueprint: { schema_version: '4', metadata: { name: 'Business', purpose: 'Synthetic recovery test' }, requirements: [], bindings: [], fields: [], ui_fields: [], rules: [], statuses: [], transitions: [], workflow: null, permission_policies: [], capabilities: [current.declaration], runtime_definition: { human_tasks: [{ node_id: 'review', assignment: { mode: 'designated', user_ids: [owner] }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [] }], status_mappings: [] }, configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] } } };
}
function actionFixture() {
  const current = candidate(), request = vi.fn(), client = new BusinessTestPublicationClient({ request }), evidence = vi.fn();
  const interaction = { deployment: { id: id(30), business_id: id(1), version_id: id(2), business_name: 'Business', environment: 'TEST' as const, ready: true }, fields: [], sources: ['admin_test' as const], confirmation: true as const };
  const read = vi.spyOn(runtimeClient, 'startInteraction').mockResolvedValue(interaction);
  const submit = vi.spyOn(client, 'submitAction').mockImplementation(async (_candidate, _owner, input) => ({ id: id(31), candidate_id: current.id, digest: current.digest, actor_id: owner, command_id: id(32), mode: 'candidate_test', input, request_hash: 'c'.repeat(64), trace_id: id(6), created_at: now }));
  const source: { version?: BusinessVersion } = { version: frozenVersion(current) };
  const view = () => { h.cursor = 0; h.effects = []; return BusinessActionTest({ candidate: current, ownerId: owner, client, onEvidence: evidence, version: source.version }); };
  return { current, client, request, evidence, interaction, read, submit, view, source };
}
async function ready(f: ReturnType<typeof actionFixture>) { const initial = f.view(); mount(); choose(initial, id(30)); click(f.view(), '读取目标与前置条件'); await flush(); confirm(f.view()); }
async function transferFixture() {
  const f = actionFixture(), targets = [id(40), id(41)];
  f.current.mapping = { ...f.current.mapping, operation: 'task_action', node_id: 'review', task_action: 'transfer' };
  f.current.declaration.authorization_requirement!.workflow_operation = 'transfer';
  f.source.version!.blueprint.runtime_definition!.human_tasks[0].actions[0].action = 'transfer';
  const interaction = { task: { id: id(30), revision: 4, node_id: 'review', pending_command_id: null }, summary: { business_id: id(1), version_id: id(2) }, fields: [], actions: [
    { action: 'transfer', enabled: true, requires_reason: false, eligible_target_ids: targets },
    { action: 'delegate', enabled: true, requires_reason: false, eligible_target_ids: [id(99)] },
  ] } as unknown as TaskInteraction;
  const readTask = vi.spyOn(runtimeClient, 'interaction').mockResolvedValue(interaction);
  const initial = f.view(); mount();
  expect(h.labels).toHaveBeenLastCalledWith([], false);
  (elements(initial).find(element => element.type === Input)!.props.onChange as (event: unknown) => void)({ target: { value: id(30) } });
  click(f.view(), '读取目标与前置条件'); await flush();
  return { ...f, targets, readTask, taskInteraction: interaction };
}
it.each(['available', 'unavailable'] as const)('labels only the original transfer targets with %s accounts and submits the stable ID', async status => {
  const label: AccountLabel = status === 'available' ? { platform_user_id: id(41), status, username: 'Synthetic handler' } : { platform_user_id: id(41), status, username: null };
  h.labels.mockReturnValue(new Map([[id(41), label]]));
  const f = await transferFixture(), tree = f.view(), original = structuredClone(f.taskInteraction);
  const options = elements(tree).filter(element => element.type === 'option' && element.props.value);
  expect(options.map(option => option.props.value)).toEqual(f.targets);
  const html = renderToStaticMarkup(tree);
  expect(renderToStaticMarkup(options[1])).toContain(status === 'available' ? 'Synthetic handler' : '账号不可用 · ' + id(41).slice(0, 8));
  expect(html).toContain(id(40)); expect(html).toContain(id(41)); expect(html).not.toContain(id(99));
  expect(h.labels).toHaveBeenLastCalledWith(f.targets, true);
  choose(tree, id(41)); confirm(f.view()); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  expect(f.submit.mock.calls[0]).toEqual([f.current, owner, { kind: 'task_action', task_id: id(30), action: 'transfer', expected_revision: 4, idempotency_key: expect.stringMatching(/^business-action-/), confirmed: true, fields: {}, comment: '', target_user_id: id(41) }]);
  expect(f.taskInteraction).toEqual(original); expect(f.readTask).toHaveBeenCalledExactlyOnceWith(id(30)); expect(f.request).not.toHaveBeenCalled();
});
it('does not make a disabled transfer executable when its target account is available', async () => {
  h.labels.mockReturnValue(new Map([[id(41), { platform_user_id: id(41), status: 'available', username: 'Readable account' }]]));
  const f = await transferFixture(); f.taskInteraction.actions[0].enabled = false;
  choose(f.view(), id(41)); confirm(f.view()); const tree = f.view();
  expect(button(tree, '确认提交操作测试').props.disabled).toBe(true); click(tree, '确认提交操作测试'); await flush();
  expect(f.submit).not.toHaveBeenCalled(); expect(f.taskInteraction.actions[0].eligible_target_ids).toEqual(f.targets);
});
it('restores the original transfer request without reading its target account or current task again', async () => {
  const f = await transferFixture(); f.submit.mockRejectedValueOnce(new Error('response lost'));
  choose(f.view(), id(41)); confirm(f.view()); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const original = structuredClone(f.submit.mock.calls[0][2]);
  h.labels.mockClear(); f.view(); expect(h.labels).toHaveBeenLastCalledWith([], false);
  resetHooks(); h.labels.mockClear(); const restored = f.view(); mount();
  const html = renderToStaticMarkup(restored); expect(html).toContain('原请求处理人 ' + id(41));
  expect(elements(restored).some(element => element.type === Select)).toBe(false);
  confirm(restored); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2)); await flush(); f.view();
  expect(f.submit.mock.calls[1][2]).toEqual(original); expect(f.readTask).toHaveBeenCalledExactlyOnceWith(id(30));
  expect(h.labels).toHaveBeenLastCalledWith([], false);
  expect(h.labels.mock.calls.every(([ids, enabled]) => ids.length === 0 && enabled === false)).toBe(true);
  expect(f.request).not.toHaveBeenCalled(); expect(f.evidence).not.toHaveBeenCalled();
});
it('requires current target projection and explicit confirmation before an Action request', async () => {
  const f = actionFixture(), initial = f.view(); mount();
  expect(button(initial, '读取目标与前置条件').props.disabled).toBe(true); expect(f.submit).not.toHaveBeenCalled();
  choose(initial, id(30)); click(f.view(), '读取目标与前置条件'); await flush();
  expect(button(f.view(), '确认提交操作测试').props.disabled).toBe(true); expect(f.submit).not.toHaveBeenCalled();
});
it('blocks target from another Business Version without rendering executable inputs', async () => {
  const f = actionFixture(); f.read.mockResolvedValueOnce({ ...f.interaction, deployment: { ...f.interaction.deployment, version_id: id(99) } });
  const initial = f.view(); mount(); choose(initial, id(30)); click(f.view(), '读取目标与前置条件'); await flush();
  expect(renderToStaticMarkup(f.view())).toContain('目标业务、冻结版本或任务节点不匹配'); expect(f.submit).not.toHaveBeenCalled();
});
it('does not send an Action if the identity changes while fingerprint persistence is awaiting', async () => {
  const f = actionFixture(); await ready(f);
  let resolve!: (value: ArrayBuffer) => void;
  vi.spyOn(crypto.subtle, 'digest').mockImplementationOnce(() => new Promise<ArrayBuffer>(done => { resolve = done; }));
  click(f.view(), '确认提交操作测试'); await flush();
  accessToken.accept('different-human', 600); resolve(new Uint8Array(32).buffer); await flush();
  expect(f.submit).not.toHaveBeenCalled();
});
it('does not send an Action if its page unmounts during fingerprint persistence', async () => {
  const f = actionFixture(); await ready(f);
  let resolve!: (value: ArrayBuffer) => void;
  vi.spyOn(crypto.subtle, 'digest').mockImplementationOnce(() => new Promise<ArrayBuffer>(done => { resolve = done; }));
  click(f.view(), '确认提交操作测试'); await flush(); cleanups.forEach(fn => fn()); resolve(new Uint8Array(32).buffer); await flush();
  expect(f.submit).not.toHaveBeenCalled();
});
it('makes accepted Action distinct from succeeded receipt and independent evidence', async () => {
  const f = actionFixture(); await ready(f); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  let markup = renderToStaticMarkup(f.view()); expect(markup).toContain("操作已受理，仍需记录测试结果。"); expect(markup).not.toContain('记录匹配操作测试证据');
  const receipt = vi.spyOn(f.client, 'receipt').mockResolvedValue({ id: id(32), state: 'succeeded', revision: 2, target_id: id(33), error_code: null });
  click(f.view(), '读取操作命令回执'); await flush();
  markup = renderToStaticMarkup(f.view()); expect(markup).toContain('记录匹配操作测试证据'); expect(f.evidence).not.toHaveBeenCalled(); expect(receipt).toHaveBeenCalledOnce();
});
it('allows correcting a first definitive rejection without retaining a poisoned idempotency record', async () => {
  const f = actionFixture(); f.submit.mockRejectedValueOnce(new HttpResponseError(422, 'validation', 'invalid'));
  await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const view = f.view(); expect(elements(view).find(e => e.type === Select)?.props.disabled).toBe(false);
  expect(button(view, '确认提交操作测试').props.disabled).toBe(true);
  expect(new BusinessActionRecoveryStore(window.sessionStorage).read(f.current.id, owner)).toBeUndefined();
  click(view, '重新核对当前目标'); await flush(); confirm(f.view()); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2));
  expect(f.submit.mock.calls[0][2].idempotency_key).not.toBe(f.submit.mock.calls[1][2].idempotency_key);
});
it('keeps an unknown request marker and replays the identical key after reload', async () => {
  const f = actionFixture(); f.submit.mockRejectedValueOnce(new Error('response lost'));
  await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const original = f.submit.mock.calls[0][2]; resetHooks(); const reloaded = f.view(); mount();
  expect(renderToStaticMarkup(reloaded)).toContain('存在待核实的操作请求');
  click(f.view(), '读取目标与前置条件'); await flush(); confirm(f.view()); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2)); expect(f.submit.mock.calls[1][2]).toEqual(original);
});
it('recovers the accepted intent for read/evidence after refresh without a second Action POST', async () => {
  const f = actionFixture(); await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  resetHooks(); const recovered = f.view(); mount(); expect(renderToStaticMarkup(recovered)).toContain('操作意图');
  expect(elements(recovered).some(e => e.type === Button && e.props.children === '确认提交操作测试')).toBe(false);
  expect(f.submit).toHaveBeenCalledOnce();
});
it('retains original task revision and confirmation metadata, never persisted business text', async () => {
  const f = actionFixture(), store = new BusinessActionRecoveryStore(window.sessionStorage);
  const input: BusinessActionInput = { kind: 'task_action', task_id: id(30), action: 'approve', expected_revision: 3, idempotency_key: 'original-task', confirmed: true, target_user_id: null, fields: {}, comment: 'original private comment' };
  await store.retain(f.current.id, owner, input);
  const record = store.read(f.current.id, owner)!;
  expect(record.request).toMatchObject({ expected_revision: 3, task_id: id(30) });
  expect(JSON.stringify(record)).not.toContain('original private comment');
});
it('does not automatically repeat unknown Query; permits only explicit server-evidence publication', async () => {
  const current = candidate('Query'), client = new BusinessTestPublicationClient({ request: vi.fn() }), query = vi.spyOn(client, 'query').mockRejectedValue(new Error('lost')), publish = vi.spyOn(client, 'publish');
  const view = () => { h.cursor = 0; h.effects = []; return CandidateTest({ candidate: current, ownerId: owner, client, onChanged: vi.fn() }); };
  const initial = view(); mount(); click(initial, '执行查询测试'); await flush();
  const unknown = view(); expect(button(unknown, '执行查询测试').props.disabled).toBe(true); expect(query).toHaveBeenCalledOnce();
  expect(renderToStaticMarkup(unknown)).toContain("测试结果待核实，暂不支持读取证据或自动重跑。可请求发布，由系统核验已有测试结果。");
  expect(button(unknown, '确认测试环境发布').props.disabled).toBe(true); confirm(unknown); expect(button(view(), '确认测试环境发布').props.disabled).toBe(false); expect(publish).not.toHaveBeenCalled();
});
it('never renders success after a rejected or malformed publication response', async () => {
  const current = candidate('Query'), client = new BusinessTestPublicationClient({ request: vi.fn() });
  vi.spyOn(client, 'query').mockResolvedValue({ id: id(8), candidate_id: current.id, digest: current.digest, state: 'passed', execution_ref: id(9), actor_id: owner, trace_id: id(6), created_at: now });
  vi.spyOn(client, 'publish').mockRejectedValue(new HttpResponseError(403, 'permission', 'denied'));
  const view = () => { h.cursor = 0; h.effects = []; return CandidateTest({ candidate: current, ownerId: owner, client, onChanged: vi.fn() }); };
  const initial = view(); mount(); click(initial, '执行查询测试'); await flush(); confirm(view()); click(view(), '确认测试环境发布'); await flush();
  const html = renderToStaticMarkup(view()); expect(html).not.toContain('测试环境发布已读取确认'); expect(html).toContain('未获此项独立测试环境权限');
});

it.each(['getItem', 'removeItem'] as const)('contains recovery storage %s failure after a rejected Action and preserves its original key', async method => {
  const f = actionFixture();
  let restoreStorage: (() => void) | undefined;
  f.submit.mockImplementationOnce(async () => {
    const fault = vi.spyOn(window.sessionStorage, method).mockImplementation(() => { throw new Error('private storage failure'); });
    restoreStorage = () => fault.mockRestore();
    throw new HttpResponseError(422, 'validation', 'invalid');
  });
  await ready(f); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const retained = f.view(), html = renderToStaticMarkup(retained);
  expect(html).toContain('无法核对或清除操作恢复记录');
  expect(html).not.toContain('private storage failure');
  expect(html).not.toContain('操作意图');
  expect(html).not.toContain('命令状态：已成功');
  expect(elements(retained).find(e => e.type === Select)?.props.disabled).toBe(true);
  expect(button(retained, '使用同一请求标识恢复操作').props.disabled).toBe(true);
  restoreStorage?.();
  const stored = new BusinessActionRecoveryStore(window.sessionStorage).read(f.current.id, owner);
  expect(stored?.key).toBe(f.submit.mock.calls[0][2].idempotency_key);
  expect(f.submit).toHaveBeenCalledOnce();
});

function enterFields(view: ReactNode, values: Record<string, string | null>, comment: string) {
  const fields = elements(view).find(element => element.type === RuntimeFields)!;
  for (const [id, value] of Object.entries(values)) (fields.props.onChange as (id: string, value: string | null) => void)(id, value);
  const input = elements(view).find(element => element.type === Textarea)!;
  (input.props.onChange as (event: unknown) => void)({ target: { value: comment } });
}
async function lostTask(withField = true) {
  const f = actionFixture();
  f.current.mapping = { ...f.current.mapping, operation: 'task_action', node_id: 'review', task_action: 'approve' };
  f.current.declaration.authorization_requirement!.workflow_operation = 'approve';
  const field: RuntimeField = { id: id(20), label: '合成 Action 输入', section: '恢复字段', field_type: 'text', required: false, readonly: false, validation: { minimum: null, maximum: null, min_length: null, max_length: 100, choices: [] }, value: 'runtime value never prefilled' };
  if (withField) {
    f.current.declaration.input_fields = [field.id];
    const blueprint = f.source.version!.blueprint;
    blueprint.fields = [{ id: field.id, name: field.label, field_type: field.field_type, required: false, validation: field.validation, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null }];
    blueprint.ui_fields = [{ field_id: field.id, label: field.label, section: field.section, order: 1, visible: true, editable: true, node_ids: ['review'] }];
    blueprint.runtime_definition!.human_tasks[0].editable_field_ids = [field.id];
  }
  const interaction = { task: { id: id(30), revision: 4, node_id: 'review', pending_command_id: null }, summary: { business_id: id(1), version_id: id(2) }, fields: withField ? [field] : [], actions: [{ action: 'approve', enabled: true, requires_reason: false, eligible_target_ids: [] }] } as unknown as TaskInteraction;
  const readTask = vi.spyOn(runtimeClient, 'interaction').mockResolvedValueOnce(interaction);
  f.submit.mockRejectedValueOnce(new Error('accepted effect but response lost'));
  const initial = f.view(); mount();
  (elements(initial).find(element => element.type === Input)!.props.onChange as (event: unknown) => void)({ target: { value: id(30) } });
  click(f.view(), '读取目标与前置条件'); await flush();
  enterFields(f.view(), withField ? { [field.id]: 'original synthetic value' } : {}, 'original synthetic comment');
  confirm(f.view()); click(f.view(), '确认提交操作测试');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const original = structuredClone(f.submit.mock.calls[0][2]);
  resetHooks(); readTask.mockRejectedValue(new HttpResponseError(403, 'permission', 'current self task no longer readable'));
  f.view(); mount(); click(f.view(), '读取目标与前置条件'); await flush();
  return { ...f, field, original, readTask };
}
it.each([true, false])('recovers original task request after current interaction 403 with fields=%s, preserving key/revision/comment', async withField => {
  const f = await lostTask(withField);
  const recovery = f.view(), markup = renderToStaticMarkup(recovery);
  expect(markup).toContain('当前目标读取未通过'); expect(markup).toContain('原任务修订 4'); expect(markup).toContain('恢复原操作请求');
  expect(markup).not.toContain('runtime value never prefilled');
  expect(button(recovery, '使用同一请求标识恢复操作').props.disabled).toBe(true);
  const projection = elements(recovery).find(element => element.type === RuntimeFields)!;
  expect(projection.props.values).toEqual({});
  expect((projection.props.fields as RuntimeField[]).map(field => field.value)).toEqual(withField ? [null] : []);
  enterFields(recovery, withField ? { [f.field.id]: 'original synthetic value' } : {}, 'original synthetic comment'); confirm(f.view());
  click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2)); await flush();
  expect(f.submit.mock.calls[1][2]).toEqual(f.original);
  expect(renderToStaticMarkup(f.view())).toContain('操作意图');
  expect(renderToStaticMarkup(f.view())).toContain('当前目标读取未通过');
  expect(f.evidence).not.toHaveBeenCalled();
});
it.each(['field', 'comment'] as const)('sends zero recovery POSTs for a changed original %s after current task 403', async change => {
  const f = await lostTask();
  enterFields(f.view(), { [f.field.id]: change === 'field' ? 'changed value' : 'original synthetic value' }, change === 'comment' ? 'changed comment' : 'original synthetic comment');
  confirm(f.view()); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(renderToStaticMarkup(f.view())).toContain('恢复输入与原操作不一致'));
  expect(f.submit).toHaveBeenCalledOnce();
  expect(new BusinessActionRecoveryStore(window.sessionStorage).read(f.current.id, owner)?.key).toBe(f.original.idempotency_key);
});
it.each(['missing', 'wrong_hash', 'missing_field'] as const)('keeps recovery closed when the current readable Frozen schema is %s', async reason => {
  const f = await lostTask();
  if (reason === 'missing') f.source.version = undefined;
  else if (reason === 'wrong_hash') f.source.version!.integrity_hash = 'f'.repeat(64);
  else f.source.version!.blueprint.fields = [];
  const view = f.view(), markup = renderToStaticMarkup(view);
  expect(markup).toContain('不能恢复操作');
  expect(elements(view).some(element => element.type === Button && element.props.children === '使用同一请求标识恢复操作')).toBe(false);
  expect(f.submit).toHaveBeenCalledOnce();
});
it.each([403, 409])('keeps recovery POST %s unknown and explicitly rechecks its original marker without current task access', async status => {
  const f = await lostTask();
  f.submit.mockRejectedValueOnce(new HttpResponseError(status, status === 403 ? 'permission' : 'conflict', 'revoked'));
  enterFields(f.view(), { [f.field.id]: 'original synthetic value' }, 'original synthetic comment'); confirm(f.view()); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2)); await flush();
  expect(f.submit.mock.calls[1][2]).toEqual(f.original);
  const markup = renderToStaticMarkup(f.view()); expect(markup).toContain('未获此项独立测试环境权限'); expect(markup).not.toContain('操作意图'); expect(markup).not.toContain('命令状态：已成功');
  expect(new BusinessActionRecoveryStore(window.sessionStorage).read(f.current.id, owner)?.key).toBe(f.original.idempotency_key);
  expect(f.evidence).not.toHaveBeenCalled();
  expect(button(f.view(), '使用同一请求标识恢复操作').props.disabled).toBe(true);
  click(f.view(), '重新核对当前目标'); await flush();
  expect(button(f.view(), '使用同一请求标识恢复操作').props.disabled).toBe(true);
  const reads = f.readTask.mock.calls.length;
  click(f.view(), '重新核对原请求标识'); await flush();
  expect(f.readTask).toHaveBeenCalledTimes(reads); expect(f.submit).toHaveBeenCalledTimes(2);
  expect(button(f.view(), '使用同一请求标识恢复操作').props.disabled).toBe(false);
  expect(renderToStaticMarkup(f.view())).toContain('当前目标读取未通过');
  click(f.view(), '使用同一请求标识恢复操作'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(3)); await flush();
  expect(f.submit.mock.calls[2][2]).toEqual(f.original); expect(renderToStaticMarkup(f.view())).toContain('操作意图');
  expect(f.evidence).not.toHaveBeenCalled();
});
it('keeps the rejected original request locked if its recovery marker cannot be reread', async () => {
  const f = await lostTask(); f.submit.mockRejectedValueOnce(new HttpResponseError(403, 'permission', 'revoked'));
  enterFields(f.view(), { [f.field.id]: 'original synthetic value' }, 'original synthetic comment'); confirm(f.view()); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2)); await flush();
  vi.spyOn(window.sessionStorage, 'getItem').mockImplementationOnce(() => { throw new Error('storage private detail'); });
  click(f.view(), '重新核对原请求标识'); await flush();
  expect(button(f.view(), '使用同一请求标识恢复操作').props.disabled).toBe(true);
  expect(renderToStaticMarkup(f.view())).not.toContain('storage private detail');
  expect(f.submit).toHaveBeenCalledTimes(2); expect(f.evidence).not.toHaveBeenCalled();
  expect(new BusinessActionRecoveryStore(window.sessionStorage).read(f.current.id, owner)?.key).toBe(f.original.idempotency_key);
});
it('does not POST a rebuilt recovery request after the Human changes during fingerprint matching', async () => {
  const f = await lostTask();
  enterFields(f.view(), { [f.field.id]: 'original synthetic value' }, 'original synthetic comment'); confirm(f.view());
  const realDigest = crypto.subtle.digest.bind(crypto.subtle);
  let resume!: () => void;
  const pause = new Promise<void>(resolve => { resume = resolve; });
  vi.spyOn(crypto.subtle, 'digest').mockImplementationOnce(async (algorithm, bytes) => { await pause; return realDigest(algorithm, bytes); });
  click(f.view(), '使用同一请求标识恢复操作'); await flush(); accessToken.accept('different-human', 600); resume();
  await vi.waitFor(() => expect(crypto.subtle.digest).toHaveBeenCalledOnce()); await new Promise(resolve => setTimeout(resolve, 10));
  expect(f.submit).toHaveBeenCalledOnce();
});
it('preserves the original confirmation after storage failure and same-page target reread', async () => {
  const f = actionFixture();
  let restore!: () => void;
  f.submit.mockImplementationOnce(async () => {
    const fault = vi.spyOn(window.sessionStorage, 'removeItem').mockImplementation(() => { throw new Error('storage unavailable'); });
    restore = () => fault.mockRestore(); throw new HttpResponseError(422, 'validation', 'rejected');
  });
  await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const original = structuredClone(f.submit.mock.calls[0][2]); restore();
  click(f.view(), '重新核对当前目标'); await flush();
  const rechecked = f.view(), confirmation = elements(rechecked).find(element => element.type === Checkbox)!;
  expect(confirmation.props.checked).toBe(true); expect(confirmation.props.disabled).toBe(true);
  expect(button(rechecked, '使用同一请求标识恢复操作').props.disabled).toBe(false);
  click(rechecked, '使用同一请求标识恢复操作'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2));
  expect(f.submit.mock.calls[1][2]).toEqual(original);
});

it.each([
  ['pending', '待处理', 'amber'],
  ['dispatching', '派发中', 'amber'],
  ['succeeded', '已成功', 'green'],
  ['failed', '已失败', 'red'],
  ['outcome_unknown', '结果未知', 'amber'],
] as const)('localizes command state %s while preserving raw receipt, color and evidence admission', async (state, label, tone) => {
  const f = actionFixture();
  const receipt: BusinessActionReceipt = { id: id(32), state, revision: 2, target_id: id(30), error_code: state === 'failed' || state === 'outcome_unknown' ? 'synthetic_execution_unverified' : null };
  const original = structuredClone(receipt), readReceipt = vi.spyOn(f.client, 'receipt').mockResolvedValue(receipt);
  await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  click(f.view(), '读取操作命令回执'); await flush();
  const tree = f.view(), alert = elements(tree).find(element => element.type === Alert && element.props.title === '命令状态：' + label);
  expect(alert?.props.tone).toBe(tone);
  expect(elements(tree).some(element => element.type === Button && element.props.children === '记录匹配操作测试证据')).toBe(state === 'succeeded');
  expect(readReceipt).toHaveBeenCalledOnce(); expect(f.evidence).not.toHaveBeenCalled(); expect(f.submit).toHaveBeenCalledOnce();
  const html = renderToStaticMarkup(tree); expect(html).toContain(id(32)); expect(html).toContain('修订 2'); expect(html).toContain(id(30));
  if (receipt.error_code) expect(html).toContain('命令执行异常（错误码：synthetic_execution_unverified）');
  if (state === 'outcome_unknown') expect(html).toContain('外部结果未知；必须先通过运行时核对，不可重新执行。');
  expect(receipt).toEqual(original);
});

it.each([['passed', '已通过', 'green'], ['failed', '未通过', 'red']] as const)('localizes test evidence %s without changing explicit publication requirements', async (state, label, tone) => {
  const current = candidate('Query'), client = new BusinessTestPublicationClient({ request: vi.fn() });
  const evidence = { id: id(8), candidate_id: current.id, digest: current.digest, state, execution_ref: id(9), actor_id: owner, trace_id: id(6), created_at: now }, original = structuredClone(evidence);
  const query = vi.spyOn(client, 'query').mockResolvedValue(evidence), publish = vi.spyOn(client, 'publish');
  const view = () => { h.cursor = 0; return CandidateTest({ candidate: current, ownerId: owner, client, onChanged: vi.fn() }); };
  const initial = view(); mount(); click(initial, '执行查询测试'); await flush();
  const tree = view(), alert = elements(tree).find(element => element.type === Alert && element.props.title === (state === 'passed' ? '匹配执行证据已记录' : '测试未通过'));
  expect(alert?.props.tone).toBe(tone); expect(renderToStaticMarkup(tree)).toContain(' · ' + label + '。');
  expect(button(tree, '确认测试环境发布').props.disabled).toBe(true);
  confirm(tree); expect(button(view(), '确认测试环境发布').props.disabled).toBe(state !== 'passed');
  expect(publish).not.toHaveBeenCalled(); expect(query).toHaveBeenCalledOnce(); expect(evidence).toEqual(original);
});

function policyPreparation(kind: 'Query' | 'Action' = 'Action') {
  const current = candidate(kind), { authorization_requirement: _requirement, ...fields } = current.declaration;
  void _requirement;
  current.declaration = { ...fields, authorization: { resource_id: id(50), version: '1' } };
  const version = frozenVersion(current);
  version.dependencies = [{ kind: 'business_permission_policy', resource_id: id(50), version: '1', path: 'capabilities/' + id(4) + '/permission' }];
  const request = vi.fn().mockResolvedValue(current), client = new BusinessTestPublicationClient({ request });
  const view = () => { h.cursor = 0; h.effects = []; return VersionPublication({ version, ownerId: owner, client, retainedCandidate: null }); };
  const select = (index: number, value: string) => (elements(view()).filter(e => e.type === Select)[index].props.onChange as (event: unknown) => void)({ target: { value } });
  view(); mount(); select(0, id(4));
  return { current, version, request, view, select };
}
it.each(['instances', 'start', 'task_action'] as const)('prepares the policy %s mapping only after explicit selection and keeps exact server provenance', async operation => {
  const f = policyPreparation(operation === 'instances' ? 'Query' : 'Action');
  expect(button(f.view(), '准备测试候选').props.disabled).toBe(true);
  expect(renderToStaticMarkup(f.view())).not.toContain('只有旧授权引用');
  f.select(1, operation);
  if (operation === 'task_action') {
    expect(button(f.view(), '准备测试候选').props.disabled).toBe(true);
    f.select(2, 'review'); expect(button(f.view(), '准备测试候选').props.disabled).toBe(true);
    f.select(3, 'approve');
  }
  f.current.mapping = { ...f.current.mapping, operation, node_id: operation === 'task_action' ? 'review' : null, task_action: operation === 'task_action' ? 'approve' : null };
  expect(button(f.view(), '准备测试候选').props.disabled).toBe(false);
  click(f.view(), '准备测试候选'); await flush();
  expect(f.request).toHaveBeenCalledExactlyOnceWith('/business-capability-publications/candidates', 'POST', f.current.mapping);
  expect(renderToStaticMarkup(f.view())).toContain(f.current.digest);
  expect(f.current.declaration.authorization_requirement).toBeUndefined();
});
it('clears node/action choices when changing the policy operation and blocks legacy references', () => {
  const f = policyPreparation(); f.select(1, 'task_action'); f.select(2, 'review'); f.select(3, 'approve');
  expect(button(f.view(), '准备测试候选').props.disabled).toBe(false);
  f.select(1, 'start'); f.select(1, 'task_action');
  expect(button(f.view(), '准备测试候选').props.disabled).toBe(true);
  expect(elements(f.view()).filter(e => e.type === Select).slice(2).every(e => e.props.value === '')).toBe(true);
  f.version.dependencies = [];
  expect(button(f.view(), '准备测试候选').props.disabled).toBe(true);
  expect(renderToStaticMarkup(f.view())).toContain('旧授权引用');
  expect(f.request).not.toHaveBeenCalled();
});
it('retains unknown policy Action input and key on re-entry without automatically posting again', async () => {
  const f = actionFixture(), { authorization_requirement: _requirement, ...fields } = f.current.declaration;
  void _requirement;
  f.current.declaration = { ...fields, authorization: { resource_id: id(50), version: '1' } };
  f.source.version!.blueprint.capabilities = [f.current.declaration];
  f.source.version!.dependencies = [{ kind: 'business_permission_policy', resource_id: id(50), version: '1', path: 'capabilities/' + id(4) + '/permission' }];
  f.submit.mockRejectedValueOnce(new Error('lost'));
  await ready(f); click(f.view(), '确认提交操作测试'); await vi.waitFor(() => expect(f.submit).toHaveBeenCalledOnce()); await flush();
  const original = structuredClone(f.submit.mock.calls[0][2]);
  resetHooks(); const restored = f.view(); mount(); await flush();
  expect(f.submit).toHaveBeenCalledOnce(); expect(renderToStaticMarkup(restored)).toContain('同一请求标识');
  confirm(restored); click(f.view(), '使用同一请求标识恢复操作');
  await vi.waitFor(() => expect(f.submit).toHaveBeenCalledTimes(2));
  expect(f.submit.mock.calls[1][2]).toEqual(original); expect(f.read).toHaveBeenCalledOnce(); expect(f.evidence).not.toHaveBeenCalled();
});

function publicationFixture() {
  const current = candidate('Query'), client = new BusinessTestPublicationClient({ request: vi.fn() });
  const pub = { id: id(71), candidate_id: current.id, test_id: id(72), revision: 1, enabled: true, published_by: owner, published_at: now };
  const publish = vi.spyOn(client, 'publish').mockResolvedValue(pub), read = vi.spyOn(client, 'read').mockResolvedValue(pub);
  const list = vi.spyOn(client, 'list').mockResolvedValue([]), changed = vi.fn();
  const source: { actor: string; existing?: { candidate: BusinessTestCandidate; publication: typeof pub; selectable: boolean } } = { actor: owner };
  const view = () => { h.cursor = 0; h.effects = []; return CandidateTest({ candidate: current, ownerId: source.actor, client, version: frozenVersion(current), existing: source.existing, onChanged: changed }); };
  const store = new PublicationPendingJournal();
  const open = () => { const tree = view(); mount(); return tree; };
  return { current, client, pub, publish, read, list, changed, source, view, open, store };
}
async function requestPublication(f: ReturnType<typeof publicationFixture>) { confirm(f.open()); click(f.view(), '确认测试环境发布'); await flush(); }
it('allows an explicitly confirmed publisher without local evidence to request server-retained tester evidence', async () => {
  const f = publicationFixture(), query = vi.spyOn(f.client, 'query');
  expect(button(f.open(), '确认测试环境发布').props.disabled).toBe(true);
  expect(renderToStaticMarkup(f.view())).toContain("可使用其他测试者已保存的匹配结果；发布前会核验结果、权限与依赖。");
  confirm(f.view()); click(f.view(), '确认测试环境发布'); await flush();
  expect(f.publish).toHaveBeenCalledExactlyOnceWith(f.current, true);
  expect(f.read).toHaveBeenCalledExactlyOnceWith({ id: f.pub.id, test_id: f.pub.test_id, revision: 1 }, f.current);
  expect(query).not.toHaveBeenCalled(); expect(f.changed).toHaveBeenCalledOnce();
  expect(renderToStaticMarkup(f.view())).toContain('测试环境发布已读取确认');
  expect(f.store.read(owner, f.current)).toBeUndefined();
});
it.each([403, 409])('does not invent passing evidence after first publication POST returns %s', async status => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new HttpResponseError(status, 'conflict', 'rejected'));
  await requestPublication(f);
  expect(f.publish).toHaveBeenCalledOnce(); expect(f.read).not.toHaveBeenCalled();
  expect(renderToStaticMarkup(f.view())).not.toContain('测试环境发布已读取确认');
  expect(f.store.read(owner, f.current)).toBeUndefined();
  expect(button(f.view(), '确认测试环境发布').props.disabled).toBe(true);
});
it('blocks local failed evidence even when the publication click handler is invoked directly', async () => {
  const f = publicationFixture(); vi.spyOn(f.client, 'query').mockResolvedValue({ id: id(8), candidate_id: f.current.id, digest: f.current.digest, state: 'failed', execution_ref: id(9), actor_id: owner, trace_id: id(6), created_at: now });
  click(f.open(), '执行查询测试'); await flush(); confirm(f.view());
  expect(button(f.view(), '确认测试环境发布').props.disabled).toBe(true);
  click(f.view(), '确认测试环境发布'); await flush(); expect(f.publish).not.toHaveBeenCalled();
});
it('persists the known publication identity before a lost GET and recovers after reopen with no POST or list', async () => {
  const f = publicationFixture(); f.read.mockRejectedValueOnce(new Error('read lost'));
  await requestPublication(f);
  expect(f.store.read(owner, f.current)?.publication).toEqual({ id: f.pub.id, test_id: f.pub.test_id, revision: 1 });
  resetHooks(); const reopened = f.open();
  expect(renderToStaticMarkup(reopened)).toContain('原发布 ' + f.pub.id);
  expect(elements(reopened).some(e => e.type === Button && e.props.children === '确认测试环境发布')).toBe(false);
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.publish).toHaveBeenCalledOnce(); expect(f.list).not.toHaveBeenCalled(); expect(f.read).toHaveBeenCalledTimes(2);
  expect(renderToStaticMarkup(f.view())).toContain('测试环境发布已读取确认');
});
it('holds unknown POST across empty, 404 and 403 reads and reopen, then consumes the exact later publication', async () => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new Error('POST lost'));
  await requestPublication(f); const pending = f.store.read(owner, f.current)!;
  resetHooks(); f.open(); click(f.view(), '核实原发布记录'); await flush();
  expect(f.store.read(owner, f.current)).toEqual(pending); expect(f.read).not.toHaveBeenCalled();
  for (const status of [404, 403]) {
    f.list.mockRejectedValueOnce(new HttpResponseError(status, 'permission', 'read unavailable'));
    click(f.view(), '核实原发布记录'); await flush();
    expect(f.store.read(owner, f.current)).toEqual(pending);
  }
  f.list.mockResolvedValueOnce([{ candidate: f.current, publication: f.pub, selectable: true }]);
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.publish).toHaveBeenCalledOnce(); expect(f.read).toHaveBeenCalledOnce();
  expect(f.store.read(owner, f.current)).toBeUndefined();
  expect(renderToStaticMarkup(f.view())).toContain('测试环境发布已读取确认');
});
it('uses the parent refreshed exact candidate row to recover without another catalogue read or POST', async () => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new Error('POST lost'));
  await requestPublication(f); f.source.existing = { candidate: f.current, publication: f.pub, selectable: true };
  expect(renderToStaticMarkup(f.view())).not.toContain('测试环境发布已读取确认');
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.list).not.toHaveBeenCalled(); expect(f.read).toHaveBeenCalledOnce(); expect(f.publish).toHaveBeenCalledOnce();
});
it('rejects a matching candidate ID with a different digest and retains the unknown lock', async () => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new Error('POST lost'));
  await requestPublication(f); f.list.mockResolvedValueOnce([{ candidate: { ...f.current, digest: 'd'.repeat(64) }, publication: f.pub, selectable: true }]);
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.store.read(owner, f.current)).toBeDefined(); expect(f.read).not.toHaveBeenCalled();
  expect(renderToStaticMarkup(f.view())).not.toContain('测试环境发布已读取确认');
});
it('persists a late accepted POST after unmount without reading under the replacement identity', async () => {
  const f = publicationFixture(); let finish!: (value: typeof f.pub) => void;
  f.publish.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
  await requestPublication(f); resetHooks(); accessToken.accept('replacement', 600);
  finish(f.pub); await flush();
  expect(f.store.read(owner, f.current)?.publication?.id).toBe(f.pub.id); expect(f.read).not.toHaveBeenCalled();
  f.source.actor = id(90); const other = f.open();
  expect(renderToStaticMarkup(other)).not.toContain(f.pub.id); expect(renderToStaticMarkup(other)).not.toContain('待核实候选');
  resetHooks(); f.source.actor = owner; accessToken.accept('original-returned', 600);
  expect(renderToStaticMarkup(f.open())).toContain('原发布 ' + f.pub.id);
});
it('hides old state if owner props change without the expected parent remount', async () => {
  const f = publicationFixture(); await requestPublication(f); f.source.actor = id(90);
  const html = renderToStaticMarkup(f.view()); expect(html).toContain('操作者或候选已变化'); expect(html).not.toContain(f.pub.id);
});
it('does not let a delayed old rejection erase a newer disable marker', async () => {
  const f = publicationFixture(); let reject!: (error: Error) => void;
  f.publish.mockImplementationOnce(() => new Promise((_resolve, fail) => { reject = fail; }));
  await requestPublication(f);
  const original = f.store.read(owner, f.current)!;
  // A second controller has already read the original successful publication and begun disable.
  f.store.clear(original, f.current);
  const newer = f.store.begin(owner, f.current, 'disable', f.pub);
  reject(new HttpResponseError(409, 'conflict', 'late rejection')); await flush();
  expect(f.store.read(owner, f.current)).toEqual(newer); expect(f.publish).toHaveBeenCalledOnce();
});
it('keeps a lost disable locked when read still shows enabled and clears only the observed disabled receipt', async () => {
  const f = publicationFixture(); f.source.existing = { candidate: f.current, publication: f.pub, selectable: true };
  const disable = vi.spyOn(f.client, 'disable').mockRejectedValueOnce(new Error('disable lost'));
  confirm(f.open()); click(f.view(), '停用测试环境发布'); await flush(); resetHooks(); f.open();
  click(f.view(), '核实原发布记录'); await flush(); expect(f.store.read(owner, f.current)?.operation).toBe('disable');
  expect(button(f.view(), '停用测试环境发布').props.disabled).toBe(true);
  f.read.mockResolvedValueOnce({ ...f.pub, enabled: false, revision: 2 });
  click(f.view(), '核实原发布记录'); await flush();
  expect(disable).toHaveBeenCalledOnce(); expect(f.store.read(owner, f.current)).toBeUndefined();
  expect(renderToStaticMarkup(f.view())).toContain('测试环境发布已停用');
});
it('blocks a new publication when durable recovery storage is unavailable or corrupted', async () => {
  const f = publicationFixture(); vi.spyOn(window.localStorage, 'getItem').mockImplementation(() => { throw new Error('private storage error'); });
  const tree = f.open(); expect(button(tree, '确认测试环境发布').props.disabled).toBe(true);
  confirm(tree); click(f.view(), '确认测试环境发布'); await flush();
  expect(f.publish).not.toHaveBeenCalled(); expect(renderToStaticMarkup(f.view())).not.toContain('private storage error');
});
it('checks the persisted lock at click time even if another controller created it after render', async () => {
  const f = publicationFixture(); confirm(f.open()); const tree = f.view();
  const pending = f.store.begin(owner, f.current, 'publish'); click(tree, '确认测试环境发布'); await flush();
  expect(f.publish).not.toHaveBeenCalled(); expect(f.store.read(owner, f.current)).toEqual(pending);
});

it('persists the first discovered catalogue identity before GET failure and thereafter reads only that ID', async () => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new Error('POST lost'));
  await requestPublication(f);
  f.list.mockResolvedValueOnce([{ candidate: f.current, publication: f.pub, selectable: true }]);
  f.read.mockRejectedValueOnce(new HttpResponseError(403, 'permission', 'revoked'));
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.store.read(owner, f.current)?.publication?.id).toBe(f.pub.id);
  resetHooks(); f.open(); click(f.view(), '核实原发布记录'); await flush();
  expect(f.list).toHaveBeenCalledOnce(); expect(f.publish).toHaveBeenCalledOnce(); expect(f.read).toHaveBeenCalledTimes(2);
  expect(f.read.mock.calls[1][0]).toEqual({ id: f.pub.id, test_id: f.pub.test_id, revision: 1 });
});
it('same-Human token renewal preserves the pending request and allows read-only recovery', async () => {
  const f = publicationFixture(); f.read.mockRejectedValueOnce(new Error('GET lost')); await requestPublication(f);
  const retained = f.store.read(owner, f.current);
  accessToken.rotate('renewed-same-human', 600, accessToken.credentialSnapshot());
  click(f.view(), '核实原发布记录'); await flush();
  expect(f.publish).toHaveBeenCalledOnce(); expect(f.read).toHaveBeenCalledTimes(2); expect(retained?.publication?.id).toBe(f.pub.id);
  expect(renderToStaticMarkup(f.view())).toContain('测试环境发布已读取确认');
});
it('contains malformed POST success as unknown and does not repeat publication after reopen', async () => {
  const f = publicationFixture(); f.publish.mockRejectedValueOnce(new DataError('validation', 'invalid receipt'));
  await requestPublication(f); resetHooks(); const reopened = f.open();
  expect(f.store.read(owner, f.current)).toBeDefined();
  expect(elements(reopened).some(e => e.type === Button && e.props.children === '确认测试环境发布')).toBe(false);
  expect(f.publish).toHaveBeenCalledOnce(); expect(f.changed).not.toHaveBeenCalled();
});

it('does not present cached enabled publication as verified when its recovery journal cannot be read', () => {
  const f = publicationFixture(); f.source.existing = { candidate: f.current, publication: f.pub, selectable: true };
  vi.spyOn(window.localStorage, 'getItem').mockImplementation(() => { throw new Error('storage denied'); });
  const tree = f.open(), html = renderToStaticMarkup(tree);
  expect(html).not.toContain('测试环境发布已读取确认'); expect(html).not.toContain('前往智能体装配');
  expect(button(tree, '停用测试环境发布').props.disabled).toBe(true);
});

it('asks for the declared inputs of an external write test and passes them to the queued test', async () => {
  const current = candidate();
  current.mapping = { ...current.mapping, operation: 'enterprise_action' };
  current.declaration = { ...current.declaration, input_fields: [id(50)] };
  const version = frozenVersion(current);
  version.blueprint.fields = [{ id: id(50), name: '设备说明', field_type: 'text', required: true } as never];
  const client = new BusinessTestPublicationClient({ request: vi.fn() });
  const run = vi.spyOn(client, 'enterpriseAction').mockResolvedValue({ state: 'passed', test_id: id(60) });
  const view = () => { h.cursor = 0; return CandidateTest({ candidate: current, ownerId: owner, client, onChanged: vi.fn(), version }); };
  let tree = view(); mount();
  const input = elements(tree).find(element => element.props['aria-label'] === '设备说明测试输入')!;
  expect(button(tree, '执行外部写入测试').props.disabled).toBe(true);
  expect(renderToStaticMarkup(tree)).toContain('测试会向外部测试系统写入一次');
  (input.props.onChange as (event: unknown) => void)({ target: { value: '投影仪 A-01' } });
  tree = view();
  expect(button(tree, '执行外部写入测试').props.disabled).toBe(false);
  click(tree, '执行外部写入测试'); await flush();
  expect(run).toHaveBeenCalledWith(current, owner, { [id(50)]: '投影仪 A-01' });
});
