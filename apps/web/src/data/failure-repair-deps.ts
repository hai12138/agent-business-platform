import { AgentAssemblyClient, type AgentConfiguration, type FrozenAgentVersion } from './agent-assembly';
import { AgentRuntimeTestClient, type AgentTestConfiguration } from './agent-runtime-test';
import type { AnalystConversation } from './analyst-contract';
import { createAnalystWorkspace, type AnalystWorkspaceService } from './analyst-workspace';
import type { Readiness } from './business-modeling-contract';
import type { BusinessBlueprint } from './business-modeling-contract';
import { completionGroups } from './business-wizard';
import { completionFactLabel } from '../features/BusinessWizardSteps';
import type { RecordModel } from './contracts';
import { realBlueprint } from './business-api';
import { BusinessTestPublicationClient } from './business-test-publication';
import { ConfiguredAnalystClient } from './model-execution';
import { ModelDefaultsClient, preferredModelDefault } from './model-defaults';
import { StopError, type FlowOutcome, type RepairDeps } from './failure-repair';
import {
  dataRecord, generateTestData, markPublished, planCapabilities, rowNeedsChoice, runPublishAll,
} from './publish-all';
import { isOpenInstance, terminateAll } from './runtime-terminate';
import { runtimeClient } from './runtime-client';
import { platform } from './service';
import { assignMissingRoles, readRoleStates } from './test-runtime-driver';
import { buildPublishAllDeps } from '../features/PublishAllCapabilities';
import { requiredNodeRoles } from './publish-all';
import { randomId } from './webcrypto';
import { relaxedRules } from './repair-safety';

const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));
const FLOW_POLLS = 90;
const PENDING_STATES = new Set(['NeedsConfirmation', 'MissingDependency', 'Conflict']);

/** Mandatory readiness facts still pending, labelled as the wizard completion step labels them. */
export function readinessGaps(readiness: Readiness, definition: BusinessBlueprint): string[] {
  return completionGroups(readiness).flatMap(group => group.facts.filter(fact => fact.mandatory && PENDING_STATES.has(fact.state)).map(fact => completionFactLabel(fact.key, definition)));
}
/** Capability list with new meanings and, as the capability editor demands, a new capability version. */
export function withDescriptions<T extends { id: string; version: string; semantics: string }>(capabilities: readonly T[], byCapability: ReadonlyMap<string, string>): T[] {
  return capabilities.map(item => byCapability.has(item.id) ? { ...item, semantics: byCapability.get(item.id) as string, version: nextCapabilityVersion(item.version) } : item);
}
export const nextCapabilityVersion = (version: string) => /^\d+$/.test(version) ? String(Number(version) + 1) : version.slice(0, 74) + '.1';
/** This business's publications are replaced by the new ones; other businesses keep their ids and the order. */
export function replacePublicationIds(current: readonly string[], own: ReadonlySet<string>, mapping: ReadonlyMap<string, string>): string[] {
  if (!mapping.size) return [...current];
  const kept = current.filter(id => !own.has(id));
  return [...kept, ...[...mapping.values()].filter(id => !kept.includes(id))];
}

export interface FlowEnv {
  analyst: Pick<AnalystWorkspaceService, 'send' | 'turn' | 'proposal' | 'confirm'>;
  conversation: AnalystConversation;
  businessRevision(): Promise<number>;
  invoke(conversation: AnalystConversation, turn: Awaited<ReturnType<AnalystWorkspaceService['send']>>): Promise<void>;
  key(): string;
  wait(): Promise<void>;
}
/** The wizard's calls in the wizard's order: send, dispatch, turn, proposal, confirm, proposal. */
export async function runFlowRequest(env: FlowEnv, request: string): Promise<FlowOutcome> {
  const { analyst, conversation } = env;
  const sent = await analyst.send(conversation, await env.businessRevision(), request, env.key());
  await env.invoke(conversation, sent);
  for (let i = 0; i < FLOW_POLLS; i++) {
    const turn = await analyst.turn(conversation, sent.id);
    if (turn.status === 'questions') return { kind: 'question', question: turn.questions[0] };
    if (turn.status === 'failed' || turn.status === 'cancelled') throw new Error('业务分析未完成，输入已保留');
    if (turn.status === 'proposal' && turn.proposal_id) {
      const proposal = await analyst.proposal(conversation, turn);
      await analyst.confirm(conversation, turn, proposal, await env.businessRevision(), env.key());
      await analyst.proposal(conversation, turn);
      return { kind: 'changed' };
    }
    await env.wait();
  }
  throw new Error('等待业务分析超时，请到向导查看');
}

