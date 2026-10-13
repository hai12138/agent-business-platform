import { spawn, spawnSync } from 'node:child_process'
import { AsyncLocalStorage } from 'node:async_hooks'
import { Context } from '@deepseek-ai/cordis'
import LlmRuntime, { createMessage } from '@deepseek-ai/dsh-llm'
import { DeepSeekAdapter, DeepSeekFileStore, DeepSeekUploadIndex, resolveAdapterOptions } from '@deepseek-ai/dsh-llm-deepseek'
import { remoteMethods } from '@deepseek-ai/dsh-typert-protocol'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const KEY = /^[\x21-\x7E]+$/
const SNAPSHOT = ['owner_id','registry_id','credential_generation','policy_id','registry_revision','policy_revision','provider','model','base_url','protocol','timeout_ms','max_output_tokens','retry_limit','reasoning_effort','wire_stream']
const REQUEST = ['contract','execution_id','source_id','purpose','snapshot','input']
const RESPONSE_LIMIT = 262144
const TEXT_LIMIT = 65536
const ENDPOINT = 'https://api.deepseek.com/chat/completions'

type Json = null | boolean | number | string | Json[] | { [key: string]: Json }
type Receipt = Record<string, Json>
type Scope = {
  open: boolean
  sends: number
  late: number
  limit: 'response' | 'text' | null
  handle: string | null
  note: ((count: number) => void) | null
  settled: boolean
  receipt: Receipt | null
  finish: ((value: Receipt) => Receipt) | null
}
type Dependencies = {
  resolveCredential: (snapshot: Receipt) => Promise<string | null> | string | null
  isCurrent: (snapshot: Receipt) => Promise<boolean> | boolean
  consumeOnce: (executionId: string, digest: string) => Receipt
  finishOnce: (claimHandle: string, receipt: Receipt) => Receipt
  noteDispatch?: (claimHandle: string, count: number) => void
  signal?: AbortSignal
  indexPath: string
  userId: string
  streamIdleTimeoutMs?: number
  replaceConfig?: Record<string, Json>
  analystCommand?: string[]
}

const executions = new AsyncLocalStorage<Scope>()
const scopes = new Map<string, Scope>()
export const transport = { open: false, simulated: 0, blocked: 0, bodies: [] as Json[] }
export const mappingGaps: string[] = []
let fixture: (input: string, init: RequestInit) => Promise<Response> = async () => {
  throw Object.assign(new Error('offline_fixture_missing'), { code: 'OFFLINE' })
}

export function setFixture(next: (input: string, init: RequestInit) => Promise<Response>) { fixture = next }
export function resetTransport() { transport.open = false; transport.simulated = 0; transport.blocked = 0; transport.bodies = [] }
export function lateBlocks(executionId: string) { return scopes.get(executionId)?.late ?? 0 }

function blocked(code: string): never {
  transport.blocked += 1
  throw Object.assign(new Error(code), { code: 'OFFLINE' })
}

