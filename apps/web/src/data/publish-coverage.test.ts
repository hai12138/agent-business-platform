import { describe, expect, it, vi } from 'vitest';
import type { BusinessVersion } from './business-modeling-contract';
import { buildCoverage, UNREACHABLE_REASON } from './publish-coverage';
import { runPublishAll, type CapabilityPlanRow, type PublishAllDeps, type RowState, type TaskView } from './publish-all';
import type { RuntimeActionName } from './workflow-runtime-contract';

/* A neutral replica of an action-driven business: every action names its next step. */
interface Act { action: RuntimeActionName; to?: string; rule?: boolean }
const GRAPH: Record<string, Act[]> = {
  submit: [{ action: 'submit', to: 'approve_a' }],
  approve_a: [{ action: 'claim' }, { action: 'approve', to: 'review' }, { action: 'complete', to: 'approve_b' }, { action: 'reject', to: 'rework_a' }],
  rework_a: [{ action: 'submit', to: 'approve_a' }],
  approve_b: [{ action: 'claim' }, { action: 'approve', to: 'review' }, { action: 'reject', to: 'rework_b' }],
  rework_b: [{ action: 'claim' }, { action: 'submit', to: 'approve_b' }],
  review: [{ action: 'claim' }, { action: 'approve', to: 'purchase' }, { action: 'reject', to: 'rework_review' }],
  rework_review: [{ action: 'claim' }, { action: 'submit', to: 'review' }],
  purchase: [{ action: 'claim' }, { action: 'complete', to: 'payment' }],
  payment: [{ action: 'claim' }, { action: 'approve', to: 'receipt' }, { action: 'reject', to: 'rework_payment' }],
  rework_payment: [{ action: 'claim' }, { action: 'submit', to: 'payment' }],
  receipt: [{ action: 'claim' }, { action: 'submit', to: 'end' }],
};
const node = (name: string) => 'node-' + name;
const blueprint = (graph: Record<string, Act[]>) => ({
  workflow: { nodes: Object.keys(graph).map(name => ({ id: node(name), name })) },
  runtime_definition: {
    human_tasks: Object.entries(graph).map(([name, actions]) => ({
      node_id: node(name),
      actions: actions.map(item => ({ action: item.action, target_node_id: item.to && item.to !== 'end' ? node(item.to) : null, ...(item.rule ? { rule_id: 'r1' } : {}) })),
    })),
  },
}) as unknown as BusinessVersion['blueprint'];

const rowsOf = (graph: Record<string, Act[]>): CapabilityPlanRow[] => Object.entries(graph).flatMap(([name, actions]) => actions.filter(item => item.action !== 'claim').map(item => ({
  capabilityId: name + '.' + item.action, name: name + '.' + item.action, kind: 'Action' as const, operation: 'task_action' as const,
  taskAction: item.action, nodeId: node(name), decidedBy: '唯一' as const, candidates: [], blocked: null, published: false,
})));

