import { describe, expect, it } from 'vitest';
import { procurementWorkflowXml } from './business-graph-fixtures';
import { assigneeLane, laneNamesOf, lanePeople, needsLaneNames, nodeHandlerLabel, projectRoleLanes } from './business-lanes';
import type { Blueprint, BlueprintGraph, BusinessNode, NodeAssignee } from './business-workspace';

type Box = BlueprintGraph['nodes'][number];
const node = (id: string, name: string, kind: BusinessNode['kind'], roleRef = '', roleConfirmed?: boolean): BusinessNode =>
  ({ id, name, kind, roleRef, ...(roleConfirmed === undefined ? {} : { roleConfirmed }), capabilityRef: '', mode: 'internal', precondition: '' });
// Synthetic procurement roles（虚构）; the ERP result is a platform step without a bound role.
const procurementNodes: BusinessNode[] = [
  node('request', '提交采购申请', 'human', 'role-requester', true),
  node('department', '部门经理审批', 'human', 'role-department', true),
  node('manager', '总经理审批', 'human', 'role-general', true),
  node('create-order', '创建采购订单', 'action', 'role-buyer', true),
  node('exception', '异常人工处理', 'human', 'role-buyer', true),
  node('result', '记录企业资源计划系统结果', 'query'),
];
const roleNames: Record<string, string> = { 'role-requester': '申请人', 'role-department': '部门经理', 'role-general': '总经理', 'role-buyer': '采购专员' };
const roleName = (id: string) => roleNames[id];
const process = (body: string) => `<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="defs" targetNamespace="https://example.test/platform"><bpmn:process id="p" isExecutable="false">${body}</bpmn:process></bpmn:definitions>`;
const flow = (id: string, source: string, target: string, name?: string) => `<bpmn:sequenceFlow id="${id}" sourceRef="${source}" targetRef="${target}"${name ? ` name="${name}"` : ''}/>`;

const byId = (graph: BlueprintGraph, id: string) => { const found = graph.nodes.find(item => item.id === id); expect(found, id).toBeDefined(); return found!; };
const laneOf = (graph: BlueprintGraph, box: Box) => graph.lanes?.find(lane => box.y >= lane.top && box.y + box.h <= lane.top + lane.height)?.label;
const centerX = (box: Box) => box.x + box.w / 2;
const open = (a: number, b: number, low: number, high: number) => Math.max(Math.min(a, b), low) < Math.min(Math.max(a, b), high) - 1e-9;

/** Boxes stay inside the canvas and never overlap, except a boundary event on its own host border. */
function expectDrawable(graph: BlueprintGraph, attached: Record<string, string> = {}) {
  for (const box of graph.nodes) for (const value of [box.x, box.y, box.x + box.w, box.y + box.h]) { expect(value).toBeGreaterThanOrEqual(0); expect(value).toBeLessThanOrEqual(100); }
  for (const [index, a] of graph.nodes.entries()) for (const b of graph.nodes.slice(index + 1)) {
    if (attached[a.id] === b.id || attached[b.id] === a.id) continue;
    expect(open(a.x, a.x + a.w, b.x, b.x + b.w) && open(a.y, a.y + a.h, b.y, b.y + b.h), a.id + ' overlaps ' + b.id).toBe(false);
  }
  for (const edge of graph.edges) {
    expect(edge.points.length, edge.id).toBeGreaterThan(1);
    for (const value of edge.points.flat()) { expect(value).toBeGreaterThanOrEqual(0); expect(value).toBeLessThanOrEqual(100); }
    for (const [index, [x, y]] of edge.points.slice(1).entries()) {
      const [px, py] = edge.points[index];
      expect(px === x || py === y, edge.id + ' segment is orthogonal').toBe(true);
      expect(px === x && py === y, edge.id + ' segment has length').toBe(false);
    }
  }
}

/** No connector segment crosses the interior of a node that is not one of its own endpoints. */
function expectClearRoutes(graph: BlueprintGraph, endpoints: Record<string, [string, string]>) {
  for (const edge of graph.edges) for (const box of graph.nodes) {
    if (endpoints[edge.id].includes(box.id)) continue;
    for (const [index, [x, y]] of edge.points.slice(1).entries()) {
      const [px, py] = edge.points[index];
      const crosses = py === y ? y > box.y && y < box.y + box.h && open(px, x, box.x, box.x + box.w) : x > box.x && x < box.x + box.w && open(py, y, box.y, box.y + box.h);
      expect(crosses, edge.id + ' crosses ' + box.id).toBe(false);
    }
  }
}

