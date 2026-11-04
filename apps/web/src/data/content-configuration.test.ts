import {it,expect,vi} from 'vitest';
import {ContentConfigurationClient} from './content-configuration';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
const asset='11111111-1111-4111-8111-111111111111',actor='22222222-2222-4222-8222-222222222222',id='33333333-3333-4333-8333-333333333333';
const ref={id,revision:1,sha256:'a'.repeat(64)},config={id,revision:1,environment:'TEST',engine:ref,processing:ref,embedding:ref,egress:ref};
const row={id,asset_id:asset,source_revision:2,configuration:config,configuration_digest:ref.sha256,actor_id:actor,idempotency_key:id,created_at:'2026-11-04T00:00:00Z',published:false,runtime_eligible:false};
const human={subject_type:'human',subject_id:actor};
function storage(){const values=new Map<string,string>();return {getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},values};}
it('uses the returned exact configuration, preserving a lost capture and recovering only the original receipt',async()=>{
 const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost'));
 const client=new ContentConfigurationClient({request},new MemoryAccessToken(),saved);
 await expect(client.capture(asset,2,ref)).rejects.toThrow('lost');expect(client.pending()).toBe(true);
 const key=(request.mock.calls[1][2] as {idempotency_key:string}).idempotency_key;
 expect(request.mock.calls[1]).toEqual(['/knowledge-assets/'+asset+'/source-processing/generations','POST',{expected_revision:2,configuration:ref,idempotency_key:key}]);
 await expect(client.capture(asset,2,ref)).rejects.toThrow('核实');
 const reloaded=new ContentConfigurationClient({request},new MemoryAccessToken(),saved);
 request.mockResolvedValueOnce(human).mockResolvedValueOnce({...row,idempotency_key:key});
 expect((await reloaded.recover())?.id).toBe(id);expect(reloaded.pending()).toBe(false);expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it.each(['404','foreign actor','changed configuration','changed source'])('keeps the original capture lock after %s recovery',async failure=>{
 const saved=storage(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new ContentConfigurationClient({request},new MemoryAccessToken(),saved);
 await expect(client.capture(asset,2,ref)).rejects.toThrow();const key=(request.mock.calls[1][2] as {idempotency_key:string}).idempotency_key;
 request.mockResolvedValueOnce(failure==='foreign actor'?{...human,subject_id:id}:human);
 if(failure==='404')request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','not yet known'));
 else request.mockResolvedValueOnce({...row,idempotency_key:key,...(failure==='changed source'?{source_revision:3}:failure==='changed configuration'?{configuration_digest:'b'.repeat(64)}:{})});
 await expect(client.recover()).rejects.toThrow();expect(client.pending()).toBe(true);expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('reads options/history without writes and rejects stale metadata',async()=>{
 const request=vi.fn().mockResolvedValueOnce({asset_id:asset,source_revision:2,configurations:[{reference:ref,configuration:config}]}).mockResolvedValueOnce({asset_id:asset,source_revision:2,items:[row],next_offset:null}).mockResolvedValueOnce({asset_id:asset,source_revision:1,configurations:[]});
 const client=new ContentConfigurationClient({request});expect(await client.options(asset,2)).toEqual([{reference:ref,configuration:config}]);expect((await client.page(asset,2)).items).toEqual([row]);await expect(client.options(asset,2)).rejects.toThrow();expect(request.mock.calls.every(call=>call[1]==='GET')).toBe(true);
});
it('keeps capture unsubmitted without receipt storage and prevents synchronous duplicates',async()=>{
 let finish!:(value:unknown)=>void;const request=vi.fn().mockImplementation(()=>new Promise(resolve=>{finish=resolve;})),client=new ContentConfigurationClient({request});
 const first=client.capture(asset,2,ref);await expect(client.capture(asset,2,ref)).rejects.toThrow('核实');finish(human);await expect(first).rejects.toThrow('无法保存');expect(request).toHaveBeenCalledOnce();
});
it('discards responses from a changed or expired session',async()=>{
 let now=0;const token=new MemoryAccessToken(()=>now);token.accept('fixture',1);const request=vi.fn().mockImplementation(async()=>{now=2000;return {asset_id:asset,source_revision:2,configurations:[]};});
 await expect(new ContentConfigurationClient({request},token).options(asset,2)).rejects.toThrow('过期');
});
