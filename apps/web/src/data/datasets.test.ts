import { describe, expect, it } from 'vitest';
import {
  analysisLabel, analysisReminder, attributeLabel, datasetChangeText, datasetKeyLabel, datasetValueText, fieldChangeText, fieldValueText, metricText, bindingChoices, latestAnalysis, decodeDataset, droppedDataset, droppedFor, generalIssues, reasonText, decodeJob, decodeProposal, decodeRevision, definitionProblems, jobFailure, mergeProposal, parseEnumValues, proposalKeys,
  relationsOf, statusText, toWire, type DatasetDefinition, type DatasetField, type Proposal,
} from './datasets';

const id = (n: number) => 'a8900000-0000-4000-8000-' + String(n).padStart(12, '0');
const field = (name: string, extra: Partial<DatasetField> = {}): DatasetField => ({ source_name: name, label: name, type: 'text', unit: null, enum_values: [], classification: 'Public', row_permission: false, role: 'none', ...extra });
const definition = (): DatasetDefinition => ({ fetch_mode: 'synced', time_semantics: 'static', primary_key: ['id'], time_field: null, grain: null, fields: [field('id', { type: 'integer' }), field('region'), field('created', { type: 'datetime' })] });

describe('decoders', () => {
  it('decodes a dataset, a revision and a job and rejects malformed ones', () => {
    const dataset = decodeDataset({ id: id(1), tenant_id: id(2), name: '订单', description: '', source_id: id(3), binding_id: id(4), binding_revision: 1, kind: 'postgresql_relation', locator: { schema: 'public', relation: 'orders' }, current_revision: 0 });
    expect(dataset.kind).toBe('postgresql_relation');
    expect(() => decodeDataset({ ...dataset, kind: 'other' })).toThrow();
    const revision = decodeRevision({ dataset_id: id(1), revision: 1, state: 'draft', definition: { fetch_mode: 'live', fields: [{ source_name: 'a', label: 'A', type: 'text' }] }, created_at: 'x', confirmed_at: null });
    expect(revision.definition.fields[0]).toMatchObject({ classification: 'Public', role: 'none', row_permission: false, enum_values: [] });
    expect(revision.definition.fetch_mode).toBe('live');
    expect(() => decodeRevision({ ...revision, state: 'x' })).toThrow();
    expect(decodeJob({ id: id(5), dataset_id: null, kind: 'list_relations', state: 'completed', result: { relations: [{ schema: 's', name: 'n', kind: 'table', comment: '', estimated_rows: 1 }] }, created_at: 'x', finished_at: null })).toMatchObject({ state: 'completed' });
    expect(() => decodeJob({ id: id(5), kind: 'x', state: 'queued' })).toThrow();
    expect(relationsOf(decodeJob({ id: id(5), kind: 'list_relations', state: 'completed', result: { relations: [{ schema: 's', name: 'n', kind: 'table', comment: '', estimated_rows: 1 }] }, created_at: 'x' }))).toHaveLength(1);
  });
  it('decodes a completed analysis into a proposal', () => {
    const job = decodeJob({ id: id(6), dataset_id: id(1), kind: 'analyze', state: 'completed', created_at: 'x', result: { items: { fields: [{ source_name: 'region', label: '区域' }], dataset: { time_semantics: 'event' }, candidate_metrics: [{ name: '订单数', kind: 'count' }] }, invalid: [{ kind: 'field', index: 1, errors: ['unknown_source_name'] }], model: { registry_id: id(7), revision: '3' }, analyzed_fields: ['region'] } });
    const proposal = decodeProposal(job);
    expect(proposal.items.fields).toHaveLength(1);
    expect(proposal.invalid[0].errors).toEqual(['unknown_source_name']);
    expect(proposal.analyzed_fields).toEqual(['region']);
    expect(() => decodeProposal({ ...job, result: null })).toThrow();
  });
});

describe('analysis reminder', () => {
  it('lists the Public fields that send value statistics', () => {
    const text = analysisReminder([{ label: '区域', classification: 'Public' }, { label: '密级', classification: 'Restricted' }, { label: '金额', classification: 'Public' }]);
    expect(text).toBe('以下字段将带取值统计发给模型：区域、金额；其余字段只发送名称、类型和注释。调用模型会产生费用。');
    expect(text).not.toContain('密级');
  });
  it('says nothing is sent when no field is Public', () => {
    expect(analysisReminder([{ label: '密级', classification: 'Restricted' }, { label: '内部', classification: 'Internal' }])).toContain('不会发送任何取值统计');
  });
});

