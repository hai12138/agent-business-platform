import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError} from './contracts';
import {nodeKnowledgeHash,TaskKnowledgeClient,type NodeKnowledgeOffer} from './task-knowledge';
const task='11111111-1111-4111-8111-111111111111',actor='22222222-2222-4222-8222-222222222222',asset='33333333-3333-4333-8333-333333333333';
const human={subject_type:'human',subject_id:actor};
const store=()=>{const values=new Map<string,string>();return {getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},values};};
async function offer():Promise<NodeKnowledgeOffer>{const configuration={task_id:task,task_revision:4,instance_id:asset,business_id:asset,business_version_id:asset,node_id:'handle',bindings:[{requirement_id:asset,description:'报修知识',reference:{resource_id:asset,version:'3'}}]};return {configuration,digest:await nodeKnowledgeHash(configuration)};}
async function receipt(key:string,o:NodeKnowledgeOffer){
 const text='报修单原文\n第二行',raw=new TextEncoder().encode(text),sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('');
 const sources=[{reference:{resource_id:asset,version:'3'},knowledge_name:'报修知识',label:'处理方式',file_name:'原文.md',document:{file_id:asset,source_sha256:sha,text_sha256:sha,profile:'platform-document-text/1;pypdf=6.21.4',text,byte_length:raw.length,original_bytes:true,locations:[{kind:'original',number:1,start:0,end:raw.length}]}}];
 return {id:asset,actor_id:actor,trace_id:asset,idempotency_key:key,configuration:o.configuration,configuration_digest:o.digest,source_digest:await nodeKnowledgeHash(sources),sources,created_at:'2026-11-04T12:00:00Z'};
}
it('reads frozen configuration without a write and rejects an altered digest',async()=>{
 const o=await offer(),request=vi.fn().mockResolvedValueOnce(o).mockResolvedValueOnce({...o,digest:'a'.repeat(64)}),client=new TaskKnowledgeClient({request});
 expect(await client.configuration(task)).toEqual(o);await expect(client.configuration(task)).rejects.toThrow('无法核实');expect(request.mock.calls.every(c=>c[1]==='GET')).toBe(true);
});
it('recovers a lost success through reload and restores the original receipt with one POST',async()=>{
 const o=await offer(),storage=store(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost')),client=new TaskKnowledgeClient({request},new MemoryAccessToken(),storage);
 await expect(client.read(o)).rejects.toThrow('lost');const pending=client.pending()!;
 await expect(client.read(o)).rejects.toThrow('核实');const reloaded=new TaskKnowledgeClient({request},new MemoryAccessToken(),storage),value=await receipt(pending.key,o);
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(value);expect(await reloaded.recover()).toEqual(value);expect(reloaded.pending()).toBeNull();
 request.mockResolvedValueOnce(human).mockResolvedValueOnce(value);expect(await reloaded.restore(task)).toEqual(value);
 expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);expect([...storage.values.values()].join('')).not.toContain('报修单原文');
});
it.each(['404','actor','text','range','configuration','source_digest'])('retains original pending request on %s recovery mismatch',async failure=>{
 const o=await offer(),request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new TypeError('lost')),client=new TaskKnowledgeClient({request},new MemoryAccessToken(),store());
 await expect(client.read(o)).rejects.toThrow();const p=client.pending()!,value=await receipt(p.key,o);
 request.mockResolvedValueOnce(failure==='actor'?{...human,subject_id:asset}:human);
 if(failure==='404')request.mockRejectedValueOnce(new HttpResponseError(404,'not_found','未找到'));
 else {if(failure==='text')value.sources[0].document.text='伪造';if(failure==='range')value.sources[0].document.locations[0].end=100000;if(failure==='configuration')value.configuration={...value.configuration,task_revision:5};if(failure==='source_digest')value.source_digest='a'.repeat(64);request.mockResolvedValueOnce(value);}
 await expect(client.recover()).rejects.toThrow();expect(client.pending()?.key).toBe(p.key);expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('does not send a new read without durable request storage',async()=>{
 const request=vi.fn().mockResolvedValue(human),client=new TaskKnowledgeClient({request});await expect(client.read(await offer())).rejects.toThrow('尚未提交');expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(0);
});
it('clears a definitive initial rejection without retaining any source text',async()=>{
 const request=vi.fn().mockResolvedValueOnce(human).mockRejectedValueOnce(new HttpResponseError(409,'conflict','版本已变化')),client=new TaskKnowledgeClient({request},new MemoryAccessToken(),store());await expect(client.read(await offer())).rejects.toThrow('版本');expect(client.pending()).toBeNull();
});
it('discards a successful response from a replaced login and keeps its original key',async()=>{
 const token=new MemoryAccessToken(),storage=store(),o=await offer(),request=vi.fn(),client=new TaskKnowledgeClient({request},token,storage);
 request.mockImplementationOnce(async()=>human).mockImplementationOnce(async()=>{const value=await receipt(client.pending()!.key,o);token.clear();return value;});
 await expect(client.read(o)).rejects.toThrow('请重新登录');expect(client.pending()).not.toBeNull();
});
