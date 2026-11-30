import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import type { RecordModel } from '../data/contracts';
import { procurementGraphs, procurementWorkflowXml } from '../data/business-graph-fixtures';
import type { Blueprint, BusinessNode } from '../data/business-workspace';
import { BusinessBlueprintGraph } from './BusinessBlueprintGraph';
import { BlueprintProjection } from './BusinessAgentShared';

const roleId = 'b2f0c9a1-6d3e-4f55-8a7b-0c1d2e3f4a5b';
const node = (id: string, name: string, kind: BusinessNode['kind'], roleRef = ''): BusinessNode => ({ id, name, kind, roleRef, roleConfirmed: !!roleRef, capabilityRef: '', mode: 'internal', precondition: '' });
const blueprint = (nodes: BusinessNode[], projections?: Blueprint['projections']): Blueprint => ({ nodes, fields: [], requiredKnowledge: [], extraDependencies: [], permission: '', rules: '', sla: '', ...(projections ? { projections } : {}) });
const role = (id: string, name: string) => ({ id, name, module: 'business-roles', description: '', status: 'enabled', revision: 1, updatedAt: '2026-10-22T00:00:00Z', fields: {}, links: [] }) as unknown as RecordModel;
const xml = `<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="d" targetNamespace="https://example.test/platform"><bpmn:process id="p">`
  + '<bpmn:startEvent id="s"/><bpmn:userTask id="apply" name="提交借用（虚构）"/><bpmn:exclusiveGateway id="g" name="是否通过"/><bpmn:serviceTask id="issue" name="登记发放（虚构）"/><bpmn:endEvent id="e"/>'
  + '<bpmn:sequenceFlow id="f1" sourceRef="s" targetRef="apply"/><bpmn:sequenceFlow id="f2" sourceRef="apply" targetRef="g"/><bpmn:sequenceFlow id="f3" name="通过" sourceRef="g" targetRef="issue"/><bpmn:sequenceFlow id="f4" sourceRef="issue" targetRef="e"/>'
  + '</bpmn:process></bpmn:definitions>';
const nodes = [node('apply', '提交借用（虚构）', 'human', roleId), node('issue', '登记发放（虚构）', 'action')];
const render = (props: Partial<Parameters<typeof BlueprintProjection>[0]> = {}) => BlueprintProjection({ blueprint: blueprint(nodes), roles: [role(roleId, '借用人（虚构）')], capabilities: [], view: 'roles', xml, ...props });

it('draws saved BPMN as role lanes with role names and keeps the node selection identity', () => {
  const element = render();
  expect(element.type).toBe(BusinessBlueprintGraph);
  const html = renderToStaticMarkup(element);
  expect(html).toContain('aria-label="业务处理人泳道"');
  expect([...html.matchAll(/class="blueprint-lane"[^>]*><span>([^<]+)<\/span>/g)].map(match => match[1])).toEqual(['借用人（虚构）', '平台']);
  expect(html).toContain('>通过</small>');
  expect(html).not.toContain(roleId);
  const onSelect = vi.fn();
  const graph = render({ onSelect }).props as Parameters<typeof BusinessBlueprintGraph>[0];
  expect(graph.graph.nodes.filter(box => box.nodeId).map(box => box.nodeId)).toEqual(['apply', 'issue']);
  graph.onSelect?.('issue');
  expect(onSelect).toHaveBeenCalledExactlyOnceWith('issue');
});

it('shows a role that is no longer readable without its identifier', () => {
  const html = renderToStaticMarkup(render({ roles: [] }));
  expect(html).toContain('<span>已绑定角色</span>');
  expect(html).not.toContain(roleId);
});

it('keeps the formal hand-drawn procurement lanes when they were saved with the blueprint', () => {
  const element = render({ blueprint: blueprint(nodes, structuredClone(procurementGraphs)), xml: procurementWorkflowXml() });
  expect((element.props as Parameters<typeof BusinessBlueprintGraph>[0]).graph).toEqual(procurementGraphs.roles);
});

it('projects saved BPMN when the stored role graph has no lanes', () => {
  const stale = { roles: { nodes: [], edges: [] } };
  const graph = (render({ blueprint: blueprint(nodes, stale) }).props as Parameters<typeof BusinessBlueprintGraph>[0]).graph;
  expect(graph.lanes?.map(lane => lane.label)).toEqual(['借用人（虚构）', '平台']);
});

it.each([['missing', undefined], ['unreadable', '<bpmn:definitions/>']])('keeps the original role list when BPMN is %s', (_, value) => {
  const html = renderToStaticMarkup(render({ xml: value }));
  expect(html).toContain('class="formal-flow"');
  expect(html).toContain('<small>借用人（虚构）</small>');
});

it('leaves the capability and data views unchanged', () => {
  for (const view of ['capability', 'data'] as const) {
    const html = renderToStaticMarkup(render({ view }));
    expect(html).toContain('class="formal-projection"');
    expect(html).not.toContain('blueprint-lane');
  }
});
