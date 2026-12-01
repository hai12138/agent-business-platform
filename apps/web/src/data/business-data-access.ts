import { platformId } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';
import type { SubjectModel } from './subjects';

export type DataAccessScope = 'participant' | 'all';
export type DataAccessFields = 'own_nodes' | 'all_nodes';
export interface DataAccessRule { subject: SubjectModel; scope: DataAccessScope; fields: DataAccessFields }
export interface SubjectPolicyRow {
  id?: string; subject: SubjectModel; action: string; resource_type: string; effect: string; data_scope: string;
  field_scope?: DataAccessFields | null; resource_ids: string[]; environment: string; business_version_id?: string | null; valid_from_version?: number;
}
export interface DataAccessState { version: number; rules: DataAccessRule[]; foreign: SubjectPolicyRow[] }

export const scopeLabels: Record<DataAccessScope, string> = { participant: '本流程参与人', all: '全部流程' };
export const fieldLabels: Record<DataAccessFields, string> = { own_nodes: '仅本人节点', all_nodes: '全部节点' };
export const defaultDataAccessNote = '默认：发起人和经手人可查看自己参与的流程，仅本人节点数据';

const dataScopeOf: Record<DataAccessScope, string> = { participant: 'instance_participant', all: 'all' };

/** The rules this editor owns: allow-read of process data with a participant/all scope and a field level. */
const managed = (row: SubjectPolicyRow) => row.action === 'read' && row.resource_type === 'business_resource' && row.effect === 'allow'
  && row.environment === 'TEST' && (row.data_scope === 'instance_participant' || row.data_scope === 'all')
  && (row.field_scope === 'own_nodes' || row.field_scope === 'all_nodes') && row.resource_ids.length === 0;

export function stateOf(version: number, rows: readonly SubjectPolicyRow[]): DataAccessState {
  const rules: DataAccessRule[] = [], foreign: SubjectPolicyRow[] = [];
  for (const row of rows) {
    if (managed(row)) rules.push({ subject: row.subject, scope: row.data_scope === 'all' ? 'all' : 'participant', fields: row.field_scope as DataAccessFields });
    else foreign.push(row);
  }
  return { version, rules, foreign };
}

const writable = (row: SubjectPolicyRow) => ({
  subject: row.subject, action: row.action, resource_type: row.resource_type, effect: row.effect, data_scope: row.data_scope,
  field_scope: row.field_scope ?? null, resource_ids: row.resource_ids, environment: row.environment, business_version_id: row.business_version_id ?? null,
});

export function policiesOf(rules: readonly DataAccessRule[], foreign: readonly SubjectPolicyRow[]) {
  return [...foreign.map(writable), ...rules.map(rule => ({
    subject: rule.subject, action: 'read', resource_type: 'business_resource', effect: 'allow', data_scope: dataScopeOf[rule.scope],
    field_scope: rule.fields, resource_ids: [] as string[], environment: 'TEST', business_version_id: null,
  }))];
}

export const ruleKey = (rule: DataAccessRule) => JSON.stringify([rule.subject, rule.scope, rule.fields]);

const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
type Port = Pick<HttpRepository, 'request'>;

export async function loadDataAccess(businessId: string, port: Port = http): Promise<DataAccessState> {
  const body = await port.request('/access/subject-policies/' + platformId(businessId)) as { policy_version?: unknown; policies?: unknown };
  if (typeof body?.policy_version !== 'number' || !Array.isArray(body.policies)) throw new DataError('validation', '数据权限响应不符合公开合同，请重新读取核实');
  return stateOf(body.policy_version, body.policies as SubjectPolicyRow[]);
}

export async function saveDataAccess(businessId: string, state: DataAccessState, rules: readonly DataAccessRule[], port: Port = http): Promise<DataAccessState> {
  const body = await port.request('/access/subject-policies/' + platformId(businessId), 'PUT', { expected_version: state.version, policies: policiesOf(rules, state.foreign) }) as { policy_version: number; policies: SubjectPolicyRow[] };
  return stateOf(body.policy_version, body.policies);
}
