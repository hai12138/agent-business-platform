import { describe, expect, it } from 'vitest';
import { withBpmnDiagram } from './bpmn-layout';
import { appendReminderXml, projectBpmnXml, workflowXml } from './business';
import type { Blueprint } from './business-workspace';

const semanticOnly = `<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" id="defs" targetNamespace="https://example.test/platform">
  <bpmn:process id="device_borrow_approval" isExecutable="true">
    <bpmn:startEvent id="start_event" name="发起申请"/>
    <bpmn:userTask id="submit_application" name="提交借用申请"/>
    <bpmn:userTask id="approve_request" name="审批借用"/>
    <bpmn:exclusiveGateway id="gateway_approval" name="是否通过"/>
    <bpmn:userTask id="register_dispatch" name="登记发放"/>
    <bpmn:endEvent id="end_issued" name="已发放"/>
    <bpmn:endEvent id="end_rejected" name="已驳回"/>
    <bpmn:sequenceFlow id="flow_start_submit" sourceRef="start_event" targetRef="submit_application"/>
    <bpmn:sequenceFlow id="flow_submit_approve" sourceRef="submit_application" targetRef="approve_request"/>
    <bpmn:sequenceFlow id="flow_approve_gateway" sourceRef="approve_request" targetRef="gateway_approval"/>
    <bpmn:sequenceFlow id="flow_gateway_approved" name="通过" sourceRef="gateway_approval" targetRef="register_dispatch"/>
    <bpmn:sequenceFlow id="flow_gateway_rejected" name="驳回" sourceRef="gateway_approval" targetRef="end_rejected"/>
    <bpmn:sequenceFlow id="flow_dispatch_end" sourceRef="register_dispatch" targetRef="end_issued"/>
  </bpmn:process>
</bpmn:definitions>`;

const process = (xml: string) => xml.match(/<bpmn:process\b[\s\S]*<\/bpmn:process>/)?.[0];
const bounds = (xml: string, id: string) => {
  const shape = xml.match(new RegExp(`<bpmndi:BPMNShape[^>]*bpmnElement="${id}"[^>]*><dc:Bounds x="([-\\d.]+)" y="([-\\d.]+)" width="([\\d.]+)" height="([\\d.]+)"`));
  expect(shape, id).toBeTruthy();
  const [x, y, w, h] = shape!.slice(1).map(Number);
  return { x, y, w, h };
};
const waypoints = (xml: string, id: string) => [...(xml.match(new RegExp(`<bpmndi:BPMNEdge[^>]*bpmnElement="${id}"[^>]*>([\\s\\S]*?)</bpmndi:BPMNEdge>`))?.[1] ?? '').matchAll(/x="([-\d.]+)" y="([-\d.]+)"/g)].map(match => [Number(match[1]), Number(match[2])]);
const blueprint = { nodes: [] } as unknown as Blueprint;

