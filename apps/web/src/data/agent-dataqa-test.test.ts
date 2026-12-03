import { describe, expect, it } from 'vitest';
import { caseOutcomeLabel, decodeEvidence, deployWithDataQa, evidenceSummary, evidenceUsable, loadAvailabilityRevision, loadDataQaTests, runDataQaTest } from './agent-dataqa-test';

const id = 'a8900000-0000-4000-8000-000000000001', version = 'a8900000-0000-4000-8000-000000000002', model = 'a8900000-0000-4000-8000-000000000003';
const row = (extra: Record<string, unknown> = {}) => ({ id, state: 'passed', channel: 'web', created_at: 't', configuration_revision: 1, agent_version_id: version, integrity_hash: 'h', cases: [{ model_id: model, model_name: '设备问数', published_version_id: version, question: '各类别设备数', outcome: 'passed', rows: 3, detail: '' }], ...extra });

describe('问数 agent test evidence', () => {
  it('decodes evidence and words cases in Chinese', () => {
    const evidence = decodeEvidence(row({ cases: [...row().cases, { model_id: model, model_name: '设备问数', question: '空', outcome: 'passed', rows: 0, detail: '行级规则排除了测试人的全部行（按规则预期）' }, { model_id: model, model_name: '设备问数', question: '坏', outcome: 'failed', rows: 0, detail: '查询没有返回数据' }] }));
    expect(evidence.cases.map(caseOutcomeLabel)).toEqual(['通过（3 行）', '通过（行级规则排除了全部行）', '未通过：查询没有返回数据']);
    expect(evidenceSummary(evidence)).toBe('通过 · 2/3 个用例');
    expect(() => decodeEvidence({ state: 'weird' })).toThrow();
    expect(() => decodeEvidence(row({ id: 'preview' }))).toThrow();
  });
  it('accepts evidence for deployment only when it passed this revision, version and every model', () => {
    const evidence = decodeEvidence(row());
    expect(evidenceUsable(evidence, 1, version, [model])).toBe(true);
    expect(evidenceUsable(evidence, 2, version, [model])).toBe(false);
    expect(evidenceUsable(evidence, 1, id, [model])).toBe(false);
    expect(evidenceUsable(evidence, 1, version, [model, id])).toBe(false);
    expect(evidenceUsable(evidence, 1, version, [])).toBe(false);
    expect(evidenceUsable({ ...evidence, state: 'failed' }, 1, version, [model])).toBe(false);
    expect(evidenceUsable(undefined, 1, version, [model])).toBe(false);
  });
  it('talks to the configuration routes', async () => {
    const calls: [string, string | undefined, unknown][] = [];
    const port = { request: async (path: string, method?: string, body?: unknown) => { calls.push([path, method, body]); return path.endsWith('availability') ? { revision: 4 } : path.includes('dataqa-tests') ? (method === 'POST' ? row() : [row()]) : {}; } };
    expect((await runDataQaTest(id, 1, 'web', port)).state).toBe('passed');
    expect(await loadDataQaTests(id, port)).toHaveLength(1);
    expect(await loadAvailabilityRevision(id, port)).toBe(4);
    await deployWithDataQa(id, 1, 4, version, undefined, port);
    await deployWithDataQa(id, 1, 4, version, model, port);
    expect(calls[0]).toEqual(['/agent-runtime-configurations/' + id + '/dataqa-tests', 'POST', { expected_configuration_revision: 1, channel: 'web' }]);
    expect(calls[3][2]).toEqual({ expected_configuration_revision: 1, expected_availability_revision: 4, dataqa_evidence_id: version });
    expect(calls[4][2]).toEqual({ expected_configuration_revision: 1, expected_availability_revision: 4, dataqa_evidence_id: version, result_id: model });
    expect(await loadAvailabilityRevision(id, { request: async () => null })).toBe(0);
  });
});
