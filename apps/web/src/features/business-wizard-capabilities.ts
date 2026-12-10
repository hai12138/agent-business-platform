import { decodeBlueprint } from '../data/business-api';
import type { BusinessBlueprint, CapabilityDeclaration, CapabilityDeclarationV4, ResourceReference } from '../data/business-modeling-contract';
import { capabilityFields, usableCapabilityRoles } from '../data/business-capability-authoring';
import type { RecordModel } from '../data/contracts';
import type { RuntimeActionName } from '../data/workflow-runtime-contract';
import { displayDefinitionCapabilityKind } from '../data/business-definition-display';
import { actionLabels } from './RuntimeInteraction';
import { randomId } from '../data/webcrypto';

export interface CapabilitySuggestion {
  key: string;
  declaration: CapabilityDeclarationV4;
  summary: string;
}
export interface CapabilityDerivation {
  suggestions: CapabilitySuggestion[];
  skipped: string[];
}

const DERIVABLE_SCHEMAS = new Set(['4', '5']);
const QUERY_OPERATIONS = new Set(['instances', 'instance', 'task']);

function usableRoleRefs(roles: RecordModel[]): ResourceReference[] {
  return usableCapabilityRoles(roles).map(role => ({ resource_id: role.id, version: String(role.fields.version) }));
}

function roleRefKey(ref: ResourceReference) { return ref.resource_id + '@' + ref.version; }

/** Confirmed business_role bindings, restricted to currently usable role versions. */
function boundRoleRefs(blueprint: BusinessBlueprint, usable: ResourceReference[]): { all: ResourceReference[]; byNode: Map<string, ResourceReference[]> } {
  const bindings = new Map(blueprint.bindings.map(binding => [binding.requirement_id, binding]));
  const allowed = new Set(usable.map(roleRefKey));
  const all = new Map<string, ResourceReference>();
  const byNode = new Map<string, Map<string, ResourceReference>>();
  for (const requirement of blueprint.requirements) {
    if (requirement.kind !== 'business_role' || !requirement.confirmed) continue;
    const binding = bindings.get(requirement.id);
    if (!binding) continue;
    const ref = { resource_id: binding.reference.resource_id, version: binding.reference.version };
    if (!allowed.has(roleRefKey(ref))) continue;
    all.set(roleRefKey(ref), ref);
    if (requirement.source_node_id) {
      const node = byNode.get(requirement.source_node_id) ?? new Map<string, ResourceReference>();
      node.set(roleRefKey(ref), ref);
      byNode.set(requirement.source_node_id, node);
    }
  }
  return { all: [...all.values()], byNode: new Map([...byNode].map(([key, value]) => [key, [...value.values()]])) };
}

function buildDeclaration(input: {
  name: string;
  kind: 'Query' | 'Action';
  operation: 'instances' | 'instance' | 'task' | 'start' | 'task_action' | 'enterprise_query' | 'enterprise_action';
  nodeId?: string;
  taskAction?: RuntimeActionName;
  roles: ResourceReference[];
  blueprint: BusinessBlueprint;
  semantics: string;
  sideEffects: string;
}): CapabilityDeclarationV4 {
  const query = QUERY_OPERATIONS.has(input.operation);
  const direction = query ? 'output' : 'input';
  const ids = capabilityFields(input.blueprint, input.operation, input.nodeId ?? '', direction).map(field => field.id);
  const workflowOperation = !query ? (input.operation === 'start' ? 'start' as const : input.taskAction) : undefined;
  return {
    id: randomId(),
    version: '1.0.0',
    name: input.name,
    kind: input.kind,
    input_fields: query ? [] : ids,
    output_fields: query ? ids : [],
    semantics: input.semantics,
    side_effects: input.sideEffects,
    intent: query ? 'sync' : 'async',
    capability_requirement_ids: [],
    authorization_requirement: {
      resource_type: 'business_capability',
      action: query ? 'query' : 'action',
      any_of_roles: input.roles.map(role => ({ ...role })),
      scope: 'all',
      resource_ids: [],
      ...(workflowOperation ? { workflow_operation: workflowOperation } : {}),
    },
  };
}

/** "按默认规则" when the requirement lists neither roles nor subjects. */
export function requirementSummary(requirement: CapabilityDeclarationV4['authorization_requirement']): string {
  const roles = requirement.any_of_roles?.length ?? 0;
  const subjects = requirement.any_of_subjects?.length ?? 0;
  if (!roles && !subjects) return '按默认规则';
  return [subjects ? `${subjects} 个人员/部门` : '', roles ? `${roles} 个角色` : ''].filter(Boolean).join('、');
}

