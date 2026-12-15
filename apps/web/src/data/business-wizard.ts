import type { BusinessBlueprint, Readiness, Requirement, ResourceKind } from './business-modeling-contract';
import { displayDefinitionResourceKind } from './business-definition-display';
import { definitionLabels } from './business-modeling-view';

/** Business construction wizard: step identity, gating and read-only projections. */
export type WizardStepId = 'describe' | 'process' | 'resources' | 'capabilities' | 'complete';
export const WIZARD_STEPS: readonly { id: WizardStepId; label: string }[] = [
  { id: 'describe', label: '1 描述业务' },
  { id: 'process', label: '2 确认流程' },
  { id: 'resources', label: '3 处理人和资源' },
  { id: 'capabilities', label: '4 能力列表' },
  { id: 'complete', label: '完成' },
];
export const WIZARD_STEP_INDEX: Record<WizardStepId, number> = { describe: 0, process: 1, resources: 2, capabilities: 3, complete: 4 };

export interface WizardProgress {
  hasDraft: boolean;
  hasWorkflow: boolean;
  pendingProposal: boolean;
  openRequirements: number;
  hasCapabilities: boolean;
}

export function wizardProgress(input: { draft: boolean; workflowNodes: number; pendingProposal: boolean; requirements: Requirement[]; bindings: BusinessBlueprint['bindings']; capabilities: unknown[] }): WizardProgress {
  const bound = new Set(input.bindings.map(binding => binding.requirement_id));
  const openRequirements = input.requirements.filter(requirement => requirement.confirmed && !bound.has(requirement.id)).length;
  return {
    hasDraft: input.draft,
    hasWorkflow: input.workflowNodes > 0,
    pendingProposal: input.pendingProposal,
    openRequirements,
    hasCapabilities: input.capabilities.length > 0,
  };
}

/** Steps after 描述业务 stay locked until a proposal exists or the draft already has a workflow. */
export function wizardStepEnabled(progress: WizardProgress, index: number): boolean {
  if (index <= 0) return true;
  return progress.hasDraft && (progress.hasWorkflow || progress.pendingProposal);
}

/** Fresh-load/resume landing step derived only from retained draft and conversation facts. */
export function derivedWizardStep(progress: WizardProgress): WizardStepId {
  if (!progress.hasDraft || (!progress.hasWorkflow && !progress.pendingProposal)) return 'describe';
  if (progress.pendingProposal) return 'process';
  if (progress.openRequirements > 0) return 'resources';
  if (!progress.hasCapabilities) return 'capabilities';
  return 'complete';
}

export interface ChangeItem { kind: 'added' | 'changed' | 'removed'; text: string }
export interface ChangeSection { section: string; title: string; items: ChangeItem[] }

const byId = <T extends { id: string }>(rows: readonly T[]) => new Map(rows.map(row => [row.id, row]));
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

function nodeLabel(node: { name: string } | undefined, fallback: string) { return node?.name?.trim() || fallback; }