function server(graph: Record<string, Act[]>, options: { failTest?: string } = {}) {
  const instances = new Map<string, { at: string | undefined; claimed: boolean; steps: string[] }>();
  const published = new Set<string>();
  let counter = 0;
  const view = (id: string): TaskView | undefined => {
    const instance = instances.get(id)!;
    if (!instance.at) return undefined;
    const actions = graph[instance.at];
    const hasClaim = actions.some(item => item.action === 'claim');
    const open = !hasClaim || instance.claimed;
    return {
      task: { id: id + ':' + instance.at, nodeId: node(instance.at), state: hasClaim && !instance.claimed ? 'unclaimed' : 'assigned', revision: 1 },
      actions: actions.map(item => ({ action: item.action, enabled: item.action === 'claim' ? !instance.claimed : open })),
      editableFieldIds: [],
    };
  };
  const apply = (task: TaskView, action: RuntimeActionName, tested: boolean) => {
    const [id, at] = task.task.id.split(':');
    const instance = instances.get(id)!;
    instance.steps.push(at + ':' + action + (tested ? '*' : ''));
    if (action === 'claim') { instance.claimed = true; return; }
    const edge = graph[at].find(item => item.action === action);
    instance.at = edge?.to && edge.to !== 'end' ? edge.to : undefined;
    instance.claimed = false;
  };
  const rows = new Map<string, CapabilityPlanRow>();
  const deps: PublishAllDeps = {
    newKey: () => 'k' + ++counter,
    ensureDeployment: async () => 'dep',
    prepare: vi.fn(async row => { rows.set('c:' + row.capabilityId, row); return { id: 'c:' + row.capabilityId }; }),
    publish: vi.fn(async candidate => { published.add(candidate.id.slice(2)); }),
    queryTest: vi.fn(async () => undefined),
    enterpriseTest: vi.fn(async () => undefined),
    startTest: vi.fn(async () => { throw new Error('unused'); }),
    taskTest: vi.fn(async (candidate, task, action) => {
      if (candidate.id === 'c:' + options.failTest) throw new Error('测试失败：' + options.failTest);
      apply(task, action, true);
    }),
    plainStart: vi.fn(async () => { const id = 'i' + ++counter; instances.set(id, { at: Object.keys(graph)[0], claimed: false, steps: [] }); return { instanceId: id }; }),
    plainTask: vi.fn(async (task, action) => apply(task, action, false)),
    openTask: vi.fn(async id => view(id)),
    pathTo: nodeId => buildCoverage(blueprint(graph)).pathTo(nodeId),
    explainStuck: async current => '「' + current.task.nodeId + '」无法办理。',
    format: reason => reason instanceof Error ? reason.message : String(reason),
    onRow: () => undefined,
  };
  return { deps, instances, published };
}

describe('coverage planner', () => {
  const coverage = buildCoverage(blueprint(GRAPH));
  const names = (nodeId: string) => coverage.pathTo(node(nodeId))?.map(step => step.nodeId.replace('node-', '') + '.' + step.action);
  it('starts at the step nothing points to and finds the shortest action path', () => {
    expect(coverage.initial).toBe(node('submit'));
    expect(names('submit')).toEqual([]);
    expect(names('approve_a')).toEqual(['submit.submit']);
    expect(names('approve_b')).toEqual(['submit.submit', 'approve_a.complete']);
    expect(names('rework_b')).toEqual(['submit.submit', 'approve_a.complete', 'approve_b.reject']);
    expect(names('rework_a')).toEqual(['submit.submit', 'approve_a.reject']);
    expect(names('review')).toEqual(['submit.submit', 'approve_a.approve']);
    expect(names('rework_review')).toEqual(['submit.submit', 'approve_a.approve', 'review.reject']);
    expect(names('rework_payment')).toEqual(['submit.submit', 'approve_a.approve', 'review.approve', 'purchase.complete', 'payment.reject']);
  });
  it('does not use rule-guarded or scoped actions as edges', () => {
    const guarded = { ...GRAPH, approve_a: GRAPH.approve_a.map(item => item.action === 'reject' ? { ...item, rule: true } : item) };
    const result = buildCoverage(blueprint(guarded));
    expect(result.pathTo(node('rework_a'))).toBeUndefined();
    expect(result.pathTo(node('approve_b'))).toBeDefined();
  });
});

