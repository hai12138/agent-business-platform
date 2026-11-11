import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Alert, Button } from '../ui/components';
import { ProgressBlock } from '../ui/Progress';
import { PreparationLeftovers } from './PreparationLeftovers';

const a = 'a8100000-0000-4000-8000-000000000001', b = 'a8100000-0000-4000-8000-000000000002', c = 'a8100000-0000-4000-8000-000000000003';
const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[], refs: [] as { current: unknown }[], refCursor: 0,
  stored: [] as string[], removed: [] as string[][], detail: vi.fn(), request: vi.fn(),
}));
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
vi.mock('../data/access', () => ({ access: { session: async () => ({ subject_id: 'u1' }) } }));
vi.mock('../data/prep-leftovers', () => ({
  readLeftovers: () => h.stored,
  removeLeftovers: (_u: string, _b: string, ids: string[]) => { h.removed.push(ids); h.stored = h.stored.filter(id => !ids.includes(id)); },
}));
vi.mock('../data/runtime-client', () => ({ runtimeClient: { detail: (...args: unknown[]) => h.detail(...args) } }));
vi.mock('../data/runtime-terminate', () => ({
  isOpenInstance: (row: { workflow_state: string }) => row.workflow_state !== 'completed' && row.workflow_state !== 'cancelled',
  terminateAll: async (rows: { id: string }[], _reason: string, onRow: (r: { id: string; ok: boolean; message: string }) => void) => rows.map(row => { const r = { id: row.id, ok: row.id !== c, message: '' }; onRow(r); return r; }),
}));

type Props = Record<string, unknown>;
const elements = (node: ReactNode): ReactElement<Props>[] => Children.toArray(node).flatMap(child => isValidElement<Props>(child) ? [child, ...elements(child.props.children as ReactNode)] : []);
const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
const render = () => { h.cursor = 0; h.refCursor = 0; h.effects = []; return PreparationLeftovers({ businessId: 'b1' }); };
const row = (id: string, state = 'running') => ({ summary: { id, revision: 1, workflow_state: state } });

beforeEach(() => { h.slots = []; h.refs = []; h.stored = [a, b, c]; h.removed = []; h.detail.mockReset(); });

describe('PreparationLeftovers', () => {
  it('shows the count of still-open leftovers from the last automatic test and forgets ended ones', async () => {
    h.detail.mockImplementation(async (id: string) => row(id, id === a ? 'cancelled' : 'running'));
    render(); h.effects.forEach(effect => effect()); await flush();
    const tree = render();
    expect(JSON.stringify(tree)).toContain('上次自动测试遗留');
    expect(elements(tree).some(item => item.type === Alert && String(item.props.title).includes('遗留'))).toBe(true);
    expect(elements(tree).find(item => item.type === Alert)!.props.children).toBeDefined();
    expect(h.removed).toEqual([[a]]);
    expect(JSON.stringify(tree)).toContain('2');
  });
  it('renders nothing when there is nothing left over', async () => {
    h.stored = [];
    render(); h.effects.forEach(effect => effect()); await flush();
    expect(render()).toBeNull();
  });
  it('terminates in the background with progress and keeps failures listed', async () => {
    h.detail.mockImplementation(async (id: string) => row(id));
    render(); h.effects.forEach(effect => effect()); await flush();
    const button = elements(render()).find(item => item.type === Button && JSON.stringify(item.props.children) === '"立即清理"')!;
    const running = (button.props.onClick as () => Promise<void>)();
    await running; await flush();
    expect(h.removed).toContainEqual([a, b]);
    const tree = render();
    expect(JSON.stringify(tree)).toContain('个流程未能终止');
    expect(elements(tree).find(item => item.type === ProgressBlock)).toBeUndefined();
  });
});
