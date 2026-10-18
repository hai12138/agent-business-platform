/** PUBLIC_UI_SERVICE_TRANSPORT_DOUBLE_ONLY. No backend, worker, identity or model claim. */
import { createRoot } from 'react-dom/client';
import { StrictMode } from 'react';
import { accessToken } from '../src/data/access';
import type { AgentConfiguration, AgentDraft, FrozenAgentVersion } from '../src/data/agent-assembly';
import type { AgentEntryPolicy } from '../src/data/agent-runtime-test';
import type { BusinessVersion, CapabilityDeclarationV4, DataField } from '../src/data/business-modeling-contract';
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
const ids = { actor: uid(1), agent: uid(2), business: uid(3), businessVersion: uid(4), capability: uid(5), candidate: uid(6), publication: uid(7), version: uid(8), configuration: uid(9), claim: uid(10), result: uid(11), policy: uid(12), knowledge: uid(13), actionCapability: uid(40), actionCandidate: uid(41), deployment: uid(42), actionField: uid(43), actionIntent: uid(44), actionCommand: uid(45), taskCapability: uid(46), taskNode: uid(47), taskCandidate: uid(48), workflow: uid(49), task: uid(50), instance: uid(51), taskIntent: uid(52), taskCommand: uid(53) };
const now = '2026-10-10T00:00:00Z';
const declaration: CapabilityDeclarationV4 = { id: ids.capability, name: '隔离查询能力', version: '1', kind: 'Query', input_fields: [], output_fields: [], semantics: '只读合成事实', side_effects: 'none', intent: 'sync', capability_requirement_ids: [], authorization_requirement: { resource_type: 'business_capability', action: 'query', any_of_roles: [{ resource_id: uid(30), version: '1' }], scope: 'all', resource_ids: [] } };
const actionDeclaration: CapabilityDeclarationV4 = { ...declaration, id: ids.actionCapability, name: '隔离 Action 存储恢复', kind: 'Action', input_fields: [ids.actionField], intent: 'async', semantics: '合成 Action 请求恢复', side_effects: 'synthetic transport only', authorization_requirement: { ...declaration.authorization_requirement, action: 'action', workflow_operation: 'start' } };
const actionField: DataField = { id: ids.actionField, name: '合成 Action 输入', field_type: 'text', required: true, validation: { minimum: null, maximum: null, min_length: 1, max_length: 200, choices: [] }, classification: 'Public', source: { kind: 'PlatformOwned', source: null, external_key: null, sync_direction: null }, egress_policy: null };
const taskDeclaration: CapabilityDeclarationV4 = { ...actionDeclaration, id: ids.taskCapability, name: '隔离 Task Action 恢复', authorization_requirement: { ...actionDeclaration.authorization_requirement, workflow_operation: 'approve', scope: 'self_owned' } };
const businessVersion: BusinessVersion = { id: ids.businessVersion, business_id: ids.business, revision: 1, status: 'Frozen', integrity_hash: 'b'.repeat(64), actor_id: ids.actor, trace_id: ids.actor, frozen_at: now, dependencies: [], readiness: { facts: [], design_ready: true, test_ready: true, production_ready: false, evidence_origin: 'synthetic' },
  blueprint: { schema_version: '4', metadata: { name: '合成生命周期业务', purpose: '仅浏览器传输边界验证' }, requirements: [], bindings: [], fields: [actionField], ui_fields: [{ field_id: ids.actionField, label: actionField.name, section: '存储异常回归', order: 1, visible: true, editable: true }], workflow: { id: ids.workflow, revision: 1, bpmn_xml: '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"><process id="synthetic"><userTask id="' + ids.taskNode + '"/></process></definitions>', nodes: [{ id: ids.taskNode, name: '合成审批节点', kind: 'human_task', role_requirement_id: null, capability_requirement_id: null, permission_policy: null, knowledge_needs: [], role_need: null, capability_need: null }] }, rules: [], statuses: [], transitions: [], permission_policies: [], capabilities: [declaration, actionDeclaration, taskDeclaration], runtime_definition: { human_tasks: [{ node_id: ids.taskNode, assignment: { mode: 'designated', user_ids: [ids.actor] }, actions: [{ action: 'approve', actor: 'assignee', outcome: 'approved', target_node_id: null, confirmation: true }], forbid_self_approval: true, editable_field_ids: [ids.actionField] }], status_mappings: [] }, configuration: { plugins: [], triggers: [], sla: [], notifications: [], metrics: [], views: [] } } };
