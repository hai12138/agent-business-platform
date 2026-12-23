import { DataError } from './contracts';
import { userCommandDisplay } from './user-display';
import { platformId } from './access';
import { returnInfo } from './workflow-runtime';
import type { ReturnInfo } from './workflow-runtime-contract';
import { decodeRuntimeField, decodeRuntimeProjection } from './workflow-runtime';
import type { RuntimeAction, RuntimeField, RuntimeValue } from './workflow-runtime-contract';
import { decodeConversationInteraction, type ConversationInteractionChoice } from './conversation-interaction';
import { readRetainedMessages, readRetainedOperations } from './conversation-recovery';

export interface RuntimeConversation {
  id: string;
  ownerId: string;
  agentId: string;
  mode: 'runtime';
  channel: 'web' | 'h5';
  title: string;
  revision: number;
  createdAt?: string;
}
export interface RuntimeActionReceipt {
  invocationId: string;
  state: 'pending' | 'dispatching' | 'succeeded' | 'failed' | 'outcome_unknown';
}
export type SessionItem =
  | { kind: 'text'; text: string }
  | { kind: 'tool'; toolName: string; capabilityName: string; toolKind: 'Query' | 'Action'; status: 'ok' | 'error' | 'denied' | 'pending'; result: unknown; errorCode?: string; offerId?: string; offerState?: 'pending_confirmation' | 'confirmed' };
export interface SessionTurnView { isSession: boolean; runStatus: 'running' | 'completed' | 'cancelled' | 'failed'; errorCode?: string; items: SessionItem[] }
export interface OfferContext { returned?: ReturnInfo; applicantName: string | null; fields: { id: string; label: string; value: string | number | boolean | null; fileName: string | null; isFile: boolean }[] }
export interface SessionOffer { id: string; integrityHash: string; conversationRevision: number; fields: Record<string, unknown>; comment: string }

export interface RuntimeTurn { id: string; conversationId: string; revision: number }
export interface RuntimeTurnStatus extends RuntimeTurn {
  turnRevision: number; status: 'accepted' | 'routing' | 'completed' | 'failed' | 'cancelled';
}
export interface PreparedQueryInvocation { id: string; executionId: string }
export interface RuntimeAgentEntry {
  configurationId: string; configurationRevision: number; agentId: string; name: string;
  description: string; versionId: string; hash: string;
  capabilities: { publicationId: string; name: string; kind: 'Query' | 'Action' }[];
}
export interface OrdinaryInteraction {
  kind: 'start' | 'task';
  publicationId: string;
  fields: RuntimeField[];
  deploymentId?: string;
  taskId?: string;
  instanceId?: string;
  expectedTaskRevision?: number;
  action?: RuntimeAction;
}
export interface ActionPreparation {
  publication_id: string;
  target: { kind: 'start'; deployment_id: string } | { kind: 'task_action'; task_id: string };
  fields: Record<string, RuntimeValue>;
  expected_conversation_revision: number;
  idempotency_key: string;
  expected_task_revision?: number;
  target_user_id?: string | null;
  comment?: string;
}
export interface PreparedActionOffer {
  id: string; integrityHash: string; conversationRevision: number; taskId?: string;
  conversationId: string; turnId: string; request: ActionPreparation;
}
interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const object = (value: unknown) => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new DataError('validation', '会话回执无效');
  return value as Record<string, unknown>;
};

