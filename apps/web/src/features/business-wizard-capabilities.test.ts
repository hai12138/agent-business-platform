import { describe, expect, it } from 'vitest';
import { adaptBusiness, realBlueprint } from '../data/business-api';
import type { RecordModel } from '../data/contracts';
import { deriveCapabilitySuggestions, capabilityRowSummary } from './business-wizard-capabilities';
import type { CapabilityDeclarationV4 } from '../data/business-modeling-contract';

const id = (n: number) => 'a8900000-0000-4000-8000-' + String(n).padStart(12, '0');
const ROLE = id(60), OTHER_ROLE = id(61);

function wireBlueprint(schema: string, overrides: Record<string, unknown> = {}) {
  return {
    schema_version: schema,
    metadata: { name: '费用报销', purpose: '员工报销流程' },
    workflow: {
      id: id(1), revision: 1, bpmn_xml: '<definitions/>',
      nodes: [
        { id: id(10), name: '发起申请', kind: 'start', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
        { id: id(11), name: '部门审批', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: '部门主管', capability_need: null },
        { id: id(13), name: '结束', kind: 'end', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
      ],
    },
    fields: [
      { id: id(20), name: '报销金额', code: null, field_type: 'decimal', required: true, validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, classification: 'Internal', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null },
    ],
    ui_fields: [{ field_id: id(20), label: '报销金额', section: '基本', order: 1, visible: true, editable: true, node_ids: [id(11)] }],
    rules: [], statuses: [], transitions: [],
    requirements: [
      { id: id(50), kind: 'business_role', description: '部门主管', source_node_id: id(11), origin: 'business_interview', mandatory: true, confirmed: true },
    ],
    bindings: [{ requirement_id: id(50), reference: { resource_id: ROLE, version: '2.0.0' }, confirmed_by: id(3), confirmed_at: '2026-10-14T00:00:00Z' }],
    configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] },
    permission_policies: [], capabilities: [],
    runtime_definition: {
      human_tasks: [
        { node_id: id(11), assignment: { mode: 'pool', user_ids: [] }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [id(20)] },
      ],
      status_mappings: [],
    },
    ...overrides,
  };
}

function blueprintOf(schema: string, overrides: Record<string, unknown> = {}) {
  const record = adaptBusiness({ id: id(1), draft_id: id(2), owner_id: id(3), revision: 1, blueprint: wireBlueprint(schema, overrides), created_at: '2026-10-14T00:00:00Z', updated_at: '2026-10-14T00:00:00Z' });
  return realBlueprint(record);
}

function roleRecord(resourceId: string, version: string, usable = true): RecordModel {
  return {
    id: resourceId, module: 'business-roles', name: '部门主管', description: '', status: usable ? 'enabled' : 'disabled',
    revision: 1, updatedAt: '2026-10-14T00:00:00Z', source: 'api', links: [],
    fields: { version, evidence_origin: 'authoritative' },
  } as unknown as RecordModel;
}

const auth = (declaration: CapabilityDeclarationV4) => declaration.authorization_requirement;

