import { DataError } from './contracts';
import { platformId } from './access';
import { HttpRepository } from './http';

export const observationSources = ['integration','capability','access','identity','role','business','agent','release','runtime','command','instance','task','invocation','model'] as const;
export type ObservationKind = 'audit' | 'runtime';
export interface Observation {
  id: string; source: typeof observationSources[number]; occurred_at: string; actor_id: string|null;
  action: string; resource_type: string; resource_id: string|null; outcome: string; trace_id: string|null;
  business_id: string|null; instance_id: string|null; command_id: string|null; agent_id: string|null;
  task_id: string|null; error_code: string|null;
}
export interface ObservationQuery {exceptions?:boolean;query?:string;source?:string;outcome?:string;from_time?:string;as_of?:string;cursor?:string;limit?:number}
export interface ObservationPage {items:Observation[];total:number;as_of:string;next_cursor:string|null;digest:string}
export interface OperationsSummary {instances:number;active_instances:number;active_tasks:number;command_exceptions:number;intervention_instances:number;active_releases:number;bound_channels:number;published_agents:number}
function record(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw new DataError('validation','运行记录格式无效');return value as Record<string,unknown>;}
function text(value:unknown):string{if(typeof value!=='string')throw new DataError('validation','运行记录文字无效');return value;}
function stamp(value:unknown):string{const result=text(value);if(!Number.isFinite(Date.parse(result)))throw new DataError('validation','运行记录时间无效');return result;}
function count(value:unknown):number{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<0)throw new DataError('validation','运行统计无效');return value;}
export function observationPage(value:unknown):ObservationPage{
 const row=record(value);if(!Array.isArray(row.items)||!/^([a-f0-9]{64})$/.test(text(row.digest)))throw new DataError('validation','运行记录分页无效');
 const items=row.items.map(value=>{const item=record(value),source=text(item.source);if(!observationSources.includes(source as Observation['source']))throw new DataError('validation','记录来源无效');
  const ids=Object.fromEntries(['actor_id','resource_id','business_id','instance_id','command_id','agent_id','task_id'].map(name=>[name,item[name]===null?null:platformId(text(item[name]))]));
  return {...ids,id:platformId(text(item.id)),source,occurred_at:stamp(item.occurred_at),action:text(item.action),resource_type:text(item.resource_type),outcome:text(item.outcome),trace_id:item.trace_id===null?null:text(item.trace_id),error_code:item.error_code===null?null:text(item.error_code)} as Observation;
 });
 return {items,total:count(row.total),as_of:stamp(row.as_of),next_cursor:row.next_cursor===null?null:text(row.next_cursor),digest:text(row.digest)};
}
export class OperationsClient {
 constructor(private readonly http:Pick<HttpRepository,'request'>=new HttpRepository(import.meta.env.VITE_API_BASE_URL??'/api')){}
 async list(kind:ObservationKind,query:ObservationQuery,signal?:AbortSignal):Promise<ObservationPage>{
  const params=new URLSearchParams();for(const [key,value] of Object.entries(query))if(value!==undefined&&value!=='')params.set(key,String(value));
  return observationPage(await this.http.request('/operations/'+kind+'?'+params,'GET',undefined,'json',signal));
 }
 async summary():Promise<OperationsSummary>{const value=record(await this.http.request('/operations/summary'));return Object.fromEntries(['instances','active_instances','active_tasks','command_exceptions','intervention_instances','active_releases','bound_channels','published_agents'].map(key=>[key,count(value[key])])) as unknown as OperationsSummary;}
 async export(kind:ObservationKind,query:ObservationQuery,page:ObservationPage):Promise<Blob>{return await this.http.request('/operations/'+kind+'/export','POST',{query:{...query,as_of:page.as_of},expected_digest:page.digest},'blob') as Blob;}
}
export const operations = new OperationsClient();
