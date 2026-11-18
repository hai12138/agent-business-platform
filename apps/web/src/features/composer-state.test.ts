import { describe, expect, it } from 'vitest';
import chatSource from './AgentTestChat.tsx?raw';
import pageSource from './PublishedAgentPage.tsx?raw';

describe('composer availability after a turn', () => {
  it('keeps the test chat usable after a failed or cancelled turn and disables it only while running', () => {
    expect(chatSource).toMatch(/const TERMINAL = \[[^\]]*'failed'[^\]]*'cancelled'[^\]]*\]/);
    expect(chatSource).toContain('const running = !!last && !TERMINAL.includes(last.status);');
    expect(chatSource).toContain('disabled={busy || running}');
  });
  it('does not tie the published page composer to the turn outcome, only to busy, a running turn and a foreign conversation', () => {
    expect(pageSource).toContain("const running = !!latest && ['accepted', 'routing'].includes(latest.status);");
    expect(pageSource).toContain('disabled={busy || foreign}');
    expect(pageSource).toContain('canSend={!!text.trim() && !busy && !running && !foreign}');
  });
  it('never reads the slow retained operations on the published page, so input never waits for it', () => {
    expect(pageSource).not.toContain('.operations(');
    expect(pageSource).not.toContain('readRetainedOperations');
  });
});