describe('projectRoleLanes', () => {
  const procurementFlows: Record<string, [string, string]> = { 'start-request': ['start', 'request'], 'request-department': ['request', 'department'], 'department-amount': ['department', 'amount'], 'amount-manager': ['amount', 'manager'], 'amount-create': ['amount', 'create-order'], 'manager-create': ['manager', 'create-order'], 'department-exception': ['department', 'exception'], 'create-exception': ['create-order', 'exception'], 'create-result': ['create-order', 'result'], 'result-end': ['result', 'end'] };

  it('draws the formal procurement lanes from the saved BPMN and bound roles', () => {
    const graph = projectRoleLanes(procurementWorkflowXml(), procurementNodes, roleName)!;
    expect(graph.lanes?.map(lane => lane.label)).toEqual(['申请人', '部门经理', '总经理', '采购专员', '平台']);
    expect(graph.lanes?.reduce((sum, lane) => sum + lane.height, 0)).toBeCloseTo(100);
    expect(Object.fromEntries(graph.nodes.map(box => [box.id, laneOf(graph, box)]))).toEqual({ start: '申请人', request: '申请人', department: '部门经理', amount: '部门经理', manager: '总经理', 'create-order': '采购专员', exception: '采购专员', result: '平台', end: '平台' });
    // Hand-offs to another role stay in the same column; follow-up work in the same lane moves right.
    expect(centerX(byId(graph, 'department'))).toBeCloseTo(centerX(byId(graph, 'request')));
    expect(centerX(byId(graph, 'manager'))).toBeCloseTo(centerX(byId(graph, 'amount')));
    expect(byId(graph, 'request').x).toBeGreaterThan(byId(graph, 'start').x);
    expect(byId(graph, 'exception').x).toBeGreaterThan(byId(graph, 'create-order').x);
    expect(byId(graph, 'end').x).toBeGreaterThan(byId(graph, 'result').x);
    expect(graph.nodes.map(box => [box.id, box.nodeId, box.kind, box.tone])).toEqual([
      ['start', undefined, 'terminal', 'green'], ['request', 'request', 'task', 'blue'], ['department', 'department', 'task', 'blue'],
      ['amount', undefined, 'condition', 'amber'], ['manager', 'manager', 'task', 'blue'], ['create-order', 'create-order', 'task', 'blue'],
      ['exception', 'exception', 'task', 'blue'], ['result', 'result', 'task', 'purple'], ['end', undefined, 'terminal', 'green'],
    ]);
    expect(graph.edges.map(edge => edge.id).sort()).toEqual(Object.keys(procurementFlows).sort());
    expect(Object.fromEntries(graph.edges.filter(edge => edge.label).map(edge => [edge.id, edge.label]))).toEqual({ 'amount-manager': '是', 'amount-create': '否', 'department-exception': '拒绝 / 异常', 'create-exception': 'API 失败' });
    for (const edge of graph.edges.filter(item => item.label)) expect(edge.labelAt).toHaveLength(2);
    // Sequence-flow names are displayed, never interpreted as failure semantics.
    expect(graph.edges.every(edge => !edge.tone && !edge.dashed)).toBe(true);
    expectDrawable(graph);
    expectClearRoutes(graph, procurementFlows);
  });

  it('ends each connector on the side of its target box', () => {
    const graph = projectRoleLanes(procurementWorkflowXml(), procurementNodes, roleName)!;
    for (const edge of graph.edges) {
      const target = byId(graph, procurementFlows[edge.id][1]), [x, y] = edge.points.at(-1)!;
      const onVertical = (Math.abs(x - target.x) < 1e-9 || Math.abs(x - target.x - target.w) < 1e-9) && y > target.y && y < target.y + target.h;
      const onHorizontal = (Math.abs(y - target.y) < 1e-9 || Math.abs(y - target.y - target.h) < 1e-9) && x > target.x && x < target.x + target.w;
      expect(onVertical || onHorizontal, edge.id).toBe(true);
    }
  });

  it('separates missing or unconfirmed roles from platform-executed steps', () => {
    const xml = process('<bpmn:startEvent id="s"/><bpmn:userTask id="a" name="填写"/><bpmn:userTask id="b" name="复核"/><bpmn:serviceTask id="c" name="同步"/><bpmn:userTask id="d" name="未建模"/><bpmn:endEvent id="e"/>'
      + flow('f1', 's', 'a') + flow('f2', 'a', 'b') + flow('f3', 'b', 'c') + flow('f4', 'c', 'd') + flow('f5', 'd', 'e'));
    const graph = projectRoleLanes(xml, [node('a', '填写', 'human', 'role-requester'), node('b', '复核', 'human', 'role-department', false), node('c', '同步', 'action')], roleName)!;
    expect(graph.lanes?.map(lane => lane.label)).toEqual(['申请人', '待确认处理人', '平台']);
    expect(['s', 'a', 'b', 'c', 'd', 'e'].map(id => laneOf(graph, byId(graph, id)))).toEqual(['申请人', '申请人', '待确认处理人', '平台', '待确认处理人', '待确认处理人']);
    expect(byId(graph, 'd').nodeId).toBeUndefined();
    expectDrawable(graph);
  });

  it('places every step in the platform lane when no role is bound', () => {
    const xml = process('<bpmn:startEvent id="s"/><bpmn:serviceTask id="a" name="查询"/><bpmn:endEvent id="e"/>' + flow('f1', 's', 'a') + flow('f2', 'a', 'e'));
    const graph = projectRoleLanes(xml, [node('a', '查询', 'query')], roleName)!;
    expect(graph.lanes?.map(lane => lane.label)).toEqual(['平台']);
    expect(graph.lanes?.[0]).toMatchObject({ top: 0, height: 100 });
    expect(graph.nodes.map(box => box.x)).toEqual([...graph.nodes.map(box => box.x)].sort((a, b) => a - b));
    expectDrawable(graph);
  });

  it('labels a bound role whose name has not been read without exposing its ID', () => {
    const xml = process('<bpmn:userTask id="a" name="办理"/>');
    const graph = projectRoleLanes(xml, [node('a', '办理', 'human', '0b9d0e57-2a3f-4c55-9e4f-1f0f5b4ad2c1', true)], () => undefined)!;
    expect(graph.lanes?.map(lane => lane.label)).toEqual(['已绑定角色']);
    expect(JSON.stringify(graph)).not.toContain('0b9d0e57');
  });

  it('draws a return loop as a dashed connector without overlapping steps', () => {
    const xml = process('<bpmn:startEvent id="s"/><bpmn:userTask id="a" name="提交"/><bpmn:userTask id="b" name="审核"/><bpmn:exclusiveGateway id="g" name="通过？"/><bpmn:endEvent id="e"/>'
      + flow('f1', 's', 'a') + flow('f2', 'a', 'b') + flow('f3', 'b', 'g') + flow('back', 'g', 'a', '退回') + flow('f4', 'g', 'e', '通过'));
    const graph = projectRoleLanes(xml, [node('a', '提交', 'human', 'role-requester', true), node('b', '审核', 'human', 'role-department', true)], roleName)!;
    const back = graph.edges.find(edge => edge.id === 'back')!;
    expect(back).toMatchObject({ dashed: true, label: '退回' });
    expect(graph.edges.filter(edge => edge.dashed).map(edge => edge.id)).toEqual(['back']);
    expect(laneOf(graph, byId(graph, 'g'))).toBe('部门经理');
    expectDrawable(graph);
    expectClearRoutes(graph, { f1: ['s', 'a'], f2: ['a', 'b'], f3: ['b', 'g'], back: ['g', 'a'], f4: ['g', 'e'] });
  });

  it('attaches boundary events to their host and marks timer and error exits', () => {
    const xml = process('<bpmn:startEvent id="s"/><bpmn:userTask id="a" name="审批"/>'
      + '<bpmn:boundaryEvent id="timer" attachedToRef="a" cancelActivity="false"><bpmn:timerEventDefinition><bpmn:timeDuration>PT24H</bpmn:timeDuration></bpmn:timerEventDefinition></bpmn:boundaryEvent>'
      + '<bpmn:serviceTask id="remind" name="提醒"/><bpmn:serviceTask id="call" name="调用"/>'
      + '<bpmn:boundaryEvent id="fail" attachedToRef="call"><bpmn:errorEventDefinition/></bpmn:boundaryEvent><bpmn:userTask id="handle" name="人工处理"/><bpmn:endEvent id="e"/>'
      + flow('f1', 's', 'a') + flow('f2', 'a', 'call') + flow('t1', 'timer', 'remind') + flow('x1', 'fail', 'handle') + flow('f3', 'call', 'e') + flow('f4', 'handle', 'e'));
    const graph = projectRoleLanes(xml, [node('a', '审批', 'human', 'role-department', true), node('remind', '提醒', 'reminder'), node('call', '调用', 'action'), node('handle', '人工处理', 'human', 'role-buyer', true)], roleName)!;
    const host = byId(graph, 'a'), timer = byId(graph, 'timer'), call = byId(graph, 'call'), fail = byId(graph, 'fail');
    expect(timer).toMatchObject({ kind: 'terminal', tone: 'amber', label: '定时器' });
    expect(fail).toMatchObject({ kind: 'terminal', tone: 'red', label: '异常' });
    expect(timer.y + timer.h / 2).toBeCloseTo(host.y + host.h);
    expect(timer.x).toBeGreaterThan(host.x);
    expect(timer.x + timer.w).toBeLessThanOrEqual(host.x + host.w + 1e-9);
    expect(fail.y + fail.h / 2).toBeCloseTo(call.y + call.h);
    expect(laneOf(graph, byId(graph, 'remind'))).toBe('平台');
    expect(graph.edges.find(edge => edge.id === 't1')).toMatchObject({ tone: 'amber', dashed: true });
    expect(graph.edges.find(edge => edge.id === 'x1')).toMatchObject({ tone: 'red', dashed: true });
    expect(byId(graph, 'remind').nodeId).toBe('remind');
    expect(byId(graph, 'remind').tone).toBe('amber');
    expectDrawable(graph, { timer: 'a', fail: 'call' });
  });

  it('returns no projection for XML it cannot read as one process', () => {
    expect(projectRoleLanes('', procurementNodes, roleName)).toBeUndefined();
    expect(projectRoleLanes('<bpmn:definitions/>', procurementNodes, roleName)).toBeUndefined();
    expect(projectRoleLanes(process(''), procurementNodes, roleName)).toBeUndefined();
    expect(projectRoleLanes(process('<bpmn:userTask id="a"/>').replace('</bpmn:definitions>', '<bpmn:process id="q"><bpmn:userTask id="b"/></bpmn:process></bpmn:definitions>'), procurementNodes, roleName)).toBeUndefined();
    expect(projectRoleLanes(process('<bpmn:userTask id="a"/>').replace('<bpmn:process', '<bpmn:collaboration id="c"/><bpmn:process'), procurementNodes, roleName)).toBeUndefined();
  });

  it('is deterministic and leaves its inputs unchanged', () => {
    const xml = procurementWorkflowXml(), nodes = structuredClone(procurementNodes), before = structuredClone(nodes);
    const first = projectRoleLanes(xml, nodes, roleName), second = projectRoleLanes(xml, nodes, roleName);
    expect(second).toEqual(first);
    expect(nodes).toEqual(before);
    expect(xml).toBe(procurementWorkflowXml());
  });

  // Synthetic directory（虚构）: subject-assigned versions name people and departments, not roles.
  const zhang = 'u-zhang', li = 'u-li', sales = 'unit-sales', ops = 'unit-ops';
  const names = laneNamesOf({ organizations: [], memberships: [], people: [{ id: zhang, name: '张三（虚构）', account: 'zhang', status: 'enabled' }, { id: li, name: '李四（虚构）', account: 'li', status: 'disabled' }], units: [{ id: sales, organization_id: 'o', parent_id: null, name: '销售部（虚构）', code: 's', status: 'active', sort_order: 0 }, { id: ops, organization_id: 'o', parent_id: null, name: '运维部（虚构）', code: 'p', status: 'archived', sort_order: 1 }] });
  const assigned = (id: string, name: string, assignee: NodeAssignee): BusinessNode => ({ ...node(id, name, 'human'), assignee });

  it('draws lanes from assigned people, departments and leaders on converted versions', () => {
    const xml = process('<bpmn:startEvent id="s"/><bpmn:userTask id="a" name="提交"/><bpmn:userTask id="b" name="主管审批"/><bpmn:userTask id="c" name="复核"/><bpmn:userTask id="d" name="经理确认"/><bpmn:serviceTask id="e" name="登记"/><bpmn:userTask id="g" name="补充"/><bpmn:endEvent id="z"/>'
      + flow('f1', 's', 'a') + flow('f2', 'a', 'b') + flow('f3', 'b', 'c') + flow('f4', 'c', 'd') + flow('f5', 'd', 'e') + flow('f6', 'e', 'g') + flow('f7', 'g', 'z'));
    const blueprintNodes = [
      assigned('a', '提交', { applicant: true, userIds: [], subjects: [] }),
      assigned('b', '主管审批', { userIds: [], subjects: [{ kind: 'org_unit', unit_ids: [sales], include_descendants: true }] }),
      assigned('c', '复核', { userIds: [], subjects: [{ kind: 'person', user_ids: [zhang, li] }] }),
      assigned('d', '经理确认', { userIds: [], subjects: [{ kind: 'unit_leader', of: 'applicant', levels: 1 }, { kind: 'org_unit', unit_ids: [ops], include_descendants: false }] }),
      node('e', '登记', 'action'),
      // Same people in another order and through the designated list share the review lane.
      assigned('g', '补充', { userIds: [li], subjects: [{ kind: 'person', user_ids: [zhang] }] }),
    ];
    const graph = projectRoleLanes(xml, blueprintNodes, roleName, names)!;
    expect(graph.lanes?.map(lane => lane.label)).toEqual(['发起人', '销售部（虚构）（含下级）', '张三（虚构）、李四（虚构）（已停用）', '运维部（虚构）（已归档） · 发起人所在部门上 1 级负责人', '平台']);
    expect(Object.fromEntries(['s', 'a', 'b', 'c', 'd', 'e', 'g', 'z'].map(id => [id, laneOf(graph, byId(graph, id))]))).toMatchObject({ s: '发起人', a: '发起人', b: '销售部（虚构）（含下级）', c: '张三（虚构）、李四（虚构）（已停用）', g: '张三（虚构）、李四（虚构）（已停用）', e: '平台' });
    const text = JSON.stringify(graph);
    for (const id of [zhang, li, sales, ops]) expect(text).not.toContain(id);
    expectDrawable(graph);
  });

  it('labels assignments generically before or without the directory and never by identifier', () => {
    const value: NodeAssignee = { userIds: [zhang, 'u-gone'], subjects: [{ kind: 'org_unit', unit_ids: [sales], include_descendants: false }, { kind: 'unit_leader', of: 'previous_handler', levels: 0 }] };
    expect(assigneeLane(value)?.label).toBe('指定人员 2 人 · 指定部门 1 个 · 上一节点处理人所在部门负责人');
    expect(assigneeLane(value, names)?.label).toBe('张三（虚构）、未知人员 · 销售部（虚构） · 上一节点处理人所在部门负责人');
    expect(assigneeLane({ userIds: ['1', '2', '3', '4', '5'], subjects: [] }, names)?.label).toBe('未知人员、未知人员、未知人员 等 5 人');
    expect(assigneeLane({ userIds: [], subjects: [] })).toBeUndefined();
    // Descendant inclusion is part of the lane identity.
    expect(assigneeLane({ userIds: [], subjects: [{ kind: 'org_unit', unit_ids: [sales], include_descendants: true }] })?.key).not.toBe(assigneeLane({ userIds: [], subjects: [{ kind: 'org_unit', unit_ids: [sales], include_descendants: false }] })?.key);
  });

  it('keeps bound roles first for older versions and asks for the directory only when names are needed', () => {
    const both: BusinessNode = { ...node('a', '审批', 'human', 'role-department', true), assignee: { userIds: [zhang], subjects: [] } };
    expect(nodeHandlerLabel(both, roleName, names)).toBe('部门经理');
    expect(nodeHandlerLabel({ ...both, roleRef: '' }, roleName, names)).toBe('张三（虚构）');
    expect(nodeHandlerLabel(node('b', '处理', 'human'), roleName, names)).toBeUndefined();
    const blueprint = (nodes: BusinessNode[]): Blueprint => ({ nodes, fields: [], requiredKnowledge: [], extraDependencies: [], permission: '', rules: '', sla: '' });
    expect(needsLaneNames(blueprint([assigned('a', '提交', { applicant: true, userIds: [], subjects: [{ kind: 'unit_leader', of: 'applicant', levels: 0 }] })]))).toBe(false);
    expect(needsLaneNames(blueprint([assigned('a', '提交', { userIds: [zhang], subjects: [] })]))).toBe(true);
    expect(needsLaneNames(undefined)).toBe(false);
  });

  it('names profile-less people by account or account label and lists the people a lane needs', () => {
    const directory = { organizations: [], units: [], memberships: [], people: [{ id: 'u-a', name: 'u-a', account: 'local-admin', status: 'enabled', hasName: false }, { id: 'u-b', name: 'u-b', account: '', status: 'enabled', hasName: false }, { id: 'u-c', name: 'u-c', account: '', status: 'enabled', hasName: false }] };
    const labelled = laneNamesOf(directory, new Map([['u-b', 'admin'], ['u-x', 'outside']]));
    expect(['u-a', 'u-b', 'u-c', 'u-x'].map(labelled.person)).toEqual(['local-admin', 'admin', undefined, 'outside']);
    const blueprint: Blueprint = { nodes: [assigned('a', '审批', { userIds: ['u-b'], subjects: [{ kind: 'person', user_ids: ['u-a', 'u-b'] }] }), node('b', '登记', 'action')], fields: [], requiredKnowledge: [], extraDependencies: [], permission: '', rules: '', sla: '' };
    expect(lanePeople(blueprint)).toEqual(['u-b', 'u-a']);
    expect(lanePeople(undefined)).toEqual([]);
  });
});