describe('proposal merge', () => {
  const proposal: Proposal = {
    items: { fields: [{ source_name: 'region', label: '销售区域', role: 'dimension', type: 'enum', enum_values: ['north', 'south'] }, { source_name: 'created', classification: 'Internal' }], dataset: { time_semantics: 'event', time_field: 'created', grain: 'day' }, candidate_metrics: [] },
    invalid: [], model: { registry_id: null, revision: null }, analyzed_fields: [],
  };
  it('merges only the accepted items and does not mutate the draft', () => {
    const before = definition();
    const keys = proposalKeys(proposal);
    expect(keys).toEqual(['field:0:region', 'field:1:created', 'dataset:time_semantics', 'dataset:time_field', 'dataset:grain']);
    const merged = mergeProposal(before, proposal, new Set(['field:0:region', 'dataset:time_semantics']));
    expect(merged.fields[1]).toMatchObject({ label: '销售区域', role: 'dimension', type: 'enum', enum_values: ['north', 'south'], classification: 'Public' });
    expect(merged.fields[2].classification).toBe('Public');
    expect(merged.time_semantics).toBe('event');
    expect(merged.time_field).toBeNull();
    expect(before.fields[1].label).toBe('region');
    expect(definitionProblems(merged)).toEqual([]);
  });
  it('merges everything and the result still validates; a retype clears stale enum values', () => {
    const merged = mergeProposal(definition(), proposal, new Set(proposalKeys(proposal)));
    expect(merged.fields[2].classification).toBe('Internal');
    expect(merged).toMatchObject({ time_field: 'created', grain: 'day' });
    expect(definitionProblems(merged)).toEqual([]);
    const retyped = mergeProposal({ ...definition(), fields: [field('id'), field('region', { type: 'enum', enum_values: ['a'] })] }, { ...proposal, items: { ...proposal.items, fields: [{ source_name: 'region', type: 'text' }] } }, new Set(['field:0:region']));
    expect(retyped.fields[1]).toMatchObject({ type: 'text', enum_values: [] });
  });
});

describe('definition checks mirror the server', () => {
  it('flags the same problems', () => {
    expect(definitionProblems(definition())).toEqual([]);
    expect(definitionProblems({ ...definition(), fields: [] })).toContain('至少需要一个字段');
    expect(definitionProblems({ ...definition(), fields: [field('a'), field('a')] })).toContain('字段源名称重复');
    expect(definitionProblems({ ...definition(), primary_key: ['nope'] })).toContain('主键必须是已有字段');
    expect(definitionProblems({ ...definition(), time_field: 'region' })).toContain('时间字段必须是日期或时间类型的字段');
    expect(definitionProblems({ ...definition(), grain: 'day' })).toContain('设置粒度需要先选择时间字段');
    expect(definitionProblems({ ...definition(), fields: [field('id', { label: ' ' })] }).join()).toContain('业务名称');
    expect(definitionProblems({ ...definition(), fields: [field('id', { enum_values: ['a'] })], primary_key: [] }).join()).toContain('枚举');
  });
});

describe('helpers', () => {
  it('formats status, enum text, wire shape, bindings and job failures', () => {
    const dataset = decodeDataset({ id: id(1), tenant_id: id(2), name: 'n', source_id: id(3), binding_id: id(4), binding_revision: 1, kind: 'rest_endpoint', locator: {}, current_revision: 0 });
    expect(statusText(dataset, [])).toBe('尚无修订');
    const draft = decodeRevision({ dataset_id: id(1), revision: 2, state: 'draft', definition: definition(), created_at: 'x', confirmed_at: null });
    expect(statusText(dataset, [{ ...draft, revision: 1, state: 'confirmed' }, draft])).toBe('草稿 修订 2');
    expect(statusText(dataset, [{ ...draft, state: 'confirmed' }])).toBe('已确认 修订 2');
    expect(parseEnumValues('a, b，a\nc')).toEqual(['a', 'b', 'c']);
    expect(toWire({ ...definition(), fields: [field('x', { unit: '' })] }).fields[0].unit).toBeNull();
    const bindings = [{ id: 'a', revision: 1, kind: 'postgresql' }, { id: 'b', revision: 2, kind: 'rest', environment: 'TEST' }, { id: 'c', revision: 1, kind: 'rest', environment: 'PROD' }];
    expect(bindingChoices(bindings, 'postgresql_relation').map(row => row.id)).toEqual(['a']);
    expect(bindingChoices(bindings, 'rest_endpoint').map(row => row.id)).toEqual(['b']);
    expect(jobFailure('interrupted')).toContain('中断');
    expect(jobFailure('weird_code')).toContain('weird_code');
  });
});

