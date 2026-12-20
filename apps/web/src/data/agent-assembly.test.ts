import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { AgentAssemblyClient, agentFreezePrerequisites, decodeAgentConfiguration } from './agent-assembly';
import { DataError } from './contracts';

const id = 'a1100000-0000-4000-8000-000000000001';
const versionId = 'a1100000-0000-4000-8000-000000000002';
const actor = 'a1100000-0000-4000-8000-000000000003';
const publication = 'a1100000-0000-4000-8000-000000000004';
const configuration = {
  name: 'Independent Agent', description: 'Composition only', instruction: 'Clarify ambiguity',
  model_policy: null, publication_ids: [publication], extra_knowledge: [],
  channel_intent: ['web', 'h5'] as ('web' | 'h5')[],
  router: { mode: 'authorized_intent' as const, ambiguous: 'clarify' as const, no_match: 'clarify' as const },
};
const agent = { id, revision: 1, configuration, created_by: actor, created_at: '2026-10-03T00:00:00Z', updated_at: '2026-10-03T00:00:00Z' };
const frozen = { id: versionId, agent_id: id, revision: 2, configuration,
  capabilities: [], integrity_hash: 'a'.repeat(64), actor_id: actor, trace_id: actor,
  frozen_at: '2026-10-03T00:01:00Z' };

it('uses the existing Agent draft and freeze contracts without claiming deployment or preview facts', async () => {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const client = new AgentAssemblyClient(new HttpRepository('/api', async (input, init) => {
    const url = String(input), method = init?.method ?? 'GET';
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (url.endsWith('/versions')) return Response.json(method === 'POST' ? frozen : [frozen]);
    if (url.endsWith('/draft')) return Response.json({ ...agent, revision: 2 });
    return Response.json(url.includes('/agents?') && method === 'GET' ? [agent] : agent);
  }));
  expect(await client.create(configuration)).toEqual(agent);
  expect(await client.list()).toEqual([agent]);
  expect(await client.get(id)).toEqual(agent);
  const saved = await client.save(id, 1, configuration);
  expect(saved.revision).toBe(2);
  expect(await client.freeze(id, saved.revision)).toEqual(frozen);
  expect(await client.versions(id)).toEqual([frozen]);
  expect(calls).toEqual([
    { url: '/api/v1/agents', method: 'POST', body: configuration },
    { url: '/api/v1/agents?limit=100&offset=0', method: 'GET', body: undefined },
    { url: '/api/v1/agents/' + id, method: 'GET', body: undefined },
    { url: '/api/v1/agents/' + id + '/draft', method: 'PUT', body: { expected_revision: 1, configuration } },
    { url: '/api/v1/agents/' + id + '/versions', method: 'POST', body: { expected_revision: 2, confirmed: true } },
    { url: '/api/v1/agents/' + id + '/versions', method: 'GET', body: undefined },
  ]);
  expect('status' in frozen).toBe(false);
});

it('groups published Business capabilities by exact version and applies a whole Business without Enterprise or preview data', async () => {
  const candidateId = 'a1100000-0000-4000-8000-000000000005';
  const entry = { publication: { id: publication, candidate_id: candidateId, enabled: true, revision: 1 },
    candidate: { id: candidateId, mapping: { business_id: id, business_version_id: versionId, capability_id: actor, operation: 'instances', node_id: null, task_action: null },
      declaration: { id: actor, name: '查看记录', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: 'Read facts', side_effects: 'None' },
      digest: 'b'.repeat(64), business_hash: 'c'.repeat(64) },
    business_name: '独立业务', business_purpose: '授权事实', business_revision: 4, selectable: true };
  const client = new AgentAssemblyClient(new HttpRepository('/api', async () => Response.json([entry])));
  const groups = await client.businesses();
  expect(groups).toMatchObject([{ key: id + ':' + versionId, name: '独立业务', versionId, revision: 4,
    selectable: true, capabilities: [{ publicationId: publication, name: '查看记录', kind: 'Query' }] }]);
  expect(client.selectBusinesses(configuration, groups, [id + ':' + versionId])).toEqual(configuration);
  expect(client.selectBusinesses(configuration, groups, []).publication_ids).toEqual([]);
  expect(configuration.publication_ids).toEqual([publication]);
});

