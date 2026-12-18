import { describe, expect, it, vi } from 'vitest';
import type { TaskView } from './publish-all';
import { planPreparation, planSummaryText, planTaskContexts, runPreparation, stateForAction, suitable, type ExistingTask, type PreparationDeps } from './routing-preparation';
import type { PathStep } from './publish-coverage';
import { CATEGORY_TEXT, TASK_TEMPLATES, parseTaskCapabilityName, seedCapabilities, seedCases, type SeedCapability } from './routing-evaluation';

const cap = (id: string, name: string, step: string | null, action: SeedCapability['taskAction']): SeedCapability =>
  ({ publicationId: id, name, kind: 'Action', operation: step ? 'task_action' : 'start', stepName: step, taskAction: action });
const caps = [
  cap('p-claim', '办理「初试」·认领', '初试', 'claim'), cap('p-approve', '办理「初试」·批准', '初试', 'approve'),
  cap('p-reject', '办理「初试」·驳回', '初试', 'reject'), cap('p-submit', '办理「提交」', '提交', 'submit'),
  cap('p-start', '发起', null, null),
];
const nodes: Record<string, string> = { 初试: 'n-first', 提交: 'n-submit' };
const nodeIdOf = (name: string) => nodes[name] ?? null;
const cases = (...ids: (string | null)[]) => ids.map((id, index) => ({ utterance: 'u' + index, expectedPublicationId: id }));

describe('task context planning', () => {
  it('maps claim to an unclaimed task and every other action to one of the tester\'s own tasks', () => {
    expect(stateForAction('claim')).toBe('unclaimed');
    for (const action of ['approve', 'reject', 'complete', 'submit'] as const) expect(stateForAction(action)).toBe('mine');
  });

  it('dedupes per (node, state) and merges actions', () => {
    const { needs } = planTaskContexts(cases('p-claim', 'p-approve', 'p-reject', 'p-submit', 'p-start', null), caps, nodeIdOf);
    expect(needs.map(need => [need.key, need.actions])).toEqual([
      ['n-first:unclaimed', ['claim']], ['n-first:mine', ['approve', 'reject']], ['n-submit:mine', ['submit']],
    ]);
  });

  it('plans nothing for start and query cases or capabilities no case expects', () => {
    expect(planTaskContexts(cases('p-start', null), caps, nodeIdOf).needs).toEqual([]);
    expect(planTaskContexts(cases('p-approve'), caps, nodeIdOf).needs.map(need => need.key)).toEqual(['n-first:mine']);
  });

  it('reports a capability whose step cannot be found', () => {
    const result = planTaskContexts(cases('p-approve'), caps, () => null);
    expect(result.needs).toEqual([]);
    expect(result.unresolved[0].publicationId).toBe('p-approve');
  });
});

describe('reuse', () => {
  const task = (patch: Partial<ExistingTask>): ExistingTask => ({ taskId: 't1', nodeId: 'n-first', state: 'assigned', mine: true, enabledActions: ['approve', 'reject'], ...patch });
  const { needs } = planTaskContexts(cases('p-claim', 'p-approve', 'p-reject'), caps, nodeIdOf);

  it('reuses suitable tasks and creates the rest', () => {
    const plan = planPreparation(needs, [task({}), task({ taskId: 't2', state: 'unclaimed', mine: false, enabledActions: ['claim'] })]);
    expect(plan.reuse.map(item => [item.need.key, item.taskId])).toEqual([['n-first:unclaimed', 't2'], ['n-first:mine', 't1']]);
    expect(plan.create).toEqual([]);
    expect(planSummaryText(plan)).toBe('将复用 2 个现有待办，新建 0 个测试流程并推进到对应步骤；评估结束后自动终止新建的流程。');
  });

  it('does not reuse tasks of other nodes, other people, wrong state or missing actions', () => {
    const [unclaimed, mine] = needs;
    expect(suitable(task({ nodeId: 'other' }), mine)).toBe(false);
    expect(suitable(task({ mine: false }), mine)).toBe(false);
    expect(suitable(task({ enabledActions: ['approve'] }), mine)).toBe(false);
    expect(suitable(task({ state: 'unclaimed' }), mine)).toBe(false);
    expect(suitable(task({ state: 'assigned', enabledActions: ['claim'] }), unclaimed)).toBe(false);
    expect(planPreparation(needs, []).create).toHaveLength(2);
  });

  it('never gives one task to two needs', () => {
    const plan = planPreparation(needs, [task({ state: 'unclaimed', mine: true, enabledActions: ['claim', 'approve', 'reject'] })]);
    expect(plan.reuse).toHaveLength(1);
    expect(plan.create).toHaveLength(1);
  });
});

