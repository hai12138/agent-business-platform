import {userDisplay} from './user-display';
export {userDisplay as adminRuntimeState} from './user-display';
import {userError} from './user-display';
export {userTone as adminTone} from './user-display';

/** Finite display labels; requests, authorization and persisted values keep their original keys. */
const states:Readonly<Record<string,string>>={
 enabled:'启用',disabled:'停用',archived:'已归档',deleted:'已删除',active:'有效',inactive:'无效',unbound:'已解绑',
 success:'成功',failed:'失败',Pending:'待处理',Conflict:'冲突',pending:'待处理',unmapped:'待映射',conflict:'冲突',Draft:'草稿',
};
const principals:Readonly<Record<string,string>>={human:'人员',service:'服务身份'};
const userImportFields:Readonly<Record<string,string>>={name:'姓名',phone:'手机号',department:'部门'};
const organizationImportFields:Readonly<Record<string,string>>={name:'名称',code:'编码',parent:'父级'};
const importRoleStates:Readonly<Record<string,string>>={enabled:'启用',disabled:'停用'};
const resources:Readonly<Record<string,string>>={
 audit_event:'审计记录',runtime_observation:'运行查询',
 platform_user:'平台用户',identity_provider:'身份提供方',identity_binding:'身份绑定',service_identity:'服务身份',service_identity_binding:'服务身份绑定',
 organization:'组织',organization_unit:'组织单元',organization_membership:'组织成员关系',external_organization_binding:'外部组织绑定',
 platform_role:'平台角色',business_role:'业务角色',platform_role_assignment:'平台角色分配',business_role_assignment:'业务角色分配',service_role_assignment:'服务角色分配',permission_policy:'权限策略',
 business_definition:'业务定义',business_publication:'业务发布',agent_definition:'智能体定义',agent_test_runtime:'智能体测试运行',runtime_test_instance:'测试流程实例',agent_release:'智能体发布',conversation_channel_binding:'会话渠道绑定',data_source:'数据源',enterprise_capability:'企业能力',data_egress_policy:'数据外发策略',
 model_registry:'模型注册表',model_credential:'模型凭据',model_policy:'模型策略',notification_channel:'通知渠道',plugin_manifest:'插件清单',file:'文件',knowledge_asset:'知识资产',workflow_deployment:'流程部署',
 menu_models:'模型菜单',installation_admin:'安装管理员权限',platform_user_profile:'人员资料',
};
const actions:Readonly<Record<string,string>>={terminate:'终止',export:'导出',capture:'准备候选',preflight:'预检',promote:'发布版本',rollback:'回滚',pause:'暂停',resume:'恢复',verify:'验证',read:'读取',create:'创建',update:'更新',delete:'删除',assign:'分配',revoke:'撤销',propose:'提议',confirm:'确认',bind:'绑定',freeze:'冻结',test:'测试',publish:'发布',disable:'停用',deploy:'部署',discover:'发现',review:'审查',deprecate:'弃用',test_connection:'测试连接',provision:'录入',use:'使用',ingest:'处理入库',enable:'启用',access:'访问'};
const scopes:Readonly<Record<string,string>>={self_owned:'当前主体所有',explicit_resources:'精确资源 ID',organization:'有效成员所属组织',organization_unit:'直接成员部门',organization_subtree:'成员部门及有效子树',all:'当前策略边界内全部'};
const effects:Readonly<Record<string,string>>={allow:'允许',deny:'明确拒绝'};
const environments:Readonly<Record<string,string>>={TEST:'测试环境',PROD:'生产环境',default:'默认环境'};
const permissions:Readonly<Record<string,string>>={
 'businesses.view':'业务中心 · 查看','businesses.edit':'业务中心 · 编辑','businesses.designer.view':'业务设计器 · 查看','businesses.designer.edit':'业务设计器 · 编辑',
 'businesses.designer.nodes.view':'节点配置 · 查看','businesses.designer.nodes.edit':'节点配置 · 编辑','businesses.designer.roles.view':'角色映射 · 查看','businesses.designer.roles.edit':'角色映射 · 编辑',
 'businesses.versions.view':'业务版本 · 查看','businesses.versions.edit':'业务版本 · 编辑','businesses.versions.publish':'业务版本 · 发布','integrations.view':'数据与集成 · 查看','integrations.edit':'数据与集成 · 编辑',
 'knowledge.view':'知识中心 · 查看','knowledge.edit':'知识中心 · 编辑','security.view':'组织与安全 · 查看','security.edit':'组织与安全 · 编辑','settings.view':'系统设置 · 查看','settings.edit':'系统设置 · 编辑',
};
function label(value:unknown,table:Readonly<Record<string,string>>){
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(table,key)?table[key]:key;
}
export function adminDisplay(value:unknown):string{return label(value,states);}
export function adminPrincipal(value:unknown):string{return label(value,principals);}
export function adminResource(value:unknown):string{return label(value,resources);}
export function adminAction(value:unknown):string{return label(value,actions);}
export function adminScope(value:unknown):string{return label(value,scopes);}
export function adminEffect(value:unknown):string{return label(value,effects);}
export function adminEnvironment(value:unknown):string{return label(value,environments);}
export function adminPermission(value:unknown):string{return label(value,permissions);}
export function adminImportField(value:unknown,kind:'user'|'organization'):string{return label(value,kind==='user'?userImportFields:organizationImportFields);}
export function adminImportRoleState(value:unknown):string{return label(value,importRoleStates);}
/** String(Error) is already used by preview editors; accept only a complete, bounded code. */
export function adminError(value:string):string{
 const wrapped=/^(?:Error|DataError): ([A-Za-z_][A-Za-z0-9_.:-]*)$/.exec(value);
 return userError(wrapped?wrapped[1]:value);
}

