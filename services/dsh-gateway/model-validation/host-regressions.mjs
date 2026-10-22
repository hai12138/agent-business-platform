// Run only under the explicit OS deny-network profile. This proves the real host
// code path with synthetic HTTP bytes; its receipts do not prove provider success.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { dirname, isAbsolute, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { spawn } from 'node:child_process'
import { verifySandbox } from './os-proof.mjs'

const [bundle, bundleHash, python, indexPath] = process.argv.slice(2)
const directory = dirname(fileURLToPath(import.meta.url))
if (![bundle, python, indexPath].every(value => typeof value === 'string' && isAbsolute(value))
  || !/^[0-9a-f]{64}$/.test(bundleHash ?? '')) throw new Error('arguments_invalid')
if (!(await verifySandbox(python)).pass) throw new Error('sandbox_required')
if (createHash('sha256').update(readFileSync(bundle)).digest('hex') !== bundleHash) throw new Error('bundle_mismatch')
globalThis.fetch = async () => { throw new Error('network_forbidden') }
const bridge = await import(pathToFileURL(bundle).href)
bridge.installFetch()
const uuid = n => n.toString(16).padStart(8, '0') + '-0000-4000-8000-000000000000'
let serial = 400
const request = extra => ({
  contract: 'platform-dsh-model/1', execution_id: uuid(serial++), source_id: uuid(2),
  purpose: 'connection_probe', input: { kind: 'connection_probe' }, ...extra,
  snapshot: {
    owner_id: uuid(3), registry_id: uuid(4), credential_generation: uuid(5), policy_id: uuid(6),
    registry_revision: 10, policy_revision: 3, provider: 'deepseek-official', model: 'deepseek-chat',
    base_url: 'https://api.deepseek.com', protocol: 'chat-completions', timeout_ms: 3000,
    max_output_tokens: 1024, retry_limit: 0, reasoning_effort: 'off', wire_stream: true,
    ...extra?.snapshot,
  },
})
const body = (text = 'Synthetic OK', usage = true) =>
  'data: ' + JSON.stringify({ choices: [{ delta: { content: text } }] }) + '\n\n'
  + 'data: ' + JSON.stringify({ choices: [{ delta: {}, finish_reason: 'stop' }], ...(usage ? {
    usage: { prompt_tokens: 5, completion_tokens: 2, total_tokens: 7, prompt_cache_hit_tokens: 1 },
  } : {}) }) + '\n\ndata: [DONE]\n\n'
const response = (text, usage) => new Response(body(text, usage), { headers: { 'content-type': 'text/event-stream' } })
const dependencies = extra => ({
  resolveCredential: () => 'host-owned-credential', isCurrent: () => true,
  consumeOnce: execution => ({ kind: 'new', claimHandle: execution }), finishOnce: (_handle, receipt) => receipt,
  indexPath, userId: uuid(3), analystCommand: [python, join(directory, 'validate_analyst.py')], ...extra,
})
const cases = []
async function check(id, execute) {
  bridge.resetTransport()
  bridge.setFixture(async () => { throw new Error('offline_fixture_must_not_run') })
  try { await execute(); cases.push({ id, pass: true }) }
  catch (error) { cases.push({ id, pass: false, error: error?.name ?? 'Error' }) }
  process.stdout.write(JSON.stringify(cases.at(-1)) + '\n')
}

await check('H1-host-probe-native-dsh-wire', async () => {
  let calls = 0
  const receipt = await bridge.runHostModel(request(), dependencies(), async wire => {
    calls++
    assert.deepEqual(Object.keys(wire).sort(), ['body', 'method', 'url'])
    assert.equal(wire.url, 'https://api.deepseek.com/chat/completions')
    assert.equal(wire.method, 'POST')
    assert.equal(wire.body.includes('host-owned-credential'), false)
    const json = JSON.parse(wire.body)
    assert.equal(json.model, 'deepseek-chat')
    assert.equal(json.stream, true)
    assert.equal(json.stream_options.include_usage, true)
    assert.equal(json.thinking.type, 'disabled')
    assert.equal(json.max_tokens, 1024)
    assert.deepEqual(json.messages, [{ role: 'user', content: 'Reply with OK.' }])
    assert.equal(Object.hasOwn(json, 'response_format'), false)
    return response()
  })
  assert.equal(calls, 1)
  assert.equal(receipt.contract, 'platform-dsh-model/1')
  assert.equal(receipt.evidence_kind, 'real_provider')
  assert.equal(receipt.content_state, 'probe_ok')
  assert.equal(receipt.transport_state, 'complete')
  assert.equal(receipt.output, 'Synthetic OK')
  assert.equal(receipt.usage.input_uncached_tokens, 4)
  assert.equal(receipt.usage.cache_read_tokens, 1)
  assert.match(receipt.snapshot_hash, /^[0-9a-f]{64}$/)
  assert.match(receipt.output_hash, /^[0-9a-f]{64}$/)
  assert.deepEqual(bridge.transport.bodies, [])
  assert.equal(bridge.transport.simulated, 0)
})

