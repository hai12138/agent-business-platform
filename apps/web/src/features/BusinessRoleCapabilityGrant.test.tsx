import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken, type PolicyInput } from '../data/access';
import { businessCapabilityInput, businessPolicyAdditionInput, businessRolePolicies, BusinessPolicyConflict, type BusinessPolicyReview, type BusinessPolicySubmission } from '../data/business-role-policy';
import { DataError, type RecordModel } from '../data/contracts';
import { Button, Checkbox, Field, Input, Modal, Select } from '../ui/components';
import { BusinessRoleCapabilityGrant, BusinessRolePolicySection } from './BusinessRoleCapabilityGrant';

const h = vi.hoisted(() => ({ capture: false, cursor: 0, refCursor: 0, effectCursor: 0, states: [] as unknown[], refs: [] as { current: unknown }[], effects: [] as (() => void | (() => void))[], cleanups: [] as (() => void)[], allowed: true, read: {} as Record<string, unknown> }));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return { ...actual,
    useState: (initial: unknown) => { if (!h.capture) return actual.useState(initial); const index = h.cursor++;
      if (!(index in h.states)) h.states[index] = typeof initial === 'function' ? initial() : initial;
      return [h.states[index], (next: unknown) => { h.states[index] = typeof next === 'function' ? next(h.states[index]) : next; }]; },
    useRef: (initial: unknown) => { if (!h.capture) return actual.useRef(initial); const index = h.refCursor++; return h.refs[index] ??= { current: initial }; },
    useCallback: (...args: Parameters<typeof actual.useCallback>) => h.capture ? args[0] : actual.useCallback(...args),
    useEffect: (...args: Parameters<typeof actual.useEffect>) => { if (!h.capture) return actual.useEffect(...args); const index = h.effectCursor++; if (!(index in h.effects)) h.effects[index] = args[0]; },
    useSyncExternalStore: (...args: Parameters<typeof actual.useSyncExternalStore>) => h.capture ? args[1]() : actual.useSyncExternalStore(...args),
  };
});
vi.mock('../ui/access', () => ({ useAccessGrant: () => h.allowed }));
vi.mock('./RuntimeInteraction', () => ({ useRuntimeRead: () => h.read }));
const id = (value: number) => '00000000-0000-4000-8000-' + String(value).padStart(12, '0');
const role: RecordModel = { id: id(1), name: '合成业务角色', description: '', module: 'business-roles', source: 'api', status: 'enabled', revision: 1, updatedAt: '', fields: {}, links: [] };
let base: BusinessPolicyReview;
let operation: BusinessPolicySubmission | undefined;
const close = vi.fn(), saved = vi.fn();
function view(section = false, selectedRole = role) {
  h.capture = true; h.cursor = 0; h.refCursor = 0; h.effectCursor = 0;
  try { return section ? BusinessRolePolicySection({ role: selectedRole }) : BusinessRoleCapabilityGrant({ role: selectedRole, onClose: close, onSaved: saved }); }
  finally { h.capture = false; }
}
function nodes(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child) ? [child, ...['children', 'footer', 'actions'].flatMap(key => nodes(child.props[key] as ReactNode))] : []);
}
function find<T>(tree: ReactNode, type: unknown, match: (props: T) => boolean = () => true): ReactElement<T> {
  const found = nodes(tree).find(node => node.type === type && match(node.props as T)); if (!found) throw new Error('Control missing'); return found as ReactElement<T>;
}
const button = (label: string) => find<Parameters<typeof Button>[0]>(view(), Button, props => props.children === label);
const tick = async () => { await new Promise(resolve => setTimeout(resolve, 0)); };
async function mount() { view(); for (const effect of h.effects) { const cleanup = effect(); if (cleanup) h.cleanups.push(cleanup); } await tick(); return view(); }
function choose(label: string, value: string) {
  const field = find<Parameters<typeof Field>[0]>(view(), Field, props => props.label === label);
  find<Parameters<typeof Select>[0]>(field, Select).props.onChange?.({ target: { value } } as ChangeEvent<HTMLSelectElement>);
}
function options(label: string) {
  const field = find<Parameters<typeof Field>[0]>(view(), Field, props => props.label === label);
  const select = find<Parameters<typeof Select>[0]>(field, Select);
  return { value: select.props.value, values: Children.toArray(select.props.children).filter(isValidElement<{ value: string }>).map(option => option.props.value) };
}
function fill() {
  choose('资源类型', 'business_capability'); choose('动作', 'query'); choose('数据范围', 'explicit_resources');
  for (const [label, value] of [['业务 ID', id(2)], ['业务版本 ID', id(3)], ['业务能力 ID', id(4)]]) {
    const field = find<Parameters<typeof Field>[0]>(view(), Field, props => props.label === label);
    find<Parameters<typeof Input>[0]>(field, Input).props.onChange?.({ target: { value } } as ChangeEvent<HTMLInputElement>);
  }
  button('预览权限变更').props.onClick?.({} as never);
  find<Parameters<typeof Checkbox>[0]>(view(), Checkbox).props.onChange?.({ target: { checked: true } } as ChangeEvent<HTMLInputElement>);
}
beforeEach(() => {
  h.capture = false; h.states = []; h.refs = []; h.effects = []; h.cleanups = []; h.allowed = true; h.read = {};
  close.mockClear(); saved.mockClear(); operation = undefined; accessToken.accept('synthetic-component', 60);
  base = { roleId: role.id, actorId: id(9), sessionGeneration: accessToken.sessionSnapshot(), snapshot: { policy_version: 7, policies: [{
    id: id(10), role_id: role.id, domain: 'business', resource_type: 'human_task', action: 'approve', effect: 'deny', scope: 'all', resource_ids: [], environment: 'TEST', business_id: id(2), business_version_id: id(3),
  }] }, catalog: [{ domain: 'business', resource_type: 'business_capability', action: 'query' }, { domain: 'business', resource_type: 'business_capability', action: 'action' }, { domain: 'business', resource_type: 'human_task', action: 'approve' }] };
  vi.spyOn(businessRolePolicies, 'load').mockResolvedValue(base);
  vi.spyOn(businessRolePolicies, 'operation').mockImplementation(() => operation);
});
afterEach(() => { h.cleanups.forEach(cleanup => cleanup()); vi.restoreAllMocks(); accessToken.clear(); });

