import { platformId } from './access';
import { DataError, HttpResponseError } from './contracts';
import { HttpRepository } from './http';
import type { SubjectModel } from './subjects';

export type DataAccessScope = 'participants' | 'all';
export type DataAccessFields = 'own_nodes' | 'all_nodes';
export interface DataAccessRule { subject: SubjectModel; scope: DataAccessScope; fields: DataAccessFields }
export interface DataAccessState { version: number; rules: DataAccessRule[] }

export const scopeLabels: Record<DataAccessScope, string> = { participants: '本流程参与人', all: '全部流程' };
export const fieldLabels: Record<DataAccessFields, string> = { own_nodes: '仅本人节点', all_nodes: '全部节点' };
export const defaultDataAccessNote = '默认：发起人和经手人可查看自己参与的流程，仅本人节点数据';
export const duplicateSubjectMessage = '该人员/部门已有规则，请直接修改';
export const frozenVersionRequiredMessage = '请先冻结一个版本再设置数据权限：规则按冻结版本生效，未冻结时无法保存';

export const subjectKey = (subject: SubjectModel) => JSON.stringify(subject);
export const ruleKey = (rule: DataAccessRule) => JSON.stringify([rule.subject, rule.scope, rule.fields]);

/** The service keeps one rule per person or department; the editor checks it before saving. */
export function duplicateSubject(rules: readonly DataAccessRule[]): boolean {
  const keys = rules.map(rule => subjectKey(rule.subject));
  return new Set(keys).size !== keys.length;
}

const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
type Port = Pick<HttpRepository, 'request'>;

function stateOf(body: unknown): DataAccessState {
  const value = body as { version?: unknown; rules?: unknown };
  if (typeof value?.version !== 'number' || !Array.isArray(value.rules)) throw new DataError('validation', '数据权限响应不符合公开合同，请重新读取核实');
  return { version: value.version, rules: value.rules as DataAccessRule[] };
}

export async function loadDataAccess(businessId: string, port: Port = http): Promise<DataAccessState> {
  return stateOf(await port.request('/businesses/' + platformId(businessId) + '/data-access'));
}

export async function saveDataAccess(businessId: string, state: DataAccessState, rules: readonly DataAccessRule[], port: Port = http): Promise<DataAccessState> {
  if (duplicateSubject(rules)) throw new DataError('validation', duplicateSubjectMessage);
  try {
    return stateOf(await port.request('/businesses/' + platformId(businessId) + '/data-access', 'PUT', { expected_version: state.version, rules }));
  } catch (error) {
    if (error instanceof HttpResponseError && error.reasonCode === 'data_access_requires_frozen_version') throw new DataError('conflict', frozenVersionRequiredMessage);
    throw error;
  }
}