/** Ordinary runtime conversations only. Candidate TEST entry is a different API and is not used here. */
export class ConversationRuntimeClient {
  constructor(private readonly transport: Transport) {}
  messages(conversationId: string, ownerId: string) { return readRetainedMessages(this.transport, conversationId, ownerId); }
  operations(conversationId: string, turnId: string, ownerId: string) { return readRetainedOperations(this.transport, conversationId, turnId, ownerId); }
  async subject(): Promise<string> {
    const row = object(await this.transport.request('/access/session'));
    if (row.subject_type !== 'human') throw new DataError('permission', '普通入口仅接受当前已认证人员');
    if (!Number.isSafeInteger(row.policy_version) || Number(row.policy_version) < 0) throw new DataError('validation', '当前主体事实无效');
    return platformId(row.subject_id);
  }
  async entries(channel: 'web' | 'h5', limit = 100, offset = 0): Promise<RuntimeAgentEntry[]> {
    if (!['web', 'h5'].includes(channel) || !Number.isSafeInteger(limit) || limit < 1 || limit > 100 || !Number.isSafeInteger(offset) || offset < 0) throw new DataError('validation', '入口分页或渠道无效');
    const rows = await this.transport.request('/agent-runtime-entries?channel=' + channel + '&limit=' + limit + '&offset=' + offset);
    if (!Array.isArray(rows) || rows.length > limit) throw new DataError('validation', '入口目录无效');
    return rows.map(value => {
      const row = object(value);
      if (!Number.isSafeInteger(row.configuration_revision) || Number(row.configuration_revision) < 1 || typeof row.name !== 'string' || !row.name.trim() || row.name.length > 160 || typeof row.description !== 'string' || row.description.length > 4000 || typeof row.agent_hash !== 'string' || !/^[a-f0-9]{64}$/.test(row.agent_hash) || !Array.isArray(row.capabilities) || row.capabilities.length > 100) throw new DataError('validation', '入口目录无效');
      return { configurationId: platformId(row.configuration_id), configurationRevision: Number(row.configuration_revision), agentId: platformId(row.agent_id), name: row.name, description: row.description, versionId: platformId(row.agent_version_id), hash: row.agent_hash,
        capabilities: row.capabilities.map((value): RuntimeAgentEntry['capabilities'][number] => {
          const cap = object(value);
          if (typeof cap.name !== 'string' || !cap.name.trim() || cap.name.length > 160 || cap.kind !== 'Query' && cap.kind !== 'Action') throw new DataError('validation', '入口能力标签无效');
          return { publicationId: platformId(cap.publication_id), name: cap.name, kind: cap.kind };
        }) };
    });
  }
  /** Every runtime conversation of the caller, paging the capped, oldest-first directory. */
  async listAll(maxPages = 30): Promise<RuntimeConversation[]> {
    const out: RuntimeConversation[] = [];
    for (let page = 0; page < maxPages; page++) {
      const rows = await this.transport.request('/conversations?limit=100&offset=' + page * 100);
      if (!Array.isArray(rows)) throw new DataError('validation', '会话目录无效');
      out.push(...webRuntimeRows(rows));
      if (rows.length < 100) break;
    }
    return out;
  }
  /** One page of this user's runtime conversations of one agent, newest first (filtered and ordered by the server). */
  async listPage(agentId: string, limit = 50, offset = 0): Promise<RuntimeConversation[]> {
    const rows = await this.transport.request('/conversations?mode=runtime&order=newest&channel=web&channel=h5&agent_id=' + platformId(agentId) + '&limit=' + limit + '&offset=' + offset);
    if (!Array.isArray(rows)) throw new DataError('validation', '会话目录无效');
    return webRuntimeRows(rows);
  }
  async list(): Promise<RuntimeConversation[]> {
    const rows = await this.transport.request('/conversations');
    if (!Array.isArray(rows)) throw new DataError('validation', '会话目录无效');
    return webRuntimeRows(rows);
  }
  async open(request: { configurationId: string; channel: 'web' | 'h5'; title: string; idempotencyKey: string }) {
    const created = decodeConversation(await this.transport.request('/conversations', 'POST', {
      configuration_id: platformId(request.configurationId),
      channel: request.channel,
      title: request.title.trim(),
      idempotency_key: request.idempotencyKey.trim(),
    }));
    if (created.mode !== 'runtime') throw new DataError('validation', '普通入口只打开运行会话');
    return created;
  }
  async openReleased(request: { agentId: string; configurationId: string; channel: 'web' | 'h5'; title: string; idempotencyKey: string }) {
    return decodeConversation(await this.transport.request('/release-center/conversations', 'POST', {
      agent_id: platformId(request.agentId),
      fallback_configuration_id: platformId(request.configurationId),
      channel: request.channel, title: request.title.trim(), idempotency_key: request.idempotencyKey,
    }));
  }
  async recoverOpening(key: string) {
    if (!/^open-[a-f0-9-]{36}$/.test(key)) throw new DataError('validation', '原会话请求标识无效');
    return decodeConversation(await this.transport.request('/release-center/conversation-receipts/' + encodeURIComponent(key)));
  }
  async openTest(request: { configurationId: string; channel: 'web' | 'h5'; title: string; idempotencyKey: string }) {
    return decodeTestConversation(await this.transport.request('/agent-test-conversations', 'POST', {
      configuration_id: platformId(request.configurationId), channel: request.channel,
      title: request.title.trim(), idempotency_key: request.idempotencyKey.trim(),
    }));
  }
  async getTest(conversationId: string) {
    const result = decodeTestConversation(await this.transport.request('/conversations/' + platformId(conversationId)));
    if (result.id !== conversationId) throw new DataError('validation', '会话响应来源不匹配');
    return result;
  }
  async get(conversationId: string) {
    const result = decodeConversation(await this.transport.request('/conversations/' + platformId(conversationId)));
    if (result.id !== conversationId) throw new DataError('validation', '会话响应来源不匹配');
    return result;
  }
  async interactionView(conversationId: string, turnId: string) {
    return decodeConversationInteraction(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/interaction'), conversationId, turnId);
  }
  async turnStatus(conversationId: string, turnId: string): Promise<RuntimeTurnStatus> {
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId)));
    if (row.id !== turnId || row.conversation_id !== conversationId || !Number.isSafeInteger(row.revision) || Number(row.revision) < 1 || !Number.isSafeInteger(row.conversation_revision) || Number(row.conversation_revision) < 1 || !['accepted', 'routing', 'completed', 'failed', 'cancelled'].includes(String(row.status))) throw new DataError('validation', '当前会话轮次状态来源无效');
    return { id: turnId, conversationId, revision: Number(row.conversation_revision), turnRevision: Number(row.revision), status: row.status as RuntimeTurnStatus['status'] };
  }
  async sessionView(conversationId: string, turnId: string): Promise<SessionTurnView> {
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/session'));
    if (row.is_session !== true) return { isSession: false, runStatus: 'running', items: [] };
    const items = Array.isArray(row.items) ? row.items.map(decodeSessionItem) : [];
    return { isSession: true, runStatus: row.run_status as SessionTurnView['runStatus'], errorCode: typeof row.error_code === 'string' ? row.error_code : undefined, items };
  }
  async sessionOffer(offerId: string): Promise<SessionOffer> {
    const row = object(await this.transport.request('/conversation-action-offers/' + platformId(offerId)));
    const request = object(row.request);
    if (row.id !== offerId || typeof row.integrity_hash !== 'string' || !Number.isSafeInteger(row.conversation_revision)) throw new DataError('validation', '操作提议无效');
    return { id: offerId, integrityHash: row.integrity_hash, conversationRevision: Number(row.conversation_revision), fields: object(request.fields), comment: typeof request.comment === 'string' ? request.comment : '' };
  }
  async sessionOfferDisplay(offerId: string): Promise<Record<string, { label: string | null; fileName: string | null }>> {
    const row = object(await this.transport.request('/conversation-action-offers/' + platformId(offerId) + '/display'));
    const result: Record<string, { label: string | null; fileName: string | null }> = {};
    for (const [key, value] of Object.entries(row)) {
      const item = object(value);
      result[key] = { label: typeof item.label === 'string' ? item.label : null, fileName: typeof item.file_name === 'string' ? item.file_name : null };
    }
    return result;
  }
  /** The application behind a task offer: applicant and filled fields the offer does not submit. */
  async sessionOfferContext(offerId: string): Promise<OfferContext> {
    const row = object(await this.transport.request('/conversation-action-offers/' + platformId(offerId) + '/context'));
    const invalid = () => new DataError('validation', '申请内容无效');
    if (!Array.isArray(row.fields) || (row.applicant_name !== null && typeof row.applicant_name !== 'string')) throw invalid();
    return {
      ...returnInfo(row.returned), applicantName: row.applicant_name, fields: row.fields.map(entry => {
        const item = object(entry), value = item.value;
        if (typeof item.label !== 'string' || (value !== null && !['string', 'number', 'boolean'].includes(typeof value)) || (item.file_name !== undefined && item.file_name !== null && typeof item.file_name !== 'string')) throw invalid();
        return { id: platformId(item.id), label: item.label, value: value as string | number | boolean | null, fileName: item.file_name ?? null, isFile: item.is_file === true };
      }),
    };
  }
  /** Soft delete: the conversation leaves the owner's list; its records stay. */
  async archive(conversationId: string, expectedRevision: number) {
    await this.transport.request('/conversations/' + platformId(conversationId) + '/archive', 'POST', { expected_revision: expectedRevision });
  }
  async cancelTurn(conversationId: string, turnId: string, turnRevision: number) {
    await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/cancel', 'POST', { expected_revision: turnRevision });
  }
  actionSelection(choice: ConversationInteractionChoice, projectionIndex: number): OrdinaryInteraction {
    const projection = choice.projections[projectionIndex];
    if (choice.kind !== 'Action' || !Number.isSafeInteger(projectionIndex) || !projection) throw new DataError('validation', '请选择当前操作与明确目标');
    const publicationId = platformId(choice.publicationId);
    if (projection.kind === 'start' && projection.value.deployment.ready) return {
      kind: 'start', publicationId, deploymentId: projection.value.deployment.id, fields: structuredClone(projection.value.fields),
    };
    if (projection.kind === 'task' && !projection.value.task.pending_command_id && projection.value.actions.length === 1 && projection.value.actions[0].enabled) return {
      kind: 'task', publicationId, taskId: projection.value.task.id, instanceId: projection.value.summary.id,
      expectedTaskRevision: projection.value.task.revision, fields: structuredClone(projection.value.fields), action: structuredClone(projection.value.actions[0]),
    };
    throw new DataError('permission', '当前目标没有唯一的可办理动作，请重新读取');
  }
  async prepareQuery(conversationId: string, turnId: string, choice: ConversationInteractionChoice, projectionIndex: number, key: string): Promise<PreparedQueryInvocation> {
    const projection = choice.projections[projectionIndex];
    if (choice.kind !== 'Query' || !Number.isSafeInteger(projectionIndex) || !projection || projection.kind === 'start' || !/^[A-Za-z0-9.:-]{1,160}$/.test(key)) throw new DataError('validation', '请选择当前查询与明确目标');
    const body = { publication_id: platformId(choice.publicationId), idempotency_key: key,
      ...(projection.kind === 'instance' ? { target_id: projection.value.summary.id } : projection.kind === 'task' ? { target_id: projection.value.task.id } : {}) };
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/query-invocations', 'POST', body));
    if (row.conversation_id !== conversationId || row.turn_id !== turnId || row.mode !== 'query' || canonical(row.request) !== canonical(body)) throw new DataError('validation', '查询回执来源不匹配');
    return { id: platformId(row.id), executionId: platformId(row.execution_id) };
  }
  async queryReceipt(invocation: PreparedQueryInvocation) {
    const row = object(await this.transport.request('/agent-invocations/' + platformId(invocation.id) + '/receipt'));
    const result = object(row.result);
    if (row.contract !== 'platform-agent-invocation/1' || row.invocation_ref !== invocation.id || row.execution_id !== invocation.executionId || row.mode !== 'query' || result.kind !== 'query') throw new DataError('validation', '查询结果来源不匹配');
    const projection = decodeRuntimeProjection(result.data);
    if (projection.kind === 'start') throw new DataError('validation', '查询不接受启动投影');
    return projection;
  }
  /** Query execution is asynchronous (Outbox, Gateway, callback); only the receipt read repeats, never the Query. */
  async awaitQueryReceipt(invocation: PreparedQueryInvocation, current: () => boolean = () => true, wait: (ms: number) => Promise<void> = ms => new Promise(resolve => setTimeout(resolve, ms))) {
    for (let attempt = 1; ; attempt++) {
      try { return await this.queryReceipt(invocation); }
      catch (reason) {
        if (!(reason instanceof DataError && reason.code === 'conflict')) throw reason;
        if (attempt >= 30) throw new DataError('conflict', '查询结果仍待核实，请重新选择以读取同一回执；不会重新提交查询');
      }
      await wait(1000);
      if (!current()) throw new DataError('conflict', '查询结果读取已取消');
    }
  }
  async send(conversationId: string, request: { expectedRevision: number; idempotencyKey: string; text: string }): Promise<RuntimeTurn> {
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/messages', 'POST', { expected_conversation_revision: request.expectedRevision, idempotency_key: request.idempotencyKey, text: request.text }));
    const revision = row.conversation_revision;
    if (!Number.isSafeInteger(revision) || Number(revision) < 1 || row.conversation_id !== conversationId) throw new DataError('validation', '会话回执无效');
    return { id: platformId(String(row.id)), conversationId: platformId(String(row.conversation_id)), revision: Number(revision) };
  }
  async interaction(conversationId: string, turnId: string): Promise<OrdinaryInteraction> {
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/interaction'));
    const choices = row.choices;
    if (!Array.isArray(choices) || choices.length !== 1) throw new DataError('conflict', '需要唯一的当前动作，不能代为挑选');
    const capability = object(object(object(choices[0]).capability).reference);
    const projections = object(choices[0]).projections;
    if (!Array.isArray(projections) || projections.length !== 1) throw new DataError('conflict', '需要唯一的当前办理投影');
    const projection = object(projections[0]);
    const fields = readFields(projection.fields);
    const publicationId = platformId(String(capability.publication_id));
    if (projection.deployment) {
      const deployment = object(projection.deployment);
      return { kind: 'start', publicationId, deploymentId: platformId(String(deployment.id)), fields };
    }
    if (projection.task) {
      const task = object(projection.task);
      const revision = task.revision;
      if (!Number.isInteger(revision)) throw new DataError('validation', '任务版本无效');
      const actions = projection.actions;
      if (!Array.isArray(actions) || actions.length !== 1) throw new DataError('conflict', '需要唯一的当前任务动作');
      const action = readAction(actions[0]);
      return { kind: 'task', publicationId, taskId: platformId(String(task.id)), instanceId: platformId(String(task.instance_id)), expectedTaskRevision: Number(revision), fields, action };
    }
    throw new DataError('validation', '当前投影不是发起或任务动作');
  }
  async prepareOffer(conversationId: string, turnId: string, interaction: OrdinaryInteraction, request: { expectedRevision: number; idempotencyKey: string; fields: Record<string, RuntimeValue>; comment?: string; targetUserId?: string | null }): Promise<PreparedActionOffer> {
    const comment = normalizeActionString(request.comment ?? '');
    if (interaction.kind === 'task') {
      const action = interaction.action;
      if (!action?.enabled) throw new DataError('permission', '当前任务动作不可用，请重新读取');
      if (action.requires_reason && isBlankActionString(comment)) throw new DataError('validation', '请填写处理原因');
      const requiresTarget = ['transfer', 'delegate', 'add_participant'].includes(action.action);
      if (requiresTarget ? !request.targetUserId || !action.eligible_target_ids.includes(request.targetUserId) : Boolean(request.targetUserId)) throw new DataError('validation', '请选择当前允许的处理人');
    }
    if (Object.keys(request.fields).some(id => !interaction.fields.some(field => field.id === id && !field.readonly))) throw new DataError('validation', '字段不属于当前可编辑范围');
    const defaults = Object.fromEntries(interaction.fields.filter(field => !field.readonly && field.value !== null).map(field => [field.id, field.value]));
    const fields = Object.fromEntries(Object.entries({ ...defaults, ...request.fields }).map(([id, value]) => [id, typeof value === 'string' ? normalizeActionString(value) : value]));
    for (const field of interaction.fields) if (!field.readonly) validateValue(field, Object.hasOwn(fields, field.id) ? fields[field.id] : field.value);
    const shared = { publication_id: interaction.publicationId, fields, expected_conversation_revision: request.expectedRevision, idempotency_key: normalizeActionString(request.idempotencyKey) };
    const body: ActionPreparation = interaction.kind === 'start'
      ? { ...shared, target: { kind: 'start', deployment_id: platformId(interaction.deploymentId) } }
      : { ...shared, target: { kind: 'task_action', task_id: platformId(interaction.taskId) }, expected_task_revision: interaction.expectedTaskRevision, target_user_id: request.targetUserId ? platformId(request.targetUserId) : null, comment };
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/action-offers', 'POST', body));
    const hash = String(row.integrity_hash);
    if (!/^[a-f0-9]{64}$/.test(hash) || row.conversation_revision !== request.expectedRevision || row.conversation_id !== conversationId || row.turn_id !== turnId || canonical(row.request) !== canonical(body)) throw new DataError('validation', '动作确认摘要与当前输入不一致');
    // Retain a detached, server-verified snapshot, not the editor's mutable state.
    const prepared: ActionPreparation = { ...body, fields: { ...body.fields }, target: { ...body.target } };
    return { id: platformId(String(row.id)), integrityHash: hash, conversationRevision: Number(row.conversation_revision), taskId: interaction.taskId, conversationId, turnId, request: prepared };
  }
  async timeline(instanceId: string) {
    const row = object(await this.transport.request('/business-instances/' + platformId(instanceId) + '/timeline'));
    if (platformId(String(row.instance_id)) !== platformId(instanceId) || !Array.isArray(row.events)) throw new DataError('validation', '时间线无效');
    return { instanceId, eventCount: row.events.length };
  }
  async confirm(offerId: string, request: { offerHash: string; expectedConversationRevision: number; idempotencyKey: string }) {
    const row = object(await this.transport.request('/conversation-action-offers/' + platformId(offerId) + '/confirm', 'POST', {
      offer_hash: request.offerHash,
      expected_conversation_revision: request.expectedConversationRevision,
      confirmed: true,
      idempotency_key: request.idempotencyKey,
    }));
    return { id: platformId(String(row.id)) };
  }
  async receipt(invocationId: string): Promise<RuntimeActionReceipt> {
    const row = object(await this.transport.request('/conversation-action-invocations/' + platformId(invocationId) + '/receipt'));
    const result = object(row.result);
    const state = result.state;
    if (row.invocation_ref !== invocationId) throw new DataError('validation', '动作回执来源不匹配');
    if (state !== 'pending' && state !== 'dispatching' && state !== 'succeeded' && state !== 'failed' && state !== 'outcome_unknown') throw new DataError('validation', '动作回执状态无效');
    return { invocationId: platformId(String(row.invocation_ref)), state };
  }
}

