import { describe, expect, it, vi } from 'vitest';
import type { BusinessVersion } from './business-modeling-contract';
import { HttpResponseError } from './contracts';
import {
  VERSION_BLOCKED_MESSAGE, stuckMessage, nodeRole, requiredNodeRoles, dataRecord, generateTestData, interventionReason, isVersionBlocked, markPublished, planCapabilities, policyReferencesOf, rowNeedsChoice, rowRunnable, runPublishAll, summarizePlan, testFieldIds, testValueFor,
  type CapabilityPlanRow, type PublishAllDeps, type RowState, type TaskView,
} from './publish-all';
import type { RuntimeActionName } from './workflow-runtime-contract';

const u = (n: number) => 'a9000000-0000-4000-8000-' + String(n).padStart(12, '0');
const VERSION_ID = u(2), BUSINESS_ID = u(1);
const ROLE = { applicant: u(100), screen: u(101), first: u(102), second: u(103), clerk: u(104) };
const validation: { minimum: number | null; maximum: number | null; min_length: number | null; max_length: number | null; choices: string[] } = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };

interface NodeSpec { id: string; name: string; actions: RuntimeActionName[]; role: string | null; applicant?: boolean }
const NODES: NodeSpec[] = [
  { id: u(10), name: '提交应聘申请', actions: ['submit'], role: null, applicant: true },
  { id: u(11), name: '简历筛选', actions: ['claim', 'approve', 'reject'], role: ROLE.screen },
  { id: u(12), name: '初试', actions: ['claim', 'approve', 'reject'], role: ROLE.first },
  { id: u(13), name: '复试', actions: ['claim', 'approve', 'reject'], role: ROLE.second },
  { id: u(14), name: '录用通知', actions: ['claim', 'complete'], role: ROLE.clerk },
  { id: u(15), name: '入职办理', actions: ['claim', 'complete'], role: ROLE.clerk },
];
const FIELDS = [
  { id: u(30), name: '候选人姓名', field_type: 'text', required: true },
  { id: u(31), name: '联系电话', field_type: 'text', required: true },
  { id: u(32), name: '简历附件', field_type: 'file', required: true },
  { id: u(33), name: '审核意见', field_type: 'text', required: false },
];
const requirement = (operation: string | null, roles: string[]) => ({ scope: 'all', action: operation === null ? 'query' : 'action', resource_ids: [], resource_type: 'business_capability', workflow_operation: operation, any_of_roles: roles.map(role => ({ resource_id: role, version: '1' })) });
function capability(n: number, name: string, kind: 'Query' | 'Action', operation: string | null, roles: string[], input: string[] = [], output: string[] = []) {
  return { id: u(200 + n), kind, name, intent: 'sync', version: '1.0.0', semantics: '', input_fields: input, side_effects: [], output_fields: output, authorization_requirement: requirement(operation, roles), capability_requirement_ids: [] };
}
function capabilities() {
  const all = [ROLE.applicant, ROLE.screen, ROLE.first, ROLE.second, ROLE.clerk];
  const list = [
    capability(0, '发起「测试业务」', 'Action', 'start', all, [u(30), u(31), u(32)]),
    capability(1, '查询「测试业务」进度', 'Query', null, all, [], FIELDS.map(field => field.id)),
    capability(2, '办理「提交应聘申请」', 'Action', 'submit', [ROLE.applicant], [u(30)]),
  ];
  let n = 3;
  for (const node of NODES.slice(1)) for (const action of node.actions) {
    list.push(capability(n++, '办理「' + node.name + '」·' + ({ claim: '认领', approve: '批准', reject: '驳回', complete: '完成' } as Record<string, string>)[action], 'Action', action, [node.role!], [u(33)]));
  }
  return list;
}
function version(override: Record<string, unknown> = {}): BusinessVersion {
  return {
    id: VERSION_ID, business_id: BUSINESS_ID, revision: 10, status: 'Frozen', integrity_hash: 'a'.repeat(64), dependencies: [],
    blueprint: {
      schema_version: '4',
      workflow: { id: u(5), revision: 1, bpmn_xml: '<definitions/>', nodes: NODES.map(node => ({ id: node.id, name: node.name, kind: 'human_task' })) },
      fields: FIELDS.map(field => ({ ...field, validation, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null, code: null })),
      ui_fields: FIELDS.map((field, order) => ({ field_id: field.id, label: field.name, section: 'x', order, visible: true, editable: true, node_ids: [] })),
      capabilities: capabilities(),
      runtime_definition: { human_tasks: NODES.map(node => ({ node_id: node.id, assignment: node.role ? { mode: 'pool', user_ids: [], scope: { role_ids: [node.role], organization_unit_ids: [] } } : { mode: 'designated', user_ids: [], applicant: true }, actions: node.actions.map(action => ({ action, actor: action === 'claim' ? 'candidate' : 'assignee', outcome: null, target_node_id: null, confirmation: true })), forbid_self_approval: false, editable_field_ids: [u(33)] })), status_mappings: [] },
      ...override,
    },
  } as unknown as BusinessVersion;
}
const byName = (rows: CapabilityPlanRow[], name: string) => rows.find(row => row.name === name)!;

