import { describe, expect, it } from 'vitest';
import { HttpResponseError } from './contracts';
import { NOT_IN_AUDIENCE_TEXT, NOT_PUBLISHED_TEXT, agentAddress, missingEntryText, openDenialText, reusableConversation } from './agent-deep-link';

const row = (id: string, agentId: string, channel: 'web' | 'h5') => ({ id, agentId, channel });

describe('agent deep links', () => {
  it('builds web and H5 addresses from the origin', () => {
    expect(agentAddress('https://localhost:19443', 'a1', 'web')).toBe('https://localhost:19443/portal?agent=a1');
    expect(agentAddress('https://192.168.1.5:19443/', 'a1', 'h5')).toBe('https://192.168.1.5:19443/h5?agent=a1');
  });
  it('reuses the newest conversation of the same agent and channel only', () => {
    const rows = [row('c0', 'a1', 'web'), row('c1', 'a1', 'web'), row('c2', 'a1', 'h5'), row('c3', 'other', 'web')];
    expect(reusableConversation(rows, 'a1', 'web')?.id).toBe('c1');
    expect(reusableConversation(rows, 'a1', 'h5')?.id).toBe('c2');
    expect(reusableConversation(rows, 'zzz', 'web')).toBeUndefined();
  });
  it('explains a denial in Chinese', () => {
    expect(openDenialText(new HttpResponseError(403, 'permission', 'x'))).toContain(NOT_IN_AUDIENCE_TEXT);
    expect(openDenialText(new HttpResponseError(404, 'not_found', 'x'))).toContain(NOT_PUBLISHED_TEXT);
    expect(openDenialText(new HttpResponseError(409, 'conflict', 'x'))).toContain(NOT_PUBLISHED_TEXT);
    expect(openDenialText(new Error('x'))).toBeUndefined();
    expect(missingEntryText()).toContain(NOT_PUBLISHED_TEXT);
    expect(missingEntryText()).toContain(NOT_IN_AUDIENCE_TEXT);
  });
});
