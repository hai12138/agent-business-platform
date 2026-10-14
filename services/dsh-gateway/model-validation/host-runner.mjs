// DSH wire construction/parsing stays in a network-denied child. The platform
// host alone owns HTTPS and credentials. This is never an offline fixture switch.
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { dirname, isAbsolute, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { verifySandbox } from './os-proof.mjs'

const LIMIT = 524288
const RESPONSE_LIMIT = 262144
const STREAM_CHUNK = 32768
const STREAM_LIMIT = 16 * 1024 * 1024
const [bundle, bundleHash, python, indexPath] = process.argv.slice(2)
const output = value => process.stdout.write(JSON.stringify(value) + '\n')
const terminalOutput = value => new Promise((resolve, reject) => {
  process.stdout.write(JSON.stringify(value) + '\n', error => error ? reject(error) : resolve())
})
let failing = false
const stop = code => {
  if (failing) return
  failing = true
  void terminalOutput({ type: 'failure', code }).finally(() => process.exit(1))
}
const keys = (value, expected) => value !== null && typeof value === 'object' && !Array.isArray(value)
  && Object.keys(value).sort().join(',') === [...expected].sort().join(',')
// No retained native fetch, including before the pinned bundle is imported.
globalThis.fetch = async () => { throw new Error('host_unscoped') }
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
  if (Buffer.byteLength(input) > LIMIT) return stop('protocol_limit')
  for (;;) {
    const newline = input.indexOf('\n')
    if (newline < 0 || failing) break
    const line = input.slice(0, newline)
    input = input.slice(newline + 1)
    let message
    try { message = JSON.parse(line) } catch { return stop('protocol_invalid') }
    if (!started) {
      if (!keys(message, ['type', 'request']) || message.type !== 'start') return stop('protocol_invalid')
      started = true
      initialResolve(message)
    } else if (keys(message, ['type']) && message.type === 'cancel') abort.abort()
    else if (keys(message, ['type', 'id', 'value']) && message.type === 'reply'
      && Number.isSafeInteger(message.id) && waiting.has(message.id)) {
      waiting.get(message.id)(message.value)
      waiting.delete(message.id)
    } else return stop('protocol_invalid')
  }
})
process.stdin.on('end', () => abort.abort())
process.stdin.on('error', () => abort.abort())
const ask = (operation, payload) => new Promise(resolve => {
  const id = ++serial
  waiting.set(id, resolve)
  output({ type: 'callback', id, operation, ...(payload === undefined ? {} : { payload }) })
})

function hostResponse(value) {
  if (!keys(value, ['status', 'content_type', 'body_base64'])
    || !Number.isSafeInteger(value.status) || value.status < 200 || value.status > 599
    || typeof value.content_type !== 'string' || value.content_type.length > 128 || /[\r\n]/.test(value.content_type)
    || typeof value.body_base64 !== 'string' || value.body_base64.length > Math.ceil(RESPONSE_LIMIT / 3) * 4
    || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value.body_base64)) throw new Error('host_response_invalid')
  const bytes = Buffer.from(value.body_base64, 'base64')
  if (bytes.length > RESPONSE_LIMIT || bytes.toString('base64') !== value.body_base64) throw new Error('host_response_invalid')
  if ([204, 205, 304].includes(value.status) && bytes.length !== 0) throw new Error('host_response_invalid')
  return new Response([204, 205, 304].includes(value.status) ? null : bytes, {
    status: value.status, headers: { 'content-type': value.content_type },
  })
}

