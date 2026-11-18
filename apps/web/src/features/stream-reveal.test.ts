import { describe, expect, it } from 'vitest';
import { nextRevealLength, splitPartial } from './stream-reveal';

const run = (target: number, ended: boolean, seconds: number, start = 0, reduced = false) => {
  let shown = start;
  for (let t = 0; t < seconds * 1000; t += 16) shown = nextRevealLength({ shown, target, dtMs: 16, ended, reduced });
  return shown;
};

describe('streaming reveal rate', () => {
  it('reveals at the steady base rate when the backlog is tiny', () => {
    expect(nextRevealLength({ shown: 0, target: 3, dtMs: 20, ended: false, reduced: false })).toBeCloseTo(1, 5);
  });
  it('catches up fast but never dumps the backlog in one frame', () => {
    const first = nextRevealLength({ shown: 0, target: 400, dtMs: 16, ended: false, reduced: false });
    expect(first).toBeGreaterThan(20);
    expect(first).toBeLessThan(120);
    expect(400 - run(400, false, 0.4)).toBeLessThanOrEqual(8);
    expect(run(400, false, 1)).toBe(400);
  });
  it('flushes the remainder within about 300 ms once the stream has ended', () => {
    expect(900 - run(900, true, 0.3)).toBeLessThanOrEqual(9);
    expect(run(900, true, 0.5)).toBe(900);
  });
  it('shows everything immediately under reduced motion and never exceeds the target', () => {
    expect(nextRevealLength({ shown: 0, target: 500, dtMs: 1, ended: false, reduced: true })).toBe(500);
    expect(nextRevealLength({ shown: 499.9, target: 500, dtMs: 5000, ended: false, reduced: false })).toBe(500);
  });
});

describe('partial markdown guard', () => {
  it('keeps an unclosed bold or code span as plain tail', () => {
    expect(splitPartial('完整段落\n\n这是 **未闭合')).toEqual({ stable: '完整段落\n\n', tail: '这是 **未闭合' });
    expect(splitPartial('用 `code')).toEqual({ stable: '', tail: '用 `code' });
    expect(splitPartial('这是 **闭合** 的')).toEqual({ stable: '这是 **闭合** 的', tail: '' });
  });
  it('keeps a table plain until its divider and last row are complete', () => {
    expect(splitPartial('前文\n\n| a | b |').tail).toBe('| a | b |');
    expect(splitPartial('| a | b |\n| --- | --- |\n| 1').tail).toContain('| 1');
    const done = '| a | b |\n| --- | --- |\n| 1 | 2 |';
    expect(splitPartial(done)).toEqual({ stable: done, tail: '' });
  });
});
