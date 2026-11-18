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

/** The turn being read: the last one whose top is at or above the reading line; the first turn before any reaches it. */
export function currentTurnId(tops: ReadonlyArray<{ id: string; top: number }>, scrollTop: number, line = 24): string | undefined {
  let current = tops[0]?.id;
  for (const item of tops) { if (item.top <= scrollTop + line) current = item.id; else break; }
  return current;
}