const candidate = { id: ids.candidate, mapping: { business_id: ids.business, business_version_id: ids.businessVersion, capability_id: ids.capability, operation: 'instances', node_id: null, task_action: null }, declaration, digest: 'a'.repeat(64), business_hash: 'b'.repeat(64), created_by: ids.actor, created_at: now };
const actionCandidate = { ...candidate, id: ids.actionCandidate, mapping: { ...candidate.mapping, capability_id: ids.actionCapability, operation: 'start' }, declaration: actionDeclaration, digest: '5'.repeat(64) };
const actionDeployment = { id: ids.deployment, business_id: ids.business, version_id: ids.businessVersion, business_name: '隔离 Action 部署', environment: 'TEST', ready: true };
const taskCandidate = { ...candidate, id: ids.taskCandidate, mapping: { ...candidate.mapping, capability_id: ids.taskCapability, operation: 'task_action', node_id: ids.taskNode, task_action: 'approve' }, declaration: taskDeclaration, digest: '7'.repeat(64) };
const runtimeActionField = { id: actionField.id, label: actionField.name, section: '存储异常回归', field_type: actionField.field_type, required: actionField.required, readonly: false, validation: actionField.validation, value: null };
const reference = { publication_id: ids.publication, candidate_id: ids.candidate, digest: 'a'.repeat(64), business_id: ids.business,
  business_version_id: ids.businessVersion, business_hash: 'b'.repeat(64), capability_id: ids.capability, capability_version: '1' };
