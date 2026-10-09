import { access, accessToken, platformId, type AccessSession } from './access';
import { adaptBusiness, realBlueprint } from './business-api';
import type { BusinessReadiness } from './business-workspace';
import { DataError, HttpResponseError, type RecordModel } from './contracts';
import { HttpRepository } from './http';

export const REQUIREMENT_WINDOW_SIZE = 20;
export interface RequirementReadFailure { status: 'denied' | 'error' | 'stale'; message: string }
export interface RealKnowledgeRequirement {
  key: string; id: string; businessId: string; businessName: string; revision: number;
  description: string; sourceNode: string; origin: 'blueprint_analysis' | 'business_interview';
  mandatory: boolean; confirmed: boolean; state: string; detail: string;
  evidenceOrigin: 'authoritative' | 'synthetic'; satisfied: boolean;
  binding?: { resourceId: string; version: string };
}
export type RequirementBusinessRead = {
  businessId?: string; businessName: string;
} & ({ status: 'ok'; revision: number; requirements: RealKnowledgeRequirement[] } | RequirementReadFailure);
export interface RealRequirementsWindow {
  subjectId: string; offset: number; limit: number; businessId?: string;
  businesses: RequirementBusinessRead[];
}
export interface RequirementsPorts {
  session(): Promise<AccessSession>;
  generation(): number;
  request(path: string): Promise<unknown>;
  readiness(id: string): Promise<BusinessReadiness>;
}

export function requirementReadFailure(error: unknown): RequirementReadFailure {
  if (error instanceof HttpResponseError && error.status === 403) return { status: 'denied', message: '无权读取此业务（403）。请联系管理员确认 business_definition.read 的授权范围。' };
  if (error instanceof DataError && error.code === 'permission') return { status: 'denied', message: '身份或权限已变化，请重新验证当前会话。' };
  if (error instanceof DataError && error.code === 'conflict') return { status: 'stale', message: '业务修订已变化，本次需求与准备状态未合并。请重新读取。' };
  return { status: 'error', message: '读取失败，未将失败结果计为空需求。请重试。' };
}

function project(record: RecordModel, ready: BusinessReadiness): RealKnowledgeRequirement[] {
  const blueprint = realBlueprint(record);
  if (ready.evidenceOrigin !== 'authoritative' && ready.evidenceOrigin !== 'synthetic') throw new DataError('validation', '准备状态缺少证据来源');
  const seen = new Set<string>();
  return blueprint.requirements.filter(need => need.kind === 'knowledge_asset').map(need => {
    const id = platformId(need.id);
    if (seen.has(id.toLowerCase()) || typeof need.description !== 'string' || !need.description.trim() || typeof need.confirmed !== 'boolean' || typeof need.mandatory !== 'boolean' || !['blueprint_analysis', 'business_interview'].includes(need.origin) || need.source_node_id !== null && typeof need.source_node_id !== 'string') throw new DataError('validation', '知识需求定义无效');
    seen.add(id.toLowerCase());
    const bindings = blueprint.bindings.filter(binding => binding.requirement_id === id);
    if (bindings.length > 1) throw new DataError('validation', '知识需求存在重复绑定');
    const reference = bindings[0]?.reference;
    if (reference && (typeof reference.version !== 'string' || !reference.version.trim())) throw new DataError('validation', '知识版本引用无效');
    const binding = reference ? { resourceId: platformId(reference.resource_id), version: reference.version } : undefined;
    const facts = ready.facts.filter(fact => fact.label === 'requirement/' + id);
    if (facts.length > 1) throw new DataError('validation', '知识需求准备状态重复');
    const fact = facts[0];
    const node = blueprint.workflow?.nodes.find(item => item.id === need.source_node_id);
    return {
      key: record.id + '/' + id, id, businessId: record.id, businessName: record.name, revision: record.revision,
      description: need.description, sourceNode: node?.name ?? need.source_node_id ?? '业务访谈', origin: need.origin,
      mandatory: need.mandatory, confirmed: need.confirmed, state: fact?.state ?? 'Unknown',
      detail: fact?.detail ?? '当前准备状态未提供此需求的核验事实。', evidenceOrigin: ready.evidenceOrigin!,
      satisfied: ready.evidenceOrigin === 'authoritative' && fact?.state === 'Ready' && need.confirmed && !!binding,
      binding,
    };
  });
}

/** Existing parent-scoped Business APIs only; no global requirement/knowledge list or fallback. */
export class RealRequirementsService {
  constructor(private readonly ports: RequirementsPorts) {}
  async load(offset = 0, businessId?: string): Promise<RealRequirementsWindow> {
    if (!Number.isSafeInteger(offset) || offset < 0) throw new DataError('validation', '来源窗口位置无效');
    if (businessId !== undefined) platformId(businessId);
    const generation = this.ports.generation();
    const current = () => { if (generation !== this.ports.generation()) throw new DataError('permission', '会话或权限已变化，请重新读取知识需求。'); };
    const session = await this.ports.session(); current();
    if (session.subject_type !== 'human') throw new DataError('permission', '知识需求需要已验证的 Human 会话');
    const subjectId = platformId(session.subject_id);
    if (businessId) {
      const read = await this.readBusiness(() => this.ports.request('/businesses/' + businessId), current, businessId);
      current();
      return { subjectId, offset: 0, limit: REQUIREMENT_WINDOW_SIZE, businessId, businesses: [read] };
    }
    const values = await this.ports.request('/businesses?limit=' + REQUIREMENT_WINDOW_SIZE + '&offset=' + offset); current();
    if (!Array.isArray(values) || values.length > REQUIREMENT_WINDOW_SIZE) throw new DataError('validation', '业务窗口响应无效');
    const ids = values.map(value => value && typeof value === 'object' ? (value as Record<string, unknown>).id : undefined).filter(value => typeof value === 'string');
    if (new Set(ids.map(id => id.toLowerCase())).size !== ids.length) throw new DataError('validation', '业务窗口返回重复身份');
    const businesses = await Promise.all(values.map(value => this.readBusiness(async () => value, current)));
    current();
    return { subjectId, offset, limit: REQUIREMENT_WINDOW_SIZE, businesses };
  }
  private async readBusiness(read: () => Promise<unknown>, current: () => void, expectedId?: string): Promise<RequirementBusinessRead> {
    let businessId = expectedId, businessName = expectedId ? '指定业务' : '业务记录';
    try {
      const value = await read(); current();
      const record = adaptBusiness(value);
      if (expectedId && record.id.toLowerCase() !== expectedId.toLowerCase()) throw new DataError('validation', '业务身份不匹配');
      businessId = record.id; businessName = record.name;
      const ready = await this.ports.readiness(record.id); current();
      const latestValue = await this.ports.request('/businesses/' + record.id); current();
      const latest = adaptBusiness(latestValue);
      if (latest.id !== record.id || latest.revision !== record.revision) throw new DataError('conflict', '业务修订已变化');
      return { businessId, businessName, status: 'ok', revision: record.revision, requirements: project(record, ready) };
    } catch (error) { current(); return { businessId, businessName, ...requirementReadFailure(error) }; }
  }
}

const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');
export const realRequirements = new RealRequirementsService({
  session: () => access.session(), generation: accessToken.snapshot,
  request: path => http.request(path), readiness: id => http.businesses.readiness(id),
});
