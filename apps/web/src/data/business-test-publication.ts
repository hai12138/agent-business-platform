import { platformId } from './access';
import { DataError, HttpResponseError } from './contracts';
import type { BusinessVersion } from './business-modeling-contract';
import type { RuntimeActionName, RuntimeField, RuntimeValue, TaskCommandInput } from './workflow-runtime-contract';
import { decodeRuntimeField } from './workflow-runtime';
import { randomId, subtleDigest } from './webcrypto';

export interface PublicationTransport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export type PublicationOperation = 'instances' | 'instance' | 'task' | 'start' | 'task_action' | 'enterprise_query' | 'enterprise_action';
export interface PublicationMapping {
  business_id: string; business_version_id: string; capability_id: string; operation: PublicationOperation;
  node_id: string | null; task_action: RuntimeActionName | null;
}
export interface BusinessTestCandidate {
  id: string; mapping: PublicationMapping; declaration: BusinessVersion['blueprint']['capabilities'][number];
  business_hash: string; digest: string; created_by: string; created_at: string;
}
export interface BusinessTestEvidence {
  id: string; candidate_id: string; digest: string; state: 'passed' | 'failed'; execution_ref: string;
  actor_id: string; trace_id: string; created_at: string;
}
export interface BusinessTestPublication {
  id: string; candidate_id: string; test_id: string; enabled: boolean; revision: number;
  published_by: string; published_at: string;
}
export type BusinessActionInput =
  | { kind: 'start'; deployment_id: string; idempotency_key: string; confirmed: true; fields: Record<string, RuntimeValue> }
  | ({ kind: 'task_action'; task_id: string } & TaskCommandInput);
