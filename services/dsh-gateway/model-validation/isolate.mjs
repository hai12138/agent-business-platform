import net from 'node:net'
import dns from 'node:dns'
import http from 'node:http'
import https from 'node:https'
import { pathToFileURL } from 'node:url'

const network = { attempts: 0, connections: 0 }
function deny() {
  network.attempts += 1
  throw Object.assign(new Error('offline_network_blocked'), { code: 'OFFLINE_NETWORK_BLOCKED' })
}
net.Socket.prototype.connect = function connect() { deny() }
net.connect = deny
dns.lookup = function lookup(_host, options, callback) {
  const done = typeof options === 'function' ? options : callback
  network.attempts += 1
  done(Object.assign(new Error('offline_network_blocked'), { code: 'OFFLINE_NETWORK_BLOCKED' }))
}
dns.promises.lookup = async () => deny()
http.request = deny
https.request = deny
http.get = deny
https.get = deny

let prechecked = false
try { net.connect({ port: 9, host: '127.0.0.1' }) } catch (error) { prechecked = error.code === 'OFFLINE_NETWORK_BLOCKED' }
if (!prechecked || network.connections !== 0) {
  process.stdout.write(JSON.stringify({ id: 'D11-pre', expected: 'blocked-before-connect', actual: 'guard-open', sends: 0, pass: false }) + '\n')
  process.exit(1)
}

const bundle = await import(pathToFileURL(process.argv[2]).href)
const { runModel, reusePrepared, installFetch, setFixture, resetTransport, transport, canonicalHash, mappingGaps } = bundle
installFetch()
const indexPath = process.argv[3]
const analystCommand = [process.argv[4], process.argv[5]]
const KEY = 'fixture-canary-7f3a'
const USER = '00000000-0000-4000-8000-0000000000d5'
const ENDPOINT = 'https://api.deepseek.com/chat/completions'

function uuid(prefix) { return prefix + '-0000-4000-8000-000000000000' }
function request(overrides = {}) {
  const base = {
    contract: 'platform-dsh-model-offline/0',
    execution_id: uuid('11111111'),
    source_id: uuid('22222222'),
    purpose: 'connection_probe',
    snapshot: {
      owner_id: uuid('33333333'), registry_id: uuid('44444444'), credential_generation: uuid('55555555'), policy_id: uuid('66666666'),
      registry_revision: 10, policy_revision: 3, provider: 'deepseek-official', model: 'deepseek-flash',
      base_url: 'https://api.deepseek.com', protocol: 'chat-completions', timeout_ms: 30000, max_output_tokens: 1024,
      retry_limit: 0, reasoning_effort: 'off', wire_stream: true,
    },
    input: { kind: 'connection_probe' },
  }
  return {
    ...base, ...overrides,
    snapshot: { ...base.snapshot, ...overrides.snapshot },
    input: overrides.input ?? base.input,
  }
}
function sse(events, done = true) {
  const body = events.map(event => 'data: ' + JSON.stringify(event) + '\n\n').join('') + (done ? 'data: [DONE]\n\n' : '')
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } })
}
function text(content, finish = 'stop', usage = { prompt_tokens: 5, completion_tokens: 2, total_tokens: 7, prompt_cache_hit_tokens: 1 }) {
  return sse([
    { choices: [{ delta: { content } }] },
    { choices: [{ delta: {}, finish_reason: finish }], ...usage ? { usage } : {} },
  ])
}
function httpError(status, error) {
  return new Response(JSON.stringify({ error }), { status, headers: { 'content-type': 'application/json' } })
}
function ledger() {
  const claims = new Map()
  return {
    consumeOnce(id, digest) {
      const existing = claims.get(id)
      if (!existing) {
        const claimHandle = id + ':1'
        claims.set(id, { digest, state: 'inflight', claimHandle, dispatch: 0, receipt: null })
        return { kind: 'new', claimHandle }
      }
      if (existing.digest !== digest) return { kind: 'conflict' }
      if (existing.state === 'inflight') return { kind: 'pending', dispatch_count: existing.dispatch }
      return { kind: 'terminal', receipt: existing.receipt }
    },
    failNext: false,
    finishOnce(handle, value) {
      const found = [...claims.values()].find(item => item.claimHandle === handle)
      if (!found) throw Object.assign(new Error('missing-claim'), { code: 'SINK' })
      if (this.failNext) { this.failNext = false; throw Object.assign(new Error('sink'), { code: 'SINK' }) }
      if (found.state === 'done') {
        if (canonicalHash(found.receipt) !== canonicalHash(value)) throw Object.assign(new Error('overwrite'), { code: 'SINK' })
        return found.receipt
      }
      found.state = 'done'
      found.receipt = value
      found.dispatch = value.dispatch_count
      return value
    },
    seed(id, digest, dispatch) {
      claims.set(id, { digest, state: 'inflight', claimHandle: id + ':1', dispatch, receipt: null, failSave: false })
    },
    markFail() { this.failNext = true },
    stored(id) { return claims.get(id)?.receipt ?? null },
  }
}
function deps(book, extra = {}) {
  return {
    resolveCredential: () => KEY,
    isCurrent: () => true,
    consumeOnce: (id, digest) => book.consumeOnce(id, digest),
    finishOnce: (handle, value) => book.finishOnce(handle, value),
    indexPath, userId: USER, analystCommand, ...extra,
  }
}
const results = []
async function check(id, expected, action) {
  resetTransport()
  const before = network.attempts
  let actual
  let timer
  try {
    actual = await Promise.race([
      action(),
      new Promise((_, reject) => { timer = setTimeout(() => reject(Object.assign(new Error('case_timeout'), { code: 'CASE_TIMEOUT' })), 8000) }),
    ])
  } catch (error) { actual = { thrown: error.code || 'throw' } }
  finally { clearTimeout(timer) }
  const sends = transport.simulated
  const pass = JSON.stringify(actual) === JSON.stringify(expected) && network.connections === 0
  const row = { id, expected, actual, sends, network_attempts_delta: network.attempts - before, pass }
  results.push(row)
  process.stdout.write(JSON.stringify(row) + '\n')
}

