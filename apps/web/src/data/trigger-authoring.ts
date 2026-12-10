import {decodeBlueprint,proposalDefinition,realBlueprint} from './business-api';
import {canonicalCapabilityValue} from './business-capability-authoring';
import type {BusinessBlueprint,Configuration,Interview} from './business-modeling-contract';
import {DataError,type RecordModel} from './contracts';
import {decodePluginRuntime,type PluginRuntimeBinding} from './plugin-runtime-contract';
import { randomId } from './webcrypto';
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(message='触发器提案无法核实')=>new DataError('validation',message);
export function triggerInterview(record:RecordModel,definition:Configuration['triggers'][number],binding:PluginRuntimeBinding):Interview {
 const before=realBlueprint(record),parameters=Object.fromEntries(binding.parameters.map(p=>[p.name,p.value]));
 if(record.status!=='Draft'||before.schema_version==='1'||before.requirements.some(r=>!r.confirmed)||binding.mechanism!=='trigger'||binding.node_id!==null||binding.calendar!==null||binding.channel!==null||definition.kind==='manual'||!definition.name.trim()||parameters.trigger_name!==definition.name||definition.kind==='schedule'&&(!definition.schedule||!Number.isFinite(Date.parse(definition.schedule))||Date.parse(definition.schedule)<=Date.now()||definition.timezone!=='UTC')||definition.kind==='event'&&(definition.event_name!=='task.completed'||!parameters.source_business_id||!parameters.source_version_id||!parameters.source_node_id))throw fail('请核对触发类型、时间或来源版本与任务');
 const previous=before.schema_version==='5'?before.plugin_runtime.bindings:[],matches=previous.filter(b=>b.mechanism==='trigger'&&b.parameters.some(p=>p.name==='trigger_name'&&p.value===definition.name));
 if(matches.length>1||before.configuration.triggers.some(t=>t.name===definition.name&&t.kind==='manual'))throw fail('触发器名称冲突');
 const value=decodePluginRuntime({bindings:[...previous.filter(b=>b.id!==matches[0]?.id),{...binding,id:matches[0]?.id??binding.id}]}),configuration={...before.configuration,triggers:[...before.configuration.triggers.filter(t=>t.name!==definition.name),definition]};
 if(before.schema_version==='5'&&equal(value,before.plugin_runtime)&&equal(configuration,before.configuration))throw fail('触发器配置未变化');
 return {statement:'配置触发器 '+definition.name+'。\n请求标识：'+randomId(),operations:[{kind:'set_configuration',value:configuration},{kind:'set_plugin_runtime',value}]};
}
export function triggerProposal(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string):BusinessBlueprint {
 const d=proposalDefinition(proposal),before=realBlueprint(base),[c,p]=interview.operations;
 if(interview.operations.length!==2||c.kind!=='set_configuration'||p.kind!=='set_plugin_runtime'||!equal({...c.value,triggers:before.configuration.triggers},before.configuration)||d.actor_id!==actor||d.business_id!==base.id||d.base_revision!==base.revision||!equal(d.interview,interview))throw fail();
 const expected=decodeBlueprint({...before,schema_version:'5',configuration:c.value,plugin_runtime:p.value});
 if(!equal(d.proposed,expected)||d.diff.some(part=>!['schema_version','plugin_runtime','configuration'].includes(part.section)||!equal(JSON.parse(part.before),Reflect.get(before,part.section)??null)||!equal(JSON.parse(part.after),Reflect.get(expected,part.section))))throw fail();
 return expected;
}
