import { expect, it } from 'vitest';
import type { Attachment } from './attachments';
import type { RetainedMessage } from './conversation-recovery';
import { attachmentsByTurn } from './turn-attachments';

const message = (turnId: string, createdAt?: string): RetainedMessage => ({ id: 'm-' + turnId, turnId, text: 't', createdAt });
const file = (name: string, createdAt: string, state: 'attached' | 'removed' = 'attached') => ({ id: name, purpose: name, file_name: name, state, created_at: createdAt }) as unknown as Attachment;

it('assigns each attachment to the first user turn created at or after it', () => {
  const messages = [message('t2', '2026-01-01T10:10:00Z'), message('t1', '2026-01-01T10:00:00Z')];
  const grouped = attachmentsByTurn(messages, [file('a.txt', '2026-01-01T09:59:00Z'), file('b.txt', '2026-01-01T10:05:00Z'), file('c.txt', '2026-01-01T10:00:00Z')]);
  expect(grouped).toEqual({ t1: ['a.txt', 'c.txt'], t2: ['b.txt'] });
});
it('ignores unsent, removed attachments and messages without a time, and falls back to the purpose', () => {
  const grouped = attachmentsByTurn([message('t1', '2026-01-01T10:00:00Z'), message('t0')], [
    file('late.txt', '2026-01-01T11:00:00Z'), file('gone.txt', '2026-01-01T09:00:00Z', 'removed'),
    { ...file('x', '2026-01-01T09:30:00Z'), file_name: null, purpose: 'from-purpose.txt' } as Attachment,
  ]);
  expect(grouped).toEqual({ t1: ['from-purpose.txt'] });
});