describe('capability mapping derivation', () => {
  const rows = planCapabilities(version());
  it('maps start, query and unique task actions', () => {
    expect(byName(rows, '发起「测试业务」')).toMatchObject({ operation: 'start', blocked: null });
    expect(byName(rows, '查询「测试业务」进度')).toMatchObject({ operation: 'instance', blocked: null });
    expect(byName(rows, '办理「提交应聘申请」')).toMatchObject({ operation: 'task_action', taskAction: 'submit', nodeId: NODES[0].id, decidedBy: '唯一' });
  });
  it('resolves shared actions by name, including the two clerk nodes', () => {
    expect(byName(rows, '办理「简历筛选」·批准')).toMatchObject({ nodeId: NODES[1].id, decidedBy: '按名称' });
    expect(byName(rows, '办理「录用通知」·完成')).toMatchObject({ nodeId: NODES[4].id, decidedBy: '按名称' });
    expect(byName(rows, '办理「入职办理」·认领')).toMatchObject({ nodeId: NODES[5].id, decidedBy: '按名称' });
    expect(rows.filter(rowNeedsChoice)).toHaveLength(0);
    expect(rows.filter(rowRunnable)).toHaveLength(16);
  });
  it('falls back to the required role, and otherwise asks for a choice', () => {
    const renamed = planCapabilities(version({ capabilities: capabilities().map(item => item.name.includes('初试') ? { ...item, name: '初试批准' } : item.name.includes('录用通知') ? { ...item, name: '录用通知完成' } : item) }));
    expect(renamed.find(row => row.name === '初试批准' || row.name.startsWith('初试'))).toMatchObject({ nodeId: expect.any(String) });
    const first = renamed.filter(row => row.name.startsWith('初试'));
    expect(first.every(row => row.nodeId === NODES[2].id && row.decidedBy === '按角色')).toBe(true);
    const clerk = renamed.find(row => row.name === '录用通知完成')!;
    expect(clerk.nodeId).toBeNull();
    expect(clerk.candidates.map(item => item.name).sort()).toEqual(['入职办理', '录用通知']);
    expect(rowNeedsChoice(clerk)).toBe(true);
    expect(rowRunnable(clerk)).toBe(false);
  });
  it('blocks queries with inputs or invisible outputs and legacy declarations', () => {
    const invalid = planCapabilities(version({ capabilities: [capability(1, '查询', 'Query', null, [ROLE.screen], [u(30)])] }));
    expect(invalid[0].blocked).toContain('输入字段');
    const hidden = planCapabilities(version({ capabilities: [capability(1, '查询', 'Query', null, [ROLE.screen], [], [u(99)])] }));
    expect(hidden[0].blocked).toContain('不在可见');
    const legacy = planCapabilities(version({ capabilities: [{ ...capability(1, '旧式', 'Action', 'start', []), authorization_requirement: undefined, authorization: { resource_id: u(70), version: '1' } }] }));
    expect(legacy[0].blocked).toBeTruthy();
    expect(legacy[0].operation).toBeNull();
  });
  it('maps declarations that authorize through an exact policy version once the policy is resolved', () => {
    const policy = (n: number) => ({ resource_id: u(70 + n), version: '2' });
    const referenced = capabilities().map((item, index) => { const { authorization_requirement: discarded, ...rest } = item; void discarded; return { ...rest, authorization: policy(index) }; });
    const dependencies = referenced.map((item, index) => ({ kind: 'business_permission_policy', resource_id: u(70 + index), version: '2', path: 'capabilities/' + item.id + '/permission' }));
    const frozen = { ...version({ capabilities: referenced, schema_version: '5' }), dependencies } as unknown as BusinessVersion;
    expect(policyReferencesOf(frozen)).toEqual(referenced.map((item, index) => ({ capabilityId: item.id, policyId: u(70 + index), version: 2 })));
    const unresolved = planCapabilities(frozen);
    expect(unresolved.filter(row => row.kind === 'Action').every(row => row.blocked === '缺少明确的工作流操作，无法确定执行映射。')).toBe(true);
    const resolved = new Map(capabilities().map(item => [item.id, item.authorization_requirement]));
    const mapped = planCapabilities(frozen, resolved);
    expect(mapped.map(({ operation, taskAction, nodeId, decidedBy, blocked }) => ({ operation, taskAction, nodeId, decidedBy, blocked }))).toEqual(rows.map(({ operation, taskAction, nodeId, decidedBy, blocked }) => ({ operation, taskAction, nodeId, decidedBy, blocked })));
    // Inline requirements and malformed references are never read from a policy.
    expect(policyReferencesOf(version())).toEqual([]);
    expect(policyReferencesOf(version({ capabilities: [{ ...referenced[0], authorization: { resource_id: u(70), version: 'x' } }] }))).toEqual([]);
  });
  it('skips capabilities already published for the same mapping', () => {
    const marked = markPublished(rows, [{ capabilityId: u(200), mapping: { operation: 'start', node_id: null, task_action: null } }]);
    expect(marked[0].published).toBe(true);
    expect(marked.filter(row => row.published)).toHaveLength(1);
    expect(rowRunnable(marked[0])).toBe(false);
  });
  it('counts one main instance plus one per reject capability', () => {
    const summary = summarizePlan(version(), rows);
    expect(summary).toMatchObject({ runnable: 16, main: 1, rejectInstances: 3, skipped: 0 });
    expect(summary.roles.sort()).toEqual([ROLE.screen, ROLE.first, ROLE.second, ROLE.clerk].sort());
  });
});

