import {accessToken,platformId,type MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import {calendarInvalid,calendarObject,decodeCalendar,decodeCalendarResult,type CalendarDefinition} from './calendar-domain';
import type {PluginManifest} from './real-plugin-manifests';
import { randomId } from './webcrypto';

interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
type Operation='create'|'update'|'publish'|'disable';
export interface CalendarPending {actor:string;key:string;operation:Operation;id:string|null;revision:number}
export interface CalendarReceipt {manifest_id:string;operation:Operation;idempotency_key:string;accepted_revision:number;event_id:string;version:number|null}
const KEY='abp.calendar.pending.v1';
export class CalendarClient {
 private flight=false;
 private listeners=new Set<()=>void>();
 constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:Storage){}
 subscribe=(fn:()=>void)=>{this.listeners.add(fn);return ()=>{this.listeners.delete(fn);};};
 pendingSnapshot=()=>{try{return this.storage?.getItem(KEY)??'';}catch{return 'unreadable';}};
 private stamp(){if(!this.token.checkAvailability())throw new DataError('permission','请重新登录');return this.token.snapshot()+':'+this.token.availabilitySnapshot();}
 private async request(path:string,method='GET',body?:unknown){const stamp=this.stamp(),value=await this.transport.request(path,method,body);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化');return value;}
 private async actor(){const v=await this.request('/access/session');if(!v||typeof v!=='object'||!('subject_type' in v)||v.subject_type!=='human'||!('subject_id' in v))throw new DataError('permission','需要当前人员会话');return platformId(v.subject_id);}
 pending():CalendarPending|null {
  const raw=this.storage?.getItem(KEY);if(!raw)return null;
  try{const p=calendarObject(JSON.parse(raw),['actor','key','operation','id','revision']);platformId(p.actor);platformId(p.key);if(p.id!==null)platformId(p.id);if(!['create','update','publish','disable'].includes(String(p.operation))||!Number.isSafeInteger(p.revision)||Number(p.revision)<0||(p.operation==='create')!==(p.id===null)||p.operation==='create'&&p.revision!==0)throw calendarInvalid();return p as unknown as CalendarPending;}catch{throw calendarInvalid();}
 }
 private store(p:CalendarPending|null){if(!this.storage)throw new DataError('validation','无法保存原请求标识，尚未提交');const text=p?JSON.stringify(p):'';this.storage.setItem(KEY,text);if(this.storage.getItem(KEY)!==text)throw calendarInvalid();for(const fn of this.listeners)fn();}
 private accept(value:unknown,p:CalendarPending):CalendarReceipt {
  const r=calendarObject(value,['manifest_id','operation','idempotency_key','accepted_revision','event_id','version']);platformId(r.manifest_id);platformId(r.event_id);
  if(r.idempotency_key!==p.key||r.operation!==p.operation||p.id!==null&&r.manifest_id!==p.id||r.accepted_revision!==p.revision+1||r.version!==(p.operation==='publish'?p.revision+1:null))throw calendarInvalid();
  return r as unknown as CalendarReceipt;
 }
 private settle(p:CalendarPending){if(JSON.stringify(this.pending())!==JSON.stringify(p))throw calendarInvalid();this.store(null);}
 async command(operation:Operation,current:PluginManifest|null,configuration?:{name:string;calendar:CalendarDefinition}){
  if(this.flight||this.pending())throw new DataError('conflict','请先读取原日历操作');
  if((operation==='create')!==(current===null)||current&&(current.disabled||current.configuration.calendar===undefined||current.selected_revision!==current.revision))throw calendarInvalid();
  let body:Record<string,unknown>={reason:operation==='create'?'创建工作日历':operation==='update'?'修改工作日历':operation==='publish'?'发布工作日历':'停用工作日历'};
  if(current)body.expected_revision=current.revision;
  if(operation==='create'||operation==='update'){
   if(!configuration?.name.trim()||configuration.name.length>160)throw new DataError('validation','请填写日历名称');
   body={...body,configuration:{name:configuration.name.trim(),mechanism:'calendar',environment:'TEST',timer_semantics:'working_time',parameters:[],dependencies:[],pause_policy:'retain_absolute_due_date',interrupting:false,calendar:decodeCalendar(configuration.calendar)}};
  }
  if(operation==='disable')body.disabled=true;
  const stamp=this.stamp();this.flight=true;let p:CalendarPending|undefined,sent=false;
  try{
   p={actor:await this.actor(),key:randomId(),operation,id:current?.id??null,revision:current?.revision??0};this.store(p);sent=true;
   const path=operation==='create'?'/plugin-manifests':'/plugin-manifests/'+platformId(p.id)+(operation==='update'?'/revisions':operation==='publish'?'/versions':'/availability');
   const result=this.accept(await this.request(path,'POST',{...body,idempotency_key:p.key}),p);if(this.stamp()!==stamp)throw calendarInvalid();this.settle(p);return result;
  }catch(error){if(p&&sent&&this.stamp()===stamp&&error instanceof HttpResponseError&&[400,401,403,409,422].includes(error.status))this.settle(p);throw error;}finally{this.flight=false;}
 }
 async recover(){const p=this.pending();if(!p)return null;if(this.flight)throw new DataError('conflict','正在读取原操作');this.flight=true;try{if(await this.actor()!==p.actor)throw new DataError('permission','请由原操作人员读取');const path=p.operation==='create'?'/plugin-manifest-creation-receipts/'+p.key:'/plugin-manifests/'+platformId(p.id)+'/receipts/'+p.operation+'/'+p.key;const r=this.accept(await this.request(path),p);this.settle(p);return r;}finally{this.flight=false;}}
 async runtime(){const r=calendarObject(await this.request('/calendar-runtime'),['profile','timezone_snapshot','timezones']);if(r.profile!=='opening-hours-working-time.v1'||r.timezone_snapshot!=='pytz-2026.5'||!Array.isArray(r.timezones)||r.timezones.length>1000||!r.timezones.every(z=>typeof z==='string'&&z.length<=80)||new Set(r.timezones).size!==r.timezones.length)throw calendarInvalid();return r as {profile:string;timezone_snapshot:string;timezones:string[]};}
 async preview(record:PluginManifest,start:string,working_seconds:number,inverse=false){
  const stamp=this.stamp();if(!record.configuration.calendar||record.disabled||!/(Z|[+-]\d\d:\d\d)$/.test(start)||!Number.isFinite(Date.parse(start))||!Number.isSafeInteger(working_seconds)||working_seconds<1||working_seconds>31536000)throw new DataError('validation','请填写带时区的开始时间和有效工作时长');
  const input={start,working_seconds,inverse};const result=await decodeCalendarResult(await this.request('/plugin-manifests/'+platformId(record.id)+'/revisions/'+record.selected_revision+'/calendar-preview','POST',input),record.configuration.calendar,input);if(this.stamp()!==stamp)throw new DataError('permission','会话已变化');return result;
 }
}