function suggestionSummary(declaration: CapabilityDeclarationV4): string {
  const operation = declaration.authorization_requirement.workflow_operation;
  return `${displayDefinitionCapabilityKind(declaration.kind)} · ${operation ?? '—'} · ${requirementSummary(declaration.authorization_requirement)}`;
}

/** A blueprint that still carries confirmed business_role bindings keeps the role-based derivation. */
function hasRoleBindings(blueprint: BusinessBlueprint): boolean {
  const bound = new Set(blueprint.bindings.map(binding => binding.requirement_id));
  return blueprint.requirements.some(requirement => requirement.kind === 'business_role' && requirement.confirmed && bound.has(requirement.id));
}

/**
 * Deterministically derive valid V4/V5 capability declarations from the current blueprint and the
 * roles bound in step 3. Schemas that still require an external authorization reference cannot be
 * derived; anything underivable is reported as a skipped reason instead of being saved.
 */
export function deriveCapabilitySuggestions(blueprint: BusinessBlueprint, roles: RecordModel[]): CapabilityDerivation {
  const skipped: string[] = [];
  if (!DERIVABLE_SCHEMAS.has(blueprint.schema_version)) {
    return { suggestions: [], skipped: [`当前定义版本（${blueprint.schema_version}）需要手工声明授权引用，暂不支持按流程生成建议`] };
  }
  const businessName = blueprint.metadata.name?.trim() || '业务';
  const legacy = hasRoleBindings(blueprint);
  const { all, byNode } = legacy ? boundRoleRefs(blueprint, usableRoleRefs(roles)) : { all: [], byNode: new Map<string, ResourceReference[]>() };
  if (legacy && !all.length) {
    return { suggestions: [], skipped: ['尚未绑定可用业务角色，请先在第 3 步完成角色绑定后再生成建议'] };
  }
  const existingNames = new Set(blueprint.capabilities.map(capability => capability.name));
  const humanTasks = blueprint.runtime_definition?.human_tasks ?? [];
  const nodeNames = new Map((blueprint.workflow?.nodes ?? []).map(node => [node.id, node.name]));
  const suggestions: CapabilitySuggestion[] = [];
  const add = (key: string, name: string, declaration: CapabilityDeclarationV4) => {
    if (existingNames.has(name) || suggestions.some(item => item.declaration.name === name)) {
      skipped.push(`已存在同名能力「${name}」，未重复生成`);
      return;
    }
    suggestions.push({ key, declaration, summary: suggestionSummary(declaration) });
  };

  add('start', `发起「${businessName}」`, buildDeclaration({
    name: `发起「${businessName}」`, kind: 'Action', operation: 'start', roles: all, blueprint,
    semantics: `发起「${businessName}」业务实例`, sideEffects: '会推进业务流程并产生业务记录',
  }));
  add('instance', `查询「${businessName}」进度`, buildDeclaration({
    name: `查询「${businessName}」进度`, kind: 'Query', operation: 'instance', roles: all, blueprint,
    semantics: `查询「${businessName}」业务实例及其当前进度`, sideEffects: '只读查询，不产生业务副作用',
  }));

  for (const task of humanTasks) {
    const nodeName = nodeNames.get(task.node_id) ?? task.node_id;
    const nodeRoles = byNode.get(task.node_id) ?? [];
    if (legacy && !nodeRoles.length) {
      skipped.push(`步骤「${nodeName}」尚未绑定处理角色，未生成办理建议`);
      continue;
    }
    for (const action of task.actions) {
      const label = actionLabels[action.action] ?? action.action;
      const name = task.actions.length > 1 ? `办理「${nodeName}」·${label}` : `办理「${nodeName}」`;
      add(`task:${task.node_id}:${action.action}`, name, buildDeclaration({
        name, kind: 'Action', operation: 'task_action', nodeId: task.node_id, taskAction: action.action, roles: nodeRoles, blueprint,
        semantics: `在「${nodeName}」办理业务（${label}）`, sideEffects: '会推进业务流程并产生业务记录',
      }));
    }
  }

  try {
    decodeBlueprint({ ...blueprint, capabilities: [...blueprint.capabilities, ...suggestions.map(item => item.declaration)] });
  } catch {
    return { suggestions: [], skipped: [...skipped, '生成的建议未通过定义校验，请手工在能力编辑器中声明'] };
  }
  return { suggestions, skipped };
}

/** One-line summary for a stored declaration of either contract shape. */
export function capabilityRowSummary(declaration: CapabilityDeclaration | CapabilityDeclarationV4): string {
  const v4 = declaration as CapabilityDeclarationV4;
  const operation = v4.authorization_requirement?.workflow_operation;
  const scope = v4.authorization_requirement ? requirementSummary(v4.authorization_requirement) : '0 个角色';
  return `${displayDefinitionCapabilityKind(declaration.kind)} · ${operation ?? '—'} · ${scope} · v${declaration.version}`;
}
