import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { accessToken, type PolicyInput } from '../data/access';
import { businessCapabilityInput, businessRolePolicies, BusinessPolicyConflict, type BusinessPolicyReview, type BusinessPolicySubmission } from '../data/business-role-policy';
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
function view(section = false) {
  h.capture = true; h.cursor = 0; h.refCursor = 0; h.effectCursor = 0;
  try { return section ? BusinessRolePolicySection({ role }) : BusinessRoleCapabilityGrant({ role, onClose: close, onSaved: saved }); }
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
function fill() {
  find<Parameters<typeof Select>[0]>(view(), Select).props.onChange?.({ target: { value: 'query' } } as ChangeEvent<HTMLSelectElement>);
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
  base = { roleId: role.id, sessionGeneration: accessToken.sessionSnapshot(), snapshot: { policy_version: 7, policies: [{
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
  expect(html).not.toContain('编辑业务能力权限'); expect(html).toContain('当前仅可读取策略');
});
it('starts unselected and offers only the bounded query/action catalog without losing inputs on same-Human renewal', async () => {
  await mount();
  const select = find<Parameters<typeof Select>[0]>(view(), Select);
  expect(select.props.value).toBe('');
  expect(Children.toArray(select.props.children).filter(isValidElement<{ value: string }>).map(option => option.props.value)).toEqual(['', 'query', 'action']);
  fill(); accessToken.rotate('same-human-renewed', 60, accessToken.credentialSnapshot());
  expect(nodes(view()).filter(node => node.type === Input).map(node => node.props.value)).toEqual([id(2), id(3), id(4)]);
  expect(button('保存能力权限').props.disabled).toBe(false);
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
  const before = view(); button('保存能力权限').props.onClick?.({} as never);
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
  button('保存能力权限').props.onClick?.({} as never); await tick();
  let html = renderToStaticMarkup(view());
  expect(html).toContain('原始策略'); expect(html).toContain('最新业务角色策略'); expect(button('保存能力权限').props.disabled).toBe(true);
  button('采用最新策略并保留新增草稿').props.onClick?.({} as never);
  expect(nodes(view()).filter(node => node.type === Input).map(node => node.props.value)).toEqual([id(2), id(3), id(4)]);
  expect(nodes(view()).some(node => node.type === Button && node.props.children === '保存能力权限')).toBe(false);
  button('预览权限变更').props.onClick?.({} as never);
  html = renderToStaticMarkup(view()); expect(html).toContain('原始策略 · 版本 8');
  expect(button('保存能力权限').props.disabled).toBe(true);
});
it('locks an unknown write, performs only explicit recovery and shows itemized saved results', async () => {
  await mount(); fill();
  const proposal: PolicyInput[] = businessRolePolicies.propose(base, businessCapabilityInput('query', id(2), id(3), id(4), base.catalog));
  const save = vi.spyOn(businessRolePolicies, 'save').mockImplementation(async () => {
    operation = { base, proposed: proposal, phase: 'unknown' }; throw new DataError('network', '保存结果待核实');
  });
  button('保存能力权限').props.onClick?.({} as never); await tick();
  expect(button('保存能力权限').props.disabled).toBe(true);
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
  expect(button('保存能力权限').props.disabled).toBe(true);
  expect(button('核实保存结果').props.disabled).toBe(false);
  expect(nodes(view()).find(node => node.type === 'fieldset')?.props.disabled).toBe(true);
});
