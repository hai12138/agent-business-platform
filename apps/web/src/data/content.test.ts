import {describe,it,expect,vi} from 'vitest';
import {ContentClient} from './content';
import {MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
const id='a6600000-0000-4000-8000-000000000001';
const asset={id,environment:'TEST',owner_id:id,revision:1,selected_revision:1,name:'Governed',description:'',sources:[],disabled:false,created_at:'now',actor_id:id,trace_id:id,reason:'explicit',published:false,runtime_eligible:false};
describe('content public transport boundary',()=>{
  it('never replaces a denied API read with preview data',async()=>{
    const failure=new Error('403');const request=vi.fn().mockRejectedValue(failure);
    await expect(new ContentClient({request}).page()).rejects.toBe(failure);
  });
  it('accepts a sparse page without inventing records or readiness',async()=>{
    const request=vi.fn().mockResolvedValue({items:[asset],next_offset:50});
    expect(await new ContentClient({request}).page()).toEqual({items:[asset],next_offset:50});
  });
  it('rejects forged publication and wrong returned identity',async()=>{
    const request=vi.fn().mockResolvedValueOnce({...asset,published:true}).mockResolvedValueOnce({...asset,id:'a6600000-0000-4000-8000-000000000002'});
    const client=new ContentClient({request});
    await expect(client.asset(id)).rejects.toThrow();
    await expect(client.asset(id)).rejects.toThrow();
  });
  it('rejects a response completed after the authentication session changed',async()=>{
    const token=new MemoryAccessToken();let resolve!:(v:unknown)=>void;
    const client=new ContentClient({request:()=>new Promise(r=>{resolve=r;})},token);
    const pending=client.asset(id);token.clear();resolve(asset);
    await expect(pending).rejects.toThrow();
  });
  it('retains only a bounded receipt lookup after an uncertain write; never retries',async()=>{
    const data=new Map<string,string>();const storage={getItem:(k:string)=>data.get(k)??null,setItem:(k:string,v:string)=>{data.set(k,v);},removeItem:(k:string)=>{data.delete(k);}};
    const receipt={idempotency_key:id,operation:'knowledge_asset.create',resource_id:id,target_id:id,accepted_revision:1,event_id:id,created_at:'now'};
    const request=vi.fn().mockResolvedValueOnce({subject_id:id,subject_type:'human',policy_version:1}).mockRejectedValueOnce(new DataError('network','uncertain')).mockResolvedValueOnce({subject_id:id,subject_type:'human',policy_version:1}).mockResolvedValueOnce(receipt);
    const client=new ContentClient({request},new MemoryAccessToken(),storage);
    await expect(client.command('knowledge_asset.create',null,{name:'not stored',description:'private input',environment:'TEST',reason:'create'},id)).rejects.toThrow();
    expect([...data.values()].join('')).not.toContain('private input');
    expect(await client.recover()).toEqual(receipt);
    expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
    expect(data.size).toBe(0);
  });
  it('requires the original current Human for a persisted pending command',async()=>{
    const value=JSON.stringify({actor:id,key:id,operation:'file.create',scope:'00000000-0000-0000-0000-000000000000'});
    const request=vi.fn().mockResolvedValue({subject_id:'a6600000-0000-4000-8000-000000000002',subject_type:'human',policy_version:1});
    const storage={getItem:()=>value,setItem:vi.fn()};
    const client=new ContentClient({request},new MemoryAccessToken(),storage);
    await expect(client.recover()).rejects.toThrow();
    expect(request).toHaveBeenCalledOnce();expect(client.pending()).toBe(false);
  });
  it('clears a proven rejected 409 without retry',async()=>{
    const request=vi.fn().mockResolvedValueOnce({subject_id:id,subject_type:'human',policy_version:1}).mockRejectedValueOnce(new HttpResponseError(409,'conflict','revision conflict'));
    const client=new ContentClient({request});
    await expect(client.command('knowledge_asset.update',id,{expected_revision:1})).rejects.toThrow();
    expect(client.pending()).toBe(false);expect(request).toHaveBeenCalledTimes(2);
  });
});
