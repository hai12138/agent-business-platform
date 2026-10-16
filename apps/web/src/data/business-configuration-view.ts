import type { Configuration, ResourceReference } from './business-modeling-contract';
import {displayDefinitionAggregate,displayDefinitionTriggerKind} from './business-definition-display';

const reference=(value:ResourceReference|null)=>value?`${value.resource_id} @ ${value.version}`:'未设置';
const entries=(values:string[])=>values.length?values.join('\n'):'无';
/** Only displays the stored definition; it neither resolves resources nor certifies execution. */
export function describeConfiguration(value:Configuration):Record<keyof Configuration,string>{
 return {
  plugins:entries(value.plugins.map(p=>`插件 ${reference(p.plugin)}；凭据引用 ${reference(p.credential)}；参数 ${entries(p.settings.map(s=>`${s.name} = ${JSON.stringify(s.value)}`))}`)),
  triggers:entries(value.triggers.map(t=>`${t.name}；类型 ${displayDefinitionTriggerKind(t.kind)}；事件 ${t.event_name??'未设置'}；计划 ${t.schedule??'未设置'}；时区 ${t.timezone}`)),
  sla:entries(value.sla.map(s=>`节点 ${s.node_id}；期限 ${s.deadline_minutes} 分钟；日历引用 ${reference(s.calendar)}`)),
  notifications:entries(value.notifications.map(n=>`事件 ${n.event_name}；渠道 ${reference(n.channel)}；消息 ${JSON.stringify(n.message)}`)),
  metrics:entries(value.metrics.map(m=>`${m.name} [${m.id}]；聚合 ${displayDefinitionAggregate(m.aggregate)}；字段 ${m.field_id??'未设置'}`)),
  views:entries(value.views.map(v=>`${v.name} [${v.id}]；字段 ${entries(v.field_ids)}；状态 ${entries(v.status_ids)}`)),
 };
}
export const configurationLabels:Record<keyof Configuration,string>={plugins:'插件配置',triggers:'触发配置',sla:'SLA / 日历',notifications:'通知配置',metrics:'指标定义',views:'视图定义'};
function canonical(value:unknown):string{
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 if(value!==null&&typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([key,item])=>JSON.stringify(key)+':'+canonical(item)).join(',')+'}';
 return JSON.stringify(value);
}
export function configurationDiff(before:Configuration|undefined,after:Configuration){
 const previous=before?describeConfiguration(before):undefined,next=describeConfiguration(after);
 return (Object.keys(configurationLabels) as (keyof Configuration)[]).map(key=>({section:configurationLabels[key],before:previous?.[key]??'无基础配置',after:next[key],changed:!before||canonical(before[key])!==canonical(after[key])}));
}
