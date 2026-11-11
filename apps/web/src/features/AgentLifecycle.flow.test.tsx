import { PeoplePicker } from './EntryPickers';
import { renderToStaticMarkup } from 'react-dom/server';
import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken } from '../data/access';
import { AgentAssemblyClient, type AgentDraft, type FrozenAgentVersion } from '../data/agent-assembly';
import { AgentRuntimeTestClient, agentDeploymentReference, type AgentTestAvailability, type AgentTestConfiguration, type AgentTestReadback } from '../data/agent-runtime-test';
import { AgentTestPendingStore } from '../data/agent-test-pending';
import { DataError, HttpResponseError } from '../data/contracts';
import { Button, Checkbox, Field } from '../ui/components';
import { AvailabilityControls, AvailabilityPanel, EntryEditor, TestForm } from './RealAgentRuntimeTest';
import { AgentConfigurationEditor } from './AgentConfigurationEditor';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[], availability: null as unknown, navigate: vi.fn(), reload: vi.fn() }));
vi.mock('react', async original => ({ ...await original<typeof import('react')>(),
  useState: (initial: unknown) => { const index = h.cursor++; if (!(index in h.slots)) h.slots[index] = typeof initial === 'function' ? initial() : initial; return [h.slots[index], (value: unknown) => { h.slots[index] = typeof value === 'function' ? value(h.slots[index]) : value; }]; },
  useRef: (initial: unknown) => { const index = h.cursor++; if (!(index in h.slots)) h.slots[index] = { current: initial }; return h.slots[index]; },
  useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); }, useCallback: (callback: unknown) => callback,
}));
vi.mock('./RuntimeInteraction', () => ({ useRuntimeRead: () => ({ data: h.availability, loading: false, error: undefined, reload: h.reload }) }));
vi.mock('../ui/router', () => ({ navigate: h.navigate, useLocation: () => '/testing', Link: () => null }));
const id = 'a3300000-0000-4000-8000-000000000001', digest = 'ab'.repeat(32);
const version: FrozenAgentVersion = { id, agent_id: id, revision: 2, integrity_hash: digest, capabilities: [], actor_id: id, trace_id: id, frozen_at: '2026-10-10T00:00:00Z',
  configuration: { name: 'Synthetic Agent', description: '', instruction: '', model_policy: { resource_id: id, version: '1' }, publication_ids: [], extra_knowledge: [], channel_intent: ['web'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } } };
const configuration: AgentTestConfiguration = { id, revision: 1, digest, version, channels: ['web'], policy: { access: { kind: 'users', user_ids: [id] }, test_audience_user_ids: [id], channels: ['web'] } };
const draft: AgentDraft = { id, revision: 2, configuration: version.configuration, created_by: id, created_at: version.frozen_at, updated_at: version.frozen_at };
const evidence: AgentTestReadback = { state: 'passed', matches: true, resultId: id, resultHash: digest, coverage: 'selected_query', claim: { id, hash: digest, configurationId: id, configurationRevision: 1, configurationDigest: digest, versionId: id, actorId: id, traceId: id, modelHash: digest, modelEvidence: 'test_adapter', channel: 'web', input: 'original', key: 'test-original', capabilities: [] } };
const availability: AgentTestAvailability = { actorId: id, configurationId: id, configurationRevision: 1, configurationDigest: digest, revision: 1, enabled: true, matches: true, claimId: id, claimHash: digest, resultId: id, resultHash: digest, modelHash: digest, hash: digest };
const pending = { ownerId: id, versionId: id, configurationId: id, revision: 1, digest, key: 'test-original', channel: 'web' as const, inputHash: digest };
const client = new AgentRuntimeTestClient({ request: async () => { throw new Error('unexpected transport'); } });
const saved = vi.fn(), close = vi.fn();
function render<T>(component: (props: T) => ReactNode, props: T) { h.cursor = 0; h.effects = []; return component(props); }
const entry = () => render(EntryEditor, { version, initial: configuration, ownerId: id, client, onSaved: saved, onClose: close });
const panel = (result: AgentTestReadback | undefined = evidence) => render(AvailabilityControls, { configuration, result, client, ownerId: id });
const form = (retainedId: string | null = null) => render(TestForm, { configuration, draft, ownerId: id, client, retainedId });
function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] { return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child) ? [child, ...elements(child.props.children as ReactNode), ...elements(child.props.footer as ReactNode), ...elements(child.props.actions as ReactNode)] : []); }
function button(node: ReactNode, label: string) { const result = elements(node).find(element => element.type === Button && element.props.children === label); expect(result).toBeDefined(); return result!; }
function click(node: ReactNode, label: string) { (button(node, label).props.onClick as () => void)(); }
function picked(node: ReactNode, label: string) { return elements(node).find(element => element.type === PeoplePicker && element.props.label === label)!.props as { ids: string[]; onChange: (ids: string[]) => void }; }
function value(node: ReactNode, label: string) { return elements(node).find(element => element.type === Field && element.props.label === label)!.props.children as ReactElement<{ value: string; onChange: (event: { target: { value: string } }) => void }>; }
function strictEffects() { const effects = [...h.effects]; const cleanups = effects.map(effect => effect()); cleanups.forEach(cleanup => cleanup?.()); effects.forEach(effect => effect()); }
async function flush() { for (let i = 0; i < 12; i++) await Promise.resolve(); }
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(done => { resolve = done; }); return { promise, resolve }; }
beforeEach(() => { h.slots = []; h.cursor = 0; h.effects = []; h.availability = null; h.navigate.mockReset(); saved.mockReset(); close.mockReset(); accessToken.accept('synthetic-test-only', 600); const rows = new Map<string, string>(); vi.stubGlobal('sessionStorage', { getItem: (key: string) => rows.get(key) ?? null, setItem: (key: string, value: string) => rows.set(key, value), removeItem: (key: string) => rows.delete(key) }); });
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); accessToken.clear(); });
beforeEach(() => { const rows = new Map<string,string>(); vi.stubGlobal('localStorage', { getItem: (key:string) => rows.get(key) ?? null, setItem: (key:string,value:string) => rows.set(key,value), removeItem: (key:string) => rows.delete(key) }); });

