import type { BusinessBlueprint, DataField, ResourceReference } from './business-modeling-contract';
import { displayResourceVersion } from './business-wizard';

export const EGRESS_SECTION_ID = 'business-wizard-egress';

const CLASS_LABELS: Record<string, string> = { Public: '公开', Internal: '内部', Sensitive: '敏感', Restricted: '高度敏感' };
export const egressClassLabel = (value: string): string => CLASS_LABELS[value] ?? value;
/** Field sensitivity levels that require an explicit egress rule. */
export const fieldLevelLabel = (classification: string): string => classification === 'Restricted' ? '高度敏感' : classification === 'Sensitive' ? '敏感' : egressClassLabel(classification);

export interface EgressPolicyInfo {
  id: string; revision: number; scope: 'platform' | 'business' | 'deployment';
  businessId: string | null; classifications: string[]; destinations: string[]; effect: 'allow' | 'deny'; enabled: boolean;
}

export function readEgressPolicy(value: unknown): EgressPolicyInfo | undefined {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return undefined;
  const row = value as Record<string, unknown>;
  const strings = (item: unknown): string[] | undefined => Array.isArray(item) && item.every(entry => typeof entry === 'string') ? item as string[] : undefined;
  const classifications = strings(row.classifications), destinations = strings(row.destinations);
  if (typeof row.id !== 'string' || !Number.isSafeInteger(row.revision) || !classifications || !destinations) return undefined;
  if (row.scope !== 'platform' && row.scope !== 'business' && row.scope !== 'deployment') return undefined;
  return {
    id: row.id, revision: Number(row.revision), scope: row.scope,
    businessId: typeof row.business_id === 'string' ? row.business_id : null,
    classifications, destinations, effect: row.effect === 'deny' ? 'deny' : 'allow', enabled: row.enabled !== false,
  };
}

/** Readable one-line description built only from the policy itself and known destination names. */
export function describeEgressPolicy(policy: EgressPolicyInfo | undefined, version: string, destinationNames: ReadonlyMap<string, string>): string {
  if (!policy) return '外发规则（' + displayResourceVersion(version) + '）';
  const owner = policy.scope === 'business' ? '本业务外发规则' : policy.scope === 'platform' ? '平台外发规则' : '部署外发规则';
  const order = ['Public', 'Internal', 'Sensitive', 'Restricted'];
  const levels = order.filter(level => policy.classifications.includes(level));
  const levelText = levels.length === 1 && levels[0] === 'Public' ? '公开数据' : levels.map(egressClassLabel).join('、') + '数据';
  const named = policy.destinations.map(id => destinationNames.get(id)).filter((name): name is string => !!name);
  const unnamed = policy.destinations.length - named.length;
  const destination = !policy.destinations.length ? ''
    : named.length ? '发送至 ' + named.join('、') + (unnamed > 0 ? ' 等 ' + policy.destinations.length + ' 个目标' : '')
    : '共 ' + policy.destinations.length + ' 个发送目标';
  const rule = policy.effect === 'deny' ? '禁止外发' + levelText : levels.length === 1 && levels[0] === 'Public' ? '仅允许' + levelText : '允许' + levelText;
  return owner + '：' + rule + (destination ? '，' + destination : '');
}

export interface EgressCandidate {
  id: string; version: string; description: string; scope: EgressPolicyInfo['scope'] | 'unknown'; ownBusiness: boolean; usable: boolean;
}

export function egressCandidate(
  resource: { id: string; version: string }, policy: EgressPolicyInfo | undefined, businessId: string, destinationNames: ReadonlyMap<string, string>,
): EgressCandidate {
  return {
    id: resource.id, version: resource.version, description: describeEgressPolicy(policy, resource.version, destinationNames),
    scope: policy?.scope ?? 'unknown', ownBusiness: policy?.scope === 'business' && policy.businessId === businessId,
    usable: !policy || (policy.enabled && policy.effect === 'allow'),
  };
}

/** Classified fields that still lack an egress rule. */
export function fieldsNeedingEgress(blueprint: BusinessBlueprint): DataField[] {
  return blueprint.fields.filter(field => (field.classification === 'Sensitive' || field.classification === 'Restricted') && field.egress_policy === null);
}

/** The business-scope allow rule if one exists; every field starts on it. */
export function preferredEgress(candidates: readonly EgressCandidate[]): EgressCandidate | undefined {
  return candidates.find(item => item.ownBusiness && item.usable);
}

export function egressReference(candidate: { id: string; version: string }): ResourceReference {
  return { resource_id: candidate.id, version: candidate.version };
}

/** Only `egress_policy` of the chosen fields changes; every other byte of every field is kept. */
export function applyEgressChoices(fields: readonly DataField[], choices: Readonly<Record<string, ResourceReference | undefined>>): DataField[] {
  return fields.map(field => {
    const choice = choices[field.id];
    return choice && field.egress_policy === null ? { ...field, egress_policy: choice } : field;
  });
}