const okBody = () => text('Sure, OK')
setFixture(async () => okBody())

await check('D01', { model: 'deepseek-flash', stream: true, thinking: 'disabled', schema: false, prompt: true, state: 'complete', content: 'probe_ok', evidence: 'synthetic_transport' }, async () => {
  const book = ledger()
  const value = await runModel(request(), deps(book))
  const body = transport.bodies[0]
  return { model: body?.model, stream: body?.stream, thinking: body?.thinking?.type, schema: JSON.stringify(body).includes('AnalystResponse'), prompt: JSON.stringify(body?.messages).includes('Reply with OK.'), state: value.transport_state, content: value.content_state, evidence: value.evidence_kind }
})

await check('D02-text', { content: 'probe_ok', finish: 'stop', sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const value = await runModel(request({ execution_id: uuid('12121212') }), deps(ledger()))
  return { content: value.content_state, finish: value.finish_reason, sends: value.dispatch_count }
})
await check('D02-blank', { content: 'invalid', finish: 'stop' }, async () => {
  setFixture(async () => text('   '))
  const value = await runModel(request({ execution_id: uuid('13131313') }), deps(ledger()))
  return { content: value.content_state, finish: value.finish_reason }
})
await check('D02-truncated', { content: 'invalid', finish: 'max_tokens' }, async () => {
  setFixture(async () => text('partial', 'length', null))
  const value = await runModel(request({ execution_id: uuid('14141414') }), deps(ledger()))
  return { content: value.content_state, finish: value.finish_reason }
})
await check('D02-tool', { content: 'invalid', finish: 'tool_calls' }, async () => {
  setFixture(async () => sse([
    { choices: [{ delta: { tool_calls: [{ index: 0, id: 'call_1', type: 'function', function: { name: 'lookup', arguments: '{}' } }] } }] },
    { choices: [{ delta: {}, finish_reason: 'tool_calls' }] },
  ]))
  const value = await runModel(request({ execution_id: uuid('15151515') }), deps(ledger()))
  return { content: value.content_state, finish: value.finish_reason }
})