it('configuration save remains active after StrictMode cleanup/replay and single-flights writes', async () => {
  const late = deferred<AgentTestConfiguration>(), configure = vi.spyOn(client, 'configure').mockReturnValue(late.promise);
  const node = entry(); strictEffects(); click(node, '保存测试环境入口'); click(node, '保存测试环境入口');
  expect(configure).toHaveBeenCalledExactlyOnceWith(version, configuration, configuration.policy);
  late.resolve({ ...configuration, revision: 2 }); await flush(); expect(saved).toHaveBeenCalledOnce();
});

it('a denied configuration preserves input and never reports saved success', async () => {
  vi.spyOn(client, 'configure').mockRejectedValue(new HttpResponseError(403, 'permission', 'denied'));
  const node = entry(); strictEffects(); picked(node, '测试环境人员受众').onChange([id]); click(entry(), '保存测试环境入口'); await flush();
  expect(saved).not.toHaveBeenCalled(); expect(picked(entry(), '测试环境人员受众').ids).toEqual([id]); expect(button(entry(), '保存测试环境入口').props.disabled).toBe(false);
});

it('uncertain configuration response locks writes and only readback can report matching success', async () => {
  const configure = vi.spyOn(client, 'configure').mockRejectedValue(new DataError('network', 'lost'));
  const recover = vi.spyOn(client, 'recoverConfiguration').mockResolvedValue({ ...configuration, revision: 2 });
  const node = entry(); strictEffects(); click(node, '保存测试环境入口'); await flush();
  expect(button(entry(), '保存测试环境入口').props.disabled).toBe(true); click(entry(), '读取本次配置结果'); await flush();
  expect(configure).toHaveBeenCalledOnce(); expect(recover).toHaveBeenCalledExactlyOnceWith(version, configuration, configuration.policy); expect(saved).toHaveBeenCalledOnce();
});

it('drops a configuration write result after identity replacement', async () => {
  const late = deferred<AgentTestConfiguration>(); vi.spyOn(client, 'configure').mockReturnValue(late.promise);
  const node = entry(); strictEffects(); click(node, '保存测试环境入口'); accessToken.accept('different-synthetic-human', 600); late.resolve({ ...configuration, revision: 2 }); await flush();
  expect(saved).not.toHaveBeenCalled();
});

