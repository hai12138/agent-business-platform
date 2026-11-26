// D0 spike: DSH ReactLoopAgent in a network-denied child. Parent (Python) owns HTTP, tools and history.
// No shell/fs/MCP/ask-user plugin is mounted; tools come from the start frame and execute over IPC.
import net from 'node:net'
import { Context } from '@deepseek-ai/cordis'
import LlmRuntime, { createAssistantMessage, createSystemMessage, createToolResultMessage, createUserMessage, ToolCallId } from '@deepseek-ai/dsh-llm'
import { DeepSeekAdapter, DeepSeekFileStore, DeepSeekUploadIndex, resolveAdapterOptions } from '@deepseek-ai/dsh-llm-deepseek'
import SessionStore, { SessionId } from '@deepseek-ai/dsh-session'
import SessionProjectionRegistry from '@deepseek-ai/dsh-session-projection'
import SystemPrompt from '@deepseek-ai/dsh-system-prompt'
import ToolRuntime from '@deepseek-ai/dsh-tools'
import AgentRegistry from '@deepseek-ai/dsh-agent'
import AgentLoop from '@deepseek-ai/dsh-agent-loop'

const ENDPOINT_PREFIX = 'https://api.deepseek.com/'
const realConnect = net.connect.bind(net)
const out = (frame: unknown) => process.stdout.write(JSON.stringify(frame) + '\n')
for (const method of ['log', 'warn', 'error', 'info', 'debug'] as const) console[method] = () => {}

type Waiter = (frame: any) => void
const waiters = new Map<string, Waiter>()
const streams = new Map<string, ReadableStreamDefaultController<Uint8Array>>()
let serial = 0
let startFrame: ((frame: any) => void) | undefined
let handle: any
const abort = new AbortController()

process.stdin.setEncoding('utf8')
let buffer = ''
process.stdin.on('data', chunk => {
  buffer += chunk
  for (;;) {
    const newline = buffer.indexOf('\n')
    if (newline < 0) break
    const frame = JSON.parse(buffer.slice(0, newline))
    buffer = buffer.slice(newline + 1)
    if (frame.type === 'start') startFrame?.(frame)
    else if (frame.type === 'cancel') { abort.abort(); handle?.agent.cancel({ kind: 'user' }) }
    else if (frame.type === 'http_response' || frame.type === 'tool_result') waiters.get(frame.id)?.(frame)
    else if (frame.type === 'http_chunk') streams.get(frame.id)?.enqueue(new TextEncoder().encode(frame.data))
    else if (frame.type === 'http_end') { streams.get(frame.id)?.close(); streams.delete(frame.id) }
  }
})
process.stdin.on('end', () => { abort.abort(); handle?.agent.cancel({ kind: 'parent' }) })

const wait = (id: string, signal?: AbortSignal) => new Promise<any>((resolve, reject) => {
  waiters.set(id, frame => { waiters.delete(id); resolve(frame) })
  signal?.addEventListener('abort', () => { waiters.delete(id); reject(Object.assign(new Error('aborted'), { name: 'AbortError' })) }, { once: true })
})

// Every model step is exactly one HTTP callback to the parent; the parent owns TLS/credentials/ledger claims.
let httpSteps = 0
globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const href = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
  if (!href.startsWith(ENDPOINT_PREFIX) || init?.method !== 'POST' || typeof init.body !== 'string') throw new Error('host_request_invalid')
  const id = 'h' + (++serial)
  httpSteps += 1
  const head = wait(id, init.signal ?? undefined)
  out({ type: 'http_request', id, step: httpSteps, url: href, body: init.body })
  init.signal?.addEventListener('abort', () => out({ type: 'http_abort', id }), { once: true })
  const response = await head
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of response.chunks ?? []) controller.enqueue(new TextEncoder().encode(chunk))
      if (response.streaming) { streams.set(id, controller); init.signal?.addEventListener('abort', () => controller.error(Object.assign(new Error('aborted'), { name: 'AbortError' })), { once: true }) }
      else controller.close()
    },
  })
  return new Response(body, { status: response.status, headers: { 'content-type': 'text/event-stream' } })
}