await check('H2-analyst-existing-schema-and-json-mode', async () => {
  const output = { kind: 'questions', questions: ['What is the synthetic operating goal?'] }
  const receipt = await bridge.runHostModel(request({ purpose: 'analyst_generation', input: {
    kind: 'analyst_context', context: { synthetic: true },
  } }), dependencies(), async wire => {
    const json = JSON.parse(wire.body)
    assert.equal(json.messages.length, 2)
    assert.equal(json.messages[0].role, 'system')
    assert.equal(json.messages[0].content.startsWith('Return exactly one JSON object matching this schema. '), true)
    const schema = JSON.parse(json.messages[0].content.split('Schema: ')[1])
    assert.ok(schema.$defs)
    assert.ok(schema.discriminator)
    assert.equal(json.messages[1].content, '{"synthetic":true}')
    assert.deepEqual(json.response_format, { type: 'json_object' })
    return response(JSON.stringify(output))
  })
  assert.equal(receipt.content_state, 'analyst_valid')
  assert.deepEqual(receipt.output, output)
})

await check('H3-mode-selection-is-trusted-not-request-field', async () => {
  const refusal = error => error?.code === 'invalid_config' && error?.dispatch_count === 0
  await assert.rejects(bridge.runModel(request(), dependencies()), refusal)
  await assert.rejects(bridge.runHostModel(request({ contract: 'platform-dsh-model-offline/0' }), dependencies(), async () => response()), refusal)
  await assert.rejects(bridge.runHostModel(request(), dependencies({ replaceConfig: {} }), async () => response()), refusal)
  const receipt = await bridge.runHostModel(request(), dependencies(), async () => response())
  assert.equal(receipt.evidence_kind, 'real_provider')
  assert.deepEqual(bridge.transport.bodies, [])
})

await check('H4-current-state-rejects-before-host', async () => {
  let calls = 0
  const receipt = await bridge.runHostModel(request(), dependencies({ isCurrent: () => false }), async () => { calls++; return response() })
  assert.equal(calls, 0)
  assert.equal(receipt.dispatch_count, 0)
  assert.equal(receipt.error.code, 'state_changed')
})

await check('H5-error-and-redirect-no-retry', async () => {
  for (const status of [302, 401, 403, 429, 500]) {
    let calls = 0
    const receipt = await bridge.runHostModel(request(), dependencies(), async () => {
      calls++
      return new Response('{"error":{"message":"Synthetic failure"}}', { status, headers: { 'content-type': 'application/json' } })
    })
    assert.equal(calls, 1)
    assert.equal(receipt.dispatch_count, 1)
    assert.notEqual(receipt.content_state, 'probe_ok')
    if (status >= 400) {
      assert.equal(receipt.transport_state, 'rejected')
      assert.equal(receipt.error.http_status, status)
    }
  }
})

await check('H6-missing-usage-and-incomplete-stream-not-success', async () => {
  const missing = await bridge.runHostModel(request(), dependencies(), async () => response('Synthetic OK', false))
  assert.equal(missing.error.code, 'usage_unavailable')
  assert.equal(missing.usage, null)
  const incomplete = await bridge.runHostModel(request(), dependencies(), async () => new Response('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n', {
    headers: { 'content-type': 'text/event-stream' },
  }))
  assert.notEqual(incomplete.transport_state, 'complete')
  assert.equal(incomplete.output, null)
})