describe('dropped attributes', () => {
  const job = decodeJob({ id: id(6), dataset_id: id(1), kind: 'analyze', state: 'completed', created_at: 'x', result: {
    items: { fields: [{ source_name: 'region', label: '销售区域' }], dataset: { time_semantics: 'event' }, candidate_metrics: [] },
    invalid: [
      { kind: 'field', index: 0, source_name: 'region', attribute: 'row_permission', error: 'bad_row_permission', errors: ['bad_row_permission'] },
      { kind: 'field', index: 1, source_name: 'ghost', errors: ['unknown_source_name'] },
      { kind: 'dataset', key: 'grain', attribute: 'grain', error: 'bad_grain' },
    ], model: {}, analyzed_fields: [] } });
  const proposal = decodeProposal(job);
  it('attaches dropped attributes to their item with a readable reason and keeps whole-item issues general', () => {
    expect(droppedFor(proposal, 'region').map(item => [item.attribute, reasonText(item.error!)])).toEqual([['row_permission', '需为 true 或 false']]);
    expect(droppedFor(proposal, 'ghost')).toEqual([]);
    expect(generalIssues(proposal).map(item => item.source_name)).toEqual(['ghost']);
    expect(droppedDataset(proposal).map(item => item.key)).toEqual(['grain']);
    expect(proposal.invalid[2].errors).toEqual(['bad_grain']);
    expect(reasonText('mystery')).toBe('mystery');
  });
  it('merges only the valid attributes that the server kept', () => {
    const merged = mergeProposal(definition(), proposal, new Set(proposalKeys(proposal)));
    expect(merged.fields[1]).toMatchObject({ label: '销售区域', row_permission: false });
    expect(merged.time_semantics).toBe('event');
  });
});

describe('latest analysis on load', () => {
  const dataset = { updated_at: '2026-12-03T10:00:00Z' };
  const done = (extra: Record<string, unknown> = {}) => decodeJob({ id: id(8), dataset_id: id(1), kind: 'analyze', state: 'completed', created_at: '2026-12-03T10:00:00Z', finished_at: '2026-12-03T10:01:00Z', result: { items: { fields: [{ source_name: 'region', label: 'x' }], dataset: {}, candidate_metrics: [] }, invalid: [], model: {}, analyzed_fields: [] }, ...extra });
  it('has nothing for no job and resumes polling for a queued or running one', () => {
    expect(latestAnalysis(undefined, dataset, undefined)).toEqual({ state: 'none', stale: false });
    const running = decodeJob({ id: id(8), dataset_id: id(1), kind: 'analyze', state: 'running', created_at: 'x' });
    expect(latestAnalysis(running, dataset, undefined)).toMatchObject({ state: 'running', stale: false });
  });
  it('shows a completed proposal and marks it stale only when the draft or structure is newer', () => {
    const job = done();
    expect(latestAnalysis(job, dataset, { read_at: '2026-12-03T09:00:00Z' })).toMatchObject({ state: 'proposal', stale: false });
    expect(latestAnalysis(job, { updated_at: '2026-12-03T10:05:00Z' }, undefined).stale).toBe(true);
    expect(latestAnalysis(job, dataset, { read_at: '2026-12-03T10:30:00Z' }).stale).toBe(true);
    expect(latestAnalysis(job, { updated_at: '' }, undefined).stale).toBe(false);
  });
  it('shows the validation reasons of a failed analysis and nothing for other failures', () => {
    const failed = decodeJob({ id: id(8), dataset_id: id(1), kind: 'analyze', state: 'failed', error_code: 'proposal_invalid', created_at: '2026-12-03T10:00:00Z', finished_at: '2026-12-03T10:01:00Z', validation_errors: [{ kind: 'field', index: 0, errors: ['unknown_source_name'] }] });
    const found = latestAnalysis(failed, dataset, undefined);
    expect(found.state).toBe('proposal');
    expect(found.proposal?.invalid[0].errors).toEqual(['unknown_source_name']);
    expect(found.proposal?.items.fields).toEqual([]);
    expect(latestAnalysis(decodeJob({ id: id(8), kind: 'analyze', state: 'failed', error_code: 'interrupted', created_at: 'x' }), dataset, undefined).state).toBe('none');
  });
  it('labels the analysis with its time', () => {
    expect(analysisLabel(done(), () => '2026-12-03 18:01:00')).toBe('最近一次 AI 分析：2026-12-03 18:01');
    expect(decodeDataset({ id: id(1), tenant_id: id(2), name: 'n', source_id: id(3), binding_id: id(4), binding_revision: 1, kind: 'rest_endpoint', locator: {}, current_revision: 0, updated_at: 'u' }).updated_at).toBe('u');
  });
});