export interface BusinessActionIntent {
  id: string; candidate_id: string; digest: string; actor_id: string; command_id: string;
  mode: 'candidate_test'; input: BusinessActionInput; request_hash: string; trace_id: string; created_at: string;
}
export type BusinessActionHandle = Omit<BusinessActionIntent, 'input'> & { input: Pick<BusinessActionInput, 'kind' | 'idempotency_key'> & { task_id?: string } };
export interface BusinessActionRecovery { key: string; fingerprint: string; request: Omit<Extract<BusinessActionInput, {kind:'start'}>, 'fields'> | Omit<Extract<BusinessActionInput, {kind:'task_action'}>, 'fields' | 'comment'>; uncertain: boolean; intent?: BusinessActionHandle }
export interface BusinessActionReceipt {
  id: string; state: 'pending' | 'dispatching' | 'succeeded' | 'failed' | 'outcome_unknown'; revision: number;
  target_id: string; error_code: string | null;
}
export interface BusinessPublicationItem { publication: BusinessTestPublication; candidate: BusinessTestCandidate; selectable: boolean }
/** A list row is usable only for this exact candidate; an empty page proves no absence. */
export function matchingCandidatePublication(item: BusinessPublicationItem, candidate: BusinessTestCandidate): BusinessTestPublication {
  if (item.candidate.id !== candidate.id || item.candidate.digest !== candidate.digest || item.candidate.business_hash !== candidate.business_hash
    || !equal(item.candidate.mapping, candidate.mapping) || !equal(item.candidate.declaration, candidate.declaration)) throw invalid();
  return decodePublication(item.publication, candidate);
}
const base = '/business-capability-publications';
const invalid = () => new DataError('validation', '业务测试回执来源、版本或证据关联无效；未确认成功。');
const object = (value: unknown): Record<string, unknown> => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
};
const hash = (value: unknown): string => { if (typeof value !== 'string' || !/^[a-f0-9]{64}$/.test(value)) throw invalid(); return value; };
const text = (value: unknown): string => { if (typeof value !== 'string' || !value.trim()) throw invalid(); return value; };
const revision = (value: unknown): number => { if (!Number.isSafeInteger(value) || Number(value) < 1) throw invalid(); return Number(value); };
function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.entries(value).filter(([, v]) => v !== undefined).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => JSON.stringify(k) + ':' + canonical(v)).join(',') + '}';
  return JSON.stringify(value);
}
function equal(a: unknown, b: unknown) { return canonical(a) === canonical(b); }
/** Structural frozen provenance only; current policy constraints remain server-owned. */
export function publicationDeclaration(version: BusinessVersion, capabilityId: string) {
  const declarations = version.blueprint.capabilities.filter(item => item.id === capabilityId), declaration = declarations[0];
  const unavailable = () => new DataError('conflict', '需选择已冻结版本中具备明确授权要求或精确策略依赖的业务能力；旧授权引用不能自动转换。');
  if (version.status !== 'Frozen' || declarations.length !== 1) throw unavailable();
  if (declaration.authorization_requirement) {
    if (declaration.authorization) throw unavailable();
    return declaration;
  }
  const ref = declaration.authorization, path = 'capabilities/' + capabilityId + '/permission';
  const dependencies = version.dependencies.filter(item => item.path === path);
  if (!['4', '5'].includes(version.blueprint.schema_version) || !ref || !/^[1-9][0-9]*$/.test(ref.version)
    || dependencies.length !== 1 || dependencies[0].kind !== 'business_permission_policy'
    || dependencies[0].resource_id !== platformId(ref.resource_id) || dependencies[0].version !== ref.version) throw unavailable();
  return declaration;
}
export function publicationMapping(version: BusinessVersion, capabilityId: string, operation: PublicationOperation, nodeId = '', taskAction: RuntimeActionName | '' = ''): PublicationMapping {
  if (!['instances', 'instance', 'task', 'start', 'task_action', 'enterprise_query', 'enterprise_action'].includes(operation)) throw invalid();
  const declaration = publicationDeclaration(version, capabilityId), query = ['instances', 'instance', 'task', 'enterprise_query'].includes(operation);
  if (query !== (declaration.kind === 'Query')) throw invalid();
  const requirement = declaration.authorization_requirement, action = requirement ? requirement.workflow_operation : taskAction;
  if (taskAction && (operation !== 'task_action' || requirement && taskAction !== action)) throw invalid();
  if (!query && requirement && operation !== 'enterprise_action' && (operation === 'start' ? action !== 'start' : !action || action === 'start')) throw invalid();
  const task = operation === 'task' || operation === 'task_action';
  if (task && !version.blueprint.runtime_definition?.human_tasks.some(node => node.node_id === nodeId && (operation !== 'task_action' || node.actions.some(item => item.action === action)))) throw new DataError('validation', '请选择冻结版本中声明了该动作的人员任务节点。');
  if (operation === 'enterprise_query' && !version.blueprint.runtime_definition?.capability_queries?.some(item => item.declaration_id === capabilityId)) throw new DataError('conflict', '该查询声明尚未配置外部数据来源。');
  if (query && operation !== 'enterprise_query' && (declaration.input_fields.length || operation === 'instances' && declaration.output_fields.length)) throw new DataError('conflict', '当前查询映射不支持该声明的字段；请通过业务修订确认兼容契约。');
  if (operation === 'enterprise_action' && !version.blueprint.runtime_definition?.capability_actions?.some(item => item.declaration_id === capabilityId)) throw new DataError('conflict', '该操作声明尚未配置外部写入。');
  if (!query && operation !== 'enterprise_action' && declaration.output_fields.length) throw new DataError('conflict', '当前操作映射不支持业务输出字段；请通过业务修订确认兼容契约。');
  return { business_id: platformId(version.business_id), business_version_id: platformId(version.id), capability_id: platformId(capabilityId), operation, node_id: task ? nodeId : null, task_action: operation === 'task_action' ? action as RuntimeActionName : null };
}
function decodeCandidate(value: unknown, version: BusinessVersion, mapping?: PublicationMapping): BusinessTestCandidate {
  const row = object(value), received = object(row.mapping);
  const expected = publicationMapping(version, platformId(received.capability_id), received.operation as PublicationOperation, typeof received.node_id === 'string' ? received.node_id : '', received.task_action as RuntimeActionName ?? '');
  const declaration = publicationDeclaration(version, expected.capability_id), actual = object(row.declaration);
  const normalize = (value: Record<string, unknown>) => value.authorization_requirement ? { ...value, authorization_requirement: { ...object(value.authorization_requirement), workflow_operation: object(value.authorization_requirement).workflow_operation ?? null } } : value;
  if (!['instances', 'instance', 'task', 'start', 'task_action', 'enterprise_query', 'enterprise_action'].includes(String(received.operation)) || !equal(received, expected) || mapping && !equal(mapping, expected) || !equal(normalize(actual), normalize(declaration as unknown as Record<string, unknown>)) || row.business_hash !== version.integrity_hash) throw invalid();
  return { id: platformId(row.id), mapping: expected, declaration, business_hash: hash(row.business_hash), digest: hash(row.digest), created_by: platformId(row.created_by), created_at: text(row.created_at) };
}
/** A re-entry form for an existing request, never a projection of current task facts or authority. */
export function businessActionRecoveryFields(version: BusinessVersion, candidate: BusinessTestCandidate): RuntimeField[] {
  decodeCandidate(candidate, version, candidate.mapping);
  if (candidate.declaration.kind !== 'Action') throw invalid();
  const blueprint = version.blueprint;
  const task = candidate.mapping.operation === 'task_action'
    ? blueprint.runtime_definition?.human_tasks.find(item => item.node_id === candidate.mapping.node_id)
    : undefined;
  const fields: RuntimeField[] = [];
  for (const id of candidate.declaration.input_fields) {
    const definitions = blueprint.fields.filter(field => field.id === id), definitionsUi = blueprint.ui_fields.filter(ui => ui.field_id === id);
    if (definitions.length !== 1 || definitionsUi.length !== 1) throw new DataError('conflict', '冻结版本缺少唯一字段定义，无法安全恢复原操作输入。');
    const field = definitions[0], ui = definitionsUi[0];
    if (!ui.visible || !ui.editable || field.source.kind !== 'PlatformOwned'
      || task && (!task.editable_field_ids.includes(id) || !!ui.node_ids?.length && !ui.node_ids.includes(task.node_id))) continue;
    fields.push(decodeRuntimeField({ id, label: ui.label, section: ui.section, field_type: field.field_type, required: field.required, readonly: false, validation: field.validation, value: null }));
  }
  return fields.sort((a, b) => {
    const left = blueprint.ui_fields.find(ui => ui.field_id === a.id)!, right = blueprint.ui_fields.find(ui => ui.field_id === b.id)!;
    return left.order - right.order || a.id.localeCompare(b.id);
  });
}
function decodeTest(value: unknown, candidate: BusinessTestCandidate, ownerId: string): BusinessTestEvidence {
  const row = object(value);
  if (row.candidate_id !== candidate.id || row.digest !== candidate.digest || row.actor_id !== ownerId || row.state !== 'passed' && row.state !== 'failed') throw invalid();
  return { id: platformId(row.id), candidate_id: candidate.id, digest: candidate.digest, state: row.state, execution_ref: platformId(row.execution_ref), actor_id: ownerId, trace_id: platformId(row.trace_id), created_at: text(row.created_at) };
}
function decodePublication(value: unknown, candidate: BusinessTestCandidate): BusinessTestPublication {
  const row = object(value);
  if (row.candidate_id !== candidate.id || typeof row.enabled !== 'boolean') throw invalid();
  return { id: platformId(row.id), candidate_id: candidate.id, test_id: platformId(row.test_id), enabled: row.enabled, revision: revision(row.revision), published_by: platformId(row.published_by), published_at: text(row.published_at) };
}
function normalizeInput(value: BusinessActionInput): BusinessActionInput {
  if (value.confirmed !== true || !value.idempotency_key.trim() || value.idempotency_key.trim().length > 160 || [...value.idempotency_key].some(char => char.charCodeAt(0) < 32)) throw invalid();
  const fields: Record<string, RuntimeValue> = {};
  for (const [key, entry] of Object.entries(value.fields)) {
    if (entry !== null && !['string', 'number', 'boolean'].includes(typeof entry) || typeof entry === 'number' && !Number.isFinite(entry)) throw invalid();
    fields[platformId(key.trim())] = typeof entry === 'string' ? entry.trim() : entry;
  }
  if (value.kind === 'start') return { kind: 'start', deployment_id: platformId(value.deployment_id), idempotency_key: value.idempotency_key.trim(), confirmed: true, fields };
  return { kind: 'task_action', task_id: platformId(value.task_id), action: value.action, expected_revision: revision(value.expected_revision), idempotency_key: value.idempotency_key.trim(), confirmed: true, fields, comment: value.comment.trim(), target_user_id: value.target_user_id ? platformId(value.target_user_id) : null };
}