export function completedActionReceipt(receipt: RuntimeActionReceipt) {
  if (receipt.state !== 'succeeded') throw new DataError('conflict', '当前回执尚未成功：' + userCommandDisplay(receipt.state));
  return receipt;
}

/** One explicit Human confirmation. Network retries never generate a new intent/key. */
export class ConversationActionSubmission {
  private active = true;
  private pending?: Promise<{ id: string }>;
  private result?: { id: string };
  readonly snapshot: PreparedActionOffer;
  constructor(private readonly client: ConversationRuntimeClient, offer: PreparedActionOffer) {
    this.snapshot = Object.freeze({ ...offer, request: Object.freeze({ ...offer.request, fields: Object.freeze({ ...offer.request.fields }), target: Object.freeze({ ...offer.request.target }) }) });
  }
  submit(): Promise<{ id: string }> {
    if (!this.active) return Promise.reject(new DataError('conflict', '会话已变化，请重新读取当前记录'));
    if (this.result) return Promise.resolve(this.result);
    this.pending ??= this.client.confirm(this.snapshot.id, {
      offerHash: this.snapshot.integrityHash,
      expectedConversationRevision: this.snapshot.conversationRevision,
      idempotencyKey: 'confirm-' + this.snapshot.id + '-' + this.snapshot.integrityHash,
    }).then(result => {
      if (!this.active) throw new DataError('conflict', '会话已变化，请重新读取当前记录');
      this.result = result; return result;
    }).finally(() => { this.pending = undefined; });
    return this.pending;
  }
  close(): void { this.active = false; }
}

