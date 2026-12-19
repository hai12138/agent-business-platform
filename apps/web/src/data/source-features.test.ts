import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
import { PlatformService } from './service';
import { IntegrationConfigurationService } from './integration-configuration';
import { sourceErrorLabel, sourceErrorText } from './source-errors';
import { jobFailure, reasonText } from './datasets';
import { validationReasons } from './validation-text';

const sourceId = 'a5500000-0000-4000-8000-000000000001';
const credentialId = 'a5500000-0000-4000-8000-000000000002';
const permitId = 'a5500000-0000-4000-8000-000000000003';
const stamp = '2026-12-19T00:00:00Z';

interface Call { method: string; path: string; body: Record<string, unknown> | undefined }
function service(respond: (call: Call) => unknown) {
  const calls: Call[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    const call = { method: init?.method ?? 'GET', path: String(input).replace('/api', ''), body: init?.body ? JSON.parse(String(init.body)) : undefined };
    calls.push(call);
    return Response.json(respond(call));
  });
  const platform = new PlatformService(new MockRepository(), http, 'mock', { 'data-sources': 'api', capabilities: 'api' });
  return { platform, calls };
}
const permit = (addresses: string[], revision = 1) => ({ id: permitId, source_id: sourceId, host: 'db.internal', port: 3306, database: 'shop', addresses, revision, resolved_at: stamp });
const databaseFields = (extra: Record<string, string> = {}): Record<string, string> => ({ name: '商城库', kind: 'mysql', environment: 'TEST', host: 'db.internal', port: '3306', database: 'shop', username: 'reader', credential_ref: credentialId, table_name: 'orders', columns: 'id,amount', operation: 'select', row_limit: '100', filters: '[]', writes: '[]', idempotency_column: '', register_permit: 'true', ...extra });

function sourceReply(call: Call) {
  if (call.method === 'POST' && call.path === '/v1/data-sources') return { id: sourceId, name: call.body?.name, kind: call.body?.kind, enabled: true, revision: 1, created_at: stamp, updated_at: stamp };
  if (call.path.endsWith('/network-permit')) return permit(['10.0.0.5', '10.0.0.6']);
  if (call.path.endsWith('/discovery/openapi')) return { id: permitId, source_id: sourceId, kind: 'openapi', candidates: [], metadata: null };
  return call.body ?? {};
}

it('creates a MySQL source, has the platform pin the permit and saves the binding with those addresses and the chosen encryption', async () => {
  const { platform, calls } = service(sourceReply);
  const intent = new IntegrationConfigurationService(platform).sourceIntent(databaseFields({ tls: 'disable' }));
  const receipt = await intent.confirm();
  expect(calls.map(call => call.method + ' ' + call.path)).toEqual(['POST /v1/data-sources', 'PUT /v1/data-sources/' + sourceId + '/network-permit', 'POST /v1/data-sources/' + sourceId + '/bindings']);
  expect(calls[0].body).toMatchObject({ name: '商城库', kind: 'mysql' });
  expect(calls[1].body).toEqual({ host: 'db.internal', port: 3306, database: 'shop' });
  const binding = calls[2].body!;
  expect(binding).toMatchObject({ kind: 'mysql', host: 'db.internal', port: 3306, database: 'shop', username: 'reader', credential_ref: credentialId, table_name: 'orders', columns: ['id', 'amount'], approved_addresses: ['10.0.0.5', '10.0.0.6'], tls: 'disable', operation: 'select' });
  expect(binding).not.toHaveProperty('schema_name');
  expect(receipt.permit?.addresses).toEqual(['10.0.0.5', '10.0.0.6']);
});