describe('test data', () => {
  it('covers the fields of steps a retried or dedicated instance passes through, runnable inputs first', () => {
    const planned = planCapabilities(version());
    const rows = markPublished(planned, planned.filter(row => !row.name.includes('驳回')).map(row => ({ capabilityId: row.capabilityId, mapping: { operation: row.operation!, node_id: row.nodeId, task_action: row.taskAction } })));
    expect(rows.filter(rowRunnable).every(row => row.taskAction === 'reject')).toBe(true);
    const ids = testFieldIds(version(), rows);
    // Only reject rows remain to run; their inputs lead, and start/submit/approval fields stay available.
    expect(ids[0]).toBe(u(33));
    expect(new Set(ids)).toEqual(new Set([u(30), u(31), u(32), u(33)]));
    expect(ids).toHaveLength(new Set(ids).size);
  });
  const field = (name: string, field_type: string, v: Partial<typeof validation> = {}) => ({ name, field_type: field_type as 'text', validation: { ...validation, ...v } });
  it('generates a value per field type', () => {
    const today = new Date(2026, 10, 11, 8, 30);
    expect(testValueFor(field('姓名', 'text'), today)).toBe('测试-姓名');
    expect(testValueFor(field('联系电话', 'text'), today)).toBe('13800000000');
    expect(testValueFor(field('电子邮箱', 'text'), today)).toBe('test@example.invalid');
    expect(testValueFor(field('金额', 'integer'), today)).toBe(1);
    expect(testValueFor(field('金额', 'decimal', { minimum: 5 }), today)).toBe(5);
    expect(testValueFor(field('是否', 'boolean'), today)).toBe(true);
    expect(testValueFor(field('日期', 'date'), today)).toBe('2026-11-11');
    expect(testValueFor(field('类别', 'choice', { choices: ['甲', '乙'] }), today)).toBe('甲');
    expect(testValueFor(field('长文本', 'text', { max_length: 3 }), today)).toBe('测试-');
    expect(testValueFor(field('附件', 'file'), today)).toBeUndefined();
  });
  it('skips attachments with a reason and keeps the rest', () => {
    const data = generateTestData(version(), [u(30), u(31), u(32), u(30)]);
    expect(data.map(item => item.fieldId)).toEqual([u(30), u(31), u(32)]);
    expect(data[2].skipped).toContain('附件');
    expect(dataRecord(data)).toEqual({ [u(30)]: '测试-候选人姓名', [u(31)]: '13800000000' });
  });
});

/* ---------------------------------- orchestrator with a fake server ---------------------------------- */

