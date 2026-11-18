import { useEffect, useRef, useState } from 'react';

export const BASE_CHARS_PER_SECOND = 50;
/** Time constants: the backlog decays exponentially, so about 98% of it is shown within 0.4 s while streaming and within 0.3 s once the stream has ended. */
export const CATCH_UP_TAU_SECONDS = 0.1;
export const END_FLUSH_TAU_SECONDS = 0.06;
export const RENDER_INTERVAL_MS = 33;

/** Next revealed length (fractional): a steady base rate that speeds up in proportion to the backlog, faster once the stream has ended. */
export function nextRevealLength(input: { shown: number; target: number; dtMs: number; ended: boolean; reduced: boolean }): number {
  const { shown, target, dtMs, ended, reduced } = input;
  if (reduced || shown >= target) return target;
  const backlog = target - shown;
  const tau = ended ? END_FLUSH_TAU_SECONDS : CATCH_UP_TAU_SECONDS;
  const speed = Math.max(BASE_CHARS_PER_SECOND, backlog / tau);
  return Math.min(target, shown + speed * (dtMs / 1000));
}

function isDivider(line: string) {
  return /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line) && line.includes('-');
}

/** Splits streaming Markdown so an unfinished trailing construct (unclosed ** or `, a table whose divider or last row has not arrived) stays plain text until it closes. */
export function splitPartial(text: string): { stable: string; tail: string } {
  const boundary = text.lastIndexOf('\n\n');
  const start = boundary < 0 ? 0 : boundary + 2;
  const block = text.slice(start);
  const lines = block.split('\n');
  const count = (needle: string) => block.split(needle).length - 1;
  const openInline = count('**') % 2 === 1 || count('`') % 2 === 1;
  const tableLike = lines[0].includes('|') && lines[0].trim().length > 0;
  const openTable = tableLike && (lines.length < 2 || !isDivider(lines[1]) || !lines[lines.length - 1].trim().endsWith('|'));
  if (openInline || openTable) return { stable: text.slice(0, start), tail: block };
  return { stable: text, tail: '' };
}

/** Displayed text trails the received text; the caller re-renders at most about 30 times per second. */
export function useRevealedText(target: string, ended: boolean, reduced: boolean): string {
  const [length, setLength] = useState(() => (reduced ? target.length : 0));
  const state = useRef({ shown: 0, target: 0, ended: false, reduced: false, last: 0, painted: 0 });
  state.current.target = target.length;
  state.current.ended = ended;
  state.current.reduced = reduced;
  useEffect(() => {
    let frame = 0;
    const tick = (now: number) => {
      const s = state.current;
      const dt = s.last ? now - s.last : 0;
      s.last = now;
      s.shown = nextRevealLength({ shown: s.shown, target: s.target, dtMs: dt, ended: s.ended, reduced: s.reduced });
      const whole = Math.floor(s.shown);
      if (whole !== s.painted && (now - s.painted > RENDER_INTERVAL_MS || whole >= s.target)) {
        s.painted = whole;
        setLength(whole);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);
  return target.slice(0, Math.min(length, target.length));
}

export const prefersReducedMotion = () => typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