await check('H7-hanging-host-bounded-and-no-second-send', async () => {
  const input = request({ snapshot: { timeout_ms: 250 } })
  bridge.canonicalHash(input.snapshot)
  bridge.canonicalHash(input)
  let calls = 0
  const started = performance.now()
  const receipt = await bridge.runHostModel(input, dependencies(), async () => { calls++; return new Promise(() => {}) })
  assert.equal(calls, 1)
  assert.equal(receipt.dispatch_count, 1)
  assert.equal(receipt.transport_state, 'unknown')
  assert.equal(receipt.error.code, 'timeout')
  assert.ok(performance.now() - started < 1500)
})

// Full stdio child uses the same callback surface the Python HTTPS host uses.
async function runnerCase({ credential = true, extraStart = false, invalidReply = false,
  maxProfile = false, cancelPhase = null, chunkSize = 31, badSequence = false } = {}) {
  const input = request(maxProfile ? { purpose: 'analyst_generation',
    input: { kind: 'analyst_context', context: { synthetic: true } },
    snapshot: { reasoning_effort: 'max', max_output_tokens: 65536 } } : {})
  const streamId = uuid(90)
  let remaining = Buffer.from(body(JSON.stringify({ kind: 'questions', questions: ['What needs inspection?'] })))
  let streamSequence = 0, cancelCount = 0
  const frames = []
  let httpCalls = 0
  const child = spawn(process.execPath, [join(directory, 'host-runner.mjs'), bundle, bundleHash, python, indexPath], {
    env: { PATH: '/usr/bin:/bin:/usr/sbin:/sbin', PYTHONPATH: process.env.PYTHONPATH ?? '', PYTHONNOUSERSITE: '1',
      OFFLINE_PYTHON: python, OFFLINE_CANONICAL: join(directory, 'canonical_hash.py') }, stdio: ['pipe', 'pipe', 'pipe'],
  })
  let raw = '', stderr = '', timer
  const result = new Promise((resolve, reject) => {
    timer = setTimeout(() => { child.kill('SIGKILL'); reject(new Error('child_deadline')) }, 6000)
    child.on('error', reject)
    child.stderr.on('data', bytes => { stderr += bytes; if (stderr.length > 1024) child.kill('SIGKILL') })
    child.stdout.on('data', bytes => {
      raw += bytes
      if (raw.length > 524288) { child.kill('SIGKILL'); return reject(new Error('child_output_limit')) }
      for (;;) {
        const line = raw.indexOf('\n')
        if (line < 0) break
        let frame
        try { frame = JSON.parse(raw.slice(0, line)) } catch { return reject(new Error('child_frame')) }
        raw = raw.slice(line + 1)
        frames.push(frame)
        if (frame.type !== 'callback') continue
        let value = true
        if (frame.operation === 'credential') value = credential
        else if (frame.operation === 'http') {
          httpCalls++
          const payload = frame.payload
          if (Object.keys(payload).sort().join(',') !== 'body,method,url' || payload.body.includes('host-owned-credential')) return reject(new Error('credential_leak'))
          value = { status: 200, content_type: 'text/event-stream', body_base64: Buffer.from(body()).toString('base64'), ...(invalidReply ? { fixture: true } : {}) }
        } else if (frame.operation === 'http_open') {
          httpCalls++
          assert.equal(maxProfile, true)
          assert.deepEqual(Object.keys(frame.payload).sort(), ['body', 'method', 'url'])
          const wire = JSON.parse(frame.payload.body)
          assert.deepEqual(wire.thinking, { type: 'enabled' })
          assert.equal(wire.reasoning_effort, 'max')
          assert.equal(wire.max_tokens, 65536)
          assert.equal(frame.payload.body.includes('host-owned-credential'), false)
          if (cancelPhase === 'open') { child.stdin.write('{"type":"cancel"}\n'); continue }
          value = { status: 200, content_type: 'text/event-stream', stream_id: streamId }
        } else if (frame.operation === 'http_read') {
          assert.deepEqual(frame.payload, { stream_id: streamId, sequence: streamSequence })
          if (cancelPhase === 'read') { child.stdin.write('{"type":"cancel"}\n'); continue }
          const chunk = remaining.subarray(0, chunkSize)
          remaining = remaining.subarray(chunk.length)
          value = { sequence: streamSequence + (badSequence ? 1 : 0),
            chunk_base64: chunk.toString('base64'), done: remaining.length === 0 }
          streamSequence++
        } else if (frame.operation === 'http_cancel') {
          cancelCount++
          assert.deepEqual(frame.payload, { ...(cancelPhase === 'open' ? {} : { stream_id: streamId }), reason: 'cancelled' })
          value = { closed: true }
        } else if (frame.operation !== 'current') return reject(new Error('unexpected_callback'))
        child.stdin.write(JSON.stringify({ type: 'reply', id: frame.id, value }) + '\n')
      }
    })
    child.on('close', code => resolve({ code, frames, httpCalls, cancelCount, streamSequence, stderr, tail: raw }))
  })
  child.stdin.write(JSON.stringify({ type: 'start', request: input, ...(extraStart ? { fixture: {} } : {}) }) + '\n')
  try { return await result } finally { clearTimeout(timer) }
}

