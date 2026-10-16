import {describeConfiguration,configurationLabels} from './business-configuration-view';
import type { RecordModel } from './contracts';
import type { BusinessBlueprint,BusinessVersion } from './business-modeling-contract';
import { adaptBusiness,decodeBlueprint,proposalDefinition,realBlueprint } from './business-api';
import type { PluginRuntimeConfiguration } from './plugin-runtime-contract';
import {displayDefinitionCapabilityKind,displayDefinitionClassification,displayDefinitionMechanism,displayDefinitionParameterType,displayDefinitionResourceKind,displayDefinitionSection,displayDefinitionType} from './business-definition-display';

export const definitionLabels:Record<string,string>={schema_version:'定义版本',plugin_runtime:'插件运行声明',runtime_definition:'任务运行定义',metadata:'业务目标',workflow:'流程定义',fields:'数据字段',ui_fields:'表单表现',rules:'业务规则',statuses:'业务状态',transitions:'状态映射',requirements:'资源需求',bindings:'已确认引用',configuration:'运行配置定义',capabilities:'对外能力声明',permission_policies:'权限策略引用'};

function describePlugins(configuration:PluginRuntimeConfiguration):string {
 const reference=(value:{resource_id:string;version:string}|null|undefined)=>value?value.resource_id+' @ '+JSON.stringify(value.version):'未声明';
 return configuration.bindings.map(binding=>[
  '绑定 ID：'+binding.id,
  '机制：'+displayDefinitionMechanism(binding.mechanism),
  '清单：'+reference(binding.manifest),
  '服务身份：'+reference(binding.service_identity),
  '原流程节点：'+JSON.stringify(binding.node_id??null),
  '日历：'+reference(binding.calendar),
  '渠道：'+reference(binding.channel),
  '参数：'+(binding.parameters.map(parameter=>parameter.name+' / '+displayDefinitionParameterType(parameter.resource_kind??typeof parameter.value)+' = '+JSON.stringify(parameter.value)).join('\n')||'无参数'),
 ].join('\n')).join('\n\n')||'无插件绑定';
}

/** Human-readable projection of authoritative structured definitions, never editable domain facts. */
export function describeDefinition(blueprint:BusinessBlueprint):Record<string,string>{
 return {
  schema_version:'v'+blueprint.schema_version,
  plugin_runtime:blueprint.schema_version==='5'?describePlugins(blueprint.plugin_runtime):'未声明（v1–v4）',
  runtime_definition:blueprint.schema_version==='1'?'未声明（v1）':JSON.stringify(blueprint.runtime_definition,null,2),
  metadata:blueprint.metadata.name+' · '+blueprint.metadata.purpose,
  workflow:blueprint.workflow?.nodes.map(n=>n.name).join(' → ')||'无流程定义',
  fields:blueprint.fields.map(f=>f.name+' / '+displayDefinitionType(f.field_type)+' / '+displayDefinitionClassification(f.classification)).join('；')||'无字段',
  ui_fields:blueprint.ui_fields.map(f=>f.label+' / '+(f.editable?'可编辑':'只读')).join('；')||'无表单定义',
  rules:blueprint.rules.map(r=>r.name+' → '+r.decision).join('；')||'无规则',
  statuses:blueprint.statuses.map(s=>s.label+(s.initial?'（初始）':'')+(s.terminal?'（终态）':'')).join(' → ')||'无业务状态',
  transitions:blueprint.transitions.map(t=>(blueprint.statuses.find(s=>s.id===t.from_id)?.label??t.from_id)+' → '+(blueprint.statuses.find(s=>s.id===t.to_id)?.label??t.to_id)).join('；')||'无状态映射',
  requirements:blueprint.requirements.map(r=>r.description+' / '+displayDefinitionResourceKind(r.kind)).join('；')||'无资源需求',
  bindings:blueprint.bindings.map(b=>b.reference.resource_id+' @ '+b.reference.version).join('；')||'无已确认绑定',
  configuration:Object.entries(describeConfiguration(blueprint.configuration)).map(([key,value])=>displayDefinitionSection(configurationLabels[key as keyof typeof configurationLabels])+'：'+value).join('\n'),
  capabilities:blueprint.capabilities.map(c=>c.name+' / '+displayDefinitionCapabilityKind(c.kind)+' / '+c.version).join('；')||'无能力声明',
  permission_policies:blueprint.permission_policies.map(p=>p.resource_id+' @ '+p.version).join('；')||'无权限引用',
 };
}
export interface DefinitionReview {sections:string[];previous:Record<string,string>;next:Record<string,string>;reviewable:boolean;error:string}
export function unavailableDefinitionReview():DefinitionReview {
 return {sections:[],previous:{},next:{},reviewable:false,error:'无法完整展示结构化差异，请重新读取提案后核实；当前不能接受变更。'};
}
/** Review every changed top-level definition as well as the server-declared diff. */
export function reviewDefinitionDiff(before:BusinessBlueprint,after:BusinessBlueprint,declared:string[]):DefinitionReview {
 try {
  decodeBlueprint(before);decodeBlueprint(after);
  if(!Array.isArray(declared)||declared.some(section=>typeof section!=='string'))return unavailableDefinitionReview();
  const keys=new Set([...Object.keys(before),...Object.keys(after)]);
  const changed=[...keys].filter(key=>JSON.stringify(Reflect.get(before,key))!==JSON.stringify(Reflect.get(after,key)));
  const sections=[...new Set([...declared,...changed])],previous=describeDefinition(before),next=describeDefinition(after);
  const reviewable=sections.length>0&&sections.every(section=>Object.hasOwn(previous,section)&&Object.hasOwn(next,section)&&Object.hasOwn(definitionLabels,section));
  return {sections,previous,next,reviewable,error:reviewable?'':unavailableDefinitionReview().error};
 }catch{return unavailableDefinitionReview();}
}
export function reviewProposalDefinition(record:RecordModel,proposal:RecordModel):DefinitionReview {
 try {
  const definition=proposalDefinition(proposal);
  return reviewDefinitionDiff(realBlueprint(record),definition.proposed,definition.diff.map(item=>item.section));
 }catch{return unavailableDefinitionReview();}
}
export function proposalSections(record:RecordModel,current:BusinessBlueprint){
 const proposal=proposalDefinition(record),before=describeDefinition(current),after=describeDefinition(proposal.proposed);
 return proposal.diff.map(d=>({section:d.section,before:before[d.section]??d.before,after:after[d.section]??d.after}));
}
export function versionRecord(current:RecordModel,version:BusinessVersion):RecordModel{
 const projection=adaptBusiness({id:version.business_id,draft_id:current.fields.draft_id,owner_id:current.fields.owner,revision:version.revision,blueprint:version.blueprint,created_at:version.frozen_at,updated_at:version.frozen_at});
 return {...projection,id:version.id,status:'Frozen',fields:{...projection.fields,version:'Frozen · r'+version.revision,business_id:version.business_id,integrity_hash:version.integrity_hash}};
}
