import type { Attachment } from './attachments';
import type { RetainedMessage } from './conversation-recovery';

/** An attachment belongs to the first user turn created at or after it; unsent ones belong to none. */
export function attachmentsByTurn(messages: readonly RetainedMessage[], attachments: readonly Attachment[]): Record<string, string[]> {
  const turns = messages
    .filter(message => message.createdAt && !Number.isNaN(Date.parse(message.createdAt)))
    .map(message => ({ id: message.turnId, at: Date.parse(message.createdAt as string) }))
    .sort((a, b) => a.at - b.at);
  const grouped: Record<string, string[]> = {};
  for (const attachment of [...attachments].sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at))) {
    if (attachment.state !== 'attached') continue;
    const created = Date.parse(attachment.created_at);
    const turn = turns.find(item => item.at >= created);
    if (!turn) continue;
    (grouped[turn.id] ??= []).push(attachment.file_name || attachment.purpose);
  }
  return grouped;
}
