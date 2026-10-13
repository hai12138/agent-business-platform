import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Call only after the OS deny-network launcher, G1 checks and installFetch().
// This module does not import DSH, install a transport or open any network path.
export async function runRegressions({ bridge, rows = [], python, analystScript, indexPath, network }) {
  const { runModel, setFixture, resetTransport, transport, probeLate, lateBlocks } = bridge
  const uuid = n => n.toString(16).padStart(8, '0') + '-0000-4000-8000-000000000000'
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms))
  let nextId = 0xee000001
  const request = (extra = {}) => ({
    contract: 'platform-dsh-model-offline/0', execution_id: uuid(nextId++), source_id: uuid(2),
    purpose: 'connection_probe', input: { kind: 'connection_probe' }, ...extra,
    snapshot: {
      owner_id: uuid(3), registry_id: uuid(4), credential_generation: uuid(5), policy_id: uuid(6),
      registry_revision: 10, policy_revision: 3, provider: 'deepseek-official', model: 'deepseek-flash',
      base_url: 'https://api.deepseek.com', protocol: 'chat-completions', timeout_ms: 3000,
      max_output_tokens: 1024, retry_limit: 0, reasoning_effort: 'off', wire_stream: true,
      ...extra.snapshot,
    },
  })
  const analystRequest = () => request({ purpose: 'analyst_generation', input: { kind: 'analyst_context', context: { synthetic: true } } })
  const headers = { 'content-type': 'text/event-stream' }
  const sse = body => new Response(body, { status: 200, headers })
  const text = (value = 'Synthetic OK') => sse(
    'data: ' + JSON.stringify({ choices: [{ delta: { content: value } }] }) + '\n\n' +
    'data: ' + JSON.stringify({ choices: [{ delta: {}, finish_reason: 'stop' }], usage: { prompt_tokens: 5, completion_tokens: 2, total_tokens: 7, prompt_cache_hit_tokens: 1 } }) + '\n\n' +
    'data: [DONE]\n\n',
  )
  const analystOutput = { kind: 'questions', questions: ['What is the synthetic operating goal?'] }
  function ledger() {
    const claims = new Map()
    return {
      consumeOnce(id, digest) {
        const found = claims.get(id)
        if (!found) {
          claims.set(id, { digest, handle: id + ':1', count: 0, receipt: null })
          return { kind: 'new', claimHandle: id + ':1' }
        }
        if (found.digest !== digest) return { kind: 'conflict' }
        return found.receipt ? { kind: 'terminal', receipt: found.receipt } : { kind: 'pending', dispatch_count: found.count }
      },
      finishOnce(handle, value) {
        const found = [...claims.values()].find(item => item.handle === handle)
        if (!found) throw new Error('regression_missing_claim')
        if (found.receipt && JSON.stringify(found.receipt) !== JSON.stringify(value)) throw new Error('regression_terminal_overwrite')
        if (!found.receipt) found.receipt = structuredClone(value)
        return found.receipt
      },
      noteDispatch(handle, count) {
        const found = [...claims.values()].find(item => item.handle === handle)
        if (found) found.count = count
      },
      stored(id) { return claims.get(id)?.receipt ?? null },
    }
  }
  const deps = (book, extra = {}) => ({
    resolveCredential: () => 'synthetic-regression-only', isCurrent: () => true,
    consumeOnce: (id, digest) => book.consumeOnce(id, digest),
    finishOnce: (handle, value) => book.finishOnce(handle, value),
    noteDispatch: (handle, count) => book.noteDispatch(handle, count),
    indexPath, userId: uuid(7), analystCommand: [python, analystScript], ...extra,
  })
  async function check(id, expected, action) {
    resetTransport()
    setFixture(async () => text())
    const before = network?.blocked ?? 0
    let actual, timer
    try {
      actual = await Promise.race([
        action(),
        new Promise((_, reject) => { timer = setTimeout(() => reject(Object.assign(new Error('regression_timeout'), { code: 'CASE_TIMEOUT' })), 4000) }),
      ])
    } catch (error) { actual = { thrown: error?.code ?? error?.name ?? 'error' } }
    finally { clearTimeout(timer) }
    const row = { id, expected, actual, sends: transport.simulated, network_blocked_delta: (network?.blocked ?? 0) - before, pass: JSON.stringify(actual) === JSON.stringify(expected) }
    rows.push(row)
    process.stdout.write(JSON.stringify(row) + '\n')
  }

  await check('R-entry-cold-hash-deadline', { rejected: true, exactKeys: true, frozen: true, stage: 'configuration', code: 'timeout', sends: 0, simulated: 0, authorizationStarted: false, bounded: true }, async () => {
    // Unique request/snapshot: no previously warmed digest can hide the hash cost.
    const input = request({ snapshot: { timeout_ms: 1, registry_revision: 731 } })
    const started = Date.now()
    let authorizationStarted = false
    let rejected = false, failure = null
    try { await runModel(input, deps(ledger(), { isCurrent: () => { authorizationStarted = true; return true } })) }
    catch (error) { rejected = true; failure = error }
    return {
      rejected, exactKeys: failure !== null && JSON.stringify(Reflect.ownKeys(failure).sort()) === JSON.stringify(['code', 'dispatch_count', 'stage']),
      frozen: failure !== null && Object.isFrozen(failure), stage: failure?.stage ?? null, code: failure?.code ?? null,
      sends: failure?.dispatch_count ?? null, simulated: transport.simulated, authorizationStarted, bounded: Date.now() - started < 1500,
    }
  })

  await check('R-revoke-before-send', { code: 'state_changed', sends: 0, simulated: 0, currentAtSend: null, output: null }, async () => {
    let current = true, checks = 0, currentAtSend = null
    setFixture(async () => { currentAtSend = current; return text() })
    const result = await runModel(request(), deps(ledger(), {
      isCurrent: () => {
        if (++checks === 2) queueMicrotask(() => { current = false })
        return current
      },
    }))
    return { code: result.error?.code ?? null, sends: result.dispatch_count, simulated: transport.simulated, currentAtSend, output: result.output }
  })

  async function duringValidator(action) {
    const directory = mkdtempSync(join(tmpdir(), 'dsh-offline-regression-'))
    const marker = join(directory, 'validator-ready')
    const command = [python, '-c',
      'import json,sys,time\nfrom pathlib import Path\nPath(sys.argv[1]).write_text("ready")\ntime.sleep(0.35)\nprint(json.dumps({"ok":True,"output":{"kind":"questions","questions":["What is the synthetic operating goal?"]}}))', marker]
    let stopped = false, entered = false
    const observer = (async () => {
      const until = Date.now() + 2500
      while (!stopped && Date.now() < until) {
        if (existsSync(marker)) { entered = true; action(); return }
        await sleep(5)
      }
    })()
    return {
      command,
      entered: () => entered,
      async close() { stopped = true; await observer; rmSync(directory, { recursive: true, force: true }) },
    }
  }

  await check('R-revoke-during-validator', { entered: true, current: false, code: 'state_changed', output: null, outputHash: null, sends: 1 }, async () => {
    let current = true
    const gate = await duringValidator(() => { current = false })
    setFixture(async () => text(JSON.stringify(analystOutput)))
    try {
      const result = await runModel(analystRequest(), deps(ledger(), { isCurrent: () => current, analystCommand: gate.command }))
      return { entered: gate.entered(), current, code: result.error?.code ?? null, output: result.output, outputHash: result.output_hash, sends: result.dispatch_count }
    } finally { await gate.close() }
  })

  await check('R-cancel-during-validator', { entered: true, code: 'cancelled', output: null, outputHash: null, sends: 1 }, async () => {
    const external = new AbortController()
    const gate = await duringValidator(() => external.abort())
    setFixture(async () => text(JSON.stringify(analystOutput)))
    try {
      const result = await runModel(analystRequest(), deps(ledger(), { signal: external.signal, analystCommand: gate.command }))
      return { entered: gate.entered(), code: result.error?.code ?? null, output: result.output, outputHash: result.output_hash, sends: result.dispatch_count }
    } finally { await gate.close() }
  })

  await check('R-ignored-abort-total-deadline', { code: 'timeout', state: 'unknown', sends: 1, output: null, bounded: true }, async () => {
    // Deliberately never resolves and never observes AbortSignal.
    setFixture(() => new Promise(() => {}))
    const started = Date.now()
    const result = await runModel(request({ snapshot: { timeout_ms: 200 } }), deps(ledger()))
    return { code: result.error?.code ?? null, state: result.transport_state, sends: result.dispatch_count, output: result.output, bounded: Date.now() - started < 1200 }
  })

  await check('R-response-limit-before-complete', { code: 'invalid_content', state: 'unknown', sends: 1, output: null, outputHash: null, cancelled: true }, async () => {
    let cancelled = false
    setFixture(async () => new Response(new ReadableStream({
      start(controller) { controller.enqueue(new TextEncoder().encode('data: ' + 'x'.repeat(262145))) },
      cancel() { cancelled = true },
    }), { status: 200, headers }))
    const result = await runModel(request(), deps(ledger()))
    return { code: result.error?.code ?? null, state: result.transport_state, sends: result.dispatch_count, output: result.output, outputHash: result.output_hash, cancelled }
  })

  for (const [suffix, body] of [['null-body', null], ['empty-body', '']]) {
    await check('R-' + suffix + '-not-complete', { code: 'incomplete_response', state: 'unknown', sends: 1, output: null, outputHash: null }, async () => {
      setFixture(async () => new Response(body, { status: 200, headers }))
      const result = await runModel(request(), deps(ledger()))
      return { code: result.error?.code ?? null, state: result.transport_state, sends: result.dispatch_count, output: result.output, outputHash: result.output_hash }
    })
  }
  await check('R-explicit-empty-stop-complete', { code: 'invalid_content', state: 'complete', content: 'invalid', sends: 1, output: null }, async () => {
    setFixture(async () => text(''))
    const result = await runModel(request(), deps(ledger()))
    return { code: result.error?.code ?? null, state: result.transport_state, content: result.content_state, sends: result.dispatch_count, output: result.output }
  })

  await check('R-concurrent-distinct-executions', { overlap: true, counts: [1, 1], contents: ['probe_ok', 'probe_ok'], simulated: 2 }, async () => {
    let arrived = 0, release
    const barrier = new Promise(resolve => { release = resolve })
    setFixture(async () => { if (++arrived === 2) release(); await barrier; return text() })
    const book = ledger()
    const result = await Promise.all([runModel(request(), deps(book)), runModel(request(), deps(book))])
    return { overlap: arrived === 2, counts: result.map(item => item.dispatch_count), contents: result.map(item => item.content_state), simulated: transport.simulated }
  })

  await check('R-timeout-late-callback-fenced', { firstCode: 'timeout', firstSends: 0, secondSends: 1, lateAdded: 0, lateBlocked: true, overwritten: false, storedUnchanged: true, overlapped: true }, async () => {
    const book = ledger()
    const first = request({ snapshot: { timeout_ms: 200 } })
    let lateResult, lateFinished, secondOpen = false, overlapped = false
    const lateDone = new Promise(resolve => { lateFinished = resolve })
    const firstResult = await runModel(first, deps(book, {
      resolveCredential: () => new Promise(resolve => setTimeout(async () => {
        overlapped = secondOpen
        try { lateResult = await probeLate() } finally { resolve('synthetic-regression-only'); lateFinished() }
      }, 500)),
    }))
    const stored = JSON.stringify(book.stored(first.execution_id))
    setFixture(async () => { secondOpen = true; await lateDone; secondOpen = false; return text() })
    const second = await runModel(request(), deps(book))
    await lateDone
    return {
      firstCode: firstResult.error?.code ?? null, firstSends: firstResult.dispatch_count, secondSends: second.dispatch_count,
      lateAdded: lateResult?.added ?? null, lateBlocked: lateBlocks(first.execution_id) >= 1,
      overwritten: lateResult?.overwritten ?? null, storedUnchanged: stored === JSON.stringify(book.stored(first.execution_id)), overlapped,
    }
  })

  for (const mode of ['revoked', 'hung']) {
    await check('R-terminal-reread-' + mode, {
      firstContent: 'probe_ok', firstSends: 1, code: mode === 'revoked' ? 'state_changed' : 'timeout',
      addedSends: 0, cumulativeSends: 1, output: null, outputHash: null, storedUnchanged: true,
    }, async () => {
      const book = ledger()
      const input = request({ snapshot: { timeout_ms: 1000 } })
      const first = await runModel(input, deps(book))
      const stored = JSON.stringify(book.stored(input.execution_id))
      resetTransport()
      const second = await runModel(input, deps(book, {
        isCurrent: mode === 'revoked' ? () => false : () => new Promise(() => {}),
      }))
      return {
        firstContent: first.content_state, firstSends: first.dispatch_count,
        code: second.error?.code ?? null, addedSends: transport.simulated, cumulativeSends: second.dispatch_count,
        output: second.output, outputHash: second.output_hash,
        storedUnchanged: stored === JSON.stringify(book.stored(input.execution_id)),
      }
    })
  }

  await check('R-final-hash-helper-failure-is-finite', { code: 'internal_error', stage: 'receipt', sends: 1, output: null, outputHash: null, finite: true }, async () => {
    const previous = process.env.OFFLINE_CANONICAL
    const directory = mkdtempSync(join(tmpdir(), 'dsh-offline-hash-failure-'))
    setFixture(async () => {
      process.env.OFFLINE_CANONICAL = join(directory, 'absent-helper.py')
      return text('Unique final-hash failure fixture')
    })
    try {
      const result = await runModel(request({ snapshot: { registry_revision: 947 } }), deps(ledger()))
      return { code: result.error?.code ?? null, stage: result.error?.stage ?? null, sends: result.dispatch_count, output: result.output, outputHash: result.output_hash, finite: JSON.stringify(result).length < 4096 }
    } finally {
      if (previous === undefined) delete process.env.OFFLINE_CANONICAL
      else process.env.OFFLINE_CANONICAL = previous
      rmSync(directory, { recursive: true, force: true })
    }
  })
  return rows
}
