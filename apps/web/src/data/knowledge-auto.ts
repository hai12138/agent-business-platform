import { platform } from './service';
import { platformId } from './access';

/** CR-KNOWLEDGE-SIMPLIFY-20261207: automatic processing state of one knowledge base. */
export interface AutoProcess { source_revision: number; state: 'processing' | 'published' | 'failed'; error_code: string | null; publication_id: string | null }

const decode = (value: unknown): AutoProcess | null => {
  if (value === null || value === undefined) return null;
  const row = value as Record<string, unknown>;
  if (typeof row.source_revision !== 'number' || !['processing', 'published', 'failed'].includes(String(row.state))) throw new Error('自动处理状态无效');
  return { source_revision: row.source_revision, state: row.state as AutoProcess['state'], error_code: typeof row.error_code === 'string' ? row.error_code : null, publication_id: typeof row.publication_id === 'string' ? row.publication_id : null };
};
const path = (asset: string) => '/knowledge-assets/' + platformId(asset) + '/auto-process';
export const requestAutoProcess = async (asset: string): Promise<AutoProcess | null> => decode(await platform.http.request(path(asset), 'POST', {}));
export const loadAutoProcess = async (asset: string): Promise<AutoProcess | null> => decode(await platform.http.request(path(asset)));

const ERRORS: Record<string, string> = { no_configuration: '知识库没有可用的模型配置', processing_failed: '解析或建立索引失败' };
/** 处理中 / 可用 / 处理失败（原因） for the current source revision. */
export function autoLabel(auto: AutoProcess | null, revision: number, hasSources: boolean, publishedRevision?: number): string {
  if (!hasSources) return '等待上传';
  if (publishedRevision === revision && (!auto || auto.source_revision !== revision || auto.state !== 'processing')) return '可用';
  if (!auto || auto.source_revision !== revision) return '等待处理';
  if (auto.state === 'processing') return '处理中';
  if (auto.state === 'published') return '可用';
  return '处理失败（' + (auto.error_code ? ERRORS[auto.error_code] ?? auto.error_code : '原因未知') + '）';
}
