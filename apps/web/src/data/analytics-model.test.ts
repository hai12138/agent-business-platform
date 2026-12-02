import { describe, expect, it, vi } from 'vitest';
import { HttpResponseError } from './contracts';
import {
  ACCURACY_THRESHOLD, adoptProposal, canPublish, conflictMessage, coverageText, decodeContent, describeExpected, emptyContent, freezeModel, loadEvaluation,
  loadModel, loadProposal, loadVersions, proposalFailure, publishVersion, startProposal, removeAt, runSummary, saveModel, setAttribute, startEvaluation, type EvaluationRun, type ModelVersion,
} from './analytics-model';

const id = 'a9000000-0000-4000-8000-000000000001';
const run = (extra: Partial<EvaluationRun> = {}): EvaluationRun => ({ id, version_id: id, state: 'completed', selection_accuracy: 0.92, numeric_ok: true, permission_ok: true, coverage_ok: true, passed: true, error_code: null, model_registry_version: '4', created_at: '2026-12-02T09:00:00Z', threshold: 0.9, ...extra });
const version = (extra: Partial<ModelVersion> = {}): ModelVersion => ({ id, number: 1, content_hash: 'h', created_at: '2026-12-02T09:00:00', published: false, latest_run: run(), evidence_valid: true, coverage_issues: [], content: emptyContent(), ...extra });

describe('analytics model editing helpers', () => {
  it('sets, replaces and clears field attributes', () => {
    const one = setAttribute(emptyContent(), 'f1', 'measure', '元');
    expect(one.attributes).toEqual([{ field_id: 'f1', role: 'measure', unit: '元' }]);
    const two = setAttribute(one, 'f1', 'forbidden');
    expect(two.attributes).toEqual([{ field_id: 'f1', role: 'forbidden', unit: '元' }]);
    expect(setAttribute(two, 'f1', '').attributes).toEqual([]);
  });

  it('adopts one proposal item at a time and removes rows by position', () => {
    const base = emptyContent();
    const withMetric = adoptProposal(base, 'metrics', { id: 'a', name: 'A', type: 'count', filters: [], time_basis: 'started' });
    const withSynonym = adoptProposal(withMetric, 'synonyms', { term: '量', target_kind: 'metric', target: 'a' });
    expect(withSynonym.metrics).toHaveLength(1);
    expect(withSynonym.synonyms[0].term).toBe('量');
    expect(base.metrics).toHaveLength(0);
    expect(adoptProposal(withSynonym, 'attributes', { field_id: 'f', role: 'dimension' }).attributes).toHaveLength(1);
    expect(removeAt(withSynonym, 'synonyms', 0).synonyms).toEqual([]);
  });

  it('describes examples and coverage problems in Chinese', () => {
    expect(describeExpected({ id: 'n', question: '天气', negative: true })).toBe('无法回答（反例）');
    expect(describeExpected({ id: 'p', question: '各月', negative: false, expected: { metrics: ['instance_count'], group_by: ['time'], time_basis: 'started', time_range: { relative: 'this_year' }, filters: [] } })).toBe('instance_count · 按 time · 今年');
    expect(coverageText('examples_fewer_than_10')).toBe('示例问答不足 10 条');
    expect(coverageText('metric_without_example:rate')).toBe('业务指标“rate”还没有示例问答');
  });
});

describe('publish gate and evidence text', () => {
  it('publishes only a not yet published version with valid evidence and coverage', () => {
    expect(canPublish(version())).toBe(true);
    expect(canPublish(version({ evidence_valid: false }))).toBe(false);
    expect(canPublish(version({ published: true }))).toBe(false);
    expect(canPublish(version({ coverage_issues: ['no_negative_example'] }))).toBe(false);
    expect(canPublish(version({ latest_run: null, evidence_valid: false }))).toBe(false);
  });

  it('states thresholds and outcomes', () => {
    expect(ACCURACY_THRESHOLD).toBe(0.9);
    expect(runSummary(run())).toBe('通过 · 选择正确率 92%（门槛 90%）· 数值一致 · 权限用例通过 · 覆盖达标');
    expect(runSummary(run({ passed: false, selection_accuracy: 0.5, numeric_ok: false, permission_ok: false, coverage_ok: false }))).toBe('未通过 · 选择正确率 50%（门槛 90%）· 数值不一致 · 权限用例未通过 · 覆盖不足');
    expect(runSummary(run({ state: 'running', passed: null }))).toBe('测试进行中…');
    expect(runSummary(run({ state: 'failed', passed: null, error_code: 'RuntimeError' }))).toBe('测试未能完成（RuntimeError）');
  });

  it('maps conflicts and validation failures to plain messages', () => {
    expect(conflictMessage(new HttpResponseError(409, 'conflict', 'x'))).toContain('已被他人修改');
    expect(conflictMessage(new HttpResponseError(422, 'validation', 'x'))).toContain('校验未通过');
    expect(conflictMessage(new HttpResponseError(503, 'network', 'x'))).toContain('默认模型暂不可用');
    expect(conflictMessage(new Error('boom'))).toBe('boom');
  });
});