it('shows the complete policy list in readonly role detail while hiding the write entry', () => {
  h.allowed = false; h.read = { data: base, loading: false, error: '', reload: vi.fn() };
  const html = renderToStaticMarkup(view(true));
  expect(html).toContain('当前业务角色策略'); expect(html).toContain('明确拒绝'); expect(html).toContain(id(3));
  expect(html).not.toContain('编辑业务权限'); expect(html).toContain('当前仅可读取策略');
});
it('starts unselected and offers only the bounded query/action catalog without losing inputs on same-Human renewal', async () => {
  await mount();
  expect(options('资源类型')).toEqual({ value: '', values: ['', 'business_capability'] });
  expect(options('动作')).toEqual({ value: '', values: [''] });
  choose('资源类型', 'business_capability');
  expect(options('动作')).toEqual({ value: '', values: ['', 'query', 'action'] });
  expect(options('数据范围')).toEqual({ value: '', values: [''] });
  fill(); accessToken.rotate('same-human-renewed', 60, accessToken.credentialSnapshot());
  expect(nodes(view()).filter(node => node.type === Input).map(node => node.props.value)).toEqual([id(2), id(3), id(4)]);
  expect(button('保存业务权限').props.disabled).toBe(false);
  accessToken.accept('different-human', 60);
  expect(nodes(view()).some(node => node.type === Input)).toBe(false);
  expect(renderToStaticMarkup(view())).toContain('原有输入和结果已隔离');
});
it('blocks every modal close entry while saving and cancels a preflight owner after unmount', async () => {
  await mount(); fill(); let resume!: () => void; let owner: (() => boolean) | undefined;
  vi.spyOn(businessRolePolicies, 'save').mockImplementation(async (_role, _review, _addition, current) => {
    owner = current; await new Promise<void>(resolve => { resume = resolve; });
    if (!current()) throw new DataError('permission', '页面已关闭'); return base.snapshot;
  });
  const before = view(); button('保存业务权限').props.onClick?.({} as never);
  const modal = find<Parameters<typeof Modal>[0]>(view(), Modal);
  expect(modal.props.dismissible).toBe(false); modal.props.onClose();
  find<Parameters<typeof Modal>[0]>(before, Modal).props.onClose(); expect(close).not.toHaveBeenCalled();
  expect(button('关闭').props.disabled).toBe(true);
  h.cleanups.forEach(cleanup => cleanup()); expect(owner?.()).toBe(false); resume(); await tick();
  expect(saved).not.toHaveBeenCalled();
});
it('keeps conflict drafts and requires an explicit latest-base choice plus a fresh preview', async () => {
  await mount(); fill();
  const latest = structuredClone(base); latest.snapshot.policy_version = 8; latest.snapshot.policies[0].effect = 'allow';
  vi.spyOn(businessRolePolicies, 'save').mockRejectedValue(new BusinessPolicyConflict(latest));
  button('保存业务权限').props.onClick?.({} as never); await tick();
  let html = renderToStaticMarkup(view());
  expect(html).toContain('原始策略'); expect(html).toContain('最新业务角色策略'); expect(button('保存业务权限').props.disabled).toBe(true);
  button('采用最新策略并保留新增草稿').props.onClick?.({} as never);
  expect(nodes(view()).filter(node => node.type === Input).map(node => node.props.value)).toEqual([id(2), id(3), id(4)]);
  expect(nodes(view()).some(node => node.type === Button && node.props.children === '保存业务权限')).toBe(false);
  button('预览权限变更').props.onClick?.({} as never);
  html = renderToStaticMarkup(view()); expect(html).toContain('原始策略 · 版本 8');
  expect(button('保存业务权限').props.disabled).toBe(true);
});
it('locks an unknown write, performs only explicit recovery and shows itemized saved results', async () => {
  await mount(); fill();
  const proposal: PolicyInput[] = businessRolePolicies.propose(base, businessCapabilityInput('query', id(2), id(3), id(4), base.catalog));
  const save = vi.spyOn(businessRolePolicies, 'save').mockImplementation(async () => {
    operation = { base, proposed: proposal, phase: 'unknown' }; throw new DataError('network', '保存结果待核实');
  });
  button('保存业务权限').props.onClick?.({} as never); await tick();
  expect(button('保存业务权限').props.disabled).toBe(true);
  expect(button('核实保存结果').props.disabled).toBe(false);
  const receipt = { policy_version: 8, policies: [] };
  const recover = vi.spyOn(businessRolePolicies, 'recover').mockResolvedValue(receipt);
  button('核实保存结果').props.onClick?.({} as never); await tick();
  expect(save).toHaveBeenCalledTimes(1); expect(recover).toHaveBeenCalledExactlyOnceWith(role, operation);
  const html = renderToStaticMarkup(view()); expect(html).toContain('已保留'); expect(html).toContain('已追加'); expect(html).toContain('业务权限逐项保存结果');
});
it('reopens an uncertain request as readonly even when the latest policy read is denied', async () => {
  operation = { base, proposed: businessRolePolicies.propose(base, businessCapabilityInput('query', id(2), id(3), id(4), base.catalog)), phase: 'unknown' };
  vi.mocked(businessRolePolicies.load).mockRejectedValue(new DataError('permission', '当前无权读取'));
  await mount();
  expect(button('保存业务权限').props.disabled).toBe(true);
  expect(button('核实保存结果').props.disabled).toBe(false);
  expect(nodes(view()).find(node => node.type === 'fieldset')?.props.disabled).toBe(true);
});