export function installFetch() {
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const href = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const scope = executions.getStore()
    if (href.startsWith('file:') || href.startsWith('http:')) blocked('offline_channel_blocked')
    if (!scope) blocked('offline_unscoped')
    if (!scope.open) { scope.late += 1; blocked('offline_fenced') }
    if (href !== ENDPOINT) blocked('offline_unexpected_url')
    scope.sends += 1
    transport.simulated += 1
    scope.note?.(scope.sends)
    if (typeof init?.body === 'string') {
      try { transport.bodies.push(JSON.parse(init.body) as Json) } catch { transport.bodies.push(null) }
    }
    const response = await fixture(href, init ?? {})
    if (response.status >= 300 && response.status < 400) blocked('offline_redirect_blocked')
    if (!response.body) return response
    const reader = response.body.getReader()
    const signal = init?.signal
    let size = 0
    let cancelled = false
    const stream = new ReadableStream<Uint8Array>({
      async pull(controller) {
        if (scope.limit || cancelled) {
          await reader.cancel().catch(() => undefined)
          controller.error(Object.assign(new Error('limit'), { code: 'OUTPUT_LIMIT' }))
          return
        }
        const abort = signal
          ? new Promise<'abort'>(resolve => {
            if (signal.aborted) resolve('abort')
            else signal.addEventListener('abort', () => resolve('abort'), { once: true })
          })
          : undefined
        const outcome = await Promise.race([
          reader.read().then(value => ({ kind: 'read' as const, value })),
          ...(abort ? [abort.then(() => ({ kind: 'abort' as const, value: undefined }))] : []),
        ])
        if (outcome.kind === 'abort' || scope.limit) {
          cancelled = true
          await reader.cancel(signal?.reason).catch(() => undefined)
          const reason = scope.limit ? Object.assign(new Error('limit'), { code: 'OUTPUT_LIMIT' }) : signal?.reason
          controller.error(reason instanceof Error ? reason : Object.assign(new Error('aborted'), { name: 'AbortError' }))
          return
        }
        const chunk = outcome.value
        if (chunk.done) { controller.close(); return }
        size += chunk.value.byteLength
        if (size > RESPONSE_LIMIT) {
          scope.limit = 'response'
          scope.open = false
          cancelled = true
          await reader.cancel().catch(() => undefined)
          controller.error(Object.assign(new Error('limit'), { code: 'OUTPUT_LIMIT' }))
          return
        }
        controller.enqueue(chunk.value)
      },
      cancel(reason) { cancelled = true; return reader.cancel(reason) },
    })
    return new Response(stream, { status: response.status, headers: response.headers })
  }
}

const HASH_LIMIT = 1_048_576
const hashCache = new Map<string, string>()

function assertJson(value: unknown, seen = new Set<object>()): void {
  if (value === null || typeof value === 'boolean' || typeof value === 'string') return
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw Object.assign(new Error('non-json-number'), { code: 'invalid_config' })
    return
  }
  if (typeof value !== 'object') throw Object.assign(new Error('non-json'), { code: 'invalid_config' })
  if (seen.has(value)) throw Object.assign(new Error('cycle'), { code: 'invalid_config' })
  seen.add(value)
  if (Array.isArray(value)) {
    for (const item of value) assertJson(item, seen)
    return
  }
  for (const key of Object.keys(value)) assertJson((value as Record<string, unknown>)[key], seen)
}

function encode(value: unknown): unknown {
  if (value === null || typeof value === 'boolean' || typeof value === 'string') return value
  if (typeof value === 'number') {
    const bytes = Buffer.alloc(8)
    bytes.writeDoubleBE(value, 0)
    return { $f: bytes.toString('hex') }
  }
  if (Array.isArray(value)) return value.map(item => encode(item))
  const encoded: Record<string, unknown> = {}
  for (const key of Object.keys(value as object)) encoded[key] = encode((value as Record<string, unknown>)[key])
  return encoded
}

export function canonicalHash(value: Json): string {
  assertJson(value)
  const payload = JSON.stringify(encode(value))
  if (Buffer.byteLength(payload) > HASH_LIMIT) throw Object.assign(new Error('hash-limit'), { code: 'invalid_config' })
  const cached = hashCache.get(payload)
  if (cached) return cached
  const python = process.env.OFFLINE_PYTHON
  const script = process.env.OFFLINE_CANONICAL
  if (!python || !script) throw Object.assign(new Error('hash-helper-missing'), { code: 'invalid_config' })
  const child = spawnSync(python, [script], {
    input: payload,
    encoding: 'utf8',
    timeout: 5000,
    killSignal: 'SIGKILL',
    maxBuffer: 256,
    env: {
      PATH: process.env.PATH ?? '',
      PYTHONPATH: process.env.PYTHONPATH ?? '',
      PYTHONNOUSERSITE: '1',
    },
  })
  const digest = (child.stdout ?? '').trim()
  if (child.status !== 0 || !/^[0-9a-f]{64}$/.test(digest)) throw Object.assign(new Error('hash-helper'), { code: 'invalid_config' })
  hashCache.set(payload, digest)
  return digest
}

