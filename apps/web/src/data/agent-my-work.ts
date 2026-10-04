import {platformId} from './access';
import {DataError} from './contracts';
import type {RuntimeAgentEntry} from './conversation-runtime';
import {decodeRuntimeInstancePage,decodeRuntimeTaskPage,type RuntimeTransport} from './workflow-runtime';
import type {RuntimePage,RuntimeSummary,RuntimeTask} from './workflow-runtime-contract';

type Channel='web'|'h5';
function invalid():never{throw new DataError('validation','Agent 待办来源已变更或响应无效，请重新选择当前版本');}
function exactPage(value:unknown,entry:RuntimeAgentEntry,kind:'tasks'|'instances'):unknown{
 if(!value||typeof value!=='object'||Array.isArray(value))return invalid();
 const row=value as Record<string,unknown>;
 if(Object.keys(row).length!==7||!['configuration_id','configuration_revision','agent_id','agent_version_id','agent_hash','kind','page'].every(key=>Object.hasOwn(row,key))||row.configuration_id!==entry.configurationId||row.configuration_revision!==entry.configurationRevision||row.agent_id!==entry.agentId||row.agent_version_id!==entry.versionId||row.agent_hash!==entry.hash||row.kind!==kind)return invalid();
 return row.page;
}
/** Ordinary verified HTTP only; callers cannot supply Business scope, actor or permission. */
export class AgentMyWorkRepository{
 constructor(readonly transport:RuntimeTransport){}
 private async read(entry:RuntimeAgentEntry,channel:Channel,kind:'tasks'|'instances',after?:string){
  if(!['web','h5'].includes(channel))return invalid();
  const params=new URLSearchParams({channel,kind});if(after)params.set('after_id',platformId(after));
  return exactPage(await this.transport.request('/agent-runtime-configurations/'+platformId(entry.configurationId)+'/my-work?'+params),entry,kind);
 }
 async tasks(entry:RuntimeAgentEntry,channel:Channel,after?:string){return decodeRuntimeTaskPage(await this.read(entry,channel,'tasks',after));}
 async instances(entry:RuntimeAgentEntry,channel:Channel,after?:string){return decodeRuntimeInstancePage(await this.read(entry,channel,'instances',after));}
}
export class AgentMyWorkService{
 constructor(readonly repository:AgentMyWorkRepository){}
 tasks(entry:RuntimeAgentEntry,channel:Channel):Promise<RuntimeTask[]>{const source=structuredClone(entry);return this.collect(after=>this.repository.tasks(source,channel,after));}
 instances(entry:RuntimeAgentEntry,channel:Channel):Promise<RuntimeSummary[]>{const source=structuredClone(entry);return this.collect(after=>this.repository.instances(source,channel,after));}
 private async collect<T extends {id:string}>(read:(after?:string)=>Promise<RuntimePage<T>>):Promise<T[]>{
  const rows=new Map<string,T>(),seen=new Set<string>();let after:string|undefined;
  for(let count=0;count<1000;count++){
   const result=await read(after);for(const item of result.items)rows.set(item.id,item);
   if(result.next_cursor===null)return [...rows.values()];
   if(seen.has(result.next_cursor))return invalid();
   seen.add(result.next_cursor);after=result.next_cursor;
  }
  throw new DataError('validation','Agent 待办分页超过安全上限，不呈现不完整结果');
 }
}
