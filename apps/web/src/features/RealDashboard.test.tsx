import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import type { RealDashboardData } from '../data/real-dashboard';
import type { RuntimeTask } from '../data/workflow-runtime-contract';
import { RealDashboardView } from './RealDashboard';
const actor = 'a1100000-0000-4000-8000-000000000001';
function data(): RealDashboardData { return { subjectId: actor, businesses: { status: 'ok', value: [] }, agents: { status: 'ok', value: [] },
  tasks: { status: 'ok', value: { items: [], next_cursor: null } }, instances: { status: 'ok', value: { items: [], next_cursor: null } }, deployments: { status: 'ok', value: { items: [], next_cursor: null } } }; }
const render = (value = data()) => renderToStaticMarkup(<RealDashboardView data={value} reload={vi.fn()}/>);
function task(node: string, candidate: string, state: RuntimeTask['state'] = 'unclaimed'): RuntimeTask {
  return { id: node, instance_id: actor, engine_task_id: 'private-engine', node_id: node, state, participants: [], candidate_ids: [candidate], pending_command_id: null, revision: 1, error_code: null, created_at: '', updated_at: '' };
}
it('retains the formal regions with explicit unavailable aggregate metrics and bounded windows', () => {
  const html = render(); for (const title of ['工作台', '我的待办', '业务进展', '智能体概况', '运行概况', '最近变更', '待接入数据需求', '知识需求提醒']) expect(html).toContain(title);
  for (const style of ['f9-dashboard', 'dashboard-main', 'dashboard-bottom', 'metrics']) expect(html).toContain(style);
  expect(html).toContain('最多 100 条'); expect(html).toContain('活动任务'); expect(html).toContain('异常命令');
  expect(html).toContain('活动发布'); expect(html).not.toContain('良好');
  expect(html).not.toMatch(/全局告警查询尚未开放|发布统计暂不可用|整体健康状态/);
  expect(html).not.toMatch(/授权读取窗口|不作推断|真实发布汇总|API Contract|Mock|Hybrid|待接入与验收/);
});
it('makes denial visible in its region without replacing it with an empty success or hiding other regions', () => {
  const value = data(); value.businesses = { status: 'denied', message: '业务读取拒绝（403）' };
  const html = render(value); expect(html).toContain('业务读取拒绝（403）'); expect(html).not.toContain('本页暂无可见业务'); expect(html).toContain('测试环境工作流部署：0'); expect(html).toContain('智能体概况');
});
it('uses the verified subject for own candidate tasks and does not display another user or completed tasks', () => {
  const value = data(); value.tasks = { status: 'ok', value: { items: [task('my-task', actor), task('other-task', 'u1'), task('completed-task', actor, 'completed')], next_cursor: 'secret-cursor-not-for-display' } };
  const html = render(value); expect(html).toContain('my-task'); expect(html).not.toContain('other-task'); expect(html).not.toContain('completed-task'); expect(html).not.toContain('private-engine'); expect(html).not.toContain('secret-cursor'); expect(html).toContain('href="/my-work"');
});
it.each(['unclaimed', 'assigned', 'in_progress'] as const)('shows a candidate task only before claim: %s', state => {
  const value = data(); value.tasks = { status: 'ok', value: { items: [task('candidate-window-task', actor, state)], next_cursor: null } };
  expect(render(value).includes('candidate-window-task')).toBe(state === 'unclaimed');
});
const delegate = 'a1100000-0000-4000-8000-000000000002';
function delegatedTask(state: RuntimeTask['participants'][number]['state']): RuntimeTask {
  return { ...task('delegation-window-task', actor, 'in_progress'), participants: [{ id: actor, user_id: actor, placement: 'original', state,
    delegate_id: delegate, delegated_outcome: null, outcome: null, order: 0 }] };
}
it.each([
  ['delegated', actor, false], ['delegated', delegate, true],
  ['awaiting_confirmation', actor, true], ['awaiting_confirmation', delegate, false],
  ['active', actor, true], ['active', delegate, false],
  ['waiting', actor, false], ['waiting', delegate, false],
] as const)('matches the current participant lifecycle: %s, viewer %s', (state, viewer, visible) => {
  const value = data(); value.subjectId = viewer; value.tasks = { status: 'ok', value: { items: [delegatedTask(state)], next_cursor: null } };
  expect(render(value).includes('delegation-window-task')).toBe(visible);
});
it('does not interpret confirmed requirements as satisfied knowledge or production readiness', () => {
  const value = data(); value.businesses = { status: 'ok', value: [{ id: actor, name: 'Contract review', description: 'Review evidence', revision: 4, updatedAt: '2026-10-09T00:00:00Z', needs: [{ id: actor, description: 'Need governing policy', kind: 'knowledge_asset', mandatory: true, confirmed: true }] }] };
  const html = render(value); expect(html).toContain('Need governing policy'); expect(html).toContain('需求声明已确认'); expect(html).not.toContain('确认需求后仍须核验知识是否满足'); expect(html).not.toMatch(/Test Ready|Production Ready/); expect(html).toContain('/resources/requirements?business=');
});
it('does not convert runtime read errors into zero activity or health', () => {
  const value = data(); value.instances = { status: 'error', message: '实例读取失败' }; value.deployments = { status: 'denied', message: '部署拒绝（403）' };
  const html = render(value); expect(html).toContain('实例读取失败'); expect(html).toContain('部署拒绝（403）'); expect(html).not.toContain('活动业务实例：0'); expect(html).not.toContain('测试环境工作流部署：0');
});

it.each([['unclaimed','待领取'],['assigned','已分配'],['in_progress','处理中'],['intervention_required','需人工介入']] as const)('labels visible task state %s without changing ownership or tone', (state,label)=>{
 const value=data();const item=task('TEST Draft 节点（虚构）',actor,state);item.participants=[{id:actor,user_id:actor,placement:'original',state:'active',delegate_id:null,delegated_outcome:null,outcome:null,order:0}];value.tasks={status:'ok',value:{items:[item],next_cursor:null}};const before=structuredClone(value);
 const result=render(value);expect(result).toContain('badge tone-blue">'+label);expect(result).toContain(item.node_id);expect(result).toContain('href="/my-work"');expect(value).toEqual(before);
});

it('uses complete current environment counts and distinguishes failed statistics from zero',()=>{
 const value=data();value.operations={status:'ok',value:{instances:21,active_instances:2,active_tasks:5,command_exceptions:7,intervention_instances:1,active_releases:2,bound_channels:2,published_agents:1}};
 const html=render(value);expect(html).toContain('metric-value">7');expect(html).toContain('metric-value">5');expect(html).toContain('当前需要介入的实例：1');
 value.operations={status:'denied',message:'统计读取拒绝'};const denied=render(value);expect(denied).toContain('统计读取拒绝');expect(denied).not.toContain('metric-value">7');
});
