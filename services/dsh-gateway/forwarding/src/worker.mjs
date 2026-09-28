// Isolated DSH worker: public ToolRuntime roots and IPC only. No key or network configuration.
import { Context } from '@deepseek-ai/cordis';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import ToolRuntime from '@deepseek-ai/dsh-tools';
import { registerPlatformTools } from './tools.mjs';

const context = new Context();
const controller = new AbortController();
let reply;
process.on('disconnect', () => process.exit(0));
process.on('message', message => {
  if (message?.type === 'cancel') controller.abort();
  else if (message?.type === 'forward_result') reply?.(message);
});
await context.plugin(SystemPrompt);
await context.plugin(ToolRuntime);
registerPlatformTools(context, (reference, signal) => new Promise((resolve, reject) => {
  const abort = () => { reply = undefined; reject(Error('forward_cancelled')); };
  if (signal.aborted) { abort(); return; }
  signal.addEventListener('abort', abort, { once: true });
  reply = message => {
    reply = undefined;
    signal.removeEventListener('abort', abort);
    if (message.ok === true) resolve(message.value); else reject(Error('forward_failed'));
  };
  process.send({ type: 'forward', ...reference });
}));
process.once('message', async request => {
  if (request?.type !== 'execute') { process.disconnect(); return; }
  process.send({ type: 'running' });
  const result = await context.tools.execute({ signal: controller.signal,
    callId: request.execution_id, name: request.tool, arguments: request.input });
  process.send({ type: 'result', ok: !result.isError && Object.hasOwn(result, 'value'),
    aborted: controller.signal.aborted && Boolean(result.isError) });
  await context.fiber.dispose();
  process.disconnect();
});
process.send({ type: 'ready' });
