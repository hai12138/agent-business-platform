import { describe, expect, it } from 'vitest';
import {
  codeLabel, consentText, personName, cursorOptions, decodeConsent, decodeOverview, durationText, elapsedText, emptyForm, formBody, formOf, formProblems, isRunning, rejectedText, schemaNote, splitSeconds, syncState,
  type SyncConfig, type SyncRun,
} from './dataset-sync';
import type { DatasetDefinition, DatasetField } from './datasets';

const field = (name: string, type: DatasetField['type']): DatasetField => ({ source_name: name, label: name, type, unit: null, enum_values: [], classification: 'Public', row_permission: false, role: 'none' });
const pg: DatasetDefinition = { fetch_mode: 'synced', time_semantics: 'event', primary_key: ['id'], time_field: null, grain: null, fields: [field('id', 'integer'), field('region', 'text'), field('at', 'datetime'), field('amount', 'decimal')] };
const rest: DatasetDefinition = { ...pg, rest: { params: [{ name: 'from', in: 'query', required: false, purpose: 'time_from' }], list_path: 'data' } };
const restNoTime: DatasetDefinition = { ...pg, rest: { params: [], list_path: 'data' } };
const config = (extra: Partial<SyncConfig> = {}): SyncConfig => ({ dataset_revision: 1, mode: 'full', cursor_field: null, lookback_seconds: 0, interval_seconds: 3600, retention_mode: 'forever', retention_days: null, weekly_reconcile: false, page_size: null, requests_per_second: null, state: 'active', state_reason: null, cursor_value: null, next_run_at: null, consecutive_failures: 0, ...extra });

describe('sync form', () => {
  it('offers cursor fields by kind: REST needs time_from and date/datetime', () => {
    expect(cursorOptions(pg, 'postgresql_relation').map(o => o.source_name)).toEqual(['id', 'at', 'amount']);
    expect(cursorOptions(rest, 'rest_endpoint').map(o => o.source_name)).toEqual(['at']);
    expect(cursorOptions(restNoTime, 'rest_endpoint')).toEqual([]);
  });
  it('enforces the interval floor, retention and cursor rules', () => {
    const form = emptyForm('postgresql_relation');
    expect(formProblems(form, pg, 'postgresql_relation')).toEqual([]);
    expect(formProblems({ ...form, intervalAmount: '0' }, pg, 'postgresql_relation')).toContain('同步间隔不能短于 1 分钟');
    expect(formProblems({ ...form, intervalAmount: '1', intervalUnit: 'minute' }, pg, 'postgresql_relation')).toEqual([]);
    expect(formProblems({ ...form, retention: 'days', retentionDays: '0' }, pg, 'postgresql_relation').join()).toContain('保留天数');
    expect(formProblems({ ...form, retention: 'days', retentionDays: '30' }, pg, 'postgresql_relation')).toEqual([]);
    expect(formProblems({ ...form, mode: 'incremental' }, pg, 'postgresql_relation').join()).toContain('增量字段');
    expect(formProblems({ ...form, mode: 'incremental', cursorField: 'id', lookbackAmount: '2', lookbackUnit: 'day' }, pg, 'postgresql_relation').join()).toContain('回看窗口');
    expect(formProblems({ ...form, weekly: true }, { ...pg, primary_key: [] }, 'postgresql_relation').join()).toContain('主键');
  });
  it('checks REST-only fields and the time_from requirement', () => {
    const form = emptyForm('rest_endpoint');
    expect(formProblems(form, rest, 'rest_endpoint')).toEqual([]);
    expect(formProblems({ ...form, pageSize: '5000' }, rest, 'rest_endpoint').join()).toContain('每页条数');
    expect(formProblems({ ...form, rps: '50' }, rest, 'rest_endpoint').join()).toContain('每秒请求数');
    expect(formProblems({ ...form, mode: 'incremental', cursorField: 'at' }, restNoTime, 'rest_endpoint').join()).toContain('时间下限');
    expect(formProblems({ ...form, mode: 'incremental', cursorField: 'id' }, rest, 'rest_endpoint').join()).toContain('时间下限');
    expect(formProblems({ ...form, mode: 'incremental', cursorField: 'at' }, rest, 'rest_endpoint')).toEqual([]);
  });
  it('builds the request body and round-trips the stored configuration', () => {
    const form = { ...emptyForm('rest_endpoint'), mode: 'incremental' as const, cursorField: 'at', lookbackAmount: '10', intervalAmount: '15', intervalUnit: 'minute' as const, retention: 'days' as const, retentionDays: '90', weekly: true };
    expect(formBody(form, 'rest_endpoint')).toEqual({ mode: 'incremental', cursor_field: 'at', lookback_seconds: 600, interval_seconds: 900, retention_mode: 'days', retention_days: 90, weekly_reconcile: true, page_size: 100, requests_per_second: 2 });
    expect(formBody(emptyForm('postgresql_relation'), 'postgresql_relation')).toMatchObject({ mode: 'full', cursor_field: null, lookback_seconds: 0, interval_seconds: 3600, retention_mode: 'forever', retention_days: null });
    const back = formOf(config({ mode: 'incremental', cursor_field: 'at', lookback_seconds: 600, interval_seconds: 86400, retention_mode: 'days', retention_days: 30, page_size: 50, requests_per_second: 0.5 }), 'rest_endpoint');
    expect(back).toMatchObject({ mode: 'incremental', cursorField: 'at', lookbackAmount: '10', lookbackUnit: 'minute', intervalAmount: '1', intervalUnit: 'day', retention: 'days', retentionDays: '30', pageSize: '50', rps: '0.5' });
  });
});

