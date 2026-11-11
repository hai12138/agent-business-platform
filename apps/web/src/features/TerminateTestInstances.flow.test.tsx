import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { HttpResponseError } from '../data/contracts';
import { TERMINATE_FORBIDDEN } from '../data/runtime-terminate';
import { Alert, Button, Checkbox, Table, Textarea } from '../ui/components';
import { ProgressBlock } from '../ui/Progress';
import { TerminateTestInstance, UnfinishedTestInstances } from './TerminateTestInstances';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[],
  request: vi.fn(), receipt: vi.fn(), instances: vi.fn(),
}));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = h.cursor++;
      if (!(index in h.slots)) h.slots[index] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
      return [h.slots[index], (value: unknown) => { h.slots[index] = typeof value === 'function' ? (value as (old: unknown) => unknown)(h.slots[index]) : value; }];
    },
    useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); },
  };
});
vi.mock('../data/service', () => ({ platform: { http: { request: (...args: unknown[]) => h.request(...args) } } }));
vi.mock('../data/runtime-client', () => ({ runtimeClient: { repository: { receipt: (...args: unknown[]) => h.receipt(...args) }, instances: (...args: unknown[]) => h.instances(...args) } }));
vi.mock('./runtime-labels', () => ({ runtimeLabel: (value: string) => value }));

type Props = Record<string, unknown>;
function elements(node: ReactNode): ReactElement<Props>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Props>(child)
    ? [child, ...['children', 'footer'].flatMap(key => elements(child.props[key] as ReactNode))] : []);
}
const flush = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
const press = (tree: ReactNode, label: string) => {
  const found = elements(tree).find(item => item.type === Button && Children.toArray(item.props.children as ReactNode).join('') === label);
  if (!found) throw new Error('button missing: ' + label);
  return found;
};
const row = (id: string, state = 'running') => ({ id, version_id: 'v'.repeat(8) + id, workflow_state: state, revision: 2, updated_at: '2026-11-11T00:00:00Z' });

beforeEach(() => {
  h.slots = []; h.cursor = 0; h.effects = [];
  h.request.mockReset(); h.receipt.mockReset(); h.instances.mockReset();
  h.receipt.mockResolvedValue({ state: 'succeeded' });
  vi.stubGlobal('crypto', { randomUUID: () => 'uuid' });
});

describe('single instance dialog', () => {
  const render = (instance: Props) => { h.cursor = 0; return TerminateTestInstance({ instance, onDone: h.slots.length ? undefined : undefined } as never); };

  it('is not offered for ended instances', () => {
    expect(render({ id: 'i1', revision: 1, workflow_state: 'completed' })).toBeNull();
  });

  it('needs a reason and a confirmation, then terminates and closes', async () => {
    const instance = { id: 'abcdef12-0000', revision: 4, workflow_state: 'running' };
    let tree = render(instance);
    (press(tree, '终止测试流程').props.onClick as () => void)();
    tree = render(instance);
    const dialogElement = elements(tree).find(item => typeof item.type === 'function' && item.props.title === '终止测试流程')!;
    const open = () => { h.cursor = 100; return (dialogElement.type as (props: Props) => ReactNode)(dialogElement.props); };
    let view = open();
    expect(press(view, '确认终止').props.disabled).toBe(true);
    (elements(view).find(item => item.type === Textarea)!.props.onChange as (event: unknown) => void)({ target: { value: '卡住' } });
    view = open();
    expect(press(view, '确认终止').props.disabled).toBe(true);
    (elements(view).find(item => item.type === Checkbox)!.props.onChange as (event: unknown) => void)({ target: { checked: true } });
    view = open();
    expect(press(view, '确认终止').props.disabled).toBe(false);
    h.request.mockResolvedValue({ id: 'cmd-1' });
    (dialogElement.props.onConfirm as (reason: string) => void)('卡住');
    await flush();
    expect(h.request).toHaveBeenCalledWith('/business-instances/abcdef12-0000/terminate', 'POST', expect.objectContaining({ expected_revision: 4, reason: '卡住' }));
  });

  it('shows the permission sentence on 403', async () => {
    const instance = { id: 'i1', revision: 1, workflow_state: 'running' };
    let tree = render(instance);
    (press(tree, '终止测试流程').props.onClick as () => void)();
    tree = render(instance);
    const dialogElement = elements(tree).find(item => typeof item.type === 'function' && item.props.title === '终止测试流程')!;
    h.request.mockRejectedValue(new HttpResponseError(403, 'permission', 'x'));
    (dialogElement.props.onConfirm as (reason: string) => void)('原因');
    await flush();
    tree = render(instance);
    expect(elements(tree).find(item => typeof item.type === 'function' && item.props.title === '终止测试流程')).toBeUndefined();
    expect(elements(tree).some(item => item.type === Alert && item.props.children === TERMINATE_FORBIDDEN)).toBe(true);
  });

  it('closes the dialog at once, shows 终止中… and a progress block while it runs in the background', async () => {
    const instance = { id: 'i1', revision: 1, workflow_state: 'running' };
    let tree = render(instance);
    (press(tree, '终止测试流程').props.onClick as () => void)();
    tree = render(instance);
    const dialogElement = elements(tree).find(item => typeof item.type === 'function' && item.props.title === '终止测试流程')!;
    let release: () => void = () => undefined;
    h.request.mockImplementation(() => new Promise(resolve => { release = () => resolve({ id: 'cmd' }); }));
    (dialogElement.props.onConfirm as (reason: string) => void)('原因');
    await flush();
    tree = render(instance);
    expect(elements(tree).find(item => typeof item.type === 'function' && item.props.title === '终止测试流程')).toBeUndefined();
    expect(press(tree, '终止中…').props.busy).toBe(true);
    const progress = elements(tree).find(item => item.type === ProgressBlock)!;
    expect(progress.props).toMatchObject({ stage: '终止测试流程', done: 0, total: 1 });
    release();
    await flush();
    expect(press(render(instance), '终止测试流程').props.busy).toBe(false);
  });
});

