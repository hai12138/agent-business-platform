import { platformId } from './access';
import { adaptBusiness,decodeBlueprint } from './business-api';
import type { BusinessDto,DataField } from './business-modeling-contract';
import type { BusinessField,BusinessNode } from './business-workspace';
import { DataError,type RecordModel,type Repository } from './contracts';

/** Only Analyst-created synthetic Drafts opt in; existing legacy Mock records keep their contract. */
export function isAnalystMockDraft(record:RecordModel):boolean{return record.source==='mock'&&record.module==='businesses'&&typeof record.fields.s2_blueprint==='string'&&typeof record.fields.analyst_created_at==='string'&&!record.fields.derived_from;}
function invalid(message='字段配置不符合现有结构化契约'):never{throw new DataError('validation',message);}
function fieldType(value:string):DataField['field_type']{const type=value==='string'?'text':value,known:readonly DataField['field_type'][]=['text','integer','decimal','boolean','date','datetime','choice','file'];for(const item of known)if(type===item)return item;throw new DataError('unsupported','结构化数据契约不支持该字段类型');}
function validation(text:string):DataField['validation']{
 let value:unknown={};if(text.trim())try{value=JSON.parse(text);}catch{return invalid('字段校验使用结构化约束，例如 {"minimum":1}');}
 if(!value||typeof value!=='object'||Array.isArray(value))return invalid();
 const row:Record<string,unknown>=Object.fromEntries(Object.entries(value));
 if(Object.keys(row).some(key=>!['minimum','maximum','min_length','max_length','choices'].includes(key)))return invalid();
 const number=(name:string,integer=false):number|null=>{const current=row[name]??null;if(current===null)return null;if(typeof current!=='number'||!Number.isFinite(current)||integer&&(!Number.isInteger(current)||current<0||current>100000))return invalid();return current;};
 const minimum=number('minimum'),maximum=number('maximum'),min_length=number('min_length',true),max_length=number('max_length',true),choices=row.choices??[];
 if(minimum!==null&&maximum!==null&&minimum>maximum||min_length!==null&&max_length!==null&&min_length>max_length||!Array.isArray(choices)||!choices.every((choice):choice is string=>typeof choice==='string'))return invalid();
 return {minimum,maximum,min_length,max_length,choices:[...choices]};
}
function canonical(value:unknown):unknown{if(Array.isArray(value))return value.map(canonical);if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,value])=>[key,canonical(value)]));return value;}
function projectionFields(record:RecordModel):string{const value:unknown=JSON.parse(String(record.fields.blueprint));if(!value||typeof value!=='object'||!('fields' in value)||!Array.isArray(value.fields))return invalid();return JSON.stringify(value.fields);}