it('keeps typed addresses when the permit is not registered, omits tls for the verified default and rejects unknown modes', async () => {
  const { platform, calls } = service(sourceReply);
  const manual = databaseFields({ register_permit: 'false', approved_addresses: '192.0.2.4', tls: 'verify-full', kind: 'postgresql', schema_name: 'public' });
  await new IntegrationConfigurationService(platform).sourceIntent(manual).confirm();
  expect(calls.some(call => call.path.endsWith('/network-permit'))).toBe(false);
  expect(calls.at(-1)!.body).toMatchObject({ kind: 'postgresql', approved_addresses: ['192.0.2.4'], schema_name: 'public' });
  expect(calls.at(-1)!.body).not.toHaveProperty('tls');
  expect(() => new IntegrationConfigurationService(platform).sourceIntent(databaseFields({ tls: 'maybe' }))).toThrow('加密');
});

const restFields = (extra: Record<string, string>): Record<string, string> => ({ name: '订单接口', kind: 'rest', environment: 'TEST', configure_binding: 'true', origin: 'https://api.example.test:8443', path: '/v1/orders', method: 'GET', authentication: 'api_key', credential_ref: credentialId, register_permit: 'true', ...extra });
const OPENAPI = JSON.stringify({ openapi: '3.0.0', paths: { '/v1/orders': { get: {} } } });

it.each([['api_key', { api_key_name: 'X-Key', api_key_in: 'query' }], ['basic', {}], ['bearer', {}]])('saves a REST binding with %s authentication, a timeout and a pinned permit', async (authentication, extra) => {
  const { platform, calls } = service(call => (call.path.endsWith('/network-permit') ? { ...permit(['203.0.113.9']), host: 'api.example.test', port: 8443, database: null } : sourceReply(call)));
  await new IntegrationConfigurationService(platform).sourceIntent(restFields({ authentication, timeout_seconds: '60', ...extra }), OPENAPI).confirm();
  const permitCall = calls.find(call => call.path.endsWith('/network-permit'))!;
  expect(permitCall.body).toEqual({ host: 'api.example.test', port: 8443 });
  const binding = calls.find(call => call.path.endsWith('/bindings'))!.body!;
  expect(binding).toMatchObject({ kind: 'rest', authentication, credential_ref: credentialId, timeout_seconds: 60, approved_addresses: ['203.0.113.9'] });
  expect('api_key_name' in binding).toBe(authentication === 'api_key');
  if (authentication === 'api_key') expect(binding).toMatchObject({ api_key_name: 'X-Key', api_key_in: 'query' });
});

it('refuses a bad timeout, a bad key name and a key name without API key authentication before any write', () => {
  const { platform, calls } = service(sourceReply);
  for (const extra of [{ timeout_seconds: '4' }, { timeout_seconds: '121' }, { timeout_seconds: '3.5' }, { timeout_seconds: 'x' }, { api_key_name: 'bad name' }, { authentication: 'bearer', api_key_name: 'X-Key' }] as Record<string, string>[]) {
    expect(() => new IntegrationConfigurationService(platform).sourceIntent(restFields(extra), OPENAPI), JSON.stringify(extra)).toThrow();
  }
  expect(calls).toHaveLength(0);
});

// -- stored credentials and permits ---------------------------------------------------------------
const view = (extra: Record<string, unknown> = {}) => ({ id: credentialId, name: '口令', kind: 'bearer', source_id: null, revision: 1, masked: { token: '********' }, created_at: stamp, updated_at: stamp, ...extra });

