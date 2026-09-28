import assert from 'node:assert/strict';
import { createHash, createHmac } from 'node:crypto';
import { createServer } from 'node:http';
import { once } from 'node:events';
import test from 'node:test';
import { PlatformForwardingTransport } from './src/transport.mjs';

const ids = {
  invocation_ref: '20000000-0000-4000-8000-000000000001',
  execution_id: '20000000-0000-4000-8000-000000000002',
  trace_id: '20000000-0000-4000-8000-000000000003',
};
const key = Buffer.from('42'.repeat(32), 'hex'); // Synthetic transport fixture, not a credential.
const path = '/internal/agent-invocations/execute';
const resultRef = '20000000-0000-4000-8000-000000000004';
const actionReply = { contract: 'platform-agent-invocation/1', ...ids,
  mode: 'action', result_ref: resultRef, result: { kind: 'action',
    command_ref: '20000000-0000-4000-8000-000000000005', state: 'pending' } };

async function platform(handler) {
  const server = createServer(handler);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return {
    endpoint: `http://127.0.0.1:${server.address().port}${path}`,
    async close() { server.closeAllConnections(); server.close(); await once(server, 'close'); },
  };
}

test('query forwarding signs only the stored invocation and returns its correlated result', async () => {
  let observed;
  const callback = await platform(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const body = Buffer.concat(chunks);
    const timestamp = request.headers['x-platform-forward-timestamp'];
    const canonical = `platform-dsh-forward/1\n${timestamp}\nPOST\n${path}\n${ids.execution_id}\n${ids.trace_id}\nquery\n${createHash('sha256').update(body).digest('hex')}`;
    observed = {
      body: JSON.parse(body), method: request.method, path: request.url,
      execution: request.headers['x-platform-execution-id'],
      trace: request.headers['x-platform-trace-id'],
      mode: request.headers['x-platform-invocation-mode'],
      signatureValid: request.headers['x-platform-forward-signature'] ===
        createHmac('sha256', key).update(canonical).digest('hex'),
      fresh: /^\d{10}$/.test(timestamp) && Math.abs(Date.now() / 1000 - Number(timestamp)) <= 30,
    };
    response.writeHead(200, { 'content-type': 'application/json' });
    response.end(JSON.stringify({ contract: 'platform-agent-invocation/1', ...ids,
      mode: 'query', result_ref: resultRef, result: { kind: 'query', data: { items: [] } } }));
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key });
    const result = await transport.execute({ ...ids, mode: 'query' });
    assert.deepEqual(result, { contract: 'platform-agent-invocation/1', ...ids,
      mode: 'query', result_ref: resultRef, result: { kind: 'query', data: { items: [] } } });
    assert.deepEqual(observed, { body: { invocation_ref: ids.invocation_ref }, method: 'POST',
      path, execution: ids.execution_id, trace: ids.trace_id, mode: 'query',
      signatureValid: true, fresh: true });
  } finally { await callback.close(); }
});

test('an accepted Action receipt remains pending, not business completion', async () => {
  const callback = await platform((_request, response) => {
    response.writeHead(200, { 'content-type': 'application/json' });
    response.end(JSON.stringify(actionReply));
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key });
    assert.deepEqual(await transport.execute({ ...ids, mode: 'action' }), actionReply);
  } finally { await callback.close(); }
});

for (const [name, bad] of [
  ['invocation', { ...actionReply, invocation_ref: resultRef }],
  ['execution', { ...actionReply, execution_id: resultRef }],
  ['trace', { ...actionReply, trace_id: resultRef }],
  ['mode', { ...actionReply, mode: 'query' }],
  ['contract', { ...actionReply, contract: 'platform-agent-invocation/2' }],
  ['result reference', { ...actionReply, result_ref: null }],
  ['command reference', { ...actionReply, result: { ...actionReply.result, command_ref: 'not-uuid' } }],
  ['invented state', { ...actionReply, result: { ...actionReply.result, state: 'approved' } }],
  ['unknown envelope field', { ...actionReply, actor: 'must-not-escape' }],
  ['unknown result field', { ...actionReply, result: { ...actionReply.result, secret: 'must-not-escape' } }],
]) test(`Action rejects ${name} mismatch without claiming safe replay`, async () => {
  const callback = await platform((_request, response) => {
    response.writeHead(200, { 'content-type': 'application/json' });
    response.end(JSON.stringify(bad));
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key });
    await assert.rejects(transport.execute({ ...ids, mode: 'action' }), error =>
      error.code === 'platform_forward_protocol_error' && error.outcome_unknown === true &&
      !String(error).includes('must-not-escape'));
  } finally { await callback.close(); }
});

test('redirects cannot move an invocation to another endpoint', async () => {
  let destinationVisited = false;
  const destination = await platform((_request, response) => {
    destinationVisited = true;
    response.end();
  });
  const callback = await platform((_request, response) => {
    response.writeHead(307, { location: destination.endpoint });
    response.end();
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key });
    await assert.rejects(transport.execute({ ...ids, mode: 'action' }), error =>
      error.code === 'platform_forward_rejected' && error.outcome_unknown === true);
    assert.equal(destinationVisited, false);
  } finally { await callback.close(); await destination.close(); }
});

test('a timed-out Action is unknown and is never automatically retried', async () => {
  const received = [];
  const callback = await platform(async request => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    received.push(JSON.parse(Buffer.concat(chunks)));
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key, timeoutMs: 50 });
    await assert.rejects(transport.execute({ ...ids, mode: 'action' }), error =>
      error.code === 'platform_forward_timeout' && error.outcome_unknown === true);
    assert.deepEqual(received, [{ invocation_ref: ids.invocation_ref }]);
  } finally { await callback.close(); }
});

test('forwarding accepts only the fixed loopback callback and closed reference input', async () => {
  for (const endpoint of [
    'not a URL',
    `https://127.0.0.1:8000${path}`, `http://localhost:8000${path}`,
    `http://example.invalid:8000${path}`, 'http://127.0.0.1:8000/other',
    `http://127.0.0.1:8000${path}?actor=x`, `http://user:pass@127.0.0.1:8000${path}`,
  ]) assert.throws(() => new PlatformForwardingTransport({ endpoint, key }), error =>
    error.code === 'invalid_forwarding_configuration');
  const transport = new PlatformForwardingTransport({ endpoint: `http://127.0.0.1:1${path}`, key });
  for (const extra of [{ actor: 'x' }, { fields: {} }, { url: path }, { secret: 'x' }])
    await assert.rejects(transport.execute({ ...ids, mode: 'query', ...extra }), error =>
      error.code === 'invalid_forwarding_input' && error.outcome_unknown === false);
});

for (const body of ['not-json', JSON.stringify({ ...actionReply, result: { ...actionReply.result,
  extra: 'x'.repeat(65536) } })]) test('malformed or oversized callback output never leaks or permits Action replay', async () => {
  const callback = await platform((_request, response) => {
    response.writeHead(200, { 'content-type': 'application/json' }); response.end(body);
  });
  try {
    const transport = new PlatformForwardingTransport({ endpoint: callback.endpoint, key });
    await assert.rejects(transport.execute({ ...ids, mode: 'action' }), error =>
      error.code === 'platform_forward_protocol_error' && error.outcome_unknown === true);
  } finally { await callback.close(); }
});
