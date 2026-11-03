import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import type { RealKnowledgeRequirement, RealRequirementsWindow } from '../data/real-requirements';
import { Button } from '../ui/components';
import { RealRequirements, RealRequirementsView, requirementStateLabel, requirementsLocation, type RealRequirementsViewProps } from './RealRequirements';

const h = vi.hoisted(() => ({ slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[], generation: 1, location: '/resources/requirements', load: vi.fn(), navigate: vi.fn() }));
vi.mock('react', async original => ({ ...await original<typeof import('react')>(),
  useState: (initial: unknown) => {
    const index = h.cursor++;
    if (!(index in h.slots)) h.slots[index] = typeof initial === 'function' ? initial() : initial;
    return [h.slots[index], (value: unknown) => { h.slots[index] = typeof value === 'function' ? value(h.slots[index]) : value; }];
  },
  useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); },
  useSyncExternalStore: (_subscribe: unknown, snapshot: () => unknown) => snapshot(),
}));
vi.mock('../data/access', () => ({ accessToken: { subscribe: vi.fn(), snapshot: () => h.generation } }));
vi.mock('../data/real-requirements', async original => {
  const actual = await original<typeof import('../data/real-requirements')>();
  return { ...actual, realRequirements: { load: h.load } };
});
vi.mock('../ui/router', async original => ({ ...await original<typeof import('../ui/router')>(), useLocation: () => h.location, navigate: h.navigate }));

const businessId = 'a1100000-0000-4000-8000-000000000001', needId = 'a1100000-0000-4000-8000-000000000002';
const subjectId = 'a1100000-0000-4000-8000-000000000003';
function row(): RealKnowledgeRequirement {
  return { key: businessId + '/' + needId, id: needId, businessId, businessName: '来源业务', revision: 3, description: '作业指引', sourceNode: '审核节点', origin: 'blueprint_analysis', mandatory: true, confirmed: true, state: 'Missing Dependency', detail: '缺少验证版本', evidenceOrigin: 'authoritative', satisfied: false };
}
function windowData(requirement: RealKnowledgeRequirement = row()): RealRequirementsWindow {
  return { subjectId, offset: 0, limit: 20, businesses: [{ status: 'ok', businessId, businessName: requirement.businessName, revision: 3, requirements: [requirement] }] };
}
function props(overrides: Partial<RealRequirementsViewProps> = {}): RealRequirementsViewProps {
  return { data: windowData(), loading: false, query: '', unmet: false, selectedId: '', sourceBusinessId: '', offset: 0, binding: false, onQuery: vi.fn(), onUnmet: vi.fn(), onSource: vi.fn(), onSelect: vi.fn(), onOffset: vi.fn(), onReload: vi.fn(), ...overrides };
}
function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child) ? [child, ...elements(child.props.children as ReactNode)] : []);
}
function render(overrides: Partial<RealRequirementsViewProps> = {}) { return renderToStaticMarkup(<RealRequirementsView {...props(overrides)}/>); }
function component() { h.cursor = 0; h.effects = []; return RealRequirements({ tabs: <nav>真实资源导航</nav> }); }
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(done => { resolve = done; }); return { promise, resolve }; }
beforeEach(() => { h.slots = []; h.cursor = 0; h.effects = []; h.generation = 1; h.location = '/resources/requirements'; vi.clearAllMocks(); });

it('preserves the requirements structure, passed tabs, current-window metrics and provenance', () => {
  const html = render({ tabs: <nav>资源导航</nav> });
  for (const text of ['知识需求', '资源导航', 'resource-layout', 'requirement-metrics', '当前窗口需求', '来源业务', '审核节点', '修订 3', '需求本身已确认', '缺少依赖', '本页不支持知识验证与批量绑定']) expect(html).toContain(text);
  expect(html).toContain('/businesses/' + businessId + '/designer');
  expect(html).not.toContain('Mock/Hybrid'); expect(html).not.toContain('新增知识需求');
  expect(html).not.toContain('已满足（当前核验）');
});

it('keeps next-window navigation enabled for sparse and empty pages without claiming a total', () => {
  const p = props({ data: { ...windowData(), offset: 40, businesses: [] }, offset: 40 });
  const view = RealRequirementsView(p), html = renderToStaticMarkup(view);
  const next = elements(view).find(element => element.type === Button && element.props.children === '下一来源窗口');
  expect(next?.props.disabled).toBe(false); (next?.props.onClick as () => void)(); expect(p.onOffset).toHaveBeenCalledWith(60);
  expect(html).toContain('无全局总数'); expect(html).toContain('仅含当前读取范围'); expect(html).not.toContain('全部满足。');
});

