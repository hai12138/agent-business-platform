import { expect, it } from 'vitest';
import { sessionOutcome } from './agent-runtime-test';

it('decodes the runtime-test session outcome and ignores anything else', () => {
  expect(sessionOutcome({ run_status: 'completed', reply: '请选择候选', reason: 'no_query_call', items: [] })).toEqual({ runStatus: 'completed', reply: '请选择候选', reason: 'no_query_call' });
  expect(sessionOutcome({ run_status: 'completed', reason: 'unknown-reason' })).toEqual({ runStatus: 'completed', reply: undefined, reason: undefined });
  expect(sessionOutcome(null)).toBeUndefined();
  expect(sessionOutcome([])).toBeUndefined();
});
