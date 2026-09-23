import { createServer } from 'node:http';
import { fork } from 'node:child_process';
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { readFileSync, mkdirSync, readdirSync, writeFileSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { contract, keys, validRequest } from './wire.mjs';

const hash = value => createHash('sha256').update(value).digest('hex');
const root = new URL('./', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('contents.sha256.json', root)));
for (const [name, digest] of Object.entries(manifest)) {
  if (name.includes('..') || name.startsWith('/') || name.includes('\\') ||
      hash(readFileSync(new URL(name, root))) !== digest) throw Error('artifact_integrity_failure');
}
if (process.version !== 'v24.13.0') throw Error('runtime_version_mismatch');
const provenance = JSON.parse(readFileSync(new URL('provenance.json', root)));
const runtime = { contract, gateway_version: '1.0.0', dsh_version: provenance.dsh_version,
  dsh_commit: provenance.source_commit, runtime: process.version, streaming: 'lifecycle',
  payload_sha256: hash(readFileSync(new URL('contents.sha256.json', root))) };
const keyText = process.env.DSH_GATEWAY_CONTEXT_KEY;
if (!/^[0-9a-f]{64}$/.test(keyText ?? '')) throw Error('context_key_required');
const key = Buffer.from(keyText, 'hex');
const port = Number(process.argv[2]);
if (!Number.isInteger(port) || port < 0 || port > 65535 || !process.argv[3] || !process.argv[4])
  throw Error('usage: gateway.mjs PORT BINDINGS_JSON STATE_DIRECTORY');
const configuration = JSON.parse(readFileSync(process.argv[3], 'utf8'));
if (!keys(configuration, ['bindings']) || !Array.isArray(configuration.bindings) ||
    configuration.bindings.length > 100) throw Error('invalid_bindings');