async function streamedHostResponse(payload, signal) {
  let opened, sequence = 0, size = 0, stopped = false
  const close = async () => {
    if (stopped) return
    stopped = true
    signal.removeEventListener('abort', onAbort)
    const reason = signal.reason?.code === 'LLM_STREAM_IDLE_TIMEOUT' ? 'timeout' : 'cancelled'
    await ask('http_cancel', { ...(opened ? { stream_id: opened.stream_id } : {}), reason })
  }
  const onAbort = () => { void close() }
  if (signal.aborted) throw new Error('host_stream_cancelled')
  const opening = ask('http_open', payload)
  signal.addEventListener('abort', onAbort, { once: true })
  opened = await opening
  if (!keys(opened, ['status', 'content_type', 'stream_id'])
    || !Number.isSafeInteger(opened.status) || opened.status < 200 || opened.status > 599
    || typeof opened.content_type !== 'string' || opened.content_type.length > 128 || /[\r\n]/.test(opened.content_type)
    || typeof opened.stream_id !== 'string' || !/^[a-f0-9-]{36}$/i.test(opened.stream_id)) throw new Error('host_response_invalid')
  if (signal.aborted || stopped) { await close(); throw new Error('host_stream_cancelled') }
  const stream = new ReadableStream({
    async pull(controller) {
      try {
        if (stopped || signal.aborted) throw new Error('host_stream_cancelled')
        const value = await ask('http_read', { stream_id: opened.stream_id, sequence })
        if (!keys(value, ['sequence', 'chunk_base64', 'done']) || value.sequence !== sequence
          || typeof value.done !== 'boolean' || typeof value.chunk_base64 !== 'string'
          || value.chunk_base64.length > Math.ceil(STREAM_CHUNK / 3) * 4
          || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(value.chunk_base64)) throw new Error('host_chunk_invalid')
        const bytes = Buffer.from(value.chunk_base64, 'base64')
        if (bytes.length > STREAM_CHUNK || bytes.toString('base64') !== value.chunk_base64
          || bytes.length === 0 && !value.done) throw new Error('host_chunk_invalid')
        size += bytes.length
        if (size > STREAM_LIMIT || stopped || signal.aborted) throw new Error('host_stream_limit')
        sequence++
        if (bytes.length) controller.enqueue(bytes)
        if (value.done) {
          stopped = true
          signal.removeEventListener('abort', onAbort)
          controller.close()
        }
      } catch (error) { void close(); controller.error(error) }
    },
    cancel: close,
  }, { highWaterMark: 1 })
  return new Response(stream, { status: opened.status, headers: { 'content-type': opened.content_type } })
}

try {
  if (![bundle, python, indexPath].every(value => typeof value === 'string' && isAbsolute(value))
    || !/^[a-f0-9]{64}$/.test(bundleHash ?? '')) throw new Error('configuration_invalid')
  const boundary = await verifySandbox(python)
  if (!boundary.pass) throw new Error('sandbox_unavailable')
  if (createHash('sha256').update(readFileSync(bundle)).digest('hex') !== bundleHash) throw new Error('bundle_mismatch')
  const message = await initial
  const { installFetch, runHostModel } = await import(pathToFileURL(bundle).href)
  installFetch()
  let consumed = false
  let terminal = null
  let dispatches = 0
  output({ type: 'ready', sandbox: true, bundle_sha256: bundleHash })
  try {
    const receipt = await runHostModel(message.request, {
      // Only a boolean acknowledgement crosses this seam; a Key never enters Node.
      resolveCredential: async () => await ask('credential') === true ? 'host-owned-credential' : null,
      isCurrent: async () => await ask('current') === true,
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
      signal: abort.signal, indexPath, userId: message.request.snapshot.owner_id,
      analystCommand: [python, join(dirname(fileURLToPath(import.meta.url)), 'validate_analyst.py')],
    }, async (payload, signal) => message.request.snapshot.reasoning_effort === 'max'
      ? streamedHostResponse(payload, signal)
      : hostResponse(await ask('http', payload)))
    await terminalOutput({ type: 'result', receipt })
  } catch (error) {
    const code = ['invalid_config', 'timeout', 'cancelled'].includes(error?.code) ? error.code : 'internal_error'
    await terminalOutput({ type: 'refusal', code, dispatch_count: dispatches })
  }
  process.exit(0)
} catch { stop('runner_failed') }