await check('H8-stdio-host-wire-and-terminal-flush', async () => {
  const result = await runnerCase()
  assert.equal(result.code, 0)
  assert.equal(result.httpCalls, 1)
  assert.equal(result.stderr, '')
  assert.equal(result.tail, '')
  const receipt = result.frames.find(frame => frame.type === 'result')?.receipt
  assert.equal(receipt?.content_state, 'probe_ok')
  assert.equal(receipt?.evidence_kind, 'real_provider')
  assert.equal(receipt?.dispatch_count, 1)
})

await check('H9-host-runner-refuses-keys-and-fixture-selector', async () => {
  const key = await runnerCase({ credential: 'synthetic-key-must-not-be-used' })
  assert.equal(key.httpCalls, 0)
  assert.equal(key.frames.find(frame => frame.type === 'result')?.receipt?.error?.code, 'credential_missing')
  const fixture = await runnerCase({ extraStart: true })
  assert.equal(fixture.code, 1)
  assert.equal(fixture.httpCalls, 0)
  assert.equal(fixture.frames.at(-1)?.code, 'protocol_invalid')
})

await check('H10-closed-host-response-no-promotion', async () => {
  const result = await runnerCase({ invalidReply: true })
  assert.equal(result.httpCalls, 1)
  assert.notEqual(result.frames.find(frame => frame.type === 'result')?.receipt?.content_state, 'probe_ok')
})

await check('H11-stream-pull-max-reasoning-and-single-send', async () => {
  const result = await runnerCase({ maxProfile: true })
  assert.equal(result.code, 0)
  assert.equal(result.httpCalls, 1)
  assert.equal(result.cancelCount, 0)
  assert.ok(result.streamSequence > 2)
  const receipt = result.frames.find(frame => frame.type === 'result')?.receipt
  assert.equal(receipt?.content_state, 'analyst_valid')
  assert.deepEqual(receipt?.output, { kind: 'questions', questions: ['What needs inspection?'] })
})

await check('H12-stream-cancel-reaches-host-during-open-and-read', async () => {
  for (const cancelPhase of ['open', 'read']) {
    const result = await runnerCase({ maxProfile: true, cancelPhase })
    assert.equal(result.httpCalls, 1)
    assert.equal(result.cancelCount, 1)
    const receipt = result.frames.find(frame => frame.type === 'result')?.receipt
    assert.equal(receipt?.dispatch_count, 1)
    assert.equal(receipt?.transport_state, 'unknown')
    assert.equal(receipt?.error?.code, 'cancelled')
    assert.equal(receipt?.output, null)
  }
})

await check('H13-stream-corrupted-sequence-refuses-no-resend', async () => {
  const result = await runnerCase({ maxProfile: true, badSequence: true })
  assert.equal(result.httpCalls, 1)
  assert.equal(result.cancelCount, 1)
  assert.notEqual(result.frames.find(frame => frame.type === 'result')?.receipt?.content_state, 'analyst_valid')
})

