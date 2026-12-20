import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

/** 资料库 and 数据表 (CR-DATA-SPACES-20261221): console management and the conversation proposal card. */
export interface Port { request(path: string, method?: string, body?: unknown): Promise<unknown> }
const http = new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api');

export type FieldType = 'text' | 'integer' | 'decimal' | 'boolean' | 'date' | 'datetime' | 'enum';
export type DataAccess = 'read' | 'write' | 'build';
export const fieldTypes: { value: FieldType; label: string }[] = [
  { value: 'text', label: '文本' }, { value: 'integer', label: '整数' }, { value: 'decimal', label: '小数' }, { value: 'boolean', label: '是/否' },
  { value: 'date', label: '日期' }, { value: 'datetime', label: '时间' }, { value: 'enum', label: '枚举' },
];
export const accessLabels: Record<DataAccess, string> = { read: '只读', write: '可增改记录', build: '可建表' };
export interface TableField { key: string; label: string; type: FieldType; enumValues: string[]; required: boolean; description: string; active: boolean }
export interface FieldDraft { key?: string; label: string; type: FieldType; enumValues: string[]; required: boolean; description: string; active: boolean }
export interface DataSpace { id: string; name: string; description: string; tableCount: number; archived: boolean; updatedAt: string; tables: DataTable[] }
export interface DataTable {
  id: string; spaceId: string; name: string; description: string; revision: number; createdVia: string; fields: TableField[]; identity: string[];
  rowCount?: number; linked: boolean; link: Record<string, unknown> | null; archived: boolean; updatedAt: string; revisions: { revision: number; changedAt: string; via: string }[];
}
export interface LinkWrite { enabled: boolean; create?: { method: string; path: string }; update?: { method: string; path: string } }
export interface DataRow { id: string; version: number; state: 'active' | 'inactive'; values: Record<string, unknown>; updatedAt: string }
export interface RowsPage { total: number; rows: DataRow[] }
export interface HistoryEntry { rowId: string; version: number; state: string; via: string; changedAt: string; values: Record<string, unknown> }
export interface ImportResult { inserted: number; updated: number; failed: number; failures: { row: number; reason: string }[]; ignoredColumns: string[]; table?: DataTable }
export interface ProposalChange { op: 'insert' | 'update' | 'deactivate'; values?: Record<string, unknown>; before?: Record<string, unknown> }
export interface DataProposal {
  id: string; state: 'proposed' | 'confirmed' | 'declined' | 'failed' | 'unknown'; kind: 'create_table' | 'add_fields' | 'rows';
  spaceName: string; tableName: string; error: string | null; changes: ProposalChange[]; fields: { label: string; type: string; required?: boolean; enum_values?: string[] }[];
  identity: string[]; description: string;
}
export interface TableQueryInput { filters?: { field: string; op: string; value?: unknown }[]; search?: string; sort?: { field: string; desc?: boolean }[]; limit?: number; offset?: number; include_inactive?: boolean }

const invalid = (what: string) => new DataError('validation', what + '的响应不符合约定');
const record = (value: unknown, what: string): Record<string, unknown> => { if (!value || typeof value !== 'object' || Array.isArray(value)) throw invalid(what); return value as Record<string, unknown>; };
const text = (value: unknown, what: string): string => { if (typeof value !== 'string') throw invalid(what); return value; };
const types = fieldTypes.map(t => t.value);

export function decodeField(value: unknown): TableField {
  const row = record(value, '字段');
  if (!types.includes(row.type as FieldType)) throw invalid('字段');
  return {
    key: text(row.key, '字段'), label: text(row.label, '字段'), type: row.type as FieldType,
    enumValues: Array.isArray(row.enum_values) ? row.enum_values.map(String) : [], required: row.required === true,
    description: typeof row.description === 'string' ? row.description : '', active: row.active !== false,
  };
}