function decodeSessionItem(value: unknown): SessionItem {
  const row = object(value);
  if (row.kind === 'text' && typeof row.text === 'string') return { kind: 'text', text: row.text };
  if (row.kind === 'tool' && typeof row.tool_name === 'string' && (row.tool_kind === 'Query' || row.tool_kind === 'Action')) {
    const status = ['ok', 'error', 'denied', 'pending'].includes(String(row.status)) ? row.status as 'ok' | 'error' | 'denied' | 'pending' : 'pending';
    return { kind: 'tool', toolName: row.tool_name, capabilityName: typeof row.capability_name === 'string' && row.capability_name ? row.capability_name : '业务能力', toolKind: row.tool_kind, status, result: row.result ?? undefined,
      errorCode: typeof row.error_code === 'string' ? row.error_code : undefined,
      offerId: typeof row.offer_id === 'string' ? platformId(row.offer_id) : undefined,
      offerState: row.offer_state === 'pending_confirmation' || row.offer_state === 'confirmed' ? row.offer_state : undefined };
  }
  throw new DataError('validation', '会话记录无效');
}

function readFields(value: unknown) {
  if (!Array.isArray(value)) throw new DataError('validation', '办理字段无效');
  return value.map(decodeRuntimeField);
}

function readAction(value: unknown): RuntimeAction {
  const row = object(value);
  const action = row.action;
  const allowed: RuntimeAction['action'][] = ['claim', 'release', 'complete', 'submit', 'approve', 'reject', 'return', 'transfer', 'delegate', 'add_participant', 'withdraw', 'cancel'];
  if (!allowed.includes(action as RuntimeAction['action']) || typeof row.enabled !== 'boolean' || row.confirmation !== true || typeof row.requires_reason !== 'boolean' || typeof row.requires_input !== 'boolean' || !Array.isArray(row.eligible_target_ids)) throw new DataError('validation', '任务动作无效');
  return { action: action as RuntimeAction['action'], enabled: row.enabled, confirmation: true, requires_reason: row.requires_reason, requires_input: row.requires_input, eligible_target_ids: row.eligible_target_ids.map(platformId), failure: null };
}

