import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Button, Input } from '../ui/components';
import { PeoplePicker, RolePicker, roleNames } from './EntryPickers';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[],
  people: vi.fn(), roles: vi.fn(), labels: vi.fn(),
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
vi.mock('../data/security-directory', () => ({ securityDirectory: { people: (...args: unknown[]) => h.people(...args) } }));
vi.mock('../data/service', () => ({ platform: { http: { list: (...args: unknown[]) => h.roles(...args) } } }));
vi.mock('../ui/use-account-labels', () => ({ useAccountLabels: (...args: unknown[]) => h.labels(...args) }));

type Props = Record<string, unknown>;
function elements(node: ReactNode): ReactElement<Props>[] {
  return Children.toArray(node).flatMap(child => {
    if (!isValidElement<Props>(child)) return [];
    const inner = typeof child.type === 'function' && ['Chosen', 'Results'].includes(child.type.name) ? (child.type as (props: Props) => ReactNode)(child.props) : child.props.children as ReactNode;
    return [child, ...elements(inner)];
  });
}
const text = (node: ReactNode) => elements(node).map(item => Children.toArray(item.props.children as ReactNode).filter(child => typeof child === 'string').join('')).join('|');
const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
const person = (id: string, name: string, username: string) => ({ platform_user_id: id, name, username, organizations: [{ organization_name: '总部', unit_name: '人事部' }] });

beforeEach(() => {
  h.slots = []; h.cursor = 0; h.effects = [];
  h.people.mockReset(); h.roles.mockReset(); h.labels.mockReset().mockReturnValue(new Map());
});

describe('PeoplePicker', () => {
  async function mount(ids: string[], onChange = vi.fn()) {
    const render = () => { h.cursor = 0; h.effects = []; return PeoplePicker({ ids, onChange, label: '访问人员' }); };
    render(); h.effects.forEach(effect => effect()); await flush();
    return { render, onChange };
  }

  it('searches enabled people by name and adds the stable id', async () => {
    h.people.mockResolvedValue({ items: [person('u1', '张三', 'zhangsan'), person('u2', '李四', 'lisi')], total: 2, limit: 20, offset: 0 });
    const { render, onChange } = await mount(['u1']);
    expect(h.people).toHaveBeenCalledWith({ query: undefined, status: 'enabled', limit: 20, offset: 0 });
    const shown = text(render());
    expect(shown).toContain('张三');
    expect(shown).toContain('zhangsan');
    expect(shown).toContain('人事部');
    const add = elements(render()).filter(item => item.type === Button && item.props.children === '添加');
    expect(add).toHaveLength(1);
    (add[0].props.onClick as () => void)();
    expect(onChange).toHaveBeenCalledWith(['u1', 'u2']);
  });

  it('removes a chosen person and sends the query text when searching', async () => {
    h.people.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
    const { render, onChange } = await mount(['u1', 'u2']);
    (elements(render()).find(item => item.type === Input)!.props.onChange as (event: unknown) => void)({ target: { value: '  张  ' } });
    (elements(render()).find(item => item.type === Button && item.props.children === '搜索')!.props.onClick as () => void)();
    await flush();
    expect(h.people).toHaveBeenLastCalledWith({ query: '张', status: 'enabled', limit: 20, offset: 0 });
    (elements(render()).find(item => item.type === Button && item.props.children === '移除')!.props.onClick as () => void)();
    expect(onChange).toHaveBeenCalledWith(['u2']);
  });

  it('shows account names for ids chosen before the search, never the raw id alone', async () => {
    h.people.mockResolvedValue({ items: [], total: 0, limit: 20, offset: 0 });
    h.labels.mockReturnValue(new Map([['u9', { platform_user_id: 'u9', status: 'available', username: '王五' }]]));
    const { render } = await mount(['u9']);
    expect(text(render())).toContain('王五');
  });
});

describe('RolePicker', () => {
  it('lists business roles by name, filters, and adds the role id', async () => {
    h.roles.mockResolvedValue([{ id: 'r1', name: '资料审核员' }, { id: 'r2', name: '部门经理' }]);
    const onChange = vi.fn();
    const render = () => { h.cursor = 0; h.effects = []; return RolePicker({ ids: ['r1'], onChange, label: '访问业务角色' }); };
    render(); h.effects.forEach(effect => effect()); await flush();
    expect(h.roles).toHaveBeenCalledWith('business-roles');
    expect(text(render())).toContain('资料审核员');
    (elements(render()).find(item => item.type === Input)!.props.onChange as (event: unknown) => void)({ target: { value: '经理' } });
    const add = elements(render()).filter(item => item.type === Button && item.props.children === '添加');
    expect(add).toHaveLength(1);
    (add[0].props.onClick as () => void)();
    expect(onChange).toHaveBeenCalledWith(['r1', 'r2']);
  });

  it('names roles and falls back to a short id when unknown', () => {
    expect(roleNames(['r1', 'abcdef1234'], [{ id: 'r1', label: '资料审核员' }])).toEqual(['资料审核员', '角色 abcdef12']);
  });
});