const analystContext = { kind: 'analyst_context', context: { goal: 'synthetic filing' } }
await check('D03-valid', { content: 'analyst_valid', kind: 'questions' }, async () => {
  setFixture(async () => text(JSON.stringify({ kind: 'questions', questions: ['What is the operating goal?'] })))
  const value = await runModel(request({ execution_id: uuid('16161616'), purpose: 'analyst_generation', input: analystContext }), deps(ledger()))
  return { content: value.content_state, kind: value.output?.kind ?? null }
})
await check('D03-json', { content: 'invalid' }, async () => {
  setFixture(async () => text('not-json'))
  const value = await runModel(request({ execution_id: uuid('17171717'), purpose: 'analyst_generation', input: analystContext }), deps(ledger()))
  return { content: value.content_state }
})
await check('D03-schema', { content: 'invalid' }, async () => {
  setFixture(async () => text(JSON.stringify({ kind: 'note', text: 'hello' })))
  const value = await runModel(request({ execution_id: uuid('18181818'), purpose: 'analyst_generation', input: analystContext }), deps(ledger()))
  return { content: value.content_state }
})

await check('D04-swap', { model: 'deepseek-flash', thinking: 'disabled', sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const value = await runModel(request({ execution_id: uuid('19191919') }), deps(ledger(), { replaceConfig: { protocol: 'chat-completions', baseURL: 'https://api.deepseek.com', thinking: 'enabled', reasoningEffort: 'high', maxTokens: 8, retryPolicy: { mode: 'normal', maxRetries: 0 }, models: [{ id: 'deepseek-reasoner', inputModalities: ['text'] }] } }))
  const body = transport.bodies[0]
  return { model: body?.model, thinking: body?.thinking?.type, sends: value.dispatch_count }
})
await check('D04-revoked', { code: 'state_changed', sends: 0 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const value = await runModel(request({ execution_id: uuid('20202020') }), deps(ledger(), { isCurrent: () => false }))
  return { code: value.error?.code ?? null, sends: transport.simulated }
})
await check('D04-owner', { code: 'idempotency_conflict', output: null, sends: 0 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const first = request({ execution_id: uuid('21212121') })
  await runModel(first, deps(book))
  resetTransport()
  const second = await runModel(request({ execution_id: first.execution_id, snapshot: { owner_id: uuid('23232323') } }), deps(book))
  return { code: second.error?.code ?? null, output: second.output, sends: transport.simulated }
})

await check('D05-missing', { code: 'credential_missing', sends: 0 }, async () => {
  const value = await runModel(request({ execution_id: uuid('24242424') }), deps(ledger(), { resolveCredential: () => null }))
  return { code: value.error?.code ?? null, sends: transport.simulated }
})
await check('D05-invalid', { code: 'credential_invalid', sends: 0 }, async () => {
  const value = await runModel(request({ execution_id: uuid('25252525') }), deps(ledger(), { resolveCredential: () => 'bad key' }))
  return { code: value.error?.code ?? null, sends: transport.simulated }
})
await check('D05-cancel', { code: 'cancelled', sends: 0 }, async () => {
  const signal = AbortSignal.abort()
  const value = await runModel(request({ execution_id: uuid('26262626') }), deps(ledger(), { signal }))
  return { code: value.error?.code ?? null, sends: transport.simulated }
})
await check('D05-hung', { code: 'timeout', sends: 0, late: 0 }, async () => {
  let late = 0
  const value = await runModel(request({ execution_id: uuid('27272727'), snapshot: { timeout_ms: 40 } }), deps(ledger(), {
    resolveCredential: () => new Promise(resolve => setTimeout(() => { globalThis.fetch(ENDPOINT).then(() => { late += 1 }, () => { late += 0 }); resolve(KEY) }, 120)),
  }))
  await new Promise(resolve => setTimeout(resolve, 180))
  return { code: value.error?.code ?? null, sends: transport.simulated, late }
})

