import { describe, expect, it } from 'vitest';
import { addLeftover, readLeftovers, removeLeftovers } from './prep-leftovers';

const store = () => {
  const memory = new Map<string, string>();
  return { memory, getItem: (k: string) => memory.get(k) ?? null, setItem: (k: string, v: string) => { memory.set(k, v); }, removeItem: (k: string) => { memory.delete(k); } };
};
const a = 'a8100000-0000-4000-8000-000000000001', b = 'a8100000-0000-4000-8000-000000000002';

describe('preparation leftovers', () => {
  it('appends ids per user and business as instances are created, without duplicates', () => {
    const s = store();
    addLeftover('u1', 'b1', a, s); addLeftover('u1', 'b1', b, s); addLeftover('u1', 'b1', a, s); addLeftover('u2', 'b1', a, s);
    expect(readLeftovers('u1', 'b1', s)).toEqual([a, b]);
    expect(readLeftovers('u2', 'b1', s)).toEqual([a]);
    expect(readLeftovers('u1', 'b2', s)).toEqual([]);
  });
  it('removes cleaned ids and drops the key once empty', () => {
    const s = store();
    addLeftover('u', 'b', a, s); addLeftover('u', 'b', b, s);
    removeLeftovers('u', 'b', [a], s);
    expect(readLeftovers('u', 'b', s)).toEqual([b]);
    removeLeftovers('u', 'b', [b], s);
    expect(s.memory.size).toBe(0);
  });
  it('ignores damaged storage and non-id values and works without storage', () => {
    const s = store();
    s.memory.set('routing-prep-leftovers:u:b', '{not json');
    expect(readLeftovers('u', 'b', s)).toEqual([]);
    s.memory.set('routing-prep-leftovers:u:b', JSON.stringify([a, 'x', 3]));
    expect(readLeftovers('u', 'b', s)).toEqual([a]);
    expect(readLeftovers('u', 'b', undefined)).toEqual([]);
    expect(() => addLeftover('u', 'b', a, undefined)).not.toThrow();
  });
});
