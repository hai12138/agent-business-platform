import type { AgentBusinessGroup, AgentConfiguration, AgentDraft, FrozenAgentVersion } from './agent-assembly';
import { approvalStatusLabels, type ModelApproval } from './model-approvals';
import type { ModelDefaultItem } from './model-defaults';

/* ------------------------------------------------------------------ preflight helpers (pure) */

export interface BusinessPublicationSelection {
  group: AgentBusinessGroup;
  /** Other published versions of the same business that are not used. */
  otherVersions: number;
}

/** Enabled publications of this business; only the newest version is used. */
export function selectBusinessPublications(groups: readonly AgentBusinessGroup[], businessId: string): BusinessPublicationSelection | undefined {
  const own = groups.filter(group => group.businessId === businessId && group.selectable && group.capabilities.length);
  if (!own.length) return undefined;
  const newest = [...own].sort((a, b) => b.revision - a.revision)[0];
  return { group: newest, otherVersions: own.length - 1 };
}

export interface ExistingAgent { id: string; name: string }
/** Agents whose current draft or latest frozen version already contains a publication of this business: one of
 * `publicationIds` (the newest version's), or, when `businessId` is given, a capability of any version of it — an
 * agent restored to an earlier business version (e.g. by undoing a repair) is still this business's agent. */
export function existingAgentsWithBusiness(
  agents: readonly AgentDraft[], versions: Readonly<Record<string, readonly FrozenAgentVersion[]>>, publicationIds: ReadonlySet<string>, businessId?: string,
): ExistingAgent[] {
  const result: ExistingAgent[] = [];
  for (const agent of agents) {
    const latest = [...(versions[agent.id] ?? [])].sort((a, b) => b.revision - a.revision)[0];
    const ids = [...agent.configuration.publication_ids, ...(latest?.configuration.publication_ids ?? [])];
    const ownsBusiness = !!businessId && !!latest?.capabilities.some(item => item.business_id === businessId);
    if (ownsBusiness || ids.some(id => publicationIds.has(id))) result.push({ id: agent.id, name: agent.configuration.name });
  }
  return result;
}

/** Agents whose current draft or latest frozen version assembles this 问数 model. */
export function existingAgentsWithDataQa(
  agents: readonly AgentDraft[], versions: Readonly<Record<string, readonly FrozenAgentVersion[]>>, modelId: string,
): ExistingAgent[] {
  return agents.filter(agent => {
    const latest = [...(versions[agent.id] ?? [])].sort((a, b) => b.revision - a.revision)[0];
    return [...(agent.configuration.data_qa_models ?? []), ...(latest?.configuration.data_qa_models ?? [])].includes(modelId);
  }).map(agent => ({ id: agent.id, name: agent.configuration.name }));
}

export interface ModelCheck { ok: boolean; reason: string; registryId: string | null; registryRevision: number | null; name: string | null; linkToModel: boolean }
export function checkAgentModel(
  item: ModelDefaultItem | undefined, registryRevision: number | undefined, approval: ModelApproval | undefined,
): ModelCheck {
  const unset = { ok: false, registryId: null, registryRevision: null, name: null, linkToModel: false };
  if (!item || item.status === 'unset' || !item.registry_id) return { ...unset, reason: '请先在系统设置 → 模型配置中设置默认智能体模型。' };
  const base = { registryId: item.registry_id, registryRevision: registryRevision ?? null, name: item.model_name, linkToModel: true };
  if (item.status === 'unavailable' || registryRevision === undefined) return { ...base, ok: false, reason: '默认智能体模型当前不可用，请在模型配置中检查或重新设置。' };
  if (!approval || approval.status !== 'active') {
    return { ...base, ok: false, reason: '默认智能体模型尚未获得可用的使用批准：' + (approval ? approvalStatusLabels[approval.status] : '未批准') + '。' };
  }
  if (!approval.purposes.includes('agent')) return { ...base, ok: false, reason: '默认智能体模型的使用批准没有包含「智能体」用途，请在模型配置中补充批准。' };
  return { ...base, ok: true, reason: '' };
}

