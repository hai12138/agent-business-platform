import {isTimeLimit} from './time-limit';
import { DataError,type Module,type RecordInput,type RecordModel } from './contracts';
import { platformId } from './access';
import {catalogRevision, decodeCatalogCandidates, isCatalogKind} from './business-catalog';
import { decodePluginRuntime } from './plugin-runtime-contract';
import type { BusinessBlueprint,BusinessDto,BusinessVersion,Interview,Proposal,Readiness,RegistryResource,ResourceKind } from './business-modeling-contract';
import type { Blueprint,BusinessReadiness,NodeAssignee } from './business-workspace';

interface ModelingTransport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
function object(value:unknown):Record<string,unknown>{
 if(!value||typeof value!=='object'||Array.isArray(value))throw new DataError('validation','业务响应格式无效');
 return value as Record<string,unknown>;
}
function authorizationReference(value:unknown):string{
 const reference=object(value),id=platformId(reference.resource_id);
 if(Object.keys(reference).some(key=>!['resource_id','version'].includes(key))||typeof reference.version!=='string'||!reference.version.trim()||reference.version.length>200)throw new DataError('validation','业务能力授权引用无效');
 return id.toLowerCase();
}
function capabilityDeclarations(value:unknown,version:unknown):void{
 if(!Array.isArray(value))throw new DataError('validation','业务能力声明无效');
 const identities=new Set<string>();
 for(const item of value){
  const capability=object(item),id=platformId(capability.id).toLowerCase();
  if((version==='4'||version==='5')&&identities.has(id))throw new DataError('validation','重复业务能力身份');
  identities.add(id);
  if(Object.keys(capability).some(key=>!['id','version','name','kind','input_fields','output_fields','semantics','side_effects','intent','capability_requirement_ids','authorization','authorization_requirement'].includes(key)))throw new DataError('validation','业务能力声明含未知字段');
  const hasReference=Object.hasOwn(capability,'authorization'),hasRequirement=Object.hasOwn(capability,'authorization_requirement');
  if(hasReference===hasRequirement||hasRequirement&&!['4','5'].includes(String(version)))throw new DataError('validation','业务能力授权声明无效');
  if(hasReference){authorizationReference(capability.authorization);continue;}
  const requirement=object(capability.authorization_requirement);
  if(Object.keys(requirement).some(key=>!['resource_type','action','any_of_roles','any_of_subjects','scope','resource_ids','workflow_operation'].includes(key))||requirement.resource_type!=='business_capability'||requirement.action!==(capability.kind==='Query'?'query':capability.kind==='Action'?'action':null)||!['all','organization','organization_unit','organization_subtree','self_owned','explicit_resources'].includes(String(requirement.scope)))throw new DataError('validation','业务能力授权要求无效');
  const roleRefs=requirement.any_of_roles===undefined?[]:requirement.any_of_roles;
  if(!Array.isArray(roleRefs)||roleRefs.length>100)throw new DataError('validation','业务能力角色要求无效');
  const roles=roleRefs.map(authorizationReference);
  if(new Set(roles).size!==roles.length)throw new DataError('validation','重复业务能力角色要求');
  if(!Array.isArray(requirement.resource_ids)||requirement.resource_ids.length>200)throw new DataError('validation','业务能力资源范围无效');
  const resources=requirement.resource_ids.map(value=>platformId(value).toLowerCase());
  if(new Set(resources).size!==resources.length||(requirement.scope==='explicit_resources')!==(resources.length>0))throw new DataError('validation','业务能力资源范围无效');
  const operation=requirement.workflow_operation??null;
  if((requirement.action==='action')!==(operation!==null)||operation!==null&&!['start','complete','submit','approve','reject','return','claim','release','transfer','delegate','add_participant','withdraw','cancel'].includes(String(operation)))throw new DataError('validation','业务能力工作流操作无效');
 }
}
function runtimeDeclaration(row:Record<string,unknown>):void{
 if(row.schema_version==='1'){
  if(Object.hasOwn(row,'runtime_definition'))throw new DataError('validation','v1 不接受未声明的运行时扩展');
  return;
 }
 const runtime=object(row.runtime_definition);
 if(!Array.isArray(runtime.human_tasks)||!Array.isArray(runtime.status_mappings))throw new DataError('validation','运行时定义无效');
 if(Object.hasOwn(runtime,'process_time_limit')&&!isTimeLimit(runtime.process_time_limit)||runtime.human_tasks.some(task=>Object.hasOwn(object(task),'time_limit')&&!isTimeLimit(object(task).time_limit)))throw new DataError('validation','办理时限无效');
 if(row.schema_version==='2'){
  if(Object.hasOwn(runtime,'capability_nodes'))throw new DataError('validation','v2 不接受能力运行节点扩展');
  return;
 }
 const declarations=runtime.capability_nodes??[];
 if(!Array.isArray(declarations)||declarations.length>300)throw new DataError('validation','能力运行节点定义无效');
 const declared=declarations.map(value=>object(value).node_id);
 if(declared.some(id=>typeof id!=='string'||!id.trim()||id.length>160)||new Set(declared).size!==declared.length)throw new DataError('validation','能力运行节点身份无效');
 const nodes=row.workflow===null?[]:object(row.workflow).nodes;
 if(!Array.isArray(nodes))throw new DataError('validation','流程节点定义无效');
 const actual=nodes.map(object).filter(node=>node.kind==='capability').map(node=>node.id);
 if(new Set(actual).size!==declared.length||actual.some(id=>!declared.includes(id)))throw new DataError('validation','能力运行节点必须逐一匹配流程节点');
}
export function decodeBlueprint(value:unknown):BusinessBlueprint{
 const row=object(value),metadata=object(row.metadata);
 if(!['1','2','3','4','5'].includes(String(row.schema_version))||typeof row.schema_version!=='string'||typeof metadata.name!=='string'||typeof metadata.purpose!=='string')throw new DataError('validation','业务蓝图版本或名称无效');
 runtimeDeclaration(row);
 if(row.schema_version==='5'){
  const plugins=decodePluginRuntime(row.plugin_runtime),nodes=row.workflow===null?[]:object(row.workflow).nodes;
  if(!Array.isArray(nodes))throw new DataError('validation','插件节点声明无效');
  for(const binding of plugins.bindings){
   const node=nodes.map(object).find(node=>node.id===binding.node_id);
   if(binding.node_id!==undefined&&binding.node_id!==null&&!node||binding.mechanism==='sla'&&node?.kind!=='human_task')throw new DataError('validation','插件必须引用原流程节点');
  }
 }else if(Object.hasOwn(row,'plugin_runtime'))throw new DataError('validation','插件配置需要 v5 蓝图');
 for(const key of ['requirements','bindings','fields','ui_fields','rules','statuses','transitions','capabilities','permission_policies'])if(!Array.isArray(row[key]))throw new DataError('validation','业务蓝图缺少结构化定义');
 capabilityDeclarations(row.capabilities,row.schema_version);
 object(row.configuration);
 if(row.workflow!==null){const workflow=object(row.workflow);if(typeof workflow.bpmn_xml!=='string'||!Array.isArray(workflow.nodes))throw new DataError('validation','流程定义无效');}
 return row as unknown as BusinessBlueprint;
}
function decodeBusiness(value:unknown):BusinessDto{
 const row=object(value);platformId(String(row.id));platformId(String(row.draft_id));platformId(String(row.owner_id));
 if(!Number.isInteger(row.revision)||Number(row.revision)<1||typeof row.created_at!=='string'||typeof row.updated_at!=='string')throw new DataError('validation','业务修订回执无效');
 return {...row,blueprint:decodeBlueprint(row.blueprint)} as unknown as BusinessDto;
}
function adaptProposal(value:unknown,businessId:string):RecordModel{
 const row=object(value);platformId(String(row.id));
 if(row.business_id!==businessId||!Number.isInteger(row.base_revision)||!['pending','confirmed','rejected'].includes(String(row.status))||!Array.isArray(row.diff)||typeof row.created_at!=='string')throw new DataError('validation','变更提案回执无效');
 decodeBlueprint(row.proposed);const interview=object(row.interview);
 if(typeof interview.statement!=='string'||!Array.isArray(interview.operations))throw new DataError('validation','访谈回执无效');
 const proposal=row as unknown as Proposal;
 return {id:proposal.id,module:'proposals',source:'api',name:'业务变更提案',description:proposal.interview.statement,status:proposal.status==='pending'?'Needs Confirmation':proposal.status==='confirmed'?'Confirmed':'Rejected',revision:proposal.base_revision,updatedAt:proposal.created_at,links:[businessId],fields:{target:businessId,base_revision:proposal.base_revision,s2_proposal:JSON.stringify(proposal),change_kind:'structured'}};
}
export function proposalDefinition(record:RecordModel):Proposal{
 if(record.source!=='api'||record.module!=='proposals')throw new DataError('validation','需要真实变更提案');
 const value:unknown=JSON.parse(String(record.fields.s2_proposal));
 adaptProposal(value,String(record.fields.target));return value as Proposal;
}
export function realBlueprint(record:RecordModel):BusinessBlueprint{
 if(record.source!=='api'||record.module!=='businesses')throw new DataError('validation','需要真实业务');
 try{return decodeBlueprint(JSON.parse(String(record.fields.s2_blueprint)));}catch{throw new DataError('validation','真实业务蓝图无效，请重新读取');}
}
function project(blueprint:BusinessBlueprint):Blueprint{
 const binding=(node:string,kind:string)=>{const need=blueprint.requirements.find(r=>r.source_node_id===node&&r.kind===kind);return blueprint.bindings.find(b=>b.requirement_id===need?.id);};
 const assignee=(node:string):NodeAssignee|undefined=>{const a=blueprint.runtime_definition?.human_tasks.find(t=>t.node_id===node)?.assignment,subjects=a?.scope?.subjects??[];return a&&(a.applicant||a.user_ids.length||subjects.length)?{...(a.applicant?{applicant:true}:{}),userIds:[...a.user_ids],subjects:structuredClone(subjects)}:undefined;};
 return {
  nodes:(blueprint.workflow?.nodes??[]).filter(n=>n.kind==='human_task'||n.kind==='capability').map(n=>({
   id:n.id,name:n.name,kind:n.kind==='human_task'?'human':'action',roleRef:binding(n.id,'business_role')?.reference.resource_id??'',
   roleConfirmed:!!binding(n.id,'business_role'),capabilityRef:binding(n.id,'enterprise_capability')?.reference.resource_id??'',mode:n.execution_mode??'internal',precondition:n.precondition_rule_id??'',
   ...(n.kind==='human_task'&&assignee(n.id)?{assignee:assignee(n.id)}:{}),
  })),
  fields:blueprint.fields.map(f=>({id:f.id,name:f.name,code:f.code??'field_'+f.id.replaceAll('-',''),type:f.field_type==='text'?'string':f.field_type,required:f.required,sensitive:['Sensitive','Restricted'].includes(f.classification),nodes:blueprint.ui_fields.find(ui=>ui.field_id===f.id)?.node_ids??[],...(blueprint.ui_fields.find(ui=>ui.field_id===f.id)?.restricted?{restricted:true}:{}),...((blueprint.summary_field_ids??[]).includes(f.id)?{summary:true}:{}),validation:Object.values(f.validation).some(v=>Array.isArray(v)?v.length:v!==null)?JSON.stringify(f.validation):''})),
  requiredKnowledge:blueprint.bindings.filter(b=>blueprint.requirements.some(r=>r.id===b.requirement_id&&r.kind==='knowledge_asset')).map(b=>b.reference.resource_id),
  extraDependencies:blueprint.requirements.filter(r=>r.mandatory&&!blueprint.bindings.some(b=>b.requirement_id===r.id)).map(r=>r.description),
  permission:blueprint.permission_policies.map(p=>p.resource_id+'@'+p.version).join('、'),rules:blueprint.rules.map(r=>r.name+' → '+r.decision).join('；'),
  sla:blueprint.configuration.sla.map(s=>s.node_id+': '+s.deadline_minutes+' 分钟').join('；'),
 };
}
export function adaptBusiness(value:unknown):RecordModel{
 const business=decodeBusiness(value),blueprint=business.blueprint;
 return {id:business.id,module:'businesses',name:blueprint.metadata.name,description:blueprint.metadata.purpose,status:'Draft',revision:business.revision,updatedAt:business.updated_at,source:'api',
  fields:{s2_blueprint:JSON.stringify(blueprint),draft_id:business.draft_id,owner:business.owner_id,version:'Draft · r'+business.revision,
   blueprint:JSON.stringify(project(blueprint)),workflow:blueprint.workflow?.nodes.filter(n=>n.kind==='human_task'||n.kind==='capability').map(n=>n.name).join(' → ')??'',
   bpmn_xml:blueprint.workflow?.bpmn_xml??'',readiness:'Needs Confirmation',tests_passed:false,production_approved:false},
  links:blueprint.bindings.map(b=>b.reference.resource_id)};
}