describe('deriveCapabilitySuggestions', () => {
  it('derives start, instance query and per-task action declarations for a v4 draft', () => {
    const blueprint = blueprintOf('4');
    const result = deriveCapabilitySuggestions(blueprint, [roleRecord(ROLE, '2.0.0')]);
    expect(result.skipped).toEqual([]);
    expect(result.suggestions.map(item => item.declaration.name)).toEqual([
      '发起「费用报销」', '查询「费用报销」进度', '办理「部门审批」',
    ]);
    const [start, query, task] = result.suggestions.map(item => item.declaration);
    expect(start.kind).toBe('Action');
    expect(auth(start).action).toBe('action');
    expect(auth(start).workflow_operation).toBe('start');
    expect(auth(start).any_of_roles).toEqual([{ resource_id: ROLE, version: '2.0.0' }]);
    expect(start.input_fields).toEqual([id(20)]);
    expect(start.output_fields).toEqual([]);
    expect(query.kind).toBe('Query');
    expect(auth(query).action).toBe('query');
    expect(auth(query).workflow_operation).toBeUndefined();
    expect(query.output_fields).toEqual([id(20)]);
    expect(task.kind).toBe('Action');
    expect(auth(task).workflow_operation).toBe('approve');
    expect(task.input_fields).toEqual([id(20)]);
    for (const declaration of [start, query, task]) {
      expect(declaration.version).toBe('1.0.0');
      expect(declaration.capability_requirement_ids).toEqual([]);
      expect(auth(declaration).resource_type).toBe('business_capability');
      expect(auth(declaration).scope).toBe('all');
      expect(auth(declaration).resource_ids).toEqual([]);
    }
  });

  it('scopes task actions to the roles bound on that node only', () => {
    const blueprint = blueprintOf('4', {
      requirements: [
        { id: id(50), kind: 'business_role', description: '部门主管', source_node_id: id(11), origin: 'business_interview', mandatory: true, confirmed: true },
        { id: id(51), kind: 'business_role', description: '财务专员', source_node_id: null, origin: 'business_interview', mandatory: true, confirmed: true },
      ],
      bindings: [
        { requirement_id: id(50), reference: { resource_id: ROLE, version: '2.0.0' }, confirmed_by: id(3), confirmed_at: 'x' },
        { requirement_id: id(51), reference: { resource_id: OTHER_ROLE, version: '1.0.0' }, confirmed_by: id(3), confirmed_at: 'x' },
      ],
    });
    const result = deriveCapabilitySuggestions(blueprint, [roleRecord(ROLE, '2.0.0'), roleRecord(OTHER_ROLE, '1.0.0')]);
    const task = result.suggestions.find(item => item.declaration.name === '办理「部门审批」')!.declaration;
    expect(auth(task).any_of_roles).toEqual([{ resource_id: ROLE, version: '2.0.0' }]);
    const start = result.suggestions.find(item => item.declaration.name === '发起「费用报销」')!.declaration;
    expect(auth(start).any_of_roles).toHaveLength(2);
  });

  it('reports a reason instead of saving when the draft is not v4/v5', () => {
    const result = deriveCapabilitySuggestions(blueprintOf('3'), [roleRecord(ROLE, '2.0.0')]);
    expect(result.suggestions).toEqual([]);
    expect(result.skipped[0]).toContain('授权引用');
  });

  it('reports missing usable roles and unbound nodes instead of inventing references', () => {
    const noRoles = deriveCapabilitySuggestions(blueprintOf('4'), []);
    expect(noRoles.suggestions).toEqual([]);
    expect(noRoles.skipped[0]).toContain('尚未绑定可用业务角色');

    const unboundNode = blueprintOf('4', {
      requirements: [
        { id: id(50), kind: 'business_role', description: '部门主管', source_node_id: null, origin: 'business_interview', mandatory: true, confirmed: true },
      ],
    });
    const result = deriveCapabilitySuggestions(unboundNode, [roleRecord(ROLE, '2.0.0')]);
    expect(result.suggestions.map(item => item.declaration.name)).toEqual(['发起「费用报销」', '查询「费用报销」进度']);
    expect(result.skipped[0]).toContain('部门审批');
    expect(result.skipped[0]).toContain('处理角色');
  });

  it('ignores bound roles whose catalog version is no longer usable', () => {
    const result = deriveCapabilitySuggestions(blueprintOf('4'), [roleRecord(ROLE, '2.0.0', false)]);
    expect(result.suggestions).toEqual([]);
    expect(result.skipped[0]).toContain('尚未绑定可用业务角色');
  });

  it('skips duplicate names already declared on the blueprint', () => {
    const existing = deriveCapabilitySuggestions(blueprintOf('4'), [roleRecord(ROLE, '2.0.0')]).suggestions[0].declaration;
    const blueprint = blueprintOf('4', { capabilities: [existing] });
    const result = deriveCapabilitySuggestions(blueprint, [roleRecord(ROLE, '2.0.0')]);
    expect(result.suggestions.map(item => item.declaration.name)).not.toContain('发起「费用报销」');
    expect(result.skipped.some(reason => reason.includes('发起「费用报销」'))).toBe(true);
  });
});

