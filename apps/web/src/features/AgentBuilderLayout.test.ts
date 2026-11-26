import { describe, expect, it } from 'vitest';
import builder from './RealAgentBuilder.tsx?raw';
import editor from './AgentConfigurationEditor.tsx?raw';
import app from '../App.tsx?raw';
import shared from './BusinessAgentShared.tsx?raw';
import overview from './AgentReleaseOverview.tsx?raw';
import releases from './RealReleaseCenter.tsx?raw';
import policy from '../ui/product-policy.ts?raw';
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
    expect(builder).toContain('aria-label="选择模型"');
    expect(builder).not.toContain('/model-policy');
    expect(builder).toContain('未选择知识库（业务流程自带的资料由业务管理）');
  });

  it('stores the published version from the knowledge options and reads the list only when the picker opens', () => {
    expect(picker).toContain('({ resource_id: option.assetId, version: option.publishedVersion })');
    expect(picker).toContain('knowledgeOptions()');
    expect(picker).not.toContain('ContentClient');
    expect(picker).not.toContain('保存时的服务端校验');
    expect(picker).toContain('const kept = selected.filter(item => chosen.includes(item.resource_id));');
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

describe('agent assembly page map and exact reads', () => {
  it('lays the map out in one scrollable row and offers a fullscreen preview modal', () => {
    expect(builder).toContain('className="formal-map agent-map-row"');
    expect(builder).toContain('全屏预览');
    expect(builder).toContain("<Modal open={dialog === 'map'} title=\"能力地图\" scrollBody");
    expect(builder).toContain('className="agent-map-full"');
  });

  it('re-reads the exact versions of the selected groups before applying a selection', () => {
    expect(builder).toContain('await client.exactBusinesses(groups.filter(group => keys.includes(group.key)))');
    expect(builder).toContain('client.selectBusinesses(draft.configuration, exactGroups, keys)');
  });
});

describe('agent-scoped tabs', () => {
  it('points the tabs at agent routes and dispatches them inside the agent', () => {
    expect(shared).toContain("['references','资源引用','/references']");
    expect(shared).toContain("href={'/agents/'+id+suffix}");
    expect(shared).not.toContain("'/testing?agent='+id");
    for (const route of ['/agents/:id/testing', '/agents/:id/releases', '/agents/:id/references']) expect(policy).toContain(route);
    expect(app).toContain("matchRoute('/agents/:id/:view',path)");
    expect(app).toContain('<RealAgentRuntimeTest agentId={scopedAgent.id} scopedTabs/>');
    expect(app).toContain('<RealReleaseCenter view="overview" agentId={scopedAgent.id}/>');
    expect(app).toContain('<AgentReferences id={scopedAgent.id}/>');
    expect(app).toContain("path==='/testing'&&(realRuntimeEnabled()");
  });

  it('keeps the global release center unfiltered and scopes it only with an agent id', () => {
    expect(releases).toContain('items.push(...last.items.filter(item => agentOf(item) === agentId))');
    expect(releases).toContain('const SCOPED_PAGE_CAP = 20;');
    expect(releases).toContain('pages < SCOPED_PAGE_CAP');
    expect(releases).toContain('if (next !== null) setScopeTruncated(true)');
    expect(releases).toContain('agentId ? null : <Pagination');
    expect(overview).toContain('列表过长，仅显示部分');
    expect(overview).toContain('!rows.length && truncated ? null');
    expect(releases).toContain('<AgentTabs id={agentId} view="releases" />');
  });
});
