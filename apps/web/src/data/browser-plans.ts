import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export type PlanState = 'proposed' | 'active' | 'declined' | 'superseded' | 'ended';
export interface PlanDetail { label: string; value: string }
export interface BrowserPlan {
  id: string; state: PlanState; goal: string; sites: string[]; actions: string[]; recipients: string[]; details: PlanDetail[];
  attachmentCount: number; endReason: string | null;
}

const invalid = () => new DataError('validation', '任务计划的响应不符合约定');
const states = ['proposed', 'active', 'declined', 'superseded', 'ended'];
const strings = (value: unknown) => Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];

export function decodePlan(value: unknown): BrowserPlan {
  if (!value || typeof value !== 'object') throw invalid();
  const row = value as Record<string, unknown>;
  if (typeof row.id !== 'string' || !states.includes(String(row.state)) || typeof row.goal !== 'string') throw invalid();
  const details = Array.isArray(row.details) ? row.details.filter((d): d is Record<string, unknown> => !!d && typeof d === 'object').map(d => ({ label: String(d.label ?? ''), value: String(d.value ?? '') })) : [];
  return {
    id: platformId(row.id), state: row.state as PlanState, goal: row.goal, sites: strings(row.sites), actions: strings(row.actions),
    recipients: strings(row.recipients), details, attachmentCount: strings(row.attachment_ids).length,
    endReason: typeof row.end_reason === 'string' ? row.end_reason : null,
  };
}

const path = (id: string, tail = '') => '/browser-plans/' + platformId(id) + tail;
export const loadPlan = async (id: string, port: Port = http) => decodePlan(await port.request(path(id)));
export const confirmPlan = async (id: string, port: Port = http) => decodePlan(await port.request(path(id, '/confirm'), 'POST', {}));
export const declinePlan = async (id: string, port: Port = http) => decodePlan(await port.request(path(id, '/decline'), 'POST', {}));
export const endPlan = async (id: string, port: Port = http) => decodePlan(await port.request(path(id, '/end'), 'POST', {}));

export const planStateLabels: Record<PlanState, string> = {
  proposed: '等待你确认', active: '已授权（计划内操作将直接执行）', declined: '未同意', superseded: '已被新计划替代', ended: '已结束授权',
};
export const planEndReasonLabels: Record<string, string> = { context_reclaimed: '浏览器已被回收，授权已结束' };
export const planActionLabels: Record<string, string> = { click: '点击', press_enter: '按回车', submit: '提交表单', select: '选择下拉项', upload: '上传文件' };