interface Configuration { id: string; agent_id: string; agent_version_id: string; agent_hash: string; revision: number; digest: string; environment: 'TEST'; policy: AgentEntryPolicy }
type JsonObject = Record<string, unknown>;
interface State { draft: AgentDraft | null; versions: FrozenAgentVersion[]; configuration: Configuration | null; claim: JsonObject | null; availability: JsonObject | null; publication: JsonObject | null; evidence: JsonObject | null; testState: 'requested' | 'outcome_unproven' | 'passed'; calls: { path: string; method: string; body?: unknown }[]; taskIntent?: JsonObject; taskEffectCount?: number; denyTaskInteraction?: boolean; denyTaskReplay?: boolean; taskResponses?: { path: string; method: string; status: number; delivered: boolean }[] }
const stateKey = 'test-lifecycle-ui-transport-v1';
const state: State = JSON.parse(sessionStorage.getItem(stateKey) ?? 'null') ?? { draft: null, versions: [], configuration: null, claim: null, availability: null, publication: null, evidence: null, testState: 'requested', calls: [] };
const persist = () => sessionStorage.setItem(stateKey, JSON.stringify(state));
let fault: { path: string; method: string; kind: 'denied' | 'conflict' | 'lost' } | null = null;
type StorageMethod = 'getItem' | 'removeItem';
const actionStorageKey = 'business-test-action:' + ids.actor + ':' + ids.actionCandidate;
const nativeGetItem = Storage.prototype.getItem;
const storageDescriptors = { getItem: Object.getOwnPropertyDescriptor(Storage.prototype, 'getItem')!, removeItem: Object.getOwnPropertyDescriptor(Storage.prototype, 'removeItem')! };
let pendingStorageFault: StorageMethod | null = null;
const storageFault = { method: null as StorageMethod | null, active: false, hits: 0, markerBeforeRejection: null as string | null };
function rejectActionWithStorageFault(method: StorageMethod) { pendingStorageFault = method; }
function injectStorageFault(method: StorageMethod) {
  storageFault.method = method; storageFault.active = true; storageFault.hits = 0;
  storageFault.markerBeforeRejection = nativeGetItem.call(sessionStorage, actionStorageKey);
  const original = storageDescriptors[method].value as (this: Storage, key: string) => string | null | void;
  Object.defineProperty(Storage.prototype, method, { ...storageDescriptors[method], value(this: Storage, key: string) {
    if (this === sessionStorage && key === actionStorageKey) { storageFault.hits++; throw new Error('synthetic private storage failure'); }
    return original.call(this, key);
  } });
}
function restoreStorage() {
  for (const method of ['getItem', 'removeItem'] as const) Object.defineProperty(Storage.prototype, method, storageDescriptors[method]);
  storageFault.active = false;
}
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
  const reply = (value: unknown, status = 200) => {
    if (path === '/business-capability-publications/candidates/' + ids.taskCandidate + '/action-tests' || path === '/human-tasks/' + ids.task + '/interaction') (state.taskResponses ??= []).push({ path, method, status, delivered: currentFault?.kind !== 'lost' });
    persist(); if (currentFault?.kind === 'lost') throw new TypeError('Synthetic committed write response lost'); return Response.json(value, { status }); };
  if (path === '/platform-user-account-labels') {
    const targets = url.searchParams.getAll('user_id');
    if (method !== 'GET' || init?.body != null || targets.length < 1 || targets.length > 10
      || new Set(targets).size !== targets.length || [...url.searchParams.keys()].some(key => key !== 'user_id')
      || targets.some(id => !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id))) {
      return reply({ code: 'invalid_account_request' }, 422);
    }
    if (targets.some(id => id !== ids.actor)) return reply({ code: 'account_labels_denied' }, 403);
    return reply({ items: targets.map(platform_user_id => ({ platform_user_id, username: 'Synthetic lifecycle login', status: 'available' })) });
  }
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
  if (path === '/workflow-deployments') return reply({ items: [actionDeployment], next_cursor: null });
  if (path === '/workflow-deployments/' + ids.deployment + '/start-interaction') return reply({ deployment: actionDeployment, confirmation: true, sources: ['admin_test'], fields: [runtimeActionField] });
  if (path === '/human-tasks/' + ids.task + '/interaction') {
    if (state.denyTaskInteraction) return reply({ detail: 'synthetic completed task no longer in SELF scope' }, 403);
    return reply({ task: { id: ids.task, instance_id: ids.instance, engine_task_id: 'synthetic-task', node_id: ids.taskNode, state: 'assigned', participants: [{ id: uid(56), user_id: ids.actor, placement: 'original', state: 'active', delegate_id: null, delegated_outcome: null, outcome: null, order: 0 }], candidate_ids: [], pending_command_id: null, revision: 4, error_code: null, created_at: now, updated_at: now }, summary: { id: ids.instance, business_id: ids.business, version_id: ids.businessVersion, deployment_id: ids.deployment, business_name: '隔离审批业务', business_status_id: uid(54), business_status_label: '待审批', workflow_state: 'running', integration_status: 'succeeded', applicant_id: uid(55), revision: 3, updated_at: now }, node_name: '合成审批节点', fields: [runtimeActionField], actions: [{ action: 'approve', enabled: true, confirmation: true, requires_reason: false, requires_input: false, eligible_target_ids: [], failure: null }] });
  }
  if (path === '/business-capability-publications/candidates' && method === 'POST') return reply(body.capability_id === ids.actionCapability ? actionCandidate : body.capability_id === ids.taskCapability ? taskCandidate : candidate, 201);
  if (path === '/business-capability-publications/candidates/' + ids.taskCandidate) return reply(taskCandidate);
  if (path === '/business-capability-publications/candidates/' + ids.taskCandidate + '/action-tests' && method === 'POST') {
    if (state.denyTaskReplay) return reply({ detail: 'synthetic authoritative replay admission denied' }, 403);
    if (state.taskIntent && JSON.stringify(state.taskIntent.input) !== JSON.stringify(body)) return reply({ detail: 'synthetic replay body conflict' }, 409);
    if (!state.taskIntent) {
      if (body.kind !== 'task_action' || body.task_id !== ids.task || body.action !== 'approve' || body.expected_revision !== 4 || body.confirmed !== true) return reply({ detail: 'synthetic invalid original task request' }, 422);
      state.taskIntent = { id: ids.taskIntent, candidate_id: ids.taskCandidate, digest: taskCandidate.digest, actor_id: ids.actor, command_id: ids.taskCommand, mode: 'candidate_test', input: body, request_hash: '8'.repeat(64), trace_id: ids.actor, created_at: now };
      state.taskEffectCount = (state.taskEffectCount ?? 0) + 1;
      state.denyTaskInteraction = true;
    }
    return reply(state.taskIntent, 202);
  }
  if (path === '/business-capability-publications/candidates/' + ids.actionCandidate) return reply(actionCandidate);
  if (path === '/business-capability-publications/candidates/' + ids.actionCandidate + '/action-tests' && method === 'POST') {
    if (pendingStorageFault) {
      const method = pendingStorageFault; pendingStorageFault = null;
      // retain() has persisted the original marker before POST. Fault the rejection cleanup, never initial retention.
      injectStorageFault(method); return reply({ detail: 'synthetic definitive field rejection' }, 422);
    }
    return reply({ id: ids.actionIntent, candidate_id: ids.actionCandidate, digest: actionCandidate.digest, actor_id: ids.actor, command_id: ids.actionCommand, mode: 'candidate_test', input: body, request_hash: '6'.repeat(64), trace_id: ids.actor, created_at: now }, 202);
  }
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
  testLifecycleFixture: { ids: typeof ids; state: State; fault(path: string, method: string, kind: 'denied' | 'conflict' | 'lost'): void; outcome(state: State['testState']): void; snapshot(): JsonObject; rejectActionWithStorageFault(method: StorageMethod): void; restoreStorage(): void; storageSnapshot(): typeof storageFault & { key: string; marker: string | null }; taskAccess(options: { denyInteraction?: boolean; denyReplay?: boolean }): void };
} }
window.testLifecycleFixture = { ids, state, fault(path, method, kind) { fault = { path, method, kind }; }, outcome(value) { state.testState = value; persist(); }, snapshot() { return asObject(structuredClone(state)); }, rejectActionWithStorageFault, restoreStorage, storageSnapshot() { return { ...storageFault, key: actionStorageKey, marker: nativeGetItem.call(sessionStorage, actionStorageKey) }; }, taskAccess(options) { if (options.denyInteraction !== undefined) state.denyTaskInteraction = options.denyInteraction; if (options.denyReplay !== undefined) state.denyTaskReplay = options.denyReplay; persist(); } };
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
