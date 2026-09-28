import { DataError } from './contracts';
import { platformId } from './access';

export interface RuntimeConversation {
  id: string;
  ownerId: string;
  agentId: string;
  mode: 'runtime';
  channel: 'web' | 'h5';
  title: string;
  revision: number;
}
export interface RuntimeActionReceipt {
  invocationId: string;
  state: 'pending' | 'dispatching' | 'succeeded' | 'failed' | 'outcome_unknown';
}
export interface RuntimeTurn { id: string; conversationId: string; revision: number }
export interface OrdinaryInteraction {
  kind: 'start' | 'task';
  publicationId: string;
  fields: { id: string; label: string }[];
  deploymentId?: string;
  taskId?: string;
  instanceId?: string;
  expectedTaskRevision?: number;
}
export interface PreparedActionOffer { id: string; integrityHash: string; conversationRevision: number; taskId?: string }
interface Transport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const object = (value: unknown) => {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new DataError('validation', '会话回执无效');
  return value as Record<string, unknown>;
};

/** Ordinary runtime conversations only. Candidate TEST entry is a different API and is not used here. */
export class ConversationRuntimeClient {
  constructor(private readonly transport: Transport) {}
  async list(): Promise<RuntimeConversation[]> {
    const rows = await this.transport.request('/conversations');
    if (!Array.isArray(rows)) throw new DataError('validation', '会话目录无效');
    return rows.flatMap(value => object(value).mode === 'runtime' ? [decodeConversation(value)] : []);
  }
  async open(request: { configurationId: string; channel: 'web' | 'h5'; title: string; idempotencyKey: string }) {
    const created = decodeConversation(await this.transport.request('/conversations', 'POST', {
      configuration_id: platformId(request.configurationId),
      channel: request.channel,
      title: request.title.trim(),
      idempotency_key: request.idempotencyKey.trim(),
    }));
    if (created.mode !== 'runtime') throw new DataError('validation', '普通入口只打开 runtime 会话');
    return created;
  }
  async get(conversationId: string) { return decodeConversation(await this.transport.request('/conversations/' + platformId(conversationId))); }
  async send(conversationId: string, request: { expectedRevision: number; idempotencyKey: string; text: string }): Promise<RuntimeTurn> {
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/messages', 'POST', { expected_conversation_revision: request.expectedRevision, idempotency_key: request.idempotencyKey, text: request.text }));
    const revision = row.conversation_revision;
    if (!Number.isInteger(revision)) throw new DataError('validation', '会话回执无效');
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
      return { kind: 'task', publicationId, taskId: platformId(String(task.id)), instanceId: platformId(String(task.instance_id)), expectedTaskRevision: Number(revision), fields };
    }
    throw new DataError('validation', '当前投影不是发起或任务动作');
  }
  async prepareOffer(conversationId: string, turnId: string, interaction: OrdinaryInteraction, request: { expectedRevision: number; idempotencyKey: string; fields: Record<string, string> }): Promise<PreparedActionOffer> {
    const shared = { publication_id: interaction.publicationId, fields: request.fields, expected_conversation_revision: request.expectedRevision, idempotency_key: request.idempotencyKey };
    const body = interaction.kind === 'start'
      ? { ...shared, target: { kind: 'start', deployment_id: interaction.deploymentId } }
      : { ...shared, target: { kind: 'task_action', task_id: interaction.taskId }, expected_task_revision: interaction.expectedTaskRevision, comment: '' };
    const row = object(await this.transport.request('/conversations/' + platformId(conversationId) + '/turns/' + platformId(turnId) + '/action-offers', 'POST', body));
    const hash = String(row.integrity_hash);
    if (!/^[a-f0-9]{64}$/.test(hash) || !Number.isInteger(row.conversation_revision)) throw new DataError('validation', '动作确认摘要无效');
    return { id: platformId(String(row.id)), integrityHash: hash, conversationRevision: Number(row.conversation_revision), taskId: interaction.taskId };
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
    if (state !== 'pending' && state !== 'dispatching' && state !== 'succeeded' && state !== 'failed' && state !== 'outcome_unknown') throw new DataError('validation', '动作回执状态无效');
    return { invocationId: platformId(String(row.invocation_ref)), state };
  }
}

export function completedActionReceipt(receipt: RuntimeActionReceipt) {
  if (receipt.state !== 'succeeded') throw new DataError('conflict', '当前回执尚未成功：' + receipt.state);
  return receipt;
}

function readFields(value: unknown) {
  if (!Array.isArray(value)) throw new DataError('validation', '办理字段无效');
  return value.map(item => { const field = object(item); return { id: platformId(String(field.id)), label: String(field.label || '字段') }; });
}

function decodeConversation(value: unknown): RuntimeConversation {
  const row = object(value);
  const mode = row.mode;
  const channel = row.channel;
  if ((mode !== 'runtime' && mode !== 'candidate_test') || (channel !== 'web' && channel !== 'h5') || !Number.isInteger(row.revision)) throw new DataError('validation', '会话回执无效');
  if (mode !== 'runtime') throw new DataError('permission', '候选 TEST 会话不能作为普通入口');
  return { id: platformId(String(row.id)), ownerId: platformId(String(row.owner_id)), agentId: platformId(String(row.agent_id)), mode, channel, title: String(row.title), revision: Number(row.revision) };
}
