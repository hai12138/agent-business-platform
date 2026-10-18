/** Browser test double only. Never imported by the application or a delivery entry. */
import { createRoot } from 'react-dom/client';
import { ConversationRuntimeClient } from '../src/data/conversation-runtime';
import { DataError } from '../src/data/contracts';
import { accessToken } from '../src/data/access';
import { RealOrdinaryConversation, RealOrdinaryPortal } from '../src/features/RealOrdinaryConversation';
import { useLocation } from '../src/ui/router';
import { AgentDetail, Agents } from '../src/features/Agents';
import { platform } from '../src/data/service';
import { App } from '../src/App';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';
const field = 'a1100000-0000-4000-8000-000000000003';
const calls: { path: string; method: string; body?: unknown }[] = [];
const now = '2026-10-03T00:00:00Z';
const sharedTask = { id, instance_id: other, engine_task_id: 'synthetic-engine-handle', node_id: '共享复核', state: 'completed', participants: [], candidate_ids: [], pending_command_id: null, revision: 2, error_code: null, created_at: now, updated_at: now };
const sharedSummary = { id: other, business_id: other, version_id: field, deployment_id: field, business_name: '共享实例', business_status_id: id, business_status_label: '已核对', workflow_state: 'completed', integration_status: 'succeeded', applicant_id: id, revision: 3, updated_at: now };
let lost = false;
const validation = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };
const reference = { publication_id: id, candidate_id: id, digest: 'a'.repeat(64), business_id: id,
  business_version_id: id, business_hash: 'b'.repeat(64), capability_id: id, capability_version: '1' };
// Public HTTP double for the actual API-mode Builder route; no product repository is mocked.
let agentDraft = { id, revision: 1, configuration: { name: '隔离装配 Agent', description: '浏览器公开契约验证',
  instruction: '', model_policy: null, publication_ids: [] as string[], extra_knowledge: [], channel_intent: ['web', 'h5'],
  router: { mode: 'authorized_intent', ambiguous: 'clarify', no_match: 'clarify' } },
  created_by: id, created_at: '2026-10-03T00:00:00Z', updated_at: '2026-10-03T00:00:00Z' };
