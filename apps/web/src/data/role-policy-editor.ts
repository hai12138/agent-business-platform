import {
  access, platformId, type AccessAction, type AccessPolicy, type AccessService,
  type DataScope, type PolicyInput, type RolePolicies,
} from './access';
import { DataError, type RecordModel } from './contracts';

export interface RolePolicyReview {
  readonly roleId: string;
  readonly snapshot: RolePolicies;
  readonly catalog: AccessAction[];
  readonly sessionGeneration: number;
}

/** A denied replacement never overwrites the draft; latest is for explicit comparison only. */
export class RolePolicyConflict extends DataError {
  constructor(message: string, readonly latest: RolePolicyReview | null) {
    super('conflict', message);
    this.name = 'RolePolicyConflict';
  }
}

export const rolePolicyScopes: readonly DataScope[] = Object.freeze([
  'all', 'organization', 'organization_unit', 'organization_subtree', 'self_owned', 'explicit_resources',
]);

function actionKey(action: Pick<AccessAction, 'resource_type' | 'action'>): string {
  return JSON.stringify([action.resource_type, action.action]);
}

function platformCatalog(catalog: readonly AccessAction[]): AccessAction[] {
  if (!Array.isArray(catalog)) throw new DataError('validation', '权限动作目录无效');
  const selected: AccessAction[] = [];
  const seen = new Set<string>();
  for (const action of catalog) {
    if (!action || (action.domain !== 'platform' && action.domain !== 'business') ||
        [action.action, action.resource_type].some(value => typeof value !== 'string' ||
          !value || value !== value.trim() || value.length > 128 || value.includes('\0'))) {
      throw new DataError('validation', '权限动作目录无效');
    }
    if (action.domain !== 'platform') continue;
    const key = actionKey(action);
    if (seen.has(key)) throw new DataError('validation', '权限动作目录包含重复项');
    seen.add(key);
    selected.push({ domain: 'platform', resource_type: action.resource_type, action: action.action });
  }
  return selected;
}

/** Mirror the public Platform PolicyWrite constraints without inferring any grant or scope. */
export function validateRolePolicyInputs(
  proposed: readonly PolicyInput[], catalog: readonly AccessAction[],
): PolicyInput[] {
  const known = new Set(platformCatalog(catalog).map(actionKey));
  if (!Array.isArray(proposed)) throw new DataError('validation', '策略必须是完整规则列表');
  return proposed.map((rule, index) => {
    const invalid = (message: string): never => {
      throw new DataError('validation', `第 ${index + 1} 条规则：${message}`);
    };
    if (!rule || !known.has(actionKey(rule))) invalid('请选择当前 Platform 目录中的资源与动作');
    if (rule.effect !== 'allow' && rule.effect !== 'deny') invalid('请选择 ALLOW 或 DENY');
    if (!rolePolicyScopes.includes(rule.scope)) invalid('请选择有效的数据范围');
    if (typeof rule.environment !== 'string' || !rule.environment.trim() ||
        rule.environment !== rule.environment.trim() || rule.environment.length > 64 ||
        rule.environment.includes('\0')) invalid('环境须为 1–64 个字符，不得有首尾空白或空字符');
    if (rule.business_id !== null || rule.business_version_id !== null) {
      invalid('Platform 策略不能包含 Business 或 Business Version');
    }
    if (!Array.isArray(rule.resource_ids)) invalid('精确资源必须使用稳定平台 ID 列表');
    const ids: string[] = rule.resource_ids.map((id: unknown) => platformId(id));
    if (rule.scope === 'explicit_resources') {
      if (!ids.length || new Set(ids.map(id => id.toLowerCase())).size !== ids.length) {
        invalid('精确资源须包含至少一个不重复的稳定平台 UUID');
      }
    } else if (ids.length) invalid('只有 explicit_resources 可以携带精确资源 ID');
    // Select only PolicyWrite fields: policy IDs, domain and role never enter the PUT DTO.
    return {
      action: rule.action, resource_type: rule.resource_type, effect: rule.effect,
      scope: rule.scope, resource_ids: ids, environment: rule.environment,
      business_id: null, business_version_id: null,
    };
  });
}

function frozenInputs(inputs: PolicyInput[]): PolicyInput[] {
  for (const rule of inputs) { Object.freeze(rule.resource_ids); Object.freeze(rule); }
  Object.freeze(inputs);
  return inputs;
}

function snapshotCopy(snapshot: RolePolicies, roleId: string): RolePolicies {
  if (!Number.isSafeInteger(snapshot.policy_version) || snapshot.policy_version < 0 ||
      !Array.isArray(snapshot.policies)) throw new DataError('validation', '策略快照无效');
  const seen = new Set<string>();
  const policies = snapshot.policies.map(rule => {
    const id = platformId(rule.id);
    if (rule.role_id !== roleId || rule.domain !== 'platform' || seen.has(id.toLowerCase())) {
      throw new DataError('validation', '策略快照的角色、权限域或规则 ID 不匹配');
    }
    seen.add(id.toLowerCase());
    const copied: AccessPolicy = {
      id, role_id: roleId, domain: 'platform', action: rule.action, resource_type: rule.resource_type,
      effect: rule.effect, scope: rule.scope, resource_ids: [...rule.resource_ids],
      environment: rule.environment, business_id: rule.business_id, business_version_id: rule.business_version_id,
    };
    Object.freeze(copied.resource_ids);
    return Object.freeze(copied);
  });
  Object.freeze(policies);
  return Object.freeze({ policy_version: snapshot.policy_version, policies });
}