/** Readable plain-Chinese summary of a proposed blueprint change; never raw JSON. */
export function summarizeBlueprintChange(before: BusinessBlueprint, after: BusinessBlueprint): ChangeSection[] {
  const sections: ChangeSection[] = [];
  const push = (section: string, title: string, items: ChangeItem[]) => {
    if (items.length) sections.push({ section, title, items });
  };

  const oldNodes = byId(before.workflow?.nodes ?? []), newNodes = byId(after.workflow?.nodes ?? []);
  const nodeItems: ChangeItem[] = [];
  for (const node of after.workflow?.nodes ?? []) {
    const previous = oldNodes.get(node.id);
    if (!previous) { nodeItems.push({ kind: 'added', text: `新增步骤「${nodeLabel(node, node.id)}」` }); continue; }
    const shape = { name: node.name, kind: node.kind, role_need: node.role_need, capability_need: node.capability_need, knowledge_needs: node.knowledge_needs, execution_mode: node.execution_mode ?? null, precondition_rule_id: node.precondition_rule_id ?? null };
    const oldShape = { name: previous.name, kind: previous.kind, role_need: previous.role_need, capability_need: previous.capability_need, knowledge_needs: previous.knowledge_needs, execution_mode: previous.execution_mode ?? null, precondition_rule_id: previous.precondition_rule_id ?? null };
    if (!same(shape, oldShape)) {
      nodeItems.push({
        kind: 'changed',
        text: shape.name !== oldShape.name
          ? `步骤「${nodeLabel(previous, previous.id)}」更名为「${nodeLabel(node, node.id)}」`
          : `调整步骤「${nodeLabel(node, node.id)}」的处理方式或所需资料`,
      });
    }
  }
  for (const node of before.workflow?.nodes ?? []) {
    if (!newNodes.has(node.id)) nodeItems.push({ kind: 'removed', text: `移除步骤「${nodeLabel(node, node.id)}」` });
  }
  push('workflow', '流程步骤', nodeItems);

  const oldFields = byId(before.fields), newFields = byId(after.fields);
  const fieldItems: ChangeItem[] = [];
  for (const field of after.fields) {
    const previous = oldFields.get(field.id);
    if (!previous) { fieldItems.push({ kind: 'added', text: `新增字段「${field.name}」` }); continue; }
    const shape = { name: field.name, field_type: field.field_type, required: field.required, classification: field.classification };
    const oldShape = { name: previous.name, field_type: previous.field_type, required: previous.required, classification: previous.classification };
    if (!same(shape, oldShape)) fieldItems.push({ kind: 'changed', text: `调整字段「${field.name}」` });
  }
  for (const field of before.fields) if (!newFields.has(field.id)) fieldItems.push({ kind: 'removed', text: `移除字段「${field.name}」` });
  push('fields', '数据字段', fieldItems);

  const oldStatuses = byId(before.statuses), newStatuses = byId(after.statuses);
  const statusItems: ChangeItem[] = [];
  for (const status of after.statuses) {
    const previous = oldStatuses.get(status.id);
    if (!previous) { statusItems.push({ kind: 'added', text: `新增状态「${status.label}」` }); continue; }
    const shape = { label: status.label, initial: status.initial, terminal: status.terminal };
    const oldShape = { label: previous.label, initial: previous.initial, terminal: previous.terminal };
    if (!same(shape, oldShape)) statusItems.push({ kind: 'changed', text: `调整状态「${status.label}」` });
  }
  for (const status of before.statuses) if (!newStatuses.has(status.id)) statusItems.push({ kind: 'removed', text: `移除状态「${status.label}」` });
  push('statuses', '业务状态', statusItems);

  const oldRules = byId(before.rules), newRules = byId(after.rules);
  const ruleItems: ChangeItem[] = [];
  for (const rule of after.rules) {
    const previous = oldRules.get(rule.id);
    if (!previous) { ruleItems.push({ kind: 'added', text: `新增规则「${rule.name}」` }); continue; }
    const shape = { name: rule.name, decision: rule.decision, match: rule.match, conditions: rule.conditions };
    const oldShape = { name: previous.name, decision: previous.decision, match: previous.match, conditions: previous.conditions };
    if (!same(shape, oldShape)) ruleItems.push({ kind: 'changed', text: `调整规则「${rule.name}」` });
  }
  for (const rule of before.rules) if (!newRules.has(rule.id)) ruleItems.push({ kind: 'removed', text: `移除规则「${rule.name}」` });
  push('rules', '业务规则', ruleItems);

  const detailed = new Set(['workflow', 'fields', 'statuses', 'rules']);
  for (const key of Object.keys(after) as (keyof BusinessBlueprint)[]) {
    if (detailed.has(key) || key === 'transitions') continue;
    if (!same(before[key], after[key])) {
      sections.push({ section: String(key), title: definitionLabels[String(key)] ?? String(key), items: [{ kind: 'changed', text: `同时更新了「${definitionLabels[String(key)] ?? String(key)}」` }] });
    }
  }
  if (!same(before.transitions, after.transitions)) {
    sections.push({ section: 'transitions', title: definitionLabels.transitions, items: [{ kind: 'changed', text: '同时更新了「状态映射」' }] });
  }
  return sections;
}

