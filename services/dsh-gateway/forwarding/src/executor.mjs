import { fork } from 'node:child_process';
import { ForwardingError } from './transport.mjs';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const exact = (value, names) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).length === names.length && names.every(name => Object.hasOwn(value, name));

/** Parent boundary for one server-created, stored invocation. It never accepts a tool name. */
export class PlatformToolExecutor {
  #worker;
  #transport;
  #timeout;

  constructor({ workerPath, transport, timeoutMs = 5000 }) {
    if (typeof workerPath !== 'string' || !workerPath || typeof transport?.execute !== 'function' ||
        !Number.isInteger(timeoutMs) || timeoutMs < 50 || timeoutMs > 60000)
      throw new ForwardingError('invalid_executor_configuration', false);
    this.#worker = workerPath;
    this.#transport = transport;
    this.#timeout = timeoutMs;
  }

  async execute(invocation, { signal, hardSignal, onEvent = () => {} } = {}) {
    if (!exact(invocation, ['invocation_ref', 'execution_id', 'trace_id', 'mode']) ||
        !['invocation_ref', 'execution_id', 'trace_id'].every(name => uuid.test(invocation[name])) ||
        !['query', 'action'].includes(invocation.mode))
      throw new ForwardingError('invalid_forwarding_input', false);
    if (signal?.aborted || hardSignal?.aborted) throw new ForwardingError('platform_forward_cancelled', false);
    const stored = { ...invocation };
    const callback = new AbortController();
    return await new Promise((resolve, reject) => {
      let settled = false;
      let forwarded = false;
      let ready = false;
      let running = false;
      let value;
      const child = fork(this.#worker, [], { execArgv: [], windowsHide: true,
        env: { SystemRoot: process.env.SystemRoot ?? '', TEMP: process.env.TEMP ?? '' },
        stdio: ['ignore', 'ignore', 'ignore', 'ipc'] });
      const unknown = () => forwarded && stored.mode === 'action';
      const finish = (error, result) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
        hardSignal?.removeEventListener('abort', hardAbort);
        callback.abort();
        if (child.connected) child.disconnect();
        const deliver = () => { if (error) reject(error); else resolve(result); };
        if (!child.pid || child.exitCode !== null || child.signalCode !== null) deliver();
        else child.once('exit', deliver);
        child.kill();
      };
      const abort = () => {
        if (!running) { finish(new ForwardingError('platform_forward_cancelled', unknown())); return; }
        callback.abort();
        if (child.connected) child.send({ type: 'cancel' });
      };
      const hardAbort = () => finish(new ForwardingError('platform_tool_hard_cancelled', unknown()));
      const timer = setTimeout(() => finish(new ForwardingError('platform_tool_timeout', unknown())), this.#timeout);
      signal?.addEventListener('abort', abort, { once: true });
      hardSignal?.addEventListener('abort', hardAbort, { once: true });
      child.on('error', () => finish(new ForwardingError('platform_tool_unavailable', unknown())));
      child.on('exit', () => finish(new ForwardingError('platform_tool_closed', unknown())));
      child.on('message', async message => {
        if (settled) return;
        if (exact(message, ['type']) && message.type === 'ready' && !ready) {
          ready = true;
          child.send({ type: 'execute', execution_id: stored.execution_id,
            tool: `platform_${stored.mode}`, input: { invocation_ref: stored.invocation_ref } });
        } else if (exact(message, ['type']) && message.type === 'running' && ready && !running) {
          running = true;
          try { onEvent('running'); }
          catch { finish(new ForwardingError('platform_tool_event_failed', unknown())); }
        } else if (exact(message, ['type', 'mode', 'invocation_ref']) && message.type === 'forward' &&
            running && !forwarded && message.mode === stored.mode && message.invocation_ref === stored.invocation_ref) {
          forwarded = true;
          try {
            value = await this.#transport.execute(stored, { signal: callback.signal });
            if (!settled && child.connected) child.send({ type: 'forward_result', ok: true, value });
          } catch (error) {
            if (!signal?.aborted) finish(error instanceof ForwardingError ? error :
              new ForwardingError('platform_forward_unavailable', unknown()));
          }
        } else if (exact(message, ['type', 'ok', 'aborted']) && message.type === 'result') {
          if (message.aborted === true && signal?.aborted)
            finish(new ForwardingError('platform_forward_cancelled', unknown()));
          else if (message.ok === true && value) finish(null, value);
          else finish(new ForwardingError('platform_tool_failed', unknown()));
        } else finish(new ForwardingError('platform_tool_protocol_error', unknown()));
      });
    });
  }
}
