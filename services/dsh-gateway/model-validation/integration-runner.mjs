// Explicit offline-only stdio adapter. No production launch path imports this file.
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { dirname, isAbsolute, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { verifySandbox } from './os-proof.mjs'

const LIMIT = 524288
const [bundle, bundleHash, python, indexPath] = process.argv.slice(2)
const output = value => process.stdout.write(JSON.stringify(value) + '\n')
// A pipe may apply backpressure even to a valid bounded receipt. Exit only after
// the terminal frame (and preceding writes) has reached the OS stream.
const terminalOutput = value => new Promise((resolve, reject) => {
  process.stdout.write(JSON.stringify(value) + '\n', error => error ? reject(error) : resolve())
})
const stop = code => { output({ type: 'failure', code }); process.exit(1) }
// There is never a retained native fetch fallback, including during bundle import.
globalThis.fetch = async () => { throw new Error('offline_unscoped') }
for (const method of ['log', 'warn', 'error', 'info', 'debug']) console[method] = () => {}

let input = ''
let started = false
let initialResolve
const initial = new Promise(resolve => { initialResolve = resolve })
const waiting = new Map()
let serial = 0
const abort = new AbortController()
process.stdin.setEncoding('utf8')
process.stdin.on('data', chunk => {
  input += chunk
  if (Buffer.byteLength(input) > LIMIT) stop('protocol_limit')
  for (;;) {
    const newline = input.indexOf('\n')
    if (newline < 0) break
    const line = input.slice(0, newline)
    input = input.slice(newline + 1)
    let message
    try { message = JSON.parse(line) } catch { stop('protocol_invalid') }
    if (!started) {
      if (message?.type !== 'start') stop('protocol_invalid')
      started = true
      initialResolve(message)
    } else if (message?.type === 'cancel') abort.abort()
    else if (message?.type === 'reply' && Number.isSafeInteger(message.id) && waiting.has(message.id)) {
      waiting.get(message.id)(message.value)
      waiting.delete(message.id)
    } else stop('protocol_invalid')
  }
})
process.stdin.on('end', () => abort.abort())
const ask = operation => new Promise(resolve => {
  const id = ++serial
  waiting.set(id, resolve)
  output({ type: 'callback', id, operation })
})

function fixtureResponse(spec, request) {
  if (!spec || typeof spec !== 'object' || Array.isArray(spec)
    || Object.keys(spec).some(key => !['status', 'text', 'usage', 'finish_reason', 'mode', 'delay_ms'].includes(key))
    || ![200, 400, 401, 403, 429, 500, 503].includes(spec.status)
    || typeof spec.text !== 'string' || Buffer.byteLength(spec.text) > 131072
    || !['stop', 'length', 'tool_calls'].includes(spec.finish_reason)
    || !['complete', 'truncated', 'hang', 'hang_body'].includes(spec.mode)
    || !Number.isSafeInteger(spec.delay_ms) || spec.delay_ms < 0 || spec.delay_ms > 120000
    || (spec.usage !== null && (typeof spec.usage !== 'object' || Array.isArray(spec.usage)))) throw new Error('fixture_invalid')
  if (spec.usage && Object.keys(spec.usage).some(key => ![
    'prompt_tokens', 'completion_tokens', 'total_tokens', 'prompt_cache_hit_tokens',
    'prompt_cache_miss_tokens', 'prompt_tokens_details', 'completion_tokens_details',
  ].includes(key))) throw new Error('fixture_invalid')
  return async () => {
    if (spec.mode === 'hang') return new Promise(() => {})
    if (spec.delay_ms) await new Promise(resolve => setTimeout(resolve, spec.delay_ms))
    if (spec.mode === 'hang_body') return new Response(new ReadableStream({ pull: () => new Promise(() => {}) }), {
      status: spec.status, headers: { 'content-type': spec.status === 200 ? 'text/event-stream' : 'application/json' },
    })
    if (spec.status !== 200) return new Response(JSON.stringify({ error: { type: 'offline_error', message: 'Synthetic response' } }), {
      status: spec.status, headers: { 'content-type': 'application/json' },
    })
    const common = { id: 'synthetic-integration', object: 'chat.completion.chunk', created: 1, model: request.snapshot.model }
    const delta = spec.finish_reason === 'tool_calls'
      ? { tool_calls: [{ index: 0, id: 'synthetic-tool', type: 'function', function: { name: 'unused', arguments: '{}' } }] }
      : { content: spec.text }
    const chunks = [{ ...common, choices: [{ index: 0, delta, finish_reason: null }] },
      { ...common, choices: [{ index: 0, delta: {}, finish_reason: spec.finish_reason }], ...(spec.usage === null ? {} : { usage: spec.usage }) }]
    const body = chunks.map(chunk => `data: ${JSON.stringify(chunk)}\n\n`).join('')
      + (spec.mode === 'complete' ? 'data: [DONE]\n\n' : '')
    return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } })
  }
}

try {
  if (![bundle, python, indexPath].every(value => typeof value === 'string' && isAbsolute(value))
    || !/^[a-f0-9]{64}$/.test(bundleHash ?? '')) stop('configuration_invalid')
  const boundary = await verifySandbox(python)
  if (!boundary.pass) stop('sandbox_unavailable')
  if (createHash('sha256').update(readFileSync(bundle)).digest('hex') !== bundleHash) stop('bundle_mismatch')
  const message = await initial
  if (Object.keys(message).sort().join(',') !== 'fixture,request,type') stop('protocol_invalid')
  const fixture = fixtureResponse(message.fixture, message.request)
  const { installFetch, setFixture, runModel } = await import(pathToFileURL(bundle).href)
  installFetch()
  setFixture(fixture)
  let consumed = false
  let terminal = null
  let dispatches = 0
  output({ type: 'ready', sandbox: true, bundle_sha256: bundleHash })
  try {
    const receipt = await runModel(message.request, {
      resolveCredential: () => ask('credential'),
      isCurrent: () => ask('current'),
      // Host already committed the durable claim. These are per-process guards only.
      consumeOnce: execution => {
        if (execution !== message.request.execution_id || consumed) return { kind: 'conflict' }
        consumed = true
        return { kind: 'new', claimHandle: execution }
      },
      finishOnce: (handle, receipt) => {
        if (handle !== message.request.execution_id || terminal) throw new Error('terminal_conflict')
        terminal = receipt
        return receipt
      },
      noteDispatch: (_handle, count) => {
        if (count !== 1 || dispatches !== 0) throw new Error('dispatch_conflict')
        dispatches = count
        output({ type: 'dispatch', count })
      },
      signal: abort.signal, indexPath, userId: 'synthetic-integration-user',
      analystCommand: [python, join(dirname(fileURLToPath(import.meta.url)), 'validate_analyst.py')],
    })
    await terminalOutput({ type: 'result', receipt })
  } catch (error) {
    const code = ['invalid_config', 'timeout', 'cancelled'].includes(error?.code) ? error.code : 'internal_error'
    await terminalOutput({ type: 'refusal', code, dispatch_count: dispatches })
  }
  process.exit(0)
} catch { stop('runner_failed') }