export function decodeTable(value: unknown): DataTable {
  const row = record(value, '数据表');
  if (!Array.isArray(row.fields) || !Number.isSafeInteger(row.revision)) throw invalid('数据表');
  return {
    id: platformId(row.id), spaceId: platformId(row.space_id), name: text(row.name, '数据表'), description: typeof row.description === 'string' ? row.description : '',
    revision: Number(row.revision), createdVia: String(row.created_via ?? 'console'), fields: row.fields.map(decodeField),
    identity: Array.isArray(row.identity) ? row.identity.map(String) : [], rowCount: typeof row.row_count === 'number' ? row.row_count : undefined,
    linked: !!row.link, link: row.link && typeof row.link === 'object' ? row.link as Record<string, unknown> : null, archived: row.archived === true,
    updatedAt: String(row.updated_at ?? ''),
    revisions: Array.isArray(row.revisions) ? row.revisions.map(r => { const v = record(r, '修订'); return { revision: Number(v.revision), changedAt: String(v.changed_at), via: String(v.via) }; }) : [],
  };
}

export function decodeSpace(value: unknown): DataSpace {
  const row = record(value, '资料库');
  return {
    id: platformId(row.id), name: text(row.name, '资料库'), description: typeof row.description === 'string' ? row.description : '',
    tableCount: typeof row.table_count === 'number' ? row.table_count : Array.isArray(row.tables) ? row.tables.length : 0,
    archived: row.archived === true, updatedAt: String(row.updated_at ?? ''), tables: Array.isArray(row.tables) ? row.tables.map(decodeTable) : [],
  };
}

const decodeRow = (value: unknown): DataRow => {
  const row = record(value, '记录');
  return { id: platformId(row.id), version: Number(row.version), state: row.state === 'inactive' ? 'inactive' : 'active', values: record(row.values, '记录'), updatedAt: String(row.updated_at ?? '') };
};

export function decodeProposal(value: unknown): DataProposal {
  const row = record(value, '提议');
  const states = ['proposed', 'confirmed', 'declined', 'failed', 'unknown'];
  const kinds = ['create_table', 'add_fields', 'rows'];
  if (!states.includes(row.state as string) || !kinds.includes(row.kind as string)) throw invalid('提议');
  return {
    id: platformId(row.id), state: row.state as DataProposal['state'], kind: row.kind as DataProposal['kind'],
    spaceName: String(row.space_name ?? ''), tableName: String(row.table_name ?? ''), error: typeof row.error === 'string' ? row.error : null,
    changes: Array.isArray(row.changes) ? row.changes.map(c => { const v = record(c, '提议'); return { op: v.op as ProposalChange['op'], values: v.values as Record<string, unknown> | undefined, before: v.before as Record<string, unknown> | undefined }; }) : [],
    fields: Array.isArray(row.fields) ? row.fields.map(f => record(f, '提议') as DataProposal['fields'][number]) : [],
    identity: Array.isArray(row.identity) ? row.identity.map(String) : [], description: typeof row.description === 'string' ? row.description : '',
  };
}

const fieldBody = (f: FieldDraft) => ({ ...(f.key ? { key: f.key } : {}), label: f.label.trim(), type: f.type, enum_values: f.type === 'enum' ? f.enumValues : [], required: f.required, description: f.description, ...(f.key ? { active: f.active } : {}) });