it('creates, replaces and reveals credentials through the platform and never keeps plaintext in the view', async () => {
  const { platform, calls } = service(call => {
    if (call.path.endsWith('/reveal')) return { id: credentialId, kind: 'basic', revision: 2, secret: { username: 'svc', password: 'p@ss' } };
    if (call.method === 'PUT') return view({ revision: 2, name: '新名称' });
    return view({ source_id: call.body?.source_id ?? null, kind: call.body?.kind });
  });
  const api = platform.http.integrations;
  const created = await api.createCredential({ name: '口令', kind: 'bearer', secret: { token: 't0k' }, sourceId });
  expect(calls[0]).toMatchObject({ method: 'POST', path: '/v1/integration-credentials', body: { name: '口令', kind: 'bearer', secret: { token: 't0k' }, source_id: sourceId } });
  expect(created).toEqual({ id: credentialId, name: '口令', kind: 'bearer', sourceId, revision: 1, masked: { token: '********' } });
  expect(JSON.stringify(created)).not.toContain('t0k');
  const replaced = await api.replaceCredential(credentialId, { secret: { token: 'n3w' }, name: '新名称' });
  expect(calls[1]).toMatchObject({ method: 'PUT', path: '/v1/integration-credentials/' + credentialId, body: { secret: { token: 'n3w' }, name: '新名称' } });
  expect(replaced.revision).toBe(2);
  const revealed = await api.revealCredential(credentialId);
  expect(calls[2]).toMatchObject({ method: 'POST', path: '/v1/integration-credentials/' + credentialId + '/reveal' });
  expect(revealed).toEqual({ id: credentialId, kind: 'basic', revision: 2, secret: { username: 'svc', password: 'p@ss' } });
  const noSource = await api.createCredential({ name: 'x', kind: 'api_key', secret: { value: 'v', name: 'X-Key', in: 'header' } });
  expect(calls[3].body).not.toHaveProperty('source_id');
  expect(noSource.sourceId).toBeNull();
});

it('rejects malformed credential and permit responses', async () => {
  const bad = service(() => ({ id: credentialId, name: 'x', kind: 'bearer', revision: 1, masked: { token: 5 } }));
  await expect(bad.platform.http.integrations.createCredential({ name: 'x', kind: 'bearer', secret: { token: 't' } })).rejects.toThrow();
  const worse = service(() => ({ id: credentialId, kind: 'bearer', revision: 1, secret: { token: 5 } }));
  await expect(worse.platform.http.integrations.revealCredential(credentialId)).rejects.toThrow();
  const permitBad = service(() => ({ ...permit([]), addresses: [1] }));
  await expect(permitBad.platform.http.integrations.pinPermit(sourceId, { host: 'h', port: 1 })).rejects.toThrow();
});

it('pins, lists and re-resolves permits', async () => {
  const { platform, calls } = service(call => (call.method === 'GET' ? [permit(['10.0.0.5'])] : permit(['10.0.0.9'], 2)));
  const api = platform.http.integrations;
  expect((await api.permits(sourceId))[0]).toEqual({ id: permitId, sourceId, host: 'db.internal', port: 3306, database: 'shop', addresses: ['10.0.0.5'], revision: 1, resolvedAt: stamp });
  expect((await api.pinPermit(sourceId, { host: 'db.internal', port: 3306 })).revision).toBe(2);
  expect(calls[1].body).toEqual({ host: 'db.internal', port: 3306 });
  expect((await api.resolvePermit(sourceId, permitId)).addresses).toEqual(['10.0.0.9']);
  expect(calls[2]).toMatchObject({ method: 'POST', path: '/v1/data-sources/' + sourceId + '/network-permits/' + permitId + '/resolve' });
});

it('lists stored credentials with the operator ones and tells them apart', async () => {
  const { platform } = service(() => [{ id: credentialId, name: '页面凭据', kind: 'bearer', environment: 'TEST', available: true, stored: true }, { id: sourceId, name: '运维', kind: 'bearer', environment: 'TEST', available: true, stored: false }]);
  const rows = await platform.http.integrations.credentialReferences('bearer');
  expect(rows.map(row => [row.name, row.stored])).toEqual([['页面凭据', true], ['运维', false]]);
});

// -- error text -----------------------------------------------------------------------------------
it('explains every stable error code with a Chinese suggestion', () => {
  const codes = ['auth_failed', 'database_not_found', 'relation_not_found', 'permission_denied', 'network_unreachable', 'tls_failed', 'timeout', 'http_401', 'http_403', 'http_404', 'http_4xx', 'http_5xx', 'rate_limited', 'invalid_response', 'source_incomplete', 'pagination_stuck', 'time_field_missing', 'filter_field_restricted', 'destination_not_approved', 'credential_unavailable'];
  for (const code of codes) {
    expect(sourceErrorText[code], code).toMatch(/[\u4e00-\u9fa5]{6,}/);
    expect(jobFailure(code)).toBe(sourceErrorText[code]);
    expect(reasonText(code)).toBe(sourceErrorText[code]);
  }
  expect(sourceErrorLabel('auth_failed')).toContain('密码');
  expect(sourceErrorLabel('nope')).toBeUndefined();
  expect(sourceErrorLabel(null)).toBeUndefined();
  expect(jobFailure('unknown_code')).toBe('任务失败（unknown_code）');
});

