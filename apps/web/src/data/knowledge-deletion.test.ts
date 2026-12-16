import { expect, it, vi } from 'vitest';
import { deleteDocument, loadDocumentDeletions, retryDocumentDeletion, unfinishedDeletions } from './knowledge-deletion';
import { platform } from './service';

const asset = 'a1100000-0000-4000-8000-000000000001';
const file = 'a1100000-0000-4000-8000-000000000002';
const row = (engine_state: string, engine_code: string | null = null, attempts = 1) => ({ asset_id: asset, file_id: file, label: '合同.pdf', engine_state, engine_code, attempts });

it('deletes and retries through one POST each and reads the states', async () => {
  const request = vi.spyOn(platform.http, 'request');
  request.mockResolvedValueOnce(row('failed', 'knowledge_engine_delete_failed'));
  expect(await deleteDocument(asset, file)).toMatchObject({ engine_state: 'failed', engine_code: 'knowledge_engine_delete_failed' });
  expect(request).toHaveBeenLastCalledWith('/knowledge-assets/' + asset + '/documents/' + file + '/deletion', 'POST', {});
  request.mockResolvedValueOnce(row('deleted', null, 2));
  expect((await retryDocumentDeletion(asset, file)).engine_state).toBe('deleted');
  expect(request).toHaveBeenLastCalledWith('/knowledge-assets/' + asset + '/documents/' + file + '/deletion/retry', 'POST', {});
  request.mockResolvedValueOnce([row('deleted'), row('failed')]);
  const rows = await loadDocumentDeletions(asset);
  expect(unfinishedDeletions(rows).map(item => item.engine_state)).toEqual(['failed']);
  request.mockResolvedValueOnce([{ file_id: file, label: 'x', engine_state: 'weird', attempts: 1 }]);
  await expect(loadDocumentDeletions(asset)).rejects.toThrow('文档删除状态无效');
  request.mockRestore();
});
