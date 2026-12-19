import { expect, it } from 'vitest';
import { applyDefaults, bindingDefaults } from './openapi-defaults';

const doc = (value: unknown) => JSON.stringify(value);

it('prefills server, the single operation and bearer security from an OpenAPI 3 document', () => {
  const found = bindingDefaults(doc({ openapi: '3.0.3', servers: [{ url: 'http://abp-test-rest:18777' }], paths: { '/v1/capped': { get: { security: [{ bearer: [] }] } } }, components: { securitySchemes: { bearer: { type: 'http', scheme: 'bearer' } } } }));
  expect(found).toMatchObject({ origin: 'http://abp-test-rest:18777', path: '/v1/capped', method: 'GET', authentication: 'bearer' });
  expect(found.operations).toEqual([{ path: '/v1/capped', method: 'GET' }]);
});

it('reads an API key with its name and place, basic security and the global security list', () => {
  const key = bindingDefaults(doc({ openapi: '3.0.0', servers: [{ url: 'https://api.example.test/v2/' }], security: [{ k: [] }], paths: { '/orders': { get: {} } }, components: { securitySchemes: { k: { type: 'apiKey', name: 'X-Key', in: 'query' } } } }));
  expect(key).toMatchObject({ origin: 'https://api.example.test', path: '/v2/orders', authentication: 'api_key', api_key_name: 'X-Key', api_key_in: 'query' });
  const basic = bindingDefaults(doc({ openapi: '3.0.0', servers: [{ url: 'https://a.test' }], paths: { '/o': { post: { security: [{ b: [] }] } } }, components: { securitySchemes: { b: { type: 'http', scheme: 'Basic' } } } }));
  expect(basic).toMatchObject({ method: 'POST', authentication: 'basic' });
});

it('converts Swagger 2 host, base path, schemes and security definitions', () => {
  const found = bindingDefaults(doc({ swagger: '2.0', host: 'api.example.test:8443', basePath: '/v1', schemes: ['http', 'https'], paths: { '/orders': { get: { security: [{ k: [] }] } } }, securityDefinitions: { k: { type: 'apiKey', name: 'X-API-Key', in: 'header' } } }));
  expect(found).toMatchObject({ origin: 'https://api.example.test:8443', path: '/v1/orders', method: 'GET', authentication: 'api_key', api_key_name: 'X-API-Key', api_key_in: 'header' });
  expect(bindingDefaults(doc({ swagger: '2.0', host: 'h.test', schemes: ['http'], paths: { '/a': { get: { security: [{ b: [] }] } } }, securityDefinitions: { b: { type: 'basic' } } }))).toMatchObject({ origin: 'http://h.test', authentication: 'basic' });
});

it('does not preselect among several operations, ignores relative or unsafe servers and bad documents', () => {
  const many = bindingDefaults(doc({ openapi: '3.0.0', servers: [{ url: '/relative' }], paths: { '/a': { get: {} }, '/b': { get: {}, post: {} } } }));
  expect(many.operations).toHaveLength(3);
  expect(many.path).toBeUndefined();
  expect(many.origin).toBeUndefined();
  expect(bindingDefaults(doc({ openapi: '3.0.0', servers: [{ url: 'https://u:p@x.test' }], paths: { '/a': { get: {} } } })).origin).toBeUndefined();
  expect(bindingDefaults('not a document: [')).toEqual({ operations: [] });
});

it('fills only empty fields and puts 30 in the timeout', () => {
  const defaults = bindingDefaults(doc({ openapi: '3.0.0', servers: [{ url: 'https://a.test' }], paths: { '/o': { get: {} } } }));
  expect(applyDefaults({ name: 'x', configure_binding: 'true' }, defaults)).toMatchObject({ origin: 'https://a.test', path: '/o', method: 'GET', timeout_seconds: '30' });
  expect(applyDefaults({ origin: 'https://mine.test', timeout_seconds: '60', method: 'POST' }, defaults)).toMatchObject({ origin: 'https://mine.test', timeout_seconds: '60', method: 'POST', path: '/o' });
});