describe('preparation run', () => {
  const view = (nodeId: string, state: TaskView['task']['state'], actions: string[]): TaskView => ({
    task: { id: 'task-' + nodeId + state, nodeId, state, revision: 1 }, actions: actions.map(action => ({ action: action as never, enabled: true })), editableFieldIds: [], instanceId: 'i1',
  });
  function deps(flow: TaskView[]): PreparationDeps & { acts: string[] } {
    const queue = [...flow];
    const acts: string[] = [];
    return {
      acts, newKey: () => 'k',
      ensureDeployment: async () => 'dep',
      start: async () => ({ instanceId: 'inst-' + (acts.length + 1) }),
      openTask: async () => queue[0],
      act: async (current, action) => { acts.push(current.task.nodeId + ':' + action); queue.shift(); },
      interaction: async () => view('n-first', 'assigned', ['approve', 'reject']),
    };
  }
  const plan = (state: 'unclaimed' | 'mine', actions: ('claim' | 'approve')[]) => ({
    reuse: [], create: [{ key: 'n-first:' + state, nodeId: 'n-first', stepName: '初试', state, actions, publicationIds: ['p'] }],
  });

  it('drives earlier steps forward and stops before claiming for an unclaimed need', async () => {
    const d = deps([view('n-submit', 'assigned', ['submit']), view('n-first', 'unclaimed', ['claim'])]);
    const result = await runPreparation(d, plan('unclaimed', ['claim']), String);
    expect(d.acts).toEqual(['n-submit:submit']);
    expect(result).toMatchObject({ ready: 1, unavailable: [], createdInstanceIds: ['inst-1'] });
  });

  it('claims for a "mine" need and checks the needed action is enabled', async () => {
    const d = deps([view('n-first', 'unclaimed', ['claim'])]);
    const original = d.openTask;
    let claimed = false;
    d.act = async (current, action) => { d.acts.push(current.task.nodeId + ':' + action); claimed = true; };
    d.openTask = async id => claimed ? view('n-first', 'assigned', ['approve']) : original(id);
    const result = await runPreparation(d, plan('mine', ['approve']), String);
    expect(d.acts).toEqual(['n-first:claim']);
    expect(result.ready).toBe(1);
  });

  it('reports 无法准备待办 when the action is not enabled on the reached task', async () => {
    const d = deps([view('n-first', 'assigned', ['reject'])]);
    const result = await runPreparation(d, plan('mine', ['approve']), String);
    expect(result.ready).toBe(0);
    expect(result.unavailable[0].reason).toContain('无法准备待办：「初试」');
    expect(result.createdInstanceIds).toHaveLength(1);
  });

  it('keeps the created instance for cleanup when driving fails, and never throws', async () => {
    const d = deps([]);
    d.openTask = vi.fn(async () => { throw new Error('「提交」指定的处理人当前不可用'); });
    const result = await runPreparation(d, plan('mine', ['approve']), reason => (reason as Error).message);
    expect(result.createdInstanceIds).toEqual(['inst-1']);
    expect(result.unavailable[0].reason).toBe('无法准备待办：「提交」指定的处理人当前不可用');
  });

  it('fails every needed capability when no deployment can be ensured', async () => {
    const d = deps([]);
    d.ensureDeployment = async () => { throw new Error('部署未就绪'); };
    const result = await runPreparation(d, plan('mine', ['approve']), reason => (reason as Error).message);
    expect(result.createdInstanceIds).toEqual([]);
    expect(result.unavailable).toHaveLength(1);
  });

  it('falls back to a new instance when a reused task has ended since the plan was read', async () => {
    const d = deps([view('n-first', 'assigned', ['approve'])]);
    d.interaction = async () => view('n-first', 'assigned', []);
    const need = { key: 'n-first:mine', nodeId: 'n-first', stepName: '初试', state: 'mine' as const, actions: ['approve' as const], publicationIds: ['p'] };
    const progress: [number, number][] = [];
    const result = await runPreparation(d, { reuse: [{ need, taskId: 't-ended' }], create: [] }, String, (done, total) => progress.push([done, total]));
    expect(result).toMatchObject({ ready: 1, unavailable: [], createdInstanceIds: ['inst-1'] });
    expect(progress.at(-1)).toEqual([1, 1]);
  });

  it('falls back to a new instance when reading a reused task fails', async () => {
    const d = deps([view('n-first', 'assigned', ['approve'])]);
    d.interaction = async () => { throw new Error('gone'); };
    const need = { key: 'n-first:mine', nodeId: 'n-first', stepName: '初试', state: 'mine' as const, actions: ['approve' as const], publicationIds: ['p'] };
    const result = await runPreparation(d, { reuse: [{ need, taskId: 't' }], create: [] }, String);
    expect(result.ready).toBe(1);
    expect(result.createdInstanceIds).toHaveLength(1);
  });

  it('checks reused tasks through the interaction', async () => {
    const d = deps([]);
    const need = { key: 'n-first:mine', nodeId: 'n-first', stepName: '初试', state: 'mine' as const, actions: ['approve' as const], publicationIds: ['p'] };
    const result = await runPreparation(d, { reuse: [{ need, taskId: 't' }], create: [] }, String);
    expect(result).toMatchObject({ ready: 1, createdInstanceIds: [] });
  });
});

