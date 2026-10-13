import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { verifySandbox, verifyDescendants } from './os-proof.mjs'

const boundary = await verifySandbox(process.argv[4])
globalThis.fetch = () => Promise.reject(Object.assign(new Error('offline_fetch_closed'), { code: 'OFFLINE_FETCH_CLOSED' }))
let fetchClosed = false
try { await fetch('https://offline.invalid/') } catch (error) { fetchClosed = error.code === 'OFFLINE_FETCH_CLOSED' }
if (!boundary.pass || !fetchClosed) {
  process.stdout.write(JSON.stringify({ id: 'G1-pre', boundary, fetchClosed, imported: false, pass: false }) + '\n')
  process.exit(1)
}

const { network } = await import('./network-guard.mjs')
const bundle = await import(pathToFileURL(process.argv[2]).href)
const { runModel, reusePrepared, installFetch, setFixture, resetTransport, transport, canonicalHash, mappingGaps, probeLate, lateBlocks, remoteMarkerNames } = bundle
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
// Phase-specific short deadlines warm only canonical setup; R-entry-cold-hash-deadline
// independently proves that cold helpers remain inside the real execution deadline.
function warm(one) { canonicalHash(one.snapshot); canonicalHash(one); return one }
async function refused(action) {
  let rejection
  try { await action() } catch (error) { rejection = error }
  if (!Object.isFrozen(rejection) || Object.keys(rejection ?? {}).sort().join(',') !== 'code,dispatch_count,stage'
      || rejection.stage !== 'configuration' || rejection.dispatch_count !== 0
      || !['invalid_config', 'timeout', 'cancelled'].includes(rejection.code)) throw new Error('invalid_pre_admission_refusal')
  return rejection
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
      if (typeof value?.dispatch_count === 'number') found.dispatch = value.dispatch_count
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
    noteDispatch(handle, count) {
      const found = [...claims.values()].find(item => item.claimHandle === handle)
      if (found) found.dispatch = count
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
    noteDispatch: (handle, count) => book.noteDispatch(handle, count),
    indexPath, userId: USER, analystCommand, ...extra,
  }
}
const results = []
async function check(id, expected, action) {
  resetTransport()
  const before = network.blocked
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
  const pass = JSON.stringify(actual) === JSON.stringify(expected)
  const row = { id, expected, actual, sends, network_blocked_delta: network.blocked - before, pass }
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
await check('D05-cancel', { code: 'cancelled', sends: 0, refused: true }, async () => {
  const signal = AbortSignal.abort()
  const value = await refused(() => runModel(request({ execution_id: uuid('26262626') }), deps(ledger(), { signal })))
  return { code: value.code, sends: transport.simulated, refused: true }
})
await check('D05-hung', { code: 'timeout', sends: 0, late: 0 }, async () => {
  let late = 0
  const value = await runModel(warm(request({ execution_id: uuid('27272727'), snapshot: { timeout_ms: 40 } })), deps(ledger(), {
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
  const value = await runModel(warm(request({ execution_id: uuid('28282828'), snapshot: { timeout_ms: 40 } })), deps(ledger()))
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
  const value = await runModel(warm(request({ execution_id: uuid('30303030'), snapshot: { timeout_ms: 80 } })), deps(ledger(), { streamIdleTimeoutMs: 10000 }))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-closed', { code: 'incomplete_response', sends: 1 }, async () => {
  setFixture(async () => sse([{ choices: [{ delta: { content: 'Hi' } }] }], false))
  const value = await runModel(request({ execution_id: uuid('31313131') }), deps(ledger()))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('D07-malformed', { code: 'internal_error', gap: 'MALFORMED_RESPONSE', sends: 1 }, async () => {
  setFixture(async () => new Response('data: {not-json\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }))
  const before = mappingGaps.length
  const value = await runModel(request({ execution_id: uuid('32323232') }), deps(ledger()))
  return { code: value.error?.code ?? null, gap: mappingGaps[before] ?? null, sends: value.dispatch_count }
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
  let release
  const pendingClaim = new Promise(resolve => { release = resolve })
  setFixture(async () => { await pendingClaim; return text('Sure, OK') })
  const book = ledger()
  const one = request({ execution_id: uuid('40404040') })
  const hooks = deps(book, { consumeOnce(id, digest) {
    const claim = book.consumeOnce(id, digest)
    if (claim.kind === 'pending') release()
    return claim
  } })
  const pair = await Promise.all([runModel(one, hooks), runModel(one, hooks)])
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

await check('D11', { policy: true, descendants: true, file: true, redirect: true }, async () => {
  const proof = await verifyDescendants(process.argv[4])
  let file = false
  try { await fetch('file:///etc/passwd') } catch { file = true }
  setFixture(async () => new Response(null, { status: 302, headers: { location: 'https://example.invalid/landed' } }))
  const redirected = await runModel(request({ execution_id: uuid('d11d11d1') }), deps(ledger()))
  return { policy: proof.method === 'sandbox-policy-query' && proof.current.pass, descendants: proof.pass, file,
    redirect: redirected.dispatch_count === 1 && redirected.error?.code === 'transport_error' }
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

function sleep(ms) { return new Promise(resolve => setTimeout(resolve, ms)) }
function analystRequest(id, timeout) {
  return request({
    execution_id: uuid(id),
    purpose: 'analyst_generation',
    snapshot: { timeout_ms: timeout },
    input: { kind: 'analyst_context', context: { synthetic: true } },
  })
}

await check('A01', { code: 'state_changed', state: 'not_sent', sends: 0 }, async () => {
  let open = true
  const value = await runModel(request({ execution_id: uuid('a01a01a0') }), deps(ledger(), {
    resolveCredential: () => new Promise(resolve => setTimeout(() => { open = false; resolve(KEY) }, 20)),
    isCurrent: () => open,
  }))
  return { code: value.error?.code ?? null, state: value.transport_state, sends: value.dispatch_count }
})
await check('A02', { model: 'deepseek-flash', frozen: true, sends: 1 }, async () => {
  setFixture(async () => text('Sure, OK'))
  const caller = request({ execution_id: uuid('a02a02a0') })
  const value = await runModel(caller, deps(ledger(), {
    resolveCredential: snapshot => {
      let frozen = false
      try { snapshot.model = 'deepseek-reasoner' } catch { frozen = true }
      try { snapshot.owner_id = uuid('99999999') } catch { frozen = true }
      caller.input = { kind: 'mutated' }
      return frozen ? KEY : null
    },
  }))
  return { model: transport.bodies.at(-1)?.model ?? null, frozen: Object.isFrozen(caller) || value.dispatch_count === 1, sends: value.dispatch_count }
})
await check('A03', { counts: [1, 0], states: ['probe_ok', 'cancelled'], credentialEntered: true }, async () => {
  setFixture(async () => text('Sure, OK'))
  const book = ledger()
  const right = new AbortController()
  let enter
  const entered = new Promise(resolve => { enter = resolve })
  const pair = Promise.all([
    runModel(request({ execution_id: uuid('a03a03a1') }), deps(book)),
    runModel(request({ execution_id: uuid('a03a03a2') }), deps(book, {
      signal: right.signal,
      resolveCredential: () => { enter(); return new Promise(resolve => setTimeout(() => resolve(KEY), 40)) },
    })),
  ])
  await entered
  right.abort()
  const done = await pair
  return { counts: done.map(item => item.dispatch_count), states: [done[0].content_state, done[1].error?.code ?? done[1].content_state], credentialEntered: true }
})
await check('A04', { first: 'not_sent', firstSends: 0, second: 1, late: true }, async () => {
  setFixture(async () => text('Sure, OK'))
  const first = warm(request({ execution_id: uuid('a04a04a1'), snapshot: { timeout_ms: 30 } }))
  const firstResult = await runModel(first, deps(ledger(), {
    resolveCredential: () => new Promise(resolve => setTimeout(() => { globalThis.fetch(ENDPOINT).catch(() => undefined); resolve(KEY) }, 70)),
  }))
  const second = await runModel(request({ execution_id: uuid('a04a04a2') }), deps(ledger()))
  await sleep(90)
  return { first: firstResult.transport_state, firstSends: firstResult.dispatch_count, second: second.dispatch_count, late: lateBlocks(first.execution_id) >= 1 }
})
await check('A05-entry', { code: 'timeout', sends: 0 }, async () => {
  const started = Date.now()
  const value = await runModel(warm(request({ execution_id: uuid('a05a05a1'), snapshot: { timeout_ms: 30 } })), deps(ledger(), {
    isCurrent: () => new Promise(resolve => setTimeout(() => resolve(true), 250)),
  }))
  const code = Date.now() - started < 200 ? (value.error?.code ?? value.content_state) : 'late'
  return { code, sends: value.dispatch_count }
})
await check('A05-reread', { code: 'timeout', sends: 0 }, async () => {
  const book = ledger()
  let slow = false
  const one = warm(request({ execution_id: uuid('a05a05b1'), snapshot: { timeout_ms: 150 } }))
  const hooks = deps(book, { isCurrent: () => slow ? new Promise(resolve => setTimeout(() => resolve(true), 500)) : true })
  await runModel(one, hooks)
  slow = true
  resetTransport()
  const again = await runModel(one, hooks)
  return { code: again.error?.code ?? again.content_state, sends: transport.simulated }
})
await check('A05-validator', { code: 'timeout', sends: 1 }, async () => {
  setFixture(async () => text('{"kind":"questions","questions":["What is the operating goal?"]}'))
  const value = await runModel(analystRequest('a05a05c1', 200), deps(ledger(), {
    analystCommand: [process.argv[4], '-c', 'import time; time.sleep(5)'],
  }))
  return { code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('A06-credential', { state: 'not_sent', code: 'timeout', sends: 0 }, async () => {
  const value = await runModel(warm(request({ execution_id: uuid('a06a06a1'), snapshot: { timeout_ms: 25 } })), deps(ledger(), {
    resolveCredential: () => new Promise(resolve => setTimeout(() => resolve(KEY), 200)),
  }))
  return { state: value.transport_state, code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('A06-inflight', { state: 'unknown', code: 'timeout', sends: 1 }, async () => {
  setFixture((_url, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason ?? new Error('aborted')), { once: true })))
  const value = await runModel(warm(request({ execution_id: uuid('a06a06b1'), snapshot: { timeout_ms: 40 } })), deps(ledger()))
  return { state: value.transport_state, code: value.error?.code ?? null, sends: value.dispatch_count }
})
await check('A07-empty', { state: 'complete', content: 'invalid', usage: 'reported', input: 4 }, async () => {
  setFixture(async () => new Response('data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7,"prompt_cache_hit_tokens":1}}\n\ndata: [DONE]\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }))
  const value = await runModel(request({ execution_id: uuid('a07a07a1') }), deps(ledger()))
  return { state: value.transport_state, content: value.content_state, usage: value.usage_state, input: value.usage?.input_uncached_tokens ?? null }
})
await check('A07-closed', { code: 'incomplete_response', state: 'unknown', sends: 1 }, async () => {
  setFixture(async () => new Response('data: {"choices":[{"delta":{"content":"Hi"}}]}\n\n', { status: 200, headers: { 'content-type': 'text/event-stream' } }))
  const value = await runModel(request({ execution_id: uuid('a07a07b1') }), deps(ledger()))
  return { code: value.error?.code ?? null, state: value.transport_state, sends: value.dispatch_count }
})
await check('A07-tool', { content: 'invalid', finish: 'tool_calls', sends: 1 }, async () => {
  setFixture(async () => text('ignored', 'tool_calls'))
  const value = await runModel(request({ execution_id: uuid('a07a07c1') }), deps(ledger()))
  return { content: value.content_state, finish: value.finish_reason, sends: value.dispatch_count }
})
function exactBody(size) {
  const core = Buffer.from('data: {"choices":[{"delta":{"content":"Sure, OK"}}]}\n\ndata: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2,"total_tokens":7,"prompt_cache_hit_tokens":1}}\n\ndata: [DONE]\n\n')
  const pad = size - core.length
  const comment = Buffer.concat([Buffer.from(':'), Buffer.alloc(Math.max(0, pad - 2), 32), Buffer.from('\n')])
  const body = Buffer.concat([comment, core])
  return { body, exact: body.length === size }
}
await check('A08-boundary', { exact: true, content: 'probe_ok', over: 'invalid_content', textEdge: 'probe_ok', cancelled: true }, async () => {
  const fit = exactBody(262144)
  let cancelled = false
  const chunked = (body, closeAfter) => new Response(new ReadableStream({
    pull(controller) {
      controller.enqueue(body)
      if (closeAfter) controller.close()
    },
    cancel() { cancelled = true },
  }), { status: 200, headers: { 'content-type': 'text/event-stream' } })
  setFixture(async () => chunked(fit.body, true))
  const within = await runModel(request({ execution_id: uuid('a08a08a1') }), deps(ledger()))
  const over = exactBody(262145)
  setFixture(async () => chunked(over.body, false))
  const beyond = await runModel(request({ execution_id: uuid('a08a08a2') }), deps(ledger()))
  setFixture(async () => text('y'.repeat(65536)))
  const edge = await runModel(request({ execution_id: uuid('a08a08a3') }), deps(ledger()))
  const textLimit = 'x'.repeat(65537)
  setFixture(async () => text(textLimit))
  const huge = await runModel(request({ execution_id: uuid('a08a08a4') }), deps(ledger()))
  return { exact: fit.exact && within.content_state === 'probe_ok', content: within.content_state, over: beyond.error?.code ?? null, textEdge: edge.content_state, cancelled: cancelled && huge.error?.code === 'invalid_content' && huge.output == null }
})
await check('A09-sink', { cumulative: 1, added: 0, code: 'duplicate_in_flight' }, async () => {
  const book = ledger()
  const one = request({ execution_id: uuid('a09a09a1') })
  book.markFail()
  await runModel(one, deps(book))
  const mid = transport.simulated
  const again = await runModel(one, deps(book))
  return { cumulative: again.dispatch_count, added: transport.simulated - mid, code: again.error?.code ?? null }
})
await check('A09-late', { added: 0, overwritten: false, same: true }, async () => {
  const book = ledger()
  const one = request({ execution_id: uuid('a09a09b1') })
  let late
  setFixture(async () => {
    setTimeout(() => { late = probeLate() }, 200)
    return text('Sure, OK')
  })
  const value = await runModel(one, deps(book))
  await sleep(250)
  const outcome = await late
  const stored = book.stored(one.execution_id)
  return { added: outcome.added, overwritten: outcome.overwritten, same: stored?.output_hash === value.output_hash }
})
await check('A10', { numbers: true, unicode: true, rejected: true }, async () => {
  const { spawnSync } = await import('node:child_process')
  function py(value) {
    return spawnSync(process.argv[4], [process.argv[5], 'hash'], { input: JSON.stringify(value), encoding: 'utf8' }).stdout.trim()
  }
  const numbers = canonicalHash({ n: 1e-7 }) === py({ n: 1e-7 }) && canonicalHash({ n: 1.5, m: 1e-6 }) === py({ n: 1.5, m: 1e-6 })
  const unicode = canonicalHash({ é: 'β', a: 1, nested: { status: 'keep', n: 1e-7 } }) === py({ é: 'β', a: 1, nested: { status: 'keep', n: 1e-7 } })
  let rejected = false
  try { canonicalHash({ n: Number.NaN }) } catch { rejected = true }
  return { numbers, unicode, rejected }
})
await check('A11', { extra: 'invalid_config', missing: 'invalid_config', bound: 'invalid_config', sends: 0, refused: true }, async () => {
  const extra = await refused(() => runModel({ ...request({ execution_id: uuid('a11a11a1') }), unexpected: true }, deps(ledger())))
  const missing = await refused(() => runModel(request({ execution_id: uuid('a11a11a2'), source_id: undefined }), deps(ledger())))
  const bound = await refused(() => runModel(request({ execution_id: uuid('a11a11a3'), snapshot: { registry_revision: 0, timeout_ms: 0 } }), deps(ledger())))
  return { extra: extra.code, missing: missing.code, bound: bound.code, sends: extra.dispatch_count + missing.dispatch_count + bound.dispatch_count, refused: true }
})
await check('A12', { child: true, markers: true, helper: true, typescript: '6.0.3', eventsource: '3.1.0', sources: true }, async () => {
  const descendants = await verifyDescendants(process.argv[4])
  const closure = JSON.parse(readFileSync(process.argv[6], 'utf8'))
  const names = await remoteMarkerNames()
  const emitted = readFileSync(process.argv[2], 'utf8')
  return {
    child: descendants.pass,
    markers: names.includes('listProviders') && names.includes('listConfigurableProviders') && names.includes('remoteDiscoverModels'),
    helper: emitted.includes('__esDecorate') && !/^[ \t]*@Remote\b/m.test(emitted),
    typescript: closure.typescript.version,
    eventsource: closure.packages.find(item => item.name === 'eventsource-parser')?.version ?? null,
    sources: closure.sources.length > 10 && closure.sources.every(item => /^[0-9a-f]{64}$/.test(item.sha256)) && closure.attribution.length === 1,
  }
})

await check('G2-numbers', { distinct: true, matched: true, request: true, output: true }, async () => {
  const { spawnSync } = await import('node:child_process')
  const py = value => spawnSync(process.argv[4], [process.argv[5], 'hash'], {
    input: JSON.stringify(value), encoding: 'utf8', timeout: 5000,
    env: { PATH: process.env.PATH ?? '', PYTHONPATH: process.env.PYTHONPATH ?? '', PYTHONNOUSERSITE: '1' },
  }).stdout.trim()
  const sample = request({ execution_id: uuid('a06000a1') })
  const values = [{ n: 0.1234567890123456 }, { n: 0.1234567890123457 }, { n: 1e16 }, { n: -0 }, { n: 1e-7 }, { n: -1e-7 },
    { é: 'β', a: 1, nested: { status: 'keep', n: 1e-7 } }, { input: { context: { n: 0.1234567890123456, é: 'β' } } }]
  return { distinct: canonicalHash(values[0]) !== canonicalHash(values[1]), matched: values.every(value => canonicalHash(value) === py(value)),
    request: canonicalHash(sample) === py(sample), output: canonicalHash({ output: 'Sure, OK' }) === py({ output: 'Sure, OK' }) }
})
await check('G2-reject', { nan: true, infinite: true, cycle: true, missing: 'invalid_config', bad: 'invalid_config', sends: 0, refused: true }, async () => {
  let nan = false
  let infinite = false
  let cycle = false
  try { canonicalHash({ n: Number.NaN }) } catch { nan = true }
  try { canonicalHash({ n: Number.POSITIVE_INFINITY }) } catch { infinite = true }
  const loop = {}
  loop.self = loop
  try { canonicalHash(loop) } catch { cycle = true }
  const missing = await refused(() => runModel(null, deps(ledger())))
  const bad = await refused(() => runModel(request({ execution_id: uuid('a06000b1'), purpose: 'analyst_generation', input: { kind: 'analyst_context', context: { n: Number.NaN } } }), deps(ledger())))
  return { nan, infinite, cycle, missing: missing.code, bad: bad.code, sends: missing.dispatch_count + bad.dispatch_count, refused: true }
})
await check('G2-conflict', { code: 'idempotency_conflict', output: null, sends: 0 }, async () => {
  setFixture(async () => text('{"kind":"questions","questions":["What is the operating goal?"]}'))
  const book = ledger()
  const id = uuid('a06000c1')
  await runModel(request({ execution_id: id, purpose: 'analyst_generation', input: { kind: 'analyst_context', context: { n: 0.1234567890123456 } } }), deps(book))
  resetTransport()
  const second = await runModel(request({ execution_id: id, purpose: 'analyst_generation', input: { kind: 'analyst_context', context: { n: 0.1234567890123457 } } }), deps(book))
  return { code: second.error?.code ?? null, output: second.output, sends: transport.simulated }
})

const { runG2Regressions } = await import('./g2-regressions.mjs')
await runG2Regressions({ check, request, deps, ledger, runModel, canonicalHash, setFixture, resetTransport, transport, text, uuid,
  python: process.argv[4], validator: process.argv[5] })
const { runRegressions } = await import('./regressions.mjs')
await runRegressions({ bridge: bundle, rows: results, python: process.argv[4], analystScript: process.argv[5], indexPath, network })

const { runHttpRegressions } = await import('./http-regressions.mjs')
await runHttpRegressions({ check, request, deps, ledger, runModel, canonicalHash, setFixture, transport, uuid })

const { runG1Regressions } = await import('./g1-regressions.mjs')
const root = process.cwd()
await runG1Regressions({ check, root, dsh: root, rolldown: root, python: process.argv[4] })

const failed = results.filter(item => !item.pass)
process.stdout.write(JSON.stringify({ network, results, mappingGaps, failed: failed.length }) + '\n')
process.exit(failed.length === 0 ? 0 : 1)