describe('path execution', () => {
  const run = async (options: { failTest?: string } = {}, graph = GRAPH, rows = rowsOf(graph), only?: ReadonlySet<string>) => {
    const fake = server(graph, options);
    const result = await runPublishAll(fake.deps, rows, only);
    return { ...fake, result, rows };
  };
  const stepsOf = (instances: Map<string, { steps: string[] }>) => [...instances.values()].map(item => item.steps);

  it('publishes every row of the replica; rows met on the way are tested there', async () => {
    const { result, instances, rows, deps } = await run();
    expect(Object.values(result).map((state: RowState) => state.status).every(status => status === 'published')).toBe(true);
    expect(rows).toHaveLength(Object.keys(result).length);
    const all = stepsOf(instances);
    // plan_approve.complete via submit; the hardware-style branch via complete→reject; reworks via their reject
    expect(all).toContainEqual(expect.arrayContaining(['submit:submit', 'approve_a:claim', 'approve_a:complete*']));
    expect(all.some(steps => steps.join(',').includes('approve_b:reject') && steps.at(-1) === 'rework_b:submit*')).toBe(true);
    expect(all.some(steps => steps.join(',').includes('review:reject') && steps.at(-1) === 'rework_review:submit*')).toBe(true);
    expect(all.some(steps => steps.join(',').includes('payment:reject') && steps.at(-1) === 'rework_payment:submit*')).toBe(true);
    expect(all.some(steps => steps.join(',').includes('approve_a:reject') && steps.at(-1) === 'rework_a:submit*')).toBe(true);
    // never more instances than step actions, and an instance stops after its target action
    expect(instances.size).toBeLessThanOrEqual(rows.length);
    expect(instances.size).toBeGreaterThan(1);
    expect((deps.publish as ReturnType<typeof vi.fn>).mock.calls).toHaveLength(rows.length);
    for (const steps of all) expect(steps.filter(step => step.endsWith('*')).length).toBeGreaterThan(0);
  });

  it('reports a node reachable only through a rule-guarded action, without starting an instance for it', async () => {
    const guarded = { ...GRAPH, approve_a: GRAPH.approve_a.map(item => item.action === 'reject' ? { ...item, rule: true } : item) };
    const { result, instances } = await run({}, guarded);
    expect(result['rework_a.submit']).toEqual({ status: 'failed', reason: UNREACHABLE_REASON });
    expect(result['approve_a.reject'].status).toBe('published');
    expect(stepsOf(instances).every(steps => !steps.some(step => step.startsWith('rework_a')))).toBe(true);
  });

  it('a failing path instance fails only the row it targeted', async () => {
    const { result } = await run({ failTest: 'approve_b.reject' });
    expect(result['approve_b.reject']).toMatchObject({ status: 'failed', reason: expect.stringContaining('测试失败') });
    const others = Object.entries(result).filter(([id]) => id !== 'approve_b.reject');
    expect(others.every(([, state]) => state.status === 'published')).toBe(true);
  });

  it('a step nobody can advance fails its rows with the reason and rows behind it without new instances', async () => {
    const fake = server(GRAPH);
    const original = fake.deps.openTask as ReturnType<typeof vi.fn>;
    const base = original.getMockImplementation() as (id: string) => Promise<TaskView | undefined>;
    original.mockImplementation(async (id: string) => {
      const next = await base(id);
      return next && next.task.nodeId === node('approve_b') ? { ...next, actions: next.actions.map(item => ({ ...item, enabled: false })) } : next;
    });
    const result = await runPublishAll(fake.deps, rowsOf(GRAPH));
    expect(result['rework_b.submit'].reason).toContain('无法办理');
    expect(result['approve_b.approve'].status).toBe('failed');
    expect(result['submit.submit'].status).toBe('published');
    expect(result['review.reject'].status).toBe('published');
  });

  it('retesting one row runs just that row\'s path, and published rows never rerun', async () => {
    const first = await run();
    const rows = rowsOf(GRAPH).map(row => ({ ...row, published: row.capabilityId !== 'rework_payment.submit' }));
    const fake = server(GRAPH);
    const result = await runPublishAll(fake.deps, rows, new Set(['rework_payment.submit']));
    expect(result['rework_payment.submit'].status).toBe('published');
    expect(fake.deps.plainStart).toHaveBeenCalledTimes(1);
    expect(fake.deps.publish).toHaveBeenCalledTimes(1);
    expect(stepsOf(fake.instances)[0].at(-1)).toBe('rework_payment:submit*');
    expect(first.instances.size).toBeGreaterThan(1);
    const bulk = await runPublishAll(server(GRAPH).deps, rows.map(row => ({ ...row, published: true })));
    expect(Object.values(bulk).every(state => state.status === 'published')).toBe(true);
  });
});