function snapshotHash(snapshot: Receipt): string {
  const copy = { ...snapshot }
  delete copy.integrity_hash
  delete copy.status
  return canonicalHash(copy as Json)
}

function freeze<T>(value: T): T {
  if (!value || typeof value !== 'object' || Object.isFrozen(value)) return value
  for (const key of Object.keys(value as object)) freeze((value as Record<string, unknown>)[key])
  return Object.freeze(value)
}

function bareInvalid(code = 'invalid_config'): Receipt {
  return {
    contract: 'platform-dsh-model-offline/0', execution_id: '', source_id: '', purpose: '', snapshot_hash: '',
    evidence_kind: 'synthetic_transport', dispatch_count: 0, transport_state: 'not_sent', finish_reason: null,
    content_state: 'not_checked', usage_state: 'unavailable', usage: null, output: null, output_hash: null,
    error: { stage: 'configuration', code, http_status: null },
  }
}

function invalid(request: Receipt, code = 'invalid_config'): Receipt {
  try {
    if (!request || typeof request !== 'object' || Array.isArray(request)) return bareInvalid(code)
    return receipt(request, { transport_state: 'not_sent', content_state: 'not_checked', dispatch_count: 0, error: { stage: 'configuration', code, http_status: null } })
  } catch { return bareInvalid(code) }
}

function receipt(request: Receipt, patch: Receipt): Receipt {
  const snapshot = request.snapshot as Receipt | undefined
  return {
    contract: 'platform-dsh-model-offline/0',
    execution_id: (request.execution_id as string) ?? '',
    source_id: (request.source_id as string) ?? '',
    purpose: (request.purpose as string) ?? '',
    snapshot_hash: snapshot ? snapshotHash(snapshot) : '',
    evidence_kind: 'synthetic_transport',
    dispatch_count: 0,
    transport_state: 'not_sent',
    finish_reason: null,
    content_state: 'not_checked',
    usage_state: 'unavailable',
    usage: null,
    error: null,
    output: null,
    output_hash: null,
    ...patch,
  }
}

function isUuid(value: unknown): value is string { return typeof value === 'string' && UUID.test(value) }
function integer(value: unknown, max: number) { return typeof value === 'number' && Number.isSafeInteger(value) && value >= 1 && value <= max }
function sameKeys(value: object, keys: string[]) { const actual = Object.keys(value).sort(); return actual.length === keys.length && keys.every(key => actual.includes(key)) }

function validate(raw: Receipt): string | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw) || !sameKeys(raw, REQUEST)) return 'invalid_config'
  if (raw.contract !== 'platform-dsh-model-offline/0' || !isUuid(raw.execution_id) || !isUuid(raw.source_id)) return 'invalid_config'
  if (raw.purpose !== 'connection_probe' && raw.purpose !== 'analyst_generation') return 'invalid_config'
  const snapshot = raw.snapshot as Receipt
  if (!snapshot || typeof snapshot !== 'object' || Array.isArray(snapshot) || !sameKeys(snapshot, SNAPSHOT)) return 'invalid_config'
  if (![snapshot.owner_id, snapshot.registry_id, snapshot.credential_generation, snapshot.policy_id].every(isUuid)) return 'invalid_config'
  if (!integer(snapshot.registry_revision, 1_000_000) || !integer(snapshot.policy_revision, 1_000_000)) return 'invalid_config'
  if (snapshot.provider !== 'deepseek-official' || typeof snapshot.model !== 'string' || snapshot.model.length < 1 || snapshot.model.length > 200) return 'invalid_config'
  if (snapshot.base_url !== 'https://api.deepseek.com' || snapshot.protocol !== 'chat-completions') return 'invalid_config'
  if (!integer(snapshot.timeout_ms, 120000) || !integer(snapshot.max_output_tokens, 393216)) return 'invalid_config'
  if (snapshot.retry_limit !== 0 || snapshot.reasoning_effort !== 'off' || snapshot.wire_stream !== true) return 'invalid_config'
  const input = raw.input as Receipt
  if (!input || typeof input !== 'object' || Array.isArray(input)) return 'invalid_config'
  if (raw.purpose === 'connection_probe') return sameKeys(input, ['kind']) && input.kind === 'connection_probe' ? null : 'invalid_config'
  if (!sameKeys(input, ['kind', 'context']) || input.kind !== 'analyst_context' || !input.context || typeof input.context !== 'object' || Array.isArray(input.context)) return 'invalid_config'
  try { assertJson(input.context) } catch { return 'invalid_config' }
  return Buffer.byteLength(JSON.stringify(input.context)) <= 16384 ? null : 'invalid_config'
}