/** A single typed mutation and its legacy display projection share one optimistic atomic commit. */
export class StructuredMockBusinessWorkspace {
 constructor(private readonly repository:Repository){}
 async saveNode(record:RecordModel,node:BusinessNode):Promise<RecordModel>{
  const current=await this.repository.get('businesses',record.id);
  if(!isAnalystMockDraft(current)||current.status!=='Draft'||current.revision!==record.revision)throw new DataError('conflict','草稿基础修订已变化，请保留输入并重新确认');
  const blueprint=decodeBlueprint(JSON.parse(String(current.fields.s2_blueprint))),workflow=blueprint.workflow;
  const dto:BusinessDto={id:current.id,draft_id:platformId(current.fields.draft_id),owner_id:platformId(current.fields.owner),revision:current.revision,blueprint,created_at:String(current.fields.analyst_created_at),updated_at:current.updatedAt};
  const existingProjection=adaptBusiness(dto);
  if(current.name!==existingProjection.name||current.description!==existingProjection.description||current.fields.bpmn_xml!==existingProjection.fields.bpmn_xml||JSON.stringify(canonical(JSON.parse(String(current.fields.blueprint))))!==JSON.stringify(canonical(JSON.parse(String(existingProjection.fields.blueprint)))))throw new DataError('conflict','请先处理已有未同步的设计器改动，节点保存不能覆盖其他手工修改');
  const previous=workflow?.nodes.find(item=>item.id===node.id),name=node.name.trim(),rule=node.precondition.trim()||null;
  if(!workflow||!previous||!name||name.length>160||!['internal','external','hybrid'].includes(node.mode))return invalid('节点配置不符合现有结构化契约');
  if(previous.kind!=='human_task'&&previous.kind!=='capability')throw new DataError('unsupported','当前节点编辑只支持已有 Human Task 或 Capability 节点');
  const displayed=JSON.parse(String(current.fields.blueprint)) as {nodes?:BusinessNode[]};
  const shown=displayed.nodes?.find(item=>item.id===node.id);
  if(!shown||shown.roleRef!==node.roleRef||shown.capabilityRef!==node.capabilityRef||shown.kind!==node.kind||!!shown.roleConfirmed!==!!node.roleConfirmed)throw new DataError('unsupported','当前节点编辑不能改写角色、能力或节点种类');
  if(rule&&!blueprint.rules.some(item=>item.id===rule))return invalid('前置条件必须引用当前 Blueprint 中已定义的 Business Rule ID');
  const escape=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');let matches=0;
  const xml=workflow.bpmn_xml.replace(/<(?:[\w.-]+:)?(?:userTask|manualTask|serviceTask|sendTask|receiveTask)\b[^>]*>/g,tag=>{
   if(tag.match(/\bid\s*=\s*["']([^"']+)["']/)?.[1]!==node.id)return tag;matches++;
   return /\bname\s*=/.test(tag)?tag.replace(/\bname\s*=\s*(["']).*?\1/,()=> 'name="'+escape(name)+'"'):tag.replace(/\s*\/?>$/,ending=>' name="'+escape(name)+'"'+ending);
  });
  if(matches!==1)throw new DataError('unsupported','节点与 BPMN 的映射不唯一，不能静默改写流程');
  const next={...blueprint,workflow:{...workflow,revision:workflow.revision+1,bpmn_xml:xml,nodes:workflow.nodes.map(item=>item.id===node.id?{...item,name,execution_mode:node.mode,precondition_rule_id:rule}:item)}};
  const projected=adaptBusiness({...dto,revision:current.revision+1,blueprint:next,updated_at:new Date().toISOString()});
  return (await this.repository.commit({updates:[{...current,...projected,source:'mock',revision:current.revision,fields:{...current.fields,...projected.fields,schema:projectionFields(projected)}}],creates:[]})).updated[0];
 }
 async saveField(record:RecordModel,field:BusinessField):Promise<RecordModel>{
  const current=await this.repository.get('businesses',record.id);
  if(!isAnalystMockDraft(current)||current.status!=='Draft'||current.revision!==record.revision)throw new DataError('conflict','草稿基础修订已变化，请保留输入并重新确认');
  const blueprint=decodeBlueprint(JSON.parse(String(current.fields.s2_blueprint)));
  const dto:BusinessDto={id:current.id,draft_id:platformId(current.fields.draft_id),owner_id:platformId(current.fields.owner),revision:current.revision,blueprint,created_at:String(current.fields.analyst_created_at),updated_at:current.updatedAt};
  const existingProjection=adaptBusiness(dto);
  if(current.name!==existingProjection.name||current.description!==existingProjection.description||current.fields.bpmn_xml!==existingProjection.fields.bpmn_xml||JSON.stringify(canonical(JSON.parse(String(current.fields.blueprint))))!==JSON.stringify(canonical(JSON.parse(String(existingProjection.fields.blueprint)))))throw new DataError('conflict','请先处理已有未同步的设计器改动，字段保存不能覆盖其他手工修改');
  const identifier=platformId(field.id),name=field.name.trim(),code=field.code.trim(),previous=blueprint.fields.find(item=>item.id===identifier),ui=blueprint.ui_fields.find(item=>item.field_id===identifier);
  if(!name||name.length>160||code.length>100||!/^[A-Za-z][A-Za-z0-9_]*$/.test(code)||blueprint.fields.some(item=>item.id!==identifier&&item.code===code))return invalid('字段名称或编码无效，编码必须唯一');
  if(typeof field.required!=='boolean'||typeof field.sensitive!=='boolean'||field.nodes.length>300||field.nodes.some(id=>!blueprint.workflow?.nodes.some(node=>node.id===id)))return invalid('字段节点引用无效');
  const modeled:DataField={id:identifier,name,code,field_type:fieldType(field.type),required:field.required,validation:validation(field.validation),classification:field.sensitive?(previous?.classification==='Restricted'?'Restricted':'Sensitive'):previous?.classification==='Public'?'Public':'Internal',source:previous?.source??{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null},egress_policy:previous?.egress_policy??null};
  const fields=previous?blueprint.fields.map(item=>item.id===identifier?modeled:item):[...blueprint.fields,modeled];if(fields.length>200)return invalid('字段数量超出现有契约限制');
  const updatedUi={field_id:identifier,label:name,section:ui?.section??'details',order:ui?.order??blueprint.ui_fields.length,visible:ui?.visible??true,editable:ui?.editable??true,node_ids:[...field.nodes]};
  const next={...blueprint,fields,ui_fields:ui?blueprint.ui_fields.map(item=>item.field_id===identifier?updatedUi:item):[...blueprint.ui_fields,updatedUi]},projected=adaptBusiness({...dto,revision:current.revision+1,blueprint:next,updated_at:new Date().toISOString()});
  return (await this.repository.commit({updates:[{...current,...projected,source:'mock',revision:current.revision,fields:{...current.fields,...projected.fields,schema:projectionFields(projected)}}],creates:[]})).updated[0];
 }
}