function fakeServer(options: { failTask?: (nodeName: string, action: string) => boolean; extraActions?: Record<string, { action: RuntimeActionName; enabled: boolean; eligibleTargetIds?: string[] }[]> } = {}) {
  const instances = new Map<string, { index: number; claimed: boolean; done: boolean }>();
  const log: string[] = [];
  const rowStates: Record<string, RowState[]> = {};
  let counter = 0;
  const deployment = vi.fn(async () => 'dep-1');
  const start = (via: string) => { const id = 'inst-' + ++counter; instances.set(id, { index: 0, claimed: false, done: false }); log.push('start:' + via + ':' + id); return { instanceId: id }; };
  const move = (id: string, action: string) => {
    const instance = instances.get(id)!;
    if (action === 'claim') instance.claimed = true;
    else if (action === 'reject') instance.done = true;
    else { instance.index += 1; instance.claimed = false; if (instance.index >= NODES.length) instance.done = true; }
  };
  const view = (id: string): TaskView | undefined => {
    const instance = instances.get(id)!;
    if (instance.done) return undefined;
    const node = NODES[instance.index];
    const claim = node.actions.includes('claim');
    const open = !claim || instance.claimed;
    return {
      task: { id: id + ':' + instance.index, nodeId: node.id, state: claim && !instance.claimed ? 'unclaimed' : 'assigned', revision: 1 },
      actions: node.actions.map(action => ({ action, enabled: action === 'claim' ? !instance.claimed : open })).concat(options.extraActions?.[node.name] ?? []),
      editableFieldIds: [u(33)],
    };
  };
  const nodeOf = (task: TaskView) => NODES.find(node => node.id === task.task.nodeId)!;
  const prepared = new Map<string, CapabilityPlanRow>();
  const deps: PublishAllDeps = {
    newKey: () => 'k' + ++counter,
    ensureDeployment: deployment,
    prepare: vi.fn(async row => { log.push('prepare:' + row.name); prepared.set('cand:' + row.capabilityId, row); return { id: 'cand:' + row.capabilityId }; }),
    publish: vi.fn(async candidate => { log.push('publish:' + prepared.get(candidate.id)!.name); }),
    queryTest: vi.fn(async (candidate, instanceId) => { log.push('query:' + prepared.get(candidate.id)!.name + ':' + instanceId); }),
    enterpriseTest: vi.fn(async candidate => { log.push('enterprise:' + prepared.get(candidate.id)!.name); }),
    startTest: vi.fn(async candidate => { log.push('test-start:' + prepared.get(candidate.id)!.name); return start('capability'); }),
    taskTest: vi.fn(async (candidate, task, action) => {
      const name = prepared.get(candidate.id)!.name;
      log.push('test:' + name);
      if (options.failTask?.(nodeOf(task).name, action)) throw new Error('测试失败：' + name);
      move(task.task.id.split(':')[0], action);
    }),
    plainStart: vi.fn(async () => start('plain')),
    plainTask: vi.fn(async (task, action) => { log.push('plain:' + nodeOf(task).name + ':' + action); move(task.task.id.split(':')[0], action); }),
    openTask: vi.fn(async id => view(id)),
    pathTo: nodeId => {
      const index = NODES.findIndex(node => node.id === nodeId);
      if (index < 0) return undefined;
      return NODES.slice(0, index).map(node => ({ nodeId: node.id, action: (['approve', 'complete', 'submit'] as const).find(item => node.actions.includes(item))! }));
    },
    format: reason => reason instanceof Error ? reason.message : String(reason),
    onRow: (id, state) => { (rowStates[id] ??= []).push(state); },
  };
  return { deps, log, instances, rowStates, deployment };
}
const statuses = (result: Record<string, RowState>) => Object.values(result).map(state => state.status);

