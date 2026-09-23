// Only this boundary imports DSH public package roots. No session/database/private APIs.
import { Context } from '@deepseek-ai/cordis';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import ToolRuntime, { defineTool } from '@deepseek-ai/dsh-tools';
const context = new Context();
const controller = new AbortController();
process.on('disconnect', () => process.exit(0));
process.on('message', message => { if (message.type === 'cancel') controller.abort(); });
await context.plugin(SystemPrompt);
await context.plugin(ToolRuntime);
for (const mode of ['query', 'action']) context.tools.register(defineTool({
  name: `conformance_${mode}`, description: 'Conformance only; no external effect or Business facts.',
  parameters: { value: { type: 'string', required: true },
    behavior: { type: 'string', enum: ['normal', 'empty', 'error', 'delay', 'noncooperative'] },
    delay_ms: { type: 'integer' } },
  output: { schema: { oneOf: [{ type: 'object', additionalProperties: true }, { type: 'null' }] },
    render: () => [] },
  async execute(args, execution) {
    if (args.behavior === 'delay' || args.behavior === 'noncooperative') await new Promise((resolve, reject) => {
      const timer = setTimeout(resolve, args.delay_ms ?? 1000);
      if (args.behavior === 'noncooperative') return;
      const abort = () => { clearTimeout(timer); reject(new Error('controlled_abort')); };
      if (execution.signal.aborted) abort();
      else execution.signal.addEventListener('abort', abort, { once: true });
    });
    if (args.behavior === 'error') throw Error('simulated tool failure; never disclose details');
    if (args.behavior === 'empty') return null;
    return mode === 'query' ? { value: args.value } : { accepted: true };
  },
}));
process.once('message', async request => {
  process.send({ type: 'running' });
  const result = await context.tools.execute({ signal: controller.signal,
    callId: request.execution_id, name: request.tool, arguments: request.input });
  process.send({ type: 'result', ok: !result.isError && Object.hasOwn(result, 'value'),
    aborted: controller.signal.aborted && result.isError, value: result.value ?? null });
  await context.fiber.dispose();
  process.disconnect();
});
