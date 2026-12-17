import { describe, expect, it } from 'vitest';
import type { BusinessBlueprint } from './business-modeling-contract';
import { relaxedRules } from './repair-safety';

const field = (id: string, name: string, required: boolean) => ({ id, name, field_type: 'file', required });
const blueprint = (over: Record<string, unknown> = {}) => ({
  fields: [field('f1', '发票', true), field('f2', '签收单', true), field('f3', '备注', false)],
  workflow: { nodes: [{ id: 'n1', name: '审批', kind: 'human_task' }, { id: 'n2', name: '签收', kind: 'human_task' }] },
  runtime_definition: { human_tasks: [{ node_id: 'n1', actions: [{ action: 'approve' }, { action: 'reject' }], forbid_self_approval: true, time_limit: { amount: 1 } }, { node_id: 'n2', actions: [{ action: 'submit' }], forbid_self_approval: false }] },
  ...over,
}) as unknown as BusinessBlueprint;

describe('business rules a repair may not relax', () => {
  it('names required fields made optional, removed fields, steps and actions, self approval and removed time limits', () => {
    const after = blueprint({
      fields: [field('f1', '发票', false), field('f3', '备注', false)],
      workflow: { nodes: [{ id: 'n1', name: '审批', kind: 'human_task' }] },
      runtime_definition: { human_tasks: [{ node_id: 'n1', actions: [{ action: 'approve' }], forbid_self_approval: false }] },
    });
    expect(relaxedRules(blueprint(), after)).toEqual(['「发票」由必填改为可选', '删除了字段「签收单」', '删除了步骤「签收」', '「审批」去掉了「驳回」', '「审批」允许本人审批自己的申请', '「审批」去掉了办理时限']);
  });
  it('allows tightening and additions', () => {
    const after = blueprint({ fields: [field('f1', '发票', true), field('f2', '签收单', true), field('f3', '备注', true), field('f4', '合同', true)] });
    expect(relaxedRules(blueprint(), after)).toEqual([]);
    expect(relaxedRules(blueprint(), blueprint())).toEqual([]);
  });
});
