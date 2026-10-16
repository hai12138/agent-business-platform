/** Display-only projections. Never use translated labels in commands or definition comparisons. */
function label(labels:Readonly<Record<string,string>>,value:string):string {
 return Object.prototype.hasOwnProperty.call(labels,value)?labels[value]:value;
}
const types={text:'文本',string:'文本',integer:'整数',decimal:'小数',number:'数字',boolean:'布尔值',date:'日期',datetime:'日期时间',choice:'选项',file:'文件'};
const resources={business_role:'业务角色',data_source:'数据源',enterprise_capability:'企业能力',model:'模型',credential:'凭据',service_identity:'服务身份',knowledge_asset:'知识资产',plugin:'插件',channel:'渠道',business_permission_policy:'业务权限策略',data_egress_policy:'数据出域策略'};
const parameters={...types,...resources};
const capabilityKinds={Query:'查询',Action:'操作',Event:'事件'};
const classifications={Public:'公开',Internal:'内部',Sensitive:'敏感',Restricted:'受限'};
const mechanisms={sla:'服务时限',calendar:'日历',trigger:'触发',notification:'通知'};
const triggers={manual:'手动',event:'事件',schedule:'定时'};
const aggregates={count:'计数',sum:'求和',average:'平均值',minimum:'最小值',maximum:'最大值'};
const sections={'SLA / 日历':'服务时限 / 日历'};

export const displayDefinitionType=(value:string)=>label(types,value);
export const displayDefinitionResourceKind=(value:string)=>label(resources,value);
export const displayDefinitionParameterType=(value:string)=>label(parameters,value);
export const displayDefinitionCapabilityKind=(value:string)=>label(capabilityKinds,value);
export const displayDefinitionClassification=(value:string)=>label(classifications,value);
export const displayDefinitionMechanism=(value:string)=>label(mechanisms,value);
export const displayDefinitionTriggerKind=(value:string)=>label(triggers,value);
export const displayDefinitionAggregate=(value:string)=>label(aggregates,value);
export const displayDefinitionSection=(value:string)=>label(sections,value);