it('shows only approved catalog actions/scopes, never selects a scope or retains a hidden ID automatically', async () => {
  base.catalog.push(...(['read', 'claim', 'submit', 'complete', 'cancel', 'transfer'] as const).map(action => ({ domain: 'business' as const, resource_type: 'human_task', action })),
    ...(['read', 'execute', 'delete'] as const).map(action => ({ domain: 'business' as const, resource_type: 'business_resource', action })));
  await mount();
  expect(options('资源类型')).toEqual({ value: '', values: ['', 'business_capability', 'business_resource', 'human_task'] });
  fill(); choose('资源类型', 'human_task');
  expect(options('动作')).toEqual({ value: '', values: ['', 'read', 'claim', 'submit', 'complete', 'transfer'] });
  expect(nodes(view()).some(node => node.type === Button && node.props.children === '保存业务权限')).toBe(false);
  choose('动作', 'claim'); expect(options('数据范围')).toEqual({ value: '', values: ['', 'all', 'explicit_resources'] });
  choose('数据范围', 'explicit_resources');
  const field = find<Parameters<typeof Field>[0]>(view(), Field, props => props.label === '人工任务 ID');
  expect(find<Parameters<typeof Input>[0]>(field, Input).props.value).toBe('');
  find<Parameters<typeof Input>[0]>(field, Input).props.onChange?.({ target: { value: id(8) } } as ChangeEvent<HTMLInputElement>);
  choose('动作', 'submit'); expect(options('数据范围')).toEqual({ value: '', values: ['', 'self_owned'] });
  choose('动作', 'transfer'); expect(options('数据范围')).toEqual({ value: '', values: ['', 'self_owned'] });
  expect(renderToStaticMarkup(view())).toContain('转交');
  choose('数据范围', 'self_owned');
  expect(nodes(view()).filter(node => node.type === Input).map(node => node.props.value)).toEqual([id(2), id(3)]);
  button('预览权限变更').props.onClick?.({} as never);
  expect(renderToStaticMarkup(view())).toContain('任务办理条件');
  expect(button('保存业务权限').props.disabled).toBe(true);
  choose('资源类型', 'business_resource'); choose('动作', 'read');
  expect(options('数据范围').values).toEqual(['', 'self_owned', 'explicit_resources', 'all']);
  choose('动作', 'execute'); expect(options('数据范围')).toEqual({ value: '', values: ['', 'all'] });
  choose('数据范围', 'all'); expect(renderToStaticMarkup(view())).toContain("仅限所填业务与版本，仍须满足任务办理条件。");
});
it.each([['human_task', 'claim', 'all'], ['human_task', 'submit', 'self_owned'], ['human_task', 'transfer', 'self_owned'], ['business_resource', 'read', 'explicit_resources']])('confirms and submits exact %s/%s/%s with no default grant', async (resource, action, scope) => {
  base.catalog.push({ domain: 'business', resource_type: resource, action });
  await mount(); fill(); choose('资源类型', resource); choose('动作', action); choose('数据范围', scope);
  if (scope === 'explicit_resources') {
    const field = find<Parameters<typeof Field>[0]>(view(), Field, props => props.label === '业务实例 ID');
    find<Parameters<typeof Input>[0]>(field, Input).props.onChange?.({ target: { value: id(8) } } as ChangeEvent<HTMLInputElement>);
  }
  button('预览权限变更').props.onClick?.({} as never);
  expect(button('保存业务权限').props.disabled).toBe(true);
  find<Parameters<typeof Checkbox>[0]>(view(), Checkbox).props.onChange?.({ target: { checked: true } } as ChangeEvent<HTMLInputElement>);
  const save = vi.spyOn(businessRolePolicies, 'save').mockResolvedValue({ policy_version: 8, policies: [] });
  button('保存业务权限').props.onClick?.({} as never); await tick();
  expect(save).toHaveBeenCalledExactlyOnceWith(role, base, businessPolicyAdditionInput(resource, action, scope, id(2), id(3), scope === 'explicit_resources' ? id(8) : '', base.catalog), expect.any(Function));
});

