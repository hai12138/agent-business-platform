import { DataError,type RecordModel } from './contracts';
import { realBlueprint,type BusinessModelingRepository } from './business-api';
import { workflowXml } from './business';
import type { ResourceKind,Workflow,WorkflowNode } from './business-modeling-contract';
import type { DataField } from './business-modeling-contract';
import type { BusinessField,BusinessNode } from './business-workspace';
import { randomId } from './webcrypto';

function semanticNode(id:string,name:string,kind:WorkflowNode['kind']):WorkflowNode {
 return {id,name,kind,role_requirement_id:null,capability_requirement_id:null,permission_policy:null,
  knowledge_needs:/制度|规程|规范|手册|政策|准入|知识|参考资料|操作指南/.test(name)?[name]:[],
  role_need:kind==='human_task'?name+' · 负责人':null,capability_need:kind==='capability'?name:null};
}
export function workflowDefinition(xml:string,previous:Workflow|null):Workflow{
 const decode=(value:string)=>value.replaceAll('&quot;','"').replaceAll('&apos;',"'").replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&amp;','&');
 const kinds:Record<string,WorkflowNode['kind']>={startEvent:'start',endEvent:'end',userTask:'human_task',manualTask:'human_task',serviceTask:'capability',sendTask:'capability',receiveTask:'capability',intermediateCatchEvent:'timer',exclusiveGateway:'gateway',parallelGateway:'gateway',inclusiveGateway:'gateway'};
 const nodes=[...xml.matchAll(/<(?:[\w.-]+:)?(startEvent|endEvent|userTask|manualTask|serviceTask|sendTask|receiveTask|intermediateCatchEvent|exclusiveGateway|parallelGateway|inclusiveGateway)\b([^>]*)>/g)].map(match=>{
  const attrs=Object.fromEntries([...match[2].matchAll(/([\w:.-]+)\s*=\s*(["'])(.*?)\2/g)].map(item=>[item[1],decode(item[3])]));
  if(!attrs.id)throw new DataError('validation','流程节点缺少稳定 ID');
  const prior=previous?.nodes.find(n=>n.id===attrs.id),name=attrs.name??prior?.name??(kinds[match[1]]==='start'?'开始':kinds[match[1]]==='end'?'完成':attrs.id);
  if(kinds[match[1]]==='timer'&&(!prior||prior.kind!=='timer'||!prior.timer_duration_seconds))throw new DataError('unsupported','新增定时器需要显式的结构化时长配置；当前编辑仅保留已有配置');
  return {...(prior??semanticNode(attrs.id,name,kinds[match[1]])),name,kind:kinds[match[1]]};
 });
 return {id:previous?.id??randomId(),revision:(previous?.revision??0)+1,bpmn_xml:xml,nodes};
}
/** Deterministic structured input adapter. Suggestions stay pending until a separate confirmation. */
export class RealBusinessWorkspace {
 constructor(private readonly repository:BusinessModelingRepository){}
 async start(name:string,description:string):Promise<RecordModel>{
  if(!name.trim()||!description.trim())throw new DataError('validation','请填写业务名称和业务目标');
  const draft=await this.repository.create({name,description,fields:{}});
  const steps=description.split(/→|；|;|\n/).map(s=>s.trim()).filter(Boolean),ids=steps.map((_,i)=>'step-'+i);
  const initial=randomId(),terminal=randomId();
  await this.repository.propose(draft,{statement:description,operations:[
   {kind:'set_workflow',value:workflowDefinition(workflowXml(steps,ids),null)},
   {kind:'set_status_model',statuses:[
    {id:initial,code:'new',label:'待处理',initial:true,terminal:false,display_tone:'info'},
    {id:terminal,code:'completed',label:'已完成',initial:false,terminal:true,display_tone:'success'},
   ],transitions:[{from_id:initial,to_id:terminal,workflow_node_id:'end',rule_id:null}]},
  ]});
  return draft;
 }
 async supplement(record:RecordModel,description:string){
  if(!description.trim())throw new DataError('validation','补充说明不能为空');
  const blueprint=realBlueprint(record);
  await this.repository.propose(record,{statement:description,operations:[{kind:'set_metadata',value:{...blueprint.metadata,purpose:blueprint.metadata.purpose+'\n'+description.trim()}}]});
  return record;
 }
 async saveWorkflow(record:RecordModel,xml:string){
  const blueprint=realBlueprint(record);
  await this.repository.propose(record,{statement:'保存 BPMN 编辑结果；确认后写入新的修订',operations:[{kind:'set_workflow',value:workflowDefinition(xml,blueprint.workflow)}]});
  return record;
 }
 async bindNode(record:RecordModel,nodeId:string,resourceId:string,kind:ResourceKind){
  const requirement=realBlueprint(record).requirements.find(r=>r.source_node_id===nodeId&&r.kind===kind&&r.confirmed);
  if(!requirement)throw new DataError('conflict','请先接受包含该节点需求的业务分析提案');
  const resource=(await this.repository.resources(record.id,kind)).find(r=>r.id===resourceId);
  if(!resource)throw new DataError('validation','请选择当前可用的已有企业资源');
  return this.repository.bind(record,requirement.id,resource.id,String(resource.fields.version));
 }
 async saveField(record:RecordModel,field:BusinessField){
  const blueprint=realBlueprint(record),previous=blueprint.fields.find(f=>f.id===field.id);
  const type=field.type==='string'?'text':field.type;
  if(!['text','integer','decimal','boolean','date','datetime','choice','file'].includes(type))throw new DataError('unsupported','真实数据契约暂不支持该字段类型');
  if(!field.name.trim()||!/^[A-Za-z][A-Za-z0-9_]*$/.test(field.code))throw new DataError('validation','字段名称与编码必填');
  let validation:DataField['validation']={minimum:null,maximum:null,min_length:null,max_length:null,choices:[]};
  if(field.validation.trim()){
   let value:unknown;try{value=JSON.parse(field.validation);}catch{throw new DataError('validation','真实字段校验使用结构化约束，例如 {"minimum":1}');}
   if(!value||typeof value!=='object'||Array.isArray(value))throw new DataError('validation','字段校验必须是结构化约束');
   validation={...validation,...value};
  }
  const modeled:DataField={id:field.id,name:field.name,code:field.code,field_type:type as DataField['field_type'],required:field.required,validation,
   classification:field.sensitive?(previous?.classification==='Restricted'?'Restricted':'Sensitive'):previous?.classification==='Public'?'Public':'Internal',
   source:previous?.source??{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null},egress_policy:previous?.egress_policy??null};
  const ui=blueprint.ui_fields.find(f=>f.field_id===field.id);
  const restricted=!!field.restricted&&field.nodes.length>0;
  const others=(blueprint.summary_field_ids??[]).filter(identifier=>identifier!==field.id);
  if(field.summary&&others.length>=3)throw new DataError('validation','摘要最多选择 3 个字段');
  const summaryIds=field.summary?[...others,field.id]:others;
  const {summary_field_ids:_previousSummary,...rest}=blueprint;void _previousSummary;
  return this.repository.save(record,{...rest,...(summaryIds.length?{summary_field_ids:summaryIds}:{}),fields:[...blueprint.fields.filter(f=>f.id!==field.id),modeled],ui_fields:[...blueprint.ui_fields.filter(f=>f.field_id!==field.id),{field_id:field.id,label:field.name,section:ui?.section??'details',order:ui?.order??blueprint.ui_fields.length,visible:ui?.visible??true,editable:ui?.editable??true,node_ids:field.nodes,...(restricted?{restricted:true}:{})}]});
 }
 async saveNode(record:RecordModel,node:BusinessNode){
  const blueprint=realBlueprint(record),workflow=blueprint.workflow;
  const current=workflow?.nodes.find(n=>n.id===node.id);
  if(!workflow||!current||!node.name.trim())throw new DataError('validation','节点定义不存在');
  if(current.kind!=='human_task'&&current.kind!=='capability')throw new DataError('unsupported','当前节点编辑不能改写角色、能力或节点种类');
  const reference=(kind:string)=>{const need=blueprint.requirements.find(r=>r.source_node_id===node.id&&r.kind===kind);return need?blueprint.bindings.find(b=>b.requirement_id===need.id):undefined;};
  const role=reference('business_role'),capability=reference('enterprise_capability'),kind=current.kind==='human_task'?'human':'action';
  if(kind!==node.kind||(role?.reference.resource_id??'')!==node.roleRef||!!role!==!!node.roleConfirmed||(capability?.reference.resource_id??'')!==node.capabilityRef)throw new DataError('unsupported','当前节点编辑不能改写角色、能力或节点种类');
  const rule=node.precondition.trim()||null;
  if(rule&&!blueprint.rules.some(r=>r.id===rule))throw new DataError('validation','前置条件必须引用当前业务蓝图中已定义的业务规则 ID');
  const escape=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const xml=workflow.bpmn_xml.replace(/<(?:[\w.-]+:)?(?:userTask|manualTask|serviceTask|sendTask|receiveTask)\b[^>]*>/g,tag=>{
   if(tag.match(/\bid\s*=\s*["']([^"']+)["']/)?.[1]!==node.id)return tag;
   return /\bname\s*=/.test(tag)?tag.replace(/\bname\s*=\s*(["']).*?\1/,()=> 'name="'+escape(node.name)+'"'):tag.replace(/\s*\/?>$/,ending=>' name="'+escape(node.name)+'"'+ending);
  });
  return this.repository.save(record,{...blueprint,workflow:{...workflow,revision:workflow.revision+1,bpmn_xml:xml,nodes:workflow.nodes.map(n=>n.id===node.id?{...n,name:node.name,execution_mode:node.mode,precondition_rule_id:rule}:n)}});
 }
 async proposeReminder(record:RecordModel,nodeId:string,hours:number,description:string){
  const blueprint=realBlueprint(record);
  if(!blueprint.workflow?.nodes.some(n=>n.id===nodeId)||!Number.isInteger(hours)||hours<1||hours*60>5256000||!description.trim())throw new DataError('validation','请选择节点并填写有效提醒时限与说明');
  return this.repository.propose(record,{statement:description,operations:[
   {kind:'set_configuration',value:{...blueprint.configuration,sla:[...blueprint.configuration.sla.filter(s=>s.node_id!==nodeId),{node_id:nodeId,deadline_minutes:hours*60,calendar:null}]}},
   {kind:'detect_need',value:{kind:'channel',description:description.trim(),mandatory:true}},
  ]});
 }
}
