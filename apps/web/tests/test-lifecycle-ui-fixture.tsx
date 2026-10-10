/** PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY. No backend, worker, identity or model claim. */
import { createRoot } from 'react-dom/client';
import { StrictMode } from 'react';
import { accessToken } from '../src/data/access';
import type { AgentConfiguration, AgentDraft, FrozenAgentVersion } from '../src/data/agent-assembly';
import type { AgentEntryPolicy } from '../src/data/agent-runtime-test';
import type { BusinessVersion, CapabilityDeclarationV4 } from '../src/data/business-modeling-contract';
import { platform } from '../src/data/service';
import { RealAgents } from '../src/features/RealAgents';
import { RealAgentBuilder } from '../src/features/RealAgentBuilder';
import { RealAgentRuntimeTest } from '../src/features/RealAgentRuntimeTest';
import { RealBusinessPublication } from '../src/features/RealBusinessPublication';
import { useLocation } from '../src/ui/router';
import '../src/styles.css';
import '../src/ui/foundation.css';
import '../src/ui/motion.css';
import '../src/ui/workspaces.css';
import '../src/ui/responsive.css';

const uid = (n: number) => 'a1100000-0000-4000-8000-' + String(n).padStart(12, '0');
const ids = { actor: uid(1), agent: uid(2), business: uid(3), businessVersion: uid(4), capability: uid(5), candidate: uid(6), publication: uid(7), version: uid(8), configuration: uid(9), claim: uid(10), result: uid(11), policy: uid(12), knowledge: uid(13) };
const now = '2026-10-10T00:00:00Z';
const declaration: CapabilityDeclarationV4 = { id: ids.capability, name: '隔离查询能力', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: '只读合成事实', side_effects: 'none', intent: 'sync', capability_requirement_ids: [], authorization_requirement: { resource_type: 'business_capability', action: 'query', any_of_roles: [{ resource_id: uid(30), version: '1' }], scope: 'all', resource_ids: [] } };
const businessVersion: BusinessVersion = { id: ids.businessVersion, business_id: ids.business, revision: 1, status: 'Frozen', integrity_hash: 'b'.repeat(64), actor_id: ids.actor, trace_id: ids.actor, frozen_at: now, dependencies: [], readiness: { facts: [], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'synthetic' },
  blueprint: { schema_version: '4', metadata: { name: '合成生命周期业务', purpose: '仅浏览器传输边界验证' }, requirements: [], bindings: [], fields: [], ui_fields: [], workflow: null, rules: [], statuses: [], transitions: [], permission_policies: [], capabilities: [declaration], runtime_definition: { human_tasks: [], status_mappings: [] }, configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] } } };
const candidate = { id: ids.candidate, mapping: { business_id: ids.business, business_version_id: ids.businessVersion, capability_id: ids.capability, operation: 'instances', node_id: null, task_action: null }, declaration, digest: 'a'.repeat(64), business_hash: 'b'.repeat(64), created_by: ids.actor, created_at: now };
const reference = { publication_id: ids.publication, candidate_id: ids.candidate, digest: 'a'.repeat(64), business_id: ids.business,
  business_version_id: ids.businessVersion, business_hash: 'b'.repeat(64), capability_id: ids.capability, capability_version: '1' };