function usageOf(value: { inputTokens?: number; outputTokens?: number; totalTokens?: number; cacheReadTokens?: number; cacheWriteTokens?: number; reasoningTokens?: number } | undefined) {
  if (!value) return { usage_state: 'unavailable' as const, usage: null }
  const fields = {
    input_uncached_tokens: value.inputTokens ?? null,
    output_tokens: value.outputTokens ?? null,
    total_tokens: value.totalTokens ?? null,
    cache_read_tokens: value.cacheReadTokens ?? null,
    cache_write_tokens: value.cacheWriteTokens ?? null,
    reasoning_tokens: value.reasoningTokens ?? null,
  }
  const legal = Object.values(fields).every(item => item === null || (Number.isSafeInteger(item) && item >= 0))
  return legal ? { usage_state: 'reported' as const, usage: fields } : { usage_state: 'invalid' as const, usage: null }
}

function httpClass(code: string, status: number | null): { code: string; transport: string } | null {
  if (code === 'AUTH' || status === 401 || status === 403) return { code: 'auth_rejected', transport: 'rejected' }
  if (code === 'QUOTA') return { code: 'quota_exceeded', transport: 'rejected' }
  if (code === 'RATE_LIMIT') return { code: 'rate_limited', transport: 'rejected' }
  if (code === 'INVALID_REQUEST' || status === 400 || status === 413) return { code: 'invalid_request', transport: 'rejected' }
  if (code === 'SERVER' || (status !== null && status >= 500)) return { code: 'provider_server_error', transport: 'rejected' }
  if (code === 'TIMEOUT') return { code: 'timeout', transport: 'unknown' }
  if (code === 'STREAM_CLOSED') return { code: 'incomplete_response', transport: 'unknown' }
  if (code === 'TRANSPORT') return { code: 'transport_error', transport: 'unknown' }
  return null
}

function analyst(text: string, command: string[], signal: AbortSignal): Promise<{ ok: boolean; output?: Json; code?: string }> {
  if (!command.length || signal.aborted) return Promise.resolve({ ok: false, code: signal.aborted ? 'timeout' : 'validator_unavailable' })
  return new Promise(resolve => {
    const child = spawn(command[0], [...command.slice(1), 'validate'], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: {
        PATH: process.env.PATH ?? '',
        PYTHONPATH: process.env.PYTHONPATH ?? '',
        PYTHONNOUSERSITE: '1',
      },
    })
    let out = ''
    let settled = false
    const done = (value: { ok: boolean; output?: Json; code?: string }) => {
      if (settled) return
      settled = true
      signal.removeEventListener('abort', onAbort)
      resolve(value)
    }
    const onAbort = () => { child.kill('SIGKILL'); done({ ok: false, code: 'timeout' }) }
    signal.addEventListener('abort', onAbort, { once: true })
    child.stdout.on('data', chunk => { out += chunk })
    child.stdin.end(text)
    child.on('close', status => {
      if (signal.aborted) return done({ ok: false, code: 'timeout' })
      if (status !== 0 || !out) return done({ ok: false, code: 'validator_unavailable' })
      try { done(JSON.parse(out) as { ok: boolean; output?: Json; code?: string }) }
      catch { done({ ok: false, code: 'validator_unavailable' }) }
    })
    child.on('error', () => done({ ok: false, code: 'validator_unavailable' }))
  })
}

