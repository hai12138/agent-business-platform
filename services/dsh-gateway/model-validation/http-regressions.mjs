export async function runHttpRegressions({ check, request, deps, ledger, runModel, canonicalHash, setFixture, transport, uuid }) {
  const cases = [
    ['R-http-401-unread-body', 401, 'auth_rejected', false],
    ['R-http-403-unread-body', 403, 'auth_rejected', false],
    ['R-http-500-unread-body', 500, 'provider_server_error', false],
    ['R-http-429-unclassified-body', 429, 'timeout', false],
    ['R-http-429-cancel-body', 429, 'cancelled', true],
    ['R-http-429-idle-body', 429, 'timeout', false, 20],
  ]
  for (let index = 0; index < cases.length; index += 1) {
    const [name, status, code, cancel, idle] = cases[index]
    await check(name, { code, state: 'rejected', status, sends: 1, simulated: 1, output: null, hashPresent: true, bounded: true }, async () => {
      const one = request({ execution_id: uuid('a063000' + index), snapshot: { timeout_ms: 250 } })
      // Isolate the HTTP-body phase. Cold-helper deadline behavior has its own case.
      canonicalHash(one.snapshot)
      canonicalHash(one)
      const abort = new AbortController()
      let cancellation
      setFixture(async () => {
        if (cancel) cancellation = setTimeout(() => abort.abort(), 20)
        return new Response(new ReadableStream({
          pull() { return new Promise(() => {}) },
          cancel() { return new Promise(() => {}) },
        }), { status })
      })
      const started = performance.now()
      let result
      try { result = await runModel(one, deps(ledger(), { signal: abort.signal, ...(idle ? { streamIdleTimeoutMs: idle } : {}) })) }
      finally { clearTimeout(cancellation) }
      return {
        code: result.error?.code ?? null,
        state: result.transport_state,
        status: result.error?.http_status ?? null,
        sends: result.dispatch_count,
        simulated: transport.simulated,
        output: result.output == null ? null : 'unexpected_output',
        hashPresent: /^[0-9a-f]{64}$/.test(result.snapshot_hash ?? ''),
        bounded: performance.now() - started < (idle ? 200 : 1500),
      }
    })
  }
}
