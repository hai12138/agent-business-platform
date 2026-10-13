import { createHash } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { Context } from '@deepseek-ai/cordis'
import LlmRuntime, { createMessage } from '@deepseek-ai/dsh-llm'
import { DeepSeekAdapter, DeepSeekFileStore, DeepSeekUploadIndex, resolveAdapterOptions } from '@deepseek-ai/dsh-llm-deepseek'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const KEY = /^[\x21-\x7E]+$/
const SNAPSHOT = ['owner_id','registry_id','credential_generation','policy_id','registry_revision','policy_revision','provider','model','base_url','protocol','timeout_ms','max_output_tokens','retry_limit','reasoning_effort','wire_stream']
const REQUEST = ['contract','execution_id','source_id','purpose','snapshot','input']
const RESPONSE_LIMIT = 262144
const TEXT_LIMIT = 65536
const ENDPOINT = 'https://api.deepseek.com/chat/completions'

type Json = null | boolean | number | string | Json[] | { [key: string]: Json }
type Receipt = Record<string, Json>
type Dependencies = {
  resolveCredential: (snapshot: Receipt) => Promise<string | null> | string | null
  isCurrent: (snapshot: Receipt) => Promise<boolean> | boolean
  consumeOnce: (executionId: string, digest: string) => Receipt
  finishOnce: (claimHandle: string, receipt: Receipt) => Receipt
  signal?: AbortSignal
  indexPath: string
  userId: string
  streamIdleTimeoutMs?: number
  replaceConfig?: Record<string, Json>
  analystCommand?: string[]
}

export const transport = { open: false, simulated: 0, blocked: 0, bodies: [] as Json[] }
export const mappingGaps: string[] = []
let fixture: (input: string, init: RequestInit) => Promise<Response> = async () => {
  throw Object.assign(new Error('offline_fixture_missing'), { code: 'OFFLINE' })
}

export function setFixture(next: (input: string, init: RequestInit) => Promise<Response>) { fixture = next }
export function resetTransport() { transport.open = false; transport.simulated = 0; transport.blocked = 0; transport.bodies = [] }

function blocked(code: string): never {
  transport.blocked += 1
  throw Object.assign(new Error(code), { code: 'OFFLINE' })
}

export function installFetch() {
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const href = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    if (href.startsWith('file:') || href.startsWith('http:')) blocked('offline_channel_blocked')
    if (!transport.open) blocked('offline_fenced')
    if (href !== ENDPOINT) blocked('offline_unexpected_url')
    transport.simulated += 1
    if (typeof init?.body === 'string') {
      try { transport.bodies.push(JSON.parse(init.body) as Json) } catch { transport.bodies.push(null) }
    }
    const response = await fixture(href, init ?? {})
    if (response.status >= 300 && response.status < 400) blocked('offline_redirect_blocked')
    if (!response.body) return response
    const reader = response.body.getReader()
    const signal = init?.signal
    let size = 0
    const stream = new ReadableStream<Uint8Array>({
      async pull(controller) {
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
        if (outcome.kind === 'abort') {
          await reader.cancel(signal?.reason).catch(() => undefined)
          const reason = signal?.reason
          controller.error(reason instanceof Error ? reason : Object.assign(new Error('aborted'), { name: 'AbortError' }))
          return
        }
        const chunk = outcome.value
        if (chunk.done) { controller.close(); return }
        size += chunk.value.byteLength
        if (size > RESPONSE_LIMIT) { transport.open = false; controller.error(Object.assign(new Error('limit'), { code: 'OUTPUT_LIMIT' })); return }
        controller.enqueue(chunk.value)
      },
      cancel(reason) { return reader.cancel(reason) },
    })
    return new Response(stream, { status: response.status, headers: response.headers })
  }
}

export function canonicalHash(value: Json): string {
  return createHash('sha256').update(canonical(value)).digest('hex')
}

function canonical(value: Json): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value)
  if (Array.isArray(value)) return '[' + value.map(item => canonical(item)).join(',') + ']'
  const keys = Object.keys(value).sort()
  return '{' + keys.map(key => JSON.stringify(key) + ':' + canonical(value[key] as Json)).join(',') + '}'
}

function snapshotHash(snapshot: Receipt): string {
  const copy = { ...snapshot }
  delete copy.integrity_hash
  delete copy.status
  return canonicalHash(copy as Json)
}

