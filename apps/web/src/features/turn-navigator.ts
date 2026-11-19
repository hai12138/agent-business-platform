export const NAVIGATOR_MIN_TURNS = 3;
export const NAVIGATOR_MIN_WIDTH = 1280;
export const NAVIGATOR_LABEL_CHARS = 18;
export const NAVIGATOR_SCROLL_AFTER = 12;

export interface NavigatorTurn { id: string; text: string }

export const navigatorVisible = (turnCount: number, viewportWidth: number, mobile: boolean) => !mobile && turnCount >= NAVIGATOR_MIN_TURNS && viewportWidth >= NAVIGATOR_MIN_WIDTH;

/** One line of the user's message: whitespace collapsed, cut at `max` characters with an ellipsis. */
export function truncateTurn(text: string, max = NAVIGATOR_LABEL_CHARS): string {
  const line = text.replace(/\s+/g, ' ').trim();
  const chars = Array.from(line);
  return chars.length > max ? chars.slice(0, max).join('') + '…' : line;
}

/** The latest turn the user can see: the last one whose top is above the visible bottom; the first turn before any qualifies. */
export function currentTurnId(tops: ReadonlyArray<{ id: string; top: number }>, scrollTop: number, viewportHeight: number, margin = 24): string | undefined {
  let current = tops[0]?.id;
  for (const item of tops) { if (item.top <= scrollTop + viewportHeight - margin) current = item.id; else break; }
  return current;
}