const createdId = 'a1100000-0000-4000-8000-000000000004';
let createdDraft: typeof agentDraft | undefined;
let createRejected = false;
const agentTestReady = new URLSearchParams(window.location.search).has('agent-test-ready') || window.location.pathname === '/testing' && new URLSearchParams(window.location.search).has('version');
const testVersion = { id: other, agent_id: id, revision: 1, configuration: { ...agentDraft.configuration, model_policy: { resource_id: field, version: '1' }, publication_ids: [id] }, capabilities: [reference], integrity_hash: 'a'.repeat(64), actor_id: id, trace_id: id, frozen_at: now };
const testConfiguration = { id: field, agent_id: id, agent_version_id: other, agent_hash: testVersion.integrity_hash, revision: 2, digest: 'b'.repeat(64), environment: 'TEST', policy: { access: { kind: 'users', user_ids: [id] }, test_audience_user_ids: [id], channels: ['web', 'h5'] } };
let testClaim = { id: createdId, configuration_id: field, configuration_revision: 2, configuration_digest: testConfiguration.digest, agent_id: id, agent_version_id: other, agent_hash: testVersion.integrity_hash, capabilities: [reference], model_evidence: { policy: testVersion.configuration.model_policy, pool: 'agent_runtime', task: 'intent_classification', environment: 'TEST', evidence_kind: 'test_adapter' }, model_evidence_hash: 'c'.repeat(64), environment: 'TEST', channel: 'h5', user_input: '读取当前事项', idempotency_key: 'retained-test-key', actor_id: id, trace_id: id, created_at: now, integrity_hash: 'd'.repeat(64) };
const originalFetch = window.fetch.bind(window);
window.fetch = async (input, init) => {
  const url = new URL(String(input), window.location.origin);
  if (!url.pathname.startsWith('/api/v1/')) return originalFetch(input, init);
  const path = url.pathname.slice('/api/v1'.length) + url.search, method = init?.method ?? 'GET';
  const accountLabels = url.pathname === '/api/v1/platform-user-account-labels';
  const body = init?.body ? accountLabels ? String(init.body) : JSON.parse(String(init.body)) : undefined;
  calls.push({ path, method, body });
  if (accountLabels) {
    const ids = url.searchParams.getAll('user_id');
    const headers = { 'Cache-Control': 'no-store', Pragma: 'no-cache' };
    if (method !== 'GET' || init?.body != null || [...url.searchParams.keys()].some(key => key !== 'user_id')
      || ids.length < 1 || ids.length > 10 || new Set(ids).size !== ids.length
      || ids.some(value => !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value))) {
      return Response.json({ code: 'invalid_request' }, { status: 422, headers });
    }
    if (ids.some(value => value !== id)) return Response.json({ code: 'forbidden' }, { status: 403, headers });
    return Response.json({ items: ids.map(platform_user_id => ({ platform_user_id, username: '合成门户账号', status: 'available' })) }, { headers });
  }
  if (path === '/access/session') return Response.json({ subject_id: id, subject_type: 'human', policy_version: 1 });
  if (path.startsWith('/human-tasks?') || path === '/human-tasks') return Response.json({ items: [sharedTask], next_cursor: null });
  if (path === '/human-tasks/' + id + '/interaction') return Response.json({ task: sharedTask, summary: sharedSummary, node_name: '共享复核', fields: [], actions: [] });
  if (path === '/business-instances/' + other + '/timeline') return Response.json({ instance_id: other, events: [], diagnostics: [] });
  if (path === '/business-instances/' + other + '/detail') return Response.json({ summary: sharedSummary, fields: [], workflow_nodes: [], tasks: [sharedTask], next_task_cursor: null });
  if (path.startsWith('/agents?') && method === 'GET') return Response.json([agentDraft, ...(createdDraft ? [createdDraft] : [])]);
  if (path === '/agents' && method === 'POST') {
    if (!createRejected) { createRejected = true; return Response.json({}, { status: 422 }); }
    createdDraft = { ...agentDraft, id: createdId, revision: 1, configuration: body };
    return Response.json(createdDraft);
  }
  if (path === '/agents/' + createdId && method === 'GET') return Response.json(createdDraft);
  if (path === '/agents/' + id && method === 'GET') return Response.json(agentDraft);
  if (path === '/agents/' + id + '/draft' && method === 'PUT') {
    if (body.expected_revision !== agentDraft.revision) return Response.json({}, { status: 409 });
    agentDraft = { ...agentDraft, revision: agentDraft.revision + 1, configuration: body.configuration };
    return Response.json(agentDraft);
  }
  if (path === '/agents/' + id + '/versions') return Response.json(agentTestReady ? [testVersion] : []);
  if (path === '/agents/' + id + '/versions/' + other + '/runtime-configuration') return Response.json(testConfiguration);
  if (path === '/agent-runtime-configurations/' + field + '/tests' && method === 'POST') {
    testClaim = { ...testClaim, channel: body.channel, user_input: body.user_input, idempotency_key: body.idempotency_key };
    return Response.json(testClaim, { status: 202 });
  }
  if (path === '/agent-runtime-tests/' + createdId) {
    const state = window.s5FixtureTestState ?? 'requested';
    const attempt = { id, claim_id: createdId, claim_hash: testClaim.integrity_hash, conversation_id: other, turn_id: other, actor_id: id, trace_id: id };
    const dispatch = { claim_id: createdId, attempt_id: id, invocation_id: field, invocation_hash: 'e'.repeat(64), actor_id: id, trace_id: id };
    const result = { id: field, state: 'passed', claim_id: createdId, claim_hash: testClaim.integrity_hash, attempt_id: id, conversation_id: other, turn_id: other, invocation_id: field, invocation_hash: dispatch.invocation_hash, model_evidence_hash: testClaim.model_evidence_hash, actor_id: id, trace_id: id, integrity_hash: 'f'.repeat(64), coverage: { kind: 'selected_query', channel: testClaim.channel, capability: reference } };
    return Response.json({ claim: testClaim, state, source_matches_current_configuration: true, attempt: state === 'requested' ? null : attempt, dispatch: state === 'requested' ? null : dispatch, result: state === 'passed' ? result : null });
  }
  if (path.startsWith('/business-capability-publications?')) return Response.json([{ publication: { id: other, candidate_id: other, enabled: true, revision: 1 },
    candidate: { id: other, mapping: { business_id: other, business_version_id: other, capability_id: field, operation: 'instances' },
      declaration: { id: field, name: '隔离读取能力', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: '读取公开事实', side_effects: '无' },
      digest: 'a'.repeat(64), business_hash: 'b'.repeat(64) }, business_name: '独立装配业务', business_purpose: '不修改源业务', business_revision: 1, selectable: true }]);
  return Response.json({}, { status: 404 });
};
const runtime = new ConversationRuntimeClient({ async request(path, method = 'GET', body) {
  calls.push({ path, method, body });
  const current = path.includes(other) ? other : id;
  if (path === '/access/session') return { subject_id: id, subject_type: 'human', policy_version: 1 };
  if (path === '/conversations' && method === 'GET') return [];
  if (path.startsWith('/agent-runtime-entries?')) return [{ configuration_id: id, configuration_revision: 1,
    agent_id: id, name: '隔离目录 Agent', description: '合成公开契约，只验证界面与客户端', agent_version_id: id,
    agent_hash: 'a'.repeat(64), capabilities: [{ publication_id: id, name: '合成 Start', kind: 'Action' }] }];
  if (path.includes('/messages?')) return new URLSearchParams(window.location.search).has('recover') && current === id ? [{ id, conversation_id: id, turn_id: id, owner_id: id, role: 'user', text: '刷新前已保存的申请' }] : [];
  if (path.includes('/operations?')) {
    const recovering = new URLSearchParams(window.location.search).get('recover');
    const offer = { id, conversation_id: id, turn_id: id, owner_id: id, conversation_revision: 2, integrity_hash: 'ab'.repeat(32), request: { publication_id: id, target: { kind: 'start', deployment_id: id }, expected_conversation_revision: 2, idempotency_key: 'retained-offer', fields: { [field]: '刷新前准备的输入' } } };
    const confirmation = { id, offer_id: id, offer_hash: offer.integrity_hash, conversation_id: id, turn_id: id, owner_id: id, execution_id: id, request: { offer_hash: offer.integrity_hash, expected_conversation_revision: 2, idempotency_key: 'retained-confirmation', confirmed: true } };
    return { conversation_id: current, turn_id: current, next_offset: null, items: recovering && current === id ? [{ kind: 'action', offer, confirmation: recovering === 'offered' ? null : confirmation, receipt: recovering === 'offered' ? null : { invocation_ref: id, execution_id: id, mode: 'action', result: { kind: 'action', state: 'succeeded' } } }] : [] };
  }
  if (path.endsWith('/messages')) return { id: current, conversation_id: current, conversation_revision: 2 };
  if (/\/turns\/[^/]+$/.test(path)) return { id: current, conversation_id: current, conversation_revision: 2,
    revision: 3, status: new URLSearchParams(window.location.search).get('scenario') === 'failed' ? 'failed' : 'completed' };
  if (path.endsWith('/interaction')) {
    const scenario = new URLSearchParams(window.location.search).get('scenario');
    const start = { reference, name: '合成 Start', kind: 'Action', description: '只验证公开边界' };
    const first = { ...start, kind: 'Query', name: '查询甲' }, second = { ...first, name: '查询乙', reference: { ...reference, publication_id: other } };
    const selected = scenario === 'clarify' ? [] : scenario === 'query' ? [first, second] : [start];
    return { response: { id: current, claim_id: current, turn_id: current, turn_revision: 3,
      conversation_id: current, owner_id: id, role: 'assistant', text: scenario === 'clarify' ? '请明确业务后继续' : scenario === 'query' ? '请明确选择查询甲或查询乙' : '请核对发起信息',
      text_trust: 'untrusted', evidence_kind: 'test_adapter', business_effect: 'none', integrity_hash: 'a'.repeat(64),
      decision: { outcome: scenario === 'clarify' ? 'clarification_required' : scenario === 'query' ? 'ambiguous' : 'single_match', choices: selected, requires_confirmation: scenario !== 'query' && scenario !== 'clarify', clarification: scenario === 'clarify' ? '请明确业务后继续' : null } },
      choices: scenario === 'clarify' ? [] : scenario === 'query' ? selected.map(capability => ({ capability, projections: [{ items: [], next_cursor: null }] })) : [{ capability: start, projections: [{ deployment: { id, business_id: id, version_id: id, business_name: '合成业务', environment: 'TEST', ready: true }, confirmation: true, sources: ['api'], fields: [
    { id: field, label: '申请说明', section: '申请', field_type: 'text', required: true, readonly: false, validation, value: null },
    { id: other, label: '原始只读事实', section: '申请', field_type: 'boolean', required: true, readonly: true, validation, value: false },
      ] }] }] };
  }
  if (path.endsWith('/query-invocations')) return { id: other, conversation_id: current, turn_id: current, mode: 'query', request: body, execution_id: id };
  if (path.endsWith('/action-offers')) {
    if (new URLSearchParams(window.location.search).has('delay')) await new Promise(resolve => setTimeout(resolve, 2000));
    return { id, conversation_id: current, turn_id: current, conversation_revision: 2, integrity_hash: 'ab'.repeat(32), request: body };
  }
  if (path.endsWith('/confirm')) {
    if (!lost && new URLSearchParams(window.location.search).has('lost')) { lost = true; throw new DataError('network', '合成传输：服务端提交后响应丢失'); }
    return { id };
  }
  if (path.startsWith('/agent-invocations/') && path.endsWith('/receipt')) return { contract: 'platform-agent-invocation/1', invocation_ref: other, execution_id: id, mode: 'query', result: { kind: 'query', data: { items: [], next_cursor: null } } };
  if (path.endsWith('/receipt')) return { invocation_ref: id, result: { state: 'succeeded' } };
  return { id: current, owner_id: id, agent_id: id, mode: 'runtime', channel: 'web', title: current === id ? '隔离会话 A' : '隔离会话 B', revision: 2 };
} });