it('availability deploy survives StrictMode replay and does not enable on acceptance or stale pass', async () => {
  const deploy = vi.spyOn(client, 'deploy').mockResolvedValue(availability);
  let node = panel(); strictEffects(); click(node, '确认启用测试环境'); await flush(); expect(deploy).toHaveBeenCalledOnce();
  node = panel({ ...evidence, state: 'requested' }); expect(button(node, '确认启用测试环境').props.disabled).toBe(true);
  node = panel({ ...evidence, matches: false }); expect(button(node, '确认启用测试环境').props.disabled).toBe(true);
});

it('drifted historical availability still permits independently authorized disable without a passing result', async () => {
  h.availability = { ...availability, matches: false, configurationRevision: 2 };
  const disable = vi.spyOn(client, 'disable').mockResolvedValue({ ...availability, enabled: false, revision: 2 });
  const node = render(AvailabilityControls, { configuration, result: undefined, client, ownerId: id }); strictEffects(); expect(button(node, '确认停用测试环境').props.disabled).toBe(false); click(node, '确认停用测试环境'); await flush(); expect(disable).toHaveBeenCalledOnce();
});

it('unknown deploy is never re-posted and recovery uses the original result and base revision', async () => {
  const deploy = vi.spyOn(client, 'deploy').mockRejectedValue(new DataError('network', 'lost'));
  const recover = vi.spyOn(client, 'recoverDeployReference').mockResolvedValue(availability);
  const node = panel(); strictEffects(); click(node, '确认启用测试环境'); await flush(); expect(button(panel(), '确认启用测试环境').props.disabled).toBe(true);
  click(panel(), '读取本次可用性结果'); await flush(); expect(deploy).toHaveBeenCalledOnce(); expect(recover).toHaveBeenCalledExactlyOnceWith(configuration, 0, agentDeploymentReference(configuration, evidence), id);
});

it('late initial pass cannot overwrite a more recent denied evidence refresh', async () => {
  const late = deferred<AgentTestReadback>(); vi.spyOn(client, 'read').mockReturnValueOnce(late.promise).mockRejectedValueOnce(new HttpResponseError(403, 'permission', 'denied'));
  const node = form(id); h.effects.forEach(effect => effect()); click(node, '读取测试证据'); await flush(); late.resolve(evidence); await flush();
  const result = elements(form(id)).find(element => element.type === AvailabilityPanel)!.props.result;
  expect(result).toBeUndefined();
});

it('initial definite TEST denial clears only its new envelope, preserving editable input', async () => {
  vi.spyOn(AgentTestPendingStore.prototype, 'prepare').mockResolvedValue(pending);
  const clear = vi.spyOn(AgentTestPendingStore.prototype, 'clear'), request = vi.spyOn(client, 'request').mockRejectedValue(new HttpResponseError(403, 'permission', 'denied'));
  const node = form(); h.effects.forEach(effect => effect()); value(node, '测试输入').props.onChange({ target: { value: 'original' } }); click(form(), '确认提交智能体测试'); await flush();
  expect(request).toHaveBeenCalledOnce(); expect(clear).toHaveBeenCalledOnce(); expect(value(form(), '测试输入').props.value).toBe('original'); expect(button(form(), '确认提交智能体测试')).toBeDefined();
});

it('a prior unknown TEST envelope survives a later denied same-key retry', async () => {
  vi.spyOn(AgentTestPendingStore.prototype, 'load').mockReturnValue(pending); vi.spyOn(AgentTestPendingStore.prototype, 'prepare').mockResolvedValue(pending);
  const clear = vi.spyOn(AgentTestPendingStore.prototype, 'clear'); vi.spyOn(client, 'request').mockRejectedValue(new HttpResponseError(409, 'conflict', 'changed'));
  const node = form(); h.effects.forEach(effect => effect()); value(node, '测试输入').props.onChange({ target: { value: 'original' } }); click(form(), '核对同一测试申请'); await flush(); expect(clear).not.toHaveBeenCalled();
});

it('starting new TEST from recovered claim without query ID creates a new view key and cannot erase another unknown envelope', async () => {
  vi.spyOn(AgentTestPendingStore.prototype, 'load').mockReturnValue({ ...pending, claimId: id }); vi.spyOn(client, 'read').mockResolvedValue(evidence);
  const clear = vi.spyOn(AgentTestPendingStore.prototype, 'clear'); form(); h.effects.forEach(effect => effect()); await flush(); click(form(), '开始新测试');
  expect(clear).toHaveBeenCalledOnce(); expect(h.navigate.mock.calls[0][0]).toContain('&new_test=');
  vi.spyOn(AgentTestPendingStore.prototype, 'load').mockReturnValue({ ...pending, key: 'another-unknown' }); clear.mockClear(); click(form(), '开始新测试'); expect(clear).not.toHaveBeenCalled();
});

