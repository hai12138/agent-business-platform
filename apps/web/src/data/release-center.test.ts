import { describe, expect, it } from 'vitest';
import { HttpResponseError } from './contracts';
import { releaseErrorMessage, decodeChannel, decodeDeployment, decodeReceipt, decodeTestPage, ReleaseCenterClient, ReleaseJournal, requestHash, type Pending } from './release-center';
const id = (n: number) => '00000000-0000-4000-8000-' + String(n).padStart(12, '0');
const digest = 'a'.repeat(64), now = '2026-11-04T00:00:00Z';
const version = { id: id(2), agent_id: id(1), revision: 4, configuration: { name: '设备报修', description: '', instruction: '', model_policy: null, publication_ids: [], extra_knowledge: [], channel_intent: ['web', 'h5'], router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } }, capabilities: [], integrity_hash: digest, actor_id: id(3), trace_id: id(4), frozen_at: now };
const row = { source_kind: 'test_availability', version, configuration: { id: id(5), agent_id: id(1), agent_version_id: id(2), agent_hash: digest, environment: 'TEST', revision: 1, policy: { access: { kind: 'users', user_ids: [id(3)] }, test_audience_user_ids: [id(3)], channels: ['web'] } }, availability: { configuration_id: id(5), agent_version_id: id(2), environment: 'TEST', revision: 2, enabled: true }, state: 'enabled' };
const pending: Pending = { actor: id(3), key: id(6), operation: 'pause', hash: digest, target: id(7) };
const receipt = { id: id(8), actor_id: pending.actor, operation: pending.operation, key: pending.key, request_hash: digest, resource_id: id(7), revision: 3, result_id: id(7), recorded_at: now };
describe('release center authoritative reads', () => {
  it('validates page scope, state totals and exact TEST version lineage', () => {
    const page = { items: [row], scope: 'visible_page', next_offset: null, enabled_count: 1, version_count: 1, observed_at: now };
    expect(decodeTestPage(page).items[0].version.configuration.name).toBe('设备报修');
    for (const changed of [{ ...page, enabled_count: 0 }, { ...page, scope: 'all' }, { ...page, items: [{ ...row, configuration: { ...row.configuration, agent_version_id: id(99) } }] }]) expect(() => decodeTestPage(changed)).toThrow();
  });
  it('rejects a mismatched actor, command digest, key or receipt operation', () => {
    expect(decodeReceipt(receipt, pending).revision).toBe(3);
    for (const field of ['actor_id', 'key', 'operation', 'request_hash']) expect(() => decodeReceipt({ ...receipt, [field]: id(99) }, pending)).toThrow();
  });
  it('rejects untyped channel status and deployment state', () => {
    expect(() => decodeDeployment({ id: id(1), state: 'Published' })).toThrow();
    expect(() => decodeChannel({ id: id(1), enabled: 'true' })).toThrow();
  });
});
describe('lost response recovery', () => {
  it('keeps one actor-bound pending identity across reload, then only reads its receipt', async () => {
    const store = new Map<string, string>(), storage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v); }, removeItem: (k: string) => { store.delete(k); } };
    const journal = new ReleaseJournal(storage); journal.begin(pending);
    const reopened = new ReleaseJournal(storage), retained = reopened.read(pending.actor)!;
    expect(retained).toEqual(pending); expect(reopened.read(id(99))).toBeUndefined(); expect(() => reopened.begin(pending)).toThrow();
    const calls: unknown[] = [], client = new ReleaseCenterClient({ request: async (...args) => { calls.push(args); return receipt; } });
    expect(await client.recover(retained)).toMatchObject({ id: id(8) }); expect(calls).toEqual([['/release-center/receipts/pause/' + pending.key]]);
    reopened.clear(retained); expect(journal.read(pending.actor)).toBeUndefined();
  });
  it('404 never removes the unknown lock or generates a new request', async () => {
    let raw: string | null = null; const journal = new ReleaseJournal({ getItem: () => raw, setItem: (_, v) => { raw = v; }, removeItem: () => { raw = null; } }); journal.begin(pending);
    const client = new ReleaseCenterClient({ request: async () => { throw new Error('404'); } });
    await expect(client.recover(pending)).rejects.toThrow('404'); expect(journal.read(pending.actor)).toEqual(pending);
  });
  it('hashes the same canonical command as Python, including unicode and underscore keys', async () => {
    const body = { idempotency_key: id(6), expected_revision: 1, confirmed: true, reason: '发布核对' };
    const expected = 'a995312023b68884715a5d1a49de92b33ca38271b404368bacbcf44512cb02e3'; // Python compact sorted UTF-8 JSON cross-language fixture.
    expect(await requestHash('pause', id(7), body)).toBe(expected);
    const p = { ...pending, hash: expected }; const client = new ReleaseCenterClient({ request: async () => receipt });
    await expect(client.submit(p, { ...body, reason: 'Changed' })).rejects.toThrow();
  });
});

it('explains the real binding rejection without treating a status alone as that reason', () => {
 expect(releaseErrorMessage(new HttpResponseError(409,'conflict','服务请求失败（409）','release_channel_not_declared'))).toContain('该版本未声明此渠道');
 expect(releaseErrorMessage(new HttpResponseError(409,'conflict','服务请求失败（409）'))).toBe('服务请求失败（409）');
 expect(releaseErrorMessage(new HttpResponseError(403,'permission','服务请求失败（403）','release_channel_not_declared'))).toBe('服务请求失败（403）');
});

it('decodes the routing-evaluation check fields and tolerates older checks without them', async () => {
  const { ReleaseCenterClient } = await import('./release-center');
  const id = 'a9100000-0000-4000-8000-000000000001', digest = 'ab'.repeat(32);
  const checks = [
    { code: 'routing_evaluation_passed', passed: false, source_id: id, source_hash: digest, rate_percent: 80, observed_at: '2026-11-11T08:00:00Z', uncovered_publication_ids: [id], has_negative: true },
    { code: 'immutable_content', passed: true, source_id: null, source_hash: null },
  ];
  const client = new ReleaseCenterClient({ request: async () => ({ id, candidate_id: id, content_hash: digest, checks, checked_at: '2026-11-11T08:00:00Z' }) } as never);
  const preflight = await client.preflight(id);
  expect(preflight.checks[0]).toMatchObject({ rate_percent: 80, observed_at: '2026-11-11T08:00:00Z', uncovered_publication_ids: [id], has_negative: true });
  expect(preflight.checks[1]).toMatchObject({ rate_percent: null, observed_at: null, uncovered_publication_ids: [], has_negative: null });
});