await check('H14-native-dsh-idle-timer-observes-stream-progress', async () => {
  const input = request({ purpose: 'analyst_generation', input: {
    kind: 'analyst_context', context: { synthetic: true },
  }, snapshot: { reasoning_effort: 'max', max_output_tokens: 65536 } })
  let sends = 0
  const output = { kind: 'questions', questions: ['Which devices?'] }
  const reasoning = 'fixture-private-reasoning-never-in-receipt'
  const pieces = Array.from({ length: 8 }, () => 'data: ' + JSON.stringify({
    choices: [{ delta: { reasoning_content: reasoning } }],
  }) + '\n\n').concat(body(JSON.stringify(output)))
  const started = performance.now()
  const receipt = await bridge.runHostModel(input, dependencies({ streamIdleTimeoutMs: 100 }), async () => {
    sends++
    return new Response(new ReadableStream({ async pull(controller) {
      await new Promise(resolve => setTimeout(resolve, 30))
      const piece = pieces.shift()
      if (piece === undefined) controller.close()
      else controller.enqueue(new TextEncoder().encode(piece))
    } }), { headers: { 'content-type': 'text/event-stream' } })
  })
  assert.equal(sends, 1)
  assert.ok(performance.now() - started > 200)
  assert.equal(receipt.content_state, 'analyst_valid')
  assert.deepEqual(receipt.output, output)
  assert.equal(JSON.stringify(receipt).includes(reasoning), false)
  assert.deepEqual(bridge.transport.bodies, [])
})

await check('H15-native-dsh-idle-timeout-closes-stream-with-finite-reason', async () => {
  const input = request({ purpose: 'analyst_generation', input: {
    kind: 'analyst_context', context: { synthetic: true },
  }, snapshot: { reasoning_effort: 'max', max_output_tokens: 65536 } })
  let sends = 0, cause = null, closed = false
  const receipt = await bridge.runHostModel(input, dependencies({ streamIdleTimeoutMs: 50 }), async (_wire, signal) => {
    sends++
    signal.addEventListener('abort', () => { cause = signal.reason?.code ?? null }, { once: true })
    return new Response(new ReadableStream({ pull: () => new Promise(() => {}), cancel: () => { closed = true } }),
      { headers: { 'content-type': 'text/event-stream' } })
  })
  assert.equal(sends, 1)
  assert.equal(cause, 'LLM_STREAM_IDLE_TIMEOUT')
  assert.equal(closed, true)
  assert.equal(receipt.error?.code, 'timeout')
  assert.equal(receipt.output, null)
})

await check('H16-wire-only-history-dedup-keeps-different-turn-same-text', async () => {
  const current = { id: uuid(800), text: 'Repeated phrase is valid across turns' }
  const earlier = { ...current, id: uuid(801) }
  const context = { message: current, conversation_history: [earlier, current] }
  const before = JSON.stringify(context)
  const receipt = await bridge.runHostModel(request({ purpose: 'analyst_generation',
    input: { kind: 'analyst_context', context }, snapshot: { reasoning_effort: 'max' } }), dependencies(), async wire => {
    const sent = JSON.parse(JSON.parse(wire.body).messages[1].content)
    assert.deepEqual(sent, { message: current, conversation_history: [earlier] })
    return response('{"kind":"questions","questions":["Which devices?"]}')
  })
  assert.equal(receipt.content_state, 'analyst_valid')
  assert.equal(JSON.stringify(context), before)
})

await check('H17-max-reasoning-output-bound-admits-history-and-refuses-beyond', async () => {
  // CR-DEMO-19 A: new admissions use 65536; stored 32768 admissions still run; nothing above.
  const refusal = error => error?.code === 'invalid_config' && error?.dispatch_count === 0
  const analyst = tokens => request({ purpose: 'analyst_generation', input: {
    kind: 'analyst_context', context: { synthetic: true },
  }, snapshot: { reasoning_effort: 'max', timeout_ms: 600000, max_output_tokens: tokens } })
  for (const tokens of [32768, 65536]) {
    let sends = 0
    const receipt = await bridge.runHostModel(analyst(tokens), dependencies(), async wire => {
      sends++
      assert.equal(JSON.parse(wire.body).max_tokens, tokens)
      return response('{"kind":"questions","questions":["Which devices?"]}')
    })
    assert.equal(sends, 1)
    assert.equal(receipt.content_state, 'analyst_valid')
  }
  let sends = 0
  await assert.rejects(bridge.runHostModel(analyst(65537), dependencies(), async () => { sends++; return response() }), refusal)
  // A non-maximum request keeps its own original bound.
  await assert.rejects(bridge.runHostModel(request({ snapshot: { max_output_tokens: 393217 } }), dependencies(), async () => { sends++; return response() }), refusal)
  assert.equal(sends, 0)
})

process.exit(cases.some(row => !row.pass) ? 1 : 0)
