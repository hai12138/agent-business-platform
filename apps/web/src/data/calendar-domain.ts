import {DataError} from './contracts';
import { subtleDigest } from './webcrypto';

export interface ClockInterval {start_minute:number;end_minute:number}
export interface WeeklyInterval extends ClockInterval {weekday:number}
export interface CalendarDefinition {
 profile:'opening-hours-working-time.v1';timezone:string;weekly:WeeklyInterval[];
 exceptions:{date:string;intervals:ClockInterval[]}[];
}
export interface CalendarResult {
 profile:'opening-hours-working-time.v1';configuration_digest:string;timezone:string;
 timezone_sha256:string;timezone_snapshot:'pytz-2026.5';start:string;due:string;
 working_seconds:number;inverse:boolean;
}
export const calendarInvalid=()=>new DataError('validation','日历数据无法核实，请重新读取。');
export function calendarObject(value:unknown,keys:string[]):Record<string,unknown>{
 if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).sort().join(',')!==[...keys].sort().join(','))throw calendarInvalid();
 return value as Record<string,unknown>;
}
function integer(v:unknown,min:number,max:number){if(!Number.isSafeInteger(v)||Number(v)<min||Number(v)>max)throw calendarInvalid();return Number(v);}
function interval(value:unknown,weekly=false):ClockInterval|WeeklyInterval {
 const r=calendarObject(value,weekly?['weekday','start_minute','end_minute']:['start_minute','end_minute']);
 const result={start_minute:integer(r.start_minute,0,1439),end_minute:integer(r.end_minute,0,1440)};
 return weekly?{...result,weekday:integer(r.weekday,1,7)}:result;
}
export function decodeCalendar(value:unknown):CalendarDefinition {
 const r=calendarObject(value,['profile','timezone','weekly','exceptions']);
 if(r.profile!=='opening-hours-working-time.v1'||typeof r.timezone!=='string'||r.timezone.length>80||!r.timezone||r.timezone.split('/').some(p=>!p||p==='.'||p==='..')||!Array.isArray(r.weekly)||!r.weekly.length||r.weekly.length>56||!Array.isArray(r.exceptions)||r.exceptions.length>366)throw calendarInvalid();
 const weekly=r.weekly.map(row=>interval(row,true) as WeeklyInterval),exceptions=r.exceptions.map(value=>{
  const e=calendarObject(value,['date','intervals']);
  if(typeof e.date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(e.date)||!Number.isFinite(Date.parse(e.date))||new Date(e.date).toISOString().slice(0,10)!==e.date||!Array.isArray(e.intervals)||e.intervals.length>8)throw calendarInvalid();
  return {date:e.date,intervals:e.intervals.map(x=>interval(x))};
 });
 if(new Set(exceptions.map(e=>e.date)).size!==exceptions.length)throw calendarInvalid();
 return {profile:r.profile,timezone:r.timezone,weekly,exceptions};
}
const canonical=(value:unknown):unknown=>Array.isArray(value)?value.map(canonical):value&&typeof value==='object'?Object.fromEntries(Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,v])=>[key,canonical(v)])):value;
export async function calendarHash(value:CalendarDefinition){return [...new Uint8Array(await subtleDigest('SHA-256',new TextEncoder().encode(JSON.stringify(canonical(value)))))].map(b=>b.toString(16).padStart(2,'0')).join('');}
export async function decodeCalendarResult(value:unknown,configuration:CalendarDefinition,input:{start:string;working_seconds:number;inverse:boolean}):Promise<CalendarResult>{
 const r=calendarObject(value,['profile','configuration_digest','timezone','timezone_sha256','timezone_snapshot','start','due','working_seconds','inverse']);
 if(r.profile!==configuration.profile||r.configuration_digest!==await calendarHash(configuration)||r.timezone!==configuration.timezone||r.timezone_snapshot!=='pytz-2026.5'||typeof r.timezone_sha256!=='string'||!/^[a-f0-9]{64}$/.test(r.timezone_sha256)||typeof r.start!=='string'||typeof r.due!=='string'||!/(Z|[+-]\d\d:\d\d)$/.test(r.start)||!/(Z|[+-]\d\d:\d\d)$/.test(r.due)||!Number.isFinite(Date.parse(r.due))||Date.parse(r.start)!==Date.parse(input.start)||r.working_seconds!==input.working_seconds||r.inverse!==input.inverse||(r.inverse?Date.parse(r.due)>Date.parse(r.start):Date.parse(r.due)<Date.parse(r.start)))throw calendarInvalid();
 return r as unknown as CalendarResult;
}
