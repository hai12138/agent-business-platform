/** Display only: never use these labels in commands, contracts, filtering or stored facts. */
const labels:Readonly<Record<string,string>>={
 Query:'查询',Action:'操作',Event:'事件',enterprise:'企业',business:'业务',TEST:'测试环境',PROD:'生产环境',
 Detected:'已发现',Candidate:'候选',Review:'审查中',Test:'测试中',Published:'已发布',Disabled:'已停用',Deprecated:'已弃用',Draft:'草稿',Frozen:'已冻结',Archived:'已归档',Enabled:'已启用',Installed:'已安装','Security Review':'安全审查',
 enabled:'启用',disabled:'停用',archived:'已归档',active:'有效',inactive:'无效',success:'成功',failed:'失败',queued:'已排队',running:'运行中',completed:'已完成',rejected:'已拒绝',dispatching:'发送中',passed:'通过',result_unknown:'结果未知',unknown:'未知',
 Ready:'就绪',Confirmed:'已确认',Conflict:'冲突','Needs Confirmation':'待确认',NeedsConfirmation:'待确认','Missing Dependency':'缺少依赖',MissingDependency:'缺少依赖','Not Applicable':'不适用',NotApplicable:'不适用','Design Ready':'设计就绪','Test Ready':'测试就绪','Production Ready':'生产就绪',Pending:'待处理',Error:'错误',unbound:'已解绑',
 businesses:'业务',agents:'智能体','platform-roles':'平台角色','business-roles':'业务角色',knowledge:'知识',requirements:'知识需求','data-sources':'数据源',capabilities:'能力',events:'事件',plugins:'插件',assets:'资产',models:'模型',policies:'策略',deployments:'部署',channels:'渠道',instances:'业务实例',work:'我的工作',documents:'文档',tests:'测试',
 PASS:'通过','预期拒绝 PASS':'预期拒绝通过','Simulation / Mock':'模拟预览',
};
export function resourceDisplay(value:unknown):string{
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(labels,key)?labels[key]:key;
}
const pluginLabels:Readonly<Record<string,string>>={
 sla:'服务时限',calendar:'日历',trigger:'触发器',notification:'通知',boolean:'布尔值',integer:'整数',text:'文本',resource_reference:'资源引用',
 plugin:'插件',service_identity:'服务身份',channel:'渠道',data_egress_policy:'数据外发策略',
 'Capability Provider':'企业能力提供方',Service:'服务','Built-in':'内置',compatible:'兼容',Approved:'已批准',
};
/** Plugin metadata only; never translate arbitrary names, schemas or stored values. */
export function pluginDisplay(value:unknown):string{
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(pluginLabels,key)?pluginLabels[key]:resourceDisplay(value);
}
const contentOperations:Readonly<Record<string,string>>={
 'file.create':'上传文件','file.disable':'停用文件','knowledge_asset.create':'创建知识草稿',
 'knowledge_asset.update':'更新知识草稿','knowledge_asset.ingest':'记录处理请求','knowledge_asset.disable':'停用知识库',
};
/** Receipt labels only; the original operation continues to identify commands and recovery. */
export function contentOperationDisplay(value:string):string{
 return Object.prototype.hasOwnProperty.call(contentOperations,value)?contentOperations[value]:value;
}
/** Match Status using the original value so localization cannot change a badge's meaning. */
export function resourceTone(value:string){
 return /^(Ready|Confirmed|Published|enabled|active|success|通过|已发布|运行中|已完成|启用)$/.test(value)?'green':/Conflict|Error|failed|失败|异常/.test(value)?'red':/Missing|Needs|Draft|Pending|待|草稿/.test(value)?'amber':/disabled|archived|inactive|停用/.test(value)?'muted':'blue';
}
const documentErrors:Readonly<Record<string,string>>={
 document_text_unavailable:'未提取到文字；扫描件暂不支持 OCR，请提供文本版文件。',
 document_password_required:'文件已加密，请上传无需密码的文本版本。',
 document_parse_failed:'无法解析此文档；原文件仍保留，请检查文件格式。',
 document_page_limit:'文档超过单次预览范围（最多 100 页）。',
 document_text_limit:'提取文字超过当前容量范围。',
 document_original_changed:'原文件摘要不一致，请重新读取。',
};
export function resourceError(value:string):string{
 if(Object.prototype.hasOwnProperty.call(documentErrors,value))return documentErrors[value];
 return /^[A-Za-z_][A-Za-z0-9_.:-]*$/.test(value)?'资源操作未完成，请核对当前状态（错误码：'+value+'）':value;
}
