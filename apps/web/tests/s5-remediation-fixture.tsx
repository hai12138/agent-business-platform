/** Browser test double only. Never imported by the application or a delivery entry. */
import { createRoot } from 'react-dom/client';
import { ConversationRuntimeClient } from '../src/data/conversation-runtime';
import { DataError } from '../src/data/contracts';
import { accessToken } from '../src/data/access';
import { RealOrdinaryConversation, RealOrdinaryPortal } from '../src/features/RealOrdinaryConversation';
import { useLocation } from '../src/ui/router';
import { AgentDetail, Agents } from '../src/features/Agents';
import { platform } from '../src/data/service';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const id = 'a1100000-0000-4000-8000-000000000001';
const other = 'a1100000-0000-4000-8000-000000000002';
const field = 'a1100000-0000-4000-8000-000000000003';
const calls: { path: string; method: string; body?: unknown }[] = [];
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
const originalFetch = window.fetch.bind(window);
window.fetch = async (input, init) => {
  const url = new URL(String(input), window.location.origin);
  if (!url.pathname.startsWith('/api/v1/')) return originalFetch(input, init);
  const path = url.pathname.slice('/api/v1'.length) + url.search, method = init?.method ?? 'GET';
  const body = init?.body ? JSON.parse(String(init.body)) : undefined;
  calls.push({ path, method, body });
  if (path === '/access/session') return Response.json({ subject_id: id, subject_type: 'human', policy_version: 1 });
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
  if (path === '/agents/' + id + '/versions') return Response.json([]);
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

declare global { interface Window { s5FixtureCalls: typeof calls; s5FixtureReauthenticate(): void } }
window.s5FixtureCalls = calls;
window.s5FixtureReauthenticate = () => accessToken.recheck();
function FixtureRoot() {
  const location = useLocation();
  if (location.includes('agent-centre=1')) {
    platform.overrides.agents = 'api';
    return <Agents />;
  }
  if (location.startsWith('/agents/' + createdId + '/builder')) return <AgentDetail id={createdId} builder />;
  if (location.includes('builder=1')) {
    platform.overrides.agents = 'api';
    return <AgentDetail id={id} builder />;
  }
  return location.includes('conversation=') ? <RealOrdinaryConversation client={runtime} /> : <RealOrdinaryPortal client={runtime} />;
}
createRoot(document.getElementById('root')!).render(<FixtureRoot />);
