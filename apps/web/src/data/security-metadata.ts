import { accessToken, platformId, type MemoryAccessToken } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';
import type { Organization, OrganizationUnit } from './security-directory';

export interface HumanProfile { name: string; username: string; phone: string; email: string | null }
export interface HumanProfileSnapshot {
  platform_user_id: string; revision: number; profile: HumanProfile | null; updated_at: string | null;
}
export interface OrganizationMetadata extends Organization { revision: number }
export interface OrganizationUnitMetadata extends OrganizationUnit { revision: number }
export interface OrganizationMetadataInput { name: string; code: string }
export interface UnitMetadataInput extends OrganizationMetadataInput { sort_order: number }

const maximumRevision = 1_000_000_000;
const invalid = () => new DataError('validation', '资料响应不符合公开合同，请重新读取核实');
// Match Python str.strip / re \s in the owning domain; never case-fold or normalize aliases.
const whitespace = '\\u0009-\\u000d\\u001c-\\u0020\\u0085\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000';
const edgeWhitespace = new RegExp('^[' + whitespace + ']+|[' + whitespace + ']+$', 'gu');
const emailPattern = new RegExp('^[^' + whitespace + '@]+@[^' + whitespace + '@.]+(?:\\.[^' + whitespace + '@.]+)+$', 'u');
function trimmed(value: unknown): string {
  if (typeof value !== 'string') throw new DataError('validation', '资料字段必须是文本');
  return value.replace(edgeWhitespace, '');
}
function hasControl(value: string): boolean {
  return Array.from(value).some(character => {
    const point = character.codePointAt(0)!;
    return point < 32 || point === 127;
  });
}
function label(value: unknown): string {
  const result = trimmed(value), length = Array.from(result).length;
  if (length < 1 || length > 128 || hasControl(result)) {
    throw new DataError('validation', '名称、别名和编码须为 1–128 个字符，且不得包含控制字符');
  }
  return result;
}
function closed(value: unknown, keys: readonly string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid();
  const row = value as Record<string, unknown>;
  if (Object.keys(row).length !== keys.length || keys.some(key => !Object.hasOwn(row, key))) throw invalid();
  return row;
}
function integer(value: unknown, minimum: number, maximum: number): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < minimum || value > maximum) throw invalid();
  return value;
}
function expectedRevision(value: number, initial = false): number {
  return integer(value, initial ? 0 : 1, maximumRevision - 1);
}
function sortOrder(value: unknown): number { return integer(value, -(2 ** 31), 2 ** 31 - 1); }
function text(value: unknown): string { if (typeof value !== 'string') throw invalid(); return value; }
function timestamp(value: unknown): string {
  const result = text(value);
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(result) || !Number.isFinite(Date.parse(result))) throw invalid();
  return result;
}

export function normalizeHumanProfile(input: HumanProfile): HumanProfile {
  const row = closed(input, ['name', 'username', 'phone', 'email']);
  const name = label(row.name), username = label(row.username), phone = trimmed(row.phone);
  if (!/^\+?[0-9]{7,15}$/.test(phone)) throw new DataError('validation', '联系电话须为可选 + 号和 7–15 位数字');
  let email: string | null = null;
  if (row.email !== null) {
    email = trimmed(row.email);
    if (Array.from(email).length > 254 || hasControl(email) || !emailPattern.test(email)) throw new DataError('validation', '联系邮箱格式无效；不填写时须明确为空值');
  }
  return { name, username, phone, email };
}

export function normalizeOrganizationMetadata(input: OrganizationMetadataInput): OrganizationMetadataInput {
  const row = closed(input, ['name', 'code']);
  return { name: label(row.name), code: label(row.code) };
}

export function normalizeUnitMetadata(input: UnitMetadataInput): UnitMetadataInput {
  const row = closed(input, ['name', 'code', 'sort_order']);
  return { name: label(row.name), code: label(row.code), sort_order: sortOrder(row.sort_order) };
}

function profileSnapshot(value: unknown, userId: string): HumanProfileSnapshot {
  const row = closed(value, ['platform_user_id', 'revision', 'profile', 'updated_at']);
  if (platformId(row.platform_user_id) !== userId) throw invalid();
  if (row.profile === null) {
    if (row.revision !== 0 || row.updated_at !== null) throw invalid();
    return { platform_user_id: userId, revision: 0, profile: null, updated_at: null };
  }
  const raw = closed(row.profile, ['name', 'username', 'phone', 'email']);
  const profile = normalizeHumanProfile(raw as unknown as HumanProfile);
  if (Object.entries(profile).some(([key, field]) => raw[key] !== field)) throw invalid();
  return { platform_user_id: userId, revision: integer(row.revision, 1, maximumRevision), profile, updated_at: timestamp(row.updated_at) };
}

