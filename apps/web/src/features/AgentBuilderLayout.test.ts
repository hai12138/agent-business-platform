import { describe, expect, it } from 'vitest';
import builder from './RealAgentBuilder.tsx?raw';
import editor from './AgentConfigurationEditor.tsx?raw';
import picker from './AgentKnowledgePicker.tsx?raw';

describe('agent assembly page layout', () => {
  it('bounds the business list and the capability map columns and keeps them keyboard scrollable', () => {
    expect(builder).toContain('className="stack spaced agent-bounded-list" tabIndex={0} role="region" aria-label="业务与能力列表"');
    expect(builder).toContain('<article key={group.key} tabIndex={0} role="region"');
  });

  it('renders the page from the draft and shows skeletons until the catalogue arrives, refusing selection saves meanwhile', () => {
    expect(builder).toMatch(/void client\.get\(id\)\.then\(saved =>/);
    expect(builder).not.toContain('Promise.all([client.get(id), client.businesses()])');
    expect(builder).toContain('!catalogueReady ? <div className="spaced"><Skeleton rows={4} /></div>');
    expect(builder).toContain("if (keys && !catalogueReady) throw new DataError('validation'");
    expect(builder).toContain('if (keys && unknown.length)');
  });

  it('has no free-text knowledge or model ids and no old combined dialog', () => {
    for (const source of [builder, editor]) for (const gone of ['模型策略 ID', '知识资源 ID', '交互与固定引用', 'setModelId', 'setKnowledge(']) expect(source).not.toContain(gone);
    expect(builder).toContain('title="知识与模型"');
    expect(builder).toContain("navigate('/agents/' + id + '/model-policy')");
    expect(builder).toContain('未选择知识库（业务流程自带的资料由业务管理）');
  });

  it('stores exact knowledge references from the asset revision and reads the list only when the picker opens', () => {
    expect(picker).toContain('({ resource_id: asset.id, version: String(asset.selected_revision) })');
    expect(picker).toContain('useEffect');
    expect(builder).toContain("{dialog === 'knowledge' && <AgentKnowledgePicker");
    expect(builder).toContain('saveConfiguration({ extra_knowledge: next }');
  });

  it('keeps one channel checked and saves channel changes through the normal save path', () => {
    expect(builder).toContain('channels.includes(channel) && channels.length === 1');
    expect(builder).toContain('saveConfiguration({ channel_intent:');
    expect(builder).toContain('agentWriteUncertain(reason)');
  });
});
