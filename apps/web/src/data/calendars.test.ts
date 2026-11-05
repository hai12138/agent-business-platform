import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {CalendarClient} from './calendars';
import {calendarHash,decodeCalendar,decodeCalendarResult,type CalendarDefinition} from './calendar-domain';
import type {PluginManifest} from './real-plugin-manifests';
const id=(n:number)=>n.toString().padStart(8,'0')+'-0000-4000-8000-000000000000';
const human={subject_type:'human',subject_id:id(1)};
const store=()=>{const values=new Map<string,string>();return {getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}} as Storage;};
const calendar:CalendarDefinition={profile:'opening-hours-working-time.v1',timezone:'Asia/Shanghai',weekly:[{weekday:1,start_minute:540,end_minute:1080}],exceptions:[]};
const configuration={name:'工作日历',calendar};
const record:PluginManifest={id:id(2),revision:3,selected_revision:3,configuration:{...configuration,mechanism:'calendar',environment:'TEST',parameters:[],dependencies:[],timer_semantics:'working_time',pause_policy:'retain_absolute_due_date',interrupting:false},configuration_digest:'a'.repeat(64),disabled:false,owner_id:id(1),actor_id:id(1),trace_id:id(3),reason:'修改工作日历',created_at:'2026-11-05T00:00:00Z'};
it.each(['create','update','publish','disable'] as const)('recovers the original %s after reload without repeating a write',async operation=>{
 const storage=store(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new CalendarClient({request},new MemoryAccessToken(),storage);
 await expect(client.command(operation,operation==='create'?null:record,configuration)).rejects.toThrow('lost');const p=client.pending()!;
 await expect(client.command(operation,operation==='create'?null:record,configuration)).rejects.toThrow('原日历');
 const reloaded=new CalendarClient({request},new MemoryAccessToken(),storage),receipt={manifest_id:id(2),operation,idempotency_key:p.key,accepted_revision:p.revision+1,event_id:id(4),version:operation==='publish'?p.revision+1:null};
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(receipt);expect(await reloaded.recover()).toEqual(receipt);expect(reloaded.pending()).toBeNull();
 expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);expect(request.mock.calls.at(-1)![0]).toBe(operation==='create'?'/plugin-manifest-creation-receipts/'+p.key:'/plugin-manifests/'+id(2)+'/receipts/'+operation+'/'+p.key);
});
it.each(['404','different-actor','wrong-revision','wrong-id','wrong-key'])('retains original lock after %s recovery',async failure=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new CalendarClient({request},new MemoryAccessToken(),store());
 await expect(client.command('update',record,configuration)).rejects.toThrow();const p=client.pending()!;
 request.mockResolvedValueOnce(failure==='different-actor'?{...human,subject_id:id(8)}:human);
 if(failure==='404')request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing'));
 else request.mockResolvedValueOnce({manifest_id:failure==='wrong-id'?id(9):id(2),operation:'update',idempotency_key:failure==='wrong-key'?id(9):p.key,accepted_revision:failure==='wrong-revision'?8:4,event_id:id(4),version:null});
 await expect(client.recover()).rejects.toThrow();expect(client.pending()?.key).toBe(p.key);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('requires storage before dispatch and retains a response after identity replacement for later verification',async()=>{
 const token=new MemoryAccessToken(),request=vi.fn().mockResolvedValue(human),client=new CalendarClient({request},token);
 await expect(client.command('create',null,configuration)).rejects.toThrow('尚未提交');expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);
 const c=new CalendarClient({request},token,store());request.mockReset().mockResolvedValueOnce(human).mockImplementationOnce(async()=>{token.clear();return {};});await expect(c.command('create',null,configuration)).rejects.toThrow();expect(c.pending()).not.toBeNull();
});
it.each([403,409,422])('allows correction after a definitive %s rejection',async status=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new HttpResponseError(status,'conflict','rejected')),client=new CalendarClient({request},new MemoryAccessToken(),store());await expect(client.command('update',record,configuration)).rejects.toThrow();expect(client.pending()).toBeNull();
});
it.each([{disabled:true},{selected_revision:2}])('never edits or publishes disabled/historical selection %o',async change=>{
 const request=vi.fn(),client=new CalendarClient({request},new MemoryAccessToken(),store());await expect(client.command('publish',{...record,...change})).rejects.toThrow();expect(request).not.toHaveBeenCalled();
});
it('matches preview provenance to the exact selected calendar and input',async()=>{
 const input={start:'2026-11-09T09:00:00+08:00',working_seconds:3600,inverse:false};
 const result={profile:calendar.profile,configuration_digest:await calendarHash(calendar),timezone:calendar.timezone,timezone_sha256:'b'.repeat(64),timezone_snapshot:'pytz-2026.5',start:'2026-11-09T01:00:00Z',due:'2026-11-09T02:00:00Z',working_seconds:3600,inverse:false};
 expect(await decodeCalendarResult(result,calendar,input)).toEqual(result);
 for(const change of [{configuration_digest:'a'.repeat(64)},{timezone:'UTC'},{working_seconds:60},{due:'2026-11-08T00:00:00Z'},{start:'2026-11-09T01:00:00'}])await expect(decodeCalendarResult({...result,...change},calendar,input)).rejects.toThrow();
 const request=vi.fn().mockResolvedValue(result),client=new CalendarClient({request},new MemoryAccessToken(),store());await client.preview(record,input.start,3600);expect(request.mock.calls[0][0]).toBe('/plugin-manifests/'+record.id+'/revisions/3/calendar-preview');expect(client.pending()).toBeNull();
});
it.each([{exceptions:[{date:'2026-02-30',intervals:[]}]},{weekly:[]},{timezone:'../UTC'},{profile:'latest'},{unexpected:true}])('rejects malformed calendar response %o',change=>{expect(()=>decodeCalendar({...calendar,...change})).toThrow();});
