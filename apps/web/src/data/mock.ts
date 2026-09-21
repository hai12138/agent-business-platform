import { DataError, type Module, type RecordInput, type RecordModel, type Repository } from './contracts';
import { initialRecords } from './fixtures';
export interface StoragePort { getItem(key: string): string | null; setItem(key: string, value: string): void }
const KEY = 'abp.preview.v1';
export class MockRepository implements Repository {
  private rows: RecordModel[];
  constructor(private storage?: StoragePort, seed = initialRecords()) {
    this.rows = structuredClone(seed);
    const saved = storage?.getItem(KEY);
    if (saved) { try { const parsed: unknown = JSON.parse(saved); if (Array.isArray(parsed) && parsed.every(isRecord)) this.rows = parsed; } catch { /* Invalid local preview data resets to the versioned fixture. */ } }
  }
  private persist() { this.storage?.setItem(KEY, JSON.stringify(this.rows)); }
  async list(module: Module) { return structuredClone(this.rows.filter(row => row.module === module)); }
  async get(module: Module, id: string) { const row = this.rows.find(item => item.id === id && item.module === module); if (!row) throw new DataError('not_found', '记录不存在或已被删除'); return structuredClone(row); }
  async create(module: Module, input: RecordInput) {
    const row: RecordModel = { ...structuredClone(input), id: crypto.randomUUID(), module, status: input.status ?? 'Draft', links: input.links ?? [], revision: 1, updatedAt: new Date().toISOString(), source: 'mock' };
    this.rows.push(row); this.persist(); return structuredClone(row);
  }
  async update(record: RecordModel) {
    const previous = this.rows.find(row => row.module === record.module && row.id === record.id);
    if (!previous) throw new DataError('not_found', '记录不存在或已被删除');
    if (previous.revision !== record.revision) throw new DataError('conflict', '记录已被修改，请刷新后重新确认');
    const row = { ...structuredClone(record), revision: record.revision + 1, updatedAt: new Date().toISOString() };
    this.rows = this.rows.map(item => item.id === row.id ? row : item); this.persist(); return structuredClone(row);
  }
  async remove(record: RecordModel) { await this.get(record.module, record.id); this.rows = this.rows.filter(row => row.id !== record.id); this.persist(); }
}
function isRecord(value: unknown): value is RecordModel {
  if (!value || typeof value !== 'object') return false;
  const row = value as Partial<RecordModel>;
  return typeof row.id === 'string' && typeof row.module === 'string' && typeof row.name === 'string' && typeof row.status === 'string' && typeof row.revision === 'number' && typeof row.description === 'string' && !!row.fields && typeof row.fields === 'object' && Array.isArray(row.links) && row.source === 'mock';
}
