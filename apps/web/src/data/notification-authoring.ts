import {accessToken,platformId,type MemoryAccessToken} from './access';
import {decodeBlueprint,proposalDefinition,realBlueprint,type BusinessModelingRepository} from './business-api';
import {canonicalCapabilityValue} from './business-capability-authoring';
import type {BusinessBlueprint,Interview} from './business-modeling-contract';
import {DataError,HttpResponseError,type RecordModel} from './contracts';
import {decodePluginRuntime,type PluginRuntimeBinding} from './plugin-runtime-contract';
import { randomId, subtleDigest } from './webcrypto';
interface Store{getItem(key:string):string|null;setItem(key:string,value:string):void}
interface Pending{actor:string;business:string;revision:number;baseHash:string;interview:Interview;proposal:string|null;kind:'propose'|'confirm'}
type Model=Pick<BusinessModelingRepository,'get'|'history'|'resources'|'proposals'|'propose'|'confirm'>;
const equal=(a:unknown,b:unknown)=>canonicalCapabilityValue(a)===canonicalCapabilityValue(b);
const fail=(text='配置提案无法核实')=>new DataError('validation',text);
const confirmed=(blueprint:BusinessBlueprint):BusinessBlueprint=>({...blueprint,requirements:blueprint.requirements.map(r=>({...r,confirmed:true}))});
async function hash(v:unknown){return Array.from(new Uint8Array(await subtleDigest('SHA-256',new TextEncoder().encode(canonicalCapabilityValue(v)))),b=>b.toString(16).padStart(2,'0')).join('');}
export function notificationInterview(record:RecordModel,binding:PluginRuntimeBinding):Interview{
 const before=realBlueprint(record);if(record.status!=='Draft'||before.schema_version==='1'||before.requirements.some(r=>!r.confirmed)||!before.runtime_definition?.human_tasks.some(t=>t.node_id===binding.node_id))throw fail('请选择当前草稿的人员任务');
 const previous=before.schema_version==='5'?before.plugin_runtime.bindings:[];
 const matches=previous.filter(b=>b.mechanism==='notification'&&b.node_id===binding.node_id);if(matches.length>1)throw fail('此节点含多条通知，请先明确目标配置');
 const value=decodePluginRuntime({bindings:[...previous.filter(b=>b.id!==matches[0]?.id),{...binding,id:matches[0]?.id??binding.id}]});
 if(before.schema_version==='5'&&equal(value,before.plugin_runtime))throw fail('通知配置未变化');
 return {statement:'配置节点 '+binding.node_id+' 的任务完成站内通知。\n请求标识：'+randomId(),operations:[{kind:'set_plugin_runtime',value}]};
}
export function notificationProposal(base:RecordModel,interview:Interview,proposal:RecordModel,actor:string):BusinessBlueprint{
 const d=proposalDefinition(proposal),before=realBlueprint(base),op=interview.operations[0];
 if(interview.operations.length!==1||op.kind!=='set_plugin_runtime'||d.actor_id!==actor||d.business_id!==base.id||d.base_revision!==base.revision||!equal(d.interview,interview))throw fail();
 const expected=decodeBlueprint({...before,schema_version:'5',plugin_runtime:op.value});
 if(!equal(d.proposed,expected)||d.diff.some(part=>!['schema_version','plugin_runtime'].includes(part.section)||!equal(JSON.parse(part.before),Reflect.get(before,part.section)??null)||!equal(JSON.parse(part.after),Reflect.get(expected,part.section))))throw fail();
 return expected;
}
export class NotificationAuthoring{
 private flight=false;
 constructor(private model:Model,private session:()=>Promise<{subject_id:string;subject_type:string}>,private store:Store,private token:MemoryAccessToken=accessToken,private profile:{key:string;validate:typeof notificationProposal}={key:"notification-binding",validate:notificationProposal}){}
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private key(business:string){return 'abp.'+this.profile.key+'.pending.v1:'+platformId(business);}
 pending(business:string):Pending|null{const raw=this.store.getItem(this.key(business));if(!raw)return null;const p=JSON.parse(raw) as Pending;platformId(p.actor);if(p.business!==business||!['propose','confirm'].includes(p.kind)||!Number.isSafeInteger(p.revision)||p.revision<1||!/^[a-f0-9]{64}$/.test(p.baseHash)||p.proposal!==null&&typeof p.proposal!=='string')throw fail();return p;}
 private save(business:string,p:Pending|null){if(p&&this.pending(business))throw fail('请先读取原配置提案');const value=p?JSON.stringify(p):'';this.store.setItem(this.key(business),value);if(this.store.getItem(this.key(business))!==value)throw fail('无法保留原请求，未提交');}
 private settle(p:Pending){if(!equal(this.pending(p.business),p))throw fail();this.save(p.business,null);}
 private async actor(){const a=await this.session();if(a.subject_type!=='human')throw fail('需要当前人员');return platformId(a.subject_id);}
 async propose(base:RecordModel,interview:Interview){return this.mutate(base,interview,null);}
 async confirm(base:RecordModel,proposal:RecordModel){return this.mutate(base,proposalDefinition(proposal).interview,proposal);}
 private async mutate(base:RecordModel,interview:Interview,proposal:RecordModel|null){
  if(this.flight||this.pending(base.id))throw fail('请先读取原配置提案');const stamp=this.stamp();this.flight=true;let p:Pending|undefined,sent=false;
  try{const actor=await this.actor(),current=await this.model.get(base.id);if(stamp!==this.stamp())throw fail();if(current.revision!==base.revision||!equal(realBlueprint(base),realBlueprint(current)))throw fail('草稿已变化，请重新读取');
   if(proposal)this.profile.validate(base,interview,proposal,actor);
   p={actor,business:base.id,revision:base.revision,baseHash:await hash(realBlueprint(base)),interview,proposal:proposal?.id??null,kind:proposal?'confirm':'propose'};this.save(base.id,p);sent=true;
   const result=proposal?await this.model.confirm(base,proposal):await this.model.propose(base,interview);if(stamp!==this.stamp())throw fail();
   if(proposal){if(result.id!==base.id||result.revision!==base.revision+1||!equal(realBlueprint(result),confirmed(proposalDefinition(proposal).proposed)))throw fail();}
   else this.profile.validate(base,interview,result,actor);
   this.settle(p);return result;
  }catch(e){if(p&&sent&&stamp===this.stamp()&&e instanceof HttpResponseError&&[400,401,403,409,422].includes(e.status))this.settle(p);throw e;}finally{this.flight=false;}
 }
 async recover(business:string){const p=this.pending(business);if(!p)return null;if(this.flight)throw fail('正在读取');const stamp=this.stamp();this.flight=true;try{if(await this.actor()!==p.actor)throw fail('请由原人员读取提案');const [current,history,proposals]=await Promise.all([this.model.get(business),this.model.history(business),this.model.proposals(business)]);const row=history.find(r=>r.revision===p.revision);if(!row)throw fail();const base={...current,revision:p.revision,fields:{...current.fields,s2_blueprint:String(row.fields.s2_blueprint)}};if(await hash(realBlueprint(base))!==p.baseHash)throw fail();const matches=proposals.filter(r=>{const d=proposalDefinition(r);return (!p.proposal||r.id===p.proposal)&&d.actor_id===p.actor&&d.base_revision===p.revision&&equal(d.interview,p.interview);});if(matches.length!==1)throw fail('尚未读取到原提案，请保留请求');const original=matches[0];this.profile.validate(base,p.interview,original,p.actor);
  if(p.kind==='confirm'){if(original.status!=='Confirmed')throw fail('确认结果尚未核实');const revision=history.find(r=>r.revision===p.revision+1);if(!revision||!equal(JSON.parse(String(revision.fields.s2_blueprint)),confirmed(proposalDefinition(original).proposed)))throw fail();}
  if(stamp!==this.stamp())throw fail();this.settle(p);return {base,proposal:original,confirmed:p.kind==='confirm'};
 }finally{this.flight=false;}}
}
