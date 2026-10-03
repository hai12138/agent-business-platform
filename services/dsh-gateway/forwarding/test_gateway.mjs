import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash, createHmac, randomUUID } from 'node:crypto';
import { once } from 'node:events';
import { mkdtemp, mkdir, writeFile, rm, rmdir } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { basename, dirname, join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import test from 'node:test';

const contextKey = '51'.repeat(32); // Synthetic keys for isolated loopback tests.
const forwardKey = '52'.repeat(32);
const contract = 'platform-dsh-gateway/1';
function request(mode = 'query') {
  return { contract_version: '1', execution_id: randomUUID(), capability_id: `test.${mode}`,
    capability_version: '1', mode, tool: `platform_${mode}`, principal_ref: randomUUID(),
    context: { request_id: randomUUID(), trace_id: randomUUID(), decision_ref: randomUUID(), environment: 'TEST' },
    input: { invocation_ref: randomUUID() }, idempotency_key: randomUUID(), timeout_ms: 3000 };
}
async function fixture(handler, { callbackTimeoutMs = 2000 } = {}) {
  const directory = await mkdtemp(join(tmpdir(), 'dsh-http-test-'));
  const callback = createServer(handler);
  callback.listen(0, '127.0.0.1');
  await once(callback, 'listening');
  const config = join(directory, 'configuration.json');
  await writeFile(config, JSON.stringify({ bindings: ['query', 'action'].map(mode => ({
    capability_id: `test.${mode}`, capability_version: '1', mode, tool: `platform_${mode}`,
  })), platform_callback_url: `http://127.0.0.1:${callback.address().port}/internal/agent-invocations/execute`,
  callback_timeout_ms: callbackTimeoutMs }));
  const children = [];
  async function start() {
    const child = spawn(process.execPath, [process.env.DSH_FORWARD_GATEWAY, '0', config, join(directory, 'state')], {
      windowsHide: true, cwd: directory, stdio: ['ignore', 'pipe', 'pipe'],
      env: { SystemRoot: process.env.SystemRoot ?? '', TEMP: process.env.TEMP ?? '',
        DSH_GATEWAY_CONTEXT_KEY: contextKey, DSH_PLATFORM_FORWARD_KEY: forwardKey },
    });
    children.push(child);
    const ready = await Promise.race([
      once(createInterface({ input: child.stdout }), 'line').then(([line]) => JSON.parse(line)),
      once(child, 'exit').then(() => { throw Error('gateway_not_ready'); }),
    ]);
    return { child, url: `http://127.0.0.1:${ready.port}` };
  }
  return { start, stateDirectory: join(directory, 'state'), async close() {
    for (const child of children) if (child.exitCode === null && child.signalCode === null) {
      child.kill(); await once(child, 'exit');
    }
    callback.closeAllConnections(); callback.close(); await once(callback, 'close');
    const owned = resolve(directory);
    assert.equal(dirname(owned), resolve(tmpdir()));
    assert.ok(basename(owned).startsWith('dsh-http-test-'));
    await rm(owned, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  } };
}
function signed(method, path, body, timestamp = String(Math.floor(Date.now() / 1000))) {
  const canonical = `${timestamp}\n${method}\n${path}\n${createHash('sha256').update(body).digest('hex')}`;
  return { 'content-type': 'application/json', 'X-Context-Timestamp': timestamp,
    'X-Context-Signature': createHmac('sha256', Buffer.from(contextKey, 'hex')).update(canonical).digest('hex') };
}
async function post(gateway, path, value) {
  const body = JSON.stringify(value);
  return await fetch(gateway.url + path, { method: 'POST', body, headers: signed('POST', path, body) });
}
function events(text) {
  return text.trim().split('\n\n').map(frame => {
    const [label, data] = frame.split('\n');
    const event = JSON.parse(data.slice(6));
    assert.equal(label, `event: ${event.event}`);
    return event;
  });
}
async function reply(request, response, state = 'pending') {
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const body = JSON.parse(Buffer.concat(chunks));
  const mode = request.headers['x-platform-invocation-mode'];
  response.writeHead(200, { 'content-type': 'application/json' });
  response.end(JSON.stringify({ contract: 'platform-agent-invocation/1', ...body,
    execution_id: request.headers['x-platform-execution-id'], trace_id: request.headers['x-platform-trace-id'],
    mode, result_ref: randomUUID(), result: mode === 'query' ? { kind: 'query', data: { items: [] } }
      : { kind: 'action', command_ref: randomUUID(), state } }));
}

test('standalone artifact exposes correlated lifecycle SSE and replays its durable receipt after restart', async () => {
  let forwarded = 0;
  const setup = await fixture(async (request, response) => { forwarded++; await reply(request, response); });
  try {
    const gateway = await setup.start();
    const health = await (await fetch(gateway.url + '/health')).json();
    assert.equal(health.gateway_version, '1.1.0');
    assert.equal(health.streaming, 'lifecycle');
    const value = request();
    const response = await post(gateway, '/v1/executions', value);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get('content-type'), 'text/event-stream');
    const observed = events(await response.text());
    assert.deepEqual(observed.map(event => event.event), ['accepted', 'running', 'completed']);
    for (const [index, event] of observed.entries()) {
      assert.equal(event.contract, contract);
      assert.equal(event.sequence, index + 1);
      assert.equal(event.execution_id, value.execution_id);
      assert.equal(event.trace_id, value.context.trace_id);
    }
    assert.equal(observed[2].result.status, 'success');
    assert.equal(observed[2].result.data.invocation_ref, value.input.invocation_ref);
    assert.deepEqual(observed[2].result.data.result, { kind: 'query', data: { items: [] } });
    gateway.child.kill(); await once(gateway.child, 'exit');
    const restarted = await setup.start();
    assert.deepEqual(events(await (await post(restarted, '/v1/executions', value)).text()), observed);
    assert.equal(forwarded, 1);
  } finally { await setup.close(); }
});

test('HTTP admission rejects untrusted context, extra tool authority and unbound capabilities', async () => {
  let forwarded = 0;
  const setup = await fixture(async (request, response) => { forwarded++; await reply(request, response); });
  try {
    const gateway = await setup.start();
    const value = request();
    const body = JSON.stringify(value);
    for (const headers of [
      { 'content-type': 'application/json' }, signed('POST', '/v1/executions', body, '1000000000'),
      signed('POST', '/other', body), signed('POST', '/v1/executions', body + ' '),
    ]) {
      const response = await fetch(gateway.url + '/v1/executions', { method: 'POST', body, headers });
      assert.equal(response.status, 401);
      assert.deepEqual(await response.json(), { contract, error: 'invalid_context' });
    }
    for (const malformed of [
      { ...value, actor: value.principal_ref }, { ...value, tool: 'conformance_query' },
      { ...value, tool: 'platform_action' }, { ...value, input: { ...value.input, fields: {} } },
      { ...value, input: { ...value.input, secret: 'must-not-escape' } },
      { ...value, input: { ...value.input, url: 'http://example.invalid' } },
      { ...value, context: { ...value.context, environment: 'PROD' } },
    ]) {
      const response = await post(gateway, '/v1/executions', malformed);
      assert.equal(response.status, 422);
      assert.deepEqual(await response.json(), { contract, error: 'malformed_request' });
    }
    const unbound = await post(gateway, '/v1/executions', { ...value, capability_version: '2' });
    assert.equal(unbound.status, 403);
    assert.deepEqual(await unbound.json(), { contract, error: 'unbound_capability' });
    assert.equal(forwarded, 0);
  } finally { await setup.close(); }
});

test('Action exact replay preserves pending receipt while changed bytes and duplicate keys fail closed', async () => {
  let forwarded = 0;
  const setup = await fixture(async (request, response) => { forwarded++; await reply(request, response); });
  try {
    const gateway = await setup.start();
    const value = request('action');
    const initial = events(await (await post(gateway, '/v1/executions', value)).text());
    assert.equal(initial.at(-1).result.data.result.state, 'pending');
    assert.equal(initial.at(-1).result.data.result.kind, 'action');
    assert.deepEqual(events(await (await post(gateway, '/v1/executions', value)).text()), initial);
    const conflict = await post(gateway, '/v1/executions', { ...value, input: { invocation_ref: randomUUID() } });
    assert.equal(conflict.status, 409);
    assert.deepEqual(await conflict.json(), { contract, error: 'execution_conflict' });
    const duplicate = await post(gateway, '/v1/executions', { ...value, execution_id: randomUUID() });
    assert.equal(duplicate.status, 409);
    assert.deepEqual(await duplicate.json(), { contract, error: 'idempotency_conflict' });
    assert.equal(forwarded, 1);
  } finally { await setup.close(); }
});

test('a failed terminal journal write cannot replay an uncommitted receipt or retain an active worker', async () => {
  let forwarded = 0;
  const value = request('action');
  const setup = await fixture(async (request, response) => {
    forwarded++;
    // Fail the filesystem boundary only after the real worker has forwarded the Action.
    await mkdir(join(setup.stateDirectory, `${value.execution_id}.json.next`));
    await reply(request, response);
  });
  try {
    const gateway = await setup.start();
    const initial = events(await (await post(gateway, '/v1/executions', value)).text());
    assert.deepEqual(initial.map(event => event.event), ['accepted', 'running']);
    const retry = await post(gateway, '/v1/executions', value);
    assert.equal(retry.status, 409);
    assert.deepEqual(await retry.json(), { contract, error: 'execution_running' });
    assert.equal((await (await fetch(gateway.url + '/health')).json()).active_executions, 0);
    gateway.child.kill('SIGKILL'); await once(gateway.child, 'exit');
    await rmdir(join(setup.stateDirectory, `${value.execution_id}.json.next`));
    const restarted = await setup.start();
    const recovered = events(await (await post(restarted, '/v1/executions', value)).text());
    assert.equal(recovered.at(-1).result.status, 'unknown');
    assert.equal(recovered.at(-1).result.error.code, 'interrupted_execution');
    assert.equal(recovered.at(-1).result.outcome_unknown, true);
    assert.equal(recovered.at(-1).result.data, null);
    assert.equal(forwarded, 1);
  } finally { await setup.close(); }
});

test('interrupted Action recovers unknown without callback replay', async () => {
  let forwarded = 0;
  let accepted;
  const arrived = new Promise(resolve => { accepted = resolve; });
  const setup = await fixture(async request => {
    for await (const _chunk of request) { /* consume request without replying */ }
    forwarded++; accepted();
  });
  try {
    const gateway = await setup.start();
    const value = request('action');
    const response = await post(gateway, '/v1/executions', value);
    const interrupted = response.text().catch(() => 'interrupted');
    await arrived;
    const concurrent = await post(gateway, '/v1/executions', value);
    assert.equal(concurrent.status, 409);
    assert.deepEqual(await concurrent.json(), { contract, error: 'execution_running' });
    gateway.child.kill('SIGKILL'); await once(gateway.child, 'exit');
    await interrupted;
    const restarted = await setup.start();
    const recovered = events(await (await post(restarted, '/v1/executions', value)).text());
    assert.equal(recovered.at(-1).result.status, 'unknown');
    assert.equal(recovered.at(-1).result.error.code, 'interrupted_execution');
    assert.equal(recovered.at(-1).result.outcome_unknown, true);
    assert.equal(recovered.at(-1).result.data, null);
    assert.equal(forwarded, 1);
  } finally { await setup.close(); }
});

for (const mode of ['soft', 'hard']) test(`${mode} cancellation is context-bound and cannot erase an Action outcome`, async () => {
  let accepted;
  const arrived = new Promise(resolve => { accepted = resolve; });
  const setup = await fixture(async request => {
    for await (const _chunk of request) { /* consume request without replying */ }
    accepted();
  });
  try {
    const gateway = await setup.start();
    const value = request('action');
    const response = await post(gateway, '/v1/executions', value);
    const completion = response.text();
    await arrived;
    const path = `/v1/executions/${value.execution_id}/cancel`;
    const cancellation = { principal_ref: value.principal_ref, trace_id: value.context.trace_id, mode };
    const refused = await post(gateway, path, { ...cancellation, principal_ref: randomUUID() });
    assert.equal(refused.status, 403);
    const accepted = await post(gateway, path, cancellation);
    assert.equal(accepted.status, 202);
    const observed = events(await completion);
    assert.equal(observed.at(-1).result.status, 'cancelled');
    assert.equal(observed.at(-1).result.error.code, `${mode}_cancelled`);
    assert.equal(observed.at(-1).result.outcome_unknown, true);
    assert.equal((await (await fetch(gateway.url + '/health')).json()).active_executions, 0);
    assert.deepEqual(await (await post(gateway, path, cancellation)).json(), { contract, state: 'terminal' });
  } finally { await setup.close(); }
});

test('execution deadline terminates the worker while callback timeout remains a distinct unknown outcome', async () => {
  for (const boundary of ['runtime', 'callback']) {
    let admitted;
    let forwarded = 0;
    const arrived = new Promise(resolve => { admitted = resolve; });
    const setup = await fixture(async request => {
      for await (const _chunk of request) { /* consume request without replying */ }
      forwarded++;
      admitted();
    }, { callbackTimeoutMs: boundary === 'callback' ? 80 : 10000 });
    try {
      const gateway = await setup.start();
      // Unknown requires an admitted callback, not an assumption about worker startup speed.
      const value = { ...request('action'), timeout_ms: boundary === 'runtime' ? 3000 : 10000 };
      const response = await post(gateway, '/v1/executions', value);
      const completion = response.text().then(events);
      await Promise.race([
        arrived,
        completion.then(() => { assert.fail('execution terminated before callback admission'); }),
      ]);
      assert.equal(forwarded, 1);
      const observed = await completion;
      assert.equal(observed.at(-1).result.status, boundary === 'runtime' ? 'timeout' : 'unknown');
      assert.equal(observed.at(-1).result.error.code, boundary === 'runtime' ? 'runtime_timeout' : 'platform_forward_timeout');
      assert.equal(observed.at(-1).result.outcome_unknown, true);
      assert.equal((await (await fetch(gateway.url + '/health')).json()).active_executions, 0);
      assert.deepEqual(events(await (await post(gateway, '/v1/executions', value)).text()), observed);
      assert.equal(forwarded, 1);
    } finally { await setup.close(); }
  }
});

test('request size and active-process bounds reject excess work without dispatch', async () => {
  let forwarded = 0;
  const setup = await fixture(async request => {
    for await (const _chunk of request) { /* consume request without replying */ }
    forwarded++;
  }, { callbackTimeoutMs: 10000 });
  try {
    const gateway = await setup.start();
    const tooLarge = await post(gateway, '/v1/executions', { ...request(), extra: 'x'.repeat(65536) });
    assert.equal(tooLarge.status, 413);
    assert.deepEqual(await tooLarge.json(), { contract, error: 'request_too_large' });
    const pending = [];
    for (let index = 0; index < 8; index++) {
      const response = await post(gateway, '/v1/executions', { ...request(), timeout_ms: 30000 });
      assert.equal(response.status, 200);
      pending.push(response.text().catch(() => 'stopped'));
    }
    const exceeded = await post(gateway, '/v1/executions', request());
    assert.equal(exceeded.status, 503);
    assert.deepEqual(await exceeded.json(), { contract, error: 'capacity_reached' });
    assert.ok(forwarded <= 8);
    gateway.child.kill('SIGKILL'); await once(gateway.child, 'exit');
    await Promise.all(pending);
  } finally { await setup.close(); }
});