/** Closed existing TEST contracts only; no implicit grants, publication or runtime activation. */
export class BusinessTestPublicationClient {
  constructor(private readonly transport: PublicationTransport) {}
  async prepare(version: BusinessVersion, mapping: PublicationMapping) {
    if (!equal(publicationMapping(version, mapping.capability_id, mapping.operation, mapping.node_id ?? '', mapping.task_action ?? ''), mapping)) throw invalid();
    return decodeCandidate(await this.transport.request(base + '/candidates', 'POST', mapping), version, mapping);
  }
  async candidate(id: string, version: BusinessVersion) {
    const result = decodeCandidate(await this.transport.request(base + '/candidates/' + platformId(id)), version);
    if (result.id !== id) throw invalid(); return result;
  }
  async list(version: BusinessVersion, offset = 0): Promise<BusinessPublicationItem[]> {
    if (!Number.isSafeInteger(offset) || offset < 0) throw invalid();
    const rows = await this.transport.request(base + '?business_id=' + platformId(version.business_id) + '&business_version_id=' + platformId(version.id) + '&limit=100&offset=' + offset);
    if (!Array.isArray(rows) || rows.length > 100) throw invalid();
    return rows.map(value => {
      const row = object(value), candidate = decodeCandidate(row.candidate, version), publication = decodePublication(row.publication, candidate);
      if (typeof row.selectable !== 'boolean' || row.business_revision !== version.revision || row.selectable && !publication.enabled) throw invalid();
      return { candidate, publication, selectable: row.selectable };
    });
  }
  async query(candidate: BusinessTestCandidate, ownerId: string, targetId = '') {
    if (!['instances', 'instance', 'task'].includes(candidate.mapping.operation)) throw invalid();
    if (candidate.mapping.operation === 'instances' && targetId || candidate.mapping.operation !== 'instances' && !targetId) throw new DataError('validation', '此查询需要匹配的实例或任务目标；集合查询不得指定目标。');
    return decodeTest(await this.transport.request(base + '/candidates/' + candidate.id + '/tests', 'POST', targetId ? { target_id: platformId(targetId) } : {}), candidate, platformId(ownerId));
  }
  /** Submits the queued test request, then polls it (bounded, with backoff) until it settles. */
  enterpriseQuery(candidate: BusinessTestCandidate, ownerId: string, fields: Record<string, string | number | boolean | null>, wait?: (ms: number) => Promise<void>) {
    return this.queuedTest('enterprise_query', candidate, ownerId, fields, wait);
  }
  /** The test writes once to the external TEST system; same queue-and-poll flow as the query test. */
  enterpriseAction(candidate: BusinessTestCandidate, ownerId: string, fields: Record<string, string | number | boolean | null>, wait?: (ms: number) => Promise<void>) {
    return this.queuedTest('enterprise_action', candidate, ownerId, fields, wait);
  }
  private async queuedTest(operation: 'enterprise_query' | 'enterprise_action', candidate: BusinessTestCandidate, ownerId: string, fields: Record<string, string | number | boolean | null>, wait: (ms: number) => Promise<void> = ms => new Promise(resolve => setTimeout(resolve, ms))): Promise<{ state: 'passed'; test_id: string }> {
    if (candidate.mapping.operation !== operation || Object.keys(fields).some(id => !candidate.declaration.input_fields.includes(id))) throw invalid();
    platformId(ownerId);
    const requestId = randomId(), path = base + '/candidates/' + candidate.id;
    const receipt = (value: unknown) => {
      const row = object(value);
      if (row.request_id !== requestId || row.candidate_id !== candidate.id) throw invalid();
      return { state: String(row.state), test_id: typeof row.test_id === 'string' ? platformId(row.test_id) : null };
    };
    let current = receipt(await this.transport.request(path + '/tests', 'POST', Object.keys(fields).length ? { request_id: requestId, fields } : { request_id: requestId }));
    for (let attempt = 0; attempt < 60 && !['passed', 'failed', 'rejected', 'result_unknown'].includes(current.state); attempt++) {
      await wait(Math.min(500 * 1.3 ** attempt, 3000));
      current = receipt(await this.transport.request(path + '/test-requests/' + requestId));
    }
    if (current.state === 'passed' && current.test_id) return { state: 'passed', test_id: current.test_id };
    const write = operation === 'enterprise_action';
    const messages: Record<string, string> = write
      ? { failed: '外部写入失败，测试未通过。', rejected: '外部写入被拒绝（服务身份授权或出口策略），测试未通过。', result_unknown: '外部写入结果未能核实，未记录测试通过；请先在外部测试系统核实，避免重复写入。' }
      : { failed: '外部查询调用失败，测试未通过。', rejected: '外部查询被拒绝（服务身份授权或出口策略），测试未通过。', result_unknown: '外部查询结果未知，未记录测试通过；请核实后重试。' };
    throw new DataError('conflict', messages[current.state] ?? (write ? '外部写入测试尚未完成，请稍后查看结果，勿重复提交。' : '外部查询测试尚未完成，请稍后重新测试。'));
  }
  action(candidate: BusinessTestCandidate, ownerId: string, body: BusinessActionInput) {
    const input = normalizeInput(body);
    if (candidate.mapping.operation !== input.kind || input.kind === 'task_action' && candidate.mapping.task_action !== input.action || Object.keys(input.fields).some(id => !candidate.declaration.input_fields.includes(id))) throw invalid();
    return new BusinessActionSubmission(this, candidate, platformId(ownerId), input);
  }
  async submitAction(candidate: BusinessTestCandidate, ownerId: string, input: BusinessActionInput): Promise<BusinessActionIntent> {
    const row = object(await this.transport.request(base + '/candidates/' + candidate.id + '/action-tests', 'POST', input));
    if (row.candidate_id !== candidate.id || row.digest !== candidate.digest || row.actor_id !== ownerId || row.mode !== 'candidate_test' || !equal(row.input, input)) throw invalid();
    return { id: platformId(row.id), candidate_id: candidate.id, digest: candidate.digest, actor_id: ownerId, command_id: platformId(row.command_id), mode: 'candidate_test', input: structuredClone(input), request_hash: hash(row.request_hash), trace_id: platformId(row.trace_id), created_at: text(row.created_at) };
  }
  async receipt(intent: BusinessActionHandle, candidate: BusinessTestCandidate): Promise<BusinessActionReceipt> {
    const row = object(await this.transport.request(base + '/action-tests/' + platformId(intent.id)));
    if (row.id !== intent.command_id || row.actor_id !== intent.actor_id || row.business_id !== candidate.mapping.business_id || row.version_id !== candidate.mapping.business_version_id || row.trace_id !== intent.trace_id || row.kind !== (intent.input.kind === 'start' ? 'start' : 'task') || intent.input.kind === 'task_action' && row.target_id !== intent.input.task_id || !['pending', 'dispatching', 'succeeded', 'failed', 'outcome_unknown'].includes(String(row.state)) || row.error_code !== null && typeof row.error_code !== 'string') throw invalid();
    return { id: intent.command_id, state: row.state as BusinessActionReceipt['state'], revision: revision(row.revision), target_id: platformId(row.target_id), error_code: row.error_code as string | null };
  }
  async evidence(intent: BusinessActionHandle, candidate: BusinessTestCandidate) {
    return decodeTest(await this.transport.request(base + '/action-tests/' + platformId(intent.id) + '/evidence', 'POST', {}), candidate, intent.actor_id);
  }
  async publish(candidate: BusinessTestCandidate, confirmed: boolean) {
    if (!confirmed) throw new DataError('validation', '请明确确认发布。');
    return decodePublication(await this.transport.request(base + '/candidates/' + candidate.id + '/publish', 'POST', { confirmed: true }), candidate);
  }
  async read(publication: Pick<BusinessTestPublication, 'id' | 'test_id' | 'revision'>, candidate: BusinessTestCandidate) {
    const result = decodePublication(await this.transport.request(base + '/' + platformId(publication.id)), candidate);
    if (result.id !== publication.id || result.test_id !== publication.test_id || result.revision < publication.revision) throw invalid();
    return result;
  }
  async disable(publication: BusinessTestPublication, candidate: BusinessTestCandidate, confirmed: boolean) {
    if (!confirmed) throw new DataError('validation', '请明确确认停用此发布。');
    const result = decodePublication(await this.transport.request(base + '/' + platformId(publication.id) + '/disable', 'POST', { confirmed: true }), candidate);
    if (result.id !== publication.id || result.test_id !== publication.test_id || result.enabled || result.revision < publication.revision) throw invalid();
    return result;
  }
}