describe('task templates and names', () => {
  it('parses platform names into step and action', () => {
    expect(parseTaskCapabilityName('办理「简历筛选」·驳回')).toEqual({ stepName: '简历筛选', action: 'reject' });
    expect(parseTaskCapabilityName('办理「提交应聘申请」')).toEqual({ stepName: '提交应聘申请', action: 'submit' });
    expect(parseTaskCapabilityName('办理「初试」·未知')).toBeNull();
    expect(parseTaskCapabilityName('查询「测试业务」进度')).toBeNull();
  });

  it('seeds natural Chinese utterances per action and keeps start, query and negative templates', () => {
    const rows = [
      { capabilityId: 'c1', name: '办理「初试」·认领', kind: 'Action', operation: 'task_action' }, { capabilityId: 'c2', name: '办理「初试」·批准', kind: 'Action', operation: 'task_action' },
      { capabilityId: 'c3', name: '办理「初试」·驳回', kind: 'Action', operation: 'task_action' }, { capabilityId: 'c4', name: '办理「入职办理」·完成', kind: 'Action', operation: 'task_action' },
      { capabilityId: 'c5', name: '办理「提交申请」', kind: 'Action', operation: 'task_action' }, { capabilityId: 'c6', name: '发起', kind: 'Action', operation: 'start' },
      { capabilityId: 'c7', name: '查询进度', kind: 'Query', operation: 'instance' },
    ] as never[];
    const version = { capabilities: rows.map((row: { capabilityId: string }, index) => ({ publication_id: 'p' + index, capability_id: row.capabilityId })) };
    const seeded = seedCases('测试业务', seedCapabilities(version as never, rows));
    expect(seeded.map(item => item.utterance)).toEqual([
      '我来处理初试这一步', '初试通过', '初试不通过，退回', '入职办理已完成', '提交提交申请', '我要发起测试业务', '帮我新建一个测试业务', '查一下测试业务的进度', '今天天气怎么样', '帮我写一首诗',
    ]);
    expect(TASK_TEMPLATES.submit('X')).toBe('提交X');
  });

  it('gives each failure category a Chinese reason and suggestion', () => {
    for (const category of ['capability_unavailable', 'not_recognized', 'clarification', 'wrong_capability', 'negative_matched', 'error'] as const) {
      expect(CATEGORY_TEXT[category].reason).toMatch(/[\u4e00-\u9fff]/);
      expect(CATEGORY_TEXT[category].suggestion).toMatch(/[\u4e00-\u9fff]/);
    }
    expect(CATEGORY_TEXT.capability_unavailable.suggestion).toContain('待办准备');
  });
});

