import { DataError, type Module, type RecordInput, type RecordModel, type Repository } from './contracts';
type FetchPort = typeof fetch;
/** The only fetch boundary. It sends only fields accepted by existing S1 contracts. */
export class HttpRepository implements Repository {
  constructor(private base = '/api', private transport: FetchPort = (input,init)=>fetch(input,init)) {}
  async request(path: string, method = 'GET', body?: unknown): Promise<unknown> {
    let response: Response;
    try { response = await this.transport(this.base + '/v1' + path, { method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, ...(body === undefined ? {} : { body: JSON.stringify(body) }), signal: AbortSignal.timeout(15000) }); }
    catch { throw new DataError('network', '连接失败，请检查服务后重试'); }
    if (!response.ok) throw new DataError(response.status === 409 ? 'conflict' : response.status === 403 || response.status === 401 ? 'permission' : response.status === 404 ? 'not_found' : 'validation', '服务请求失败（' + response.status + '）');
    return response.status === 204 ? undefined : response.json();
  }
  async list(module: Module): Promise<RecordModel[]> { throw new DataError('unsupported', module + ' 列表读取尚未提供 API Contract；完整预览请使用 Mock/Hybrid'); }
  async get(module: Module, id: string): Promise<RecordModel> { throw new DataError('unsupported', module + '/' + id + ' 详情读取尚未提供 API Contract'); }
  async create(module: Module, input: RecordInput): Promise<RecordModel> {
    const f = input.fields; let path: string; let body: unknown;
    switch (module) {
      case 'users': if (input.name || input.description || Object.keys(f).length) throw new DataError('unsupported', '用户资料保存尚未提供 API Contract'); path = '/platform-users'; break;
      case 'providers': path = '/identity-providers'; body = { name: input.name, issuer: f.issuer }; break;
      case 'organizations': path = '/organizations'; body = { name: input.name, code: f.code }; break;
      case 'units': path = '/organizations/' + encodeURIComponent(String(f.organization_id)) + '/units'; body = { name: input.name, code: f.code, parent_id: f.parent_id || null, sort_order: Number(f.sort_order ?? 0) }; break;
      case 'bindings': path = '/platform-users/' + encodeURIComponent(String(f.platform_user_id)) + '/identity-bindings'; body = { issuer: f.issuer, subject: f.subject }; break;
      case 'memberships': path = '/organization-memberships'; body = { platform_user_id: f.platform_user_id, organization_unit_id: f.organization_unit_id, membership_type: f.membership_type, is_primary: Boolean(f.is_primary) }; break;
      default: throw new DataError('unsupported', '该模块尚未提供 API Contract');
    }
    return adapt(module, await this.request(path, 'POST', body));
  }
  async update(record: RecordModel): Promise<RecordModel> { throw new DataError('unsupported', record.module + ' 通用编辑不属于现有 API Contract，请使用明确的生命周期操作'); }
  async updateMany(records: readonly RecordModel[]): Promise<RecordModel[]> { throw new DataError('unsupported',records.length+' 项多资源发布尚无 API Contract'); }
  async commit():Promise<{updated:RecordModel[];created:RecordModel[]}>{throw new DataError('unsupported','原子业务提交尚无 API Contract');}
  async lifecycle(module: 'users' | 'organizations' | 'units', id: string, status: string) {
    const path = module === 'users' ? '/platform-users/' : module === 'organizations' ? '/organizations/' : '/organization-units/';
    return adapt(module, await this.request(path + encodeURIComponent(id) + (module === 'units' ? '/lifecycle' : ''), 'PATCH', { status }));
  }
  async moveUnit(id: string, parentId: string | null) { return adapt('units', await this.request('/organization-units/' + encodeURIComponent(id) + '/parent', 'PATCH', { parent_id: parentId })); }
  async memberships(userId: string) { const result = await this.request('/platform-users/' + encodeURIComponent(userId) + '/organization-memberships'); if (!Array.isArray(result)) throw new DataError('validation', '服务返回的成员关系格式无效'); return result.map(row => adapt('memberships', row)); }
  async hierarchy(id: string, query: 'path' | 'ancestors' | 'descendants') { const result = await this.request('/organization-units/' + encodeURIComponent(id) + '/' + query); if (!Array.isArray(result)) throw new DataError('validation', '组织路径格式无效'); return result.map(row => adapt('units', row)); }
  async resolve(issuer: string, subject: string) { return this.request('/identity-resolutions', 'POST', { iss: issuer, sub: subject }); }
  async externalBinding(source:string,externalId:string,targetId:string,unit:boolean){return this.request('/external-organization-bindings','POST',{source,external_id:externalId,...(unit?{organization_unit_id:targetId}:{organization_id:targetId})});}
  async removeById(module:'bindings'|'units',id:string){await this.request((module==='bindings'?'/identity-bindings/':'/organization-units/')+encodeURIComponent(id),'DELETE');}
  async remove(record: RecordModel) { if (record.module !== 'bindings' && record.module !== 'units') throw new DataError('unsupported', '该资源不支持物理删除'); await this.removeById(record.module,record.id); }
}
function adapt(module: Module, value: unknown): RecordModel {
  if (!value || typeof value !== 'object' || !('id' in value) || typeof value.id !== 'string' || !('status' in value) || typeof value.status !== 'string') throw new DataError('validation', '服务返回的数据格式无效');
  const fields: RecordModel['fields'] = {};
  for (const [key, field] of Object.entries(value)) if (typeof field === 'string' || typeof field === 'number' || typeof field === 'boolean') fields[key] = field;
  return { id: value.id, module, name: typeof fields.name === 'string' ? fields.name : value.id, status: value.status, description: '', revision: 0, updatedAt: String(fields.updated_at ?? fields.created_at ?? ''), source: 'api', fields, links: [] };
}