describe('capabilityRowSummary', () => {
  it('summarizes kind, operation, role count and version', () => {
    const blueprint = blueprintOf('4');
    const [start] = deriveCapabilitySuggestions(blueprint, [roleRecord(ROLE, '2.0.0')]).suggestions;
    expect(capabilityRowSummary(start.declaration)).toBe('操作 · start · 1 个角色 · v1.0.0');
  });
});

describe('role-free blueprints', () => {
  const node = (n: number, name: string, kind: string) => ({ id: id(n), name, kind, role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null });
  const action = (name: string) => ({ action: name, actor: 'assignee', outcome: null, target_node_id: null, confirmation: true });
  const roleFree = () => blueprintOf('5', {
    requirements: [], bindings: [],
    plugin_runtime: { bindings: [] },
    workflow: { id: id(1), revision: 1, bpmn_xml: '<definitions/>', nodes: [node(10, '发起申请', 'start'), node(11, '提交', 'human_task'), node(12, '部门审批', 'human_task'), node(13, '结束', 'end')] },
    runtime_definition: {
      human_tasks: [
        { node_id: id(11), assignment: { mode: 'designated', user_ids: [], applicant: true }, actions: [{ ...action('submit'), actor: 'applicant' }], forbid_self_approval: false, editable_field_ids: [id(20)] },
        { node_id: id(12), assignment: { mode: 'pool', user_ids: [], scope: { organization_unit_ids: [], subjects: [{ kind: 'person', user_ids: [id(70)] }] } }, actions: [action('approve'), action('reject')], forbid_self_approval: false, editable_field_ids: [] },
      ],
      status_mappings: [],
    },
  });

  it('derives start, query and one declaration per task action with default rules', () => {
    const result = deriveCapabilitySuggestions(roleFree(), []);
    expect(result.skipped).toEqual([]);
    expect(result.suggestions.map(item => item.declaration.name)).toEqual([
      '发起「费用报销」', '查询「费用报销」进度', '办理「提交」', '办理「部门审批」·批准', '办理「部门审批」·驳回',
    ]);
    for (const item of result.suggestions) {
      expect(auth(item.declaration).any_of_roles).toEqual([]);
      expect(auth(item.declaration).any_of_subjects ?? []).toEqual([]);
      expect(item.summary).toContain('按默认规则');
    }
    expect(result.suggestions.map(item => auth(item.declaration).workflow_operation)).toEqual(['start', undefined, 'submit', 'approve', 'reject']);
  });

  it('summarises roles, subjects and default rules', () => {
    const [start] = deriveCapabilitySuggestions(roleFree(), []).suggestions.map(item => item.declaration);
    expect(capabilityRowSummary(start)).toContain('按默认规则');
    const withSubjects = { ...start, authorization_requirement: { ...auth(start), any_of_subjects: [{ kind: 'person' as const, user_ids: [id(70)] }] } };
    expect(capabilityRowSummary(withSubjects)).toContain('1 个人员/部门');
    const withRoles = { ...start, authorization_requirement: { ...auth(start), any_of_roles: [{ resource_id: ROLE, version: '1' }] } };
    expect(capabilityRowSummary(withRoles)).toContain('1 个角色');
  });

  it('keeps a legacy role-bound blueprint on the role path', () => {
    const legacy = deriveCapabilitySuggestions(blueprintOf('4'), [roleRecord(ROLE, '2.0.0')]);
    expect(legacy.suggestions.map(item => auth(item.declaration).any_of_roles?.length)).toEqual([1, 1, 1]);
    expect(legacy.suggestions[0].summary).toContain('1 个角色');
  });
});

describe('default-rule requirements as the server serializes them', () => {
  it('summarizes a requirement whose empty role and subject lists were omitted', () => {
    const declaration = { kind: 'Action', version: '1.0.0', authorization_requirement: { resource_type: 'business_capability', action: 'action', scope: 'all', resource_ids: [], workflow_operation: 'start' } } as unknown as CapabilityDeclarationV4;
    expect(capabilityRowSummary(declaration)).toContain('按默认规则');
  });
});