const organizationKeys = ['id', 'name', 'code', 'status', 'created_at', 'updated_at', 'revision'];
function organizationFields(row: Record<string, unknown>, id: string): OrganizationMetadata {
  if (platformId(row.id) !== id || typeof row.status !== 'string' || !['enabled', 'disabled', 'archived'].includes(row.status)) throw invalid();
  // Existing metadata is read as stored, including legacy labels. New edits use the bounded validators.
  return {
    id, name: text(row.name), code: text(row.code), status: row.status as Organization['status'],
    created_at: timestamp(row.created_at), updated_at: timestamp(row.updated_at),
    revision: integer(row.revision, 1, maximumRevision),
  };
}
function organizationMetadata(value: unknown, id: string): OrganizationMetadata {
  return organizationFields(closed(value, organizationKeys), id);
}
function unitMetadata(value: unknown, id: string, organizationId: string): OrganizationUnitMetadata {
  const row = closed(value, [...organizationKeys, 'organization_id', 'parent_id', 'sort_order']);
  if (platformId(row.organization_id) !== organizationId || row.parent_id === id) throw invalid();
  return {
    ...organizationFields(row, id), organization_id: organizationId,
    parent_id: row.parent_id === null ? null : platformId(row.parent_id), sort_order: sortOrder(row.sort_order),
  };
}

/** Optional profile data never resolves identity; metadata writes never change lifecycle or parent. */
export class SecurityMetadataClient {
  private readonly pending = new Set<string>();
  constructor(
    private readonly http: Pick<HttpRepository, 'request'> = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api'),
    private readonly token: MemoryAccessToken = accessToken,
  ) {}

  private guard(generation: number): void {
    if (generation !== this.token.sessionSnapshot() || !this.token.read()) {
      throw new DataError('permission', '会话已变化或过期，请重新读取资料');
    }
  }
  private async read<T>(path: string, parse: (value: unknown) => T): Promise<T> {
    const generation = this.token.sessionSnapshot(); this.guard(generation);
    const value = await this.http.request(path);
    this.guard(generation);
    return parse(value);
  }
  private async write<T>(path: string, body: object, parse: (value: unknown) => T): Promise<T> {
    const generation = this.token.sessionSnapshot(); this.guard(generation);
    if (this.pending.has(path)) throw new DataError('validation', '此资料正在提交，请等待结果');
    this.pending.add(path);
    try {
      // One request only. In particular, 409 is propagated for the UI's explicit latest read.
      const value = await this.http.request(path, 'PUT', body);
      this.guard(generation);
      const result = parse(value);
      this.token.recheck();
      return result;
    } finally { this.pending.delete(path); }
  }

  async profile(id: string): Promise<HumanProfileSnapshot> {
    const userId = platformId(id);
    return this.read('/platform-users/' + userId + '/profile', value => profileSnapshot(value, userId));
  }
  async saveProfile(id: string, revision: number, input: HumanProfile): Promise<HumanProfileSnapshot> {
    const userId = platformId(id), expected_revision = expectedRevision(revision, true);
    const profile = Object.freeze(normalizeHumanProfile(input));
    return this.write('/platform-users/' + userId + '/profile', Object.freeze({ expected_revision, profile }), value => {
      const result = profileSnapshot(value, userId);
      if (result.revision !== expected_revision + 1 || result.profile === null ||
          Object.entries(profile).some(([key, field]) => result.profile![key as keyof HumanProfile] !== field)) throw invalid();
      return result;
    });
  }
  async organization(id: string): Promise<OrganizationMetadata> {
    const organizationId = platformId(id);
    return this.read('/organizations/' + organizationId + '/metadata', value => organizationMetadata(value, organizationId));
  }
  async saveOrganization(id: string, revision: number, input: OrganizationMetadataInput): Promise<OrganizationMetadata> {
    const organizationId = platformId(id), expected_revision = expectedRevision(revision), fields = normalizeOrganizationMetadata(input);
    return this.write('/organizations/' + organizationId + '/metadata', Object.freeze({ expected_revision, ...fields }), value => {
      const result = organizationMetadata(value, organizationId);
      if (result.revision !== expected_revision + 1 || result.name !== fields.name || result.code !== fields.code) throw invalid();
      return result;
    });
  }
  async unit(id: string, organizationId: string): Promise<OrganizationUnitMetadata> {
    const unitId = platformId(id), parentOrganization = platformId(organizationId);
    return this.read('/organization-units/' + unitId + '/metadata', value => unitMetadata(value, unitId, parentOrganization));
  }
  async saveUnit(id: string, organizationId: string, revision: number, input: UnitMetadataInput): Promise<OrganizationUnitMetadata> {
    const unitId = platformId(id), parentOrganization = platformId(organizationId);
    const expected_revision = expectedRevision(revision), fields = normalizeUnitMetadata(input);
    return this.write('/organization-units/' + unitId + '/metadata', Object.freeze({ expected_revision, ...fields }), value => {
      const result = unitMetadata(value, unitId, parentOrganization);
      if (result.revision !== expected_revision + 1 || result.name !== fields.name || result.code !== fields.code || result.sort_order !== fields.sort_order) throw invalid();
      return result;
    });
  }
}

export const securityMetadata = new SecurityMetadataClient();
