import { DataError, type DataMode, type Module, type RecordInput, type RecordModel, type Repository } from './contracts';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
export class PlatformService {
  constructor(readonly mock: Repository, readonly http: HttpRepository, readonly mode: DataMode = 'mock', readonly overrides: Partial<Record<Module, DataMode>> = {}) {}
  modeFor(module: Module) { return this.overrides[module] ?? this.mode; }
  apiCreate(module: Module, input: RecordInput) { return this.http.create(module,input); }
  apiLifecycle(module: 'users'|'organizations'|'units', id: string, status: string) { return this.http.lifecycle(module,id,status); }
  apiMemberships(userId: string) { return this.http.memberships(userId); }
  apiResolve(issuer: string, subject: string) { return this.http.resolve(issuer,subject); }
  apiHierarchy(id: string) { return this.http.hierarchy(id,'descendants'); }
  private repository(module: Module) { return this.modeFor(module) === 'api' ? this.http : this.mock; }
  list(module: Module) { return this.repository(module).list(module); }
  get(module: Module, id: string) { return this.repository(module).get(module, id); }
  async create(module: Module, input: RecordInput) {
    if (!input.name.trim()) throw new DataError('validation', '请填写名称');
    await this.validate(module, input);
    return this.repository(module).create(module, input);
  }
  async save(record: RecordModel) {
    const previous = await this.repository(record.module).get(record.module,record.id);
    if (previous.status === 'Published' || record.status === 'Published') throw new DataError('conflict', '已发布版本不可修改，请先创建新的修订草稿');
    await this.validate(record.module, record, record.id);
    return this.repository(record.module).update(record);
  }
  async setStatus(record: RecordModel, status: string) {
    if (record.status === 'Published') throw new DataError('conflict','已发布版本不可修改，请创建新修订');
    if (record.source === 'api') { if (record.module !== 'users' && record.module !== 'organizations' && record.module !== 'units') throw new DataError('unsupported', '该资源生命周期尚未提供 API'); return this.http.lifecycle(record.module, record.id, status); }
    return this.mock.update({ ...record, status });
  }
  async remove(record: RecordModel) {
    if (record.source === 'api') return this.http.remove(record);
    const referencedModules: Module[] = ['units','memberships','bindings','agents','businesses','capabilities','deployments','channels'];
    for (const module of referencedModules) {
      const rows = await this.mock.list(module);
      if (rows.some(row => row.id !== record.id && (row.links.includes(record.id) || Object.values(row.fields).includes(record.id)))) throw new DataError('conflict', '该资源仍被引用，请先查看依赖影响并选择停用');
    }
    return this.mock.remove(record);
  }
  async revise(record: RecordModel) { return this.mock.create(record.module, { name: record.name, description: record.description, status: 'Draft', fields: { ...record.fields, derived_from: record.id, version: String(record.fields.version ?? '1.0.0') + '-draft' }, links: record.links }); }
  async publish(record: RecordModel) {
    if (record.status === 'Published') throw new DataError('conflict', '版本已发布');
    if (record.module === 'businesses' && record.fields.readiness !== 'Ready') throw new DataError('conflict', 'Readiness 未达到 Ready，请确认角色与必要依赖');
    if (record.module === 'agents') { const caps = await this.list('capabilities'); const selected=caps.filter(cap=>record.links.includes(cap.id)); if (!selected.length) throw new DataError('conflict', '请装配至少一个 Published Business Capability'); if (selected.some(cap=>cap.status!=='Published')) throw new DataError('conflict', '只能装配已发布业务能力'); }
    return this.repository(record.module).update({ ...record, status: 'Published', fields: { ...record.fields, version: String(record.fields.version ?? '1.0.0').replace('-draft',''), published_at: new Date().toISOString() } });
  }
  async audit(action: string, target: string) { return this.mock.create('audit', { name: action, description: '预览操作记录', status: 'success', fields: { actor: '当前预览用户', target, event: action }, links: [] }); }
  private async validate(module: Module, input: RecordInput, id?: string) {
    if (this.modeFor(module) === 'api') return;
    if (module === 'policies') {
      const models = await this.list('models');
      for (const [key,type] of [['chat','Chat'],['embedding','Embedding']]) if(!models.some(model=>model.id===input.fields[key]&&model.fields.type===type&&model.status==='enabled')) throw new DataError('validation','请选择已启用的对应类型模型');
      if(Number(input.fields.budget)<0 || !Number.isFinite(Number(input.fields.budget)) || Number(input.fields.timeout)<1 || Number(input.fields.timeout)>300) throw new DataError('validation','额度或超时无效');
    }
    if (module === 'users' && input.fields.phone && !/^\d{7,15}$/.test(String(input.fields.phone))) throw new DataError('validation', '手机号必须为 7–15 位数字');
    if (module === 'models' || module === 'data-sources') { const ref = input.fields.credential_ref; if (ref && !String(ref).startsWith('credential://')) throw new DataError('validation', '仅接受 credential:// 凭据引用'); }
    if (module === 'units') {
      const units = await this.mock.list('units'); const organization = await this.mock.get('organizations', String(input.fields.organization_id));
      if (organization.status !== 'enabled') throw new DataError('conflict', '组织已停用');
      let parent = String(input.fields.parent_id ?? ''); const seen = new Set<string>(id ? [id] : []);
      while (parent) { if (seen.has(parent)) throw new DataError('conflict', '不能形成组织循环引用'); seen.add(parent); const unit = units.find(row => row.id === parent); if (!unit || unit.fields.organization_id !== input.fields.organization_id) throw new DataError('validation', '父节点必须属于同一组织'); parent = String(unit.fields.parent_id ?? ''); }
    }
    if (module === 'memberships') {
      const user = await this.mock.get('users', String(input.fields.platform_user_id)); if (user.fields.principal_kind !== 'human') throw new DataError('validation', '成员关系只接受 Platform User');
      const unit = await this.mock.get('units', String(input.fields.organization_unit_id)); const org = await this.mock.get('organizations', String(unit.fields.organization_id));
      if (unit.status !== 'enabled' || org.status !== 'enabled') throw new DataError('conflict', '停用的组织不接受新成员');
      const memberships = await this.mock.list('memberships');
      if (memberships.some(row => row.id !== id && row.status === 'active' && row.fields.platform_user_id === user.id && (row.fields.organization_unit_id === unit.id || (row.fields.is_primary && input.fields.is_primary)))) throw new DataError('conflict', '成员关系已存在或已有主归属');
    }
    if (module === 'bindings') {
      await this.mock.get('users', String(input.fields.platform_user_id));
      const providers = await this.mock.list('providers'); if (!providers.some(row => row.fields.issuer === input.fields.issuer)) throw new DataError('validation', '请先注册对应 issuer 的 Identity Provider');
      const bindings = await this.mock.list('bindings'); if (bindings.some(row => row.id !== id && row.status === 'active' && row.fields.issuer === input.fields.issuer && row.fields.subject === input.fields.subject)) throw new DataError('conflict', '同一 issuer + subject 已绑定');
    }
  }
}
function readMode(value: string | undefined): DataMode { return value === 'api' || value === 'hybrid' ? value : 'mock'; }
const overrides: Partial<Record<Module, DataMode>> = {};
for (const [key, value] of Object.entries(import.meta.env)) if (key.startsWith('VITE_MODE_') && typeof value === 'string') overrides[key.slice(10).toLowerCase().replaceAll('_','-') as Module] = readMode(value);
export const platform = new PlatformService(new MockRepository(typeof window === 'undefined' ? undefined : window.localStorage), new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api'), readMode(import.meta.env.VITE_DATA_MODE), overrides);