function prompt(request: Receipt): string {
  if (request.purpose === 'connection_probe') return 'Reply with OK.'
  return JSON.stringify((request.input as Receipt).context)
}

async function aborted(signal: AbortSignal) {
  if (signal.aborted) return
  await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }))
}

function stopCode(signal: AbortSignal, external?: AbortSignal) {
  return external?.aborted ? 'cancelled' : signal.aborted ? 'timeout' : 'timeout'
}

export async function remoteMarkerNames(): Promise<string[]> {
  const ctx = new Context()
  await ctx.plugin(LlmRuntime)
  return remoteMethods(ctx.llm).map(marker => marker.method)
}

export function probeLate(): Promise<{ added: number; late: number; overwritten: boolean }> {
  const scope = executions.getStore()
  if (!scope) return Promise.resolve({ added: 0, late: 0, overwritten: false })
  const before = scope.sends
  return (async () => {
    try { await globalThis.fetch(ENDPOINT) } catch { /* closed execution fence */ }
    let overwritten = false
    if (scope.settled && scope.finish && scope.receipt) {
      try {
        scope.finish({ ...scope.receipt, output: 'late-other-owner', output_hash: null })
        overwritten = true
      } catch { overwritten = false }
    }
    return { added: scope.sends - before, late: scope.late, overwritten }
  })()
}

export async function runModel(raw: Receipt, dependencies: Dependencies): Promise<Receipt> {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return bareInvalid()
  let request: Receipt
  try { request = freeze(structuredClone(raw)) } catch { return bareInvalid() }
  const problem = validate(request)
  if (problem) return invalid(request, problem)
  let digest: string
  try { digest = canonicalHash(request as Json) } catch { return invalid(request, 'invalid_config') }
  const snapshot = request.snapshot as Receipt
  const external = dependencies.signal
  const deadline = new AbortController()
  const timer = setTimeout(() => deadline.abort(), snapshot.timeout_ms as number)
  const stop = new AbortController()
  const signal = external ? AbortSignal.any([deadline.signal, stop.signal, external]) : AbortSignal.any([deadline.signal, stop.signal])
  const scope: Scope = { open: false, sends: 0, late: 0, limit: null, handle: null, note: null, settled: false, receipt: null, finish: null }
  scopes.set(request.execution_id as string, scope)
  try {
    return await executions.run(scope, () => execute(request, snapshot, digest, dependencies, scope, signal, deadline.signal, external, stop))
  } finally {
    clearTimeout(timer)
    scope.open = false
  }
}

