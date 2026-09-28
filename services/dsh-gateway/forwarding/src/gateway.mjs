import { createServer } from 'node:http';
import { createHash, createHmac, timingSafeEqual } from 'node:crypto';
import { readFileSync, mkdirSync, readdirSync, writeFileSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { contract, keys, uuid, validRequest } from './wire.mjs';
import { PlatformForwardingTransport } from './transport.mjs';
import { PlatformToolExecutor } from './executor.mjs';

const hash = value => createHash('sha256').update(value).digest('hex');
const root = new URL('./', import.meta.url);
const manifest = JSON.parse(readFileSync(new URL('contents.sha256.json', root)));
for (const [name, digest] of Object.entries(manifest)) {
  if (name.includes('..') || name.startsWith('/') || name.includes('\\') ||
      hash(readFileSync(new URL(name, root))) !== digest) throw Error('artifact_integrity_failure');
}
if (process.version !== 'v24.13.0') throw Error('runtime_version_mismatch');
const provenance = JSON.parse(readFileSync(new URL('provenance.json', root)));
if (provenance.gateway_version !== '1.1.0') throw Error('artifact_version_mismatch');
const runtime = { contract, gateway_version: '1.1.0', dsh_version: provenance.dsh_version,
  dsh_commit: provenance.source_commit, runtime: process.version, streaming: 'lifecycle',
  payload_sha256: hash(readFileSync(new URL('contents.sha256.json', root))) };
const contextKeyText = process.env.DSH_GATEWAY_CONTEXT_KEY;
const forwardKeyText = process.env.DSH_PLATFORM_FORWARD_KEY;
if (!/^[0-9a-f]{64}$/.test(contextKeyText ?? '') || !/^[0-9a-f]{64}$/.test(forwardKeyText ?? '') ||
    contextKeyText === forwardKeyText) throw Error('distinct_transport_keys_required');
const contextKey = Buffer.from(contextKeyText, 'hex');
const port = Number(process.argv[2]);
if (!Number.isInteger(port) || port < 0 || port > 65535 || !process.argv[3] || !process.argv[4])
  throw Error('usage: gateway.mjs PORT CONFIGURATION_JSON STATE_DIRECTORY');
const configuration = JSON.parse(readFileSync(process.argv[3], 'utf8'));
if (!keys(configuration, ['bindings', 'platform_callback_url', 'callback_timeout_ms']) ||
    !Array.isArray(configuration.bindings) || configuration.bindings.length > 100)
  throw Error('invalid_configuration');
const transport = new PlatformForwardingTransport({ endpoint: configuration.platform_callback_url,
  key: Buffer.from(forwardKeyText, 'hex'), timeoutMs: configuration.callback_timeout_ms });
const bindings = new Map();
for (const binding of configuration.bindings) {
  if (!keys(binding, ['capability_id', 'capability_version', 'mode', 'tool']) ||
      !['query', 'action'].includes(binding.mode) || binding.tool !== `platform_${binding.mode}` ||
      typeof binding.capability_id !== 'string' || !/^[\w.:-]{1,200}$/.test(binding.capability_id) ||
      typeof binding.capability_version !== 'string' || !/^[\w.-]{1,50}$/.test(binding.capability_version))
    throw Error('invalid_binding');
  const id = `${binding.capability_id}@${binding.capability_version}`;
  if (bindings.has(id)) throw Error('duplicate_binding');
  bindings.set(id, binding);
}
const stateDirectory = process.argv[4];
mkdirSync(stateDirectory, { recursive: true });
const records = new Map();
const active = new Map();
function result(status, code = null, data = null, unknown = false) {
  return { status, data, error: code === null ? null : { code, retryable: false },
    outcome_unknown: unknown, runtime };
}
function save(record, first = false) {
  const destination = join(stateDirectory, `${record.id}.json`);
  const body = JSON.stringify(record);
  if (first) writeFileSync(destination, body, { flag: 'wx', mode: 0o600, flush: true });
  else { writeFileSync(destination + '.next', body, { mode: 0o600, flush: true }); renameSync(destination + '.next', destination); }
}
for (const name of readdirSync(stateDirectory)) {
  if (!/^[0-9a-f-]{36}\.json$/i.test(name)) continue;
  const record = JSON.parse(readFileSync(join(stateDirectory, name), 'utf8'));
  if (!keys(record, ['id', 'fingerprint', 'events', 'result', 'principal', 'trace', 'mode', 'idempotency', 'invocation_ref']) ||
      !uuid.test(record.id) || name !== `${record.id}.json` || !uuid.test(record.principal) ||
      !uuid.test(record.trace) || !uuid.test(record.invocation_ref) || !['query', 'action'].includes(record.mode) ||
      !/^[0-9a-f]{64}$/.test(record.fingerprint) || !Array.isArray(record.events) || record.events.length > 3 ||
      typeof record.idempotency !== 'string' || records.size >= 1000)
    throw Error('invalid_execution_journal');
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
  const canonical = `${timestamp}\n${request.method}\n${request.url}\n${hash(body)}`;
  return timingSafeEqual(Buffer.from(supplied, 'hex'), createHmac('sha256', contextKey).update(canonical).digest());
}
function send(response, value) {
  if (!response.destroyed) response.write(`event: ${value.event}\ndata: ${JSON.stringify(value)}\n\n`);
}
function stream(response, record) {
  response.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-store', 'x-accel-buffering': 'no' });
  for (const event of record.events) send(response, event);
  if (record.result) response.end();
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
      if (execution) (value.mode === 'hard' ? execution.hard : execution.soft).abort();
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
      stream(response, prior); return;
    }
    if (active.size >= 8 || records.size >= 1000) { json(response, 503, 'capacity_reached'); return; }
    const idempotency = JSON.stringify([value.principal_ref, value.capability_id,
      value.capability_version, value.mode, value.idempotency_key]);
    if (value.mode === 'action' && [...records.values()].some(item => item.idempotency === idempotency)) {
      json(response, 409, 'idempotency_conflict'); return;
    }
    const record = { id: value.execution_id, fingerprint, events: [], result: null,
      principal: value.principal_ref, trace: value.context.trace_id, mode: value.mode,
      idempotency, invocation_ref: value.input.invocation_ref };
    save(record, true); records.set(record.id, record);
    const execution = { soft: new AbortController(), hard: new AbortController() };
    active.set(record.id, execution);
    try {
      function emit(event, extra = {}) {
        const envelope = { contract, event, sequence: record.events.length + 1,
          execution_id: record.id, trace_id: record.trace, ...extra };
        const next = { ...record, events: [...record.events, envelope] };
        if (event === 'completed') next.result = extra.result;
        // Neither live replay nor SSE may observe a receipt before its journal commit.
        save(next); Object.assign(record, next); send(response, envelope);
      }
      stream(response, record); emit('accepted');
      const executor = new PlatformToolExecutor({ workerPath: fileURLToPath(new URL('runtime/worker.mjs', root)),
        transport, timeoutMs: value.timeout_ms });
      let final;
      try {
        const data = await executor.execute({ invocation_ref: record.invocation_ref,
          execution_id: record.id, trace_id: record.trace, mode: record.mode }, {
          signal: execution.soft.signal, hardSignal: execution.hard.signal, onEvent: () => emit('running'),
        });
        final = result('success', null, data);
      } catch (error) {
        const code = error.code;
        if (code === 'platform_forward_cancelled' || code === 'platform_tool_hard_cancelled')
          final = result('cancelled', code === 'platform_tool_hard_cancelled' ? 'hard_cancelled' : 'soft_cancelled', null, error.outcome_unknown);
        else if (code === 'platform_tool_timeout') final = result('timeout', 'runtime_timeout', null, error.outcome_unknown);
        else final = result(error.outcome_unknown ? 'unknown' : 'error',
          ['platform_forward_timeout', 'platform_forward_rejected', 'platform_forward_protocol_error',
            'platform_forward_unavailable'].includes(code) ? code : 'tool_error', null, error.outcome_unknown === true);
      }
      emit('completed', { result: final });
    } finally {
      active.delete(record.id); response.end();
    }
  } catch { if (!response.headersSent) json(response, 500, 'gateway_error'); else response.end(); }
});
server.requestTimeout = 5000;
server.headersTimeout = 5000;
server.listen(port, '127.0.0.1', () => process.stdout.write(JSON.stringify({ port: server.address().port }) + '\n'));
function shutdown() {
  for (const execution of active.values()) execution.hard.abort();
  server.close();
}
process.on('SIGTERM', shutdown); process.on('SIGINT', shutdown);