it('hydrates a digest-only pending after load and exposes no invented base rules or write control', async () => {
  vi.mocked(businessRolePolicies.load).mockImplementation(async () => {
    operation = { base: { ...base, snapshot: { policy_version: 7, policies: [] }, catalog: [] }, proposed: [], restored: true, phase: 'unknown' };
    throw new DataError('permission', '当前无权读取');
  });
  await mount();
  expect(renderToStaticMarkup(view())).toContain('未保存原规则正文与普通草稿');
  expect(nodes(view()).some(node => node.type === Input)).toBe(false);
  expect(nodes(view()).some(node => node.type === Button && node.props.children === '保存业务权限')).toBe(false);
  expect(button('核实保存结果').props.disabled).toBe(false);
});
it('keeps a readonly pending request entry when the role policy GET is denied', () => {
  operation = { base, proposed: [], restored: true, phase: 'unknown' };
  h.allowed = false; h.read = { error: '读取 403', loading: false, reload: vi.fn() };
  expect(renderToStaticMarkup(view(true))).toContain('查看原保存请求');
  expect(renderToStaticMarkup(view(true))).not.toContain('编辑业务权限');
});

it('does not synchronously read a real pending journal while a preview role is displayed', () => {
  h.read = { loading: true, error: '', reload: vi.fn() };
  vi.mocked(businessRolePolicies.operation).mockImplementation(() => { throw new Error('Real pending must not be queried for preview data'); });
  const previewRole = { ...role, source: 'mock' as const };
  expect(() => renderToStaticMarkup(view(true, previewRole))).not.toThrow();
  expect(businessRolePolicies.operation).not.toHaveBeenCalled();
  expect(renderToStaticMarkup(view(true, previewRole))).not.toContain('查看原保存请求');
});