async function execute(request: Receipt, snapshot: Receipt, digest: string, dependencies: Dependencies, scope: Scope, signal: AbortSignal, deadline: AbortSignal, external: AbortSignal | undefined, stop: AbortController): Promise<Receipt> {
  const unsent = (code: string, stage: string) => receipt(request, { transport_state: 'not_sent', dispatch_count: scope.sends, error: { stage, code, http_status: null } })
  if (external?.aborted) return unsent('cancelled', 'dispatch')
  const claimed = dependencies.consumeOnce(request.execution_id as string, digest)
  if (claimed.kind === 'pending') return receipt(request, { transport_state: 'unknown', dispatch_count: claimed.dispatch_count as number, error: { stage: 'dispatch', code: 'duplicate_in_flight', http_status: null } })
  if (claimed.kind === 'conflict') return receipt(request, { error: { stage: 'dispatch', code: 'idempotency_conflict', http_status: null } })
  if (claimed.kind === 'terminal') {
    if (signal.aborted) return unsent(stopCode(signal, external), external?.aborted ? 'dispatch' : 'authorization')
    const allowed = await Promise.race([
      Promise.resolve(dependencies.isCurrent(snapshot)),
      aborted(signal).then(() => 'deadline' as const),
    ])
    if (allowed === 'deadline' || signal.aborted) return unsent(stopCode(signal, external), 'authorization')
    if (!allowed) return unsent('state_changed', 'authorization')
    return claimed.receipt as Receipt
  }
  const handle = claimed.claimHandle as string
  scope.handle = handle
  scope.note = count => dependencies.noteDispatch?.(handle, count)
  const finish = (value: Receipt) => {
    scope.receipt = value
    scope.finish = next => dependencies.finishOnce(handle, next)
    try {
      const stored = dependencies.finishOnce(handle, value)
      scope.settled = true
      scope.receipt = stored
      return stored
    } catch {
      return { ...value, error: { stage: 'receipt', code: 'internal_error', http_status: null }, output: null, output_hash: null }
    }
  }
  if (signal.aborted) return finish(unsent(stopCode(signal, external), 'authorization'))
  const first = await Promise.race([
    Promise.resolve(dependencies.isCurrent(snapshot)),
    aborted(signal).then(() => 'deadline' as const),
  ])
  if (first === 'deadline' || signal.aborted) return finish(unsent(stopCode(signal, external), 'authorization'))
  if (!first) return finish(unsent('state_changed', 'authorization'))
  const raced = await Promise.race([
    Promise.resolve(dependencies.resolveCredential(snapshot)).then(value => ({ kind: 'value' as const, value })),
    aborted(signal).then(() => ({ kind: 'abort' as const, value: null })),
  ])
  if (raced.kind === 'abort' || signal.aborted) {
    const code = stopCode(signal, external)
    return finish(unsent(code, code === 'cancelled' ? 'dispatch' : 'credential'))
  }
  if (raced.value == null) return finish(unsent('credential_missing', 'credential'))
  if (!KEY.test(raced.value)) return finish(unsent('credential_invalid', 'credential'))
  if (signal.aborted) return finish(unsent(stopCode(signal, external), 'credential'))
  const still = await Promise.race([
    Promise.resolve(dependencies.isCurrent(snapshot)),
    aborted(signal).then(() => 'deadline' as const),
  ])
  if (still === 'deadline' || signal.aborted) return finish(unsent(stopCode(signal, external), 'authorization'))
  if (!still) return finish(unsent('state_changed', 'authorization'))
  const key = raced.value
  let rawConfig: Record<string, unknown> = {
    protocol: 'chat-completions', baseURL: snapshot.base_url, apiKeyEnv: 'FIXTURE_KEY', thinking: 'disabled', reasoningEffort: 'off',
    maxTokens: snapshot.max_output_tokens, streamIdleTimeoutMs: dependencies.streamIdleTimeoutMs ?? 30_000,
    retryPolicy: { mode: 'normal', maxRetries: 0 },
    models: [{ id: snapshot.model, inputModalities: ['text'], contextWindow: 128000, maxTokens: snapshot.max_output_tokens }],
  }
  const ctx = new Context()
  await ctx.plugin(LlmRuntime)
  const adapter = new DeepSeekAdapter({
    options: () => resolveAdapterOptions(rawConfig),
    resolveApiKey: async () => key,
    resolveUserId: () => dependencies.userId as never,
    resolveFiles: () => new DeepSeekFileStore({ index: new DeepSeekUploadIndex(dependencies.indexPath) }),
    prepareExtensions: () => Promise.resolve({ fields: {}, accept: () => Promise.resolve() }),
  })
  ctx.llm.registerAdapter(['deepseek-official'], adapter)
  if (signal.aborted) return finish(unsent(stopCode(signal, external), 'dispatch'))
  scope.open = true
  transport.open = true
  const prepared = await ctx.llm.prepareCall({ provider: 'deepseek-official', model: snapshot.model as string, reasoningEffort: 'off' as never, maxTokens: snapshot.max_output_tokens as number }, signal)
  if (dependencies.replaceConfig) rawConfig = dependencies.replaceConfig
  let text = ''
  let tools = false
  let usage: ReturnType<typeof usageOf> = { usage_state: 'unavailable', usage: null }
  let finishReason: string | null = null
  let failure: { code?: string; status?: number } | null = null
  let emptyComplete = false
  const messages = [createMessage({ role: 'user', content: [{ type: 'text', text: prompt(request) }], source: { kind: 'user' } })]
  try {
    for await (const chunk of prepared.stream({ ...prepared.config, messages, signal })) {
      if (scope.limit) break
      if (chunk.type === 'text-delta') {
        const next = text + chunk.text
        if (Buffer.byteLength(next) > TEXT_LIMIT) { scope.limit = 'text'; scope.open = false; stop.abort(); break }
        text = next
      } else if (chunk.type === 'tool-call-delta') tools = true
      else if (chunk.type === 'usage') usage = usageOf(chunk.usage)
      else if (chunk.type === 'finish') {
        if (chunk.reason.kind === 'stop') finishReason = 'stop'
        else if (chunk.reason.kind === 'tool-calls') { finishReason = 'tool_calls'; tools = true }
        else if (chunk.reason.kind === 'max-tokens') finishReason = 'max_tokens'
        else if (chunk.reason.kind === 'aborted') { finishReason = 'cancelled'; failure = chunk.reason.failure }
        else if (chunk.reason.failure?.code === 'EMPTY_RESPONSE') { emptyComplete = true; finishReason = 'error' }
        else { finishReason = 'error'; failure = chunk.reason.failure }
      }
    }
  } catch (error) {
    const code = (error as { code?: string }).code
    if (code && !scope.limit) failure = { code }
  }
  scope.open = false
  const sends = scope.sends
  if (scope.limit) {
    return finish(receipt(request, {
      dispatch_count: sends, transport_state: 'complete', finish_reason: finishReason, content_state: 'invalid', ...usage,
      error: { stage: 'content', code: 'invalid_content', http_status: null }, output: null, output_hash: null,
    }))
  }
  if (failure || (signal.aborted && finishReason == null && !emptyComplete)) {
    const upstream = failure?.code ?? 'ABORTED'
    const status = typeof failure?.status === 'number' ? failure.status : null
    const mapped = upstream === 'ABORTED'
      ? { code: deadline.aborted && !external?.aborted ? 'timeout' : 'cancelled', transport: sends === 0 ? 'not_sent' : 'unknown' }
      : httpClass(upstream, status)
    if (!mapped) mappingGaps.push(upstream)
    const resolved = mapped ?? { code: 'internal_error', transport: sends === 0 ? 'not_sent' : 'unknown' }
    const stage = resolved.transport === 'rejected' ? 'http' : resolved.code === 'cancelled' ? 'dispatch' : resolved.code === 'invalid_content' ? 'content' : 'stream'
    return finish(receipt(request, {
      dispatch_count: sends, transport_state: resolved.transport, finish_reason: finishReason, ...usage,
      error: { stage, code: resolved.code, http_status: status },
    }))
  }
  if (signal.aborted && !emptyComplete) return finish(receipt(request, { dispatch_count: sends, transport_state: sends === 0 ? 'not_sent' : 'unknown', ...usage, error: { stage: 'stream', code: stopCode(signal, external), http_status: null } }))
  const allowed = await Promise.race([
    Promise.resolve(dependencies.isCurrent(snapshot)),
    aborted(signal).then(() => 'deadline' as const),
  ])
  if (allowed === 'deadline' || signal.aborted) return finish(receipt(request, { dispatch_count: sends, transport_state: 'unknown', finish_reason: finishReason, ...usage, error: { stage: 'authorization', code: stopCode(signal, external), http_status: null } }))
  if (!allowed) return finish(receipt(request, { dispatch_count: sends, transport_state: finishReason ? 'complete' : 'unknown', finish_reason: finishReason, ...usage, output: null, error: { stage: 'authorization', code: 'state_changed', http_status: null } }))
  let content: Receipt = { content_state: 'invalid', output: null }
  if (request.purpose === 'connection_probe') {
    const ok = finishReason === 'stop' && !tools && text.trim().length > 0 && !emptyComplete
    content = ok ? { content_state: 'probe_ok', output: text } : { content_state: 'invalid', output: null }
  } else if (finishReason === 'stop' && !tools && !emptyComplete) {
    const checked = await analyst(text, dependencies.analystCommand ?? [], signal)
    if (checked.code === 'timeout') return finish(receipt(request, { dispatch_count: sends, transport_state: 'complete', finish_reason: finishReason, content_state: 'not_checked', ...usage, error: { stage: 'content', code: 'timeout', http_status: null } }))
    content = checked.ok ? { content_state: 'analyst_valid', output: checked.output as Json } : { content_state: 'invalid', output: null }
  }
  const contentError = content.content_state === 'probe_ok' || content.content_state === 'analyst_valid' ? null : { stage: 'content', code: 'invalid_content', http_status: null }
  const usageError = contentError || usage.usage_state === 'reported' ? null : { stage: 'usage', code: usage.usage_state === 'invalid' ? 'usage_invalid' : 'usage_unavailable', http_status: null }
  const output = content.output as Json
  return finish(receipt(request, {
    dispatch_count: sends, transport_state: 'complete', finish_reason: finishReason, content_state: content.content_state as string,
    ...usage, error: contentError ?? usageError, output, output_hash: output == null ? null : canonicalHash({ output }),
  }))
}

