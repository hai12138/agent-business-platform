import assert from 'node:assert/strict';
import test from 'node:test';
import { Context } from '@deepseek-ai/cordis';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import ToolRuntime from '@deepseek-ai/dsh-tools';
import { registerPlatformTools } from './src/tools.mjs';

const invocationRef = '40000000-0000-4000-8000-000000000001';
const executionId = '40000000-0000-4000-8000-000000000002';

test('public DSH tools accept only invocation_ref and have fixed query/action modes', async () => {
  const context = new Context();
  await context.plugin(SystemPrompt);
  await context.plugin(ToolRuntime);
  const requests = [];
  registerPlatformTools(context, async request => {
    requests.push(request);
    return { receipt: 'synthetic-ipc-boundary-result' };
  });
  try {
    for (const mode of ['query', 'action']) {
      const result = await context.tools.execute({ signal: new AbortController().signal,
        callId: executionId, name: `platform_${mode}`, arguments: { invocation_ref: invocationRef } });
      assert.equal(Boolean(result.isError), false);
      assert.deepEqual(result.value, { receipt: 'synthetic-ipc-boundary-result' });
    }
    assert.deepEqual(requests, [
      { mode: 'query', invocation_ref: invocationRef }, { mode: 'action', invocation_ref: invocationRef },
    ]);
    for (const input of [{}, { invocation_ref: 'not-uuid' },
      { invocation_ref: invocationRef, actor: executionId }, { invocation_ref: invocationRef, fields: {} },
      { invocation_ref: invocationRef, mode: 'action' }, { invocation_ref: invocationRef, url: 'http://elsewhere' },
      { invocation_ref: invocationRef, secret: 'synthetic' },
    ]) {
      const result = await context.tools.execute({ signal: new AbortController().signal,
        callId: executionId, name: 'platform_query', arguments: input });
      assert.equal(result.isError, true);
    }
    for (const name of ['conformance_query', 'platform_query_alias']) {
      const result = await context.tools.execute({ signal: new AbortController().signal,
        callId: executionId, name, arguments: { invocation_ref: invocationRef } });
      assert.equal(result.isError, true);
    }
    assert.equal(requests.length, 2);
  } finally { await context.fiber.dispose(); }
});
