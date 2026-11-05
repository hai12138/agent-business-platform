import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {SlaClient,type SlaDeployment} from './local-sla';
const id=(n:number)=>n.toString().padStart(8,'0')+'-0000-4000-8000-000000000000';
const human={subject_type:'human',subject_id:id(1)};
const store=()=>{const values=new Map<string,string>();return {getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}};};
const deployment:SlaDeployment={deployment_id:id(2),business_id:id(3),version_id:id(4),snapshot_hash:'a'.repeat(64),configuration:{bindings:[]},configuration_digest:'b'.repeat(64),runtime:null,recent:[]};
function setup(){const storage=store(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new Error('lost')),client=new SlaClient({request},new MemoryAccessToken(),storage);return {storage,request,client};}
it('recovers activation after reload by original actor/key without a duplicate POST',async()=>{
 const f=setup();await expect(f.client.activate(deployment)).rejects.toThrow('lost');const p=f.client.pending()!;await expect(f.client.activate(deployment)).rejects.toThrow('原 SLA');
 const next=new SlaClient({request:f.request},new MemoryAccessToken(),f.storage),r={id:id(5),...p.expected,actor_id:p.actor,idempotency_key:p.key};f.request.mockResolvedValueOnce(human).mockResolvedValueOnce(r);
 expect(await next.recover()).toEqual(r);expect(next.pending()).toBeNull();expect(f.request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);expect(f.request.mock.calls.at(-1)![0]).toBe('/sla-activation-receipts/'+p.key);
});
it.each(['404','actor','key','version'])('keeps the original request when recovery fails: %s',async mode=>{
 const f=setup();await expect(f.client.activate(deployment)).rejects.toThrow();const p=f.client.pending()!;f.request.mockResolvedValueOnce(mode==='actor'?{...human,subject_id:id(9)}:human);
 if(mode==='404')f.request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','未找到'));else if(mode!=='actor')f.request.mockResolvedValueOnce({id:id(5),...p.expected,actor_id:p.actor,idempotency_key:mode==='key'?id(8):p.key,...(mode==='version'?{version_id:id(8)}:{})});
 await expect(f.client.recover()).rejects.toThrow();expect(f.client.pending()).toEqual(p);expect(f.request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('recovers the precise pause revision and never accepts an enable receipt',async()=>{
 const f=setup(),d={...deployment,runtime:{activation:{id:id(5),...deployment,actor_id:id(1),idempotency_key:id(6)},control:{id:id(6),activation_id:id(5),revision:1,enabled:true,actor_id:id(1),idempotency_key:id(7)}}} as SlaDeployment;
 await expect(f.client.control(d)).rejects.toThrow();const p=f.client.pending()!;f.request.mockResolvedValueOnce(human).mockResolvedValueOnce({id:id(8),actor_id:p.actor,idempotency_key:p.key,...p.expected,enabled:true});await expect(f.client.recover()).rejects.toThrow();expect(f.client.pending()).toEqual(p);
 f.request.mockResolvedValueOnce(human).mockResolvedValueOnce({id:id(8),actor_id:p.actor,idempotency_key:p.key,...p.expected});await f.client.recover();expect(f.client.pending()).toBeNull();
});
it('cannot write if original-request storage is unavailable',async()=>{const request=vi.fn().mockResolvedValue(human),client=new SlaClient({request},new MemoryAccessToken());await expect(client.activate(deployment)).rejects.toThrow('尚未提交');expect(request.mock.calls.some(c=>c[1]==='POST')).toBe(false);});
it('explicit activation recovery reuses the original local transaction key and body',async()=>{const f=setup();await expect(f.client.activate(deployment)).rejects.toThrow();const p=f.client.pending()!,original=f.request.mock.calls.find(c=>c[1]==='POST')![2];f.request.mockResolvedValueOnce(human).mockResolvedValueOnce(deployment).mockResolvedValueOnce({id:id(5),...p.expected,actor_id:p.actor,idempotency_key:p.key});await f.client.resumeActivation();expect(f.request.mock.calls.filter(c=>c[1]==='POST')[1][2]).toEqual(original);expect(f.client.pending()).toBeNull();});