const assembly = new AgentAssemblyClient({ request: async () => { throw new Error('unexpected transport'); } });
const editor = () => render(AgentConfigurationEditor, { initial: draft, client: assembly, onSaved: saved, onClose: close });

it('Instructions edit preserves Business-owned references and needs an explicit save after cancellation', async () => {
  const save = vi.spyOn(assembly, 'save').mockResolvedValue({ ...draft, revision: 3 });
  const node = editor(); strictEffects(); value(node, '交互指令').props.onChange({ target: { value: 'Only clarify ambiguous intent' } });
  click(editor(), '取消'); expect(save).not.toHaveBeenCalled(); expect(close).toHaveBeenCalledOnce();
  click(editor(), '保存交互与引用'); await flush(); expect(save).toHaveBeenCalledExactlyOnceWith(id, 2, { ...draft.configuration, instruction: 'Only clarify ambiguous intent' });
});

it('conflicting Instructions edits remain local until latest revision is explicitly adopted', async () => {
  const changedPublication = 'a3300000-0000-4000-8000-000000000002';
  const latest = { ...draft, revision: 3, configuration: { ...draft.configuration, publication_ids: [changedPublication], instruction: 'remote' } };
  const save = vi.spyOn(assembly, 'save').mockRejectedValueOnce(new HttpResponseError(409, 'conflict', 'conflict')).mockResolvedValueOnce({ ...latest, revision: 4 });
  vi.spyOn(assembly, 'get').mockResolvedValue(latest);
  const node = editor(); strictEffects(); value(node, '交互指令').props.onChange({ target: { value: 'local preserved' } }); click(editor(), '保存交互与引用'); await flush();
  expect(value(editor(), '交互指令').props.value).toBe('local preserved'); expect(saved).not.toHaveBeenCalled();
  click(editor(), '读取最新草稿并保留输入'); await flush(); expect(save).toHaveBeenCalledOnce(); click(editor(), '以最新草稿修订重新确认'); click(editor(), '保存交互与引用'); await flush();
  expect(save).toHaveBeenLastCalledWith(id, 3, { ...latest.configuration, instruction: 'local preserved' });
});

it('wildcard model references fail before saving and keep the typed input', async () => {
  const save = vi.spyOn(assembly, 'save'); const node = editor(); strictEffects(); value(node, '模型策略版本').props.onChange({ target: { value: 'latest' } }); click(editor(), '保存交互与引用'); await flush();
  expect(save).not.toHaveBeenCalled(); expect(value(editor(), '模型策略版本').props.value).toBe('latest');
});

it('translated channel controls preserve web/h5, exact references and local input across explicit revision adoption', async () => {
  const local={...draft,configuration:{...draft.configuration,instruction:'Agent / Business 指令（虚构）'}};
  const latest={...draft,revision:3,configuration:{...draft.configuration,instruction:'remote instruction（虚构）',channel_intent:['h5'] as ('web'|'h5')[]}};
  const latestBefore=structuredClone(latest),get=vi.spyOn(assembly,'get').mockResolvedValue(latest),save=vi.spyOn(assembly,'save').mockResolvedValue({...local,revision:4});
  const display=()=>render(AgentConfigurationEditor,{initial:local,client:assembly,onSaved:saved,onClose:close});
  const node=display();strictEffects();
  const choices=elements(node).filter(element=>element.type===Checkbox);
  expect(choices.map(choice=>[choice.key,choice.props.label,choice.props.checked])).toEqual([['.7:$web','渠道意图 网页端',true],['.7:$h5','渠道意图 移动网页端',false]]);
  (choices[1].props.onChange as (event:{target:{checked:boolean}})=>void)({target:{checked:true}});
  click(display(),'读取最新草稿并保留输入');await flush();expect(get).toHaveBeenCalledExactlyOnceWith(id);expect(save).not.toHaveBeenCalled();
  const html=renderToStaticMarkup(display());
  for(const text of ['交互指令','补充知识精确引用','最新交互指令：remote instruction（虚构）','渠道：移动网页端','模型策略版本'])expect(html).toContain(text);
  expect(value(display(),'交互指令').props.value).toBe('Agent / Business 指令（虚构）');
  click(display(),'以最新草稿修订重新确认');expect(save).not.toHaveBeenCalled();click(display(),'保存交互与引用');await flush();
  expect(save).toHaveBeenCalledExactlyOnceWith(id,3,{...latest.configuration,instruction:'Agent / Business 指令（虚构）',channel_intent:['web','h5']});
  expect(latest).toEqual(latestBefore);
});

