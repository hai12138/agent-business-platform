import { describe, expect, it } from 'vitest';
import type { BusinessBlueprint, DataField } from './business-modeling-contract';
import { displayResourceVersion } from './business-wizard';
import {
  applyEgressChoices, describeEgressPolicy, egressCandidate, fieldsNeedingEgress, preferredEgress, readEgressPolicy,
} from './business-wizard-egress';

const BUSINESS = 'b0000000-0000-4000-8000-000000000001';
const field = (id: string, classification: DataField['classification'], egress: DataField['egress_policy'] = null): DataField => ({
  id, name: '字段' + id, code: null, field_type: 'text', required: true,
  validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, classification,
  source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: egress,
});
const policy = (over: Record<string, unknown> = {}) => readEgressPolicy({ id: 'p1', revision: 2, scope: 'business', business_id: BUSINESS, environment: 'TEST', destinations: ['d1'], classifications: ['Public'], effect: 'allow', enabled: true, ...over });

describe('egress rule helpers', () => {
  it('selects only Sensitive or Restricted fields without a rule', () => {
    const blueprint = { fields: [field('a', 'Public'), field('b', 'Internal'), field('c', 'Sensitive'), field('d', 'Restricted'), field('e', 'Restricted', { resource_id: 'p1', version: '1' })] } as unknown as BusinessBlueprint;
    expect(fieldsNeedingEgress(blueprint).map(item => item.id)).toEqual(['c', 'd']);
  });

  it('describes policies from their own scope, levels and destination names', () => {
    const names = new Map([['d1', 'DeepSeek'], ['d2', '阿里百炼']]);
    expect(describeEgressPolicy(policy(), '2', names)).toBe('本业务外发规则：仅允许公开数据，发送至 DeepSeek');
    expect(describeEgressPolicy(policy({ scope: 'platform', business_id: null, classifications: ['Restricted', 'Public', 'Internal'], destinations: ['d1', 'd2'] }), '2', names)).toBe('平台外发规则：允许公开、内部、高度敏感数据，发送至 DeepSeek、阿里百炼');
    expect(describeEgressPolicy(policy({ destinations: ['d1', 'd9', 'd8'] }), '2', names)).toBe('本业务外发规则：仅允许公开数据，发送至 DeepSeek 等 3 个目标');
    expect(describeEgressPolicy(policy({ destinations: ['x', 'y'] }), '2', new Map())).toBe('本业务外发规则：仅允许公开数据，共 2 个发送目标');
    expect(describeEgressPolicy(policy({ effect: 'deny', classifications: ['Sensitive'] }), '2', names)).toBe('本业务外发规则：禁止外发敏感数据，发送至 DeepSeek');
    expect(describeEgressPolicy(undefined, '1', names)).toBe('外发规则（v1）');
  });

  it('prefers an enabled allow rule of this business and ignores other businesses', () => {
    const names = new Map<string, string>();
    const own = egressCandidate({ id: 'own', version: '1' }, policy({ id: 'own' }), BUSINESS, names);
    const other = egressCandidate({ id: 'other', version: '1' }, policy({ id: 'other', business_id: 'zzz' }), BUSINESS, names);
    const platform = egressCandidate({ id: 'plat', version: '1' }, policy({ id: 'plat', scope: 'platform', business_id: null }), BUSINESS, names);
    expect(preferredEgress([platform, other, own])?.id).toBe('own');
    expect(preferredEgress([platform, other])).toBeUndefined();
  });

  it('rejects malformed policy payloads', () => {
    expect(readEgressPolicy(null)).toBeUndefined();
    expect(readEgressPolicy({ id: 'x', revision: 1, scope: 'weird', destinations: [], classifications: [] })).toBeUndefined();
  });

  it('changes only egress_policy of the chosen fields', () => {
    const fields = [field('a', 'Public'), field('b', 'Sensitive'), field('c', 'Restricted'), field('d', 'Restricted', { resource_id: 'old', version: '1' })];
    const result = applyEgressChoices(fields, { b: { resource_id: 'p', version: '3' }, c: undefined, d: { resource_id: 'p', version: '3' } });
    expect(result[0]).toBe(fields[0]);
    expect(result[2]).toBe(fields[2]);
    expect(result[3]).toBe(fields[3]);
    expect(result[1]).toEqual({ ...fields[1], egress_policy: { resource_id: 'p', version: '3' } });
  });
});

describe('resource version display', () => {
  it('formats ISO timestamp versions as local date and time', () => {
    const iso = '2026-10-15T07:27:28.895597+00:00';
    const date = new Date(iso);
    const pad = (value: number) => String(value).padStart(2, '0');
    const expected = `版本 ${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
    expect(displayResourceVersion('v' + iso)).toBe(expected);
    expect(displayResourceVersion(iso)).toBe(expected);
    expect(displayResourceVersion('2026-10-15T07:27:28Z')).toMatch(/^版本 2026-10-1[45] \d\d:\d\d$/);
  });

  it('keeps other versions as they are', () => {
    expect(displayResourceVersion('2.0.0')).toBe('v2.0.0');
    expect(displayResourceVersion('v1.4.0')).toBe('v1.4.0');
    expect(displayResourceVersion('5')).toBe('v5');
    expect(displayResourceVersion('latest-ish')).toBe('vlatest-ish');
  });
});
