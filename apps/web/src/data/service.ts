import { DataError, type DataMode, type Module, type RecordInput, type RecordModel, type Repository } from './contracts';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
export class PlatformService {
  private generationQueue: Promise<void> = Promise.resolve();
  constructor(readonly mock: Repository, readonly http: HttpRepository, readonly mode: DataMode = 'mock', readonly overrides: Partial<Record<Module, DataMode>> = {}) {}
  modeFor(module: Module) { return this.overrides[module] ?? this.mode; }
  apiCreate(module: Module, input: RecordInput) { return this.http.create(module,input); }
  apiLifecycle(module: 'users'|'organizations'|'units', id: string, status: string) { return this.http.lifecycle(module,id,status); }
  apiMemberships(userId: string) { return this.http.memberships(userId); }
  apiResolve(issuer: string, subject: string) { return this.http.resolve(issuer,subject); }
  apiHierarchy(id: string, query: 'path'|'ancestors'|'descendants'='descendants') { return this.http.hierarchy(id,query); }
  apiMoveUnit(id: string,parentId:string|null){return this.http.moveUnit(id,parentId);}
  apiRemove(module:'bindings'|'units',id:string){return this.http.removeById(module,id);}
  apiExternalBinding(source:string,externalId:string,targetId:string,unit:boolean){return this.http.externalBinding(source,externalId,targetId,unit);}
  private repository(module: Module) { return this.modeFor(module) === 'api' ? this.http : this.mock; }
  list(module: Module) { return this.repository(module).list(module); }
  get(module: Module, id: string) { return this.repository(module).get(module, id); }
  detectRequirements(businessId: string, expectedRevision: number, items: readonly {name: string; description?: string; sourceNode: string; required: boolean}[]): Promise<RecordModel[]> {
    const operation = this.generationQueue.then(async () => {
      if(this.modeFor('businesses')==='api'||this.modeFor('requirements')==='api') throw new DataError('unsupported','业务知识分析尚无 API Contract');
      const business=await this.get('businesses',businessId);
      if(business.revision!==expectedRevision) throw new DataError('conflict','业务基础修订已变化，请重新分析');
      if(business.status!=='Draft') throw new DataError('conflict','知识分析仅对当前业务草稿执行');
      if(items.some(item=>!item.name.trim()||!item.sourceNode.trim())||new Set(items.map(item=>item.sourceNode)).size!==items.length) throw new DataError('validation','分析需求名称和唯一来源节点必填');
      const existing=await this.list('requirements');const result: RecordModel[]=[];
      for(const item of items){
        const found=existing.find(row=>row.fields.business===businessId&&row.fields.source_node===item.sourceNode);
        if(found){result.push(found);continue;}
        result.push(await this.repository('requirements').create('requirements',{name:item.name.trim(),description:item.description??'',status:'Missing Dependency',fields:{business:businessId,source_node:item.sourceNode,required:item.required,origin:'business-analysis',source_revision:expectedRevision,knowledge:'',version:'',generated_at:new Date().toISOString()},links:[businessId]}));
      }
      return result;
    });
    this.generationQueue=operation.then(()=>undefined,()=>undefined);
    return operation;
  }
  async create(module: Module, input: RecordInput) {
    if (module === 'requirements') throw new DataError('permission', '知识需求只能由业务分析或业务变更产生');
    if (input.status === 'Published') throw new DataError('conflict','新记录不能绕过发布校验直接成为已发布版本');
    if (!input.name.trim()) throw new DataError('validation', '请填写名称');
    await this.validate(module, input);
    return this.repository(module).create(module, input);
  }
  async save(record: RecordModel) {
    const previous = await this.repository(record.module).get(record.module,record.id);
    if(record.module==='deployments' && JSON.stringify(record.fields)!==JSON.stringify(previous.fields))throw new DataError('conflict','Deployment 的版本与依赖快照不可修改');
    if (previous.status === 'Published' || record.status === 'Published') throw new DataError('conflict', '已发布版本不可修改，请先创建新的修订草稿');
    await this.validate(record.module, record, record.id);
    return this.repository(record.module).update(record);
  }
  async setStatus(record: RecordModel, status: string) {
    if(this.modeFor(record.module)==='api'&&record.source!=='api')throw new DataError('unsupported','API-only 模式不接受预览记录，请使用真实平台 ID');
    if (record.status === 'Published') throw new DataError('conflict','已发布版本不可修改，请创建新修订');
    if (record.source === 'api') { if (record.module !== 'users' && record.module !== 'organizations' && record.module !== 'units') throw new DataError('unsupported', '该资源生命周期尚未提供 API'); return this.http.lifecycle(record.module, record.id, status); }
    const previous=await this.mock.get(record.module,record.id);
    if(previous.status==='Published'||status==='Published')throw new DataError('conflict','已发布版本不可修改，请使用发布或新修订流程');
    return this.mock.update({ ...previous, revision:record.revision, status });
  }
  async remove(record: RecordModel) {
    if(this.modeFor(record.module)==='api'&&record.source!=='api')throw new DataError('unsupported','API-only 模式不接受预览记录，请使用真实平台 ID');
    if (record.source === 'api') return this.http.remove(record);
    const referencedModules: Module[] = ['units','memberships','bindings','agents','businesses','capabilities','deployments','channels'];
    for (const module of referencedModules) {
      const rows = await this.mock.list(module);
      if (rows.some(row => row.id !== record.id && (row.links.includes(record.id) || Object.values(row.fields).includes(record.id)))) throw new DataError('conflict', '该资源仍被引用，请先查看依赖影响并选择停用');
    }
    return this.mock.remove(record);
  }
  async revise(record: RecordModel) {
    if(record.source==='api'&&record.module==='capabilities')return this.http.integrations.transition(record,'revise');
    const version=String(record.fields.version??'1.0.0');const parts=/^(\d+)\.(\d+)\.(\d+)/.exec(version);
    const next=parts?parts[1]+'.'+parts[2]+'.'+String(Number(parts[3])+1)+'-draft':version+'-revision-'+record.revision;
    return this.repository(record.module).create(record.module,{name:record.name,description:record.description,status:'Draft',fields:{...record.fields,derived_from:record.id,version:next,...(['businesses','agents'].includes(record.module)?{tests_passed:false,production_approved:false,readiness:'Needs Confirmation'}:{})},links:record.links});
  }
  async publish(record: RecordModel) {
    if(record.source==='api'&&record.module==='capabilities')return this.http.integrations.transition(record,'publish');
    const current=await this.get(record.module,record.id);
    if(current.revision!==record.revision)throw new DataError('conflict','发布基础修订已变化，请刷新后确认');
    record=current;
    if (record.status === 'Published') throw new DataError('conflict', '版本已发布');
    if(record.module==='businesses')return (await import('./publication')).publishBusiness(record,this);
    if(record.module==='knowledge'){
      if(!record.fields.index_id || record.fields.verification_confirmed!==true || record.fields.verification_index!==record.fields.index_id) throw new DataError('conflict','当前索引验证尚未人工确认');
      const docs=(await this.list('documents')).filter(doc=>doc.fields.knowledge===record.id);
      if(!docs.length||docs.some(doc=>doc.status!=='已验证'))throw new DataError('conflict','全部文档必须完成解析、索引和检索验证');
    }
    if(record.module==='capabilities'){
      if(record.fields.scope==='business')throw new DataError('conflict','Business Capability 只能随所属 Business 明确发布');
      const provider=await this.get('data-sources',String(record.fields.provider));
      if(provider.status!=='enabled'||!record.fields.input||!record.fields.output)throw new DataError('conflict','能力契约与 Provider Binding 尚未验证');
    }
    if (record.module === 'agents') { const caps = await this.list('capabilities'); const selected=caps.filter(cap=>record.links.includes(cap.id)); if (!selected.length) throw new DataError('conflict', '请装配至少一个 Published Business Capability'); if (selected.some(cap=>cap.status!=='Published'||cap.fields.scope!=='business')) throw new DataError('conflict', '只能装配 Published Business Capability'); }
    if(record.module==='agents'){
      const model=await this.get('models',String(record.fields.model));
      if(model.status!=='enabled'||model.fields.type!=='Chat')throw new DataError('conflict','请绑定启用的 Chat 模型');
      const resources=[...await this.list('capabilities'),...await this.list('knowledge')];
      if(record.links.some(id=>!resources.some(resource=>resource.id===id&&resource.status==='Published')))throw new DataError('conflict','Agent 存在缺失或未发布的依赖');
    }
    return this.repository(record.module).update({ ...record, status: 'Published', fields: { ...record.fields, version: String(record.fields.version ?? '1.0.0').replace('-draft',''), published_at: new Date().toISOString() } });
  }
  async audit(action: string, target: string) { return this.repository('audit').create('audit', { name: action, description: '预览操作记录', status: 'success', fields: { actor: '当前预览用户', target, event: action }, links: [] }); }
  private async validate(module: Module, input: RecordInput, id?: string) {
    if (this.modeFor(module) === 'api') return;
    if (module === 'policies' && input.fields.scope!=='governance') {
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
    if(module==='channels'&&input.fields.deployment){
      const deployment=await this.get('deployments',String(input.fields.deployment));
      if(deployment.status!=='运行中'&&input.status==='enabled')throw new DataError('conflict','渠道必须绑定运行中的 Deployment');
    }
  }
}
function readMode(value: string | undefined): DataMode { return value === 'api' || value === 'hybrid' ? value : 'mock'; }
const overrides: Partial<Record<Module, DataMode>> = {};
for (const [key, value] of Object.entries(import.meta.env)) if (key.startsWith('VITE_MODE_') && typeof value === 'string') overrides[key.slice(10).toLowerCase().replaceAll('_','-') as Module] = readMode(value);
export const platform = new PlatformService(new MockRepository(typeof window === 'undefined' ? undefined : window.localStorage), new HttpRepository(import.meta.env.VITE_API_BASE_URL ?? '/api'), readMode(import.meta.env.VITE_DATA_MODE), overrides);