export interface RequirementRow {
  id: string;
  kind: ResourceKind;
  kindLabel: string;
  description: string;
  stepName: string | null;
  origin: Requirement['origin'];
  mandatory: boolean;
  confirmed: boolean;
  bound: boolean;
  boundResourceId: string | null;
  boundVersion: string | null;
  factState: string | null;
  requirementState: string | null;
}

/** One checklist row per modeled requirement, joined with its readiness fact. */
export function requirementRows(blueprint: BusinessBlueprint, facts: Readiness['facts'] | undefined): RequirementRow[] {
  const nodes = new Map((blueprint.workflow?.nodes ?? []).map(node => [node.id, node]));
  const bindings = new Map(blueprint.bindings.map(binding => [binding.requirement_id, binding]));
  const factOf = new Map((facts ?? []).map(fact => [fact.key, fact]));
  return blueprint.requirements.map(requirement => {
    const binding = bindings.get(requirement.id);
    const fact = factOf.get('requirement/' + requirement.id);
    return {
      id: requirement.id,
      kind: requirement.kind,
      kindLabel: displayDefinitionResourceKind(requirement.kind),
      description: requirement.description,
      stepName: requirement.source_node_id ? nodes.get(requirement.source_node_id)?.name ?? null : null,
      origin: requirement.origin,
      mandatory: requirement.mandatory,
      confirmed: requirement.confirmed,
      bound: !!binding,
      boundResourceId: binding?.reference.resource_id ?? null,
      boundVersion: binding?.reference.version ?? null,
      factState: fact?.state ?? null,
      requirementState: fact?.requirement_state ?? null,
    };
  });
}

