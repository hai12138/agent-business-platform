import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { decodeRuntimeInstancePage, decodeRuntimeTaskPage } from '../data/workflow-runtime';
import { TimeLimitLine } from './TimeLimitLine';

const status = { amount: 2, unit: 'hour' as const, due_at: '2026-12-02T02:00:00Z' };

it('shows the limit and the due time, and the overdue tag only when overdue', () => {
  const open = renderToStaticMarkup(<TimeLimitLine status={{ ...status, overdue: false }} />);
  expect(open).toContain('办理时限：2 小时，应于 2026-12-02 10:00 前办结');
  expect(open).not.toContain('已超时');
  expect(renderToStaticMarkup(<TimeLimitLine status={{ ...status, overdue: true }} />)).toContain('已超时');
  expect(renderToStaticMarkup(<TimeLimitLine />)).toBe('');
  const whole = renderToStaticMarkup(<TimeLimitLine status={{ amount: 3, unit: 'minute', due_at: '2026-12-02T02:00:00Z', overdue: false }} process />);
  expect(whole).toContain('流程时限：3 分钟，应于 2026-12-02 10:00 前办结');
  expect(whole).not.toContain('办理时限');
});

const id = 'a1000000-0000-4000-8000-000000000001';
const task = { id, instance_id: id, engine_task_id: 'e', node_id: 'n', state: 'assigned', participants: [], candidate_ids: [], pending_command_id: null, revision: 1, error_code: null, created_at: 'a', updated_at: 'b' };

it('reads the optional task time limit and rejects a malformed one', () => {
  expect(decodeRuntimeTaskPage({ items: [task], next_cursor: null }).items[0].time_limit).toBeUndefined();
  const limited = decodeRuntimeTaskPage({ items: [{ ...task, time_limit: { ...status, overdue: true } }], next_cursor: null });
  expect(limited.items[0].time_limit).toMatchObject({ amount: 2, overdue: true });
  expect(() => decodeRuntimeTaskPage({ items: [{ ...task, time_limit: { amount: 0, unit: 'hour', due_at: 'x', overdue: true } }], next_cursor: null })).toThrow();
  expect(decodeRuntimeInstancePage({ items: [], next_cursor: null }).items).toEqual([]);
});