it('hydrates the exact whole Business before selection rather than applying a truncated directory page', async () => {
  const secondPublication = 'a1100000-0000-4000-8000-000000000006';
  const secondCandidate = 'a1100000-0000-4000-8000-000000000007';
  const secondCapability = 'a1100000-0000-4000-8000-000000000008';
  const candidateId = 'a1100000-0000-4000-8000-000000000005';
  const entry = { publication: { id: publication, candidate_id: candidateId, enabled: true, revision: 1 },
    candidate: { id: candidateId, mapping: { business_id: id, business_version_id: versionId, capability_id: actor, operation: 'instances' },
      declaration: { id: actor, name: '查看记录', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: 'Read facts', side_effects: 'None' }, digest: 'b'.repeat(64), business_hash: 'c'.repeat(64) },
    business_name: '独立业务', business_purpose: '授权事实', business_revision: 4, selectable: true };
  const urls: string[] = [];
  const client = new AgentAssemblyClient(new HttpRepository('/api', async input => {
    const url = String(input); urls.push(url);
    return Response.json(url.includes('business_id=') ? [entry, {
      ...entry, publication: { ...entry.publication, id: secondPublication, candidate_id: secondCandidate },
      candidate: { ...entry.candidate, id: secondCandidate,
        mapping: { ...entry.candidate.mapping, capability_id: secondCapability },
        declaration: { ...entry.candidate.declaration, id: secondCapability, name: '查看详情' } },
    }] : [entry]);
  }));
  const groups = await client.businesses(1);
  expect(client.selectBusinesses(configuration, groups, [id + ':' + versionId]).publication_ids).toEqual([publication, secondPublication]);
  expect(urls).toEqual(['/api/v1/business-capability-publications?limit=1&offset=0',
    '/api/v1/business-capability-publications?limit=100&offset=0&business_id=' + id + '&business_version_id=' + versionId]);
});

it('rejects another Agent returned by a get, save, freeze or version-history request', async () => {
  const foreignId = 'a1100000-0000-4000-8000-000000000099';
  const client = new AgentAssemblyClient(new HttpRepository('/api', async (input, init) => {
    if (String(input).endsWith('/versions')) return Response.json(init?.method === 'POST' ? { ...frozen, agent_id: foreignId } : [{ ...frozen, agent_id: foreignId }]);
    return Response.json({ ...agent, id: foreignId, revision: 2 });
  }));
  await expect(client.get(id)).rejects.toMatchObject({ code: 'validation', message: '智能体契约响应无效' });
  await expect(client.save(id, 1, configuration)).rejects.toMatchObject({ code: 'validation', message: '智能体契约响应无效' });
  await expect(client.freeze(id, 2)).rejects.toMatchObject({ code: 'validation', message: '智能体契约响应无效' });
  await expect(client.versions(id)).rejects.toMatchObject({ code: 'validation', message: '智能体契约响应无效' });
});

it('recovers a lost save response by reading the exact committed revision without repeating the write', async () => {
  const writes: unknown[] = [];
  const client = new AgentAssemblyClient(new HttpRepository('/api', async (_input, init) => {
    if (init?.method === 'PUT') { writes.push(JSON.parse(String(init.body))); throw new DataError('network', 'response lost after commit'); }
    return Response.json({ ...agent, revision: 2 });
  }));
  expect((await client.save(id, 1, configuration)).revision).toBe(2);
  expect(writes).toHaveLength(1);
});

it('normalizes surrounding whitespace like the frozen configuration before lost-response readback', async () => {
  const client = new AgentAssemblyClient(new HttpRepository('/api', async (_input, init) => {
    if (init?.method === 'PUT') throw new Error('committed response lost');
    return Response.json({ ...agent, revision: 2 });
  }));
  const saved = await client.save(id, 1, { ...configuration, name: ' Independent Agent ', description: ' Composition only ', instruction: ' Clarify ambiguity ' });
  expect(saved.configuration.name).toBe('Independent Agent');
});

it('rejects a create response containing another configuration rather than navigating to it', async () => {
  const client = new AgentAssemblyClient(new HttpRepository('/api', async () => Response.json({ ...agent, configuration: { ...configuration, name: 'Another operation' } })));
  await expect(client.create(configuration)).rejects.toMatchObject({ code: 'validation' });
});

it('rejects different content in the normal next-revision save response', async () => {
  const client = new AgentAssemblyClient(new HttpRepository('/api', async () => Response.json({ ...agent, revision: 2, configuration: { ...configuration, publication_ids: [] } })));
  await expect(client.save(id, 1, configuration)).rejects.toMatchObject({ code: 'validation' });
});