const pad = (value: number) => String(value).padStart(2, '0');
/** ISO-timestamp versions read as a local date and time; any other version keeps its own text. */
export function displayResourceVersion(version: string): string {
  const match = version.match(/^v?(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))$/);
  if (match) {
    const date = new Date(match[1]);
    if (!Number.isNaN(date.getTime())) {
      return `版本 ${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
    }
  }
  return version.startsWith('v') ? version : 'v' + version;
}

export interface RequirementCreateLink { href: string; label: string }
/** Best existing destination for missing resources; kinds without a management page get no link. */
export const REQUIREMENT_CREATE_LINKS: Partial<Record<ResourceKind, RequirementCreateLink>> = {
  business_role: { href: '/security/business-roles', label: '业务角色' },
  knowledge_asset: { href: '/resources/knowledge', label: '知识中心' },
  data_source: { href: '/resources/data-sources', label: '数据与集成' },
  enterprise_capability: { href: '/resources/capabilities', label: '能力与契约' },
  model: { href: '/settings/models', label: '模型配置' },
  plugin: { href: '/resources/plugins', label: '插件注册表' },
  channel: { href: '/releases/channels', label: '渠道配置' },
  service_identity: { href: '/security/users', label: '人员' },
  credential: { href: '/resources/assets', label: '资产注册' },
};

export type CompletionGroupId = 'process' | 'resources' | 'capabilities' | 'other';
export interface CompletionFact { key: string; state: string; detail: string; mandatory: boolean }
export interface CompletionGroup { id: CompletionGroupId; label: string; facts: CompletionFact[]; pending: number }

const GROUP_LABELS: Record<CompletionGroupId, string> = { process: '流程', resources: '处理人和资源', capabilities: '能力', other: '其他' };
function groupOf(key: string): CompletionGroupId {
  if (key.startsWith('workflow')) return 'process';
  if (key.startsWith('node/') || key.startsWith('requirement/') || key.startsWith('field/')) return 'resources';
  if (key.startsWith('runtime/') || key.startsWith('plugin_runtime')) return 'capabilities';
  return 'other';
}
const pendingStates = new Set(['NeedsConfirmation', 'MissingDependency', 'Conflict']);

/** Group readiness facts for the completion step; pending counts only mandatory blockers. */
export function completionGroups(readiness: Readiness | undefined): CompletionGroup[] {
  const groups: Record<CompletionGroupId, CompletionGroup> = {
    process: { id: 'process', label: GROUP_LABELS.process, facts: [], pending: 0 },
    resources: { id: 'resources', label: GROUP_LABELS.resources, facts: [], pending: 0 },
    capabilities: { id: 'capabilities', label: GROUP_LABELS.capabilities, facts: [], pending: 0 },
    other: { id: 'other', label: GROUP_LABELS.other, facts: [], pending: 0 },
  };
  for (const fact of readiness?.facts ?? []) {
    const group = groups[groupOf(fact.key)];
    const item: CompletionFact = { key: fact.key, state: fact.state, detail: fact.detail, mandatory: fact.mandatory };
    group.facts.push(item);
    if (fact.mandatory && pendingStates.has(fact.state)) group.pending += 1;
  }
  return [groups.process, groups.resources, groups.capabilities, groups.other];
}

/** Which wizard step a pending readiness fact sends the user back to. */
export function completionTarget(key: string): WizardStepId {
  const group = groupOf(key);
  if (group === 'process') return 'process';
  if (group === 'resources') return 'resources';
  if (group === 'capabilities') return 'capabilities';
  return 'complete';
}

export function pendingBlockerText(groups: CompletionGroup[]): string {
  const pending = groups.reduce((total, group) => total + group.pending, 0);
  return pending ? `还有 ${pending} 项必需检查未完成` : '';
}

/* ---------------------------------- adopt-all sequencing ---------------------------------- */

export interface AdoptableResource { id: string; version: string; name?: string }
export interface AdoptAllItem { row: RequirementRow; resource: AdoptableResource }
interface ResolutionLike { state: string; candidates: AdoptableResource[]; resource: AdoptableResource | null }

/** Unique-candidate requirements only; ambiguous picks and missing dependencies stay manual. */
export function adoptAllPlan(rows: readonly RequirementRow[], resolutions: Record<string, { resolution?: ResolutionLike } | undefined>): AdoptAllItem[] {
  const plan: AdoptAllItem[] = [];
  for (const row of rows) {
    if (row.bound || !row.confirmed) continue;
    const resolution = resolutions[row.kind]?.resolution;
    if (!resolution || resolution.state === 'missing_dependency' || resolution.state === 'ambiguous_candidate') continue;
    const resource = resolution.resource ?? resolution.candidates[0];
    if (resource) plan.push({ row, resource });
  }
  return plan;
}

export interface AdoptAllDeps<T> {
  bind: (item: AdoptAllItem, businessRevision: number) => Promise<T>;
  revisionOf: (saved: T) => number;
  initialRevision: number;
  resourceName: (resource: AdoptableResource) => string;
  formatError: (reason: unknown) => string;
  onResult: (requirementId: string, result: { ok?: string; error?: string }) => void;
  reloadDraft: () => Promise<void>;
}

/** Sequential adoption in checklist order; stops on the first failure and reloads the draft. */
export async function runAdoptAll<T>(plan: readonly AdoptAllItem[], deps: AdoptAllDeps<T>): Promise<'completed' | 'stopped'> {
  let revision = deps.initialRevision;
  for (const item of plan) {
    try {
      const saved = await deps.bind(item, revision);
      revision = deps.revisionOf(saved);
      deps.onResult(item.row.id, { ok: deps.resourceName(item.resource) });
    } catch (reason) {
      deps.onResult(item.row.id, { error: deps.formatError(reason) });
      await deps.reloadDraft().catch(() => { /* draft reload is best-effort */ });
      return 'stopped';
    }
  }
  return 'completed';
}

/** The newest frozen test version generated from exactly this draft revision (a newer draft has none). */
export function frozenVersionFor<T extends { revision: number; frozen_at?: string }>(versions: readonly T[], draftRevision: number): T | undefined {
  return [...versions]
    .filter(version => version.revision === draftRevision)
    .sort((a, b) => String(b.frozen_at ?? '').localeCompare(String(a.frozen_at ?? '')))[0];
}
