import {describe,it,expect,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {ContentProcessingClient,processingView,type ProcessingTarget} from './content-processing';
import {DataError,HttpResponseError} from './contracts';

const id='a6700000-0000-4000-8000-000000000001',other='a6700000-0000-4000-8000-000000000002';
const target:ProcessingTarget={asset:id,intent:id,generation:id,revision:1};
const blocked={asset_id:id,intent_id:id,generation_id:id,source_revision:1,state_revision:1,state:'blocked',attempt:0,cancel_requested:false,source_matches_current:true,execution_allowed:false,evidence_origin:'platform_journal'};
const cancelled={...blocked,state_revision:2,state:'cancelled',cancel_requested:true};
const session={subject_id:id,subject_type:'human'};
function storage(){const data=new Map<string,string>();return {data,getItem:(key:string)=>data.get(key)??null,setItem:(key:string,value:string)=>{data.set(key,value);},removeItem:(key:string)=>{data.delete(key);}};}
const recovery=(key:string)=>({idempotency_key:key,action:'cancel',event_id:id,created_at:'2026-10-10T01:00:00Z',accepted:cancelled,current:cancelled});

describe('bounded processing controls',()=>{
  it.each(['register','cancel'] as const)('explains the Human boundary in Chinese before %s can write',async action=>{
    const saved=storage(),request=vi.fn().mockResolvedValue({...session,subject_type:'service_identity'}),client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(action==='register'?client.register(target):client.cancel(target,1)).rejects.toMatchObject({code:'permission',message:'处理操作需要当前人员'});
    expect(request).toHaveBeenCalledExactlyOnceWith('/access/session','GET',undefined);expect(saved.data.size).toBe(0);expect(client.pending()).toBeNull();
  });
  it.each([
    {asset_id:other},{intent_id:other},{generation_id:other},{source_revision:2},
    {state_revision:0},{state_revision:1.5},{attempt:-1},{execution_allowed:true},
    {evidence_origin:'real_engine'},{state:'complete'},{state:'cancelled'},
    {fence:id},{source_matches_current:'true'},
  ])('rejects forged or unclosed state %j',change=>{
    expect(()=>processingView({...blocked,...change},target)).toThrow();
  });
  it('preserves unknown cancel across reload and performs only receipt GET',async()=>{
    const saved=storage();let key='';
    const request=vi.fn(async(path:string,method?:string,body?:unknown)=>{
      if(path==='/access/session')return session;
      if(method==='POST'){key=(body as {idempotency_key:string}).idempotency_key;throw new DataError('network','response lost');}
      return recovery(key);
    });
    const first=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(first.cancel(target,1)).rejects.toThrow('response lost');
    expect(Object.keys(JSON.parse([...saved.data.values()][0]))).toEqual(['actor','asset','intent','key','action']);
    await expect(first.cancel(target,1)).rejects.toThrow('先核实');
    const reloaded=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    expect(await reloaded.recover(target)).toEqual(cancelled);
    expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
    expect(saved.data.size).toBe(0);
  });
  it('recovers registration by state GET without inventing a cancellation receipt',async()=>{
    const saved=storage(),request=vi.fn().mockResolvedValueOnce(session).mockRejectedValueOnce(new Error('lost')).mockResolvedValueOnce(session).mockResolvedValueOnce(blocked);
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(client.register(target)).rejects.toThrow();
    expect(await client.recover(target)).toEqual(blocked);
    expect(request.mock.calls[3][0]).toMatch(/\/processing$/);
    expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
  });
  it('keeps a missing receipt uncertain without another POST',async()=>{
    const saved=storage(),request=vi.fn().mockResolvedValueOnce(session).mockRejectedValueOnce(new Error('lost')).mockResolvedValueOnce(session).mockRejectedValueOnce(new HttpResponseError(404,'not_found','not observed'));
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(client.cancel(target,1)).rejects.toThrow();
    await expect(client.recover(target)).rejects.toThrow();
    expect(client.pending()).not.toBeNull();expect(saved.data.size).toBe(1);
    await expect(client.cancel(target,1)).rejects.toThrow('先核实');
    expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
  });
  it('uses current state after a historical cancellation receipt',async()=>{
    const saved=storage();let key='';const pending={...blocked,state:'pending_verification',attempt:1,cancel_requested:true,state_revision:4};
    const complete={...pending,state:'complete',state_revision:5};
    const request=vi.fn(async(path:string,method?:string,body?:unknown)=>{
      if(path==='/access/session')return session;
      if(method==='POST'){key=(body as {idempotency_key:string}).idempotency_key;throw new Error('lost');}
      return {...recovery(key),accepted:pending,current:complete};
    });
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(client.cancel(target,3)).rejects.toThrow();
    expect(await client.recover(target)).toEqual(complete);
  });
  it('rejects foreign actor recovery before reading receipt',async()=>{
    const saved=storage(),request=vi.fn().mockResolvedValueOnce(session).mockRejectedValueOnce(new Error('lost')).mockResolvedValueOnce({...session,subject_id:other});
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(client.cancel(target,1)).rejects.toThrow();
    await expect(client.recover(target)).rejects.toMatchObject({code:'permission',message:'当前人员不是该命令的发起者'});
    expect(request).toHaveBeenCalledTimes(3);expect(client.pending()).toBeNull();
  });
  it('blocks a write when durable recovery storage is unavailable',async()=>{
    const saved={...storage(),setItem:()=>{throw new Error('storage denied');}};
    const request=vi.fn().mockResolvedValue(session);
    await expect(new ContentProcessingClient({request},new MemoryAccessToken(),saved).cancel(target,1)).rejects.toThrow();
    expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(0);
  });
  it('keeps a receipt recoverable if clearing storage fails after acceptance',async()=>{
    const saved={...storage(),removeItem:()=>{throw new Error('storage denied');}};
    const request=vi.fn().mockResolvedValueOnce(session).mockResolvedValueOnce(cancelled);
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),saved);
    await expect(client.cancel(target,1)).rejects.toThrow();
    expect(client.pending()).not.toBeNull();expect(saved.data.size).toBe(1);
  });
  it('rejects a late state from a previous session',async()=>{
    const token=new MemoryAccessToken();let finish!:(value:unknown)=>void;
    const client=new ContentProcessingClient({request:()=>new Promise(resolve=>{finish=resolve;})},token,storage());
    const pending=client.read(target);token.clear();finish(blocked);
    await expect(pending).rejects.toThrow('会话已变化');
  });
  it('serializes concurrent writes before session preflight resolves',async()=>{
    let finish!:(value:unknown)=>void;
    const request=vi.fn().mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;})).mockResolvedValue(cancelled);
    const client=new ContentProcessingClient({request},new MemoryAccessToken(),storage());
    const first=client.cancel(target,1);
    await expect(client.cancel(target,1)).rejects.toThrow('先核实');
    finish(session);expect(await first).toEqual(cancelled);
    expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
  });
});
