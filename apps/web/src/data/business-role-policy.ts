import { access, platformId, type AccessAction, type AccessService, type PolicyInput, type RolePolicies } from './access';
import { DataError, type RecordModel } from './contracts';

export interface BusinessPolicyReview {
  roleId: string;
  sessionGeneration: number;
  snapshot: RolePolicies;
  catalog: AccessAction[];
}
export interface BusinessPolicySubmission {
  base: BusinessPolicyReview;
  proposed: PolicyInput[];
  phase: 'preparing' | 'pending' | 'unknown' | 'saved';
  receipt?: RolePolicies;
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
export function businessCapabilityInput(
  action: string, businessId: string, versionId: string, capabilityId: string, catalog: AccessAction[],
): PolicyInput {
  if (!['query', 'action'].includes(action) || !catalog.some(row => row.domain === 'business' &&
    row.resource_type === 'business_capability' && row.action === action)) {
    throw new DataError('validation', '请选择当前业务动作目录中的查询或操作。');
  }
  return { action, resource_type: 'business_capability', effect: 'allow', scope: 'explicit_resources',
    resource_ids: [platformId(capabilityId)], environment: 'TEST', business_id: platformId(businessId),
    business_version_id: platformId(versionId) };
}

/** Business-only addition over the existing atomic complete-set PUT; no new permission semantics. */
export class BusinessRolePolicyService {
  // Keep uncertain writes beyond dialog close/reopen. Same-Human renewal keeps sessionGeneration.
  private readonly operations = new Map<string, BusinessPolicySubmission>();
  constructor(readonly access: AccessService) {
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
    const [snapshot, actions] = await Promise.all([this.access.rolePolicies('business', id), this.access.catalog()]);
    this.guard(generation);
    if (snapshot.policies.some(rule => rule.role_id !== id || rule.domain !== 'business')) {
      throw new DataError('validation', '策略的角色或权限域不匹配。');
    }
    const catalog = actions.filter(row => row.domain === 'business');
    return freeze(copy({ roleId: id, sessionGeneration: generation, snapshot, catalog }));
  }
  propose(review: BusinessPolicyReview, addition: PolicyInput): PolicyInput[] {
    const rule = businessCapabilityInput(addition.action, addition.business_id ?? '', addition.business_version_id ?? '',
      addition.resource_ids[0] ?? '', review.catalog);
    if (ruleKey(rule) !== ruleKey(addition)) throw new DataError('validation', '新增规则必须是精确业务版本、精确能力的 TEST 许可。');
    const existing = businessPolicyInputs(review.snapshot);
    if (existing.some(item => ruleKey(item) === ruleKey(rule))) throw new DataError('validation', '此精确规则已存在，无需再次追加。');
    return freeze([...existing, rule]);
  }
  async save(role: RecordModel, review: BusinessPolicyReview, addition: PolicyInput, current: () => boolean): Promise<RolePolicies> {
    const id = roleId(role), generation = review.sessionGeneration, key = this.key(id, generation);
    this.guard(generation, current);
    if (review.roleId !== id) throw new DataError('validation', '待确认策略不属于当前角色。');
    if (this.operations.has(key)) throw new DataError('validation', '已有保存请求，请先核实其结果。');
    const operation: BusinessPolicySubmission = { base: freeze(copy(review)), proposed: this.propose(review, addition), phase: 'preparing' };
    this.operations.set(key, operation);
    try {
      const decision = await this.access.require({ resource_type: 'permission_policy', action: 'update', resource_id: id });
      this.guard(generation, current);
      if (decision.subject_type !== 'human') throw new DataError('permission', '业务权限编辑需要当前人员身份。');
      const latest = await this.load(role, generation); this.guard(generation, current);
      if (snapshotKey(latest.snapshot) !== snapshotKey(operation.base.snapshot) ||
        catalogKey(latest.catalog) !== catalogKey(operation.base.catalog) || decision.policy_version !== latest.snapshot.policy_version) {
        throw new BusinessPolicyConflict(latest);
      }
      operation.phase = 'pending';
      let receipt: RolePolicies;
      try {
        receipt = await this.access.replaceRolePolicies('business', id, operation.base.snapshot.policy_version, operation.proposed);
      } catch (error) {
        if (error instanceof DataError && error.code === 'conflict') {
          this.operations.delete(key);
          let latest: BusinessPolicyReview | null = null;
          try { latest = await this.load(role, generation); } catch { /* A denied read cannot invent the latest set. */ }
          this.guard(generation, current); throw new BusinessPolicyConflict(latest);
        }
        // AccessService's explicit 403/422 messages prove rejection; response decoding and
        // transport/credential failures can follow a commit and must remain unknown.
        if (error instanceof DataError && (error.code === 'permission' && error.message === '当前主体无权执行此操作' ||
          error.code === 'validation' && error.message === '权限服务请求失败（422）')) {
          this.operations.delete(key); throw error;
        }
        operation.phase = 'unknown'; throw unknown();
      }
      if (!this.matches(operation, receipt)) { operation.phase = 'unknown'; throw unknown(); }
      operation.receipt = freeze(copy(receipt)); operation.phase = 'saved';
      this.guard(generation, current);
      this.access.token.recheck();
      return operation.receipt;
    } catch (error) {
      if (operation.phase === 'preparing') this.operations.delete(key);
      throw error;
    }
  }
  private matches(operation: BusinessPolicySubmission, snapshot: RolePolicies): boolean {
    return snapshot.policy_version === operation.base.snapshot.policy_version + 1 &&
      inputKey(businessPolicyInputs(snapshot)) === inputKey(operation.proposed);
  }
  async recover(role: RecordModel, operation: BusinessPolicySubmission): Promise<RolePolicies | null> {
    const generation = operation.base.sessionGeneration;
    this.guard(generation);
    if (roleId(role) !== operation.base.roleId || this.operation(role, generation) !== operation) {
      throw new DataError('validation', '待核实请求不属于当前角色和会话。');
    }
    const latest = await this.load(role, generation);
    if (!this.matches(operation, latest.snapshot)) return null;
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
