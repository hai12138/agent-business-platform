import type { DatasetJob } from './datasets';

export interface LiveStructureStatus { tone: 'green' | 'red' | 'amber'; label: string; at: string | null }

/** Last structure read of a live dataset: nothing is stored, so this is the only status it has. */
export function liveStructureStatus(job: Pick<DatasetJob, 'state' | 'finished_at' | 'created_at' | 'error_code'> | undefined): LiveStructureStatus {
  if (!job) return { tone: 'amber', label: '尚未读取结构', at: null };
  if (job.state === 'completed') return { tone: 'green', label: '结构读取成功', at: job.finished_at ?? job.created_at };
  if (job.state === 'failed') return { tone: 'red', label: '结构读取失败' + (job.error_code ? '（' + job.error_code + '）' : ''), at: job.finished_at ?? job.created_at };
  return { tone: 'amber', label: '结构读取进行中', at: job.created_at };
}
export const liveNote = '实时型数据集不落库，不需要存储许可，也没有同步；每次问数查询时才向数据源取数。';