describe('unfinished instances card', () => {
  async function mount() {
    const render = () => { h.cursor = 0; h.effects = []; return UnfinishedTestInstances({ businessId: 'b1' }); };
    render(); h.effects.forEach(effect => effect()); await flush();
    return render;
  }

  it('lists the newest instance first', async () => {
    h.instances.mockResolvedValue([
      { ...row('1'), updated_at: '2026-11-11T01:00:00Z' }, { ...row('2'), updated_at: '2026-11-11T09:00:00Z' }, { ...row('3'), updated_at: '2026-11-10T09:00:00Z' },
    ]);
    const render = await mount();
    const table = elements(render()).find(item => item.type === Table)!;
    expect((table.props.rows as { id: string }[]).map(item => item.id)).toEqual(['2', '1', '3']);
    const time = (table.props.columns as { key: string; render: (row: unknown) => unknown }[]).find(column => column.key === 'updated')!;
    expect(time.render({ updated_at: '2026-11-11T08:54:17.5Z' })).toBe('2026-11-11 16:54:17');
  });

  it('lists only non-ended instances', async () => {
    h.instances.mockResolvedValue([row('1'), row('2', 'completed'), row('3', 'intervention_required'), row('4', 'cancelled')]);
    const render = await mount();
    const table = elements(render()).find(item => item.type === Table)!;
    expect((table.props.rows as { id: string }[]).map(item => item.id)).toEqual(['1', '3']);
  });

  it('terminates sequentially with per-row results and retries only the failed rows', async () => {
    h.instances.mockResolvedValue([row('1'), row('2'), row('3')]);
    const render = await mount();
    (press(render(), '全部终止').props.onClick as () => void)();
    const dialogElement = () => elements(render()).find(item => typeof item.type === 'function' && item.props.title === '全部终止')!;
    const order: string[] = [];
    h.request.mockImplementation(async (path: string) => {
      order.push(path);
      if (path.includes('/2/')) throw new HttpResponseError(409, 'conflict', 'x', 'instance_already_ended');
      return { id: 'cmd-' + path };
    });
    (dialogElement().props.onConfirm as (reason: string) => void)('批量原因');
    await flush();
    expect(order).toEqual(['/business-instances/1/terminate', '/business-instances/2/terminate', '/business-instances/3/terminate']);
    const results = (elements(render()).find(item => item.type === Table)!.props.columns as { key: string; render: (row: unknown) => ReactNode }[]).find(column => column.key === 'result')!;
    expect(['1', '2', '3'].map(id => results.render(row(id)))).toEqual(['已终止', '该测试流程已经结束', '已终止']);
    expect(press(render(), '重试失败项')).toBeDefined();
    order.length = 0;
    h.request.mockImplementation(async (path: string) => { order.push(path); return { id: 'cmd' }; });
    (press(render(), '重试失败项').props.onClick as () => void)();
    (dialogElement().props.onConfirm as (reason: string) => void)('再试');
    await flush();
    expect(order).toEqual(['/business-instances/2/terminate']);
    expect(Alert).toBeDefined();
  });

  it('closes the reason dialog at once and shows per-row 终止中…/排队中 plus overall progress while it runs', async () => {
    h.instances.mockResolvedValue([row('1'), row('2'), row('3')]);
    const render = await mount();
    (press(render(), '全部终止').props.onClick as () => void)();
    const dialogElement = () => elements(render()).find(item => typeof item.type === 'function' && item.props.title === '全部终止');
    const releases: (() => void)[] = [];
    h.request.mockImplementation(() => new Promise(resolve => { releases.push(() => resolve({ id: 'cmd' })); }));
    (dialogElement()!.props.onConfirm as (reason: string) => void)('批量原因');
    await flush();
    expect(dialogElement()).toBeUndefined();
    const progress = () => elements(render()).find(item => item.type === ProgressBlock)!;
    expect(progress().props).toMatchObject({ stage: '终止测试流程', done: 0, total: 3 });
    const cell = (id: string) => ((elements(render()).find(item => item.type === Table)!.props.columns as { key: string; render: (row: unknown) => ReactNode }[]).find(column => column.key === 'result')!.render(row(id)));
    const text = (node: ReactNode) => JSON.stringify(node);
    expect(text(cell('1'))).toContain('终止中…');
    expect(text(cell('2'))).toContain('排队中');
    expect(text(cell('1'))).toContain('spinner');
    releases[0]();
    await flush();
    expect(progress().props).toMatchObject({ done: 1, total: 3 });
    expect(cell('1')).toBe('已终止');
    expect(text(cell('2'))).toContain('终止中…');
    expect(press(render(), '全部终止').props.disabled).toBe(true);
    releases[1](); await flush();
    releases[2](); await flush();
    expect(elements(render()).find(item => item.type === ProgressBlock)).toBeUndefined();
  });
});
