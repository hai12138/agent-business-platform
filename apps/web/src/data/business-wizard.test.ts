import { describe, expect, it } from 'vitest';
import type { BusinessBlueprint, Readiness, Requirement } from './business-modeling-contract';
import {
  REQUIREMENT_CREATE_LINKS, WIZARD_STEPS, adoptAllPlan, completionGroups, completionTarget,
  derivedWizardStep, pendingBlockerText, requirementRows, runAdoptAll, summarizeBlueprintChange,
  wizardProgress, wizardStepEnabled, type RequirementRow,
} from './business-wizard';

const id = (n: number) => 'a8900000-0000-4000-8000-' + String(n).padStart(12, '0');

function blueprint(overrides: Record<string, unknown> = {}): BusinessBlueprint {
  return {
    schema_version: '4',
    metadata: { name: '费用报销', purpose: '员工报销流程' },
    workflow: {
      id: id(1), revision: 1, bpmn_xml: '<definitions/>',
      nodes: [
        { id: id(10), name: '发起申请', kind: 'start', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
        { id: id(11), name: '部门审批', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: '部门主管', capability_need: null },
        { id: id(12), name: '财务复核', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: ['报销制度'], role_need: '财务专员', capability_need: null },
        { id: id(13), name: '结束', kind: 'end', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
      ],
    },
    fields: [
      { id: id(20), name: '报销金额', field_type: 'decimal', required: true, classification: 'Internal', source: { kind: 'PlatformOwned' }, validation: {}, description: null, ui: null },
      { id: id(21), name: '发票号', field_type: 'text', required: false, classification: 'Sensitive', source: { kind: 'ApplicantProvided' }, validation: {}, description: null, ui: null },
    ],
    ui_fields: [
      { field_id: id(20), label: '报销金额', section: '基本信息', order: 1, visible: true, editable: true, node_ids: [id(11)] },
      { field_id: id(21), label: '发票号', section: '基本信息', order: 2, visible: true, editable: true, node_ids: [id(12)] },
    ],
    rules: [{ id: id(30), name: '大额复核', decision: 'route', match: 'all', conditions: [], actions: [] }],
    statuses: [
      { id: id(40), label: '草稿', initial: true, terminal: false },
      { id: id(41), label: '已完成', initial: false, terminal: true },
    ],
    transitions: [{ from_id: id(40), to_id: id(41), workflow_node_id: id(13), rule_id: null }],
    requirements: [
      { id: id(50), kind: 'business_role', description: '部门主管', source_node_id: id(11), origin: 'business_interview', mandatory: true, confirmed: true },
      { id: id(51), kind: 'knowledge_asset', description: '报销制度', source_node_id: id(12), origin: 'blueprint_analysis', mandatory: false, confirmed: true },
    ],
    bindings: [{ requirement_id: id(50), reference: { resource_id: id(60), version: '2.0.0' }, confirmed_by: id(3), confirmed_at: '2026-10-14T00:00:00Z' }],
    configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] },
    permission_policies: [],
    capabilities: [],
    runtime_definition: {
      human_tasks: [
        { node_id: id(11), assignment: { mode: 'pool', user_ids: [] }, actions: [{ action: 'approve', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [id(20)] },
        { node_id: id(12), assignment: { mode: 'pool', user_ids: [] }, actions: [{ action: 'complete', actor: 'assignee', outcome: null, target_node_id: null, confirmation: true }], forbid_self_approval: false, editable_field_ids: [id(21)] },
      ],
      status_mappings: [],
    },
    ...overrides,
  } as unknown as BusinessBlueprint;
}

describe('wizardProgress / gating / derived step', () => {
  const base = { draft: true, workflowNodes: 2, pendingProposal: false, requirements: [] as Requirement[], bindings: [] as BusinessBlueprint['bindings'], capabilities: [] as unknown[] };
  it('locks steps 2-5 until a workflow or pending proposal exists', () => {
    const empty = wizardProgress({ ...base, draft: true, workflowNodes: 0 });
    expect(wizardStepEnabled(empty, 0)).toBe(true);
    expect(wizardStepEnabled(empty, 1)).toBe(false);
    expect(wizardStepEnabled(empty, 4)).toBe(false);
    const withWorkflow = wizardProgress({ ...base, workflowNodes: 1 });
    expect(wizardStepEnabled(withWorkflow, 4)).toBe(true);
    const withProposal = wizardProgress({ ...base, workflowNodes: 0, pendingProposal: true });
    expect(wizardStepEnabled(withProposal, 1)).toBe(true);
    expect(derivedWizardStep(withProposal)).toBe('process');
  });
  it('derives resume step from open requirements then missing capabilities', () => {
    const requirements: Requirement[] = [
      { id: id(50), kind: 'business_role', description: 'x', source_node_id: null, origin: 'business_interview', mandatory: true, confirmed: true },
    ];
    const open = wizardProgress({ ...base, requirements, bindings: [] });
    expect(derivedWizardStep(open)).toBe('resources');
    const bound = wizardProgress({ ...base, requirements, bindings: [{ requirement_id: id(50), reference: { resource_id: id(1), version: '1' }, confirmed_by: id(3), confirmed_at: 'x' }] });
    expect(derivedWizardStep(bound)).toBe('capabilities');
    const withCaps = wizardProgress({ ...base, requirements, bindings: [{ requirement_id: id(50), reference: { resource_id: id(1), version: '1' }, confirmed_by: id(3), confirmed_at: 'x' }], capabilities: [{}] });
    expect(derivedWizardStep(withCaps)).toBe('complete');
    expect(derivedWizardStep(wizardProgress({ ...base, draft: false, workflowNodes: 0 }))).toBe('describe');
  });
  it('exposes the five ordered wizard steps', () => {
    expect(WIZARD_STEPS.map(step => step.id)).toEqual(['describe', 'process', 'resources', 'capabilities', 'complete']);
  });
});

describe('summarizeBlueprintChange', () => {
  it('reports added, changed and removed steps, fields, statuses and rules in plain language', () => {
    const before = blueprint();
    const after = blueprint({
      workflow: {
        ...before.workflow!,
        nodes: [
          before.workflow!.nodes[0],
          { ...before.workflow!.nodes[1], name: '部门初审' },
          { ...before.workflow!.nodes[2], role_need: '财务经理' },
          { id: id(14), name: '归档', kind: 'end', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null },
        ],
      },
      fields: [{ ...before.fields[0], name: '报销金额(元)' }],
      statuses: [before.statuses[0], { ...before.statuses[1], label: '已归档' }],
      rules: [{ ...before.rules[0], decision: 'approve' }],
    });
    const sections = summarizeBlueprintChange(before, after);
    const bySection = new Map(sections.map(section => [section.section, section]));
    const workflow = bySection.get('workflow')!;
    expect(workflow.items.map(item => item.text)).toEqual([
      '步骤「部门审批」更名为「部门初审」',
      '调整步骤「财务复核」的处理方式或所需资料',
      '新增步骤「归档」',
      '移除步骤「结束」',
    ]);
    expect(bySection.get('fields')!.items).toEqual([{ kind: 'changed', text: '调整字段「报销金额(元)」' }, { kind: 'removed', text: '移除字段「发票号」' }]);
    expect(bySection.get('statuses')!.items).toEqual([{ kind: 'changed', text: '调整状态「已归档」' }]);
    expect(bySection.get('rules')!.items).toEqual([{ kind: 'changed', text: '调整规则「大额复核」' }]);
  });
  it('summarizes other changed sections without raw JSON', () => {
    const before = blueprint();
    const after = blueprint({ metadata: { name: '新名字', purpose: '员工报销流程' } });
    const sections = summarizeBlueprintChange(before, after);
    expect(sections).toHaveLength(1);
    expect(sections[0].items[0].text).not.toContain('{');
    expect(sections[0].title.length).toBeGreaterThan(0);
  });
});

describe('requirementRows', () => {
  it('joins requirements with bindings, step names and readiness facts', () => {
    const bp = blueprint();
    const facts: Readiness['facts'] = [
      { key: 'requirement/' + id(50), state: 'Ready', detail: '已绑定', mandatory: true, requirement_state: 'bound' },
      { key: 'requirement/' + id(51), state: 'NeedsConfirmation', detail: '待确认', mandatory: false, requirement_state: 'validated' },
    ];
    const rows = requirementRows(bp, facts);
    expect(rows).toHaveLength(2);
    const role = rows[0];
    expect(role.kindLabel).toBe('业务角色');
    expect(role.stepName).toBe('部门审批');
    expect(role.mandatory).toBe(true);
    expect(role.confirmed).toBe(true);
    expect(role.bound).toBe(true);
    expect(role.boundResourceId).toBe(id(60));
    expect(role.boundVersion).toBe('2.0.0');
    expect(role.factState).toBe('Ready');
    expect(role.requirementState).toBe('bound');
    const knowledge = rows[1];
    expect(knowledge.kindLabel).toBe('知识资产');
    expect(knowledge.stepName).toBe('财务复核');
    expect(knowledge.mandatory).toBe(false);
    expect(knowledge.bound).toBe(false);
  });
  it('covers every resource kind with a Chinese label and a create link where one exists', () => {
    for (const kind of ['business_role', 'data_source', 'enterprise_capability', 'model', 'credential', 'service_identity', 'knowledge_asset', 'plugin', 'channel', 'business_permission_policy', 'data_egress_policy'] as const) {
      const bp = blueprint({ requirements: [{ id: id(70), kind, description: 'd', source_node_id: null, origin: 'business_interview', mandatory: true, confirmed: true }] });
      const [row] = requirementRows(bp, []);
      expect(row.kindLabel).not.toBe(kind);
      expect(REQUIREMENT_CREATE_LINKS[kind]?.href ?? '').not.toContain('undefined');
    }
    expect(REQUIREMENT_CREATE_LINKS.business_role?.href).toBe('/security/business-roles');
    expect(REQUIREMENT_CREATE_LINKS.knowledge_asset?.href).toBe('/resources/knowledge');
    expect(REQUIREMENT_CREATE_LINKS.data_source?.href).toBe('/resources/data-sources');
    expect(REQUIREMENT_CREATE_LINKS.enterprise_capability?.href).toBe('/resources/capabilities');
  });
});

describe('completionGroups', () => {
  const readiness: Readiness = {
    facts: [
      { key: 'workflow', state: 'Ready', detail: '流程已连接', mandatory: true, requirement_state: null },
      { key: 'node/' + id(11) + '/role', state: 'Ready', detail: 'ok', mandatory: true, requirement_state: 'bound' },
      { key: 'requirement/' + id(51), state: 'MissingDependency', detail: '缺资料', mandatory: true, requirement_state: null },
      { key: 'runtime/' + id(11) + '/capability', state: 'NeedsConfirmation', detail: '待核对', mandatory: false, requirement_state: null },
      { key: 'data_schema', state: 'Confirmed', detail: 'ok', mandatory: true, requirement_state: null },
      { key: 'production_evidence', state: 'NeedsConfirmation', detail: '非必需', mandatory: false, requirement_state: null },
    ],
    design_ready: false, test_ready: false, production_ready: false, evidence_origin: 'authoritative',
  };
  it('groups facts and counts only mandatory pending items', () => {
    const groups = completionGroups(readiness);
    const byId = new Map(groups.map(group => [group.id, group]));
    expect(byId.get('process')!.facts.map(fact => fact.key)).toEqual(['workflow']);
    expect(byId.get('resources')!.pending).toBe(1);
    expect(byId.get('resources')!.facts).toHaveLength(2);
    expect(byId.get('capabilities')!.facts).toHaveLength(1);
    expect(byId.get('capabilities')!.pending).toBe(0);
    expect(byId.get('other')!.facts.map(fact => fact.key)).toEqual(['data_schema', 'production_evidence']);
    expect(pendingBlockerText(groups)).toBe('还有 1 项必需检查未完成');
    expect(completionTarget('requirement/' + id(51))).toBe('resources');
    expect(completionTarget('workflow/executable')).toBe('process');
    expect(completionTarget('runtime/' + id(11))).toBe('capabilities');
    expect(completionTarget('data_schema')).toBe('complete');
  });
});

describe('adoptAllPlan / runAdoptAll', () => {
  const row = (over: Partial<RequirementRow>): RequirementRow => ({
    id: id(50), kind: 'business_role', kindLabel: '业务角色', description: 'd', stepName: null,
    origin: 'business_interview', mandatory: true, confirmed: true, bound: false,
    boundResourceId: null, boundVersion: null, factState: null, requirementState: null, ...over,
  });
  const resource = { id: id(60), version: '1.0.0', name: '资源甲' };
  const resolution = (state: string, extra: Record<string, unknown> = {}) => ({ state, candidates: [resource], resource, ...extra });

  it('plans unique candidates in row order and skips bound, unconfirmed, missing and ambiguous', () => {
    const rows = [
      row({ id: id(1) }),
      row({ id: id(2), bound: true, boundResourceId: id(9) }),
      row({ id: id(3), confirmed: false }),
      row({ id: id(4), kind: 'knowledge_asset' }),
      row({ id: id(5), kind: 'data_source' }),
    ];
    const resolutions = {
      business_role: { resolution: resolution('candidate') },
      knowledge_asset: { resolution: resolution('missing_dependency', { candidates: [], resource: null }) },
      data_source: { resolution: resolution('ambiguous_candidate', { candidates: [resource, { id: id(61), version: '1', name: '资源乙' }], resource: null }) },
    };
    const plan = adoptAllPlan(rows, resolutions);
    expect(plan).toHaveLength(1);
    expect(plan[0].row.id).toBe(id(1));
    expect(plan[0].resource.id).toBe(id(60));
  });
  it('runs binds sequentially with fresh revisions and stops on first failure', async () => {
    const plan = adoptAllPlan([row({ id: id(1) }), row({ id: id(2) }), row({ id: id(3) })], {
      business_role: { resolution: resolution('candidate') },
    });
    const calls: [string, number][] = [];
    const results: Record<string, { ok?: string; error?: string }> = {};
    let revision = 5;
    const outcome = await runAdoptAll(plan, {
      bind: async (item, rev) => { calls.push([item.row.id, rev]); if (item.row.id === id(2)) throw new Error('DataError: revision_conflict'); return { revision: rev + 1 }; },
      revisionOf: saved => saved.revision,
      initialRevision: revision,
      resourceName: r => r.name ?? r.id,
      formatError: () => '冲突',
      onResult: (rid, result) => { results[rid] = result; },
      reloadDraft: async () => { revision = 9; },
    });
    expect(outcome).toBe('stopped');
    expect(calls).toEqual([[id(1), 5], [id(2), 6]]);
    expect(results[id(1)].ok).toBe('资源甲');
    expect(results[id(2)].error).toBe('冲突');
    expect(results[id(3)]).toBeUndefined();
  });
  it('completes when every bind succeeds', async () => {
    const plan = adoptAllPlan([row({ id: id(1) }), row({ id: id(2) })], { business_role: { resolution: resolution('candidate') } });
    const calls: number[] = [];
    const outcome = await runAdoptAll(plan, {
      bind: async (_item, rev) => { calls.push(rev); return { revision: rev + 1 }; },
      revisionOf: saved => saved.revision,
      initialRevision: 1,
      resourceName: r => r.name ?? '',
      formatError: () => 'x',
      onResult: () => undefined,
      reloadDraft: async () => undefined,
    });
    expect(outcome).toBe('completed');
    expect(calls).toEqual([1, 2]);
  });
});
