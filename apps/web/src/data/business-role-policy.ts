import { access, platformId, type AccessAction, type AccessService, type PolicyInput, type RolePolicies } from './access';
import { DataError, type RecordModel } from './contracts';
import { BusinessPolicyPendingJournal, type BusinessPolicyPending } from './business-role-policy-pending';
import { subtleDigest } from './webcrypto';

export interface BusinessPolicyReview {
  roleId: string;
  actorId: string;
  sessionGeneration: number;
  snapshot: RolePolicies;
  catalog: AccessAction[];
}
export interface BusinessPolicySubmission {
  base: BusinessPolicyReview;
  proposed: PolicyInput[];
  phase: 'preparing' | 'pending' | 'unknown' | 'saved';
  receipt?: RolePolicies;
  pending?: BusinessPolicyPending;
  restored?: boolean;
}
export class BusinessPolicyConflict extends DataError {
  constructor(readonly latest: BusinessPolicyReview | null) {
    super('conflict', '策略已变化，草稿保留。请比较原始与最新策略，再明确选择保存基线。');
  }
}
const unknown = () => new DataError('network', '保存结果待核实；只能读取当前策略核对，不会再次提交。');
const copy = <T,>(value: T): T => structuredClone(value);
function freeze<T>(value: T): T {
  if (value && typeof value === 'object') { Object.values(value).forEach(freeze); Object.freeze(value); }
  return value;
}
export function businessPolicyInputs(snapshot: RolePolicies): PolicyInput[] {
  return snapshot.policies.map(rule => ({ action: rule.action, resource_type: rule.resource_type,
    effect: rule.effect, scope: rule.scope, resource_ids: [...rule.resource_ids], environment: rule.environment,
    business_id: rule.business_id, business_version_id: rule.business_version_id }));
}
function ruleKey(rule: PolicyInput): string {
  return JSON.stringify({ action: rule.action, resource_type: rule.resource_type, effect: rule.effect,
    scope: rule.scope, environment: rule.environment, resource_ids: rule.resource_ids.map(id => id.toLowerCase()).sort(),
    business_id: rule.business_id?.toLowerCase(), business_version_id: rule.business_version_id?.toLowerCase() });
}
function inputKey(rules: PolicyInput[]): string { return JSON.stringify(rules.map(ruleKey).sort()); }
async function inputDigest(rules: PolicyInput[]): Promise<string> {
  const bytes = new TextEncoder().encode(inputKey(rules));
  const hash = await subtleDigest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(value => value.toString(16).padStart(2, '0')).join('');
}
function snapshotKey(snapshot: RolePolicies): string {
  return JSON.stringify([snapshot.policy_version, snapshot.policies.map(rule => [rule.id, ruleKey(businessPolicyInputs({ policy_version: 0, policies: [rule] })[0])]).sort()]);
}
function catalogKey(catalog: AccessAction[]): string {
  return JSON.stringify(catalog.map(row => JSON.stringify(row)).sort());
}
function roleId(role: RecordModel): string {
  if (role.source !== 'api' || role.module !== 'business-roles') throw new DataError('validation', '请选择真实业务角色。');
  return platformId(role.id);
}
/** Closed UI additions over existing Business actions; catalog presence never grants authority. */
export const businessPolicyAdditions = [
  { resourceType: 'enterprise_capability', action: 'query', scopes: ['explicit_resources'] },
  { resourceType: 'enterprise_capability', action: 'action', scopes: ['explicit_resources'] },
  { resourceType: 'enterprise_capability', action: 'subscribe', scopes: ['explicit_resources'] },
  { resourceType: 'capability_invocation', action: 'read', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'capability_invocation', action: 'reconcile', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'capability_invocation', action: 'compensate', scopes: ['explicit_resources'] },
  { resourceType: 'capability_invocation', action: 'receive_event', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'plugin_runtime', action: 'read', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'plugin_runtime', action: 'activate', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'plugin_runtime', action: 'suspend', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'plugin_runtime', action: 'resume', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'plugin_runtime', action: 'reconcile', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'notification_intent', action: 'read', scopes: ['self_owned', 'all', 'explicit_resources'] },
  { resourceType: 'business_capability', action: 'query', scopes: ['explicit_resources'] },
  { resourceType: 'business_capability', action: 'action', scopes: ['explicit_resources'] },
  { resourceType: 'business_resource', action: 'read', scopes: ['self_owned', 'explicit_resources', 'all'] },
  { resourceType: 'business_resource', action: 'execute', scopes: ['all'] },
  { resourceType: 'human_task', action: 'read', scopes: ['self_owned', 'all', 'explicit_resources'] },
  { resourceType: 'human_task', action: 'claim', scopes: ['all', 'explicit_resources'] },
  { resourceType: 'human_task', action: 'submit', scopes: ['self_owned'] },
  { resourceType: 'human_task', action: 'complete', scopes: ['self_owned'] },
  { resourceType: 'human_task', action: 'transfer', scopes: ['self_owned'] },
] as const;
export function businessPolicyChoices(catalog: readonly AccessAction[]) {
  return businessPolicyAdditions.filter(option => catalog.some(row => row.domain === 'business' &&
    row.resource_type === option.resourceType && row.action === option.action));
}
export function businessPolicyAdditionInput(
  resourceType: string, action: string, scope: string, businessId: string, versionId: string,
  resourceId: string, catalog: readonly AccessAction[],
): PolicyInput {
  const option = businessPolicyChoices(catalog).find(row => row.resourceType === resourceType && row.action === action);
  if (!option || !(option.scopes as readonly string[]).includes(scope)) {
    throw new DataError('validation', '请选择当前业务目录中允许的资源、动作和数据范围。');
  }
  if (scope !== 'explicit_resources' && resourceId !== '') {
    throw new DataError('validation', '只有明确资源范围可以填写资源 ID。');
  }
  return { action, resource_type: resourceType, effect: 'allow', scope: scope as PolicyInput['scope'],
    resource_ids: scope === 'explicit_resources' ? [platformId(resourceId)] : [], environment: 'TEST',
    business_id: platformId(businessId), business_version_id: platformId(versionId) };
}
export function businessCapabilityInput(
  action: string, businessId: string, versionId: string, capabilityId: string, catalog: AccessAction[],
): PolicyInput {
  return businessPolicyAdditionInput('business_capability', action, 'explicit_resources', businessId,
    versionId, capabilityId, catalog);
}

