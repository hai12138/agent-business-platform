import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import type { RuntimeProjection } from '../data/workflow-runtime';
import type { RuntimeDetail, RuntimeField, RuntimeSummary, TaskInteraction } from '../data/workflow-runtime-contract';
import { Status, Table } from '../ui/components';
import { Link } from '../ui/router';
import { ConversationQueryResult } from './ConversationQueryResult';
import { RuntimeFields } from './RuntimeInteraction';

// All business names, fields, values, and identifiers below are fictional.
const id = 'a5100000-0000-4000-8000-000000000001';
const versionId = 'a5100000-0000-4000-8000-000000000002';
const taskId = 'a5100000-0000-4000-8000-000000000003';
const summary: RuntimeSummary = {
  id, business_id: id, version_id: versionId, deployment_id: id,
  business_name: 'Business My Work（虚构）', business_status_id: id,
  business_status_label: 'Business TEST status（虚构）', workflow_state: 'running',
  integration_status: 'outcome_unknown', applicant_id: id, revision: 7,
  updated_at: '2026-10-18T00:00:00Z',
};
const fields: RuntimeField[] = [{
  id, label: 'Human Task Field（虚构）', section: 'My Work Section（虚构）',
  field_type: 'choice', required: true, readonly: false,
  validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: ['Original Choice（虚构）'] },
  value: 'Original Choice（虚构）',
}];
const detail: RuntimeDetail = {
  summary, fields, workflow_nodes: [{ id, name: 'Workflow Node（虚构）', kind: 'HumanTask' }],
  tasks: [], next_task_cursor: 'opaque-task-cursor',
};
const task: TaskInteraction = {
  summary, fields, node_name: 'Human Task Node（虚构）',
  task: {
    id: taskId, instance_id: id, engine_task_id: 'engine-task-fictional', node_id: id,
    state: 'in_progress', participants: [], candidate_ids: [id], pending_command_id: null,
    revision: 3, error_code: null, created_at: summary.updated_at, updated_at: summary.updated_at,
  },
  actions: [{ action: 'approve', enabled: true, confirmation: true, requires_reason: false, requires_input: false, eligible_target_ids: [], failure: null }],
};

function elements(node: ReactNode): ReactElement<Record<string, unknown>>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Record<string, unknown>>(child)
    ? [child, ...elements(child.props.children as ReactNode)] : []);
}
function find<T>(node: ReactNode, type: unknown): ReactElement<T> {
  const found = elements(node).find(element => element.type === type);
  if (!found) throw new Error('Expected component missing');
  return found as ReactElement<T>;
}
function expectReadonlyDetail(tree: ReactNode, html: string) {
  const fieldView = find<Parameters<typeof RuntimeFields>[0]>(tree, RuntimeFields);
  expect(fieldView.props.fields).toBe(fields);
  expect(fieldView.props.values).toEqual({});
  expect(fieldView.props.onChange).toBeUndefined();
  expect(html).toContain('readOnly=""');
  expect(html).toContain('Human Task Field（虚构）');
  expect(html).toContain('My Work Section（虚构）');
  expect(html).toContain('Original Choice（虚构）');
  expect(html).not.toMatch(/<(?:button|form|select|textarea)\b/);
  expect(find<Parameters<typeof Link>[0]>(tree, Link).props.href).toBe('/my-work/instances/' + id);
}

it('localizes the next-page hint without changing instance facts, status tone, or navigation', () => {
  const projection: RuntimeProjection = { kind: 'instances', value: { items: [summary, { ...summary, id: taskId, business_status_label: '已完成' }], next_cursor: 'opaque-instance-cursor' } };
  const before = structuredClone(projection);
  const tree = ConversationQueryResult({ projection });
  const html = renderToStaticMarkup(tree);
  expect(html).toContain('还有可见记录，请从我的工作继续查询。');
  expect(html).toContain('业务 / 实例');
  expect(html).toContain('Business My Work（虚构）');
  expect(html).toContain('badge tone-blue">Business TEST status（虚构）');
  expect(html).toContain('badge tone-green">已完成');
  expect(html).toContain('运行中');
  expect(html).toContain('结果待核实');
  expect(html).toContain('href="/my-work/instances/' + id + '"');
  expect(html).toContain('href="/my-work/instances/' + taskId + '"');
  expect(html).not.toMatch(/<(?:button|form|input)\b/);
  const table = find<Parameters<typeof Table<RuntimeSummary>>[0]>(tree, Table);
  expect(table.props.rows).toBe(projection.value.items);
  expect(table.props.onRowSelect).toBeUndefined();
  const businessColumn = table.props.columns.find(column => column.key === 'business')!;
  expect(find<Parameters<typeof Status>[0]>(businessColumn.render(summary), Status).props.value).toBe(summary.business_status_label);
  expect(projection).toEqual(before);
});

it('keeps a sparse page empty while retaining the localized continuation hint', () => {
  const projection: RuntimeProjection = { kind: 'instances', value: { items: [], next_cursor: 'opaque-sparse-cursor' } };
  const before = structuredClone(projection);
  const html = renderToStaticMarkup(ConversationQueryResult({ projection }));
  expect(html).toContain('当前授权范围内没有记录');
  expect(html).toContain('还有可见记录，请从我的工作继续查询。');
  expect(html).not.toContain('<table');
  expect(html).not.toContain('<button');
  expect(projection).toEqual(before);
});

it('omits the continuation hint once the server cursor is absent', () => {
  for (const items of [[], [summary]]) {
    const html = renderToStaticMarkup(ConversationQueryResult({ projection: { kind: 'instances', value: { items, next_cursor: null } } }));
    expect(html).not.toContain('还有可见记录');
  }
});

it('keeps instance fields read-only and preserves custom labels, raw IDs, and pinned version', () => {
  const before = structuredClone(detail);
  const tree = ConversationQueryResult({ projection: { kind: 'instance', value: detail } });
  const html = renderToStaticMarkup(tree);
  expect(html).toContain('Business My Work（虚构）');
  expect(html).toContain('实例 ' + id + ' · 固定版本 ' + versionId);
  expect(html).toContain('业务：Business TEST status（虚构）');
  expect(html).toContain('流程：运行中');
  expect(html).toContain('集成：结果待核实');
  expect(html).toContain('查看同一业务事实');
  expectReadonlyDetail(tree, html);
  expect(detail).toEqual(before);
});

it('localizes only the fixed task prefix and exposes no task actions even when approval is enabled', () => {
  const before = structuredClone(task);
  const tree = ConversationQueryResult({ projection: { kind: 'task', value: task } });
  const html = renderToStaticMarkup(tree);
  expect(html).toContain('人工任务 ' + taskId + ' · Human Task Node（虚构） · 处理中');
  expect(html).toContain('业务：Business TEST status（虚构）');
  expect(html).not.toContain('确认批准');
  expectReadonlyDetail(tree, html);
  expect(task).toEqual(before);
});

it('does not turn a ready start projection into an actionable form', () => {
  const projection: RuntimeProjection = { kind: 'start', value: {
    deployment: { id, business_id: id, version_id: versionId, business_name: 'Business Start（虚构）', environment: 'TEST', ready: true },
    fields, sources: ['api', 'admin_test'], confirmation: true,
  } };
  const before = structuredClone(projection);
  expect(ConversationQueryResult({ projection })).toBeNull();
  expect(projection).toEqual(before);
});