function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.entries(value).sort(([a], [b]) => a.localeCompare(b)).map(([key, item]) => JSON.stringify(key) + ':' + canonical(item)).join(',') + '}';
  return JSON.stringify(value) ?? 'undefined';
}

/** Only newly prepared Action DTO strings inherit Pydantic's Unicode White_Space stripping.
 * JS trim() differs: it misses U+0085 and removes U+FEFF. Retained requests stay untouched.
 */
function normalizeActionString(value: string): string {
  return value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, '');
}

/** S3 required-field/reason checks use Python str.strip(), also counting U+001C–U+001F. */
function isBlankActionString(value: string): boolean {
  return Array.from(value).every(character => {
    const codepoint = character.charCodeAt(0);
    return /\p{White_Space}/u.test(character) || codepoint >= 0x1c && codepoint <= 0x1f;
  });
}

/** Input feedback from the public projection only; server admission remains authoritative. */
function validateValue(field: RuntimeField, value: RuntimeValue): void {
  const invalid = () => { throw new DataError('validation', '请核对字段：' + field.label); };
  if (value === null) { if (field.required) invalid(); return; }
  const bounds = field.validation;
  if (field.field_type === 'integer' || field.field_type === 'decimal') {
    if (typeof value !== 'number' || !Number.isFinite(value) || field.field_type === 'integer' && !Number.isSafeInteger(value) || bounds.minimum !== null && value < bounds.minimum || bounds.maximum !== null && value > bounds.maximum) invalid();
  } else if (field.field_type === 'boolean') {
    if (typeof value !== 'boolean') invalid();
  } else {
    if (typeof value !== 'string') return invalid();
    const length = Array.from(value).length; // Match S3/Python code points, not UTF-16 units.
    if (value.includes('\0') || field.required && isBlankActionString(value) || length > 100000 || bounds.min_length !== null && length < bounds.min_length || bounds.max_length !== null && length > bounds.max_length) invalid();
    if (field.field_type === 'choice' && !bounds.choices.includes(value)) invalid();
    if (field.field_type === 'date' && (!/^\d{4}-\d{2}-\d{2}$/.test(value) || !Number.isFinite(Date.parse(value)) || new Date(value).toISOString().slice(0, 10) !== value)) invalid();
    if (field.field_type === 'datetime' && (!/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}.*(?:Z|[+-]\d{2}:\d{2})$/.test(value) || !Number.isFinite(Date.parse(value)))) invalid();
    if (field.field_type === 'file') invalid();
  }
}

