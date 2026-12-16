import { describe, expect, it } from 'vitest';
import { generationTotal } from './routing-case-generation';
import { CATEGORY_TEXT, DATA_QA_PREFIX, dataQaLabel, decodeAutoCases, decodeRun, hasPositive, loadAutoCases, mergeAutoCases, selectedTargetText, sourceLabel, targetPatch, targetValue, type EvaluationCase } from './routing-evaluation';

const id = 'a8900000-0000-4000-8000-000000000001', model = 'a8900000-0000-4000-8000-000000000002', other = 'a8900000-0000-4000-8000-000000000003';

describe('问数 targets of routing cases', () => {
  it('maps a case target to a select value and back', () => {
    expect(targetValue({ expectedPublicationId: id })).toBe(id);
    expect(targetValue({ expectedPublicationId: null })).toBe('');
    expect(targetValue({ expectedPublicationId: null, expectedDataQaModelId: model })).toBe(DATA_QA_PREFIX + model);
    expect(targetPatch(DATA_QA_PREFIX + model)).toEqual({ expectedPublicationId: null, expectedDataQaModelId: model });
    expect(targetPatch(id)).toEqual({ expectedPublicationId: id, expectedDataQaModelId: undefined });
    expect(targetPatch('')).toEqual({ expectedPublicationId: null, expectedDataQaModelId: undefined });
    expect(dataQaLabel('订单问数')).toBe('问数：订单问数');
  });
  it('counts a 问数 model as a positive target', () => {
    expect(hasPositive([{ utterance: 'a', expectedPublicationId: null }])).toBe(false);
    expect(hasPositive([{ utterance: 'a', expectedPublicationId: null, expectedDataQaModelId: model }])).toBe(true);
    expect(hasPositive([{ utterance: 'a', expectedPublicationId: id }])).toBe(true);
    expect(generationTotal(1 + 2, 3, 4)).toBe(13); // business capabilities and 问数 models share the 50 case cap
  });
  it('decodes the new case fields and keeps old cases unchanged', () => {
    const run = decodeRun({ id, configuration_id: id, channel: 'web', created_at: 't', cases: [
      { utterance: '各区域合计', expected_publication_id: null, expected_data_qa_model_id: model, source: 'published_example' },
      { utterance: '查进度', expected_publication_id: id },
    ] });
    expect(run.cases[0]).toEqual({ utterance: '各区域合计', expectedPublicationId: null, expectedDataQaModelId: model, source: 'published_example' });
    expect(run.cases[1]).toEqual({ utterance: '查进度', expectedPublicationId: id });
    expect(sourceLabel(run.cases[0])).toBe('来自已发布示例');
    expect(sourceLabel(run.cases[1])).toBe('');
    expect(CATEGORY_TEXT.data_qa_mismatch.reason).toBe('没有选中预期的问数能力');
  });
  it('merges the automatic positives without duplicates and within the cap', () => {
    const auto = [{ modelId: model, modelName: '订单问数', question: '各区域合计' }, { modelId: model, modelName: '订单问数', question: '查进度' }, { modelId: other, modelName: '设备问数', question: ' 各区域合计 ' }];
    const merged = mergeAutoCases([{ utterance: '查进度', expectedPublicationId: id }], auto);
    expect(merged.added).toBe(1);
    expect(merged.skipped).toBe(2);
    expect(merged.cases[1]).toEqual({ utterance: '各区域合计', expectedPublicationId: null, expectedDataQaModelId: model, source: 'published_example' });
    const full: EvaluationCase[] = Array.from({ length: 1000 }, (_, index) => ({ utterance: 'q' + index, expectedPublicationId: id }));
    expect(mergeAutoCases(full, auto)).toMatchObject({ added: 0, skipped: 3 });
  });
  it('reads the automatic positives from the route and refuses malformed bodies', async () => {
    const paths: string[] = [];
    const found = await loadAutoCases(id, { request: async path => { paths.push(path); return [{ model_id: model, model_name: '订单问数', question: '各区域合计' }]; } });
    expect(found).toEqual([{ modelId: model, modelName: '订单问数', question: '各区域合计' }]);
    expect(paths).toEqual(['/agent-runtime-configurations/' + id + '/routing-auto-cases']);
    expect(() => decodeAutoCases({})).toThrow();
    expect(() => decodeAutoCases([{ model_id: model, model_name: 'x', question: ' ' }])).toThrow();
  });
  it('words the selected targets in Chinese', () => {
    const names = new Map([[id, '查询进度']]), dataQa = new Map([[model, '订单问数']]);
    expect(selectedTargetText({ selectedPublicationIds: [id], selectedDataQaModelIds: [model] }, names, dataQa)).toBe('查询进度、问数：订单问数');
    expect(selectedTargetText({ selectedPublicationIds: [], selectedDataQaModelIds: [other] }, names, dataQa)).toBe('问数：未知问数模型');
    expect(selectedTargetText({ selectedPublicationIds: [other] }, names, dataQa)).toBe('未知能力');
  });
});

describe('per-target summary of a run', () => {
  it('keeps the 问数 flag so the page can name the model', async () => {
    const { decodeSummary } = await import('./routing-evaluation');
    const run = decodeRun({ id, configuration_id: id, channel: 'web', created_at: 't', cases: [{ utterance: '各区域合计', expected_publication_id: null, expected_data_qa_model_id: model }] });
    const summary = decodeSummary({ total: 1, passed: 0, failed: 0, error: 1, pending: 0, by_capability: [{ publication_id: model, total: 5, passed: 0, data_qa: true }, { publication_id: id, total: 1, passed: 1 }], negatives: { total: 0, passed: 0 } }, run);
    expect(summary.byCapability).toEqual([{ publicationId: model, total: 5, passed: 0, dataQa: true }, { publicationId: id, total: 1, passed: 1 }]);
  });
});