/** Real S2 API only. No preview fallback, resource creation, publication or execution. */
export class BusinessModelingRepository {
 constructor(private readonly transport:ModelingTransport){}
 async create(input:RecordInput):Promise<RecordModel>{
  if(Object.keys(input.fields).length)throw new DataError('validation','真实创建只接受明确的业务名称与目标');
  return adaptBusiness(await this.transport.request('/businesses','POST',{blueprint:{metadata:{name:input.name,purpose:input.description}}}));
 }
 async get(id:string){return adaptBusiness(await this.transport.request('/businesses/'+platformId(id)));}
 async list(){const rows=await this.transport.request('/businesses');if(!Array.isArray(rows))throw new DataError('validation','业务目录响应无效');return rows.map(adaptBusiness);}
 async save(record:RecordModel,blueprint:BusinessBlueprint){
  if(record.source!=='api'||record.status!=='Draft')throw new DataError('validation','只允许修改真实当前草稿');
  return adaptBusiness(await this.transport.request('/businesses/'+platformId(record.id)+'/draft','PUT',{expected_revision:record.revision,blueprint}));
 }
 async update(record:RecordModel){
  const blueprint=realBlueprint(record);
  if(JSON.stringify(project(blueprint))!==record.fields.blueprint)throw new DataError('validation','请使用类型化业务蓝图编辑命令');
  return this.save(record,{...blueprint,metadata:{name:record.name,purpose:record.description}});
 }
 async propose(record:RecordModel,interview:Interview){
  return adaptProposal(await this.transport.request('/businesses/'+platformId(record.id)+'/proposals','POST',{expected_revision:record.revision,interview}),record.id);
 }
 async proposals(id:string){
  const rows=await this.transport.request('/businesses/'+platformId(id)+'/proposals');
  if(!Array.isArray(rows))throw new DataError('validation','提案目录无效');return rows.map(row=>adaptProposal(row,id));
 }
 async confirm(record:RecordModel,proposal:RecordModel){
  if(proposal.fields.target!==record.id||proposal.fields.base_revision!==record.revision||proposal.status!=='Needs Confirmation')throw new DataError('conflict','提案基础修订已变化或已关闭');
  return adaptBusiness(await this.transport.request('/businesses/'+platformId(record.id)+'/proposals/'+platformId(proposal.id)+'/confirm','POST',{expected_revision:record.revision}));
 }
 async readiness(id:string):Promise<BusinessReadiness>{
  const row=object(await this.transport.request('/businesses/'+platformId(id)+'/readiness'));
  if(!Array.isArray(row.facts)||typeof row.design_ready!=='boolean'||typeof row.test_ready!=='boolean'||row.production_ready!==false)throw new DataError('validation','准备状态回执无效');
  if(!['authoritative','synthetic'].includes(String(row.evidence_origin))||row.facts.some(value=>{const fact=object(value);return typeof fact.key!=='string'||typeof fact.detail!=='string'||!['Confirmed','NeedsConfirmation','MissingDependency','Conflict','NotApplicable','Ready'].includes(String(fact.state));}))throw new DataError('validation','准备状态事实无效');
  const ready=row as unknown as Readiness;
  const states:Record<string,string>={NeedsConfirmation:'Needs Confirmation',MissingDependency:'Missing Dependency',NotApplicable:'Not Applicable'};
  const facts=ready.facts.map(f=>({label:f.key,state:states[f.state]??f.state,detail:f.detail}));
  return {facts,evidenceOrigin:ready.evidence_origin,confirmed:facts.filter(f=>['Confirmed','Ready','Not Applicable'].includes(f.state)).length,total:facts.length,design:ready.design_ready,test:ready.test_ready,production:false};
 }
 async dependencies(id:string):Promise<import('./business-modeling-contract').Dependency[]>{
  const rows=await this.transport.request('/businesses/'+platformId(id)+'/dependencies');
  if(!Array.isArray(rows))throw new DataError('validation','依赖响应无效');
  return rows.map(value=>{const row=object(value);platformId(row.resource_id);
   if(!['kind','version','path'].every(key=>typeof row[key]==='string'&&row[key].trim()))throw new DataError('validation','精确依赖引用无效');
   return {kind:row.kind as string,resource_id:row.resource_id as string,version:row.version as string,path:row.path as string};
  });
 }
 async inspection(record:RecordModel):Promise<BusinessReadiness>{
  const [readiness,dependencies]=await Promise.all([this.readiness(record.id),this.dependencies(record.id)]);
  const current=await this.get(record.id);
  if(current.id!==record.id||current.revision!==record.revision)throw new DataError('conflict','业务修订已变化，请重新读取当前业务后检查');
  return {...readiness,dependencies};
 }
 async reject(record:RecordModel,proposal:RecordModel){
  if(proposal.fields.target!==record.id||proposal.status!=='Needs Confirmation')throw new DataError('conflict','提案已关闭或不属于当前业务');
  return adaptProposal(await this.transport.request('/businesses/'+platformId(record.id)+'/proposals/'+platformId(proposal.id)+'/reject','POST'),record.id);
 }
 async bind(record:RecordModel,requirementId:string,resourceId:string,version:string){
  if(!realBlueprint(record).requirements.some(r=>r.id===requirementId&&r.confirmed))throw new DataError('conflict','先确认业务分析提案，再绑定已有资源');
  return adaptBusiness(await this.transport.request('/businesses/'+platformId(record.id)+'/bindings','POST',{expected_revision:record.revision,requirement_id:platformId(requirementId),resource_id:platformId(resourceId),version}));
 }
 async bindCatalog(record:RecordModel,requirementId:string,candidate:RecordModel):Promise<RecordModel>{
  const need=realBlueprint(record).requirements.find(r=>r.id===requirementId);
  if(record.status!=='Draft'||!Number.isSafeInteger(record.revision)||record.revision<1||!need?.confirmed||!isCatalogKind(need.kind)||candidate.source!=='api'||candidate.fields.resource_kind!==need.kind||candidate.module!==(need.kind==='model'?'models':'policies')||candidate.status!=='enabled'||!catalogRevision(candidate.fields.version))throw new DataError('conflict','请从当前草稿已确认的需求中重新选择已有资源');
  const saved=await this.bind(record,requirementId,candidate.id,candidate.fields.version);
  const bindings=realBlueprint(saved).bindings.filter(b=>b.requirement_id===requirementId);
  if(saved.id!==record.id||saved.revision!==record.revision+1||bindings.length!==1||bindings[0].reference.resource_id!==candidate.id||bindings[0].reference.version!==candidate.fields.version)throw new DataError('validation','绑定回执尚未确认，请读取当前业务；不要重复提交');
  return saved;
 }
 async resources(id:string,kind:ResourceKind,query=''):Promise<RecordModel[]>{
  const row=object(await this.transport.request('/businesses/'+platformId(id)+'/resources/'+kind+'?query='+encodeURIComponent(query)));
  if(!Array.isArray(row.candidates))throw new DataError('validation','资源解析响应无效');
  const modules:Record<ResourceKind,Module>={business_role:'business-roles',data_source:'data-sources',enterprise_capability:'capabilities',model:'models',credential:'assets',service_identity:'users',knowledge_asset:'knowledge',plugin:'plugins',channel:'channels',business_permission_policy:'policies',data_egress_policy:'policies'};
  const candidates=isCatalogKind(kind)?decodeCatalogCandidates(row,kind):row.candidates;
  return candidates.map(value=>{
   const item=object(value);platformId(String(item.id));
   if(item.kind!==kind||typeof item.name!=='string'||typeof item.version!=='string'||typeof item.usable!=='boolean')throw new DataError('validation','候选资源无效');
   const resource=item as unknown as RegistryResource;
   return {id:resource.id,module:modules[kind],name:resource.name,description:'已有企业资源 · '+resource.version,status:resource.published?'Published':resource.usable?'enabled':'disabled',revision:1,updatedAt:'',source:'api',fields:{version:resource.version,scope:kind==='enterprise_capability'?'enterprise':'',evidence_origin:resource.evidence_origin,usable:resource.usable,...(isCatalogKind(kind)?{resource_kind:kind}:{})},links:[]};
  });
 }
 async history(id:string):Promise<RecordModel[]>{
  const rows=await this.transport.request('/businesses/'+platformId(id)+'/revisions');
  if(!Array.isArray(rows))throw new DataError('validation','修订历史响应无效');
  return rows.map(value=>{
   const row=object(value),blueprint=decodeBlueprint(row.blueprint);
   if(row.business_id!==id||!Number.isInteger(row.number)||typeof row.created_at!=='string')throw new DataError('validation','修订历史引用无效');
   return {id:id+':'+row.number,module:'revisions',source:'api',name:'修订 '+row.number,description:blueprint.metadata.purpose,status:'Confirmed',revision:Number(row.number),updatedAt:row.created_at,fields:{target:id,revision:Number(row.number),s2_blueprint:JSON.stringify(blueprint)},links:[id]};
  });
 }
 async versions(id:string):Promise<BusinessVersion[]>{
  const rows=await this.transport.request('/businesses/'+platformId(id)+'/versions');
  if(!Array.isArray(rows))throw new DataError('validation','版本目录响应无效');
  return rows.map(value=>{
   const row=object(value);platformId(String(row.id));decodeBlueprint(row.blueprint);
   if(row.business_id!==id||row.status!=='Frozen'||!Number.isInteger(row.revision)||typeof row.integrity_hash!=='string'||! /^[0-9a-f]{64}$/.test(row.integrity_hash))throw new DataError('validation','不可变版本回执无效');
   return row as unknown as BusinessVersion;
  });
 }
 async freeze(record:RecordModel):Promise<BusinessVersion>{
  const response=object(await this.transport.request('/businesses/'+platformId(record.id)+'/versions','POST',{expected_revision:record.revision}));
  const readiness=object(response.readiness);
  if(response.status!=='Frozen'||response.business_id!==record.id||response.revision!==record.revision||readiness.test_ready!==true||readiness.production_ready!==false||typeof response.integrity_hash!=='string'||! /^[0-9a-f]{64}$/.test(response.integrity_hash))throw new DataError('validation','冻结回执无效');
  platformId(String(response.id));decodeBlueprint(response.blueprint);
  return response as unknown as BusinessVersion;
 }
}