describe('status and history formatting', () => {
  const run = (extra: Partial<SyncRun> = {}): SyncRun => ({ id: 'r', kind: 'scheduled', state: 'completed', created_at: '2026-12-03T10:00:00Z', started_at: '2026-12-03T10:00:00Z', finished_at: '2026-12-03T10:01:05Z', rows_read: 5, rows_written: 4, rows_rejected: 1, rejected_reasons: { type_integer: 1 }, data_as_of: null, schema_check: null, error_code: null, ...extra });
  it('formats states, durations and notes in Chinese', () => {
    expect(syncState(null, [])).toBe('未配置');
    expect(syncState(config(), [])).toBe('正常');
    expect(syncState(config({ state: 'paused', state_reason: 'consent_revoked' }), [])).toBe('已暂停（落库许可已撤销）');
    expect(syncState(config({ state: 'blocked', state_reason: 'schema_type_changed' }), [])).toBe('已阻止（源端字段类型已变化）');
    expect(syncState(config(), [run({ state: 'running' })])).toBe('运行中');
    expect(isRunning([run()])).toBe(false);
    expect(durationText(60)).toBe('1 分钟');
    expect(durationText(7200)).toBe('2 小时');
    expect(splitSeconds(90)).toEqual({ amount: 2, unit: 'minute' });
    expect(elapsedText(run())).toBe('1 分 5 秒');
    expect(elapsedText(run({ finished_at: null }))).toBe('—');
    expect(rejectedText({ type_integer: 2, null_primary_key: 1 })).toBe('整数类型不符 2、主键为空 1');
    expect(rejectedText({})).toBe('无');
    expect(schemaNote({ new_fields: ['x', 'y'] })).toBe('源端新增字段：x、y');
    expect(schemaNote({ reconcile: { marked_deleted: 3, restored: 1 } })).toContain('标记删除 3 行');
    expect(schemaNote({ new_fields: [] })).toBe('无变化');
  });
  it('labels duplicate keys', () => {
    expect(codeLabel('duplicate_key')).toBe('主键重复（已拒收）');
    expect(rejectedText({ duplicate_key: 5 })).toBe('主键重复（已拒收） 5');
    expect(schemaNote({ duplicate_keys: 2, warnings: ['duplicate_keys'] })).toBe('主键重复 2 个（相关行已拒收）');
  });
  it('labels every code and keeps unknown ones visible', () => {
    for (const code of ['storage_consent_required', 'schema_type_changed', 'schema_field_missing', 'repeated_failure', 'consent_revoked', 'row_limit', 'time_limit', 'interrupted', 'source_rate_limited', 'page_limit']) expect(codeLabel(code)).not.toBe(code);
    expect(codeLabel('mystery')).toBe('mystery');
    expect(codeLabel(null)).toBe('');
  });
  it('decodes consent and the overview and words the consent state', () => {
    expect(consentText(decodeConsent({ source_id: 's', allowed: true, set_by: 'u', set_at: 'x', note: '' }))).toBe('允许落库');
    expect(consentText(decodeConsent({ source_id: 's', allowed: false, set_by: null, set_at: null }))).toBe('未允许');
    expect(consentText(undefined)).toBe('未允许');
    expect(() => decodeConsent({})).toThrow();
    expect(decodeOverview({ config: { ...config(), requests_per_second: '0.5' }, runs: [] }).config?.requests_per_second).toBe(0.5);
    expect(decodeOverview({ config: null, runs: [] }).config).toBeNull();
    expect(() => decodeOverview({})).toThrow();
  });
});

describe('person names', () => {
  const id = '1e264e95-aaaa-4000-8000-000000000001';
  it('uses the directory name and falls back to a short id', () => {
    const labels = new Map([[id, { platform_user_id: id, status: 'available', username: '张三' }]]) as never;
    expect(personName(id, labels)).toBe('张三');
    expect(personName(id, new Map())).toBe('未知人员（1e264e95）');
    const deleted = new Map([[id, { platform_user_id: id, status: 'deleted', username: '李四' }]]) as never;
    expect(personName(id, deleted)).toBe('未知人员（1e264e95）');
    expect(personName(null, new Map())).toBe('—');
  });
});