interface Configuration { id: string; agent_id: string; agent_version_id: string; agent_hash: string; revision: number; digest: string; environment: 'TEST'; policy: AgentEntryPolicy }
type JsonObject = Record<string, unknown>;
interface State { draft: AgentDraft | null; versions: FrozenAgentVersion[]; configuration: Configuration | null; claim: JsonObject | null; availability: JsonObject | null; publication: JsonObject | null; evidence: JsonObject | null; testState: 'requested' | 'outcome_unproven' | 'passed'; calls: { path: string; method: string; body?: unknown }[] }
const stateKey = 'test-lifecycle-ui-transport-v1';
const state: State = JSON.parse(sessionStorage.getItem(stateKey) ?? 'null') ?? { draft: null, versions: [], configuration: null, claim: null, availability: null, publication: null, evidence: null, testState: 'requested', calls: [] };
const persist = () => sessionStorage.setItem(stateKey, JSON.stringify(state));
let fault: { path: string; method: string; kind: 'denied' | 'conflict' | 'lost' } | null = null;
const asObject = (value: unknown): JsonObject => value as JsonObject;
const originalFetch = window.fetch.bind(window);
window.fetch = async (input, init) => {
  const url = new URL(String(input), window.location.origin);
  if (!url.pathname.startsWith('/api/v1/')) return originalFetch(input, init);
  const path = url.pathname.slice('/api/v1'.length), method = init?.method ?? 'GET';
  const body = init?.body ? JSON.parse(String(init.body)) as JsonObject : {};
  state.calls.push({ path: path + url.search, method, ...(init?.body ? { body } : {}) }); persist();
  const currentFault = fault?.path === path && fault.method === method ? fault : null;
  if (currentFault) fault = null;
  if (currentFault?.kind === 'denied') return Response.json({ detail: 'synthetic current authority denied' }, { status: 403 });
  if (currentFault?.kind === 'conflict') {
    if (path.endsWith('/draft') && state.draft) { state.draft.revision++; state.draft.configuration.description = '另一窗口的已保存修订'; }
    if (path.endsWith('/runtime-configuration') && state.configuration) { state.configuration.revision++; state.configuration.digest = 'e'.repeat(64); }
    persist(); return Response.json({ detail: 'synthetic stale revision' }, { status: 409 });
  }
  const reply = (value: unknown, status = 200) => { persist(); if (currentFault?.kind === 'lost') throw new TypeError('Synthetic committed write response lost'); return Response.json(value, { status }); };
  if (path === '/access/session') return reply({ subject_id: ids.actor, subject_type: 'human', policy_version: 1 });
  if (path === '/agents' && method === 'GET') return reply(state.draft ? [state.draft] : []);
  if (path === '/agents' && method === 'POST') {
    state.draft = { id: ids.agent, revision: 1, configuration: body as unknown as AgentConfiguration, created_by: ids.actor, created_at: now, updated_at: now };
    return reply(state.draft, 201);
  }
  if (path === '/agents/' + ids.agent && method === 'GET') return reply(state.draft);
  if (path === '/agents/' + ids.agent + '/draft' && method === 'PUT' && state.draft) {
    if (body.expected_revision !== state.draft.revision) return reply({}, 409);
    state.draft = { ...state.draft, revision: state.draft.revision + 1, configuration: body.configuration as AgentConfiguration };
    return reply(state.draft);
  }
  if (path === '/agents/' + ids.agent + '/versions') {
    if (method === 'GET') return reply(state.versions);
    if (!state.draft || body.expected_revision !== state.draft.revision || !state.draft.configuration.model_policy || !state.draft.configuration.publication_ids.length) return reply({}, 409);
    const previous = state.versions.find(version => version.revision === body.expected_revision);
    if (previous) return reply(previous);
    const version: FrozenAgentVersion = { id: ids.version, agent_id: ids.agent, revision: state.draft.revision,
      configuration: structuredClone(state.draft.configuration), capabilities: [reference], integrity_hash: 'c'.repeat(64), actor_id: ids.actor, trace_id: ids.actor, frozen_at: now };
    state.versions.push(version); return reply(version, 201);
  }
  if (path === '/agents/' + ids.agent + '/versions/' + ids.version + '/runtime-configuration') {
    if (method === 'GET') return reply(state.configuration);
    if (body.expected_revision !== (state.configuration?.revision ?? 0)) return reply({}, 409);
    state.configuration = { id: ids.configuration, agent_id: ids.agent, agent_version_id: ids.version, agent_hash: 'c'.repeat(64), revision: (state.configuration?.revision ?? 0) + 1, digest: 'd'.repeat(64), environment: 'TEST', policy: body.policy as unknown as AgentEntryPolicy };
    return reply(state.configuration);
  }
  if (path === '/agent-runtime-configurations/' + ids.configuration + '/tests' && state.configuration) {
    if (!state.claim) state.claim = { id: ids.claim, configuration_id: ids.configuration, configuration_revision: state.configuration.revision,
      configuration_digest: state.configuration.digest, agent_id: ids.agent, agent_version_id: ids.version, agent_hash: 'c'.repeat(64), capabilities: [reference],
      model_evidence: { policy: state.versions[0].configuration.model_policy, pool: 'agent_runtime', task: 'intent_classification', environment: 'TEST', evidence_kind: 'test_adapter' },
      model_evidence_hash: 'f'.repeat(64), environment: 'TEST', channel: body.channel, user_input: body.user_input, idempotency_key: body.idempotency_key,
      actor_id: ids.actor, trace_id: ids.actor, created_at: now, integrity_hash: '1'.repeat(64) };
    if (state.claim.idempotency_key !== body.idempotency_key || state.claim.user_input !== body.user_input || state.claim.channel !== body.channel) return reply({}, 409);
    return reply(state.claim, 202);
  }
  if (path === '/agent-runtime-tests/' + ids.claim && state.claim) {
    const attempt = { id: uid(20), claim_id: ids.claim, claim_hash: state.claim.integrity_hash, conversation_id: uid(21), turn_id: uid(22), actor_id: ids.actor, trace_id: ids.actor };
    const dispatch = { claim_id: ids.claim, attempt_id: attempt.id, invocation_id: uid(23), invocation_hash: '2'.repeat(64), actor_id: ids.actor, trace_id: ids.actor };
    const result = { id: ids.result, state: 'passed', claim_id: ids.claim, claim_hash: state.claim.integrity_hash, attempt_id: attempt.id,
      conversation_id: attempt.conversation_id, turn_id: attempt.turn_id, invocation_id: dispatch.invocation_id, invocation_hash: dispatch.invocation_hash,
      model_evidence_hash: state.claim.model_evidence_hash, actor_id: ids.actor, trace_id: ids.actor, integrity_hash: '3'.repeat(64), coverage: { kind: 'selected_query', channel: state.claim.channel, capability: reference } };
    return reply({ claim: state.claim, state: state.testState, source_matches_current_configuration: true,
      attempt: state.testState === 'requested' ? null : attempt, dispatch: state.testState === 'requested' ? null : dispatch, result: state.testState === 'passed' ? result : null });
  }
  if (path === '/agent-runtime-configurations/' + ids.configuration + '/availability') return reply(state.availability);
  if (path === '/agent-runtime-configurations/' + ids.configuration + '/deploy' && state.configuration && state.claim) {
    if (state.testState !== 'passed' || body.expected_configuration_revision !== state.configuration.revision || body.expected_availability_revision !== (state.availability?.revision ?? 0)) return reply({}, 409);
    state.availability = { configuration_id: ids.configuration, configuration_revision: state.configuration.revision, configuration_digest: state.configuration.digest,
      agent_id: ids.agent, agent_version_id: ids.version, agent_hash: 'c'.repeat(64), environment: 'TEST', capabilities: [reference], enabled: true,
      revision: Number(state.availability?.revision ?? 0) + 1, claim_id: ids.claim, claim_hash: state.claim.integrity_hash, result_id: ids.result, result_hash: '3'.repeat(64),
      model_evidence_hash: state.claim.model_evidence_hash, integrity_hash: '4'.repeat(64), actor_id: ids.actor, trace_id: ids.actor, changed_at: now };
    return reply(state.availability);
  }
  if (path === '/agent-runtime-configurations/' + ids.configuration + '/disable' && state.availability) {
    if (body.expected_availability_revision !== state.availability.revision) return reply({}, 409);
    state.availability = { ...state.availability, enabled: false, revision: Number(state.availability.revision) + 1 };
    return reply(state.availability);
  }
  if (path === '/businesses/' + ids.business + '/versions') return reply([businessVersion]);
  if (path === '/business-capability-publications/candidates' && method === 'POST') return reply(candidate, 201);
  if (path === '/business-capability-publications/candidates/' + ids.candidate) return reply(candidate);
  if (path === '/business-capability-publications/candidates/' + ids.candidate + '/tests') {
    state.evidence = { id: uid(31), candidate_id: ids.candidate, digest: candidate.digest, state: 'passed', execution_ref: uid(32), actor_id: ids.actor, trace_id: ids.actor, created_at: now };
    return reply(state.evidence, 201);
  }
  if (path === '/business-capability-publications/candidates/' + ids.candidate + '/publish') {
    if (!state.evidence || body.confirmed !== true) return reply({}, 409);
    state.publication ??= { id: ids.publication, candidate_id: ids.candidate, test_id: state.evidence.id, enabled: true, revision: 1, published_by: ids.actor, published_at: now };
    return reply(state.publication, 201);
  }
  if (path === '/business-capability-publications/' + ids.publication + '/disable' && state.publication) {
    if (state.publication.enabled) state.publication = { ...state.publication, enabled: false, revision: Number(state.publication.revision) + 1 };
    return reply(state.publication);
  }
  if (path === '/business-capability-publications/' + ids.publication) return reply(state.publication);
  if (path === '/business-capability-publications') return reply(state.publication ? [{ publication: state.publication, candidate,
    business_name: '合成生命周期业务', business_purpose: '仅浏览器传输边界验证', business_revision: 1, selectable: state.publication.enabled === true }] : []);
  return reply({ detail: 'unimplemented transport fixture route: ' + path }, 404);
};

declare global { interface Window {
  testLifecycleFixture: { ids: typeof ids; state: State; fault(path: string, method: string, kind: 'denied' | 'conflict' | 'lost'): void; outcome(state: State['testState']): void; snapshot(): JsonObject };
} }
window.testLifecycleFixture = { ids, state, fault(path, method, kind) { fault = { path, method, kind }; }, outcome(value) { state.testState = value; persist(); }, snapshot() { return asObject(structuredClone(state)); } };
platform.overrides.agents = 'api';
accessToken.accept('synthetic-lifecycle-transport-only', 3600);
function FixtureRoot() {
  const location = useLocation(), query = new URLSearchParams(location.split('?')[1]);
  if (location.startsWith('/businesses/')) return <RealBusinessPublication businessId={ids.business} />;
  if (location.startsWith('/testing')) return <RealAgentRuntimeTest agentId={query.get('agent') ?? ids.agent} />;
  if (location.startsWith('/agents/')) return <RealAgentBuilder id={ids.agent} />;
  return <RealAgents />;
}
createRoot(document.getElementById('root')!).render(<StrictMode><FixtureRoot /></StrictMode>);