/** Business-only addition over the existing atomic complete-set PUT; no new permission semantics. */
export class BusinessRolePolicyService {
  // Session-specific views are disposable; durable pending digests remain owned by stable Human + role.
  private readonly operations = new Map<string, BusinessPolicySubmission>();
  constructor(readonly access: AccessService, private readonly journal = new BusinessPolicyPendingJournal()) {
    access.token.subscribe(() => {
      const generation = access.token.sessionSnapshot();
      for (const [key, operation] of this.operations) {
        if (operation.base.sessionGeneration !== generation) this.operations.delete(key);
      }
    });
  }
  private key(id: string, generation: number): string { return generation + ':' + id; }
  private guard(generation: number, current: () => boolean = () => true): void {
    if (generation !== this.access.token.sessionSnapshot() || !this.access.token.checkAvailability() ||
      !this.access.token.read() || !current()) throw new DataError('permission', '角色页面或登录身份已改变，请重新读取。');
  }
  operation(role: RecordModel, generation = this.access.token.sessionSnapshot()): BusinessPolicySubmission | undefined {
    if (generation !== this.access.token.sessionSnapshot()) return undefined;
    const operation = this.operations.get(this.key(roleId(role), generation));
    return operation?.phase === 'preparing' ? undefined : operation;
  }
  async load(role: RecordModel, generation = this.access.token.sessionSnapshot()): Promise<BusinessPolicyReview> {
    const id = roleId(role); this.guard(generation);
    const actor = await this.access.session(); this.guard(generation);
    if (actor.subject_type !== 'human') throw new DataError('permission', '业务权限编辑需要当前人员身份。');
    const pending = this.journal.read(actor.subject_id, id), key = this.key(id, generation);
    if (pending && !this.operations.has(key)) {
      this.operations.set(key, { base: freeze({ roleId: id, actorId: actor.subject_id, sessionGeneration: generation,
        snapshot: { policy_version: pending.base_version, policies: [] }, catalog: [] }),
        proposed: [], pending, restored: true, phase: 'unknown' });
    }
    const [snapshot, actions] = await Promise.all([this.access.rolePolicies('business', id), this.access.catalog()]);
    this.guard(generation);
    if (snapshot.policies.some(rule => rule.role_id !== id || rule.domain !== 'business')) {
      throw new DataError('validation', '策略的角色或权限域不匹配。');
    }
    const catalog = actions.filter(row => row.domain === 'business');
    return freeze(copy({ roleId: id, actorId: actor.subject_id, sessionGeneration: generation, snapshot, catalog }));
  }
  propose(review: BusinessPolicyReview, addition: PolicyInput): PolicyInput[] {
    const rule = businessPolicyAdditionInput(addition.resource_type, addition.action, addition.scope,
      addition.business_id ?? '', addition.business_version_id ?? '', addition.resource_ids[0] ?? '', review.catalog);
    if (ruleKey(rule) !== ruleKey(addition)) throw new DataError('validation', '新增规则必须是所选资源的精确业务版本、有限范围测试许可。');
    const existing = businessPolicyInputs(review.snapshot);
    if (existing.some(item => ruleKey(item) === ruleKey(rule))) throw new DataError('validation', '此精确规则已存在，无需再次追加。');
    return freeze([...existing, rule]);
  }
  async save(role: RecordModel, review: BusinessPolicyReview, addition: PolicyInput, current: () => boolean): Promise<RolePolicies> {
    const id = roleId(role), generation = review.sessionGeneration, key = this.key(id, generation);
    this.guard(generation, current);
    if (review.roleId !== id) throw new DataError('validation', '待确认策略不属于当前角色。');
    if (this.operations.has(key) || this.journal.read(review.actorId, id)) throw new DataError('validation', '已有保存请求，请先核实其结果。');
    const operation: BusinessPolicySubmission = { base: freeze(copy(review)), proposed: this.propose(review, addition), phase: 'preparing' };
    this.operations.set(key, operation);
    try {
      const decision = await this.access.require({ resource_type: 'permission_policy', action: 'update', resource_id: id });
      this.guard(generation, current);
      if (decision.subject_type !== 'human' || decision.subject_id !== review.actorId) throw new DataError('permission', '业务权限编辑需要当前人员身份。');
      const latest = await this.load(role, generation); this.guard(generation, current);
      if (latest.actorId !== review.actorId) throw new DataError('permission', '当前人员已改变，请重新读取。');
      if (snapshotKey(latest.snapshot) !== snapshotKey(operation.base.snapshot) ||
        catalogKey(latest.catalog) !== catalogKey(operation.base.catalog) || decision.policy_version !== latest.snapshot.policy_version) {
        throw new BusinessPolicyConflict(latest);
      }
      const pending: BusinessPolicyPending = { schema_version: 'business-role-policy-pending/1', actor_id: review.actorId,
        role_id: id, base_version: review.snapshot.policy_version, proposed_digest: await inputDigest(operation.proposed) };
      this.guard(generation, current);
      this.journal.write(pending); operation.pending = pending; operation.phase = 'pending';
      let receipt: RolePolicies;
      try {
        receipt = await this.access.replaceRolePolicies('business', id, operation.base.snapshot.policy_version, operation.proposed);
      } catch (error) {
        if (error instanceof DataError && error.code === 'conflict') {
          this.journal.clear(pending); this.operations.delete(key);
          let latest: BusinessPolicyReview | null = null;
          try { latest = await this.load(role, generation); } catch { /* A denied read cannot invent the latest set. */ }
          this.guard(generation, current); throw new BusinessPolicyConflict(latest);
        }
        // AccessService's explicit 403/422 messages prove rejection; response decoding and
        // transport/credential failures can follow a commit and must remain unknown.
        if (error instanceof DataError && (error.code === 'permission' && error.message === '当前主体无权执行此操作' ||
          error.code === 'validation' && error.message === '权限服务请求失败（422）')) {
          this.journal.clear(pending); this.operations.delete(key); throw error;
        }
        operation.phase = 'unknown'; throw unknown();
      }
      if (!await this.matches(operation, receipt)) { operation.phase = 'unknown'; throw unknown(); }
      this.guard(generation, current);
      this.journal.clear(pending); operation.pending = undefined;
      operation.receipt = freeze(copy(receipt)); operation.phase = 'saved';
      this.guard(generation, current);
      this.access.token.recheck();
      return operation.receipt;
    } catch (error) {
      if (operation.phase === 'preparing') this.operations.delete(key);
      else if (operation.phase === 'pending') operation.phase = 'unknown';
      throw error;
    }
  }
  private async matches(operation: BusinessPolicySubmission, snapshot: RolePolicies): Promise<boolean> {
    if (snapshot.policy_version !== operation.base.snapshot.policy_version + 1 ||
      snapshot.policies.some(rule => rule.role_id !== operation.base.roleId || rule.domain !== 'business')) return false;
    const rules = businessPolicyInputs(snapshot);
    return operation.pending ? await inputDigest(rules) === operation.pending.proposed_digest : inputKey(rules) === inputKey(operation.proposed);
  }
  async recover(role: RecordModel, operation: BusinessPolicySubmission): Promise<RolePolicies | null> {
    const generation = operation.base.sessionGeneration;
    this.guard(generation);
    if (roleId(role) !== operation.base.roleId || this.operation(role, generation) !== operation) {
      throw new DataError('validation', '待核实请求不属于当前角色和会话。');
    }
    const latest = await this.load(role, generation);
    this.guard(generation);
    if (latest.actorId !== operation.base.actorId) throw new DataError('permission', '待核实请求属于其他人员。');
    if (!await this.matches(operation, latest.snapshot)) return null;
    this.guard(generation);
    if (operation.pending) { this.journal.clear(operation.pending); operation.pending = undefined; }
    operation.receipt = latest.snapshot; operation.phase = 'saved'; this.access.token.recheck();
    return latest.snapshot;
  }
  acknowledge(role: RecordModel): void {
    const key = this.key(roleId(role), this.access.token.sessionSnapshot());
    if (this.operations.get(key)?.phase !== 'saved') throw new DataError('validation', '保存结果尚未核实。');
    this.operations.delete(key);
  }
}
export const businessRolePolicies = new BusinessRolePolicyService(access);
