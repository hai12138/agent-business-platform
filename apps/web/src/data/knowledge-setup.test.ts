import { describe, expect, it, vi } from 'vitest';
import { HttpResponseError } from './contracts';
import { KnowledgeSetupClient, knowledgeSetupError, waitForRestart } from './knowledge-setup';
import { setupCardView, setupDimensionsNotice } from '../features/KnowledgeSetupCard';
import { knowledgeSetupCodes } from './contracts';

const embedding = { configuration: { type: 'Embedding' }, disabled: false };

describe('knowledge setup client', () => {
  it('reads the three states and the enabled model', async () => {
    const read = (row: unknown) => new KnowledgeSetupClient({ request: async () => row }).state();
    expect(await read({ state: 'unavailable', embedding_model: null })).toEqual({ state: 'unavailable', model: null });
    expect(await read({ state: 'enabled', embedding_model: { id: 'a', name: '向量' } })).toEqual({ state: 'enabled', model: { id: 'a', name: '向量' } });
    await expect(read({ state: 'weird' })).rejects.toThrow();
  });

  it('posts only the model id and turns a refusal code into a plain message', async () => {
    const calls: unknown[][] = [];
    const ok = new KnowledgeSetupClient({ request: async (...args) => { calls.push(args); return { state: 'restarting' }; } });
    await ok.enable('m1');
    expect(calls).toEqual([['/knowledge-setup', 'POST', { embedding_model_id: 'm1' }]]);
    const refused = new KnowledgeSetupClient({ request: async () => { throw new HttpResponseError(409, 'conflict', 'x', 'model_no_credential' as never); } });
    await expect(refused.enable('m1')).rejects.toThrow(knowledgeSetupError('model_no_credential'));
    expect(knowledgeSetupError('nope')).toBe(knowledgeSetupError('knowledge_setup_failed'));
  });
});

describe('refusal reasons', () => {
  it('has its own message for every code the page can receive', () => {
    for (const code of knowledgeSetupCodes) if (code !== 'knowledge_setup_failed') expect(knowledgeSetupError(code), code).not.toBe(knowledgeSetupError('knowledge_setup_failed'));
    expect(knowledgeSetupError('model_no_dimensions')).toContain('声明维度');
  });
  it('explains a missing declared dimension before the confirm step, with the measured size when known', () => {
    expect(setupDimensionsNotice({ embedding_dimensions: 1024 })).toBeNull();
    expect(setupDimensionsNotice({})).toContain('先测试连接');
    expect(setupDimensionsNotice({ embedding_dimensions: null }, 1024)).toContain('检测到向量维度 1024');
  });
});

describe('restart wait', () => {
  it('waits for the platform to answer, then for the enabled state', async () => {
    let up = 0;
    const client = new KnowledgeSetupClient({ request: async () => ({ state: up > 2 ? 'enabled' : 'ready', embedding_model: { id: 'a', name: '向量' } }) });
    let clock = 0;
    const result = await waitForRestart(client, { health: async () => { up += 1; if (up < 2) throw new Error('down'); return true; }, sleep: async ms => { clock += ms; }, now: () => clock });
    expect(result?.state).toBe('enabled');
  });

  it('gives up after the timeout', async () => {
    const client = new KnowledgeSetupClient({ request: async () => ({ state: 'ready' }) });
    let clock = 0;
    const health = vi.fn(async () => true);
    expect(await waitForRestart(client, { health, sleep: async ms => { clock += ms; }, now: () => clock, timeoutMs: 20_000 })).toBeNull();
    expect(health).toHaveBeenCalled();
  });
});

describe('button visibility', () => {
  const ready = { state: 'ready' as const, model: null };
  it('shows the button only for an enabled Embedding model with a key while the setup is ready', () => {
    expect(setupCardView(ready, embedding, true)).toBe('button');
    expect(setupCardView(ready, embedding, false)).toBe('none');
    expect(setupCardView(ready, { configuration: { type: 'Chat' }, disabled: false }, true)).toBe('none');
    expect(setupCardView(ready, { ...embedding, disabled: true }, true)).toBe('none');
    expect(setupCardView(ready, undefined, true)).toBe('none');
    expect(setupCardView({ state: 'unavailable', model: null }, embedding, true)).toBe('none');
    expect(setupCardView(undefined, embedding, true)).toBe('none');
    expect(setupCardView({ state: 'enabled', model: { id: 'a', name: 'n' } }, undefined, false)).toBe('enabled');
  });
});