describe('analytics model client', () => {
  it('uses the business analytics-model routes with the expected revision', async () => {
    const request = vi.fn()
      .mockResolvedValueOnce({ revision: 3, content: { metrics: [{ id: 'm' }] }, published_version_id: id, coverage_issues: ['no_negative_example'] })
      .mockResolvedValueOnce({ revision: 4, content: {} })
      .mockResolvedValueOnce({ id, state: 'queued', error_code: null })
      .mockResolvedValueOnce({ id, state: 'completed', error_code: null, items: { metrics: [] }, note: '不含任何流程数据' })
      .mockResolvedValueOnce({ id })
      .mockResolvedValueOnce([{ id, number: 2, content_hash: 'h', created_at: 'c', published: true, latest_run: null, evidence_valid: false, coverage_issues: [], content: {} }])
      .mockResolvedValueOnce(run({ state: 'queued', passed: null }))
      .mockResolvedValueOnce({ ...run(), cases: [] })
      .mockResolvedValueOnce({});
    const port = { request };
    const model = await loadModel(id, port);
    expect(model.revision).toBe(3);
    expect(model.published_version_id).toBe(id);
    expect(model.content.metrics).toHaveLength(1);
    expect(model.content.attributes).toEqual([]);
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model');
    expect(await saveModel(id, 3, emptyContent(), port)).toBe(4);
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model', 'PUT', { expected_revision: 3, content: emptyContent() });
    expect((await startProposal(id, port)).state).toBe('queued');
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model/proposals', 'POST', {});
    const done = await loadProposal(id, id, port);
    expect(done.proposal?.note).toContain('不含任何流程数据');
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model/proposals/' + id);
    await freezeModel(id, 4, port);
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model/versions', 'POST', { expected_revision: 4 });
    expect((await loadVersions(id, port))[0].published).toBe(true);
    expect((await startEvaluation(id, id, port)).state).toBe('queued');
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model/versions/' + id + '/evaluations', 'POST', {});
    expect((await loadEvaluation(id, id, port)).cases).toEqual([]);
    await publishVersion(id, id, port);
    expect(request).toHaveBeenLastCalledWith('/businesses/' + id + '/analytics-model/versions/' + id + '/publish', 'POST', {});
  });

  it('shows failed and interrupted drafts in plain words', async () => {
    expect(proposalFailure('interrupted')).toBe('AI 起草被中断，请重试');
    expect(proposalFailure('provider_timeout')).toBe('AI 起草失败（provider_timeout），请稍后重试');
    const failed = await loadProposal(id, id, { request: vi.fn().mockResolvedValue({ id, state: 'failed', error_code: 'interrupted' }) });
    expect(failed.state).toBe('failed');
    expect(failed.proposal).toBeUndefined();
    const mixed = await loadProposal(id, id, { request: vi.fn().mockResolvedValue({ id, state: 'completed', error_code: null, items: { metrics: [] }, note: 'n', invalid: [{ kind: 'examples', index: 1, errors: ['expected.group_by: unknown_dimension'], item: { id: 'x' } }, 'junk'] }) });
    expect(mixed.proposal?.invalid).toEqual([{ kind: 'examples', index: 1, errors: ['expected.group_by: unknown_dimension'], item: { id: 'x' } }]);
    const clean = await loadProposal(id, id, { request: vi.fn().mockResolvedValue({ id, state: 'completed', items: {}, note: '' }) });
    expect(clean.proposal?.invalid).toEqual([]);
    await expect(loadProposal(id, id, { request: vi.fn().mockResolvedValue({ id, state: 'completed' }) })).rejects.toThrow('分析模型响应');
  });

  it('refuses malformed responses', async () => {
    await expect(loadModel(id, { request: vi.fn().mockResolvedValue({}) })).rejects.toThrow('分析模型响应');
    await expect(loadVersions(id, { request: vi.fn().mockResolvedValue([{}]) })).rejects.toThrow('分析模型响应');
    expect(decodeContent({ default_time_basis: 'completed' }).default_time_basis).toBe('completed');
  });
});
