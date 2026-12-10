import {decodeBlueprint,proposalDefinition,realBlueprint} from './business-api';
import {canonicalCapabilityValue} from './business-capability-authoring';
import type {BusinessBlueprint,Interview} from './business-modeling-contract';
import {DataError,type RecordModel} from './contracts';
import {decodePluginRuntime,type PluginRuntimeBinding} from './plugin-runtime-contract';
import { randomId } from './webcrypto';
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(message='SLA 提案无法核实')=>new DataError('validation',message);
export function slaInterview(record:RecordModel,binding:PluginRuntimeBinding):Interview {
 const before=realBlueprint(record),minutes=binding.parameters.find(p=>p.name==='deadline_minutes')?.value;
 if(record.status!=='Draft'||before.schema_version==='1'||before.requirements.some(r=>!r.confirmed)||binding.mechanism!=='sla'||!binding.node_id||!before.runtime_definition?.human_tasks.some(t=>t.node_id===binding.node_id)||typeof minutes!=='number'||!Number.isSafeInteger(minutes)||minutes<1||minutes>525600)throw fail('请选择当前任务并填写 1–525600 分钟');
 const previous=before.schema_version==='5'?before.plugin_runtime.bindings:[],matches=previous.filter(b=>b.mechanism==='sla'&&b.node_id===binding.node_id);
 if(matches.length>1)throw fail('此节点有多条 SLA 配置');
 const value=decodePluginRuntime({bindings:[...previous.filter(b=>b.id!==matches[0]?.id),{...binding,id:matches[0]?.id??binding.id}]}),configuration={...before.configuration,sla:[...before.configuration.sla.filter(s=>s.node_id!==binding.node_id),{node_id:binding.node_id,deadline_minutes:minutes,calendar:binding.calendar??null}]};
 if(before.schema_version==='5'&&equal(value,before.plugin_runtime)&&equal(configuration,before.configuration))throw fail('SLA 配置未变化');
 return {statement:'配置节点 '+binding.node_id+' 的 SLA 到期提醒。\n请求标识：'+randomId(),operations:[{kind:'set_configuration',value:configuration},{kind:'set_plugin_runtime',value}]};
}
export function slaProposal(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string):BusinessBlueprint {
 const d=proposalDefinition(proposal),before=realBlueprint(base),[c,p]=interview.operations;
 if(interview.operations.length!==2||c.kind!=='set_configuration'||p.kind!=='set_plugin_runtime'||!equal({...c.value,sla:before.configuration.sla},before.configuration)||d.actor_id!==actor||d.business_id!==base.id||d.base_revision!==base.revision||!equal(d.interview,interview))throw fail();
 const expected=decodeBlueprint({...before,schema_version:'5',configuration:c.value,plugin_runtime:p.value});
 if(!equal(d.proposed,expected)||d.diff.some(part=>!['schema_version','plugin_runtime','configuration'].includes(part.section)||!equal(JSON.parse(part.before),Reflect.get(before,part.section)??null)||!equal(JSON.parse(part.after),Reflect.get(expected,part.section))))throw fail();
 return expected;
}