describe('publish-all orchestration', () => {
  it('publishes the 16 capabilities of the recruiting business through 4 instances', async () => {
    const server = fakeServer();
    const rows = planCapabilities(version());
    const result = await runPublishAll(server.deps, rows);
    expect(statuses(result).every(status => status === 'published')).toBe(true);
    expect(server.instances.size).toBe(4);
    expect(server.deployment).toHaveBeenCalledTimes(1);
    expect(server.deps.plainStart).toHaveBeenCalledTimes(3);
    expect(server.deps.startTest).toHaveBeenCalledTimes(1);
    expect(server.deps.publish).toHaveBeenCalledTimes(16);
    // reject capabilities run on their own instances and are never exercised on the main one
    const log = server.log;
    expect(log.filter(line => line.startsWith('test:') && line.includes('驳回'))).toHaveLength(3);
    expect(log.filter(line => line.startsWith('plain:') && line.endsWith(':reject'))).toHaveLength(0);
    // prepare -> test -> publish for the first capability
    const index = (text: string) => log.indexOf(text);
    expect(index('prepare:发起「测试业务」')).toBeLessThan(index('test-start:发起「测试业务」'));
    expect(index('test-start:发起「测试业务」')).toBeLessThan(index('publish:发起「测试业务」'));
    expect(index('publish:发起「测试业务」')).toBeLessThan(index('query:查询「测试业务」进度:inst-1'.replace('inst-1', log.find(line => line.startsWith('start:capability'))!.split(':')[2])));
    // claim goes through its capability, then the forward action (approve before complete)
    expect(index('test:办理「简历筛选」·认领')).toBeLessThan(index('test:办理「简历筛选」·批准'));
    expect(log.some(line => line.startsWith('plain:'))).toBe(true);
  });

  it('claims and forwards through ordinary actions when no capability test is pending', async () => {
    const server = fakeServer();
    const rows = planCapabilities(version({ capabilities: [capabilities()[0]] }));
    const result = await runPublishAll(server.deps, rows);
    expect(statuses(result)).toEqual(['published']);
    const plain = server.log.filter(line => line.startsWith('plain:'));
    expect(plain.slice(0, 3)).toEqual(['plain:提交应聘申请:submit', 'plain:简历筛选:claim', 'plain:简历筛选:approve']);
    expect(plain).not.toContainEqual(expect.stringContaining('reject'));
    expect(plain.at(-1)).toBe('plain:入职办理:complete');
  });

  it('isolates a failing step and marks later main-chain rows as dependent', async () => {
    const server = fakeServer({ failTask: (node, action) => node === '初试' && action === 'approve' });
    const rows = planCapabilities(version());
    const result = await runPublishAll(server.deps, rows);
    const state = (name: string) => result[byName(rows, name).capabilityId];
    expect(state('办理「初试」·批准')).toMatchObject({ status: 'failed' });
    expect(state('办理「复试」·批准').status).toBe('dependent');
    expect(state('办理「复试」·批准').reason).toContain('依赖的测试流程未完成');
    expect(state('办理「入职办理」·完成').status).toBe('dependent');
    expect(state('办理「简历筛选」·批准').status).toBe('published');
    expect(state('查询「测试业务」进度').status).toBe('published');
    expect(state('办理「复试」·驳回').status).toBe('published');
    expect(state('办理「初试」·驳回').status).toBe('published');
  });

  const withTransferCapability = () => {
    const base = version();
    const runtime = structuredClone(base.blueprint.runtime_definition)!;
    const task = runtime.human_tasks.find(item => item.node_id === NODES[5].id)!;
    (task.actions as unknown[]).push({ action: 'transfer', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true, target_scope: { role_ids: [ROLE.clerk], organization_unit_ids: [] } });
    return version({
      capabilities: [...capabilities(), capability(50, '办理「入职办理」·转交', 'Action', 'transfer', [ROLE.clerk], [u(33)])],
      runtime_definition: runtime,
    });
  };

  it('tests a transfer capability on a dedicated instance with an eligible target', async () => {
    const rows = planCapabilities(withTransferCapability());
    const server = fakeServer({ extraActions: { 入职办理: [{ action: 'transfer', enabled: true, eligibleTargetIds: ['target-1'] }] } });
    const result = await runPublishAll(server.deps, rows);
    const row = byName(rows, '办理「入职办理」·转交');
    expect(result[row.capabilityId].status).toBe('published');
    expect(server.deps.taskTest).toHaveBeenCalledWith(expect.anything(), expect.anything(), 'transfer', expect.anything(), 'target-1');
  });

  it('reports an unresolvable transfer target instead of a contract failure', async () => {
    const rows = planCapabilities(withTransferCapability());
    const server = fakeServer({ extraActions: { 入职办理: [{ action: 'transfer', enabled: false, eligibleTargetIds: [] }] } });
    const result = await runPublishAll(server.deps, rows);
    const row = byName(rows, '办理「入职办理」·转交');
    expect(result[row.capabilityId].status).toBe('failed');
    expect(result[row.capabilityId].reason).toContain('目标范围内没有合格的接收人');
  });

  it('retries only the failed rows on their own path instances without re-testing published ones', async () => {
    const server = fakeServer({ failTask: (node, action) => node === '初试' && action === 'approve' });
    const rows = planCapabilities(version());
    const first = await runPublishAll(server.deps, rows);
    const retryIds = new Set(rows.filter(row => ['failed', 'dependent'].includes(first[row.capabilityId].status)).map(row => row.capabilityId));
    expect(retryIds.size).toBeGreaterThan(0);
    const healthy = fakeServer();
    const next = await runPublishAll(healthy.deps, rows.map(row => ({ ...row, published: first[row.capabilityId].status === 'published' })), retryIds);
    expect(statuses(next).every(status => status === 'published')).toBe(true);
    expect(healthy.deps.startTest).not.toHaveBeenCalled();
    expect((healthy.deps.plainStart as ReturnType<typeof vi.fn>).mock.calls.length).toBeGreaterThan(0);
    expect((healthy.deps.plainStart as ReturnType<typeof vi.fn>).mock.calls.length).toBeLessThanOrEqual(retryIds.size);
    expect(healthy.deps.publish).toHaveBeenCalledTimes(retryIds.size);
    expect(healthy.deps.queryTest).not.toHaveBeenCalled();
    const retested = (healthy.deps.prepare as ReturnType<typeof vi.fn>).mock.calls.map(call => (call[0] as CapabilityPlanRow).capabilityId);
    expect(new Set(retested)).toEqual(retryIds);
  });

  it('fails every row with a readable reason when the deployment cannot be ensured', async () => {
    const server = fakeServer();
    server.deployment.mockRejectedValue(new Error('测试部署尚未就绪'));
    const result = await runPublishAll(server.deps, planCapabilities(version()));
    expect(statuses(result).every(status => status === 'failed')).toBe(true);
    expect(Object.values(result)[0].reason).toBe('测试部署尚未就绪');
    expect(server.deps.prepare).not.toHaveBeenCalled();
  });

  it('skips blocked and ambiguous rows and never runs without anything to do', async () => {
    const server = fakeServer();
    const rows = planCapabilities(version({ capabilities: [capability(1, '查询', 'Query', null, [ROLE.screen], [u(30)])] }));
    const result = await runPublishAll(server.deps, rows);
    expect(Object.values(result)[0].status).toBe('skipped');
    expect(server.deployment).not.toHaveBeenCalled();
  });
});

