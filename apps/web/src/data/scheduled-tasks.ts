import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export type ScheduleState = 'proposed' | 'declined' | 'superseded' | 'active' | 'paused' | 'deleted' | 'ended' | 'replaced';
export interface ScheduledTask {
  id: string; state: ScheduleState; title: string; instruction: string; schedule: string; nextRun: string | null; replacesId: string | null;
}

const states: readonly ScheduleState[] = ['proposed', 'declined', 'superseded', 'active', 'paused', 'deleted', 'ended', 'replaced'];
const invalid = () => new DataError('validation', '定时任务的响应不符合约定');

export function decodeScheduledTask(value: unknown): ScheduledTask {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  if (!states.includes(row.state as ScheduleState) || typeof row.title !== 'string' || typeof row.instruction !== 'string' || typeof row.schedule !== 'string') throw invalid();
  if (row.next_run !== null && typeof row.next_run !== 'string') throw invalid();
  return {
    id: platformId(row.id), state: row.state as ScheduleState, title: row.title, instruction: row.instruction, schedule: row.schedule,
    nextRun: row.next_run as string | null, replacesId: row.replaces_id == null ? null : platformId(row.replaces_id),
  };
}

const path = (id: string, tail = '') => '/scheduled-tasks/' + platformId(id) + tail;
export const loadScheduledTask = async (id: string, port: Port = http) => decodeScheduledTask(await port.request(path(id)));
export const confirmScheduledTask = async (id: string, port: Port = http) => decodeScheduledTask(await port.request(path(id, '/confirm'), 'POST', {}));
export const declineScheduledTask = async (id: string, port: Port = http) => decodeScheduledTask(await port.request(path(id, '/decline'), 'POST', {}));

export const scheduleStateLabels: Record<ScheduleState, string> = {
  proposed: '等待你确认', declined: '未创建', superseded: '已被新的提议替代', active: '已创建，按时执行', paused: '已暂停',
  deleted: '已删除', ended: '已结束', replaced: '已被修改后的任务替代',
};
