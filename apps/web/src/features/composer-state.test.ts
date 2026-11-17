import { describe, expect, it } from 'vitest';
import chatSource from './AgentTestChat.tsx?raw';
import conversationSource from './RealOrdinaryConversation.tsx?raw';

describe('composer availability after a turn', () => {
  it('keeps the test chat usable after a failed or cancelled turn and disables it only while running', () => {
    expect(chatSource).toMatch(/const TERMINAL = \[[^\]]*'failed'[^\]]*'cancelled'[^\]]*\]/);
    expect(chatSource).toContain('const running = !!last && !TERMINAL.includes(last.status);');
    expect(chatSource).toContain('disabled={busy || running}');
  });
  it('does not tie the portal composer to the turn outcome, only to history, busy and an open action', () => {
    expect(conversationSource).toContain('disabled={!historyReady || busy || actionOpen}');
    expect(conversationSource).toContain("const actionOpen = Boolean(offer) && receipt?.state !== 'succeeded' && receipt?.state !== 'failed';");
    expect(conversationSource).not.toMatch(/<Textarea[^>]*aria-label="消息"[^>]*responseWaiting/);
  });
  it('never makes the composer wait for the slow retained-operations read', () => {
    const effect = conversationSource.slice(conversationSource.indexOf('const messages = await runtime.messages'), conversationSource.indexOf('async function restoreTurn'));
    expect(effect).toContain('void runtime.operations(conversationId, latest.turnId, subject)');
    expect(effect).not.toMatch(/await runtime\.operations/);
    expect(effect.indexOf('setHistoryReady(true)')).toBeGreaterThan(effect.indexOf('void runtime.operations'));
  });
});