describe('preparation follows the workflow path to a branch step', () => {
  // 提交 (A) → 审批 (B): approve → 签收 (C), reject → 补充并重新提交 (R) → submit → B
  const edges: Record<string, Record<string, string>> = { A: { submit: 'B' }, B: { approve: 'C', reject: 'R' }, R: { submit: 'B' }, C: { approve: 'END' } };
  const view = (nodeId: string, state: TaskView['task']['state']): TaskView => ({
    task: { id: 't-' + nodeId, nodeId, state, revision: 1 }, editableFieldIds: [], instanceId: 'i1',
    actions: (state === 'unclaimed' ? ['claim'] : Object.keys(edges[nodeId])).map(action => ({ action: action as never, enabled: true })),
  });
  function machine(pathTo?: PreparationDeps['pathTo']): PreparationDeps & { acts: string[] } {
    let node = 'A', state: TaskView['task']['state'] = 'assigned';
    const acts: string[] = [];
    return {
      acts, newKey: () => 'k', ensureDeployment: async () => 'dep', start: async () => ({ instanceId: 'inst' }), pathTo,
      openTask: async () => node === 'END' ? undefined : view(node, state),
      act: async (current, action) => {
        acts.push(current.task.nodeId + ':' + action);
        if (action === 'claim') { state = 'assigned'; return; }
        node = edges[node][action]; state = node === 'R' ? 'unclaimed' : 'assigned';
      },
      interaction: async () => view('A', 'assigned'),
    };
  }
  const need = { key: 'R:mine', nodeId: 'R', stepName: '补充并重新提交', state: 'mine' as const, actions: ['submit' as never], publicationIds: ['p-r'] };
  const paths: Record<string, PathStep[]> = { A: [], B: [{ nodeId: 'A', action: 'submit' }], R: [{ nodeId: 'A', action: 'submit' }, { nodeId: 'B', action: 'reject' }] };

  it('walks 驳回 to reach the resubmission step instead of always approving', async () => {
    const d = machine(nodeId => paths[nodeId]);
    const result = await runPreparation(d, { reuse: [], create: [need] }, reason => (reason as Error).message);
    expect(d.acts).toEqual(['A:submit', 'B:reject', 'R:claim']);
    expect(result).toMatchObject({ ready: 1, unavailable: [] });
  });

  it('without paths the forward walk never reaches the branch (the previous behaviour)', async () => {
    const d = machine();
    const result = await runPreparation(d, { reuse: [], create: [need] }, reason => (reason as Error).message);
    expect(result.unavailable[0].reason).toContain('没有走到「补充并重新提交」');
  });

  it('a step no unconditional action leads to is reported as unreachable without starting an instance', async () => {
    const d = machine(() => undefined);
    const result = await runPreparation(d, { reuse: [], create: [need] }, reason => (reason as Error).message);
    expect(result.createdInstanceIds).toEqual([]);
    expect(result.unavailable[0]).toMatchObject({ code: 'step_unreachable' });
    expect(result.unavailable[0].reason).toContain('请在业务设计器中检查流程');
  });
});

