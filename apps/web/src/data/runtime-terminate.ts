import { businessPublicationError } from './business-test-publication';
import { HttpResponseError } from './contracts';
import { platform } from './service';
import { runtimeClient } from './runtime-client';
import type { RuntimeSummary } from './workflow-runtime-contract';
import { randomId } from './webcrypto';

const sleep = (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms));
export const TERMINATE_FORBIDDEN = '需要终止测试流程权限';
export const isOpenInstance = (row: Pick<RuntimeSummary, 'workflow_state'>) => row.workflow_state !== 'completed' && row.workflow_state !== 'cancelled';

export function terminateError(reason: unknown): string {
  if (reason instanceof HttpResponseError && (reason.status === 403 || reason.status === 401)) return TERMINATE_FORBIDDEN;
  if (reason instanceof Error && !(reason instanceof HttpResponseError) && reason.message) return reason.message;
  return businessPublicationError(reason);
}

/** One administrator termination: submit the command, then wait for its receipt. */
export async function terminateInstance(instance: Pick<RuntimeSummary, 'id' | 'revision'>, reason: string, key = 'terminate-' + randomId(), wait = 1000): Promise<void> {
  const receipt = await platform.http.request('/business-instances/' + instance.id + '/terminate', 'POST', { expected_revision: instance.revision, reason, idempotency_key: key }) as { id: string };
  for (let i = 0; i < 60; i++) {
    const current = await runtimeClient.repository.receipt(receipt.id);
    if (current.state === 'succeeded') return;
    if (current.state === 'failed') throw new Error('终止未成功' + (current.error_code ? '（' + current.error_code + '）' : '') + '。');
    if (current.state === 'outcome_unknown') throw new Error('终止结果未知，请刷新核对，不要重复操作。');
    await sleep(wait);
  }
  throw new Error('等待终止完成超时，请稍后刷新核对。');
}

export interface BatchResult { id: string; ok: boolean; message: string }
/** Sequential, per-row results; failed rows can be retried by calling again with only those rows. */
export async function terminateAll(rows: readonly RuntimeSummary[], reason: string, onRow: (result: BatchResult) => void, wait = 1000): Promise<BatchResult[]> {
  const results: BatchResult[] = [];
  for (const row of rows) {
    let result: BatchResult;
    try { await terminateInstance(row, reason, undefined, wait); result = { id: row.id, ok: true, message: '已终止' }; }
    catch (reasonError) { result = { id: row.id, ok: false, message: terminateError(reasonError) }; }
    results.push(result); onRow(result);
  }
  return results;
}
