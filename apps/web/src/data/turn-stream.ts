import { tenantSelection } from './tenant-selection';
import { platformId } from './access';

export type StreamEvent = { k: 'text' | 'thinking' | 'step_end' | 'turn_end'; s?: number; q?: number; d?: string };

/** Incremental SSE reader: complete lines only, so events split across chunks parse correctly. */
export class SseLines {
  private buffer = '';
  push(chunk: string): StreamEvent[] {
    this.buffer += chunk;
    const events: StreamEvent[] = [];
    let index: number;
    while ((index = this.buffer.indexOf('\n')) >= 0) {
      const line = this.buffer.slice(0, index).replace(/\r$/, '');
      this.buffer = this.buffer.slice(index + 1);
      if (!line.startsWith('data:')) continue;
      try {
        const value = JSON.parse(line.slice(5).trim()) as StreamEvent;
        if (value && ['text', 'thinking', 'step_end', 'turn_end'].includes(value.k)) events.push(value);
      } catch { /* a malformed event is skipped; the persisted read stays authoritative */ }
    }
    return events;
  }
}

/** `settled`: the step that streamed `text` has ended; a following step's first text replaces it instead of appending. */
export type StreamPreview = { text: string; thinking: boolean; ended: boolean; settled?: boolean };

/** Accumulated preview of the assistant text; the last step's text stays visible after its step ends. */
export function applyEvent(state: StreamPreview, event: StreamEvent): StreamPreview {
  if (event.k === 'text') return { ...state, text: state.settled ? (event.d ?? '') : state.text + (event.d ?? ''), thinking: false, settled: false };
  if (event.k === 'thinking') return { ...state, thinking: state.text === '' };
  if (event.k === 'step_end') return { ...state, thinking: false, settled: true };
  if (event.k === 'turn_end') return { ...state, ended: true, thinking: false };
  return state;
}

/** Reads the best-effort preview with a single-use ticket; resolves false on any failure (callers fall back to polling). */
export async function readTurnStream(issue: () => Promise<string>, onEvent: (event: StreamEvent) => void, signal: AbortSignal, base = import.meta.env.VITE_API_BASE_URL ?? '/api', transport: typeof fetch = (input, init) => fetch(input, init)): Promise<boolean> {
  try {
    const ticket = await issue();
    const response = await transport(base + '/v1/turn-streams', {
      method: 'POST', credentials: 'omit', redirect: 'error', signal,
      headers: { Accept: 'text/event-stream', 'Content-Type': 'application/json', ...(tenantSelection.header() ? { 'X-Tenant-Id': tenantSelection.header() as string } : {}) }, body: JSON.stringify({ ticket }),
    });
    if (!response.ok || !response.body) return false;
    const reader = response.body.getReader(), decoder = new TextDecoder(), lines = new SseLines();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return true;
      for (const event of lines.push(decoder.decode(value, { stream: true }))) onEvent(event);
    }
  } catch { return false; }
}

export const ticketIssuer = (request: (path: string, method: string, body: unknown) => Promise<unknown>, conversationId: string, turnId: string) => async () => {
  const row = await request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/stream-ticket', 'POST', {}) as { ticket?: unknown };
  if (typeof row?.ticket !== 'string') throw new Error('ticket');
  return row.ticket;
};