const blocked = () => new HttpResponseError(409, 'conflict', '服务请求失败（409）', 'authoritative_dependencies_required');

describe('version-level prepare failure', () => {
  it('stops before any instance is started and fails every row with the version-level reason', async () => {
    const server = fakeServer();
    (server.deps.prepare as ReturnType<typeof vi.fn>).mockRejectedValue(blocked());
    const result = await runPublishAll(server.deps, planCapabilities(version()));
    expect(statuses(result).every(status => status === 'failed')).toBe(true);
    expect(Object.values(result).every(state => state.reason === VERSION_BLOCKED_MESSAGE)).toBe(true);
    expect(server.deps.plainStart).not.toHaveBeenCalled();
    expect(server.deps.startTest).not.toHaveBeenCalled();
    expect(server.deps.publish).not.toHaveBeenCalled();
    expect(server.instances.size).toBe(0);
  });

  it('recognises only a 409 with the dependency code', () => {
    expect(isVersionBlocked(blocked())).toBe(true);
    expect(isVersionBlocked(new HttpResponseError(409, 'conflict', 'x'))).toBe(false);
    expect(isVersionBlocked(new HttpResponseError(403, 'permission', 'x', 'authoritative_dependencies_required'))).toBe(false);
    expect(isVersionBlocked(new Error('x'))).toBe(false);
  });

  it('keeps the per-row behaviour for other prepare failures', async () => {
    const server = fakeServer();
    const prepare = server.deps.prepare as ReturnType<typeof vi.fn>;
    const original = prepare.getMockImplementation() as (row: CapabilityPlanRow) => Promise<unknown>;
    prepare.mockImplementation(async (row: CapabilityPlanRow) => {
      if (row.operation === 'start') throw new Error('候选暂时无法生成');
      return original(row);
    });
    const result = await runPublishAll(server.deps, planCapabilities(version({ capabilities: [capabilities()[0], capabilities()[1]] })));
    expect(server.deps.plainStart).toHaveBeenCalledTimes(1);
    const states = Object.values(result);
    expect(states.filter(state => state.status === 'failed').map(state => state.reason)).toContain('候选暂时无法生成');
    expect(states.some(state => state.status === 'published')).toBe(true);
  });
});