let statusSerial = 0x60
async function statusCase(id, status, error, code) {
  statusSerial += 1
  await check(id, { code, status, sends: 1 }, async () => {
    setFixture(async () => httpError(status, error))
    const value = await runModel(request({ execution_id: uuid(statusSerial.toString(16).padStart(8, '0')) }), deps(ledger()))
    return { code: value.error?.code ?? null, status: value.error?.http_status ?? null, sends: value.dispatch_count }
  })
}
await statusCase('D06-401', 401, { message: 'unauthorized' }, 'auth_rejected')
await statusCase('D06-403', 403, { message: 'forbidden' }, 'auth_rejected')
await statusCase('D06-400', 400, { message: 'bad request' }, 'invalid_request')
await statusCase('D06-413', 413, { message: 'too large' }, 'invalid_request')
await statusCase('D06-429-rate', 429, { message: 'too many requests', code: 'rate_limit' }, 'rate_limited')
await statusCase('D06-429-quota', 429, { message: 'insufficient quota', code: 'insufficient_quota' }, 'quota_exceeded')
await statusCase('D06-500', 500, { message: 'unavailable' }, 'provider_server_error')
await statusCase('D06-503', 503, { message: 'unavailable' }, 'provider_server_error')

await check('D07-headers', { code: 'timeout', sends: 1 }, async () => {
  setFixture((_url, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason ?? new Error('aborted')), { once: true })))
  const value = await runModel(request({ execution_id: uuid('28282828'), snapshot: { timeout_ms: 40 } }), deps(ledger()))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-idle', { code: 'timeout', sends: 1 }, async () => {
  setFixture(async () => new Response(new ReadableStream({ start() {} }), { status: 200, headers: { 'content-type': 'text/event-stream' } }))
  const value = await runModel(request({ execution_id: uuid('29292929'), snapshot: { timeout_ms: 2000 } }), deps(ledger(), { streamIdleTimeoutMs: 40 }))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-total', { code: 'timeout', sends: 1 }, async () => {
  const encoder = new TextEncoder()
  setFixture((_url, init) => Promise.resolve(new Response(new ReadableStream({ start(controller) {
    const timer = setInterval(() => { try { controller.enqueue(encoder.encode('data: {"choices":[{"delta":{"content":"x"}}]}\n\n')) } catch { clearInterval(timer) } }, 10)
    init.signal?.addEventListener('abort', () => { clearInterval(timer); try { controller.close() } catch { /* already closed */ } }, { once: true })
  } }), { status: 200, headers: { 'content-type': 'text/event-stream' } })))
  const value = await runModel(request({ execution_id: uuid('30303030'), snapshot: { timeout_ms: 80 } }), deps(ledger(), { streamIdleTimeoutMs: 10000 }))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-closed', { code: 'incomplete_response', sends: 1 }, async () => {
  setFixture(async () => sse([{ choices: [{ delta: { content: 'Hi' } }] }], false))
  const value = await runModel(request({ execution_id: uuid('31313131') }), deps(ledger()))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-malformed', { sends: 1, known: true }, async () => {
  setFixture(async () => new Response('data: {not-json\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }))
  const value = await runModel(request({ execution_id: uuid('32323232') }), deps(ledger()))
  return { sends: value.dispatch_count, known: ['incomplete_response', 'transport_error', 'invalid_content', 'internal_error'].includes(value.error?.code) }
})

await check('D08-ok', { content: 'probe_ok', usage: 'reported', input: 4, error: null }, async () => {
  setFixture(async () => text('Sure, OK'))
  const value = await runModel(request({ execution_id: uuid('34343434') }), deps(ledger()))
  return { content: value.content_state, usage: value.usage_state, input: value.usage?.input_uncached_tokens ?? null, error: value.error }
})
await check('D08-missing', { content: 'probe_ok', usage: 'unavailable', code: 'usage_unavailable' }, async () => {
  setFixture(async () => text('Sure, OK', 'stop', null))
  const value = await runModel(request({ execution_id: uuid('35353535') }), deps(ledger()))
  return { content: value.content_state, usage: value.usage_state, code: value.error?.code ?? null }
})
await check('D08-invalid-usage', { content: 'probe_ok', usage: 'invalid', numbers: null, code: 'usage_invalid' }, async () => {
  setFixture(async () => text('Sure, OK', 'stop', { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2, prompt_cache_hit_tokens: 5 }))
  const value = await runModel(request({ execution_id: uuid('36363636') }), deps(ledger()))
  return { content: value.content_state, usage: value.usage_state, numbers: value.usage, code: value.error?.code ?? null }
})
await check('D08-bad-content', { content: 'invalid', usage: 'reported', code: 'invalid_content' }, async () => {
  setFixture(async () => text('   '))
  const value = await runModel(request({ execution_id: uuid('37373737') }), deps(ledger()))
  return { content: value.content_state, usage: value.usage_state, code: value.error?.code ?? null }
})