it('unknown interaction save remains locked until readback and explicit adoption while keeping local input', async () => {
  const save=vi.spyOn(assembly,'save').mockRejectedValueOnce(new DataError('network','unknown（虚构）')).mockResolvedValueOnce({...draft,revision:4});
  const get=vi.spyOn(assembly,'get').mockResolvedValue({...draft,revision:3});const node=editor();strictEffects();
  value(node,'交互指令').props.onChange({target:{value:'retained Agent input（虚构）'}});click(editor(),'保存交互与引用');await flush();
  expect(button(editor(),'保存交互与引用').props.disabled).toBe(true);expect(value(editor(),'交互指令').props.value).toBe('retained Agent input（虚构）');expect(save).toHaveBeenCalledOnce();
  expect(renderToStaticMarkup(editor())).toContain('保存结果待核查；不能重复提交');
  click(editor(),'读取最新草稿并保留输入');await flush();expect(get).toHaveBeenCalledExactlyOnceWith(id);expect(save).toHaveBeenCalledOnce();expect(button(editor(),'保存交互与引用').props.disabled).toBe(true);
  click(editor(),'以最新草稿修订重新确认');expect(button(editor(),'保存交互与引用').props.disabled).toBe(false);click(editor(),'保存交互与引用');await flush();
  expect(save).toHaveBeenCalledTimes(2);expect(save).toHaveBeenLastCalledWith(id,3,{...draft.configuration,instruction:'retained Agent input（虚构）'});
});

it('storage getter refusal stays visible and prevents TEST writes without crashing the page', async () => {
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, get: () => { throw new Error('SecurityError'); } });
  const request = vi.spyOn(client, 'request');
  let node: ReactNode; expect(() => { node = form(); }).not.toThrow();
  h.effects.forEach(effect => effect()); expect(button(node!, '确认提交智能体测试').props.disabled).toBe(true);
  click(node!, '确认提交智能体测试'); await flush(); expect(request).not.toHaveBeenCalled();
});

it('storage revocation while starting a new test reports an error and keeps the current evidence', async () => {
  const load = vi.spyOn(AgentTestPendingStore.prototype, 'load').mockReturnValue({ ...pending, claimId: id }); vi.spyOn(client, 'read').mockResolvedValue(evidence);
  form(); h.effects.forEach(effect => effect()); await flush(); load.mockImplementation(() => { throw new Error('storage unavailable'); });
  expect(() => click(form(), '开始新测试')).not.toThrow(); expect(h.navigate).not.toHaveBeenCalled();
  expect(elements(form()).find(element => element.type === AvailabilityPanel)!.props.result).toEqual(evidence);
});

it('manual claim refresh hydrates input and channel even when it supersedes the initial read', async () => {
  const late = deferred<AgentTestReadback>(); vi.spyOn(client, 'read').mockReturnValueOnce(late.promise).mockResolvedValueOnce(evidence);
  const node = form(id); h.effects.forEach(effect => effect()); click(node, '读取测试证据'); await flush();
  expect(value(form(id), '测试输入').props.value).toBe(evidence.claim.input); expect(value(form(id), '测试渠道').props.value).toBe(evidence.claim.channel);
});

it('storage cleanup failure after an initial definite refusal remains handled with original request retained', async () => {
  vi.spyOn(AgentTestPendingStore.prototype, 'prepare').mockResolvedValue(pending); vi.spyOn(AgentTestPendingStore.prototype, 'clear').mockImplementation(() => { throw new Error('storage denied'); });
  vi.spyOn(client, 'request').mockRejectedValue(new HttpResponseError(403, 'permission', 'denied'));
  const node = form(); h.effects.forEach(effect => effect()); value(node, '测试输入').props.onChange({ target: { value: 'original' } }); click(form(), '确认提交智能体测试'); await flush();
  expect(value(form(), '测试输入').props.value).toBe('original'); expect(button(form(), '核对同一测试申请')).toBeDefined();
});