it('shows denied sources and unknown metrics instead of pretending they have zero requirements', () => {
  const html = render({ data: { ...windowData(), businesses: [{ businessId, businessName: '受限来源', status: 'denied', message: '无权读取此业务（403）。' }] } });
  expect(html).toContain('403'); expect(html).toContain("以下来源读取失败，未计入指标。");
  expect(html).toContain('metric-value">—'); expect(html).not.toContain('metric-value">0'); expect(html).not.toContain('暂无数据');
});

it('displays partial source failure independently beside readable requirement rows', () => {
  const data = windowData(); data.businesses.push({ businessName: '失败来源', status: 'stale', message: '业务修订已变化' });
  const html = render({ data }); expect(html).toContain('作业指引'); expect(html).toContain('业务修订已变化'); expect(html).toContain("以下来源读取失败，未计入指标。");
});

it('retains bindings without asserting resource names or synthetic satisfaction', () => {
  const value = { ...row(), state: 'Ready', evidenceOrigin: 'synthetic' as const, binding: { resourceId: subjectId, version: 'v7' } };
  const html = render({ data: windowData(value), binding: true });
  expect(html).toContain('待真实证据核验'); expect(html).toContain(subjectId); expect(html).toContain('v7');
  expect(html).toContain('请进入所属业务绑定知识版本'); expect(html).not.toContain('已满足（当前核验）');
  expect(requirementStateLabel({ ...value, evidenceOrigin: 'authoritative', satisfied: true })).toBe('已满足（当前核验）');
});

it('never substitutes the first row for an unlocated explicit requirement', () => {
  const html = render({ selectedId: 'missing-need' });
  expect(html).toContain('当前窗口无法定位该需求'); expect(html).not.toContain('审核节点');
});

it('does not choose an ambiguous requirement ID copied across two parent businesses', () => {
  const data = windowData(), other = { ...row(), businessId: subjectId, key: subjectId + '/' + needId };
  data.businesses.push({ status: 'ok', businessId: subjectId, businessName: '其他来源', revision: 3, requirements: [other] });
  expect(render({ data, selectedId: needId })).toContain('当前窗口无法定位该需求');
});

it('separates loading/error from empty success and prevents unsafe arithmetic', () => {
  expect(render({ loading: true, data: undefined })).toContain('正在加载');
  expect(render({ error: '读取失败', data: undefined })).toContain('读取失败');
  const view = RealRequirementsView(props({ offset: Number.MAX_SAFE_INTEGER }));
  expect(elements(view).find(element => element.props.children === '下一来源窗口')?.props.disabled).toBe(true);
});

it('reads reactive business, selection, bind and detail locations without silently fixing bad offsets', () => {
  expect(requirementsLocation('/resources/requirements?business=' + businessId + '&selected=' + needId + '&offset=40')).toEqual({ businessId, selectedId: needId, offset: 40, binding: false });
  expect(requirementsLocation('/resources/requirements?bind=' + needId)).toMatchObject({ selectedId: needId, binding: true });
  expect(requirementsLocation('/resources/requirements/' + needId)).toMatchObject({ selectedId: needId });
  expect(requirementsLocation('/resources/requirements', needId)).toMatchObject({ selectedId: needId });
  expect(requirementsLocation('/resources/requirements?offset=-20').offset).toBeNaN();
});

it('drops an old location response and immediately removes its visible data during navigation', async () => {
  const old = deferred<RealRequirementsWindow>(), next = deferred<RealRequirementsWindow>();
  h.load.mockReturnValueOnce(old.promise).mockReturnValueOnce(next.promise);
  component(); const cleanup = h.effects[0]();
  h.location = '/resources/requirements?offset=20'; cleanup?.();
  expect(renderToStaticMarkup(component())).toContain('正在加载'); h.effects[0]();
  old.resolve(windowData()); await Promise.resolve();
  expect(renderToStaticMarkup(component())).not.toContain('作业指引');
  next.resolve({ ...windowData({ ...row(), description: '下一窗口需求' }), offset: 20 }); await Promise.resolve();
  expect(renderToStaticMarkup(component())).toContain('下一窗口需求');
  expect(h.load.mock.calls).toEqual([[0, undefined], [20, undefined]]);
});

it('discards pending and visible data after the session or policy generation changes', async () => {
  const pending = deferred<RealRequirementsWindow>(); h.load.mockReturnValue(pending.promise);
  component(); h.effects[0](); h.generation++;
  pending.resolve(windowData()); await Promise.resolve();
  const html = renderToStaticMarkup(component()); expect(html).toContain('正在加载'); expect(html).not.toContain('作业指引');
});
