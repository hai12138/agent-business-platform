import { randomId } from './webcrypto';
/** Anonymous visitor client: a signed cookie set by the server, a CSRF header on every write. */
export interface VisitorAgent { name: string; description: string }
export interface VisitorConversation { id: string; revision: number }
export interface VisitorTurn { id: string; revision: number; status: 'accepted' | 'routing' | 'completed' | 'failed' | 'cancelled' }
export interface VisitorReply { done: boolean; failed: boolean; text: string }

export class VisitorError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

const unavailable = '当前不可用';
const text = (value: unknown) => typeof value === 'string' ? value : '';

export class VisitorClient {
  constructor(private readonly link: string, private readonly base = import.meta.env.VITE_API_BASE_URL ?? '/api', private readonly transport: typeof fetch = (input, init) => fetch(input, init)) {}

  private async call(path: string, method: 'GET' | 'POST' = 'GET', body?: unknown): Promise<unknown> {
    const response = await this.transport(`${this.base}/v1/visit/${encodeURIComponent(this.link)}${path}`, {
      method, credentials: 'same-origin', cache: 'no-store',
      headers: { Accept: 'application/json', ...(method === 'POST' ? { 'Content-Type': 'application/json', 'X-ABP-Visitor': '1' } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (response.status === 404) throw new VisitorError(404, '链接无效或已失效');
    if (!response.ok) throw new VisitorError(response.status, response.status === 403 ? unavailable : '操作未完成，请重试');
    return response.json();
  }

  async agent(): Promise<VisitorAgent> {
    const row = await this.call('') as Record<string, unknown>;
    return { name: text(row.name) || '智能体', description: text(row.description) };
  }

  async open(title = '访客咨询'): Promise<VisitorConversation> {
    const row = await this.call('/conversations', 'POST', { title }) as Record<string, unknown>;
    return { id: text(row.id), revision: Number(row.revision) };
  }

  async conversation(id: string): Promise<VisitorConversation> {
    const row = await this.call(`/conversations/${id}`) as Record<string, unknown>;
    return { id: text(row.id), revision: Number(row.revision) };
  }

  async send(conversation: VisitorConversation, message: string): Promise<VisitorTurn> {
    const row = await this.call(`/conversations/${conversation.id}/turns`, 'POST', {
      expected_conversation_revision: conversation.revision, idempotency_key: 'visitor-' + randomId(), text: message,
    }) as Record<string, unknown>;
    return { id: text(row.id), revision: Number(row.revision), status: row.status as VisitorTurn['status'] };
  }

  async reply(conversationId: string, turnId: string): Promise<VisitorReply> {
    const turn = await this.call(`/conversations/${conversationId}/turns/${turnId}`) as Record<string, unknown>;
    const status = text(turn.status);
    const finished = status === 'completed' || status === 'failed' || status === 'cancelled';
    const session = await this.call(`/conversations/${conversationId}/turns/${turnId}/session`) as Record<string, unknown>;
    const items = Array.isArray(session.items) ? session.items as Record<string, unknown>[] : [];
    const answer = items.filter(item => item.kind === 'text').map(item => text(item.text)).join('\n').trim();
    const runStatus = text(session.run_status);
    const done = finished || runStatus === 'completed' || runStatus === 'failed' || runStatus === 'cancelled';
    return { done, failed: status === 'failed' || runStatus === 'failed' || status === 'cancelled', text: answer };
  }
}