declare global { interface Window { s5FixtureCalls: typeof calls; s5FixtureReauthenticate(): void; s5FixtureTestState?: 'requested' | 'outcome_unproven' | 'passed' } }
window.s5FixtureCalls = calls;
window.s5FixtureReauthenticate = () => accessToken.recheck();
// Synthetic bearer scoped to this browser-only HTTP double; no real credentials or SSO claim.
accessToken.accept('synthetic-s5-browser-only', 3600);
function FixtureRoot() {
  const location = useLocation();
  if (location.startsWith('/testing')) {
    platform.overrides.agents = 'api';
    return <App />;
  }
  if (location.startsWith('/my-work') || location.startsWith('/h5/instances/')) {
    platform.overrides.work = 'api';
    return <App />;
  }
  if (location.includes('agent-centre=1')) {
    platform.overrides.agents = 'api';
    return <Agents />;
  }
  if (location.startsWith('/agents/' + createdId + '/builder')) return <AgentDetail id={createdId} builder />;
  if (location.includes('builder=1')) {
    platform.overrides.agents = 'api';
    return <AgentDetail id={id} builder />;
  }
  const mobile = new URLSearchParams(location.split('?')[1]).get('channel') === 'h5';
  return location.includes('conversation=') ? <RealOrdinaryConversation client={runtime} mobile={mobile} /> : <RealOrdinaryPortal client={runtime} mobile={mobile} />;
}
createRoot(document.getElementById('root')!).render(<FixtureRoot />);
