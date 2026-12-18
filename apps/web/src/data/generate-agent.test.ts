import { describe, expect, it, vi } from 'vitest';
import type { AgentBusinessGroup, AgentConfiguration, AgentDraft, FrozenAgentVersion } from './agent-assembly';
import {
  checkAgentModel, existingAgentsWithBusiness, preflightBlockers, runGenerateAgent,
  selectBusinessPublications, type GenerateDeps, type GenerateStep, type StepState,
} from './generate-agent';
import type { ModelApproval } from './model-approvals';
import type { ModelDefaultItem } from './model-defaults';

const u = (n: number) => 'a9200000-0000-4000-8000-' + String(n).padStart(12, '0');
const BUSINESS = u(1);
const group = (revision: number, ids: string[], over: Partial<AgentBusinessGroup> = {}): AgentBusinessGroup => ({
  key: BUSINESS + ':v' + revision, businessId: BUSINESS, versionId: u(50 + revision), hash: 'a'.repeat(64), revision, name: '招聘', purpose: '招聘流程', selectable: true,
  capabilities: ids.map(id => ({ publicationId: id, candidateId: u(0), capabilityId: u(0), name: '能力' + id.slice(-2), kind: 'Action' as const, version: '1', operation: 'start' as const, semantics: '', sideEffects: '', inputFields: [], outputFields: [], selectable: true })), ...over,
});
const config = (name: string, ids: string[], policy: AgentConfiguration['model_policy'] = null): AgentConfiguration => ({ name, description: '', instruction: '', model_policy: policy, publication_ids: ids, extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } });
const draft = (id: string, revision: number, configuration: AgentConfiguration): AgentDraft => ({ id, revision, configuration, created_by: u(9), created_at: 'x', updated_at: 'x' });
const item = (over: Partial<ModelDefaultItem> = {}): ModelDefaultItem => ({ purpose: 'agent_default', registry_id: u(70), model_name: 'DeepSeek 对话', type_required: 'Chat', status: 'set', revision: 1, ...over });
const approval = (over: Partial<ModelApproval> = {}): ModelApproval => ({ registry_id: u(70), registry_revision: 10, revision: 2, status: 'active', purposes: ['business_analysis', 'agent'], protocol: null, endpoint: null, allowed_addresses: [], resolved_addresses: [], currency: null, input_minor_units_per_million: null, output_minor_units_per_million: null, price_reference: null, valid_until: null, destination_id: null, approved_by: null, approved_at: null, reason: null, revoked: false, ...over });

describe('publication selection', () => {
  it('uses only the newest version and reports the others', () => {
    const result = selectBusinessPublications([group(2, [u(11)]), group(5, [u(12), u(13)]), group(3, [u(14)])], BUSINESS)!;
    expect(result.group.revision).toBe(5);
    expect(result.otherVersions).toBe(2);
  });
  it('ignores other businesses, disabled and empty groups', () => {
    expect(selectBusinessPublications([group(2, [u(11)], { businessId: u(99) }), group(3, [u(12)], { selectable: false }), group(4, [])], BUSINESS)).toBeUndefined();
  });
});

describe('existing agent detection', () => {
  const ids = new Set([u(11)]);
  const version = (agent: string, revision: number, publications: string[]): FrozenAgentVersion => ({ id: u(80 + revision), agent_id: agent, revision, configuration: config('x', publications), capabilities: [], integrity_hash: 'b'.repeat(64), actor_id: u(9), trace_id: u(9), frozen_at: 'x' });
  it('finds drafts and latest versions that include the business', () => {
    const agents = [draft(u(20), 2, config('草稿含', [u(11)])), draft(u(21), 3, config('版本含', [])), draft(u(22), 1, config('无关', [u(99)])), draft(u(23), 2, config('旧版本含', []))];
    const versions = { [u(21)]: [version(u(21), 2, [u(11)])], [u(23)]: [version(u(23), 1, [u(11)]), version(u(23), 2, [])] };
    expect(existingAgentsWithBusiness(agents, versions, ids).map(agent => agent.name)).toEqual(['草稿含', '版本含']);
  });
  it('with the business id, also finds an agent whose latest version uses an earlier version of the business', () => {
    const restored = { ...version(u(24), 3, [u(50)]), capabilities: [{ business_id: BUSINESS }] } as unknown as FrozenAgentVersion;
    const elsewhere = { ...version(u(25), 1, [u(51)]), capabilities: [{ business_id: u(99) }] } as unknown as FrozenAgentVersion;
    const agents = [draft(u(24), 4, config('撤销后', [u(50)])), draft(u(25), 1, config('其他业务', [u(51)]))];
    const versions = { [u(24)]: [restored], [u(25)]: [elsewhere] };
    expect(existingAgentsWithBusiness(agents, versions, ids).map(agent => agent.name)).toEqual([]);
    expect(existingAgentsWithBusiness(agents, versions, ids, BUSINESS).map(agent => agent.name)).toEqual(['撤销后']);
  });
});