it('explains a failed dataset job with the recorded field paths and exception type', () => {
  const detail = [{ exception: 'ValidationError', path: 'fields.3.enum_values', type: 'value_error', message: 'Value error, enum value length' }];
  expect(jobFailure('definition_invalid', detail)).toContain('字段定义无效');
  expect(jobFailure('definition_invalid', detail)).toContain('fields.3.enum_values：Value error, enum value length');
  expect(jobFailure('RuntimeError', [{ exception: 'RuntimeError' }])).toBe('任务失败（RuntimeError） 异常类型：RuntimeError');
  expect(jobFailure('auth_failed', [{ exception: 'CapabilityConflict' }])).toBe(sourceErrorText.auth_failed);
  expect(jobFailure(null)).toBe('任务失败');
});

it('shows the Chinese validation reason of a 422 from the data source pages and keeps other pages unchanged', async () => {
  const body = { detail: [{ type: 'value_error', loc: ['body', 'binding'], msg: 'Value error, TLS required unless every address is loopback or on a private network', input: { secret: 'never-shown' } }] };
  const answer = (status: number) => new HttpRepository('/api', async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));
  await expect(answer(422).request('/data-sources/' + sourceId + '/bindings', 'POST', {})).rejects.toThrow('普通 http 只允许用于本机或内网地址');
  await expect(answer(422).request('/data-sources/' + sourceId + '/bindings', 'POST', {})).rejects.not.toThrow('never-shown');
  await expect(answer(422).request('/people', 'POST', {})).rejects.toThrow('服务请求失败（422）');
  await expect(answer(500).request('/data-sources', 'POST', {})).rejects.toThrow('服务请求失败（500）');
  const unknown = new HttpRepository('/api', async () => new Response(JSON.stringify({ detail: [{ loc: ['body', 'columns', 0], msg: 'Value error, weird', type: 'x' }] }), { status: 422, headers: { 'Content-Type': 'application/json' } }));
  await expect(unknown.request('/data-sources/' + sourceId + '/bindings', 'POST', {})).rejects.toThrow('字段 columns.0 的取值不符合要求（weird）');
  expect(validationReasons({ detail: [] })).toBeUndefined();
  expect(validationReasons({ detail: [{ msg: 'private or platform database access prohibited', loc: [] }] })).toContain('平台自身');
});

import { bindingLabel, suggestedName } from './datasets';
it('labels a connection by host, database and table and offers the table comment as the dataset name', () => {
  expect(bindingLabel({ id: 'bbf7175e-0000', revision: 1, kind: 'mysql', host: 'abp-test-mysql', port: 3306, database: 'sales', table_name: 'orders' })).toBe('abp-test-mysql:3306 / sales / orders · 修订 1');
  expect(bindingLabel({ id: 'bbf7175e-0000', revision: 2, kind: 'rest', method: 'GET', origin: 'http://abp-test-rest:18777', path: '/v1/orders' })).toBe('GET http://abp-test-rest:18777/v1/orders · 修订 2');
  expect(bindingLabel({ id: 'bbf7175e-0000', revision: 3, kind: 'event' })).toBe('bbf7175e · 修订 3');
  const relations = [{ schema: 'sales', name: 'orders', comment: '销售订单' }, { schema: 'sales', name: 'products', comment: '' }];
  expect(suggestedName(relations, 'sales.orders')).toBe('销售订单');
  expect(suggestedName(relations, 'sales.products')).toBe('products');
  expect(suggestedName(relations, 'sales.missing')).toBe('');
});
