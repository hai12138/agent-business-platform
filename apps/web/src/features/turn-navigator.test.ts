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
  it('picks the last turn at or above the reading line, the first before any reaches it', () => {
    const tops = [{ id: 'a', top: 0 }, { id: 'b', top: 400 }, { id: 'c', top: 900 }];
    expect(currentTurnId(tops, 0)).toBe('a');
    expect(currentTurnId(tops, 380)).toBe('b');
    expect(currentTurnId(tops, 900)).toBe('c');
    expect(currentTurnId([{ id: 'x', top: 300 }], 0)).toBe('x');
    expect(currentTurnId([], 0)).toBeUndefined();
  });
});
