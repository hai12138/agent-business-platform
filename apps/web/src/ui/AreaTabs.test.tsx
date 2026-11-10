import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, expect, it, vi } from 'vitest';
import { AreaTabs } from './AreaTabs';
import { Tabs } from './components';

const h = vi.hoisted(() => ({ location: '/dashboard', navigate: vi.fn() }));
vi.mock('./router', async original => ({ ...await original<typeof import('./router')>(), useLocation: () => h.location, navigate: h.navigate }));

function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child) ? [child, ...elements(child.props.children as ReactNode)] : []);
}
function rows() { return elements(AreaTabs()).filter(row => row.type === Tabs); }
function labels(row: ReactElement<Record<string, unknown>>) { return (row.props.tabs as { id: string; label: string }[]).map(tab => [tab.id, tab.label]); }

beforeEach(() => { h.location = '/dashboard'; vi.clearAllMocks(); });

it('renders resource level-1 groups and the active level-2 destination', () => {
  h.location = '/resources/knowledge';
  const found = rows();
  expect(found).toHaveLength(2);
  expect(labels(found[0])).toEqual([['/resources/knowledge', '知识库'], ['/resources/data-sources', '数据源'], ['/resources/data-sources?type=rest', 'API 接口']]);
  expect(found[0].props.value).toBe('/resources/knowledge');
  expect(found[0].props.revealSelection).toBe(true);
  expect(labels(found[1])).toEqual([['/resources/knowledge', '知识库'], ['/resources/retrieval', '检索测试'], ['/resources/requirements', '知识需求']]);
  expect(found[1].props.value).toBe('/resources/knowledge');
});

it('keeps the parent group active on a nested resource destination', () => {
  h.location = '/resources/retrieval';
  const found = rows();
  expect(found).toHaveLength(2);
  expect(found[0].props.value).toBe('/resources/knowledge');
  expect(found[1].props.value).toBe('/resources/retrieval');
});

it('selects the API tab without a level-2 row for the REST data-source query', () => {
  h.location = '/resources/data-sources?type=rest';
  const found = rows();
  expect(found).toHaveLength(1);
  expect(found[0].props.value).toBe('/resources/data-sources?type=rest');
  expect(labels(found[0])).toContainEqual(['/resources/data-sources?type=rest', 'API 接口']);
});

it('groups capability detail under 数据源 › 能力与契约', () => {
  h.location = '/resources/capabilities/capability-id';
  const found = rows();
  expect(found).toHaveLength(2);
  expect(found[0].props.value).toBe('/resources/data-sources');
  expect(found[1].props.value).toBe('/resources/capabilities');
});

it('renders release and runtime groups with the matching level-2 tab', () => {
  h.location = '/releases/versions';
  let found = rows();
  expect(found).toHaveLength(2);
  expect(found[0].props.value).toBe('/releases');
  expect(found[1].props.value).toBe('/releases/versions');
  h.location = '/runtime/instance-id';
  found = rows();
  expect(found).toHaveLength(2);
  expect(labels(found[0])).toEqual([['/releases', '发布管理'], ['/runtime', '运行监控']]);
  expect(found[0].props.value).toBe('/runtime');
  expect(found[1].props.value).toBe('/runtime');
});

it('marks only the person tab on a user detail route', () => {
  h.location = '/security/users/user-id';
  const found = rows();
  expect(found).toHaveLength(1);
  expect(found[0].props.value).toBe('/security/users');
  expect(labels(found[0])).toEqual([['/security/users', '人员'], ['/security/organizations', '组织架构'], ['/security/business-roles', '业务角色'], ['/security/audit', '审计']]);
});

it('renders hidden area routes with level-1 tabs and no active selection', () => {
  for (const location of ['/resources/assets', '/resources/assets/asset-id', '/resources/dependencies', '/security/identity-bindings', '/security/platform-roles', '/resources/plugins']) {
    h.location = location;
    const found = rows();
    expect(found, location).toHaveLength(1);
    expect(found[0].props.value, location).toBe('');
    const ids = labels(found[0]).map(([id]) => id);
    for (const hidden of ['/security/platform-roles', '/security/identity-bindings', '/security/identity-providers', '/resources/assets', '/resources/dependencies', '/settings/policy', '/resources/plugins']) expect(ids, location).not.toContain(hidden);
  }
});

it('shows the settings level-1 groups without a model level-2 row', () => {
  h.location = '/settings/models';
  const found = rows();
  expect(found).toHaveLength(1);
  expect(labels(found[0])).toEqual([['/settings/models', '模型配置'], ['/settings/integration-identities', '集成身份']]);
  expect(found[0].props.value).toBe('/settings/models');
});

it('keeps the hidden model policy route reachable with no active tab', () => {
  h.location = '/settings/model-policy';
  const found = rows();
  expect(found).toHaveLength(1);
  expect(labels(found[0])).toEqual([['/settings/models', '模型配置'], ['/settings/integration-identities', '集成身份']]);
  expect(found[0].props.value).toBe('');
});

it('marks only the integration identities tab on its destination', () => {
  h.location = '/settings/integration-identities';
  const found = rows();
  expect(found).toHaveLength(1);
  expect(labels(found[0])).toEqual([['/settings/models', '模型配置'], ['/settings/integration-identities', '集成身份']]);
  expect(found[0].props.value).toBe('/settings/integration-identities');
});

it('renders no area tabs outside tabbed areas', () => {
  for (const location of ['/dashboard', '/businesses', '/businesses/new', '/agents', '/agents/agent-id/builder', '/my-work']) {
    h.location = location;
    expect(rows(), location).toHaveLength(0);
  }
});

it('navigates to the selected tab destination', () => {
  h.location = '/resources/knowledge';
  const found = rows();
  (found[0].props.onChange as (id: string) => void)('/resources/data-sources?type=rest');
  expect(h.navigate).toHaveBeenCalledWith('/resources/data-sources?type=rest');
});
