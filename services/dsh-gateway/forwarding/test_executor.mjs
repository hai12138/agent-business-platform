import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import test from 'node:test';
import { PlatformToolExecutor } from './src/executor.mjs';
import { PlatformForwardingTransport } from './src/transport.mjs';

const invocation = { invocation_ref: '30000000-0000-4000-8000-000000000001',
  execution_id: '30000000-0000-4000-8000-000000000002',
  trace_id: '30000000-0000-4000-8000-000000000003', mode: 'query' };
const expected = { contract: 'platform-agent-invocation/1', ...invocation,
  result_ref: '30000000-0000-4000-8000-000000000004',
  result: { kind: 'query', data: { items: [{ label: 'visible result' }] } } };

test('actual DSH platform_query resolves only the stored reference through parent HTTP forwarding', async () => {
  const observed = [];
  const callback = createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    observed.push({ body: JSON.parse(Buffer.concat(chunks)), mode: request.headers['x-platform-invocation-mode'] });
    response.writeHead(200, { 'content-type': 'application/json' });
    response.end(JSON.stringify(expected));
  });
  callback.listen(0, '127.0.0.1');
  await once(callback, 'listening');
  try {
    const transport = new PlatformForwardingTransport({
      endpoint: `http://127.0.0.1:${callback.address().port}/internal/agent-invocations/execute`,
      key: Buffer.from('42'.repeat(32), 'hex'),
    });
    const executor = new PlatformToolExecutor({ workerPath: process.env.DSH_FORWARD_WORKER, transport });
    const events = [];
    const result = await executor.execute(invocation, { onEvent: event => events.push(event) });
    assert.deepEqual(result, expected);
    assert.deepEqual(observed, [{ body: { invocation_ref: invocation.invocation_ref }, mode: 'query' }]);
    assert.deepEqual(events, ['running']);
  } finally {
    callback.closeAllConnections(); callback.close(); await once(callback, 'close');
  }
});

test('actual DSH platform_action preserves an asynchronous Command receipt', async () => {
  const action = { ...invocation, mode: 'action' };
  const receipt = { ...expected, mode: 'action', result: { kind: 'action',
    command_ref: '30000000-0000-4000-8000-000000000005', state: 'pending' } };
  const callback = createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    assert.deepEqual(JSON.parse(Buffer.concat(chunks)), { invocation_ref: invocation.invocation_ref });
    assert.equal(request.headers['x-platform-invocation-mode'], 'action');
    response.writeHead(200, { 'content-type': 'application/json' });
    response.end(JSON.stringify(receipt));
  });
  callback.listen(0, '127.0.0.1');
  await once(callback, 'listening');
  try {
    const transport = new PlatformForwardingTransport({
      endpoint: `http://127.0.0.1:${callback.address().port}/internal/agent-invocations/execute`,
      key: Buffer.from('42'.repeat(32), 'hex'),
    });
    const executor = new PlatformToolExecutor({ workerPath: process.env.DSH_FORWARD_WORKER, transport });
    assert.deepEqual(await executor.execute(action), receipt);
    for (const extra of [{ tool: 'platform_query' }, { actor: invocation.execution_id }, { fields: {} }])
      await assert.rejects(executor.execute({ ...action, ...extra }), error =>
        error.code === 'invalid_forwarding_input' && error.outcome_unknown === false);
  } finally {
    callback.closeAllConnections(); callback.close(); await once(callback, 'close');
  }
});

for (const mode of ['query', 'action']) test(`cancelling forwarded ${mode} preserves outcome uncertainty`, async () => {
  const received = [];
  let accepted;
  const arrived = new Promise(resolve => { accepted = resolve; });
  const callback = createServer(async request => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    received.push(JSON.parse(Buffer.concat(chunks)));
    accepted(); // Intentionally no reply: the callback may have accepted an Action.
  });
  callback.listen(0, '127.0.0.1');
  await once(callback, 'listening');
  try {
    const transport = new PlatformForwardingTransport({
      endpoint: `http://127.0.0.1:${callback.address().port}/internal/agent-invocations/execute`,
      key: Buffer.from('42'.repeat(32), 'hex'),
    });
    const executor = new PlatformToolExecutor({ workerPath: process.env.DSH_FORWARD_WORKER, transport });
    const controller = new AbortController();
    const pending = executor.execute({ ...invocation, mode }, { signal: controller.signal });
    const rejected = assert.rejects(pending, error => error.code === 'platform_forward_cancelled' &&
      error.outcome_unknown === (mode === 'action'));
    await arrived;
    controller.abort();
    await rejected;
    assert.deepEqual(received, [{ invocation_ref: invocation.invocation_ref }]);
    await assert.rejects(executor.execute({ ...invocation, mode }, { signal: controller.signal }), error =>
      error.code === 'platform_forward_cancelled' && error.outcome_unknown === false);
    assert.equal(received.length, 1);
  } finally {
    callback.closeAllConnections(); callback.close(); await once(callback, 'close');
  }
});
