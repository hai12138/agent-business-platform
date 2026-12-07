import { describe, expect, it } from 'vitest';
import { addProcess, decodeContent, emptyContent, modelAliases, processDefinition, removeDataset, type QaProcessSource } from './data-qa';

const source: QaProcessSource = {
  business_id: 'b1', name: '设备报修', version_ids: ['v1'],
  fields: [
    { field_id: 'f1', column: 'f_device_no', label: '设备编号', type: 'text', classification: 'Internal' },
    { field_id: 'f2', column: 'f_cost', label: '费用', type: 'decimal', classification: 'Sensitive' },
  ],
};

describe('问数 process data', () => {
  it('adds a process source with the chosen fields and a free alias', () => {
    const base = { ...emptyContent(), datasets: [{ alias: 'p', dataset_id: 'd1', revision: 1 }] };
    const next = addProcess(base, source, 'instance', ['f1']);
    expect(next.processes).toHaveLength(1);
    const [process] = next.processes!;
    expect(process.alias).toBe('p_2');
    expect(process.fields.map(f => f.column)).toEqual(['f_device_no']);
    expect(process.fingerprint).toHaveLength(64);
    expect(modelAliases(next)).toEqual(['p', 'p_2']);
  });

  it('describes a process alias as a virtual definition keyed by the instance or task id', () => {
    const instance = processDefinition(addProcess(emptyContent(), source, 'instance', ['f1', 'f2']).processes![0]);
    expect(instance.primary_key).toEqual(['instance_id']);
    expect(instance.fields.find(f => f.source_name === 'status_label')?.label).toBe('业务状态');
    expect(instance.fields.find(f => f.source_name === 'f_cost')).toMatchObject({ label: '费用', type: 'decimal', role: 'measure', classification: 'Sensitive' });
    const nodeProcess = addProcess(emptyContent(), source, 'node', ['f1']).processes![0];
    expect(nodeProcess.fields).toEqual([]);
    const node = processDefinition(nodeProcess);
    expect(node.primary_key).toEqual(['task_id']);
    expect(node.fields.some(f => f.source_name === 'handler_id')).toBe(true);
  });

  it('decodes processes only when present and removes them with their references', () => {
    expect(decodeContent({ datasets: [] }).processes).toBeUndefined();
    const content = addProcess(emptyContent(), source, 'instance', ['f1']);
    const decoded = decodeContent(JSON.parse(JSON.stringify(content)));
    expect(decoded.processes?.[0].business_id).toBe('b1');
    const alias = decoded.processes![0].alias;
    const withMetric = { ...decoded, metrics: [{ name: 'n', label: '件数', kind: 'count' as const, dataset: alias, field: null, numerator: null, denominator: null, time_field: null, filters: [], description: '' }] };
    const removed = removeDataset(withMetric, alias);
    expect(removed.processes).toEqual([]);
    expect(removed.metrics).toEqual([]);
  });
});