function reviewCopy(review: RolePolicyReview): RolePolicyReview {
  const catalog = platformCatalog(review.catalog);
  catalog.forEach(Object.freeze);
  Object.freeze(catalog);
  return Object.freeze({
    roleId: platformId(review.roleId), snapshot: snapshotCopy(review.snapshot, review.roleId),
    catalog, sessionGeneration: review.sessionGeneration,
  });
}

function snapshotKey(snapshot: RolePolicies): string {
  return JSON.stringify({
    policy_version: snapshot.policy_version,
    policies: [...snapshot.policies].sort((a, b) => a.id.localeCompare(b.id)),
  });
}

function catalogKey(catalog: readonly AccessAction[]): string {
  return JSON.stringify(catalog.map(actionKey).sort());
}

function inputKey(inputs: readonly PolicyInput[]): string {
  return JSON.stringify(inputs.map(rule => JSON.stringify({
    action: rule.action, resource_type: rule.resource_type, effect: rule.effect, scope: rule.scope,
    resource_ids: rule.resource_ids.map(id => id.toLowerCase()).sort(), environment: rule.environment,
    business_id: rule.business_id, business_version_id: rule.business_version_id,
  })).sort());
}

function roleIdFor(role: RecordModel): string {
  if (role.source !== 'api') throw new DataError('validation', '真实策略编辑只接受真实角色目录记录');
  if (role.module !== 'platform-roles') {
    throw new DataError('unsupported', 'Business 策略必须在明确的 Business 与版本上下文中编辑');
  }
  return platformId(role.id);
}

/** The server remains the final authority for atomic replacement, audit and last administrator. */
export class RolePolicyEditorService {
  private readonly pending = new Set<string>();

  constructor(readonly access: AccessService) {}

  private guard(generation: number): void {
    if (generation !== this.access.token.sessionSnapshot() || !this.access.token.read()) {
      throw new DataError('permission', '登录身份已改变或过期，请重新读取并核对策略');
    }
  }

  private async read(roleId: string, generation: number): Promise<RolePolicyReview> {
    this.guard(generation);
    const [snapshot, catalog] = await Promise.all([
      this.access.rolePolicies('platform', roleId), this.access.catalog(),
    ]);
    this.guard(generation);
    return reviewCopy({ roleId, snapshot, catalog, sessionGeneration: generation });
  }

  async load(role: RecordModel): Promise<RolePolicyReview> {
    return this.read(roleIdFor(role), this.access.token.sessionSnapshot());
  }

  async save(
    role: RecordModel, reviewed: RolePolicyReview, proposed: readonly PolicyInput[],
    expectedSessionGeneration: number,
  ): Promise<RolePolicies> {
    const roleId = roleIdFor(role);
    this.guard(expectedSessionGeneration);
    if (reviewed.roleId !== roleId || reviewed.sessionGeneration !== expectedSessionGeneration) {
      throw new DataError('permission', '待确认策略不属于当前角色或登录会话，请重新读取');
    }
    // Copy and freeze synchronously: later UI edits cannot alter the already reviewed submission.
    const base = reviewCopy(reviewed);
    const inputs = frozenInputs(validateRolePolicyInputs(proposed, base.catalog));
    if (this.pending.has(roleId)) throw new DataError('validation', '此角色的策略正在提交，请等待结果');
    this.pending.add(roleId);
    try {
      const decision = await this.access.require({
        resource_type: 'permission_policy', action: 'update', resource_id: roleId,
      });
      this.guard(expectedSessionGeneration);
      if (decision.subject_type !== 'human') throw new DataError('permission', 'Platform 策略编辑需要当前 Human 身份');
      const latest = await this.read(roleId, expectedSessionGeneration);
      if (snapshotKey(latest.snapshot) !== snapshotKey(base.snapshot) ||
          catalogKey(latest.catalog) !== catalogKey(base.catalog) ||
          decision.policy_version !== latest.snapshot.policy_version) {
        throw new RolePolicyConflict('策略版本、完整规则或动作目录已改变；请比较最新快照后重新确认', latest);
      }
      validateRolePolicyInputs(inputs, latest.catalog);
      this.guard(expectedSessionGeneration);
      let receipt: RolePolicies;
      try {
        // Exactly one mutation. The server checks current authority and expected_version atomically.
        receipt = await this.access.replaceRolePolicies('platform', roleId, base.snapshot.policy_version, inputs);
      } catch (error) {
        this.guard(expectedSessionGeneration);
        if (error instanceof DataError && error.code === 'conflict') {
          let current: RolePolicyReview | null = null;
          try { current = await this.read(roleId, expectedSessionGeneration); }
          catch { this.guard(expectedSessionGeneration); }
          throw new RolePolicyConflict('保存被拒绝，可能涉及并发版本或最后管理员保护；请核对最新策略', current);
        }
        if (error instanceof DataError && error.code === 'network') {
          throw new DataError('network', '策略提交结果未知；请重新读取并核对当前策略，不要直接重试提交');
        }
        throw error;
      }
      this.guard(expectedSessionGeneration);
      const result = snapshotCopy(receipt, roleId);
      const returned = validateRolePolicyInputs(result.policies, latest.catalog);
      if (result.policy_version <= base.snapshot.policy_version || inputKey(returned) !== inputKey(inputs)) {
        throw new DataError('validation', '保存回执与提交不一致；请重新读取策略并核对结果，不要直接重试提交');
      }
      this.access.token.recheck();
      return result;
    } finally {
      this.pending.delete(roleId);
    }
  }
}

export const rolePolicyEditor = new RolePolicyEditorService(access);
