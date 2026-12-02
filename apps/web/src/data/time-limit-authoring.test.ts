import { expect, it } from 'vitest';
import { decodeBlueprint, realBlueprint } from './business-api';
import { decodeTimeLimitStatus, isTimeLimit, timeLimitText } from './time-limit';
import { currentTimeLimit, processTimeLimitLine, stepTimeLimitLine, timeLimitInterview, timeLimitProposal, validateTimeLimit } from './time-limit-authoring';
import { fixture } from './runtime-role-authoring.fixture';
import { limitOf } from '../features/TimeLimitEditor';
import { timeLimitSentence } from '../features/TimeLimitLine';

it.each([[{ amount: 1, unit: 'minute' }, true], [{ amount: 9999, unit: 'week' }, true], [{ amount: 0, unit: 'hour' }, false], [{ amount: 10000, unit: 'day' }, false],
  [{ amount: 1.5, unit: 'day' }, false], [{ amount: '2', unit: 'day' }, false], [{ amount: 2, unit: 'workday' }, false], [{ amount: 2 }, false], [{ amount: 2, unit: 'day', x: 1 }, false], [null, false]])('validates %j like the server (%s)', (value, ok) => {
  expect(isTimeLimit(value)).toBe(ok);
  if (!ok && value) expect(() => validateTimeLimit(value as never)).toThrow();
});

it('shows a limit as text and builds the editor value', () => {
  expect(timeLimitText({ amount: 2, unit: 'day' })).toBe('2 天');
  expect(timeLimitText(null)).toBe('无时限');
  expect(limitOf(false, '5', 'hour')).toBeNull();
  expect(limitOf(true, '5', 'hour')).toEqual({ amount: 5, unit: 'hour' });
});

it('decodes the runtime status and rejects a malformed one', () => {
  expect(decodeTimeLimitStatus(undefined)).toBeUndefined();
  expect(decodeTimeLimitStatus({ amount: 2, unit: 'hour', due_at: '2026-12-02T10:00:00Z', overdue: true })).toMatchObject({ overdue: true });
  expect(() => decodeTimeLimitStatus({ amount: 0, unit: 'hour', due_at: 'x', overdue: false })).toThrow();
  expect(timeLimitSentence({ amount: 2, unit: 'hour', due_at: '2026-12-02T02:00:00Z', overdue: false })).toBe('办理时限：2 小时，应于 2026-12-02 10:00 前办结');
});

it('writes a node limit and a process limit as a new draft revision with only a workflow revision bump', () => {
  const f = fixture();
  expect(currentTimeLimit(realBlueprint(f.record), { kind: 'node', nodeId: 'handle' })).toBeNull();
  const node = timeLimitInterview(f.record, { kind: 'node', nodeId: 'handle' }, { amount: 2, unit: 'day' }, f.history);
  const [runtime, workflow] = node.operations;
  if (runtime.kind !== 'set_runtime_definition' || workflow.kind !== 'set_workflow') throw Error();
  expect(runtime.value.human_tasks[0].time_limit).toEqual({ amount: 2, unit: 'day' });
  expect(runtime.value.human_tasks[1].time_limit).toBeUndefined();
  expect(workflow.value.revision).toBeGreaterThan(realBlueprint(f.record).workflow!.revision);
  const process = timeLimitInterview(f.record, { kind: 'process' }, { amount: 1, unit: 'week' }, f.history);
  const [rt] = process.operations;
  if (rt.kind !== 'set_runtime_definition') throw Error();
  expect(rt.value.process_time_limit).toEqual({ amount: 1, unit: 'week' });
  expect(() => decodeBlueprint({ ...f.blueprint, runtime_definition: rt.value })).not.toThrow();
});

it('refuses an invalid, unchanged or unknown-node limit', () => {
  const f = fixture();
  expect(() => timeLimitInterview(f.record, { kind: 'process' }, { amount: 0, unit: 'day' }, f.history)).toThrow();
  expect(() => timeLimitInterview(f.record, { kind: 'process' }, null, f.history)).toThrow('未变化');
  expect(() => timeLimitInterview(f.record, { kind: 'node', nodeId: 'missing' }, { amount: 1, unit: 'day' }, f.history)).toThrow();
});

it('removes a limit and the blueprint decoder rejects malformed limits', () => {
  const f = fixture();
  const withLimit = structuredClone(f.blueprint);
  withLimit.runtime_definition.human_tasks[0].time_limit = { amount: 3, unit: 'hour' };
  expect(() => decodeBlueprint(withLimit)).not.toThrow();
  const bad = structuredClone(f.blueprint) as typeof f.blueprint & { runtime_definition: { process_time_limit?: unknown } };
  bad.runtime_definition.process_time_limit = { amount: 99999, unit: 'hour' };
  expect(() => decodeBlueprint(bad)).toThrow('办理时限无效');
  const task = structuredClone(f.blueprint);
  (task.runtime_definition.human_tasks[0] as { time_limit?: unknown }).time_limit = { amount: 1, unit: 'month' };
  expect(() => decodeBlueprint(task)).toThrow('办理时限无效');
});

it('verifies a proposal only when it changes limits and the workflow revision', () => {
  const f = fixture();
  const interview = timeLimitInterview(f.record, { kind: 'process' }, { amount: 1, unit: 'week' }, f.history);
  const [runtime, workflow] = interview.operations;
  if (runtime.kind !== 'set_runtime_definition' || workflow.kind !== 'set_workflow') throw Error();
  const proposed = decodeBlueprint({ ...f.blueprint, runtime_definition: runtime.value, workflow: workflow.value });
  expect(proposed.runtime_definition!.process_time_limit).toEqual({ amount: 1, unit: 'week' });
  const tampered = structuredClone(runtime.value);
  tampered.human_tasks[0].actions[0].actor = 'applicant';
  expect(() => timeLimitProposal(f.record, { ...interview, operations: [{ kind: 'set_runtime_definition', value: tampered }, workflow] }, f.record, 'x')).toThrow();
});

it('shows the node and process limits on the wizard step cards only when set', () => {
  const f = fixture();
  const blueprint = structuredClone(f.blueprint);
  expect(stepTimeLimitLine(blueprint, 'handle')).toBe('');
  expect(processTimeLimitLine(blueprint)).toBe('');
  blueprint.runtime_definition.human_tasks[0].time_limit = { amount: 1, unit: 'minute' };
  blueprint.runtime_definition.process_time_limit = { amount: 3, unit: 'minute' };
  expect(stepTimeLimitLine(blueprint, 'handle')).toBe('办理时限：1 分钟');
  expect(processTimeLimitLine(blueprint)).toBe('流程整体时限：3 分钟');
});
