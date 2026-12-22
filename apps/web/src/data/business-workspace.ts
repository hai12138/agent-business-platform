import { DataError, type Module, type RecordModel } from './contracts';
import { realBlueprint } from './business-api';
import type { ResourceKind } from './business-modeling-contract';
import { RealBusinessWorkspace } from './business-workspace-real';
import { isAnalystMockDraft,StructuredMockBusinessWorkspace } from './business-structured-mock';
import { PlatformService, platform } from './service';
import {appendReminderXml,projectBpmnXml,workflowXml} from './business';
import { randomId } from './webcrypto';

export interface BusinessField { id: string; name: string; code: string; type: string; required: boolean; sensitive: boolean; nodes: string[]; validation: string; restricted?: boolean; summary?: boolean }
/** Who handles a human step without a business role: the applicant, named people and/or subjects. */
export interface NodeAssignee { applicant?: boolean; userIds: string[]; subjects: import('./subjects').SubjectModel[] }
export interface BusinessNode { id: string; name: string; kind: 'human' | 'action' | 'query' | 'reminder'; roleRef: string; roleConfirmed?:boolean; assignee?: NodeAssignee; capabilityRef: string; mode: 'internal' | 'external' | 'hybrid'; precondition: string; hours?: number }
export interface BlueprintGraph { lanes?:{id:string;label:string;top:number;height:number}[];nodes:{id:string;nodeId?:string;label:string;kind:'task'|'condition'|'terminal'|'group'|'resource';tone:'blue'|'green'|'red'|'amber'|'purple';x:number;y:number;w:number;h:number}[];edges:{id:string;points:[number,number][];label?:string;labelAt?:[number,number];tone?:'red'|'amber';dashed?:boolean}[] }
export interface Blueprint { nodes: BusinessNode[]; fields: BusinessField[]; requiredKnowledge: string[]; extraDependencies: string[]; permission: string; rules: string; sla: string;projections?:Partial<Record<'roles'|'capability'|'data',BlueprintGraph>> }
export interface ReadinessFact { label: string; state: string; detail: string }
export interface BusinessReadiness { dependencies?:import('./business-modeling-contract').Dependency[]; evidenceOrigin?:'authoritative'|'synthetic'; facts: ReadinessFact[]; confirmed: number; total: number; design: boolean; test: boolean; production: boolean }
export interface BusinessCapabilityDeclaration {name:string;code:string;version:string;kind:'Query'|'Action'|'Event';input:string;output:string;permission:string;precondition:string;executionBinding:string}
const draftIdPattern=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Location of the current Active Draft designer. Navigation only: no draft, blueprint, or revision write. */
export function existingDraftDesignerPath(draftId:string){
  if(!draftIdPattern.test(draftId))throw new DataError('validation','请选择已有草稿');
  return '/businesses/'+draftId+'/designer';
}

