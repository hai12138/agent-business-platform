import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { HttpResponseError } from '../data/contracts';
import { runtimeClient } from '../data/runtime-client';
import { RuntimeRepository, RuntimeService } from '../data/workflow-runtime';
import type { RuntimeCommand, RuntimeStart } from '../data/workflow-runtime-contract';
import { Button, Checkbox } from '../ui/components';
import { Link } from '../ui/router';
import { CommandReceipt, RuntimeFields } from './RuntimeInteraction';
import { RealRuntimeTest } from './RealRuntimeTest';

const h = vi.hoisted(() => ({
  capture: false, cursor: 0, slots: [] as unknown[], generation: 1,
  read: { data: undefined as unknown, loading: false, error: undefined as string | undefined, reload: vi.fn() },
}));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return { ...actual,
    useState: (initial: unknown) => {
      if (!h.capture) return actual.useState(initial);
      const index = h.cursor++;
      if (!(index in h.slots)) h.slots[index] = typeof initial === 'function' ? initial() : initial;
      return [h.slots[index], (value: unknown) => { h.slots[index] = typeof value === 'function' ? value(h.slots[index]) : value; }];
    },
    useRef: (initial: unknown) => {
      if (!h.capture) return actual.useRef(initial);
      const index = h.cursor++;
      if (!(index in h.slots)) h.slots[index] = { current: initial };
      return h.slots[index];
    },
    useCallback: (callback: (...args: unknown[]) => unknown, deps: unknown[]) => h.capture ? callback : actual.useCallback(callback, deps),
    // the mount flag effect has nothing to observe in a captured render
    useEffect: (effect: () => void, deps?: unknown[]) => { if (!h.capture) actual.useEffect(effect, deps); },
    useSyncExternalStore: (...args: Parameters<typeof actual.useSyncExternalStore>) => h.capture ? args[1]() : actual.useSyncExternalStore(...args),
  };
});
vi.mock('../data/access', async original => {
  const actual = await original<typeof import('../data/access')>();
  return { ...actual, accessToken: { ...actual.accessToken, snapshot: () => h.generation } };
});
vi.mock('./RuntimeInteraction', async original => ({ ...await original<typeof import('./RuntimeInteraction')>(), useRuntimeRead: () => h.read }));

// Fictional IDs and user-defined strings; no network or live identity is used.
const deploymentId = 'a5c00000-0000-4000-8000-000000000001';
const businessId = 'a5c00000-0000-4000-8000-000000000002';
const versionId = 'a5c00000-0000-4000-8000-000000000003';
const commandId = 'a5c00000-0000-4000-8000-000000000004';
const instanceId = 'a5c00000-0000-4000-8000-000000000005';
const fieldId = 'OriginalField';
const view: RuntimeStart = {
  deployment: { id: deploymentId, business_id: businessId, version_id: versionId, business_name: 'Runtime TEST Business（虚构）', environment: 'TEST', ready: true },
  fields: [{ id: fieldId, label: 'Original TEST Field（虚构）', section: 'Original Section（虚构）', field_type: 'text', required: true, readonly: false,
    validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, value: 'Original value（虚构）' }],
  sources: ['api', 'admin_test'], confirmation: true,
};
const receipt: RuntimeCommand = {
  id: commandId, target_id: instanceId, business_id: businessId, version_id: versionId, actor_id: businessId,
  kind: 'start', key: 'replaced-by-original-request-key', request_hash: 'a'.repeat(64), state: 'pending', revision: 1,
  error_code: null, trace_id: commandId, created_at: '2026-10-18T00:00:00Z', updated_at: '2026-10-18T00:00:00Z', failure: null,
};
type Component = (props: Record<string, unknown>) => ReactNode;
function capture(render: () => ReactNode) {
  h.capture = true; h.cursor = 0;
  try { return render(); } finally { h.capture = false; }
}
function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child)
    ? [child, ...['children', 'actions'].flatMap(key => elements(child.props[key] as ReactNode))] : []);
}
function find<T>(node: ReactNode, type: unknown): ReactElement<T> {
  const element = elements(node).find(item => item.type === type);
  if (!element) throw new Error('Expected component missing');
  return element as ReactElement<T>;
}
function form(initial: RuntimeStart = view) {
  h.read.data = [initial.deployment];
  const page = capture(RealRuntimeTest);
  const selection = elements(page).find(element => typeof element.type === 'function' && element.type.name === 'StartSelection');
  if (!selection) throw new Error('Expected start selection missing');
  h.read.data = initial;
  const start = capture(() => (selection.type as Component)(selection.props)) as ReactElement<Record<string, unknown>>;
  h.slots = [];
  return () => capture(() => (start.type as Component)(start.props));
}
function confirm(tree: ReactNode) {
  find<Parameters<typeof Checkbox>[0]>(tree, Checkbox).props.onChange?.({ target: { checked: true } } as ChangeEvent<HTMLInputElement>);
}
function edit(tree: ReactNode, value: string) {
  find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields).props.onChange?.(fieldId, value);
}
function submit(tree: ReactNode) { find<Parameters<typeof Button>[0]>(tree, Button).props.onClick?.({} as never); }
async function settle() { for (let i = 0; i < 12; i++) await Promise.resolve(); }
function service() {
  const request = vi.fn<(path: string, method?: string, body?: unknown) => Promise<unknown>>();
  request.mockImplementation(async (_path, method, body) => method === 'POST'
    ? { ...receipt, key: (body as { idempotency_key: string }).idempotency_key }
    : { ...receipt, state: 'outcome_unknown' });
  const runtime = new RuntimeService(new RuntimeRepository({ request }));
  const prepare = vi.spyOn(runtimeClient, 'prepareStart').mockImplementation((...args) => runtime.prepareStart(...args));
  return { request, prepare };
}
beforeEach(() => { h.capture = false; h.cursor = 0; h.slots = []; h.generation = 1; h.read.data = undefined; h.read.error = undefined; h.read.loading = false; h.read.reload.mockClear(); });
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