describe('preflight', () => {
  const selection = selectBusinessPublications([group(2, [u(11)])], BUSINESS);
  const okModel = checkAgentModel(item(), 10, approval());
  const base = { name: '招聘智能体', model: okModel, selection, existing: [], confirmDuplicate: false };
  it('passes when everything is available', () => { expect(preflightBlockers(base)).toEqual([]); });
  it('blocks without a default model or with an unusable approval', () => {
    expect(checkAgentModel(item({ status: 'unset', registry_id: null, model_name: null }), undefined, undefined).reason).toContain('请先在系统设置');
    expect(checkAgentModel(item(), 10, undefined).reason).toContain('未批准');
    expect(checkAgentModel(item(), 10, approval({ status: 'stale' })).reason).toContain('模型已修改，需重新批准');
    expect(checkAgentModel(item(), 10, approval({ status: 'reapproval_required' })).reason).toContain('批准人已停用或失去权限');
    expect(checkAgentModel(item(), 10, approval({ purposes: ['connection_test'] })).reason).toContain('智能体」用途');
    expect(checkAgentModel(item(), 10, approval({ status: 'expired' })).ok).toBe(false);
    expect(preflightBlockers({ ...base, model: checkAgentModel(item(), 10, approval({ status: 'revoked' })) })).toHaveLength(1);
  });
  it('requires a name, a publication and the duplicate confirmation', () => {
    expect(preflightBlockers({ ...base, name: ' ' })).toHaveLength(1);
    expect(preflightBlockers({ ...base, selection: undefined })).toHaveLength(1);
    expect(preflightBlockers({ ...base, existing: [{ id: u(20), name: 'X' }] })).toEqual(['已有智能体包含该业务，如需另建请勾选确认。']);
    expect(preflightBlockers({ ...base, existing: [{ id: u(20), name: 'X' }], confirmDuplicate: true })).toEqual([]);
  });
});

/* ---------------------------------- orchestration ---------------------------------- */

const input = { businessName: '招聘', name: '招聘智能体', purpose: '招聘流程', publicationIds: [u(11), u(12)], model: { id: u(70), revision: 10 } };
function fakeDeps() {
  const agentId = u(100);
  let current: AgentDraft | undefined;
  const calls: string[] = [];
  const steps: [GenerateStep, StepState][] = [];
  const deps = {
    createAgent: vi.fn(async (configuration: AgentConfiguration) => { calls.push('create'); current = draft(agentId, 1, configuration); return current; }),
    getAgent: vi.fn(async () => { calls.push('get'); return current!; }),
    saveAgent: vi.fn(async (_id: string, expected: number, configuration: AgentConfiguration) => { calls.push('save'); if (expected !== current!.revision) throw new Error('revision'); current = draft(agentId, expected + 1, configuration); return current; }),
    freeze: vi.fn(async (_id: string, expected: number) => { calls.push('freeze'); return { id: u(300), agent_id: agentId, revision: expected } as FrozenAgentVersion; }),
    format: (reason: unknown) => reason instanceof Error ? reason.message : String(reason),
    onStep: (step: GenerateStep, state: StepState) => { steps.push([step, state]); },
  } satisfies GenerateDeps;
  return { deps, calls, steps, agentId, current: () => current };
}
const finalStates = (steps: [GenerateStep, StepState][]) => Object.fromEntries(steps.map(([step, state]) => [step, state.status]));

