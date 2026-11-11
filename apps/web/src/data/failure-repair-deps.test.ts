import { describe, expect, it, vi } from 'vitest';
import { AgentAssemblyClient } from './agent-assembly';
import { AnalystHttpRepository } from './analyst-api';
import { AnalystWorkspaceService } from './analyst-workspace';
import { HttpRepository } from './http';
import { nextCapabilityVersion, readinessGaps, replacePublicationIds, runFlowRequest, withDescriptions } from './failure-repair-deps';
import type { BusinessBlueprint, Readiness } from './business-modeling-contract';


const conversationId='a5100000-0000-4000-8000-000000000001';
const businessId='a5100000-0000-4000-8000-000000000002';
const ownerId='a5100000-0000-4000-8000-000000000003';
const turnId='a5100000-0000-4000-8000-000000000004';
const messageId='a5100000-0000-4000-8000-000000000005';
const traceId='a5100000-0000-4000-8000-000000000006';
const timestamp='2026-09-28T00:00:00Z';
const startRequest={name:'Independent service',goal:'Clarify an independently described process',channel:'web' as const,idempotency_key:'start-one'};
const messageRequest={expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'message-one',text:'First ask which information is required'};
const conversation={id:conversationId,owner_id:ownerId,business_id:businessId,request:startRequest,request_hash:'a'.repeat(64),revision:1,status:'active',trace_id:traceId,created_at:timestamp,updated_at:timestamp};
const accepted={id:turnId,conversation_id:conversationId,owner_id:ownerId,business_id:businessId,request:messageRequest,input_hash:'b'.repeat(64),message_id:messageId,revision:1,status:'accepted',evidence_kind:'test_adapter',job:null,questions:[],proposal_id:null,result_hash:null,trace_id:traceId,created_at:timestamp,updated_at:timestamp};
const message={id:messageId,conversation_id:conversationId,turn_id:turnId,owner_id:ownerId,role:'user',text:messageRequest.text,created_at:timestamp};
const proposalId='a5100000-0000-4000-8000-000000000007';
const draftBlueprint={schema_version:'4',metadata:{name:startRequest.name,purpose:startRequest.goal},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]}};
const generatedJob={id:'a5100000-0000-4000-8000-000000000008',turn_id:turnId,context_hash:'c'.repeat(64),context:{pool_kind:'platform_ai',task:'business_modeling',model_policy_ref:'s5-platform-modeling-test@1',evidence_kind:'test_adapter',business_id:businessId,business_revision:1,authoritative_draft:draftBlueprint,message,conversation_history:[message]}};
const proposalTurn={...accepted,status:'proposal',revision:3,job:generatedJob,proposal_id:proposalId,result_hash:'d'.repeat(64)};
const pendingProposal={id:proposalId,business_id:businessId,base_revision:1,interview:{statement:'A proposed clarification',operations:[{kind:'set_metadata',value:{name:startRequest.name,purpose:'Human-reviewed purpose'}}]},proposed:{...draftBlueprint,metadata:{name:startRequest.name,purpose:'Human-reviewed purpose'}},diff:[{section:'metadata',before:startRequest.goal,after:'Human-reviewed purpose'}],actor_id:ownerId,created_at:timestamp,trace_id:traceId,status:'pending',provider:'deterministic'};
const confirmationRequest={proposal_id:proposalId,expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'confirm-one'};
const confirmation={id:'a5100000-0000-4000-8000-000000000009',conversation_id:conversationId,turn_id:turnId,business_id:businessId,proposal_id:proposalId,actor_id:ownerId,request:confirmationRequest,request_hash:'e'.repeat(64),business_revision:2,trace_id:traceId,created_at:timestamp};