it('localizes the test environment and production gate explanations without adding routes or actions', () => {
  h.read.data = [];
  const tree = capture(RealRuntimeTest), html = renderToStaticMarkup(tree);
  for (const text of ['工作流调试', '部署列表', '暂无可见部署', '调试区', '请选择部署', '将启动一张测试实例。', '生产就绪检查', '调试区']) expect(html).toContain(text);
  expect(find<Parameters<typeof Link>[0]>(tree, Link).props.href).toBe('/runtime');
  expect(html).toContain('未评估');
  expect(html).toContain("将启动一张测试实例。");
  expect(elements(tree).filter(element => element.type === Button)).toHaveLength(1);
  find<Parameters<typeof Button>[0]>(tree, Button).props.onClick?.({} as never);
  expect(h.read.reload).toHaveBeenCalledOnce();
});

it('localizes confirmation while retaining the exact deployment, version, and custom field text', () => {
  const before = structuredClone(view), render = form(), tree = render(), html = renderToStaticMarkup(tree);
  expect(html).toContain('真实平台与工作流');
  expect(find<Parameters<typeof Checkbox>[0]>(tree, Checkbox).props.label).toBe('确认以当前身份启动该固定版本');
  expect(html).toContain('Runtime TEST Business（虚构）');
  expect(html).toContain('Original TEST Field（虚构）');
  expect(html).toContain('固定版本 ' + versionId);
  expect(find<Parameters<typeof Button>[0]>(tree, Button).props.disabled).toBe(true);
  expect(find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields).props.fields).toBe(view.fields);
  expect(view).toEqual(before);
});

it.each(['unconfirmed', 'not-ready', 'missing-admin-source'])('preserves the %s service guard without writing', async guard => {
  const { request } = service(), initial = structuredClone(view);
  if (guard === 'not-ready') initial.deployment.ready = false;
  if (guard === 'missing-admin-source') initial.sources = ['api'];
  const render = form(initial); render();
  if (guard !== 'unconfirmed') confirm(render());
  submit(render()); await settle();
  expect(request).not.toHaveBeenCalled();
  expect(find<Parameters<typeof CommandReceipt>[0]>(render(), CommandReceipt).props.receipt).toBeUndefined();
});

