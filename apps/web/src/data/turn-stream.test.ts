import { describe, expect, it, vi } from 'vitest';
import { SseLines, applyEvent, readTurnStream, ticketIssuer } from './turn-stream';

const line = (event: object) => 'data: ' + JSON.stringify(event) + '\n\n';
const initial = { text: '', thinking: false, ended: false };

describe('turn stream client', () => {
  it('parses events split across chunks and skips heartbeats and malformed lines', () => {
    const parser = new SseLines(), raw = ': heartbeat\n\n' + line({ k: 'text', d: '你好' }) + 'data: {bad\n\n' + line({ k: 'turn_end' });
    const events = [...raw].flatMap(ch => parser.push(ch));
    expect(events.map(event => event.k)).toEqual(['text', 'turn_end']);
    expect(events[0].d).toBe('你好');
  });
  it('shows only the current step text (earlier steps are persisted), shows thinking only before any text and ends on turn_end', () => {
    let state = applyEvent(initial, { k: 'thinking' });
    expect(state.thinking).toBe(true);
    state = applyEvent(state, { k: 'text', d: 'a' });
    state = applyEvent(applyEvent(state, { k: 'step_end' }), { k: 'text', d: 'b' });
    expect(state).toMatchObject({ text: 'b', thinking: false });
    expect(applyEvent(applyEvent(state, { k: 'thinking' }), { k: 'turn_end' })).toMatchObject({ ended: true, thinking: false });
  });
  it('keeps the streamed reply visible after its step ends, without the thinking dots, until the next step replaces it', () => {
    let state = applyEvent(applyEvent(initial, { k: 'text', d: 'a' }), { k: 'step_end' });
    expect(state).toMatchObject({ text: 'a', thinking: false, settled: true });
    state = applyEvent(state, { k: 'thinking' });
    expect(state).toMatchObject({ text: 'a', thinking: false });
    state = applyEvent(state, { k: 'text', d: 'b' });
    expect(state).toMatchObject({ text: 'b', thinking: false, settled: false });
    state = applyEvent(state, { k: 'text', d: 'c' });
    expect(state.text).toBe('bc');
    expect(applyEvent(applyEvent(state, { k: 'step_end' }), { k: 'turn_end' })).toMatchObject({ text: 'bc', ended: true, thinking: false });
  });
  it('falls back (returns false) on a refused ticket, a refused stream or a network error, without throwing', async () => {
    const ok = async () => 'ticket-value';
    const signal = new AbortController().signal;
    expect(await readTurnStream(ok, vi.fn(), signal, '/api', vi.fn().mockResolvedValue(new Response('', { status: 401 })))).toBe(false);
    expect(await readTurnStream(ok, vi.fn(), signal, '/api', vi.fn().mockRejectedValue(new Error('down')))).toBe(false);
    expect(await readTurnStream(async () => { throw new Error('denied'); }, vi.fn(), signal, '/api', vi.fn())).toBe(false);
  });
  it('posts the ticket in the body, never in the URL, and delivers events', async () => {
    const seen: string[] = [];
    const transport = vi.fn().mockResolvedValue(new Response(line({ k: 'text', d: 'x' }) + line({ k: 'turn_end' }), { status: 200 }));
    expect(await readTurnStream(async () => 'secret-ticket', event => seen.push(event.k), new AbortController().signal, '/api', transport)).toBe(true);
    const [url, init] = transport.mock.calls[0];
    expect(url).toBe('/api/v1/turn-streams');
    expect(url).not.toContain('secret-ticket');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body)).toEqual({ ticket: 'secret-ticket' });
    expect(seen).toEqual(['text', 'turn_end']);
  });
  it('requests the ticket from the protected issue route', async () => {
    const id = 'a7700000-0000-4000-8000-000000000001';
    const request = vi.fn().mockResolvedValue({ ticket: 't', expires_in: 60 });
    expect(await ticketIssuer(request, id, id)()).toBe('t');
    expect(request).toHaveBeenCalledWith('/conversations/' + id + '/turns/' + id + '/stream-ticket', 'POST', {});
    await expect(ticketIssuer(vi.fn().mockResolvedValue({}), id, id)()).rejects.toThrow();
  });
});