function recorder() {
  const requests: { method: string; path: string; body: unknown }[] = [];
  const http = new HttpRepository('/api', async (input, init) => {
    const path = String(input), method = init?.method ?? 'GET';
    requests.push({ method, path: path.replace('/api/v1', ''), body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path.endsWith('/messages') && method === 'POST') return Response.json(accepted, { status: 202 });
    if (path.endsWith('/proposal')) return Response.json(pendingProposal);
    if (path.endsWith('/confirm')) return Response.json(confirmation);
    if (path.endsWith('/turns/' + turnId)) return Response.json(proposalTurn);
    return Response.json(conversation);
  });
  return { requests, service: new AnalystWorkspaceService(new AnalystHttpRepository(http)) };
}

describe('flow request against the analyst contract', () => {
  it('sends the same HTTP sequence as the wizard: message, turn, proposal, confirm, proposal', async () => {
    const wizard = recorder();
    {
      const owner = await wizard.service.get(conversationId);
      wizard.requests.length = 0;
      const sent = await wizard.service.send(owner, 1, messageRequest.text, 'message-one');
      const turn = await wizard.service.turn(owner, sent.id);
      const proposal = await wizard.service.proposal(owner, turn);
      await wizard.service.confirm(owner, turn, proposal, 1, 'confirm-one');
      await wizard.service.proposal(owner, turn);
    }
    const repair = recorder();
    const owner = await repair.service.get(conversationId);
    repair.requests.length = 0;
    const keys = ['message-one', 'confirm-one'];
    const invoke = vi.fn(async () => undefined);
    const outcome = await runFlowRequest({ analyst: repair.service, conversation: owner, businessRevision: async () => 1, invoke, key: () => keys.shift() as string, wait: async () => undefined }, messageRequest.text);
    expect(outcome).toEqual({ kind: 'changed' });
    expect(invoke).toHaveBeenCalledTimes(1);
    expect(repair.requests).toEqual(wizard.requests);
    expect(repair.requests.map(item => item.method + ' ' + item.path.replace(conversationId, 'C').replace(turnId, 'T'))).toEqual([
      'POST /analyst-conversations/C/messages', 'GET /analyst-conversations/C/turns/T', 'GET /analyst-conversations/C/turns/T/proposal',
      'POST /analyst-conversations/C/turns/T/proposal/confirm'.replace('/proposal/confirm', '/proposals/' + proposalId + '/confirm').replace(proposalId, 'P'), 'GET /analyst-conversations/C/turns/T/proposal',
    ].map(entry => entry.replace('/proposals/P/confirm', '/confirm')));
    expect(repair.requests[0].body).toEqual({ expected_conversation_revision: 1, expected_business_revision: 1, idempotency_key: 'message-one', text: messageRequest.text });
    expect(repair.requests[3].body).toEqual(confirmationRequest);
  });

  it('returns a clarification question without confirming anything', async () => {
    const questions = { ...proposalTurn, status: 'questions', proposal_id: null, questions: ['谁来审批？'] };
    const http = new HttpRepository('/api', async (input, init) => {
      const path = String(input);
      if (path.endsWith('/messages') && init?.method === 'POST') return Response.json(accepted, { status: 202 });
      if (path.endsWith('/turns/' + turnId)) return Response.json(questions);
      return Response.json(conversation);
    });
    const service = new AnalystWorkspaceService(new AnalystHttpRepository(http));
    const outcome = await runFlowRequest({ analyst: service, conversation: await service.get(conversationId), businessRevision: async () => 1, invoke: async () => undefined, key: () => 'message-one', wait: async () => undefined }, messageRequest.text);
    expect(outcome).toEqual({ kind: 'question', question: '谁来审批？' });
  });
});

describe('readiness gaps', () => {
  const definition = { requirements: [{ id: 'r1', kind: 'business_role', description: '招聘专员', source_node_id: 'n1', mandatory: true, confirmed: false }], workflow: { nodes: [{ id: 'n1', name: '初试', kind: 'human_task' }] } } as unknown as BusinessBlueprint;
  const readiness = { design_ready: true, test_ready: false, production_ready: false, facts: [
    { key: 'requirement/r1', state: 'NeedsConfirmation', detail: 'x', mandatory: true, requirement_state: null },
    { key: 'node/n1/role', state: 'MissingDependency', detail: 'Human task needs an existing global Business Role requirement', mandatory: true, requirement_state: null },
    { key: 'workflow', state: 'Ready', detail: 'Connected, typed BPMN definition', mandatory: true, requirement_state: null },
    { key: 'requirement/optional', state: 'Conflict', detail: 'x', mandatory: false, requirement_state: null },
  ] } as unknown as Readiness;
  it('lists only mandatory pending facts with the wizard labels', () => {
    expect(readinessGaps(readiness, definition)).toEqual(['资源需求 · 招聘专员', '节点「初试」处理角色']);
    expect(readinessGaps({ ...readiness, test_ready: true, facts: [readiness.facts[2]] } as Readiness, definition)).toEqual([]);
  });
});

describe('capability and agent payloads', () => {
  it('replaces semantics and bumps only the version of the listed capabilities', () => {
    const list = [{ id: 'a', version: '1', semantics: 's1', name: 'A' }, { id: 'b', version: '2', semantics: 's2', name: 'B' }, { id: 'c', version: 'v', semantics: 's3', name: 'C' }];
    expect(withDescriptions(list, new Map([['a', 'new'], ['c', 'newer']]))).toEqual([
      { id: 'a', version: '2', semantics: 'new', name: 'A' }, list[1], { id: 'c', version: 'v.1', semantics: 'newer', name: 'C' },
    ]);
    expect(nextCapabilityVersion('9')).toBe('10');
  });
  it('keeps other businesses\' publications and their order, and only swaps this business', () => {
    const mine = new Set(['m1', 'm2']);
    expect(replacePublicationIds(['o1', 'm1', 'o2', 'm2'], mine, new Map([['m1', 'n1'], ['m2', 'n2']]))).toEqual(['o1', 'o2', 'n1', 'n2']);
    expect(replacePublicationIds(['o1', 'm1'], mine, new Map())).toEqual(['o1', 'm1']);
    expect(replacePublicationIds(['o1', 'm1'], mine, new Map([['m1', 'o1']]))).toEqual(['o1']);
  });
  it('sends the whole configuration unchanged apart from the publication ids and the instruction through the real draft client', async () => {
    const agentId = 'a1100000-0000-4000-8000-000000000001', other = 'a1100000-0000-4000-8000-000000000011', mine = 'a1100000-0000-4000-8000-000000000012', fresh = 'a1100000-0000-4000-8000-000000000013';
    const configuration = { name: 'Agent', description: 'd', instruction: '旧', model_policy: null, publication_ids: [other, mine], extra_knowledge: [], channel_intent: ['web', 'h5'] as ('web' | 'h5')[], router: { mode: 'authorized_intent' as const, ambiguous: 'clarify' as const, no_match: 'clarify' as const } };
    const draft = { id: agentId, revision: 2, configuration, created_by: ownerId, created_at: timestamp, updated_at: timestamp };
    const calls: { path: string; method: string; body: unknown }[] = [];
    const client = new AgentAssemblyClient(new HttpRepository('/api', async (input, init) => {
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ path: String(input), method: init?.method ?? 'GET', body });
      return Response.json({ ...draft, revision: 3, configuration: body.configuration });
    }));
    const next = { ...configuration, publication_ids: replacePublicationIds(configuration.publication_ids, new Set([mine]), new Map([[mine, fresh]])), instruction: '新' };
    await client.save(agentId, 2, next);
    expect(calls).toEqual([{ path: '/api/v1/agents/' + agentId + '/draft', method: 'PUT', body: { expected_revision: 2, configuration: { ...configuration, publication_ids: [other, fresh], instruction: '新' } } }]);
  });
});