/** Immutable input/key survives a lost response; a retry never constructs a second action. */
export class BusinessActionSubmission {
  private pending?: Promise<BusinessActionIntent>;
  private accepted?: BusinessActionIntent;
  private readonly input: BusinessActionInput;
  constructor(private readonly client: BusinessTestPublicationClient, private readonly candidate: BusinessTestCandidate, private readonly ownerId: string, input: BusinessActionInput) { this.input = structuredClone(input); }
  submit(): Promise<BusinessActionIntent> {
    if (this.accepted) return Promise.resolve(this.accepted);
    if (this.pending) return this.pending;
    this.pending = this.client.submitAction(this.candidate, this.ownerId, this.input).then(value => { this.accepted = value; return value; }).finally(() => { this.pending = undefined; });
    return this.pending;
  }
}
export const RUNTIME_REASON_TEXT: Record<string, string> = {
  required_business_field: '必填字段未填写',
  file_field_requires_instance: '附件字段需要在流程待办中上传，发起时不能填写',
  attachment_not_on_instance: '所选附件不属于此流程或已移除',
  attachment_referenced_by_field: '该附件已被字段引用，不能移除',
  instance_already_ended: '该测试流程已经结束',
  instance_not_terminable: '该测试流程当前不能终止',
  instance_not_test_environment: '只能终止测试流程',
  instance_command_pending: '该流程还有未完成的操作，请稍后重试',
  instance_revision_conflict: '流程状态已变化，请刷新后重试',
  invalid_field_type: '字段值类型不正确',
  field_too_long: '字段内容过长',
  field_too_short: '字段内容过短',
  invalid_choice: '所选项不在可选范围内',
  reference_value_unknown: '取值不在引用的资料库数据表中，请从列表中选择',
  reference_check_unavailable: '暂时无法核对资料库引用，请稍后重试',
  action_target_mismatch: '该动作需要指定目标对象，或不能携带目标对象，未执行。',
  invalid_action_request: '操作请求不符合动作契约，未执行。',
  reason_required: '该动作需要填写原因。',
  invalid_comment_encoding: '原因内容含有非法字符。',
  target_human_not_eligible: '目标对象当前不符合该动作的接收条件。',
  task_action_not_available: '当前状态下不能执行该动作。',
  nested_delegation_prohibited: '已委派的任务不能再次委派。',
  participant_placement_required: '该动作需要声明加签位置。',
  task_not_releasable: '当前任务不能释放。',
};
export function businessPublicationError(reason: unknown): string {
  if (reason instanceof HttpResponseError && reason.reasonCode && RUNTIME_REASON_TEXT[reason.reasonCode]) return RUNTIME_REASON_TEXT[reason.reasonCode];
  if (reason instanceof HttpResponseError) {
    if (reason.status === 401 || reason.status === 403) return '当前身份未获此项独立测试权限或业务执行权限；未确认任何成功状态。';
    if (reason.status === 409) return '前置条件不满足或修订已变化。请核对精确版本、目标修订、当前依赖和保留证据；输入已保留。';
    if (reason.status === 503) return '测试服务尚未装配，当前无法执行；请等待隔离运行环境就绪。';
    if (reason.status === 404) return '目标记录不存在或已不可读取，请核对所属业务与版本。';
    if (reason.status === 422) return '提交字段不符合既有契约；请核对输入，未确认成功。';
  }
  return reason instanceof DataError && reason.code !== 'network' ? reason.message : '未取得可信回执，结果待核实。操作必须使用同一请求标识恢复，不得重新发起未知写入。';
}