export interface TestConversation { id: string; channel: 'web' | 'h5'; title: string; revision: number }
function decodeTestConversation(value: unknown): TestConversation {
  const row = object(value);
  if (row.mode !== 'candidate_test' || (row.channel !== 'web' && row.channel !== 'h5') || !Number.isInteger(row.revision)) throw new DataError('validation', '测试会话回执无效');
  return { id: platformId(String(row.id)), channel: row.channel, title: String(row.title), revision: Number(row.revision) };
}

/** Web and H5 pages list only their own conversations; a runtime row of another channel (e.g. WeChat) is skipped, a malformed row still fails. */
function webRuntimeRows(rows: unknown[]): RuntimeConversation[] {
  return rows.flatMap(value => {
    const row = object(value);
    if (row.mode !== 'runtime') return [];
    if (typeof row.channel === 'string' && row.channel !== 'web' && row.channel !== 'h5') return [];
    return [decodeConversation(value)];
  });
}

function decodeConversation(value: unknown): RuntimeConversation {
  const row = object(value);
  const mode = row.mode;
  const channel = row.channel;
  if ((mode !== 'runtime' && mode !== 'candidate_test') || (channel !== 'web' && channel !== 'h5') || !Number.isInteger(row.revision)) throw new DataError('validation', '会话回执无效');
  if (mode !== 'runtime') throw new DataError('permission', '候选测试会话不能作为普通入口');
  return { id: platformId(String(row.id)), ownerId: platformId(String(row.owner_id)), agentId: platformId(String(row.agent_id)), mode, channel, title: String(row.title), revision: Number(row.revision), ...(typeof row.created_at === 'string' ? { createdAt: row.created_at } : {}) };
}
