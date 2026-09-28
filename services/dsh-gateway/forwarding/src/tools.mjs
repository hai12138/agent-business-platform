// DSH public root only. Neither an actor nor a Platform endpoint is tool input.
import { defineTool } from '@deepseek-ai/dsh-tools';

const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

/** Register the only two Platform forwarding tools; the supplied boundary is IPC. */
export function registerPlatformTools(context, forward) {
  for (const mode of ['query', 'action']) context.tools.register(defineTool({
    name: `platform_${mode}`,
    description: 'Resolve a stored Platform invocation reference; never creates authority or business completion.',
    parameters: { invocation_ref: { type: 'string', required: true } },
    output: { schema: { type: 'object', additionalProperties: true }, render: () => [] },
    async execute(args, execution) {
      if (!args || Object.keys(args).length !== 1 || !Object.hasOwn(args, 'invocation_ref') ||
          !uuid.test(args.invocation_ref)) throw Error('invalid_invocation_reference');
      return await forward({ mode, invocation_ref: args.invocation_ref }, execution.signal);
    },
  }));
}