describe('preparation from the structured publication mapping', () => {
  const row = (capabilityId: string, name: string, operation: string, nodeId: string | null = null, taskAction: SeedCapability['taskAction'] = null) =>
    ({ capabilityId, name, kind: 'Action' as const, published: true, enabled: true, testId: null, publishedAt: null, operation, nodeId, taskAction });
  const assembled = (ids: string[]) => ({ capabilities: ids.map(id => ({ publication_id: 'p-' + id, capability_id: id })) }) as never;

  it('parses every action word, including 提交 with a dot', () => {
    expect(parseTaskCapabilityName('办理「项目经理提交签收单」·提交')).toEqual({ stepName: '项目经理提交签收单', action: 'submit' });
    expect(parseTaskCapabilityName('办理「X」·退回')).toEqual({ stepName: 'X', action: 'return' });
    expect(parseTaskCapabilityName('办理「X」·加签')).toEqual({ stepName: 'X', action: 'add_participant' });
    expect(parseTaskCapabilityName('办理「X」')).toEqual({ stepName: 'X', action: 'submit' });
    expect(parseTaskCapabilityName('办理「X」·未知')).toBeNull();
  });

  it('plans a mine need for the ·提交 capability next to the ·认领 unclaimed need at the same step', () => {
    const rows = [row('c1', '办理「项目经理提交签收单」·认领', 'task_action', 'n-pm', 'claim'), row('c2', '办理「项目经理提交签收单」·提交', 'task_action', 'n-pm', 'submit')];
    const seeds = seedCapabilities(assembled(['c1', 'c2']), rows);
    const { needs, unresolved } = planTaskContexts(cases('p-c1', 'p-c2'), seeds, () => null);
    expect(unresolved).toEqual([]);
    expect(needs.map(need => [need.key, need.state, need.actions])).toEqual([['n-pm:unclaimed', 'unclaimed', ['claim']], ['n-pm:mine', 'mine', ['submit']]]);
  });

  it('prefers the structured mapping over the generated name', () => {
    const rows = [row('c1', '办理「改过的名字」·批准', 'task_action', 'n-real', 'reject')];
    const [seed] = seedCapabilities(assembled(['c1']), rows);
    expect(seed).toMatchObject({ nodeId: 'n-real', taskAction: 'reject' });
    const { needs } = planTaskContexts(cases('p-c1'), [seed], () => 'n-from-name');
    expect(needs[0]).toMatchObject({ nodeId: 'n-real', actions: ['reject'] });
  });

  it('takes the step name from the blueprint when the name cannot be parsed', () => {
    const [seed] = seedCapabilities(assembled(['c1']), [row('c1', '自定义名称', 'task_action', 'n-x', 'approve')], id => id === 'n-x' ? '审批步骤' : null);
    expect(seed).toMatchObject({ stepName: '审批步骤', taskAction: 'approve', nodeId: 'n-x' });
  });

  it('lists a task-action capability whose step or action cannot be determined instead of skipping it', () => {
    const [seed] = seedCapabilities(assembled(['c1']), [row('c1', '自定义名称', 'task_action')]);
    const result = planTaskContexts(cases('p-c1'), [seed], () => null);
    expect(result.needs).toEqual([]);
    expect(result.unresolved).toEqual([{ publicationId: 'p-c1', reason: '无法确定「自定义名称」的办理步骤或动作', code: 'environment' }]);
  });

  it('plans 20 needs for a purchase-like set of 11 nodes', () => {
    const rows: ReturnType<typeof row>[] = [row('s1', '办理「销售提交」·提交', 'task_action', 'sales_submit', 'submit'), row('s2', '办理「销售补充」·提交', 'task_action', 'sales_rework', 'submit')];
    const submitting = new Set([0, 1, 2, 3]);
    for (let node = 0; node < 9; node += 1) {
      rows.push(row('a' + node, '办理「步骤' + node + '」·认领', 'task_action', 'n' + node, 'claim'));
      rows.push(row('b' + node, '办理「步骤' + node + '」·' + (submitting.has(node) ? '提交' : '批准'), 'task_action', 'n' + node, submitting.has(node) ? 'submit' : 'approve'));
    }
    const seeds = seedCapabilities(assembled(rows.map(item => item.capabilityId)), rows);
    const { needs, unresolved } = planTaskContexts(cases(...seeds.map(seed => seed.publicationId)), seeds, () => null);
    expect(unresolved).toEqual([]);
    expect(needs).toHaveLength(20);
    expect(needs.filter(need => need.state === 'mine' && need.actions.includes('submit'))).toHaveLength(6);
  });

  it('has a template and a verb for every task action', () => {
    for (const action of ['claim', 'release', 'complete', 'submit', 'approve', 'reject', 'return', 'transfer', 'delegate', 'add_participant', 'withdraw', 'cancel'] as const) {
      expect(TASK_TEMPLATES[action]('步骤')).toContain('步骤');
    }
    expect(TASK_TEMPLATES.claim('初试')).toBe('我来处理初试这一步');
    expect(TASK_TEMPLATES.submit('初试')).toBe('提交初试');
  });
});