describe('tasks the engine could not assign', () => {
  const reasons: [string | null, string][] = [
    ['required_human_unavailable', '「提交应聘申请」指定的处理人当前不可用（未启用、资料不全或没有该步骤所需的业务角色），测试流程无法继续。'],
    ['no_eligible_human', '「提交应聘申请」没有可处理的人员（无人持有所需业务角色），测试流程无法继续。'],
    ['assignment_rule_unresolved', '「提交应聘申请」的分配规则无法确定处理人，测试流程无法继续。'],
    ['assignment_rule_not_unique', '「提交应聘申请」的分配规则无法确定处理人，测试流程无法继续。'],
    ['something_else', '「提交应聘申请」需要人工介入，测试流程无法继续。'],
    [null, '「提交应聘申请」需要人工介入，测试流程无法继续。'],
  ];
  it.each(reasons)('words %s readably', (code, text) => {
    expect(interventionReason(code, '提交应聘申请')).toBe(text);
  });

  it('marks the main chain dependent and gives reject rows the same reason', async () => {
    const server = fakeServer();
    const reason = interventionReason('required_human_unavailable', '提交应聘申请');
    (server.deps.openTask as ReturnType<typeof vi.fn>).mockRejectedValue(new Error(reason));
    const rows = planCapabilities(version());
    const result = await runPublishAll(server.deps, rows);
    const byRow = (name: string) => result[byName(rows, name).capabilityId];
    expect(byRow('办理「提交应聘申请」').status).toBe('dependent');
    expect(byRow('办理「提交应聘申请」').reason).toBe('依赖的测试流程未完成：' + reason);
    expect(byRow('办理「简历筛选」·驳回').status).toBe('failed');
    expect(byRow('办理「简历筛选」·驳回').reason).toBe(reason);
    expect(Object.values(result).some(state => state.reason === '测试流程已结束，但没有走到此步骤')).toBe(false);
    expect(Object.values(result).some(state => state.reason?.includes('没有走到「驳回」'))).toBe(false);
  });

  it('names the step and the real reason when no action can advance it, on the main path', async () => {
    const server = fakeServer();
    const real = server.deps.openTask as ReturnType<typeof vi.fn>;
    const stuck = (view: TaskView | undefined): TaskView | undefined => view && { ...view, actions: view.actions.map(item => ({ ...item, enabled: false, failure: { code: 'access_denied' } })) };
    const original = real.getMockImplementation() as (id: string) => Promise<TaskView | undefined>;
    real.mockImplementation(async (id: string) => stuck(await original(id)));
    server.deps.explainStuck = async current => stuckMessage(current, '审批', ['张占锋']);
    const rows = planCapabilities(version());
    const result = await runPublishAll(server.deps, rows);
    expect(Object.values(result).some(state => state.reason?.includes('只能由指定办理人（张占锋）办理'))).toBe(true);
    expect(Object.values(result).some(state => state.reason?.includes('当前步骤没有可执行的前进动作'))).toBe(false);
  });

  it('only reports a finished flow when the instance actually finished', async () => {
    const server = fakeServer();
    (server.deps.openTask as ReturnType<typeof vi.fn>).mockResolvedValue(undefined);
    const rows = planCapabilities(version({ capabilities: [capabilities()[0], capabilities()[2]] }));
    const result = await runPublishAll(server.deps, rows);
    expect(Object.values(result).some(state => state.reason?.includes('测试流程已结束'))).toBe(true);
  });
});

describe('role preflight for applicant nodes', () => {
  const SUBMIT_ROLE = u(150);
  const bound = () => version({
    requirements: [
      { id: u(160), kind: 'business_role', description: '应聘者', source_node_id: NODES[0].id, origin: 'blueprint_analysis', mandatory: true, confirmed: true },
      { id: u(161), kind: 'business_role', description: '审核', source_node_id: NODES[1].id, origin: 'blueprint_analysis', mandatory: true, confirmed: true },
    ],
    bindings: [
      { requirement_id: u(160), reference: { resource_id: SUBMIT_ROLE, version: 'v1' }, confirmed_by: u(1), confirmed_at: 'x' },
      { requirement_id: u(161), reference: { resource_id: ROLE.screen, version: 'v1' }, confirmed_by: u(1), confirmed_at: 'x' },
    ],
  });

  it('adds the node role of an applicant submit node to the scope roles of the pool nodes', () => {
    const summary = summarizePlan(bound(), planCapabilities(bound()));
    expect(summary.roles.sort()).toEqual([SUBMIT_ROLE, ROLE.screen, ROLE.first, ROLE.second, ROLE.clerk].sort());
  });

  it('mirrors the backend single-confirmed-requirement rule', () => {
    const blueprint = bound().blueprint;
    expect(nodeRole(blueprint, NODES[0].id)).toBe(SUBMIT_ROLE);
    expect(nodeRole(blueprint, NODES[2].id)).toBeNull();
    const twice = { ...blueprint, requirements: [...blueprint.requirements, { ...blueprint.requirements[0], id: u(162) }] };
    expect(nodeRole(twice, NODES[0].id)).toBeNull();
    const unconfirmed = { ...blueprint, requirements: blueprint.requirements.map(need => ({ ...need, confirmed: false })) };
    expect(nodeRole(unconfirmed, NODES[0].id)).toBeNull();
    const unbound = { ...blueprint, bindings: [] };
    expect(nodeRole(unbound, NODES[0].id)).toBeNull();
    const task = blueprint.runtime_definition!.human_tasks.find(item => item.node_id === NODES[1].id)!;
    expect(requiredNodeRoles(blueprint, task)).toEqual([ROLE.screen]);
  });

  it('does not change the by-role narrowing of ambiguous task capabilities', () => {
    const rows = planCapabilities(bound());
    expect(rows.every(row => row.blocked === null)).toBe(true);
  });
});

describe('preflight text for file fields', () => {
  const fileVersion = () => version({
    fields: [{ id: u(31), name: '简历附件', field_type: 'file', required: true, validation, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null, code: null }],
    ui_fields: [{ field_id: u(31), label: '简历附件', section: 'x', order: 0, visible: true, editable: true, node_ids: [] }],
  });

  it('announces the automatic test file instead of skipping the field', () => {
    const [datum] = generateTestData(fileVersion(), [u(31)]);
    expect(datum.skipped).toBe('将自动上传测试文件 测试-简历附件.txt');
    expect(datum.skipped).not.toContain('暂不支持自动填写附件');
    expect(datum.value).toBeUndefined();
    expect(dataRecord([datum])).toEqual({});
  });
});