// Neutral transcript -> DSH seed events, built only from public message builders and documented event shapes.
type Item = { role: 'user' | 'assistant'; text: string } | { role: 'tool_call'; call_id: string; name: string; input: unknown } | { role: 'tool_result'; call_id: string; content: unknown; is_error?: boolean }
function transcriptToSeed(items: Item[], provider: string, model: string, system: string): unknown[] {
  const events: any[] = []
  let turn = 0
  let step = 0
  let stepOpen = false
  let turnOpen = false
  let assistantInStep = false
  const push = (type: string, data: unknown, extra: Record<string, unknown> = {}) =>
    events.push({ type, seq: events.length, time: Date.now(), data, ...extra })
  const closeStep = () => { if (stepOpen) push('step/end', { turn, step }); stepOpen = false; assistantInStep = false }
  const closeTurn = () => { closeStep(); if (turnOpen) push('turn/end', { turn, reason: { kind: 'completed' } }); turnOpen = false }
  const openStep = () => { step += 1; push('step/start', { turn, step }); stepOpen = true }
  const source = { provider, model }
  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    if (item.role === 'user') {
      closeTurn()
      turn += 1; step = 0; turnOpen = true
      push('turn/start', { turn })
      openStep()
      if (turn === 1) push('system/message', { turn, step, message: createSystemMessage(system, 'platform-agent-host') }, { surfaceOp: 'append' })
      push('user/message', createUserMessage({ content: [{ type: 'text', text: item.text }], source: { kind: 'user' } }), { surfaceOp: 'append' })
    } else if (item.role === 'assistant' || item.role === 'tool_call') {
      if (assistantInStep) { closeStep(); openStep() }
      const content: any[] = []
      let j = i
      if (items[j].role === 'assistant') { content.push({ type: 'text', text: (items[j] as any).text }); j++ }
      const calls: Item[] = []
      while (j < items.length && items[j].role === 'tool_call') { calls.push(items[j]); j++ }
      for (const call of calls as any[]) content.push({ type: 'tool-call', id: ToolCallId(call.call_id), name: call.name, arguments: JSON.stringify(call.input) })
      push('assistant/message', { turn, step, message: createAssistantMessage({ content, source }), stream: [] }, { surfaceOp: 'append' })
      for (const call of calls as any[]) push('tool/call', { turn, step, callId: ToolCallId(call.call_id), name: call.name, arguments: JSON.stringify(call.input) })
      assistantInStep = true
      i = j - 1
    } else {
      const text = typeof item.content === 'string' ? item.content : JSON.stringify(item.content)
      push('tool/result', { turn, step, message: createToolResultMessage({ callId: ToolCallId(item.call_id), content: [{ type: 'text', text }], isError: item.is_error === true }) }, { surfaceOp: 'append' })
    }
  }
  closeTurn()
  return events
}

const start: any = await new Promise(resolve => { startFrame = resolve })

const probe = await new Promise<any>(resolve => {
  if (!start.net_probe_port) return resolve(null)
  const socket = realConnect({ host: '127.0.0.1', port: start.net_probe_port })
  socket.once('connect', () => { socket.destroy(); resolve({ connected: true }) })
  socket.once('error', (error: any) => resolve({ connected: false, code: error.code }))
})
out({ type: 'ready', env_keys: Object.keys(process.env), net_probe: probe })

const ctx = new Context()
await ctx.plugin(LlmRuntime)
await ctx.plugin(SessionStore)
await ctx.plugin(SessionProjectionRegistry)
await ctx.plugin(SystemPrompt, { includeHarnessIdentity: false, includeRuntimeContext: false, personaPrefix: start.system })
await ctx.plugin(ToolRuntime)
await ctx.plugin(AgentRegistry)
await ctx.plugin(AgentLoop, { agents: [] })

const rawConfig = {
  protocol: 'chat-completions', baseURL: 'https://api.deepseek.com', apiKeyEnv: 'PLACEHOLDER_KEY', thinking: 'disabled',
  ...(start.max_tokens === undefined ? {} : { maxTokens: start.max_tokens }), streamIdleTimeoutMs: start.idle_timeout_ms ?? 30000, retryPolicy: { mode: 'normal', maxRetries: 0 },
  models: [{ id: start.model, inputModalities: ['text'], contextWindow: 128000, ...(start.max_tokens === undefined ? {} : { maxTokens: start.max_tokens }) }],
}
const adapter = new DeepSeekAdapter({
  options: () => resolveAdapterOptions(rawConfig as never),
  resolveApiKey: async () => 'placeholder-never-sent',
  resolveUserId: () => '00000000-0000-4000-8000-000000000001' as never,
  resolveFiles: () => new DeepSeekFileStore({ index: new DeepSeekUploadIndex(start.index_path) }),
  prepareExtensions: () => Promise.resolve({ fields: {}, accept: () => Promise.resolve() }),
})
ctx.llm.registerAdapter(['deepseek-official'], adapter)

for (const tool of start.tools as { name: string; description: string; parameters: any }[]) {
  ctx.tools.register({
    name: tool.name,
    description: tool.description,
    parameters: tool.parameters,
    output: { schema: { type: 'object' } as never, render: (_args: unknown, value: unknown) => [{ type: 'text', text: JSON.stringify(value) }] },
    async execute(args: unknown, exec: { signal: AbortSignal }) {
      const id = 't' + (++serial)
      const pending = wait(id, exec.signal)
      out({ type: 'tool_request', id, name: tool.name, args })
      exec.signal.addEventListener('abort', () => out({ type: 'tool_abort', id }), { once: true })
      const reply = await pending
      if (reply.error) throw new Error(String(reply.error))
      return reply.result
    },
  } as never)
}

// Session events repeat the whole streamed message per delta (quadratic bytes) and the parent never reads them.
handle = await ctx.agents.create({
  sessionId: SessionId(start.session_id),
  ...(start.transcript?.length ? { seed: transcriptToSeed(start.transcript, 'deepseek-official', start.model, start.system) } : start.seed?.length ? { seed: start.seed } : {}),
  agentOptions: { provider: 'deepseek-official', model: start.model },
} as never)
handle.agent.followup(createUserMessage({ content: [{ type: 'text', text: start.text }], source: { kind: 'user' } }))
await handle.agent.whenIdle()
out({ type: 'turn_end', http_steps: httpSteps, aborted: abort.signal.aborted })
await handle.dispose()
await new Promise<void>(resolve => process.stdout.write('', () => resolve()))
process.exit(0)