export interface PreflightInput {
  name: string; model: ModelCheck; selection: BusinessPublicationSelection | undefined;
  existing: readonly ExistingAgent[]; confirmDuplicate: boolean;
}
/** Every reason the generate button must stay disabled. */
export function preflightBlockers(input: PreflightInput): string[] {
  const blockers: string[] = [];
  if (!input.name.trim()) blockers.push('请填写智能体名称。');
  if (!input.selection) blockers.push('这个业务还没有已启用的能力发布。');
  if (!input.model.ok) blockers.push(input.model.reason);
  if (input.existing.length && !input.confirmDuplicate) blockers.push('已有智能体包含该业务，如需另建请勾选确认。');
  return blockers;
}

export function newAgentConfiguration(name: string, purpose: string): AgentConfiguration {
  return {
    name: name.trim(), description: purpose.trim(), instruction: '', model_policy: null, publication_ids: [], extra_knowledge: [],
    channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' },
    base_capabilities: ['current_time', 'attachments', 'knowledge_search'],
  };
}

/* ------------------------------------------------------------------ execution */

export type GenerateStep = 'create' | 'select' | 'model' | 'freeze';
export const GENERATE_STEPS: readonly GenerateStep[] = ['create', 'select', 'model', 'freeze'];
export const GENERATE_STEP_LABELS: Record<GenerateStep, string> = {
  create: '创建智能体', select: '加入业务能力', model: '选用模型', freeze: '生成测试版本',
};
export type StepStatus = 'pending' | 'running' | 'done' | 'failed';
export interface StepState { status: StepStatus; reason?: string }

export interface GenerateInput {
  businessName: string; name: string; purpose: string; publicationIds: string[];
  model: { id: string; revision: number };
}
export interface GenerateProgress { agentId?: string; revision?: number; version?: FrozenAgentVersion }
export interface GenerateDeps {
  createAgent(configuration: AgentConfiguration): Promise<AgentDraft>;
  getAgent(id: string): Promise<AgentDraft>;
  saveAgent(id: string, expected: number, configuration: AgentConfiguration): Promise<AgentDraft>;
  freeze(id: string, expected: number): Promise<FrozenAgentVersion>;
  format(reason: unknown): string;
  onStep(step: GenerateStep, state: StepState): void;
}

/** Sequential; each step re-reads current facts so a resume never repeats completed work. */
export async function runGenerateAgent(deps: GenerateDeps, input: GenerateInput, progress: GenerateProgress = {}, from: GenerateStep = 'create'): Promise<{ progress: GenerateProgress; failed?: GenerateStep }> {
  const state = { ...progress };
  const sameIds = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every(id => b.includes(id));
  const steps: Record<GenerateStep, () => Promise<void>> = {
    async create() {
      if (state.agentId) return;
      const draft = await deps.createAgent(newAgentConfiguration(input.name, input.purpose));
      state.agentId = draft.id; state.revision = draft.revision;
    },
    async select() {
      const draft = await deps.getAgent(state.agentId!);
      if (sameIds(draft.configuration.publication_ids, input.publicationIds)) { state.revision = draft.revision; return; }
      const saved = await deps.saveAgent(draft.id, draft.revision, { ...draft.configuration, publication_ids: [...input.publicationIds] });
      state.revision = saved.revision;
    },
    async model() {
      const draft = await deps.getAgent(state.agentId!);
      const chosen = draft.configuration.model;
      if (chosen && chosen.resource_id === input.model.id && chosen.version === String(input.model.revision)) { state.revision = draft.revision; return; }
      const saved = await deps.saveAgent(draft.id, draft.revision, { ...draft.configuration, model: { resource_id: input.model.id, version: String(input.model.revision) } });
      state.revision = saved.revision;
    },
    async freeze() {
      const draft = await deps.getAgent(state.agentId!);
      state.version = await deps.freeze(draft.id, draft.revision);
      state.revision = draft.revision;
    },
  };
  for (const step of GENERATE_STEPS) {
    if (GENERATE_STEPS.indexOf(step) < GENERATE_STEPS.indexOf(from) || step === 'freeze' && state.version) { deps.onStep(step, { status: 'done' }); continue; }
    deps.onStep(step, { status: 'running' });
    try { await steps[step](); deps.onStep(step, { status: 'done' }); }
    catch (reason) { deps.onStep(step, { status: 'failed', reason: deps.format(reason) }); return { progress: state, failed: step }; }
  }
  return { progress: state };
}
