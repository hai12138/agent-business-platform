import { platform } from './service';
import { platformId } from './access';

/** CR-KNOWLEDGE-DOCUMENT-DELETE-20261216: the engine-side outcome of a deleted document. */
export interface DocumentDeletion { file_id: string; label: string; engine_state: 'pending' | 'deleted' | 'failed'; engine_code: string | null; attempts: number }

const STATES = ['pending', 'deleted', 'failed'];
const decode = (value: unknown): DocumentDeletion => {
  const row = (value ?? {}) as Record<string, unknown>;
  if (typeof row.file_id !== 'string' || typeof row.label !== 'string' || !STATES.includes(String(row.engine_state)) || typeof row.attempts !== 'number') throw new Error('文档删除状态无效');
  return { file_id: row.file_id, label: row.label, engine_state: row.engine_state as DocumentDeletion['engine_state'], engine_code: typeof row.engine_code === 'string' ? row.engine_code : null, attempts: row.attempts };
};
const base = (asset: string) => '/knowledge-assets/' + platformId(asset);
export async function loadDocumentDeletions(asset: string): Promise<DocumentDeletion[]> {
  const rows = await platform.http.request(base(asset) + '/document-deletions');
  if (!Array.isArray(rows) || rows.length > 1000) throw new Error('文档删除状态无效');
  return rows.map(decode);
}
/** Records the deletion (the document is not retrievable from now on) and deletes it in the knowledge engine. */
export const deleteDocument = async (asset: string, file: string): Promise<DocumentDeletion> => decode(await platform.http.request(base(asset) + '/documents/' + platformId(file) + '/deletion', 'POST', {}));
/** Explicit retry of an unfinished engine deletion. */
export const retryDocumentDeletion = async (asset: string, file: string): Promise<DocumentDeletion> => decode(await platform.http.request(base(asset) + '/documents/' + platformId(file) + '/deletion/retry', 'POST', {}));
export const unfinishedDeletions = (rows: readonly DocumentDeletion[]) => rows.filter(row => row.engine_state !== 'deleted');
