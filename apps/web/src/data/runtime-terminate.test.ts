import { afterEach, describe, expect, it, vi } from 'vitest';
import { businessPublicationError } from './business-test-publication';
import { HttpResponseError } from './contracts';
import { runtimeClient } from './runtime-client';
import { TERMINATE_FORBIDDEN, isOpenInstance, terminateAll, terminateError, terminateInstance } from './runtime-terminate';
import { platform } from './service';
import { generateTestData, testFileName, testFilePurpose } from './publish-all';
import type { BusinessVersion } from './business-modeling-contract';
import type { RuntimeSummary } from './workflow-runtime-contract';

const row = (id: string, state: RuntimeSummary['workflow_state'] = 'running') => ({ id, revision: 3, workflow_state: state }) as RuntimeSummary;
afterEach(() => vi.restoreAllMocks());

describe('terminate test instances', () => {
  it('submits revision, reason and key, then waits for the command receipt', async () => {
    const request = vi.spyOn(platform.http, 'request').mockResolvedValue({ id: 'c1' } as never);
    const receipt = vi.spyOn(runtimeClient.repository, 'receipt').mockResolvedValueOnce({ state: 'dispatching' } as never).mockResolvedValue({ state: 'succeeded' } as never);
    await terminateInstance(row('i1'), '卡住', 'key-1', 0);
    expect(request).toHaveBeenCalledWith('/business-instances/i1/terminate', 'POST', { expected_revision: 3, reason: '卡住', idempotency_key: 'key-1' });
    expect(receipt).toHaveBeenCalledTimes(2);
  });

  it('reports a failed or unknown command instead of success', async () => {
    vi.spyOn(platform.http, 'request').mockResolvedValue({ id: 'c1' } as never);
    const receipt = vi.spyOn(runtimeClient.repository, 'receipt').mockResolvedValue({ state: 'failed', error_code: 'engine_unavailable' } as never);
    await expect(terminateInstance(row('i1'), 'x', 'k', 0)).rejects.toThrow(/终止未成功/);
    receipt.mockResolvedValue({ state: 'outcome_unknown' } as never);
    await expect(terminateInstance(row('i1'), 'x', 'k', 0)).rejects.toThrow(/结果未知/);
  });

  it('runs a batch sequentially with per-row results and maps 403 and known codes', async () => {
    const request = vi.spyOn(platform.http, 'request')
      .mockResolvedValueOnce({ id: 'c1' } as never)
      .mockRejectedValueOnce(new HttpResponseError(403, 'permission', 'x'))
      .mockRejectedValueOnce(new HttpResponseError(409, 'conflict', 'x', 'instance_already_ended'));
    vi.spyOn(runtimeClient.repository, 'receipt').mockResolvedValue({ state: 'succeeded' } as never);
    const seen: string[] = [];
    const results = await terminateAll([row('a'), row('b'), row('c')], '原因', result => seen.push(result.id), 0);
    expect(request.mock.calls.map(call => call[0])).toEqual(['/business-instances/a/terminate', '/business-instances/b/terminate', '/business-instances/c/terminate']);
    expect(seen).toEqual(['a', 'b', 'c']);
    expect(results.map(result => [result.ok, result.message])).toEqual([[true, '已终止'], [false, TERMINATE_FORBIDDEN], [false, '该测试流程已经结束']]);
  });

  it('only offers non-ended instances', () => {
    expect(['running', 'starting', 'intervention_required'].every(state => isOpenInstance(row('x', state as never)))).toBe(true);
    expect(isOpenInstance(row('x', 'completed'))).toBe(false);
    expect(isOpenInstance(row('x', 'cancelled'))).toBe(false);
    expect(terminateError(new HttpResponseError(401, 'permission', 'x'))).toBe(TERMINATE_FORBIDDEN);
  });
});

describe('runtime reason mapping and test files', () => {
  it.each([
    ['required_business_field', '必填字段未填写'],
    ['file_field_requires_instance', '附件字段需要在流程待办中上传，发起时不能填写'],
    ['attachment_not_on_instance', '所选附件不属于此流程或已移除'],
    ['attachment_referenced_by_field', '该附件已被字段引用，不能移除'],
  ])('maps %s', (code, text) => {
    expect(businessPublicationError(new HttpResponseError(422, 'validation', 'x', code as never))).toBe(text);
  });

  it('keeps the generic sentence for unknown 422 details', () => {
    expect(businessPublicationError(new HttpResponseError(422, 'validation', 'x'))).toContain('提交字段不符合既有契约');
  });

  it('plans an automatic test file for file fields instead of skipping them', () => {
    const version = { blueprint: { ui_fields: [{ field_id: 'f', label: '简历附件', visible: true }], fields: [{ id: 'f', name: '简历附件', field_type: 'file', validation: {} }] } } as unknown as BusinessVersion;
    const [datum] = generateTestData(version, ['f']);
    expect(datum.value).toBeUndefined();
    expect(datum.skipped).toBe('将自动上传测试文件 测试-简历附件.txt');
    expect(testFileName('简历附件')).toBe('测试-简历附件.txt');
    expect(testFilePurpose('简历附件')).toBe('测试-简历附件');
  });
});