const bindings = new Map();
for (const binding of configuration.bindings) {
  if (!keys(binding, ['capability_id', 'capability_version', 'mode', 'tool']) ||
      !['query', 'action'].includes(binding.mode) || binding.tool !== `conformance_${binding.mode}` ||
      typeof binding.capability_id !== 'string' || typeof binding.capability_version !== 'string')
    throw Error('invalid_binding');
  const id = `${binding.capability_id}@${binding.capability_version}`;
  if (bindings.has(id)) throw Error('duplicate_binding');
  bindings.set(id, binding);
}
const stateDirectory = process.argv[4];
mkdirSync(stateDirectory, { recursive: true });
const records = new Map();
const active = new Map();
function save(record, first = false) {
  const destination = join(stateDirectory, `${record.id}.json`);
  const body = JSON.stringify(record);
  if (first) writeFileSync(destination, body, { flag: 'wx', mode: 0o600, flush: true });
  else { writeFileSync(destination + '.next', body, { mode: 0o600, flush: true }); renameSync(destination + '.next', destination); }
}
for (const name of readdirSync(stateDirectory)) {
  if (!/^[0-9a-f-]{36}\.json$/i.test(name)) continue;
  const record = JSON.parse(readFileSync(join(stateDirectory, name), 'utf8'));
  if (!record.result) {
    record.result = result('unknown', 'interrupted_execution', null, record.mode === 'action');
    if (!record.events.length) record.events.push({ contract, event: 'accepted', sequence: 1,
      execution_id: record.id, trace_id: record.trace });
    record.events.push({ contract, event: 'completed', sequence: record.events.length + 1,
      execution_id: record.id, trace_id: record.trace, result: record.result });
    save(record);
  }
  records.set(record.id, record);
}
function result(status, code = null, data = null, unknown = false) {
  return { status, data, error: code === null ? null : { code, retryable: false },
    outcome_unknown: unknown, runtime };
}
function json(response, status, code) {
  response.writeHead(status, { 'content-type': 'application/json' });
  response.end(JSON.stringify({ contract, error: code }));
}
function authenticate(request, body) {
  const timestamp = request.headers['x-context-timestamp'];
  const supplied = request.headers['x-context-signature'];
  if (typeof timestamp !== 'string' || !/^\d{10}$/.test(timestamp) ||
      Math.abs(Date.now() / 1000 - Number(timestamp)) > 30 ||
      typeof supplied !== 'string' || !/^[0-9a-f]{64}$/.test(supplied)) return false;
  const signed = `${timestamp}\n${request.method}\n${request.url}\n${hash(body)}`;
  return timingSafeEqual(Buffer.from(supplied, 'hex'), createHmac('sha256', key).update(signed).digest());
}
function send(response, value) {
  if (!response.destroyed) response.write(`event: ${value.event}\ndata: ${JSON.stringify(value)}\n\n`);
}
function stream(response, request, record) {
  response.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-store',
    'x-accel-buffering': 'no' });
  for (const event of record.events) send(response, event);
  if (record.result) { response.end(); return; }
  active.get(request.execution_id).response = response;
}
const server = createServer(async (request, response) => {
  try {
    if (request.method === 'GET' && request.url === '/health') {
      response.writeHead(200, { 'content-type': 'application/json' });
      response.end(JSON.stringify({ status: 'ok', ...runtime, active_executions: active.size })); return;
    }
    const cancellation = /^\/v1\/executions\/([0-9a-f-]{36})\/cancel$/i.exec(request.url ?? '');
    if (request.method !== 'POST' || (request.url !== '/v1/executions' && !cancellation)) {
      json(response, 404, 'not_found'); return;
    }
    let size = 0; const chunks = [];
    for await (const chunk of request) {
      size += chunk.length;
      if (size > 65536) { json(response, 413, 'request_too_large'); return; }
      chunks.push(chunk);
    }
    const body = Buffer.concat(chunks);
    if (!authenticate(request, body)) { json(response, 401, 'invalid_context'); return; }
    let value;
    try { value = JSON.parse(body); } catch { json(response, 422, 'malformed_request'); return; }
    if (cancellation) {
      const record = records.get(cancellation[1]);
      if (!keys(value, ['principal_ref', 'trace_id', 'mode']) || !['soft', 'hard'].includes(value.mode)) {
        json(response, 422, 'malformed_request'); return;
      }
      if (!record || record.principal !== value.principal_ref || record.trace !== value.trace_id) {
        json(response, 403, 'execution_context_mismatch'); return;
      }
      const execution = active.get(record.id);
      if (execution) {
        if (value.mode === 'hard') {
          execution.termination = result('cancelled', 'hard_cancelled', null, record.mode === 'action');
          execution.child.kill('SIGKILL');
        } else if (execution.child.connected) execution.child.send({ type: 'cancel' });
      }
      response.writeHead(202, { 'content-type': 'application/json' });
      response.end(JSON.stringify({ contract, state: execution ? 'requested' : 'terminal' })); return;
    }
    if (!validRequest(value)) { json(response, 422, 'malformed_request'); return; }
    const binding = bindings.get(`${value.capability_id}@${value.capability_version}`);
    if (!binding || binding.mode !== value.mode || binding.tool !== value.tool) {
      json(response, 403, 'unbound_capability'); return;
    }
    const fingerprint = hash(body);
    const prior = records.get(value.execution_id);
    if (prior) {
      if (prior.fingerprint !== fingerprint) { json(response, 409, 'execution_conflict'); return; }
      if (!prior.result) { json(response, 409, 'execution_running'); return; }
      stream(response, value, prior); return;
    }
    if (active.size >= 8 || records.size >= 1000) { json(response, 503, 'capacity_reached'); return; }
    const idempotency = JSON.stringify([value.principal_ref, value.capability_id,
      value.capability_version, value.mode, value.idempotency_key]);
    if (value.mode === 'action' && [...records.values()].some(item => item.idempotency === idempotency)) {
      json(response, 409, 'idempotency_conflict'); return;
    }
    const record = { id: value.execution_id, fingerprint, events: [], result: null,
      principal: value.principal_ref, trace: value.context.trace_id, mode: value.mode, idempotency };
    save(record, true); records.set(record.id, record);
    const child = fork(new URL('runtime/worker.mjs', root), [], { execArgv: [],
      env: { SystemRoot: process.env.SystemRoot ?? '', TEMP: process.env.TEMP ?? '' },
      stdio: ['ignore', 'ignore', 'ignore', 'ipc'], windowsHide: true });
    const execution = { child, record, response, sequence: 0, finished: false };
    active.set(record.id, execution);
    function emit(event, extra = {}) {
      const envelope = { contract, event, sequence: ++execution.sequence,
        execution_id: record.id, trace_id: value.context.trace_id, ...extra };
      record.events.push(envelope); save(record); send(response, envelope);
    }
    function finish(final) {
      if (execution.finished) return;
      execution.finished = true; clearTimeout(deadline);
      record.result = final; emit('completed', { result: final });
      active.delete(record.id); response.end();
    }
    const deadline = setTimeout(() => { execution.termination = result('timeout', 'runtime_timeout', null,
      value.mode === 'action'); child.kill('SIGKILL'); }, value.timeout_ms);
    child.on('error', () => finish(result('error', 'runtime_unavailable', null, value.mode === 'action')));
    child.on('message', message => {
      if (message.type === 'running') emit('running');
      else if (message.type === 'result') execution.final = message.aborted
        ? result('cancelled', 'soft_cancelled', null, value.mode === 'action')
        : message.ok ? result(message.value === null ? 'empty' : 'success', null, message.value)
          : result('error', 'tool_error', null, value.mode === 'action');
    });
    child.on('exit', () => finish(execution.termination ?? execution.final ??
      result('unknown', 'runtime_closed', null, value.mode === 'action')));
    stream(response, value, record);
    emit('accepted');
    child.send({ execution_id: value.execution_id, tool: value.tool, input: value.input,
      idempotency_key: value.idempotency_key });
  } catch { if (!response.headersSent) json(response, 500, 'gateway_error'); else response.end(); }
});
server.requestTimeout = 5000;
server.headersTimeout = 5000;
server.listen(port, '127.0.0.1', () => process.stdout.write(JSON.stringify({ port: server.address().port }) + '\n'));
function shutdown() {
  for (const execution of active.values()) execution.child.kill('SIGKILL');
  server.close();
}
process.on('SIGTERM', shutdown); process.on('SIGINT', shutdown);
