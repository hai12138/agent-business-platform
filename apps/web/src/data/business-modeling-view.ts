import type { RecordModel } from './contracts';
import type { BusinessBlueprint,BusinessVersion } from './business-modeling-contract';
import { adaptBusiness,proposalDefinition } from './business-api';

export const definitionLabels:Record<string,string>={metadata:'业务目标',workflow:'流程定义',fields:'数据字段',ui_fields:'表单表现',rules:'业务规则',statuses:'业务状态',transitions:'状态映射',requirements:'资源需求',bindings:'已确认引用',configuration:'运行配置定义',capabilities:'对外能力声明',permission_policies:'权限策略引用'};

/** Human-readable projection of authoritative structured definitions, never editable domain facts. */
export function describeDefinition(blueprint:BusinessBlueprint):Record<string,string>{
 return {
  metadata:blueprint.metadata.name+' · '+blueprint.metadata.purpose,
  workflow:blueprint.workflow?.nodes.map(n=>n.name).join(' → ')||'无流程定义',
  fields:blueprint.fields.map(f=>f.name+' / '+f.field_type+' / '+f.classification).join('；')||'无字段',
  ui_fields:blueprint.ui_fields.map(f=>f.label+' / '+(f.editable?'可编辑':'只读')).join('；')||'无表单定义',
  rules:blueprint.rules.map(r=>r.name+' → '+r.decision).join('；')||'无规则',
  statuses:blueprint.statuses.map(s=>s.label+(s.initial?'（初始）':'')+(s.terminal?'（终态）':'')).join(' → ')||'无业务状态',
  transitions:blueprint.transitions.map(t=>(blueprint.statuses.find(s=>s.id===t.from_id)?.label??t.from_id)+' → '+(blueprint.statuses.find(s=>s.id===t.to_id)?.label??t.to_id)).join('；')||'无状态映射',
  requirements:blueprint.requirements.map(r=>r.description+' / '+r.kind).join('；')||'无资源需求',
  bindings:blueprint.bindings.map(b=>b.reference.resource_id+' @ '+b.reference.version).join('；')||'无已确认绑定',
  configuration:[...blueprint.configuration.sla.map(s=>(blueprint.workflow?.nodes.find(n=>n.id===s.node_id)?.name??s.node_id)+'：'+s.deadline_minutes+' 分钟'),...blueprint.configuration.triggers.map(t=>t.name+'（'+t.kind+'）'),...blueprint.configuration.notifications.map(n=>n.event_name+'：'+n.message),'插件 '+blueprint.configuration.plugins.length+' · 指标 '+blueprint.configuration.metrics.length+' · 视图 '+blueprint.configuration.views.length].join('；'),
  capabilities:blueprint.capabilities.map(c=>c.name+' / '+c.kind+' / '+c.version).join('；')||'无能力声明',
  permission_policies:blueprint.permission_policies.map(p=>p.resource_id+' @ '+p.version).join('；')||'无权限引用',
 };
}
export function proposalSections(record:RecordModel,current:BusinessBlueprint){
 const proposal=proposalDefinition(record),before=describeDefinition(current),after=describeDefinition(proposal.proposed);
 return proposal.diff.map(d=>({section:d.section,before:before[d.section]??d.before,after:after[d.section]??d.after}));
}
export function versionRecord(current:RecordModel,version:BusinessVersion):RecordModel{
 const projection=adaptBusiness({id:version.business_id,draft_id:current.fields.draft_id,owner_id:current.fields.owner,revision:version.revision,blueprint:version.blueprint,created_at:version.frozen_at,updated_at:version.frozen_at});
 return {...projection,id:version.id,status:'Frozen',fields:{...projection.fields,version:'Frozen · r'+version.revision,business_id:version.business_id,integrity_hash:version.integrity_hash}};
}