it('submits one confirmed immutable payload and uses only receipt reads until the original target succeeds', async () => {
  const { request, prepare } = service();
  let resolveWrite!: (value: unknown) => void;
  request.mockImplementationOnce(() => new Promise(resolve => { resolveWrite = resolve; }));
  vi.useFakeTimers();
  const before = structuredClone(view), render = form(); edit(render(), 'Entered value（虚构）'); confirm(render());
  const ready = render(); submit(ready); submit(ready);
  const locked = render();
  expect(request).toHaveBeenCalledTimes(1);
  expect(prepare).toHaveBeenCalledExactlyOnceWith(view, { [fieldId]: 'Entered value（虚构）' }, true);
  expect(find<Parameters<typeof RuntimeFields>[0]>(locked, RuntimeFields).props.disabled).toBe(true);
  expect(find<Parameters<typeof Checkbox>[0]>(locked, Checkbox).props.disabled).toBe(true);
  expect(find<Parameters<typeof Button>[0]>(locked, Button).props.busy).toBe(true);
  const body = request.mock.calls[0][2] as { idempotency_key: string };
  expect(request.mock.calls[0]).toEqual(['/business-instances', 'POST', {
    deployment_id: deploymentId, source: 'admin_test', idempotency_key: expect.any(String), fields: { [fieldId]: 'Entered value（虚构）' },
  }]);
  resolveWrite({ ...receipt, key: body.idempotency_key }); await settle();
  expect(find<Parameters<typeof CommandReceipt>[0]>(render(), CommandReceipt).props.receipt).toMatchObject({ id: commandId, version_id: versionId, state: 'pending' });
  expect(elements(render()).some(element => element.type === Link)).toBe(false);
  // a pending start is read automatically; no manual button while it is being followed
  expect(find<Parameters<typeof CommandReceipt>[0]>(render(), CommandReceipt).props).toMatchObject({ waiting: true, onRefresh: undefined });
  await vi.advanceTimersByTimeAsync(500);
  expect(request.mock.calls[1]).toEqual(['/runtime-commands/' + commandId]);
  expect(find<Parameters<typeof CommandReceipt>[0]>(render(), CommandReceipt).props.receipt?.state).toBe('outcome_unknown');
  submit(render()); await settle(); expect(request).toHaveBeenCalledTimes(2);
  request.mockResolvedValueOnce({ ...receipt, key: body.idempotency_key, state: 'succeeded' });
  find<Parameters<typeof CommandReceipt>[0]>(render(), CommandReceipt).props.onRefresh?.(); await settle();
  expect(request.mock.calls[2]).toEqual(['/runtime-commands/' + commandId]);
  expect(find<Parameters<typeof Link>[0]>(render(), Link).props.href).toBe('/runtime/' + instanceId);
  expect(find<Parameters<typeof Button>[0]>(render(), Button).props.disabled).toBe(true);
  expect(view).toEqual(before);
});

it.each([400, 422])('retains inputs after HTTP %s and requires a fresh explicit confirmation for correction', async status => {
  const { request } = service(), failure = new HttpResponseError(status, 'validation', '原输入需要修正（虚构）');
  request.mockRejectedValueOnce(failure);
  const render = form(); edit(render(), 'First value（虚构）'); confirm(render()); submit(render()); await settle();
  let tree = render();
  expect(find<Parameters<typeof Checkbox>[0]>(tree, Checkbox).props.checked).toBe(false);
  expect(find<Parameters<typeof Button>[0]>(tree, Button).props.disabled).toBe(true);
  expect(find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields).props).toMatchObject({ values: { [fieldId]: 'First value（虚构）' }, disabled: false });
  expect(find<Parameters<typeof CommandReceipt>[0]>(tree, CommandReceipt).props.error).toContain('输入已保留，请修正后重新确认。');
  expect(failure.status).toBe(status); expect(failure.message).toBe('原输入需要修正（虚构）');
  edit(tree, 'Corrected value（虚构）'); tree = render(); confirm(tree); submit(render()); await settle();
  expect(request).toHaveBeenCalledTimes(2);
  expect(request.mock.calls[1][2]).toMatchObject({ fields: { [fieldId]: 'Corrected value（虚构）' }, deployment_id: deploymentId });
});

it.each([new Error('Lost response（虚构）'), new HttpResponseError(409, 'conflict', 'Command conflict（虚构）')])('keeps an unreceipted %s locked without replay or automatic refresh', async failure => {
  const { request } = service(); request.mockRejectedValueOnce(failure);
  const render = form(); edit(render(), 'Retained value（虚构）'); confirm(render()); submit(render()); await settle();
  const tree = render();
  expect(find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields).props).toMatchObject({ values: { [fieldId]: 'Retained value（虚构）' }, disabled: true });
  expect(find<Parameters<typeof Checkbox>[0]>(tree, Checkbox).props.disabled).toBe(true);
  expect(find<Parameters<typeof Button>[0]>(tree, Button).props.disabled).toBe(true);
  expect(find<Parameters<typeof CommandReceipt>[0]>(tree, CommandReceipt).props).toMatchObject({ receipt: undefined, onRefresh: undefined });
  expect(find<Parameters<typeof CommandReceipt>[0]>(tree, CommandReceipt).props.error).toContain('未取得回执时先核对服务端命令，不要重复发起。');
  submit(tree); await settle(); expect(request).toHaveBeenCalledTimes(1);
});

it('blocks a previously confirmed form after the identity generation changes', async () => {
  const { request, prepare } = service(), render = form(); edit(render(), 'Unsubmitted value（虚构）'); confirm(render());
  h.generation++;
  const tree = render();
  expect(renderToStaticMarkup(tree)).toContain('会话已变化，请重新选择部署并核对身份；本次输入未提交。');
  expect(find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields).props.disabled).toBe(true);
  expect(find<Parameters<typeof Checkbox>[0]>(tree, Checkbox).props.disabled).toBe(true);
  expect(find<Parameters<typeof Button>[0]>(tree, Button).props.disabled).toBe(true);
  submit(tree); await settle(); expect(prepare).not.toHaveBeenCalled(); expect(request).not.toHaveBeenCalled();
});
