import { describe, expect, it, vi } from 'vitest';
import { AgentAssemblyClient, decodeAgentConfiguration, type AgentConfiguration, type BaseCapability } from './agent-assembly';
import { baseCapabilityHint, enabledBaseCapabilities, toggleBaseCapability } from './base-capabilities';

const catalogue: BaseCapability[] = [
  { id: 'current_time', name: '当前时间', description: '', requires: null },
  { id: 'attachments', name: '读取对话附件', description: '', requires: null },
  { id: 'knowledge_search', name: '检索知识库', description: '', requires: 'knowledge' },
];
const id = '11111111-1111-4111-8111-111111111111';
const base = (extra: Partial<AgentConfiguration> = {}): AgentConfiguration => ({
  name: 'a', description: '', instruction: '', model_policy: null, publication_ids: [], extra_knowledge: [], channel_intent: ['web', 'h5'],
  router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' }, ...extra });

describe('base capabilities', () => {
  it('shows a legacy draft as all enabled and writes an explicit list only on change', () => {
    expect(enabledBaseCapabilities(base(), catalogue)).toEqual(['current_time', 'attachments', 'knowledge_search']);
    expect(toggleBaseCapability(base(), catalogue, 'current_time', false)).toEqual(['attachments', 'knowledge_search']);
  });
  it('keeps an explicit list exact and in catalogue order', () => {
    const config = base({ base_capabilities: ['attachments'] });
    expect(enabledBaseCapabilities(config, catalogue)).toEqual(['attachments']);
    expect(toggleBaseCapability(config, catalogue, 'current_time', true)).toEqual(['current_time', 'attachments']);
    expect(toggleBaseCapability(config, catalogue, 'attachments', false)).toEqual([]);
  });
  it('hints that knowledge search needs a selected knowledge base', () => {
    expect(baseCapabilityHint(catalogue[2], base())).toBe('需先选择知识库才会生效');
    expect(baseCapabilityHint(catalogue[2], base({ extra_knowledge: [{ resource_id: id, version: '1' }] }))).toBeUndefined();
    expect(baseCapabilityHint(catalogue[0], base())).toBeUndefined();
  });
  it('decodes absent as legacy, keeps lists, and rejects unknown or duplicate entries', () => {
    const raw = { ...base(), base_capabilities: undefined };
    expect('base_capabilities' in decodeAgentConfiguration(raw)).toBe(false);
    expect(decodeAgentConfiguration({ ...raw, base_capabilities: ['current_time'] }).base_capabilities).toEqual(['current_time']);
    expect(decodeAgentConfiguration({ ...raw, base_capabilities: ['browser'] }).base_capabilities).toEqual(['browser']);
    expect(() => decodeAgentConfiguration({ ...raw, base_capabilities: ['teleport'] })).toThrow();
    expect(() => decodeAgentConfiguration({ ...raw, base_capabilities: ['current_time', 'current_time'] })).toThrow();
  });
  it('reads the catalogue and sends the explicit list through the draft update', async () => {
    const request = vi.fn(async (path: string) => path === '/agent-base-capabilities' ? catalogue : { id, revision: 2, configuration: { ...base(), base_capabilities: ['attachments'] }, created_by: id, created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z' });
    const client = new AgentAssemblyClient({ request } as never);
    expect(await client.baseCapabilities()).toEqual(catalogue);
    await client.save(id, 1, base({ base_capabilities: ['attachments'] }));
    expect(request).toHaveBeenLastCalledWith('/agents/' + id + '/draft', 'PUT', expect.objectContaining({ configuration: expect.objectContaining({ base_capabilities: ['attachments'] }) }));
  });
});

describe('process analytics base capability', () => {
  const analytics: BaseCapability = { id: 'process_analytics', name: '流程数据分析', description: '', requires: 'business' };
  it('is a catalogue entry that needs an assembled business capability', () => {
    expect(baseCapabilityHint(analytics, base())).toBe('需先装配至少一个业务能力才会生效');
    expect(toggleBaseCapability(base({ base_capabilities: ['current_time'] }), [...catalogue, analytics], 'process_analytics', true)).toEqual(['current_time', 'process_analytics']);
  });

  it('is read from the catalogue endpoint and accepted in a draft configuration', async () => {
    const request = vi.fn().mockResolvedValue([{ id: 'process_analytics', name: '流程数据分析', description: 'd', requires: 'business' }]);
    expect(await new AgentAssemblyClient({ request }).baseCapabilities()).toEqual([{ id: 'process_analytics', name: '流程数据分析', description: 'd', requires: 'business' }]);
    expect(decodeAgentConfiguration({ ...base(), base_capabilities: ['process_analytics'] }).base_capabilities).toEqual(['process_analytics']);
  });
});
