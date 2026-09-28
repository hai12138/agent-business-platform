import { createHash, createHmac } from 'node:crypto';
import { request as httpRequest } from 'node:http';

export const callbackPath = '/internal/agent-invocations/execute';
export const callbackContract = 'platform-agent-invocation/1';
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const keys = (value, expected) => object(value) && Object.keys(value).length === expected.length &&
  expected.every(key => Object.hasOwn(value, key));
const hash = value => createHash('sha256').update(value).digest('hex');

export class ForwardingError extends Error {
  constructor(code, outcomeUnknown) {
    super(code);
    this.name = 'ForwardingError';
    this.code = code;
    this.outcome_unknown = outcomeUnknown;
  }
}

function validResult(value, invocation) {
  if (!keys(value, ['contract', 'invocation_ref', 'execution_id', 'trace_id', 'mode', 'result_ref', 'result']) ||
      value.contract !== callbackContract || !uuid.test(value.result_ref) ||
      !['invocation_ref', 'execution_id', 'trace_id', 'mode'].every(name => value[name] === invocation[name]))
    return false;
  return invocation.mode === 'query'
    ? keys(value.result, ['kind', 'data']) && value.result.kind === 'query' && object(value.result.data)
    : keys(value.result, ['kind', 'command_ref', 'state']) && value.result.kind === 'action' &&
      uuid.test(value.result.command_ref) &&
      ['pending', 'dispatching', 'succeeded', 'failed', 'outcome_unknown'].includes(value.result.state);
}

/** Fixed Platform callback transport. It carries references, never an actor or permission grant. */
export class PlatformForwardingTransport {
  #endpoint;
  #key;
  #timeout;

  constructor({ endpoint, key, timeoutMs = 2000 }) {
    let parsed;
    try { parsed = new URL(endpoint); }
    catch { throw new ForwardingError('invalid_forwarding_configuration', false); }
    if (parsed.protocol !== 'http:' || parsed.hostname !== '127.0.0.1' || !parsed.port ||
        parsed.username || parsed.password || parsed.pathname !== callbackPath || parsed.search ||
        parsed.hash || endpoint !== `http://127.0.0.1:${parsed.port}${callbackPath}` ||
        !Buffer.isBuffer(key) || key.length !== 32 || !Number.isInteger(timeoutMs) ||
        timeoutMs < 50 || timeoutMs > 30000)
      throw new ForwardingError('invalid_forwarding_configuration', false);
    this.#endpoint = parsed;
    this.#key = Buffer.from(key);
    this.#timeout = timeoutMs;
  }

  async execute(invocation, { signal } = {}) {
    if (!keys(invocation, ['invocation_ref', 'execution_id', 'trace_id', 'mode']) ||
        !['invocation_ref', 'execution_id', 'trace_id'].every(name => uuid.test(invocation[name])) ||
        !['query', 'action'].includes(invocation.mode))
      throw new ForwardingError('invalid_forwarding_input', false);
    const unknown = invocation.mode === 'action';
    if (signal?.aborted) throw new ForwardingError('platform_forward_cancelled', false);
    const body = Buffer.from(JSON.stringify({ invocation_ref: invocation.invocation_ref }));
    const timestamp = String(Math.floor(Date.now() / 1000));
    const canonical = `platform-dsh-forward/1\n${timestamp}\nPOST\n${callbackPath}\n${invocation.execution_id}\n${invocation.trace_id}\n${invocation.mode}\n${hash(body)}`;
    return await new Promise((resolve, reject) => {
      let settled = false;
      const finish = (error, value) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        signal?.removeEventListener('abort', abort);
        if (error) reject(error); else resolve(value);
      };
      const abort = () => {
        finish(new ForwardingError('platform_forward_cancelled', unknown));
        request.destroy();
      };
      const request = httpRequest(this.#endpoint, { method: 'POST', agent: false, headers: {
        'Content-Type': 'application/json', 'Content-Length': body.length,
        'X-Platform-Forward-Timestamp': timestamp,
        'X-Platform-Execution-Id': invocation.execution_id,
        'X-Platform-Trace-Id': invocation.trace_id,
        'X-Platform-Invocation-Mode': invocation.mode,
        'X-Platform-Forward-Signature': createHmac('sha256', this.#key).update(canonical).digest('hex'),
      } }, response => {
        if (response.statusCode !== 200 ||
            response.headers['content-type']?.split(';')[0].trim() !== 'application/json') {
          finish(new ForwardingError('platform_forward_rejected', unknown));
          response.destroy();
          return;
        }
        let size = 0;
        const chunks = [];
        response.on('data', chunk => {
          size += chunk.length;
          if (size > 65536) {
            finish(new ForwardingError('platform_forward_protocol_error', unknown));
            response.destroy();
          } else chunks.push(chunk);
        });
        response.on('error', () => finish(new ForwardingError('platform_forward_unavailable', unknown)));
        response.on('end', () => {
          try {
            const result = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            if (!validResult(result, invocation)) throw Error('invalid_result');
            finish(null, result);
          } catch { finish(new ForwardingError('platform_forward_protocol_error', unknown)); }
        });
      });
      const timer = setTimeout(() => {
        finish(new ForwardingError('platform_forward_timeout', unknown));
        request.destroy();
      }, this.#timeout);
      request.on('error', () => finish(new ForwardingError('platform_forward_unavailable', unknown)));
      signal?.addEventListener('abort', abort, { once: true });
      request.end(body);
    });
  }
}
