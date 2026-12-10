import { DataError, type Module, type RecordInput, type RecordModel, type Repository, type RepositoryMutation } from './contracts';
import { initialRecords } from './fixtures';
import { previewFeedback } from './feedback';
import { randomId } from './webcrypto';
export interface StoragePort { getItem(key: string): string | null; setItem(key: string, value: string): void }
// Keep v1 intact: its generic statuses lack the F9 version/provenance fields.
const KEY = 'abp.preview.f9.v2';
export class MockRepository implements Repository {
  private rows: RecordModel[];
  constructor(private storage?: StoragePort, seed = initialRecords()) {
    this.rows = structuredClone(seed);
    const saved = storage?.getItem(KEY);
    if (saved) { try { const parsed: unknown = JSON.parse(saved); if (Array.isArray(parsed) && parsed.every(isRecord)) this.rows = parsed; } catch { /* Invalid local preview data resets to the versioned fixture. */ } }
  }
  private refresh(){const saved=this.storage?.getItem(KEY);if(!saved)return;let parsed:unknown;try{parsed=JSON.parse(saved);}catch{throw new DataError('conflict','预览数据格式已变化，请保留输入并重新加载');}if(!Array.isArray(parsed)||!parsed.every(isRecord))throw new DataError('conflict','预览数据格式已变化，请保留输入并重新加载');this.rows=parsed;}
  async list(module: Module) { this.refresh();return structuredClone(this.rows.filter(row => row.module === module)); }
  async get(module: Module, id: string) { this.refresh();const row = this.rows.find(item => item.id === id && item.module === module); if (!row) throw new DataError('not_found', '记录不存在或已被删除'); return structuredClone(row); }
  async create(module: Module, input: RecordInput) {
    return (await this.commit({updates:[],creates:[{module,id:randomId(),input}]})).created[0];
  }
  async update(record: RecordModel) {
    return (await this.updateMany([record]))[0];
  }
  async updateMany(records: readonly RecordModel[]): Promise<RecordModel[]> {
    return (await this.commit({updates:records,creates:[]})).updated;
  }
  async commit(mutation:RepositoryMutation){
    if(this.storage&&typeof navigator!=='undefined'&&navigator.locks)return navigator.locks.request(KEY,async()=>this.commitLocked(mutation));
    return this.commitLocked(mutation);
  }
  private commitLocked({updates:records,creates,checks=[]}:RepositoryMutation){
    this.refresh();
    for(const check of checks){
      const current=this.rows.find(row=>row.module===check.module&&row.id===check.id);
      if(!current||current.revision!==check.revision)throw new DataError('conflict','提交前置对象的修订已变化或不存在，请重新检查并确认');
    }
    const keys=new Set<string>();
    for(const record of records){
      const key=record.module+':'+record.id;
      if(keys.has(key)) throw new DataError('validation','同一次发布不能重复修改一个对象');
      keys.add(key);
      const previous=this.rows.find(row=>row.module===record.module&&row.id===record.id);
      if(!previous) throw new DataError('not_found','记录不存在或已被删除');
      if(previous.revision!==record.revision){previewFeedback.show({kind:'conflict',attempted:structuredClone(record),latest:structuredClone(previous)});throw new DataError('conflict','记录已被修改，基础修订过期，请刷新后重新确认');}
    }
    const created:RecordModel[]=creates.map(({module,id,input})=>{
      const key=module+':'+id;
      if(!id||keys.has(key)||this.rows.some(row=>row.id===id))throw new DataError('conflict','创建对象的稳定 ID 已存在');
      keys.add(key);return {...structuredClone(input),module,id,status:input.status??'Draft',links:input.links??[],source:'mock',revision:1,updatedAt:new Date().toISOString()};
    });
    const updated=records.map(record=>({...structuredClone(record),revision:record.revision+1,updatedAt:new Date().toISOString()}));
    const next=[...this.rows.map(row=>updated.find(item=>item.module===row.module&&item.id===row.id)??row),...created];
    this.storage?.setItem(KEY,JSON.stringify(next));
    this.rows=next;
    return structuredClone({updated,created});
  }
  async remove(record: RecordModel) {
    if(this.storage&&typeof navigator!=='undefined'&&navigator.locks)return navigator.locks.request(KEY,()=>this.removeLocked(record));
    return this.removeLocked(record);
  }
  private removeLocked(record:RecordModel){
    this.refresh();const current=this.rows.find(row=>row.module===record.module&&row.id===record.id);
    if(!current)throw new DataError('not_found','记录不存在或已被删除');
    if(current.revision!==record.revision)throw new DataError('conflict','删除基础修订已变化');
    const next=this.rows.filter(row=>row.id!==record.id);this.storage?.setItem(KEY,JSON.stringify(next));this.rows=next;
  }
}
function isRecord(value: unknown): value is RecordModel {
  if (!value || typeof value !== 'object') return false;
  const row = value as Partial<RecordModel>;
  return typeof row.id === 'string' && typeof row.module === 'string' && typeof row.name === 'string' && typeof row.status === 'string' && typeof row.revision === 'number' && typeof row.description === 'string' && !!row.fields && typeof row.fields === 'object' && Array.isArray(row.links) && row.source === 'mock';
}