/** The draft of a business back to the blueprint of one of its frozen versions; false when it already was. */
export async function restoreBusinessDraft(businessId: string, versionId: string): Promise<boolean> {
  const base = (await platform.http.businesses.versions(businessId)).find(item => item.id === versionId);
  if (!base) throw new Error('没有找到修复前的业务版本');
  const draft = await platform.http.businesses.get(businessId);
  if (JSON.stringify(realBlueprint(draft)) === JSON.stringify(base.blueprint)) return false;
  await platform.http.businesses.save(draft, base.blueprint);
  return true;
}

export interface RepairContext { businessId: string; ownerId: string; version: FrozenAgentVersion; configuration: AgentTestConfiguration; wizardLink: string }

/** Real clients behind the repair orchestration; every write is one step of the confirmed repair. */
export function buildRepairDeps(context: RepairContext): RepairDeps {
  const { businessId, ownerId, version } = context;
  const analyst = createAnalystWorkspace(platform);
  const configured = new ConfiguredAnalystClient(platform.http);
  const assembly = new AgentAssemblyClient(platform.http);
  const tests = new AgentRuntimeTestClient(platform.http);
  const capabilityOf = new Map(version.capabilities.map(item => [item.publication_id, item.capability_id]));
  let openBefore = new Set<string>();
  const conversation = async () => (await analyst.list(businessId)).find(item => item.owner_id === ownerId && item.status === 'active');
  const required = async () => (await conversation()) ?? Promise.reject(new StopError('需要由业务分析对话的创建人执行流程修复', { href: context.wizardLink, label: '打开业务分析对话' }));
  return {
    wizardLink: context.wizardLink,
    isConversationOwner: async () => !!(await conversation()),
    async sendFlow(request): Promise<FlowOutcome> {
      const owner = await required();
      const rows = await configured.models();
      const target = preferredModelDefault(await new ModelDefaultsClient(platform.http).defaults(), 'business_analysis', id => rows.some(row => row.id === id));
      const row = rows.find(item => item.id === target);
      if (!row) throw new Error('请先设置业务分析默认模型');
      return runFlowRequest({
        analyst, conversation: owner, businessRevision: async () => (await platform.http.businesses.get(businessId)).revision,
        invoke: (conversation, turn) => configured.invoke(row, conversation, turn), key: () => 'flow-repair-' + randomId(), wait: () => sleep(2000),
      }, request);
    },
    async capabilityExists(publicationId) {
      const id = capabilityOf.get(publicationId);
      return !!id && realBlueprint(await platform.http.businesses.get(businessId)).capabilities.some(item => item.id === id);
    },
    async saveCapabilityDescriptions(fixes) {
      await required();
      const base = await platform.http.businesses.get(businessId);
      const byCapability = new Map(fixes.flatMap(fix => { const id = capabilityOf.get(fix.publicationId); return id ? [[id, fix.description] as const] : []; }));
      const capabilities = withDescriptions(realBlueprint(base).capabilities, byCapability);
      // Same calls as the wizard capability save (proposeCapabilities, then finish(true)).
      const proposal = await platform.http.businesses.propose(base, { statement: '测试修复：更新能力描述', operations: [{ kind: 'set_capabilities', value: capabilities }] } as never);
      await platform.http.businesses.confirm(base, proposal as RecordModel);
      return byCapability.size;
    },
    async readiness() {
      const owner = await required();
      const state = await analyst.readiness(owner);
      const gaps = readinessGaps(state, realBlueprint(await platform.http.businesses.get(businessId)));
      return { ready: state.test_ready === true && gaps.length === 0, gaps };
    },
    async freezeBusiness() {
      const owner = await required();
      const [fresh, draft] = await Promise.all([analyst.get(owner.id), platform.http.businesses.get(businessId)]);
      return (await analyst.freeze(fresh, draft.revision)).id;
    },
    async publishAll(versionId) {
      const found = (await platform.http.businesses.versions(businessId)).find(item => item.id === versionId);
      if (!found) throw new Error('没有找到新冻结的业务版本');
      const client = new BusinessTestPublicationClient(platform.http);
      const plan = markPublished(planCapabilities(found), (await client.list(found)).map(item => ({ capabilityId: item.candidate.mapping.capability_id, mapping: item.candidate.mapping })));
      if (plan.some(rowNeedsChoice)) throw new StopError('部分操作无法唯一确定对应的人工步骤，请到一键发布页选择后继续', { href: '/testing/businesses/' + businessId, label: '到业务测试页选择' });
      const roles = await readRoleStates(businessId, ownerId, [...new Set((found.blueprint.runtime_definition?.human_tasks ?? []).flatMap(task => requiredNodeRoles(found.blueprint, task)))]);
      if (roles.some(role => !role.held)) await assignMissingRoles(roles, ownerId, reason => reason instanceof Error ? reason.message : '分配失败');
      openBefore = new Set((await runtimeClient.instances(businessId)).map(item => item.id));
      const data = generateTestData(found, found.blueprint.capabilities.flatMap(item => item.input_fields));
      const deps = buildPublishAllDeps({ version: found, ownerId, client, data }, () => undefined);
      const states = await runPublishAll(deps, plan);
      const failed = Object.values(states).find(state => state.status === 'failed');
      if (failed) throw new Error('一键发布未完成：' + (failed.reason ?? '有能力发布失败'));
      void dataRecord;
      const mapping = new Map<string, string>();
      const items = await client.list(found);
      for (const [publicationId, capabilityId] of capabilityOf) {
        const item = items.find(entry => entry.candidate.mapping.capability_id === capabilityId && entry.publication.enabled);
        if (item) mapping.set(publicationId, item.publication.id);
      }
      return mapping;
    },
    async terminateLeftovers() {
      const open = (await runtimeClient.instances(businessId)).filter(item => isOpenInstance(item) && !openBefore.has(item.id));
      if (open.length) await terminateAll(open, '一键修复发布后自动清理', () => undefined);
    },
    async relaxedRules() {
      const baseVersionId = version.capabilities.find(item => item.business_id === businessId)?.business_version_id;
      const base = baseVersionId ? (await platform.http.businesses.versions(businessId)).find(item => item.id === baseVersionId) : undefined;
      if (!base) throw new Error('没有找到修复前的业务版本，无法核对流程修改');
      return relaxedRules(base.blueprint, realBlueprint(await platform.http.businesses.get(businessId)));
    },
    async restoreDraft() {
      const baseVersionId = version.capabilities.find(item => item.business_id === businessId)?.business_version_id;
      if (!baseVersionId) throw new Error('没有找到修复前的业务版本');
      await restoreBusinessDraft(businessId, baseVersionId);
    },
    async updateAgent(instruction, mapping) {
      const draft = await assembly.get(version.agent_id);
      const own = new Set(version.capabilities.filter(item => item.business_id === businessId).map(item => item.publication_id));
      const publication_ids = replacePublicationIds(version.configuration.publication_ids, own, mapping);
      const next: AgentConfiguration = { ...version.configuration, publication_ids: [...publication_ids], ...(instruction ? { instruction } : {}) };
      const saved = await assembly.save(version.agent_id, draft.revision, next);
      const frozen = await assembly.freeze(saved.id, saved.revision);
      return { draft: saved, version: frozen, configuration: await tests.configure(frozen, null, context.configuration.policy) };
    },
  };
}