export async function reusePrepared(raw: Receipt, dependencies: Dependencies): Promise<{ first: number; second: string | null; sends: number }> {
  const request = freeze(structuredClone(raw))
  const snapshot = request.snapshot as Receipt
  const scope: Scope = { open: true, sends: 0, late: 0, limit: null, handle: null, note: null, settled: false, receipt: null, finish: null }
  return executions.run(scope, async () => {
    const key = await dependencies.resolveCredential(snapshot)
    const ctx = new Context()
    await ctx.plugin(LlmRuntime)
    const adapter = new DeepSeekAdapter({
      options: () => resolveAdapterOptions({ protocol: 'chat-completions', baseURL: snapshot.base_url, thinking: 'disabled', reasoningEffort: 'off', maxTokens: snapshot.max_output_tokens, retryPolicy: { mode: 'normal', maxRetries: 0 }, models: [{ id: snapshot.model, inputModalities: ['text'] }] }),
      resolveApiKey: async () => key ?? '',
      resolveUserId: () => dependencies.userId as never,
      resolveFiles: () => new DeepSeekFileStore({ index: new DeepSeekUploadIndex(dependencies.indexPath) }),
      prepareExtensions: () => Promise.resolve({ fields: {}, accept: () => Promise.resolve() }),
    })
    ctx.llm.registerAdapter(['deepseek-official'], adapter)
    transport.open = true
    const prepared = await ctx.llm.prepareCall({ provider: 'deepseek-official', model: snapshot.model as string, reasoningEffort: 'off' as never, maxTokens: snapshot.max_output_tokens as number })
    const messages = [createMessage({ role: 'user', content: [{ type: 'text', text: 'Reply with OK.' }], source: { kind: 'user' } })]
    for await (const _chunk of prepared.stream({ ...prepared.config, messages })) { /* drain once */ }
    const first = scope.sends
    scope.open = true
    let second: string | null = null
    try { for await (const _chunk of prepared.stream({ ...prepared.config, messages })) { /* rejected before dispatch */ } }
    catch (error) { second = (error as { code?: string }).code ?? null }
    scope.open = false
    return { first, second, sends: scope.sends }
  })
}
