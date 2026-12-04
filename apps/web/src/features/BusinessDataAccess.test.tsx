import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { RuntimeStateCards, instanceTitle } from './RealRuntime';

vi.mock('./RuntimeInteraction', () => ({ useRuntimeRead: () => ({ loading: false, data: { version: 3, rules: [
  { subject: { kind: 'person', user_ids: ['a9000000-0000-4000-8000-000000000002'] }, scope: 'participants', fields: 'own_nodes' },
  { subject: { kind: 'org_unit', unit_ids: ['a9000000-0000-4000-8000-000000000003'], include_descendants: true }, scope: 'all', fields: 'all_nodes' },
] }, reload: vi.fn() }) }));
vi.mock('./SubjectPicker', () => ({ SubjectPicker: () => null }));

it('lists the rules with the default explanation', async () => {
  const { BusinessDataAccess } = await import('./BusinessDataAccess');
  const html = renderToStaticMarkup(<BusinessDataAccess businessId="a9000000-0000-4000-8000-000000000001" />);
  expect(html).toContain('数据权限');
  expect(html).toContain('默认：发起人和经手人可查看自己参与的流程，仅本人节点数据');
  expect(html).toContain('指定人员 1 人');
  expect(html).toContain('指定部门 1 个（含下级）');
  expect(html).toContain('本流程参与人');
  expect(html).toContain('仅本人节点');
  expect(html).toContain('全部流程');
  expect(html).toContain('全部节点');
  expect(html).toContain('新增规则');
  expect(renderToStaticMarkup(<BusinessDataAccess businessId="a9000000-0000-4000-8000-000000000001" readonly />)).toContain('disabled');
});

it('uses 问数 wording for a data Q&A model: who and actions only, the real default', async () => {
  const { BusinessDataAccess } = await import('./BusinessDataAccess');
  const html = renderToStaticMarkup(<BusinessDataAccess businessId="a9000000-0000-4000-8000-000000000001" variant="data_qa" />);
  expect(html).toContain('默认：未添加规则时，只有管理员可以使用这个问数模型');
  expect(html).toContain('指定人员 1 人');
  expect(html).toContain('>谁<');
  expect(html).toContain('>操作<');
  for (const process of ['流程数据', '范围', '字段', '本流程参与人', '仅本人节点', '发起人和经手人']) expect(html).not.toContain(process);
});

const summary = { id: 'a9000000-0000-4000-8000-0000000000aa', business_id: 'b', version_id: 'v', deployment_id: 'd', business_name: '报修流程', business_status_id: 's', business_status_label: '处理中', workflow_state: 'running' as const, integration_status: 'pending' as const, applicant_id: 'u', revision: 1, updated_at: 't' };

it('shows the public header: title, current node and applicant name', () => {
  expect(instanceTitle(summary)).toBe('报修流程 · a9000000');
  const html = renderToStaticMarkup(<RuntimeStateCards summary={{ ...summary, current_node_name: '主管审批', applicant_name: '张三' }} tasks={[]} />);
  expect(html).toContain('报修流程 · a9000000');
  expect(html).toContain('当前节点：主管审批');
  expect(html).toContain('发起人：张三');
  expect(renderToStaticMarkup(<RuntimeStateCards summary={summary} tasks={[]} />)).toContain('当前节点：—');
});