function invalid(request: Receipt, code = 'invalid_config'): Receipt {
  return receipt(request, { transport_state: 'not_sent', content_state: 'not_checked', dispatch_count: 0, error: { stage: 'configuration', code, http_status: null } })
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
  if (code === 'STREAM_CLOSED' || code === 'EMPTY_RESPONSE') return { code: 'incomplete_response', transport: 'unknown' }
  if (code === 'TRANSPORT' || code === 'OUTPUT_LIMIT') return { code: code === 'OUTPUT_LIMIT' ? 'invalid_content' : 'transport_error', transport: 'unknown' }
  return null
}

function analyst(text: string, command: string[]): { ok: boolean; output?: Json; code?: string } {
  const result = spawnSync(command[0], [...command.slice(1), 'validate'], { input: text, encoding: 'utf8' })
  if (result.status !== 0 || !result.stdout) return { ok: false, code: 'validator_unavailable' }
  return JSON.parse(result.stdout) as { ok: boolean; output?: Json; code?: string }
}

function prompt(request: Receipt): string {
  if (request.purpose === 'connection_probe') return 'Reply with OK.'
  return JSON.stringify((request.input as Receipt).context)
}

async function aborted(signal: AbortSignal) {
  if (signal.aborted) return
  await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }))
}

export async function runModel(raw: Receipt, dependencies: Dependencies): Promise<Receipt> {
  const request = structuredClone(raw)
  const problem = validate(request)
  if (problem) return invalid(request, problem)
  const snapshot = request.snapshot as Receipt
  const external = dependencies.signal
  if (external?.aborted) return receipt(request, { error: { stage: 'dispatch', code: 'cancelled', http_status: null } })
  const claimed = dependencies.consumeOnce(request.execution_id as string, canonicalHash(request as Json))
  if (claimed.kind === 'pending') return receipt(request, { transport_state: 'unknown', dispatch_count: claimed.dispatch_count as number, error: { stage: 'dispatch', code: 'duplicate_in_flight', http_status: null } })
  if (claimed.kind === 'conflict') return receipt(request, { error: { stage: 'dispatch', code: 'idempotency_conflict', http_status: null } })
  if (claimed.kind === 'terminal') {
    if (!await dependencies.isCurrent(snapshot)) return receipt(request, { error: { stage: 'authorization', code: 'state_changed', http_status: null } })
    return claimed.receipt as Receipt
  }
  const handle = claimed.claimHandle as string
  const finish = (value: Receipt) => {
    try { return dependencies.finishOnce(handle, value) } catch { return { ...value, error: { stage: 'receipt', code: 'internal_error', http_status: null }, output: null, output_hash: null } }
  }
  if (!await dependencies.isCurrent(snapshot)) return finish(receipt(request, { error: { stage: 'authorization', code: 'state_changed', http_status: null } }))
  const deadline = new AbortController()
  const timer = setTimeout(() => deadline.abort(), snapshot.timeout_ms as number)
  const signal = external ? AbortSignal.any([deadline.signal, external]) : deadline.signal
  try {
    const raced = await Promise.race([
      Promise.resolve(dependencies.resolveCredential(snapshot)).then(value => ({ kind: 'value' as const, value })),
      aborted(signal).then(() => ({ kind: 'abort' as const, value: null })),
    ])
    if (raced.kind === 'abort' || signal.aborted) {
      transport.open = false
      const code = external?.aborted && !deadline.signal.aborted ? 'cancelled' : 'timeout'
      return finish(receipt(request, { transport_state: 'unknown', error: { stage: code === 'cancelled' ? 'dispatch' : 'credential', code, http_status: null } }))
    }
    if (raced.value == null) return finish(receipt(request, { error: { stage: 'credential', code: 'credential_missing', http_status: null } }))
    if (!KEY.test(raced.value)) return finish(receipt(request, { error: { stage: 'credential', code: 'credential_invalid', http_status: null } }))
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
    transport.open = true
    const prepared = await ctx.llm.prepareCall({ provider: 'deepseek-official', model: snapshot.model as string, reasoningEffort: 'off' as never, maxTokens: snapshot.max_output_tokens as number }, signal)
    if (dependencies.replaceConfig) rawConfig = dependencies.replaceConfig
    let text = ''
    let tools = false
    let usage: ReturnType<typeof usageOf> = { usage_state: 'unavailable', usage: null }
    let finishReason: string | null = null
    let failure: { code?: string; status?: number } | null = null
    let limited = false
    const messages = [createMessage({ role: 'user', content: [{ type: 'text', text: prompt(request) }], source: { kind: 'user' } })]
    for await (const chunk of prepared.stream({ ...prepared.config, messages, signal })) {
      if (chunk.type === 'text-delta') {
        const next = text + chunk.text
        if (Buffer.byteLength(next) > TEXT_LIMIT) { limited = true; deadline.abort(); break }
        text = next
      } else if (chunk.type === 'tool-call-delta') tools = true
      else if (chunk.type === 'usage') usage = usageOf(chunk.usage)
      else if (chunk.type === 'finish') {
        if (chunk.reason.kind === 'stop') finishReason = 'stop'
        else if (chunk.reason.kind === 'tool-calls') { finishReason = 'tool_calls'; tools = true }
        else if (chunk.reason.kind === 'max-tokens') finishReason = 'max_tokens'
        else if (chunk.reason.kind === 'aborted') { finishReason = 'cancelled'; failure = chunk.reason.failure }
        else { finishReason = 'error'; failure = chunk.reason.failure }
      }
    }
    const sends = transport.simulated
    if (failure || limited || signal.aborted && finishReason == null) {
      const upstream = failure?.code ?? (limited ? 'OUTPUT_LIMIT' : 'ABORTED')
      const status = typeof failure?.status === 'number' ? failure.status : null
      const mapped = upstream === 'ABORTED'
        ? { code: deadline.signal.aborted && !external?.aborted ? 'timeout' : 'cancelled', transport: 'unknown' }
        : httpClass(upstream, status)
      if (!mapped) mappingGaps.push(upstream)
      const resolved = mapped ?? { code: 'internal_error', transport: 'unknown' }
      const stage = resolved.transport === 'rejected' ? 'http' : resolved.code === 'cancelled' ? 'dispatch' : resolved.code === 'invalid_content' ? 'content' : 'stream'
      return finish(receipt(request, {
        dispatch_count: sends, transport_state: resolved.transport, finish_reason: finishReason, ...usage,
        error: { stage, code: resolved.code, http_status: status },
      }))
    }
    if (!await dependencies.isCurrent(snapshot)) return finish(receipt(request, { dispatch_count: sends, transport_state: finishReason ? 'complete' : 'unknown', finish_reason: finishReason, ...usage, error: { stage: 'authorization', code: 'state_changed', http_status: null } }))
    let content: Receipt = { content_state: 'invalid', output: null }
    if (request.purpose === 'connection_probe') {
      const ok = finishReason === 'stop' && !tools && text.trim().length > 0
      content = ok ? { content_state: 'probe_ok', output: text } : { content_state: 'invalid', output: null }
    } else if (finishReason === 'stop' && !tools) {
      const checked = analyst(text, dependencies.analystCommand ?? [])
      content = checked.ok ? { content_state: 'analyst_valid', output: checked.output as Json } : { content_state: 'invalid', output: null }
    }
    const contentError = content.content_state === 'probe_ok' || content.content_state === 'analyst_valid' ? null : { stage: 'content', code: 'invalid_content', http_status: null }
    const usageError = contentError || usage.usage_state === 'reported' ? null : { stage: 'usage', code: usage.usage_state === 'invalid' ? 'usage_invalid' : 'usage_unavailable', http_status: null }
    const output = content.output as Json
    return finish(receipt(request, {
      dispatch_count: sends, transport_state: 'complete', finish_reason: finishReason, content_state: content.content_state as string,
      ...usage, error: contentError ?? usageError, output, output_hash: output == null ? null : canonicalHash({ output }),
    }))
  } finally {
    clearTimeout(timer)
    transport.open = false
  }
}

export async function reusePrepared(raw: Receipt, dependencies: Dependencies): Promise<{ first: number; second: string | null; sends: number }> {
  const request = structuredClone(raw)
  const snapshot = request.snapshot as Receipt
  const key = await dependencies.resolveCredential(snapshot)
  let fetchesAtSecond = 0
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
  const first = transport.simulated
  let second: string | null = null
  try { for await (const _chunk of prepared.stream({ ...prepared.config, messages })) { /* rejected before dispatch */ } }
  catch (error) { second = (error as { code?: string }).code ?? null }
  fetchesAtSecond = transport.simulated
  transport.open = false
  return { first, second, sends: fetchesAtSecond }
}