const dashboardTaskStates:Readonly<Record<string,string>>={unclaimed:'待领取',assigned:'已分配',in_progress:'处理中',completed:'已完成',cancelled:'已取消',intervention_required:'需人工介入'};
export function adminDashboardTaskState(value:unknown):string{return label(value,dashboardTaskStates);}
export function adminGovernanceValue(domain:string,value:unknown):string{return domain==='channel_fallback'?label(value,{'认证 H5':'认证移动端'}):String(value??'—');}

const traceMetrics:Readonly<Record<string,string>>={tokens:'词元用量',cost:'费用',latencyMs:'延迟（毫秒）',modelRef:'模型引用',policyRevision:'策略修订'};
const recoveryFields:Readonly<Record<string,string>>={eventId:'事件 ID',requestId:'外部请求',result:'结果',duplicate:'重复回传',compensation:'补偿'};
const auditFields:Readonly<Record<string,string>>={id:'记录 ID',event:'事件',actor:'主体',target:'目标',time:'时间'};
export function adminTraceMetric(value:unknown):string{return label(value,traceMetrics);}
export function adminRecoveryField(value:unknown):string{return label(value,recoveryFields);}
export function adminAuditField(value:unknown):string{return label(value,auditFields);}

const catalogFields:Readonly<Record<string,Readonly<Record<string,Readonly<Record<string,string>>>>>>={
 users:{principal_kind:principals},'platform-roles':{scope:{'control-plane':'控制面'}},'business-roles':{scope:{business:'业务'}},
 businesses:{readiness:{'Needs Confirmation':'待确认','Missing Dependency':'缺少依赖',Conflict:'冲突','Not Applicable':'不适用',Confirmed:'已确认',Ready:'就绪'}},
 knowledge:{index:{Ready:'就绪','Needs Confirmation':'待确认'}},
 'data-sources':{environment:environments},deployments:{environment:environments},
 capabilities:{scope:{enterprise:'企业',business:'业务'},kind:{Query:'查询',Action:'操作',Event:'事件'}},
 channels:{type:{Web:'网页',H5:'移动端',WeCom:'企业微信',Feishu:'飞书',API:'API'}},
 models:{type:{Chat:'对话生成',Embedding:'文本向量',Vision:'视觉理解',Reranker:'检索重排'}},
 plugins:{type:{'Capability Provider':'企业能力提供方',Service:'服务'}},
};
/** Module/field allowlist prevents transforming user text, contracts or business-instance states. */
export function adminCatalogField(module:string,key:string,value:unknown):string{
 if(!Object.prototype.hasOwnProperty.call(catalogFields,module)||!Object.prototype.hasOwnProperty.call(catalogFields[module],key))return String(value??'—');
 return label(value,catalogFields[module][key]);
}
const catalogStatuses:Readonly<Record<string,string>>={Detected:'已发现',Candidate:'候选',Review:'审查中',Test:'测试中',Disabled:'已停用',Deprecated:'已弃用',Archived:'已归档',Enabled:'已启用',Installed:'已安装','Security Review':'安全审查',queue_timeout:'排队超时',isolated:'已隔离',ignored:'已忽略'};
export function adminCatalogStatus(module:string,value:unknown):string{
 if(!['users','providers','bindings','platform-roles','business-roles','audit','businesses','agents','knowledge','requirements','data-sources','capabilities','events','plugins','assets','tests','deployments','channels','traces','models','policies'].includes(module))return String(value??'—');
 const raw=String(value??'—');return Object.prototype.hasOwnProperty.call(catalogStatuses,raw)?catalogStatuses[raw]:userDisplay(value);
}
