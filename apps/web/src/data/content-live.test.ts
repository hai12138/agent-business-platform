import {describe,it,expect,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {ContentLiveClient,readLiveCapabilities,readLiveReceipt,type LivePending} from './content-live';
import {DataError,HttpResponseError} from './contracts';
const actor='a0000000-0000-4000-8000-000000000001',asset='a0000000-0000-4000-8000-000000000002',generation='a0000000-0000-4000-8000-000000000003',key='a0000000-0000-4000-8000-000000000004',other='a0000000-0000-4000-8000-000000000005';
const storeKey='abp.content.live.receipts.v1';
const pending:LivePending={actor,asset,generation,key,operation:'retrieve'};
const caps={schema_version:'content-live/1',asset_id:asset,environment:'TEST',generation_id:generation,source_revision:2,processing_state:'complete',retrieve_allowed:true,publish_allowed:false,blockers:['live_publication_unavailable'],current_publication:null};
const passage={reference:'a'.repeat(64),source_id:actor,file_id:other,sha256:'b'.repeat(64),text:'报修单提交后由调度人员处理。',provenance:'engine_extracted_unverified'};
const observation={generation_id:generation,passages:[passage],published:false,runtime_eligible:false};
const publication={id:actor,asset_id:asset,generation_id:generation,source_revision:2,source_digest:'c'.repeat(64)};
const receipt=(p=pending,status='accepted',result:unknown=null)=>({schema_version:'content-live/1',id:actor,asset_id:p.asset,generation_id:p.generation,operation:p.operation,idempotency_key:p.key,status,diagnostic_code:null,result});
function storage(raw?:string){const values=new Map<string,string>(raw?[[storeKey,raw]]:[]);return {values,getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}};}
function deferred(){let resolve!:(v:unknown)=>void,reject!:(v:unknown)=>void;const promise=new Promise<unknown>((r,j)=>{resolve=r;reject=j;});return {promise,resolve,reject};}
const query={operation:'retrieve' as const,query:'报修单提交后由谁处理',limit:5};

describe('closed live knowledge facts',()=>{
 it('accepts formal publication as a separate immutable fact',()=>{expect(readLiveCapabilities({...caps,current_publication:publication},asset).current_publication).toEqual(publication);});
 it.each([
  {...caps,environment:'PROD'}, {...caps,asset_id:other}, {...caps,extra:true}, {...caps,blockers:['invented']},
  {...caps,blockers:['live_unconfigured','live_unconfigured']}, {...caps,source_revision:0}, {...caps,generation_id:null},
  {...caps,processing_state:'ready'}, {...caps,processing_state:['complete']}, {...caps,current_publication:{...publication,asset_id:other}},
 ])('rejects invalid capability facts %#',value=>{expect(()=>readLiveCapabilities(value,asset)).toThrow();});
 it('keeps extracted text exact and never promotes it to a published model answer',()=>{
  expect(readLiveReceipt(receipt(pending,'completed',{retrieval:observation}),pending).result).toEqual({retrieval:observation});
 });
 it.each([
  {...observation,published:true}, {...observation,runtime_eligible:true}, {...observation,generation_id:other},
  {...observation,passages:[{...passage,text:'a'.repeat(16001)}]}, {...observation,passages:[{...passage,score:0.9}]},
  {...observation,passages:[{...passage,provenance:'verified'}]}, {...observation,passages:[passage,passage]},
 ])('rejects forged extraction evidence %#',value=>{expect(()=>readLiveReceipt(receipt(pending,'completed',{retrieval:value}),pending)).toThrow();});
 it.each([
  {...receipt(),idempotency_key:other}, {...receipt(),asset_id:other}, {...receipt(),generation_id:other},
  {...receipt(),operation:'publish'}, {...receipt(),status:'done'}, {...receipt(),status:['accepted']}, {...receipt(),diagnostic_code:'private-provider-error'},
  receipt(pending,'completed',null), receipt(pending,'blocked'), receipt(pending,'accepted',{retrieval:observation}),
  receipt(pending,'completed',{publication}), {...receipt(),extra:true},
 ])('rejects mismatched or unverified receipts %#',value=>{expect(()=>readLiveReceipt(value,pending)).toThrow();});
});