describe('Chinese proposal formatting', () => {
  const def = definition();
  def.fields = [field('id', { label: '编号', type: 'integer' }), field('region', { label: '区域' }), field('created', { label: '创建时间', type: 'datetime' })];
  it('formats field attributes with the table labels and never shows null', () => {
    expect(fieldChangeText('role', 'none', true, 'dimension')).toBe('维度或度量：无 → 维度');
    expect(fieldChangeText('classification', 'Public', true, 'Restricted')).toBe('分级：公开 → 受限');
    expect(fieldChangeText('classification', 'Public', true, 'Public')).toBe('分级：公开');
    expect(fieldChangeText('type', 'text', true, 'enum')).toBe('类型：文本 → 枚举');
    expect(fieldChangeText('unit', null, true, '元')).toBe('单位：未设置 → 元');
    expect(fieldChangeText('enum_values', [], true, ['华北', '西南'])).toBe('枚举值：未设置 → 华北、西南');
    expect(fieldChangeText('row_permission', false, true, true)).toBe('行级权限字段：否 → 是');
    expect(fieldChangeText('label', undefined, false, '销售区域')).toBe('业务名称：销售区域');
    for (const attribute of ['unit', 'enum_values', 'label']) expect(fieldValueText(attribute, null)).toBe('未设置');
    expect(attributeLabel('mystery')).toBe('mystery');
  });
  it('formats dataset suggestions with business names', () => {
    expect(datasetChangeText('fetch_mode', 'live', def)).toBe('取数方式：同步 → 实时');
    expect(datasetChangeText('time_semantics', 'event', def)).toBe('时间含义：维度 → 事件');
    expect(datasetChangeText('time_field', 'created', def)).toBe('时间字段：未设置 → 创建时间');
    expect(datasetChangeText('grain', 'hour', def)).toBe('时间粒度：未设置 → 小时');
    expect(datasetChangeText('primary_key', ['id', 'region'], def)).toBe('主键：编号 → 编号、区域');
    expect(datasetChangeText('primary_key', ['ghost'], def)).toBe('主键：编号 → ghost');
    expect(datasetKeyLabel('grain')).toBe('时间粒度');
    expect(datasetValueText('grain', null, def)).toBe('未设置');
  });
  it('formats candidate metrics', () => {
    expect(metricText({ name: '总额', kind: 'sum', field: 'id', description: '订单总额' }, def)).toBe('总额（求和 · 编号） 订单总额');
    expect(metricText({ name: '订单数', kind: 'count' }, def)).toBe('订单数（计数）');
    expect(metricText({ name: 'x', kind: 'count_distinct', field: 'nope' }, def)).toBe('x（去重计数 · nope）');
    expect(['avg', 'max', 'min', 'ratio'].map(kind => metricText({ name: 'm', kind }, def))).toEqual(['m（平均）', 'm（最大）', 'm（最小）', 'm（比率）']);
  });
});