/** Frontend-only Business workspace commands; no Backend domain contract changes. */
export class BusinessWorkspaceService {
  constructor(private readonly data: PlatformService) {}
  async related(module:Module,businessId?:string):Promise<RecordModel[]> {
    if(this.data.modeFor('businesses')!=='api')return this.data.list(module);
    if(!businessId)return [];
    const repository=this.data.http.businesses;
    if(module==='proposals')return repository.proposals(businessId);
    if(module==='revisions')return repository.history(businessId);
    if(module==='requirements'){
      const record=await repository.get(businessId),ready=await repository.readiness(businessId);
      return realBlueprint(record).requirements.filter(r=>r.kind==='knowledge_asset').map(r=>({
        id:r.id,module:'requirements',source:'api',name:r.description,description:r.description,
        revision:record.revision,updatedAt:record.updatedAt,links:[businessId],
        status:ready.facts.find(f=>f.label==='requirement/'+r.id)?.state??'Needs Confirmation',
        fields:{business:businessId,source_node:r.source_node_id??'business-interview',source_revision:record.revision,origin:r.origin,required:r.mandatory},
      }));
    }
    const kinds:Partial<Record<Module,ResourceKind>>={'business-roles':'business_role',capabilities:'enterprise_capability',knowledge:'knowledge_asset','data-sources':'data_source'};
    const kind=kinds[module];
    if(!kind)throw new DataError('unsupported','该业务上下文尚无真实查询契约');
    return repository.resources(businessId,kind);
  }
  blueprint(record: RecordModel): Blueprint {
    if (typeof record.fields.blueprint === 'string') {
      try { const parsed = JSON.parse(record.fields.blueprint) as Blueprint; if (Array.isArray(parsed.nodes) && Array.isArray(parsed.fields)) return structuredClone(parsed); } catch { /* Legacy drafts keep their user-entered workflow projection. */ }
    }
    return { nodes: String(record.fields.workflow ?? '').split('→').map(name => name.trim()).filter(Boolean).map((name, index) => ({ id: 'node-' + index, name, kind: 'human', roleRef: String(record.fields.role_ref ?? ''), capabilityRef: '', mode: 'internal', precondition: '' })), fields: [], requiredKnowledge: [], extraDependencies: [], permission: '', rules: String(record.fields.rules ?? ''), sla: String(record.fields.sla ?? '') };
  }
  private async editable(record: RecordModel) {
    const current = await this.data.get('businesses', record.id);
    if (current.revision !== record.revision) throw new DataError('conflict', '草稿基础修订已变化，请保留输入并重新确认');
    if (current.status === 'Published') throw new DataError('conflict', '已发布业务版本只读，请创建修订草稿');
    return current;
  }
  async declareCapability(record:RecordModel,declaration:BusinessCapabilityDeclaration,existing?:RecordModel) {
    if(this.data.modeFor('businesses')==='api'||this.data.modeFor('capabilities')==='api')throw new DataError('unsupported','业务能力声明尚无 API 契约');
    await this.editable(record);
    const {enterprise,provider}=await this.validateDeclaration(declaration);
    if(existing&&(existing.status!=='Draft'||existing.fields.scope!=='business'||existing.fields.business!==record.id))throw new DataError('conflict','只能修改当前业务的能力草稿');
    if(existing&&existing.fields.code!==declaration.code)throw new DataError('validation','能力编码固定；编辑契约不能改变能力身份');
    const capabilities=await this.data.list('capabilities');
    if(capabilities.some(cap=>cap.id!==existing?.id&&cap.fields.business===record.id&&cap.fields.code===declaration.code&&cap.fields.version===declaration.version))throw new DataError('conflict','该业务已有相同能力编码与版本');
    const fields={scope:'business',business:record.id,code:declaration.code,version:declaration.version,kind:declaration.kind,input:declaration.input,output:declaration.output,permission:declaration.permission,precondition:declaration.precondition,execution_binding:enterprise.id,provider:provider.id,contract_confirmed:true,source_revision:record.revision+1};
    const links=[record.id,enterprise.id];
    const changedBusiness={...record,fields:{...record.fields,tests_passed:false,production_approved:false,readiness:'Needs Confirmation'}};
    if(existing)return (await this.data.mock.commit({updates:[{...existing,name:declaration.name,fields:{...existing.fields,...fields},links},changedBusiness],creates:[]})).updated[0];
    return (await this.data.mock.commit({updates:[changedBusiness],creates:[{module:'capabilities',id:randomId(),input:{name:declaration.name,description:'由业务明确声明的对外契约',status:'Draft',fields,links}}]})).created[0];
  }
  private async validateDeclaration(declaration:BusinessCapabilityDeclaration) {
    if(Object.values(declaration).some(value=>!value.trim())||!/^[A-Za-z][A-Za-z0-9_.-]*$/.test(declaration.code)||!/^\d+\.\d+\.\d+(?:-draft)?$/.test(declaration.version))throw new DataError('validation','请填写完整且有效的能力名称、编码、版本与契约');
    const enterprise=await this.data.get('capabilities',declaration.executionBinding);
    if(enterprise.status!=='Published'||enterprise.fields.scope!=='enterprise'||enterprise.fields.kind!==declaration.kind)throw new DataError('validation','请选择用途一致的已发布企业能力');
    const provider=await this.data.get('data-sources',String(enterprise.fields.provider));
    if(provider.status!=='enabled')throw new DataError('validation','执行绑定的数据源不可用于新增引用');
    return {enterprise,provider};
  }
  async reviseCapability(source:RecordModel,declaration:BusinessCapabilityDeclaration) {
    if(this.data.modeFor('businesses')==='api'||this.data.modeFor('capabilities')==='api')throw new DataError('unsupported','业务能力声明尚无 API 契约');
    const latest=await this.data.get('businesses',source.id);
    if(latest.status!=='Published'||latest.revision!==source.revision)throw new DataError('conflict','请从固定的已发布业务版本创建修订');
    const {enterprise,provider}=await this.validateDeclaration(declaration);
    const ownerId=randomId(),capabilityId=randomId(),parts=/^(\d+)\.(\d+)\.(\d+)/.exec(String(source.fields.version));
    if(!parts)throw new DataError('validation','来源业务版本无效');
    const version=parts[1]+'.'+parts[2]+'.'+String(Number(parts[3])+1)+'-draft';
    const result=await this.data.mock.commit({updates:[],creates:[
      {module:'businesses',id:ownerId,input:{name:source.name,description:source.description,status:'Draft',fields:{...source.fields,derived_from:source.id,source_revision:source.revision,version,tests_passed:false,production_approved:false,readiness:'Needs Confirmation'},links:source.links}},
      {module:'capabilities',id:capabilityId,input:{name:declaration.name,description:'由已发布业务显式修订的对外契约',status:'Draft',fields:{scope:'business',business:ownerId,code:declaration.code,version:declaration.version,kind:declaration.kind,input:declaration.input,output:declaration.output,permission:declaration.permission,precondition:declaration.precondition,execution_binding:enterprise.id,provider:provider.id,contract_confirmed:true,source_revision:1},links:[ownerId,enterprise.id]}}
    ]});
    return result.created[1];
  }
  async confirmRole(record: RecordModel, nodeId: string, roleId: string) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).bindNode(record,nodeId,roleId,'business_role');
    await this.editable(record);
    const role = await this.data.get('business-roles', roleId);
    if (role.status !== 'enabled') throw new DataError('validation', '请选择已启用的全局业务角色');
    const blueprint = this.blueprint(record), node = blueprint.nodes.find(item => item.id === nodeId);
    if (!node) throw new DataError('not_found', '业务节点不存在');
    node.roleRef = role.id;node.roleConfirmed=true;
    return this.data.save({ ...record, fields: { ...record.fields, blueprint: JSON.stringify(blueprint), role_ref: roleId, role_state: blueprint.nodes.every(item => !!item.roleRef&&item.roleConfirmed===true) ? 'Confirmed' : 'Needs Confirmation', readiness: 'Missing Dependency' } });
  }
  async derive(source: RecordModel, name: string) {
    const blueprint=this.blueprint(source);blueprint.nodes=blueprint.nodes.map(node=>({...node,roleConfirmed:false}));
    return this.data.create('businesses', { name, description: source.description, status: 'Draft', fields: { ...source.fields,blueprint:JSON.stringify(blueprint), version: '0.1.0', derived_from: source.id, source_revision: source.revision, readiness: 'Needs Confirmation', role_state: 'Needs Confirmation', tests_passed: false, production_approved: false }, links: [...source.links] });
  }
  async bindCapability(record: RecordModel, nodeId: string, capabilityId: string) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).bindNode(record,nodeId,capabilityId,'enterprise_capability');
    await this.editable(record);
    const capability = await this.data.get('capabilities', capabilityId);
    if (capability.status !== 'Published' || capability.fields.scope !== 'enterprise') throw new DataError('validation', '只能绑定已发布企业能力');
    const blueprint = this.blueprint(record), node = blueprint.nodes.find(item => item.id === nodeId);
    if (!node) throw new DataError('not_found', '业务节点不存在');
    if ((node.kind === 'action' && capability.fields.kind !== 'Action') || (node.kind === 'query' && capability.fields.kind !== 'Query')) throw new DataError('validation', '能力用途与节点契约不兼容');
    const provider = await this.data.get('data-sources', String(capability.fields.provider));
    if (provider.status !== 'enabled' || !capability.fields.input || !capability.fields.output) throw new DataError('validation', '提供方与输入输出契约尚未验证');
    node.capabilityRef = capability.id;
    return this.data.save({ ...record, links: [...new Set([...record.links, capability.id])], fields: { ...record.fields, blueprint: JSON.stringify(blueprint), readiness: 'Needs Confirmation', tests_passed: false } });
  }
  async saveField(record: RecordModel, field: BusinessField) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).saveField(record,field);
    if(this.data.modeFor('businesses')!=='api'&&isAnalystMockDraft(record))return new StructuredMockBusinessWorkspace(this.data.mock).saveField(record,field);
    await this.editable(record);
    const blueprint = this.blueprint(record);
    if (!field.name.trim() || !/^[A-Za-z][A-Za-z0-9_]*$/.test(field.code) || blueprint.fields.some(item => item.id !== field.id && item.code === field.code)) throw new DataError('validation', '字段名称必填，编码须有效且唯一');
    blueprint.fields = [...blueprint.fields.filter(item => item.id !== field.id), field];
    return this.data.save({ ...record, fields: { ...record.fields, blueprint: JSON.stringify(blueprint), schema: JSON.stringify(blueprint.fields), readiness: 'Needs Confirmation', tests_passed: false } });
  }
  async readiness(record: RecordModel): Promise<BusinessReadiness> {
    if(record.source==='api')return this.data.http.businesses.readiness(record.id);
    const blueprint = this.blueprint(record);
    const [roles, caps, knowledge, requirements] = await Promise.all([this.data.list('business-roles'), this.data.list('capabilities'), this.data.list('knowledge'), this.data.list('requirements')]);
    const roleReady = blueprint.nodes.length > 0 && blueprint.nodes.every(node => node.roleConfirmed===true&&roles.some(role => role.id === node.roleRef && role.status === 'enabled'));
    const capabilityReady = blueprint.nodes.filter(node => node.kind === 'action' || node.kind === 'query').every(node => caps.some(cap => cap.id === node.capabilityRef && cap.status === 'Published' && cap.fields.scope === 'enterprise')) && blueprint.extraDependencies.length === 0;
    const needs = requirements.filter(item => item.fields.business === record.id && item.fields.required !== false);
    const validKnowledge=(item:RecordModel)=>item.status==='Published'&&!!item.fields.version&&(!item.fields.expires_at||Number.isFinite(Date.parse(String(item.fields.expires_at)))&&Date.parse(String(item.fields.expires_at))>=Date.now());
    const knowledgeReady = needs.every(item => item.status === 'Confirmed'&&item.fields.coverage_confirmed===true&&item.fields.validity_confirmed===true&&item.fields.access_confirmed===true&&knowledge.some(asset=>asset.id===item.fields.knowledge&&asset.fields.version===item.fields.version&&validKnowledge(asset))) && blueprint.requiredKnowledge.every(id => knowledge.some(item => item.id === id && validKnowledge(item)));
    const facts: ReadinessFact[] = [
      {label:'流程与业务边界',state:blueprint.nodes.length ? 'Confirmed' : 'Needs Confirmation',detail:blueprint.nodes.length + ' 个流程节点'},
      {label:'全局角色引用',state:roleReady ? 'Confirmed' : 'Needs Confirmation',detail:'逐节点人工确认，不授予用户角色'},
      {label:'Enterprise Capability',state:capabilityReady ? 'Confirmed' : 'Missing Dependency',detail:blueprint.extraDependencies.map(dependency=>dependency==='notification'?'通知':dependency).join('、') || '绑定版本、用途与提供方状态'},
      {label:'Business Required Knowledge',state:knowledgeReady ? (needs.length || blueprint.requiredKnowledge.length ? 'Confirmed' : 'Not Applicable') : 'Missing Dependency',detail:needs.length + ' 项已检测知识需求'},
      {label:'业务规则与权限条件',state:blueprint.rules && blueprint.permission ? 'Confirmed' : 'Needs Confirmation',detail:'规则与授权范围属于本业务'},
      {label:'回归验证',state:record.fields.tests_passed === true ? 'Confirmed' : 'Needs Confirmation',detail:record.fields.synthetic?'合成预览验证：'+String(record.fields.validation_record_id??'fixture')+'；不代表本轮真实执行':'测试事实来自对应版本的验证记录'},
      {label:'生产发布审核',state:record.fields.production_approved === true ? 'Confirmed' : 'Needs Confirmation',detail:record.fields.synthetic?'合成预览审核：'+String(record.fields.publication_review_id??'fixture')+'；不是本轮生产审核':'测试通过不自动获得生产就绪状态'},
    ];
    const design = blueprint.nodes.length > 0 && roleReady && !!blueprint.rules && !!blueprint.permission;
    const test = design && capabilityReady && knowledgeReady;
    return {facts,confirmed:facts.filter(fact=>fact.state==='Confirmed'||fact.state==='Not Applicable').length,total:facts.length,design,test,production:test&&record.fields.tests_passed===true&&record.fields.production_approved===true};
  }
  async saveNode(record:RecordModel,node:BusinessNode) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).saveNode(record,node);
    if(this.data.modeFor('businesses')!=='api'&&isAnalystMockDraft(record))return new StructuredMockBusinessWorkspace(this.data.mock).saveNode(record,node);
    await this.editable(record);const blueprint=this.blueprint(record);
    if(!node.name.trim()||!blueprint.nodes.some(item=>item.id===node.id))throw new DataError('validation','有效节点名称必填');
    blueprint.nodes=blueprint.nodes.map(item=>item.id===node.id?{...item,name:node.name,mode:node.mode,precondition:node.precondition}:item);
    const xml=typeof record.fields.bpmn_xml==='string'?record.fields.bpmn_xml.replace(/<(?:[\w.-]+:)?(?:userTask|serviceTask|task|sendTask|receiveTask|manualTask|businessRuleTask|scriptTask)\b[^>]*>/g,tag=>{
      if(tag.match(/\bid\s*=\s*["']([^"']+)["']/)?.[1]!==node.id)return tag;
      const name=node.name.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
      return tag.replace(/\bname\s*=\s*(["']).*?\1/,()=> 'name="'+name+'"');
    }):undefined;
    const saved=await this.data.save({...record,fields:{...record.fields,...(xml?{bpmn_xml:xml}:{}),blueprint:JSON.stringify(blueprint),workflow:blueprint.nodes.map(item=>item.name).join(' → '),readiness:'Needs Confirmation',tests_passed:false,production_approved:false}});
    await this.analyzeKnowledge(saved);return saved;
  }
  async saveWorkflow(record:RecordModel,xml:string) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).saveWorkflow(record,xml);
    await this.editable(record);
    const blueprint=this.blueprint(record);
    // BPMN remains the complete graph. This projection indexes only the task labels and stable task IDs.
    const decode=(value:string)=>value.replace(/&quot;/g,'"').replace(/&apos;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
    const tasks=[...xml.matchAll(/<(?:[\w.-]+:)?(?:userTask|serviceTask|task|sendTask|receiveTask|manualTask|businessRuleTask|scriptTask)\b([^>]*)>/g)].map(match=>{
      const attributes=Object.fromEntries([...match[1].matchAll(/([\w:.-]+)\s*=\s*(["'])(.*?)\2/g)].map(item=>[item[1],decode(item[3])]));
      return {id:attributes.id,name:attributes.name};
    });
    if(!tasks.length||tasks.some(task=>!task.id||!task.name?.trim())||new Set(tasks.map(task=>task.id)).size!==tasks.length)throw new DataError('validation','流程至少需要一个具备唯一 ID 与名称的业务节点');
    blueprint.nodes=tasks.map(task=>({...blueprint.nodes.find(node=>node.id===task.id)??{kind:'human' as const,roleRef:'',capabilityRef:'',mode:'internal' as const,precondition:''},...task}));
    blueprint.projections={roles:projectBpmnXml(xml,blueprint)};
    const saved=await this.data.save({...record,fields:{...record.fields,bpmn_xml:xml,blueprint:JSON.stringify(blueprint),workflow:blueprint.nodes.map(node=>node.name).join(' → '),readiness:'Needs Confirmation',tests_passed:false,production_approved:false}});
    await this.analyzeKnowledge(saved);return saved;
  }
  async saveRules(record:RecordModel,blueprint:Blueprint) {
    await this.editable(record);
    return this.data.save({...record,fields:{...record.fields,blueprint:JSON.stringify(blueprint),rules:blueprint.rules,sla:blueprint.sla,readiness:'Needs Confirmation',tests_passed:false,production_approved:false}});
  }
  async start(name:string,description:string) {
    if(this.data.modeFor('businesses')==='api')return new RealBusinessWorkspace(this.data.http.businesses).start(name,description);
    if(!name.trim()||!description.trim())throw new DataError('validation','请填写业务名称和业务目标');
    const names=description.split(/→|；|;|\n/).map(item=>item.trim()).filter(Boolean);
    const blueprint:Blueprint={nodes:names.map((label,index)=>({id:'node-'+index,name:label,kind:'human',roleRef:'',capabilityRef:'',mode:'internal',precondition:''})),fields:[],requiredKnowledge:[],extraDependencies:[],permission:'',rules:'',sla:''};
    const draft=await this.data.create('businesses',{name,description,status:'Draft',fields:{version:'0.1.0',owner:'当前预览用户',workflow:names.join(' → '),blueprint:JSON.stringify(blueprint),readiness:'Needs Confirmation',role_state:'Needs Confirmation',interview:description,tests_passed:false,production_approved:false},links:[]});
    await this.analyzeKnowledge(draft);
    return draft;
  }
  async supplement(record:RecordModel,description:string) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).supplement(record,description);
    await this.editable(record);if(!description.trim())throw new DataError('validation','补充说明不能为空');
    const notes=this.analysisNotes(record);if(!notes.includes(description.trim()))notes.push(description.trim());
    const saved=await this.data.save({...record,description:record.description+'\n'+description.trim(),fields:{...record.fields,interview:String(record.fields.interview??'')+'\n'+description.trim(),analysis_notes:JSON.stringify(notes),readiness:'Needs Confirmation',tests_passed:false,production_approved:false}});
    await this.analyzeKnowledge(saved);return saved;
  }
  private analysisNotes(record:RecordModel):string[] { try { const notes:unknown=JSON.parse(String(record.fields.analysis_notes??'[]'));return Array.isArray(notes)?notes.filter((note):note is string=>typeof note==='string'):[]; } catch { return []; } }
  private analyzeKnowledge(record:RecordModel) {
    // Deterministic preview analysis identifies explicit knowledge references; it never creates an Asset or confirms coverage.
    const candidates=[...this.blueprint(record).nodes,...this.analysisNotes(record).map((name,index)=>({id:'analysis-note-'+index,name,precondition:''}))].filter(node=>/制度|规程|规范|手册|政策|准入|知识|参考资料|操作指南/.test(node.name+' '+node.precondition));
    return this.data.detectRequirements(record.id,record.revision,candidates.map(node=>({name:node.name+' · 知识依据',description:'业务分析识别：'+node.name+(node.precondition?'；'+node.precondition:''),sourceNode:node.id,required:!/可选|非必需/.test(node.name+' '+node.precondition)})));
  }
  async proposeReminder(record: RecordModel, nodeId: string, hours: number, description: string) {
    if(record.source==='api')return new RealBusinessWorkspace(this.data.http.businesses).proposeReminder(record,nodeId,hours,description);
    await this.editable(record);
    if (!this.blueprint(record).nodes.some(node => node.id === nodeId) || !Number.isInteger(hours) || hours < 1 || !description.trim()) throw new DataError('validation', '请选择节点并填写正整数提醒时限与说明');
    return this.data.create('proposals', { name: '业务变更提案', description, status: 'Needs Confirmation', fields: { target: record.id, base_revision: record.revision, node_id: nodeId, hours, change_kind: 'reminder' }, links: [] });
  }
  async accept(record: RecordModel, proposal: RecordModel) {
    if(record.source==='api')return this.data.http.businesses.confirm(record,proposal);
    await this.editable(record);
    const pending = await this.data.get('proposals', proposal.id);
    if (pending.status !== 'Needs Confirmation' || pending.fields.target !== record.id || pending.fields.base_revision !== record.revision) throw new DataError('conflict', '提案基础修订已变化，请重新确认');
    const blueprint = this.blueprint(record);
    const source=blueprint.nodes.find(node=>node.id===pending.fields.node_id),hours=Number(pending.fields.hours),reminderId='reminder-'+pending.id;
    if(!source||!Number.isInteger(hours)||hours<1||pending.fields.change_kind!=='reminder')throw new DataError('validation','提案节点、提醒时限或变更类型无效');
    const xml=appendReminderXml(String(record.fields.bpmn_xml??workflowXml(blueprint.nodes.map(node=>node.name),blueprint.nodes.map(node=>node.id))),source.id,reminderId,pending.description,hours);
    blueprint.nodes.push({ id:reminderId,name:pending.description,kind:'reminder',hours,roleRef:source.roleRef,roleConfirmed:source.roleConfirmed,capabilityRef:'',mode:'internal',precondition:'原节点尚未完成' });
    const graph=blueprint.projections?.roles,anchor=graph?.nodes.find(node=>node.nodeId===source.id);
    if(graph&&anchor){const x=Math.min(anchor.x+anchor.w+4,75),y=Math.max(anchor.y-12,1);graph.nodes.push({id:reminderId,nodeId:reminderId,label:pending.description,kind:'task',tone:'amber',x,y,w:23,h:9});graph.edges.push({id:reminderId+'-edge',points:[[anchor.x+anchor.w,anchor.y+anchor.h/2],[x+11.5,anchor.y+anchor.h/2],[x+11.5,y+9]],tone:'amber',dashed:true});}
    blueprint.extraDependencies = [...new Set([...blueprint.extraDependencies, 'notification'])];
    const saved = await this.data.save({ ...record, fields: { ...record.fields, bpmn_xml:xml,blueprint: JSON.stringify(blueprint), readiness: 'Missing Dependency', last_change: pending.description, tests_passed: false,production_approved:false } });
    await this.data.create('revisions', { name: '修订 ' + saved.revision, description: proposal.description, status: 'Confirmed', fields: { target: record.id, revision: saved.revision, snapshot: JSON.stringify(saved) }, links: [] });
    await this.data.save({ ...pending, status: 'Confirmed' });
    return saved;
  }
}
export const businessWorkspace = new BusinessWorkspaceService(platform);
