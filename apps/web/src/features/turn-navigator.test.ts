import { describe, expect, it } from 'vitest';
import { currentTurnId, navigatorVisible, truncateTurn } from './turn-navigator';

describe('turn navigator rules', () => {
  it('shows only with at least 3 user turns, a 1280px viewport and never on H5', () => {
    expect(navigatorVisible(3, 1280, false)).toBe(true);
    expect(navigatorVisible(2, 1586, false)).toBe(false);
    expect(navigatorVisible(5, 1279, false)).toBe(false);
    expect(navigatorVisible(9, 1586, true)).toBe(false);
  });
  it('truncates to one line of about 18 characters with an ellipsis', () => {
    expect(truncateTurn('你好')).toBe('你好');
    expect(truncateTurn('请用三句话介绍你自己并说明你能处理哪些业务')).toBe('请用三句话介绍你自己并说明你能处理哪…');
    expect(truncateTurn('a\n\n  b   c')).toBe('a b c');
    expect(Array.from(truncateTurn('一二三四五六七八九十一二三四五六七八九十')).length).toBe(19);
  });
  it('picks the latest turn whose top is above the visible bottom, the first before any qualifies', () => {
    const tops = [{ id: 'a', top: 0 }, { id: 'b', top: 400 }, { id: 'c', top: 1000 }];
    expect(currentTurnId(tops, 0, 600)).toBe('b');
    expect(currentTurnId(tops, 500, 600)).toBe('c');
    expect(currentTurnId([{ id: 'a', top: 0 }, { id: 'b', top: 100 }], 2000, 600)).toBe('b');
    expect(currentTurnId([{ id: 'x', top: 900 }], 0, 600)).toBe('x');
    expect(currentTurnId(tops, 0, 600, 0)).toBe('b');
    expect(currentTurnId([], 0, 600)).toBeUndefined();
  });

});
