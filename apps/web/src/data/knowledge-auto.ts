import { platform } from './service';
import { platformId } from './access';

/** CR-KNOWLEDGE-SIMPLIFY-20261207: automatic processing state of one knowledge base. */
export interface AutoProgress { percent: number | null; stage: 'queued' | 'parsing' | 'done' | 'failed' }
/** `queued`: next in line; `lane_busy`: another document is being processed first. */
export interface AutoProcess { source_revision: number; state: 'processing' | 'published' | 'failed'; error_code: string | null; publication_id: string | null; progress: AutoProgress | null; queue?: 'queued' | 'lane_busy' | null }

const STAGES = ['queued', 'parsing', 'done', 'failed'];
const decodeProgress = (value: unknown): AutoProgress | null => {
  if (!value || typeof value !== 'object') return null;
  const row = value as Record<string, unknown>;
  if (!STAGES.includes(String(row.stage))) return null;
  const percent = typeof row.percent === 'number' && Number.isFinite(row.percent) ? Math.max(0, Math.min(100, Math.round(row.percent))) : null;
  return { percent, stage: row.stage as AutoProgress['stage'] };
};
const decode = (value: unknown): AutoProcess | null => {
  if (value === null || value === undefined) return null;
  const row = value as Record<string, unknown>;
  if (typeof row.source_revision !== 'number' || !['processing', 'published', 'failed'].includes(String(row.state))) throw new Error('自动处理状态无效');
  return { source_revision: row.source_revision, state: row.state as AutoProcess['state'], error_code: typeof row.error_code === 'string' ? row.error_code : null, publication_id: typeof row.publication_id === 'string' ? row.publication_id : null, progress: decodeProgress(row.progress), queue: row.queue === 'queued' || row.queue === 'lane_busy' ? row.queue : null };
};
const path = (asset: string) => '/knowledge-assets/' + platformId(asset) + '/auto-process';
/** 终止处理: the platform stops waiting for this run and never publishes it. */
export const stopAutoProcess = async (asset: string): Promise<AutoProcess | null> => decode(await platform.http.request(path(asset) + '/stop', 'POST', {}));
export const requestAutoProcess = async (asset: string): Promise<AutoProcess | null> => decode(await platform.http.request(path(asset), 'POST', {}));
export const loadAutoProcess = async (asset: string): Promise<AutoProcess | null> => decode(await platform.http.request(path(asset)));

export const STOPPED_CODE = 'stopped_by_user';
const ERRORS: Record<string, string> = {
  embedding_outcome_unknown: '向量化结果未确认（模型服务超时或连接中断），请点“重新处理”',
  knowledge_execution_unknown: '处理结果未确认，请点“重新处理”',
  no_configuration: '知识库没有可用的模型配置',
  processing_failed: '解析或建立索引失败',
  knowledge_engine_processing_failed: '解析或建立索引失败',
  knowledge_embedding_failed: '向量化失败：模型服务拒绝了请求或暂时不可用，请检查向量模型的连接测试后点“重新处理”',
};
const STAGE_TEXT: Record<AutoProgress['stage'], string> = { queued: '排队中', parsing: '解析并向量化', done: '即将完成', failed: '处理失败' };
/** Percent (null = not known yet) and stage text of a document set that is being processed. */
export function autoProgress(auto: AutoProcess | null, revision: number): { percent: number | null; text: string } | null {
  if (!auto || auto.source_revision !== revision || auto.state !== 'processing') return null;
  if (auto.queue === 'lane_busy') return { percent: null, text: '等待前一个文档处理完成' };
  if (auto.queue === 'queued') return { percent: null, text: '排队中' };
  const shown = auto.progress;
  return { percent: shown?.percent ?? null, text: shown ? STAGE_TEXT[shown.stage] : '处理中' };
}
/** 处理中 / 可用 / 处理失败（原因） for the current source revision. */
export function autoLabel(auto: AutoProcess | null, revision: number, hasSources: boolean, publishedRevision?: number): string {
  if (!hasSources) return '等待上传';
  if (publishedRevision === revision && (!auto || auto.source_revision !== revision || auto.state !== 'processing')) return '可用';
  if (!auto || auto.source_revision !== revision) return '等待处理';
  if (auto.state === 'processing') return '处理中';
  if (auto.state === 'published') return '可用';
  if (auto.error_code === STOPPED_CODE) return '已终止';
  return '处理失败（' + (auto.error_code ? ERRORS[auto.error_code] ?? auto.error_code : '原因未知') + '）';
}