export class DataSpaceClient {
  constructor(private readonly port: Port = http) {}
  async spaces(): Promise<DataSpace[]> { const rows = await this.port.request('/data-spaces'); if (!Array.isArray(rows)) throw invalid('资料库'); return rows.map(decodeSpace); }
  async space(id: string) { return decodeSpace(await this.port.request('/data-spaces/' + platformId(id))); }
  async createSpace(name: string, description: string) { return decodeSpace(await this.port.request('/data-spaces', 'POST', { name, description })); }
  async updateSpace(id: string, name: string, description: string) { return decodeSpace(await this.port.request('/data-spaces/' + platformId(id), 'PUT', { name, description })); }
  async archiveSpace(id: string) { return decodeSpace(await this.port.request('/data-spaces/' + platformId(id) + '/archive', 'POST', {})); }
  async createTable(spaceId: string, name: string, description: string, fields: FieldDraft[], identity: string[]) {
    return decodeTable(await this.port.request('/data-spaces/' + platformId(spaceId) + '/tables', 'POST', { name, description, fields: fields.map(f => ({ label: f.label.trim(), type: f.type, enum_values: f.type === 'enum' ? f.enumValues : [], required: f.required, description: f.description })), identity }));
  }
  async createTableFromFile(spaceId: string, fileName: string, contentBase64: string, name?: string): Promise<ImportResult> {
    return decodeImport(await this.port.request('/data-spaces/' + platformId(spaceId) + '/tables/import', 'POST', { file_name: fileName, content_base64: contentBase64, ...(name ? { name } : {}) }));
  }
  async table(id: string) { return decodeTable(await this.port.request('/data-tables/' + platformId(id))); }
  async linkTable(spaceId: string, datasetId: string, name: string | undefined, write: LinkWrite | null) {
    return decodeTable(await this.port.request('/data-spaces/' + platformId(spaceId) + '/tables/link', 'POST', { dataset_id: platformId(datasetId), ...(name ? { name } : {}), write }));
  }
  async setLinkWrite(id: string, write: LinkWrite | null) { return decodeTable(await this.port.request('/data-tables/' + platformId(id) + '/link', 'PUT', { write })); }
  async updateTable(id: string, expectedRevision: number, name: string, description: string, fields: FieldDraft[], identity: string[]) {
    return decodeTable(await this.port.request('/data-tables/' + platformId(id), 'PUT', { expected_revision: expectedRevision, name, description, fields: fields.map(fieldBody), identity }));
  }
  async archiveTable(id: string) { return decodeTable(await this.port.request('/data-tables/' + platformId(id) + '/archive', 'POST', {})); }
  async rows(id: string, query: TableQueryInput): Promise<RowsPage> {
    const value = record(await this.port.request('/data-tables/' + platformId(id) + '/rows/query', 'POST', query), '记录');
    if (!Array.isArray(value.rows)) throw invalid('记录');
    return { total: Number(value.total ?? 0), rows: value.rows.map(decodeRow) };
  }
  async addRow(id: string, values: Record<string, unknown>) { return decodeRow(await this.port.request('/data-tables/' + platformId(id) + '/rows', 'POST', { values })); }
  async updateRow(id: string, rowId: string, version: number, values?: Record<string, unknown>, state?: 'active' | 'inactive') {
    return decodeRow(await this.port.request('/data-tables/' + platformId(id) + '/rows/' + platformId(rowId), 'PUT', { version, ...(values ? { values } : {}), ...(state ? { state } : {}) }));
  }
  async importRows(id: string, fileName: string, contentBase64: string, mode: 'append' | 'upsert'): Promise<ImportResult> {
    return decodeImport(await this.port.request('/data-tables/' + platformId(id) + '/import', 'POST', { file_name: fileName, content_base64: contentBase64, mode }));
  }
  async history(id: string, rowId?: string): Promise<HistoryEntry[]> {
    const rows = await this.port.request('/data-tables/' + platformId(id) + '/history' + (rowId ? '?row=' + platformId(rowId) : ''));
    if (!Array.isArray(rows)) throw invalid('变更历史');
    return rows.map(r => { const v = record(r, '变更历史'); return { rowId: String(v.row_id), version: Number(v.version), state: String(v.state), via: String(v.via), changedAt: String(v.changed_at), values: record(v.values, '变更历史') }; });
  }
  async proposal(id: string) { return decodeProposal(await this.port.request('/data-proposals/' + platformId(id))); }
  async confirm(id: string) { return decodeProposal(await this.port.request('/data-proposals/' + platformId(id) + '/confirm', 'POST', {})); }
  async decline(id: string) { return decodeProposal(await this.port.request('/data-proposals/' + platformId(id) + '/decline', 'POST', {})); }
}