await check('D09-repeat', { content: 'probe_ok', sends: 0 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const one = request({ execution_id: uuid('38383838') })
  await runModel(one, deps(book))
  resetTransport()
  const again = await runModel(one, deps(book))
  return { content: again.content_state, sends: transport.simulated }
})
await check('D09-conflict', { code: 'idempotency_conflict', output: null, sends: 0 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const one = request({ execution_id: uuid('39393939') })
  await runModel(one, deps(book))
  resetTransport()
  const other = await runModel(request({ execution_id: one.execution_id, source_id: uuid('45454545') }), deps(book))
  return { code: other.error?.code ?? null, output: other.output, sends: transport.simulated }
})
await check('D09-concurrent', { winners: 1, sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const one = request({ execution_id: uuid('40404040') })
  const pair = await Promise.all([runModel(one, deps(book)), runModel(one, deps(book))])
  return { winners: pair.filter(item => item.content_state === 'probe_ok').length, sends: transport.simulated }
})
await check('D09-oneshot', { first: 1, second: 'INVALID_PREPARED_CALL', sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  return reusePrepared(request({ execution_id: uuid('41414141') }), deps(ledger()))
})

await check('D10-pending', { code: 'duplicate_in_flight', state: 'unknown', output: null, sends: 0 }, async () => {
  const book = ledger()
  const one = request({ execution_id: uuid('42424242') })
  book.seed(one.execution_id, canonicalHash(one), 1)
  const value = await runModel(one, deps(book))
  return { code: value.error?.code ?? null, state: value.transport_state, output: value.output, sends: transport.simulated }
})
await check('D10-sink', { code: 'internal_error', state: 'complete', sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const one = request({ execution_id: uuid('43434343') })
  book.markFail()
  const value = await runModel(one, deps(book))
  return { code: value.error?.code ?? null, state: value.transport_state, sends: value.dispatch_count }
})
await check('D10-late', { overwritten: false, same: true, sends: 0 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const one = request({ execution_id: uuid('44444444') })
  const first = await runModel(one, deps(book))
  resetTransport()
  let overwritten = true
  try { book.finishOnce(one.execution_id + ':1', { ...first, output: 'late' }) } catch { overwritten = false }
  const reread = await runModel(one, deps(book))
  return { overwritten, same: reread.output_hash === first.output_hash, sends: transport.simulated }
})

await check('D11', { dns: 'OFFLINE_NETWORK_BLOCKED', file: true, redirect: true, connections: 0 }, async () => {
  let dnsCode = null
  await new Promise(resolve => dns.lookup('example.invalid', error => { dnsCode = error?.code ?? null; resolve() }))
  let file = false
  try { await fetch('file:///etc/passwd') } catch { file = true }
  let redirect = false
  setFixture(async () => new Response(null, { status: 302, headers: { location: 'https://example.invalid/landed' } }))
  transport.open = true
  try { await fetch(ENDPOINT) } catch { redirect = true }
  transport.open = false
  return { dns: dnsCode, file, redirect, connections: network.connections }
})

await check('D12', { equal: true, gaps: mappingGaps.length }, async () => {
  const { spawnSync } = await import('node:child_process')
  const payload = { integrity_hash: 'drop-me', output: { kind: 'questions', questions: ['What is the operating goal?'] }, status: 'Frozen', nested: { status: 'keep' } }
  const stripped = { ...payload }
  delete stripped.integrity_hash
  delete stripped.status
  const node = canonicalHash(stripped)
  const python = spawnSync(process.argv[4], [process.argv[5], 'hash'], { input: JSON.stringify(payload), encoding: 'utf8' }).stdout.trim()
  return { equal: node === python && node.length === 64, gaps: mappingGaps.length }
})

const failed = results.filter(item => !item.pass)
process.stdout.write(JSON.stringify({ network, results, mappingGaps, failed: failed.length }) + '\n')
process.exit(failed.length === 0 ? 0 : 1)