it.each([
  { revision: 1, name: 'Independent Agent', code: 'network' },
  { revision: 2, name: 'Another operation', code: 'conflict' },
  { revision: 3, name: 'Independent Agent', code: 'conflict' },
])('does not repeat or claim an unproven lost save at revision $revision with $name', async ({ revision, name, code }) => {
  let writes = 0;
  const client = new AgentAssemblyClient(new HttpRepository('/api', async (_input, init) => {
    if (init?.method === 'PUT') { writes++; throw new Error('uncertain save'); }
    return Response.json({ ...agent, revision, configuration: { ...configuration, name } });
  }));
  await expect(client.save(id, 1, configuration)).rejects.toMatchObject({ code });
  expect(writes).toBe(1);
});

it('reports missing freeze prerequisites without claiming dependency or runtime readiness', () => {
  const incomplete={ ...configuration, publication_ids: [], channel_intent: [] },before=structuredClone(incomplete);
  expect(agentFreezePrerequisites(incomplete)).toHaveLength(3);
  expect(agentFreezePrerequisites(incomplete)).toEqual(['请选择至少一个已发布业务能力、问数能力、资料库或知识库','请保存精确模型策略引用','请选择至少一个网页或移动网页渠道意图']);
  expect(incomplete).toEqual(before);
  expect(agentFreezePrerequisites({ ...configuration, model_policy: { resource_id: id, version: '1' } })).toEqual([]);
});

it('recovers a lost freeze response only by reading the exact retained revision', async () => {
  const calls: (string | undefined)[] = [];
  const client = new AgentAssemblyClient({ request: async (_path, method) => { calls.push(method); if (method === 'POST') throw new DataError('network', 'lost'); return [frozen]; } });
  expect(await client.freeze(id, 2)).toEqual(frozen);
  expect(calls).toEqual(['POST', undefined]);
  await expect(client.freeze(id, 3)).rejects.toMatchObject({ code: 'conflict' });
});

it.each(['latest','CURRENT','*'])('keeps the prohibited exact-reference alias %s rejected before any write',async version=>{
  const calls:unknown[]=[];
  const client=new AgentAssemblyClient({request:async(...args)=>{calls.push(args);return agent;}});
  const input={...configuration,model_policy:{resource_id:id,version}},before=structuredClone(input);
  await expect(client.create(input)).rejects.toMatchObject({code:'validation',message:'智能体契约响应无效'});
  expect(calls).toEqual([]);
  expect(input).toEqual(before);
});

it('rejects a Business above 100 publications without returning or writing a partial assembly',async()=>{
  const entries=Array.from({length:101},(_,index)=>{
    const publicationId='b1100000-0000-4000-8000-'+String(index+1).padStart(12,'0');
    const candidateId='c1100000-0000-4000-8000-'+String(index+1).padStart(12,'0');
    return {publication:{id:publicationId,candidate_id:candidateId,enabled:true,revision:1},
      candidate:{id:candidateId,mapping:{business_id:id,business_version_id:versionId,capability_id:actor,operation:'instances'},
        declaration:{id:actor,name:'读取记录（虚构）',version:'1',kind:'Query',input_fields:[],output_fields:[],semantics:'Read facts',side_effects:'None'},digest:'b'.repeat(64),business_hash:'c'.repeat(64)},
      business_name:'装配上限示例（虚构）',business_purpose:'验证不能部分装配',business_revision:4,selectable:true};
  });
  const calls:{path:string;method:string|undefined}[]=[];
  const client=new AgentAssemblyClient({request:async(path,method)=>{
    calls.push({path,method});
    return path.includes('offset=100')?entries.slice(100):path.includes('business_id=')?entries.slice(0,100):entries.slice(0,1);
  }});
  const before=structuredClone(configuration);
  await expect(client.businesses(1)).rejects.toMatchObject({code:'validation',message:'该业务超出智能体可装配的 100 个发布项上限，不能部分装配'});
  expect(calls).toEqual([
    {path:'/business-capability-publications?limit=1&offset=0',method:undefined},
    {path:'/business-capability-publications?limit=100&offset=0&business_id='+id+'&business_version_id='+versionId,method:undefined},
    {path:'/business-capability-publications?limit=100&offset=100&business_id='+id+'&business_version_id='+versionId,method:undefined},
  ]);
  expect(configuration).toEqual(before);
});

