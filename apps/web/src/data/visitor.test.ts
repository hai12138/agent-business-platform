import { describe, expect, it } from 'vitest';
import { VisitorClient, VisitorError } from './visitor';

const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('visitor client', () => {
  it('sends the CSRF header only on writes, same-origin cookies and no bearer token', async () => {
    const seen: { url: string; init: RequestInit }[] = [];
    const client = new VisitorClient('L1', '/api', async (input, init) => { seen.push({ url: String(input), init: init ?? {} }); return reply(201, { id: 'c1', revision: 1, name: '客服', description: '' }); });
    await client.agent();
    await client.open();
    expect(seen[0].url).toBe('/api/v1/visit/L1');
    expect((seen[0].init.headers as Record<string, string>)['X-ABP-Visitor']).toBeUndefined();
    expect((seen[1].init.headers as Record<string, string>)['X-ABP-Visitor']).toBe('1');
    expect(seen.every(call => call.init.credentials === 'same-origin' && !('Authorization' in (call.init.headers as object)))).toBe(true);
  });

  it('maps refusals to plain Chinese messages', async () => {
    const refused = (status: number) => new VisitorClient('L', '/api', async () => reply(status, {})).agent();
    await expect(refused(404)).rejects.toThrow('链接无效或已失效');
    await expect(refused(403)).rejects.toThrow('当前不可用');
    await expect(refused(500)).rejects.toBeInstanceOf(VisitorError);
  });

  it('reads the answer from the session text items and reports completion', async () => {
    const client = new VisitorClient('L', '/api', async input => String(input).endsWith('/session')
      ? reply(200, { is_session: true, run_status: 'completed', items: [{ kind: 'text', text: '每三个月保养一次' }, { kind: 'tool', tool_name: 'x' }] })
      : reply(200, { status: 'completed' }));
    expect(await client.reply('c', 't')).toEqual({ done: true, failed: false, text: '每三个月保养一次' });
  });
});