describe('durable actor-bound live commands',()=>{
 it('persists only bounded lookup metadata before POST; 202 and 404 keep a write lock',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockImplementationOnce(async()=>{expect(JSON.parse(saved.getItem(storeKey)!)).toEqual([pending]);return receipt();});
  const client=new ContentLiveClient({request},new MemoryAccessToken(),saved);
  expect((await client.submit(asset,generation,query,key)).status).toBe('accepted');
  expect(client.pending()).toEqual(pending);expect(saved.getItem(storeKey)).not.toContain(query.query);
  request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing'));
  await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
  request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'});
  await expect(client.submit(asset,generation,query,other)).rejects.toThrow('待核实');
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 });
 it.each([new TypeError('lost response'),new HttpResponseError(403,'permission','denied'),new HttpResponseError(409,'conflict','conflict')])('retains an unknown write on transport errors and recovers after reload',async failure=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockRejectedValueOnce(failure);
  await expect(new ContentLiveClient({request},new MemoryAccessToken(),saved).submit(asset,generation,query,key)).rejects.toBe(failure);
  request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce(receipt(pending,'completed',{retrieval:observation}));
  const reloaded=new ContentLiveClient({request},new MemoryAccessToken(),saved);
  expect((await reloaded.recover())?.status).toBe('completed');expect(reloaded.pending()).toBe(null);expect(JSON.parse(saved.getItem(storeKey)!)).toEqual([]);
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 });
 it('unlocks only after a correlated blocked receipt, without repeating the command',async()=>{
  const saved=storage(JSON.stringify([pending])),request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce({...receipt(pending,'blocked'),diagnostic_code:'live_authority_changed'});
  const client=new ContentLiveClient({request},new MemoryAccessToken(),saved);expect((await client.recover())?.status).toBe('blocked');expect(client.pending()).toBe(null);
  expect(request.mock.calls.every(call=>call[1]==='GET')).toBe(true);
 });
 it('blocks synchronous duplicate submissions before the Human lookup resolves',async()=>{
  const human=deferred(),request=vi.fn().mockReturnValueOnce(human.promise).mockResolvedValueOnce(receipt());
  const client=new ContentLiveClient({request},new MemoryAccessToken(),storage()),first=client.submit(asset,generation,query,key);
  await expect(client.submit(asset,generation,query,other)).rejects.toThrow('仍在提交');expect(request).toHaveBeenCalledOnce();
  human.resolve({subject_id:actor,subject_type:'human'});await first;expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 });
 it('neither reveals nor dispatches a previous Human command; returning to that Human retains its lock',async()=>{
  const saved=storage(JSON.stringify([pending])),token=new MemoryAccessToken(),request=vi.fn().mockResolvedValueOnce({subject_id:other,subject_type:'human'});
  const client=new ContentLiveClient({request},token,saved);expect(await client.recover()).toBe(null);expect(client.pending()).toBe(null);expect(request).toHaveBeenCalledOnce();
  token.accept('synthetic-session',600);request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockRejectedValueOnce(new HttpResponseError(404,'not_found','missing'));
  await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);expect(saved.getItem(storeKey)).toContain(key);
 });
 it('late completion from a previous session cannot erase either Human pending record',async()=>{
  const saved=storage(),token=new MemoryAccessToken(),late=deferred(),newPending={...pending,actor:other,key:other};
  let human=actor,posts=0;const request=vi.fn(async(path:string,method?:string):Promise<unknown>=>{
   if(path==='/access/session')return {subject_id:human,subject_type:'human'};
   if(method==='POST'){posts++;return posts===1?late.promise:receipt(newPending);}
   throw new Error('unexpected');
  });
  const client=new ContentLiveClient({request},token,saved),first=client.submit(asset,generation,query,key);
  await vi.waitFor(()=>expect(posts).toBe(1));human=other;token.accept('second-human',600);
  await client.submit(asset,generation,query,other);late.resolve(receipt(pending,'completed',{retrieval:observation}));
  await expect(first).rejects.toMatchObject({code:'permission'});expect(client.pending()).toEqual(newPending);
  expect(JSON.parse(saved.getItem(storeKey)!)).toEqual([pending,newPending]);
 });
 it.each(['bad json',JSON.stringify([{...pending,query:'must not persist'}])])('preserves corrupt recovery metadata and refuses a new write',async raw=>{
  const saved=storage(raw),request=vi.fn().mockResolvedValue({subject_id:actor,subject_type:'human'}),client=new ContentLiveClient({request},new MemoryAccessToken(),saved);
  await expect(client.submit(asset,generation,query,key)).rejects.toThrow('记录无法读取');expect(saved.getItem(storeKey)).toBe(raw);expect(request).toHaveBeenCalledOnce();
 });
 it('refuses writes without durable pending storage',async()=>{
  const request=vi.fn().mockResolvedValue({subject_id:actor,subject_type:'human'});
  await expect(new ContentLiveClient({request}).submit(asset,generation,query,key)).rejects.toThrow('浏览器无法保存');expect(request).toHaveBeenCalledOnce();
 });
 it('refuses write when storage throws or silently drops the record',async()=>{
  for(const storage of [{getItem:()=>null,setItem:()=>{throw new Error('quota');}},{getItem:()=>null,setItem:()=>{}}]){
   const request=vi.fn().mockResolvedValue({subject_id:actor,subject_type:'human'});
   await expect(new ContentLiveClient({request},new MemoryAccessToken(),storage).submit(asset,generation,query,key)).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
  }
 });
 it('requires a Human and explicit confirmation before publishing',async()=>{
  const request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'service'}),client=new ContentLiveClient({request},new MemoryAccessToken(),storage());
  await expect(client.submit(asset,generation,{operation:'publish',expected_revision:2,confirmed:true},key)).rejects.toThrow('需要当前人员');expect(request).toHaveBeenCalledOnce();
  request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce(receipt({...pending,operation:'publish'},'completed',{publication}));
  expect((await client.submit(asset,generation,{operation:'publish',expected_revision:2,confirmed:true},key)).result).toEqual({publication});
  expect(request).toHaveBeenLastCalledWith('/knowledge-assets/'+asset+'/live-commands','POST',{operation:'publish',expected_revision:2,confirmed:true,generation_id:generation,idempotency_key:key});
 });
 it('keeps its unknown lock if a completed response fails schema validation',async()=>{
  const saved=storage(),request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce(receipt(pending,'completed',{retrieval:{...observation,published:true}}));
  const client=new ContentLiveClient({request},new MemoryAccessToken(),saved);await expect(client.submit(asset,generation,query,key)).rejects.toBeInstanceOf(DataError);expect(client.pending()).toEqual(pending);
 });
});

it('malformed blocked receipts never unlock a submitted or recovered command',async()=>{
 const saved=storage(),request=vi.fn().mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce(receipt(pending,'blocked'));
 const client=new ContentLiveClient({request},new MemoryAccessToken(),saved);
 await expect(client.submit(asset,generation,query,key)).rejects.toThrow();expect(client.pending()).toEqual(pending);
 request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'}).mockResolvedValueOnce(receipt(pending,'blocked'));
 await expect(client.recover()).rejects.toThrow();expect(client.pending()).toEqual(pending);
 request.mockResolvedValueOnce({subject_id:actor,subject_type:'human'});
 await expect(client.submit(asset,generation,query,other)).rejects.toThrow('待核实');expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