describe('generate agent orchestration', () => {
  it('creates, selects, chooses the model directly and freezes in order with exact payloads', async () => {
    const f = fakeDeps();
    const result = await runGenerateAgent(f.deps, input);
    expect(result.failed).toBeUndefined();
    expect(f.calls.filter(call => ['create', 'save', 'freeze'].includes(call))).toEqual(['create', 'save', 'save', 'freeze']);
    expect(f.deps.createAgent.mock.calls[0][0].model_policy).toBeNull();
    expect(f.deps.saveAgent.mock.calls[0].slice(0, 2)).toEqual([f.agentId, 1]);
    expect(f.deps.saveAgent.mock.calls[0][2].publication_ids).toEqual([u(11), u(12)]);
    expect(f.deps.saveAgent.mock.calls[1].slice(0, 2)).toEqual([f.agentId, 2]);
    expect(f.deps.saveAgent.mock.calls[1][2].model).toEqual({ resource_id: u(70), version: '10' });
    expect(f.deps.freeze).toHaveBeenCalledWith(f.agentId, 3);
    expect(finalStates(f.steps)).toEqual({ create: 'done', select: 'done', model: 'done', freeze: 'done' });
  });

  it.each([
    ['create', (f: ReturnType<typeof fakeDeps>) => f.deps.createAgent.mockRejectedValueOnce(new Error('创建失败'))],
    ['select', (f: ReturnType<typeof fakeDeps>) => f.deps.saveAgent.mockRejectedValueOnce(new Error('保存失败'))],
    ['freeze', (f: ReturnType<typeof fakeDeps>) => f.deps.freeze.mockRejectedValueOnce(new Error('冻结失败'))],
  ] as const)('resumes from a failed %s step without redoing completed work', async (step, fail) => {
    const f = fakeDeps();
    fail(f);
    const first = await runGenerateAgent(f.deps, input);
    expect(first.failed).toBe(step);
    expect(f.steps.find(([name, state]) => name === step && state.status === 'failed')?.[1].reason).toMatch(/失败/);
    const creates = f.deps.createAgent.mock.calls.length;
    const second = await runGenerateAgent(f.deps, input, first.progress, step);
    expect(second.failed).toBeUndefined();
    expect(f.deps.createAgent.mock.calls.length).toBe(step === 'create' ? creates + 1 : creates);
    expect(f.current()!.configuration.publication_ids).toEqual([u(11), u(12)]);
    expect(f.current()!.configuration.model).toEqual({ resource_id: u(70), version: '10' });
    expect(f.deps.freeze).toHaveBeenCalledTimes(step === 'freeze' ? 2 : 1);
  });

  it('does not save again when the chosen model and capabilities are already in place', async () => {
    const g = fakeDeps();
    await runGenerateAgent(g.deps, input);
    g.deps.saveAgent.mockClear(); g.deps.freeze.mockClear();
    const again = await runGenerateAgent(g.deps, input, { agentId: g.agentId }, 'select');
    expect(again.failed).toBeUndefined();
    expect(g.deps.saveAgent).not.toHaveBeenCalled();
    expect(g.deps.freeze).toHaveBeenCalledTimes(1);
  });
});

describe('agents that assemble a 问数 model', () => {
  const draft = (id: string, name: string, models: string[]) => ({ id, configuration: { name, data_qa_models: models } }) as never;
  const frozen = (revision: number, models: string[]) => ({ revision, configuration: { data_qa_models: models } }) as never;
  it('relates agents by the draft or the latest frozen version', async () => {
    const { existingAgentsWithDataQa } = await import('./generate-agent');
    const agents = [draft('a1', '草稿含', ['m1']), draft('a2', '版本含', []), draft('a3', '旧版本含', []), draft('a4', '都不含', ['m2'])];
    const versions = { a2: [frozen(1, []), frozen(2, ['m1'])], a3: [frozen(1, ['m1']), frozen(2, [])], a4: [] };
    expect(existingAgentsWithDataQa(agents, versions, 'm1').map(agent => agent.name)).toEqual(['草稿含', '版本含']);
    expect(existingAgentsWithDataQa(agents, versions, 'none')).toEqual([]);
  });
  it('offers routing targets for business capabilities and/or 问数 models', async () => {
    const { hasRoutingTargets } = await import('../features/AgentRoutingPanel');
    expect(hasRoutingTargets({ capabilities: [], configuration: { data_qa_models: ['m1'] } } as never)).toBe(true);
    expect(hasRoutingTargets({ capabilities: [{}], configuration: {} } as never)).toBe(true);
    expect(hasRoutingTargets({ capabilities: [], configuration: {} } as never)).toBe(false);
  });
});
