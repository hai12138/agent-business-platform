import { describe, expect, it } from 'vitest';
import { readSidebarState, sidebarKey, writeSidebarState } from './sidebar-state';

const memory = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), raw: m }; };

describe('sidebar collapse state', () => {
  it('defaults to both sections expanded and survives corrupt storage', () => {
    const s = memory();
    expect(readSidebarState(s, 'k')).toEqual({ conversations: true, todos: true });
    s.setItem('k', '{not json');
    expect(readSidebarState(s, 'k')).toEqual({ conversations: true, todos: true });
  });
  it('persists only the two booleans, keyed per agent and channel', () => {
    const s = memory();
    writeSidebarState(s, sidebarKey('a1', 'web'), { conversations: false, todos: true });
    expect(readSidebarState(s, sidebarKey('a1', 'web'))).toEqual({ conversations: false, todos: true });
    expect(readSidebarState(s, sidebarKey('a1', 'h5'))).toEqual({ conversations: true, todos: true });
    expect(readSidebarState(s, sidebarKey('a2', 'web'))).toEqual({ conversations: true, todos: true });
    expect(s.raw.get(sidebarKey('a1', 'web'))).toBe('{"conversations":false,"todos":true}');
  });
});