describe('external query capabilities', () => {
  const external = () => {
    const base = version().blueprint.runtime_definition!;
    return version({
      capabilities: [capability(1, '外部查询', 'Query', null, [ROLE.screen], [u(30)], [u(31)])],
      runtime_definition: { ...base, capability_queries: [{ declaration_id: u(201) }] },
    });
  };
  it('maps a bound Query to enterprise_query even with input fields and hidden outputs', () => {
    const rows = planCapabilities(external());
    expect(rows[0]).toMatchObject({ operation: 'enterprise_query', blocked: null });
    expect(rowRunnable(rows[0])).toBe(true);
  });
  it('tests and publishes it without a workflow instance', async () => {
    const server = fakeServer();
    const rows = planCapabilities(external());
    const result = await runPublishAll(server.deps, rows);
    expect(result[u(201)].status).toBe('published');
    expect(server.deps.enterpriseTest).toHaveBeenCalledTimes(1);
    expect(server.deps.queryTest).not.toHaveBeenCalled();
    expect(server.instances.size).toBe(0);
  });
});

describe('external write capabilities', () => {
  const external = () => {
    const base = version().blueprint.runtime_definition!;
    return version({
      capabilities: [capability(1, '外部写入', 'Action', 'start', [ROLE.screen], [u(30)])],
      runtime_definition: { ...base, capability_actions: [{ declaration_id: u(201) }] },
    });
  };
  it('maps a bound Action to enterprise_action ahead of the workflow operation', () => {
    const rows = planCapabilities(external());
    expect(rows[0]).toMatchObject({ operation: 'enterprise_action', blocked: null });
    expect(rowRunnable(rows[0])).toBe(true);
  });
  it('tests it through the queued flow and publishes without a workflow instance', async () => {
    const server = fakeServer();
    const result = await runPublishAll(server.deps, planCapabilities(external()));
    expect(result[u(201)].status).toBe('published');
    expect(server.deps.enterpriseTest).toHaveBeenCalledTimes(1);
    expect(server.deps.startTest).not.toHaveBeenCalled();
    expect(server.instances.size).toBe(0);
  });
});

describe('why a step cannot be advanced', () => {
  const view = (state: 'unclaimed' | 'assigned', actions: Array<{ action: string; enabled: boolean; failure?: { code: string } | null }>): TaskView =>
    ({ task: { id: 't', nodeId: 'n', state, revision: 1 }, actions: actions as TaskView['actions'], editableFieldIds: [] });
  const denied = (code: string) => view('unclaimed', [{ action: 'claim', enabled: false, failure: { code } }, { action: 'approve', enabled: false, failure: { code: 'access_denied' } }]);
  it.each([
    ['access_denied', '「方案部张占锋审批」只能由指定办理人（张占锋）办理，当前测试人不是该步骤的办理人，测试流程无法继续。'],
    ['task_action_not_available', '「方案部张占锋审批」只能由指定办理人（张占锋）办理，当前测试人不是该步骤的办理人，测试流程无法继续。'],
    ['self_approval_denied', '「方案部张占锋审批」不允许发起人审批自己的申请，需要由其他办理人（张占锋）办理，测试流程无法继续。'],
    ['task_rule_not_satisfied', '「方案部张占锋审批」尚未满足该步骤的办理条件（规则），请先补全测试数据，测试流程无法继续。'],
    ['task_revision_or_state_conflict', '「方案部张占锋审批」步骤状态刚刚发生变化，请稍后重试，测试流程无法继续。'],
    ['something_new', '「方案部张占锋审批」当前不能办理（原因代码：something_new），测试流程无法继续。'],
  ])('maps %s', (code, expected) => {
    expect(stuckMessage(denied(code), '方案部张占锋审批', ['张占锋'])).toBe(expected);
  });
  it('falls back to 指定办理人 without a name and to the generic text without any failure', () => {
    expect(stuckMessage(denied('access_denied'), 'A', [])).toContain('只能由指定办理人办理');
    expect(stuckMessage(view('assigned', [{ action: 'approve', enabled: false }]), 'A', [])).toBe('「A」没有可执行的前进动作，测试流程无法继续。');
  });
  it('uses the claim failure first for an unclaimed task and lists at most three handlers', () => {
    expect(stuckMessage(denied('self_approval_denied'), 'A', ['甲', '乙', '丙', '丁'])).toContain('甲、乙、丙 等 4 人');
  });
});