/** Recovery contains opaque IDs and a one-way request fingerprint, never business fields/comments. */
export class BusinessActionRecoveryStore {
  constructor(private readonly storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>) {}
  private scope(candidateId: string, ownerId: string) { return 'business-test-action:' + platformId(ownerId) + ':' + platformId(candidateId); }
  read(candidateId: string, ownerId: string): BusinessActionRecovery | undefined {
    const raw = this.storage.getItem(this.scope(candidateId, ownerId));
    if (!raw) return undefined;
    try {
      const row = object(JSON.parse(raw));
      const request = object(row.request);
      if (typeof row.uncertain !== 'boolean' || !['start', 'task_action'].includes(String(request.kind))) throw invalid();
      const normalized = normalizeInput({ ...request, fields: {}, ...(request.kind === 'task_action' ? { comment: '' } : {}) } as BusinessActionInput);
      const { fields: _fields, ...metadata } = normalized;
      const { comment: _comment, ...safeMetadata } = metadata as typeof metadata & { comment?: string };
      void _fields; void _comment;
      const result: BusinessActionRecovery = { key: text(row.key), fingerprint: hash(row.fingerprint), request: safeMetadata, uncertain: row.uncertain };
      if (result.key !== normalized.idempotency_key) throw invalid();
      if (row.intent) {
        const intent = object(row.intent), input = object(intent.input);
        if (intent.candidate_id !== candidateId || intent.actor_id !== ownerId || intent.mode !== 'candidate_test' || input.idempotency_key !== result.key || input.kind !== 'start' && input.kind !== 'task_action') throw invalid();
        result.intent = { id: platformId(intent.id), candidate_id: candidateId, digest: hash(intent.digest), actor_id: ownerId, command_id: platformId(intent.command_id), mode: 'candidate_test', request_hash: hash(intent.request_hash), trace_id: platformId(intent.trace_id), created_at: text(intent.created_at), input: { kind: input.kind, idempotency_key: result.key, ...(input.kind === 'task_action' ? { task_id: platformId(input.task_id) } : {}) } };
      }
      return result;
    } catch { throw new DataError('conflict', '存在无法读取的操作恢复记录，请先核对服务端命令，禁止重新发起。'); }
  }
  async retain(candidateId: string, ownerId: string, input: BusinessActionInput): Promise<BusinessActionRecovery> {
    const bytes = new TextEncoder().encode(canonical(normalizeInput(input)));
    const digest = await subtleDigest('SHA-256', bytes);
    const fingerprint = [...new Uint8Array(digest)].map(value => value.toString(16).padStart(2, '0')).join('');
    const key = normalizeInput(input).idempotency_key;
    const previous = this.read(candidateId, ownerId);
    if (previous && (previous.key !== key || previous.fingerprint !== fingerprint)) throw new DataError('conflict', '恢复输入与原操作不一致；保留原请求标识，不发送新动作。请重新输入原目标、字段、修订和处理意见。');
    const { fields: _fields, ...metadata } = normalizeInput(input);
    const { comment: _comment, ...safeMetadata } = metadata as typeof metadata & { comment?: string };
    void _fields; void _comment;
    const record: BusinessActionRecovery = previous ?? { key, fingerprint, request: safeMetadata, uncertain: true };
    this.storage.setItem(this.scope(candidateId, ownerId), JSON.stringify(record));
    return record;
  }
  rejectUnsent(candidateId: string, ownerId: string, key: string) {
    const previous = this.read(candidateId, ownerId);
    if (previous?.key === key && !previous.intent) this.storage.removeItem(this.scope(candidateId, ownerId));
  }
  accepted(candidateId: string, ownerId: string, intent: BusinessActionIntent): BusinessActionRecovery {
    const previous = this.read(candidateId, ownerId);
    if (!previous || previous.key !== intent.input.idempotency_key) throw invalid();
    const { input, ...metadata } = intent;
    const record = { ...previous, intent: { ...metadata, input: { kind: input.kind, idempotency_key: input.idempotency_key, ...(input.kind === 'task_action' ? { task_id: input.task_id } : {}) } } };
    this.storage.setItem(this.scope(candidateId, ownerId), JSON.stringify(record));
    return record;
  }
}