it('shows a non-split directory page directly and re-reads exact versions only when asked to apply a selection', async () => {
  const candidateId = 'a1100000-0000-4000-8000-000000000005';
  const entry = { publication: { id: publication, candidate_id: candidateId, enabled: true, revision: 1 },
    candidate: { id: candidateId, mapping: { business_id: id, business_version_id: versionId, capability_id: actor, operation: 'instances' },
      declaration: { id: actor, name: '查看记录', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: 'Read facts', side_effects: 'None' }, digest: 'b'.repeat(64), business_hash: 'c'.repeat(64) },
    business_name: '独立业务', business_purpose: '授权事实', business_revision: 4, selectable: true };
  const urls: string[] = [];
  const client = new AgentAssemblyClient(new HttpRepository('/api', async input => { urls.push(String(input)); return Response.json([entry]); }));
  const groups = await client.businesses();
  expect(urls).toEqual(['/api/v1/business-capability-publications?limit=100&offset=0']);
  const exact = await client.exactBusinesses(groups);
  expect(urls).toHaveLength(2);
  expect(urls[1]).toContain('business_id=' + id + '&business_version_id=' + versionId);
  expect(exact).toEqual(groups);
  const later = await client.businesses(100, 100);
  expect(urls).toHaveLength(4);
  expect(later).toEqual(groups);
});

it('reads the published knowledge options with the server-resolved version', async () => {
  const asset = 'a1100000-0000-4000-8000-0000000000a1';
  const urls: string[] = [];
  const client = new AgentAssemblyClient(new HttpRepository('/api', async input => { urls.push(String(input)); return Response.json([{ asset_id: asset, name: '设备报修', description: '说明', published_version: '3' }]); }));
  expect(await client.knowledgeOptions()).toEqual([{ assetId: asset, name: '设备报修', description: '说明', publishedVersion: '3' }]);
  expect(urls).toEqual(['/api/v1/agents/knowledge-options']);
});

it('treats an assembled 问数 model as a published capability for the freeze check', () => {
  const dataQaOnly = { ...configuration, publication_ids: [], data_qa_models: [id], model_policy: { resource_id: id, version: '1' } };
  expect(agentFreezePrerequisites(dataQaOnly)).toEqual([]);
  expect(agentFreezePrerequisites({ ...dataQaOnly, data_qa_models: [] })).toEqual(['请选择至少一个已发布业务能力、问数能力、资料库或知识库']);
  expect(agentFreezePrerequisites({ ...dataQaOnly, data_qa_models: undefined })).toEqual(['请选择至少一个已发布业务能力、问数能力、资料库或知识库']);
});

it('decodes assembled data spaces and accepts a data-space-only agent for the freeze check', () => {
  const spaceOnly = { ...configuration, publication_ids: [], data_spaces: [{ space_id: id, access: 'build' as const }], model_policy: { resource_id: id, version: '1' } };
  expect(agentFreezePrerequisites(spaceOnly)).toEqual([]);
  expect(decodeAgentConfiguration(spaceOnly).data_spaces).toEqual([{ space_id: id, access: 'build' }]);
  expect(decodeAgentConfiguration({ ...spaceOnly, data_spaces: [] }).data_spaces).toBeUndefined();
  expect(() => decodeAgentConfiguration({ ...spaceOnly, data_spaces: [{ space_id: id, access: 'admin' }] })).toThrow();
  expect(() => decodeAgentConfiguration({ ...spaceOnly, data_spaces: [{ space_id: id, access: 'read' }, { space_id: id, access: 'write' }] })).toThrow();
});

it('reads where an agent is used and deletes it with one DELETE, rejecting a malformed usage list', async () => {
  const calls: { url: string; method: string }[] = [];
  const respond = (body: unknown, status = 200) => new HttpRepository('/api', async (input, init) => {
    calls.push({ url: String(input), method: init?.method ?? 'GET' });
    return status === 204 ? new Response(null, { status }) : Response.json(body, { status });
  });
  const used = [{ kind: 'release_channel', label: '发布渠道：web（TEST）' }];
  expect(await new AgentAssemblyClient(respond(used)).usages(id)).toEqual(used);
  expect(calls[0]).toEqual({ url: '/api/v1/agents/' + id + '/usages', method: 'GET' });
  await expect(new AgentAssemblyClient(respond([{ kind: 'other', label: 'x' }])).usages(id)).rejects.toBeInstanceOf(DataError);
  await new AgentAssemblyClient(respond(null, 204)).remove(id);
  expect(calls.at(-1)).toEqual({ url: '/api/v1/agents/' + id, method: 'DELETE' });
});
