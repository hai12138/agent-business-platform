import type { RecordModel } from '../data/contracts';

/** Display labels only. Never use them as stored values, comparison keys or command inputs. */
function label(labels:Readonly<Record<string,string>>,value:string):string {
 return Object.prototype.hasOwnProperty.call(labels,value)?labels[value]:value;
}
const fieldTypes={string:'文本',text:'文本',integer:'整数',decimal:'小数',boolean:'布尔值',date:'日期',datetime:'日期时间',choice:'选项',file:'文件',array:'数组',number:'数字',object:'对象'};
const resourceKinds={business_role:'业务角色',data_source:'数据源',enterprise_capability:'企业能力',model:'模型',credential:'凭据',service_identity:'服务身份',knowledge_asset:'知识资产',plugin:'插件',channel:'渠道',business_permission_policy:'业务权限策略',data_egress_policy:'数据出域策略',workflow:'流程'};
const states={'Draft':'草稿','Frozen':'已冻结','Published':'已发布','Ready':'就绪','Confirmed':'已确认','Conflict':'冲突','Needs Confirmation':'待确认','NeedsConfirmation':'待确认','Missing Dependency':'缺少依赖','MissingDependency':'缺少依赖','Not Applicable':'不适用','NotApplicable':'不适用','Design Ready':'设计就绪','Test Ready':'测试就绪','Production Ready':'生产就绪',enabled:'启用',disabled:'停用'};
const capabilityKinds={Query:'查询',Action:'操作',Event:'事件'};
const testStates={passed:'已通过',failed:'未通过'};
const commandStates={pending:'待处理',dispatching:'派发中',succeeded:'已成功',failed:'已失败',outcome_unknown:'结果未知'};
const sections={'Workflow':'流程','Business Rule':'业务规则','Data / UI Schema':'数据与界面结构','Business Permission':'业务权限','Role / Enterprise Binding':'角色与企业资源绑定','Dependency Snapshot':'依赖快照','SLA':'服务时限','SLA / 日历':'服务时限 / 日历'};
const evidence={authoritative:'当前服务事实',synthetic:'合成验证'};
const facts={'Enterprise Capability':'企业能力','Business Required Knowledge':'业务必需知识',workflow:'流程','workflow/executable':'流程执行规则',data_schema:'数据结构',status_model:'业务状态模型',requirements:'资源需求',production_evidence:'生产环境证据',runtime_capability_evidence:'运行能力证据',permission_policies:'业务权限策略','configuration/plugins':'插件配置','configuration/credentials':'凭据配置','configuration/notifications':'通知配置','plugin_runtime/qualification':'插件运行资格'};
export const displayBusinessFieldType=(value:string)=>label(fieldTypes,value);
export const displayBusinessResourceKind=(value:string)=>label(resourceKinds,value);
export const displayBusinessState=(value:string)=>label(states,value);
export const displayBusinessCapabilityKind=(value:string)=>label(capabilityKinds,value);
export const displayBusinessTestState=(value:string)=>label(testStates,value);
export const displayBusinessCommandState=(value:string)=>label(commandStates,value);
export const displayBusinessSection=(value:string)=>label(sections,value);
export const displayBusinessEvidence=(value:string)=>label(evidence,value);

/** Only the generated structured-business revision caption is a label, not a version identity. */
export function displayBusinessVersion(record:RecordModel):string {
 const value=String(record.fields.version);
 if(record.module==='businesses'&&typeof record.fields.s2_blueprint==='string'&&(record.status==='Draft'||record.status==='Frozen')&&value===record.status+' · r'+record.revision)return displayBusinessState(record.status)+' · r'+record.revision;
 return value;
}

/** Translate only known fact-key shapes; preserve all embedded IDs and unknown keys. */
export function displayBusinessFact(value:string):string {
 if(Object.prototype.hasOwnProperty.call(facts,value))return label(facts,value);
 const patterns:[RegExp,string][]=[
  [/^requirement\/([^/]+)$/,'资源需求 / $1'],
  [/^requirements\/([^/]+)$/,'资源需求绑定 / $1'],
  [/^node\/([^/]+)\/role$/,'节点 / $1 / 角色'],
  [/^node\/([^/]+)\/capability$/,'节点 / $1 / 企业能力'],
  [/^node\/([^/]+)\/knowledge\/(.+)$/,'节点 / $1 / 知识 / $2'],
  [/^field\/([^/]+)\/egress$/,'字段 / $1 / 数据出域策略'],
  [/^fields\/([^/]+)\/source$/,'字段 / $1 / 数据源'],
  [/^fields\/([^/]+)\/egress$/,'字段 / $1 / 数据出域策略'],
  [/^workflow\/([^/]+)\/permission$/,'流程节点 / $1 / 权限'],
  [/^configuration\/sla\/([^/]+)$/,'服务时限配置 / $1'],
  [/^runtime\/([^/]+)\/capability$/,'运行节点 / $1 / 企业能力'],
  [/^capabilities\/([^/]+)\/permission$/,'业务能力 / $1 / 权限'],
  [/^capabilities\/([^/]+)\/roles\/([^/]+)$/,'业务能力 / $1 / 角色 / $2'],
  [/^plugin_runtime\/([^/]+)\/manifest$/,'插件运行 / $1 / 清单'],
  [/^plugin_runtime\/([^/]+)\/service_identity$/,'插件运行 / $1 / 服务身份'],
  [/^plugin_runtime\/([^/]+)\/calendar$/,'插件运行 / $1 / 日历'],
  [/^plugin_runtime\/([^/]+)\/channel$/,'插件运行 / $1 / 渠道'],
  [/^plugin_runtime\/([^/]+)\/parameters\/([^/]+)$/,'插件运行 / $1 / 参数 / $2'],
 ];
 const match=patterns.find(([pattern])=>pattern.test(value));
 return match?value.replace(match[0],match[1]):value;
}