function decodeImport(value: unknown): ImportResult {
  const row = record(value, '导入结果');
  return {
    inserted: Number(row.inserted ?? 0), updated: Number(row.updated ?? 0), failed: Number(row.failed ?? 0),
    failures: Array.isArray(row.failures) ? row.failures.map(f => { const v = record(f, '导入结果'); return { row: Number(v.row), reason: String(v.reason) }; }) : [],
    ignoredColumns: Array.isArray(row.ignored_columns) ? row.ignored_columns.map(String) : [], ...(row.table ? { table: decodeTable(row.table) } : {}),
  };
}

export const viaLabels: Record<string, string> = { console: '后台', conversation: '对话', import: '导入', external: '外部' };
export const stateLabels: Record<DataProposal['state'], string> = { proposed: '等待你确认', confirmed: '已保存', declined: '已放弃', failed: '未能保存', unknown: '结果未知，请到数据源核对' };
export const opLabels: Record<ProposalChange['op'], string> = { insert: '新增', update: '修改', deactivate: '停用' };

export function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? '是' : '否';
  return String(value);
}

/** Base64 of a picked file, for the JSON import body (the server limit is 700 KB). */
export async function fileBase64(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

export const IMPORT_MAX_BYTES = 700 * 1024;

/** What the conversation shows for a data_table_query result (rows or grouped figures). */
export interface QueryCardData { table: string; kind: 'rows' | 'aggregate'; columns: string[]; rows: Record<string, unknown>[]; total?: number; note?: string }
export function queryCardData(result: unknown): QueryCardData | null {
  if (!result || typeof result !== 'object') return null;
  const row = result as Record<string, unknown>;
  if (typeof row.table !== 'string' || !Array.isArray(row.columns) || !Array.isArray(row.rows)) return null;
  return { table: row.table, kind: row.kind === 'aggregate' ? 'aggregate' : 'rows', columns: row.columns.map(String), rows: row.rows as Record<string, unknown>[], total: typeof row.total === 'number' ? row.total : undefined, note: typeof row.note === 'string' ? row.note : undefined };
}

const toolErrors: Record<string, string> = {
  data_table_unknown: '没有找到这张数据表', data_table_ambiguous: '有同名的数据表', data_space_access_denied: '没有这个资料库的相应权限',
  data_row_duplicate: '已有相同唯一标识的记录', data_row_not_found: '没有找到要修改的记录', data_row_ambiguous: '匹配到多条记录',
  value_invalid: '字段取值不符合类型', value_required: '必填字段没有填写', field_unknown: '没有这个字段', data_table_name_taken: '已有同名数据表',
  session_tool_input_invalid: '智能体给出的内容不符合要求',
};
export function dataToolError(code: string | null | undefined): string {
  if (!code) return '操作未完成';
  const [head, ...rest] = code.split(':');
  return (toolErrors[head] ?? '操作未完成：' + head) + (rest.length ? '（' + rest.join(':') + '）' : '');
}

const typeHints: Record<FieldType, string> = { text: '文本', integer: '整数', decimal: '数字，可带小数', boolean: '是 或 否', date: '日期 YYYY-MM-DD', datetime: '日期和时间', enum: '从可选值中选择' };
export const fieldBodyLabel = (type: FieldType) => typeHints[type];

/** Values a form field referencing a data table may take (GET /data-tables/{id}/options). */
export async function referenceOptions(tableId: string, field: string, search: string, port: Port = http): Promise<string[]> {
  const rows = await port.request('/data-tables/' + platformId(tableId) + '/options?field=' + encodeURIComponent(field) + '&q=' + encodeURIComponent(search.slice(0, 60)));
  return Array.isArray(rows) ? rows.filter((v): v is string => typeof v === 'string') : [];
}