describe('withBpmnDiagram', () => {
  it('adds a complete plane for semantic-only Analyst output without touching the process', () => {
    const result = withBpmnDiagram(semanticOnly);
    expect(process(result)).toBe(process(semanticOnly));
    for (const prefix of ['bpmndi', 'dc', 'di']) expect(result).toMatch(new RegExp(`<bpmn:definitions[^>]*xmlns:${prefix}="`));
    expect(result).toContain('<bpmndi:BPMNPlane id="device_borrow_approval_plane" bpmnElement="device_borrow_approval">');
    expect(result.match(/<bpmndi:BPMNShape\b/g)).toHaveLength(7);
    expect(result.match(/<bpmndi:BPMNEdge\b/g)).toHaveLength(6);
    expect(result.trimEnd().endsWith('</bpmndi:BPMNDiagram></bpmn:definitions>')).toBe(true);
    expect(withBpmnDiagram(result)).toBe(result);
  });

  it('keeps the main path on one line and moves the second branch to its own row', () => {
    const result = withBpmnDiagram(semanticOnly);
    const main = ['start_event', 'submit_application', 'approve_request', 'gateway_approval', 'register_dispatch', 'end_issued'].map(id => bounds(result, id));
    const centers = main.map(box => box.y + box.h / 2);
    expect(new Set(centers).size).toBe(1);
    for (let i = 1; i < main.length; i++) expect(main[i].x).toBeGreaterThan(main[i - 1].x + main[i - 1].w);
    const rejected = bounds(result, 'end_rejected'), gateway = bounds(result, 'gateway_approval');
    expect(rejected.y).toBeGreaterThan(gateway.y + gateway.h);
    expect(waypoints(result, 'flow_gateway_rejected')).toEqual([[gateway.x + gateway.w, centers[0]], [expect.any(Number), centers[0]], [expect.any(Number), rejected.y + rejected.h / 2], [rejected.x, rejected.y + rejected.h / 2]]);
  });

  it('routes a return loop under the diagram instead of stretching the layout', () => {
    const loop = semanticOnly.replace('</bpmn:process>', '<bpmn:sequenceFlow id="flow_back" sourceRef="register_dispatch" targetRef="submit_application"/></bpmn:process>');
    const result = withBpmnDiagram(loop);
    expect(bounds(result, 'submit_application').x).toBe(bounds(withBpmnDiagram(semanticOnly), 'submit_application').x);
    const points = waypoints(result, 'flow_back');
    expect(points).toHaveLength(4);
    expect(points.flat().every(Number.isFinite)).toBe(true);
    expect(points[1][1]).toBeGreaterThan(Math.max(...['end_rejected', 'register_dispatch'].map(id => { const box = bounds(result, id); return box.y + box.h; })));
  });

  it('places boundary events on their host border', () => {
    const timer = semanticOnly.replace('</bpmn:process>', '<bpmn:boundaryEvent id="remind" attachedToRef="approve_request" cancelActivity="false"/><bpmn:serviceTask id="notify" name="提醒审批人"/><bpmn:sequenceFlow id="flow_remind" sourceRef="remind" targetRef="notify"/></bpmn:process>');
    const result = withBpmnDiagram(timer);
    const host = bounds(result, 'approve_request'), boundary = bounds(result, 'remind');
    expect(boundary.y + boundary.h / 2).toBe(host.y + host.h);
    expect(boundary.x).toBeGreaterThanOrEqual(host.x);
    expect(boundary.x + boundary.w).toBeLessThanOrEqual(host.x + host.w);
    expect(waypoints(result, 'flow_remind').length).toBeGreaterThan(1);
  });

  it('returns complete or unsupported documents unchanged', () => {
    const complete = workflowXml(['申请', '审批']);
    expect(withBpmnDiagram(complete)).toBe(complete);
    const collaboration = semanticOnly.replace('<bpmn:process', '<bpmn:collaboration id="c"/><bpmn:process');
    expect(withBpmnDiagram(collaboration)).toBe(collaboration);
    expect(withBpmnDiagram('not xml')).toBe('not xml');
  });

  it('replaces a partial diagram rather than mixing stale geometry', () => {
    const partial = semanticOnly.replace('</bpmn:definitions>', '<bpmndi:BPMNDiagram id="old"><bpmndi:BPMNPlane id="old_plane" bpmnElement="device_borrow_approval"><bpmndi:BPMNShape id="old_shape" bpmnElement="start_event"><dc:Bounds x="0" y="0" width="36" height="36"/></bpmndi:BPMNShape></bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>').replace('xmlns:xsi', 'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:xsi');
    const result = withBpmnDiagram(partial);
    expect(result).not.toContain('old_shape');
    expect(result.match(/<bpmndi:BPMNDiagram\b/g)).toHaveLength(1);
    expect(result.match(/xmlns:bpmndi=/g)).toHaveLength(1);
    expect(result.match(/<bpmndi:BPMNShape\b/g)).toHaveLength(7);
  });
});

describe('BPMN projections over semantic-only XML', () => {
  it('projects every node and flow for the Designer graph', () => {
    const graph = projectBpmnXml(semanticOnly, blueprint);
    expect(graph.nodes.map(node => node.id)).toEqual(['start_event', 'submit_application', 'approve_request', 'gateway_approval', 'register_dispatch', 'end_issued', 'end_rejected']);
    expect(graph.edges).toHaveLength(6);
    expect(graph.edges.find(edge => edge.id === 'flow_gateway_rejected')?.label).toBe('驳回');
  });

  it('can append a reminder once geometry has been derived', () => {
    const result = appendReminderXml(semanticOnly, 'approve_request', 'remind_approver', '提醒审批人', 24);
    expect(result).toContain('attachedToRef="approve_request"');
    expect(result).toContain('bpmnElement="remind_approver-timer"');
  });
});
