import {describe,it,expect,vi} from 'vitest';
import {AttachmentClient} from './attachments';
import {MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
import type {ContentCapabilities} from './content';
const actor='a6600000-0000-4000-8000-000000000001',context='a6600000-0000-4000-8000-000000000002',fileId='a6600000-0000-4000-8000-000000000003';
const caps:ContentCapabilities={media_types:['text/plain'],file_max_bytes:1024,request_max_bytes:2048,stored_bytes_limit:4096,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]};
const file={name:'private.txt',size:6,arrayBuffer:async()=>new TextEncoder().encode('secret').buffer} as File;
function fixture(){
  const values=new Map<string,string>(),storage={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}};
  const token=new MemoryAccessToken();let uploadKey='',attachKey='',unknownUpload=true,unknownAttach=true,denied=false,currentActor=actor;
  const accepted=(operation:string,key:string)=>({idempotency_key:key,operation,conversation_id:context,attachment_id:fileId,accepted_revision:operation==='attach'?1:2,event_id:actor,created_at:'now'});
  const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
    if(path==='/access/session')return {subject_id:currentActor,subject_type:'human'};
    if(denied)throw new HttpResponseError(403,'permission','revoked');
    if(path==='/conversations/'+context)return {id:context,owner_id:actor,status:'active',revision:1};
    if(path==='/files'&&method==='POST'){uploadKey=(body as {idempotency_key:string}).idempotency_key;if(unknownUpload)throw new DataError('network','upload unknown');return {operation:'file.create',idempotency_key:uploadKey,resource_id:fileId,target_id:fileId,event_id:actor,accepted_revision:null,created_at:'now'};}
    if(path.startsWith('/content-command-receipts/'))return {operation:'file.create',idempotency_key:uploadKey,resource_id:fileId,target_id:fileId,accepted_revision:null};
    if(path==='/files/'+fileId)return {id:fileId,owner_id:actor,name:'private.txt',media_type:'text/plain',sha256:'a'.repeat(64),byte_length:6,disabled:false,environment:'TEST'};
    if(path==='/conversations/'+context+'/attachments'&&method==='POST'){attachKey=(body as {idempotency_key:string}).idempotency_key;if(unknownAttach)throw new DataError('network','association unknown');return accepted('attach',attachKey);}
    if(path.includes('/attachment-receipts/'))return accepted('attach',attachKey);
    if(path.endsWith('/attachments?limit=100&offset=0'))return {items:[],next_offset:null};
    throw new Error('unexpected '+path);
  });
  return {values,storage,token,request,client:()=>new AttachmentClient({request},context,actor,storage,token),grant:(value:boolean)=>{denied=!value;},actor:(value:string)=>{currentActor=value;},known:()=>{unknownUpload=false;unknownAttach=false;}};
}
describe('conversation attachment recovery',()=>{
  it('recovers upload and association after navigation with no resend or stored content',async()=>{
    const f=fixture(),first=f.client();await expect(first.upload(file,caps,1)).rejects.toThrow('upload unknown');
    expect(first.pending()).toBe('upload');expect([...f.values.values()].join('')).not.toContain('secret');expect([...f.values.values()].join('')).not.toContain('private.txt');
    const next=f.client();await next.recover();expect(next.pending()).toBe('ready');expect((await next.readyFile()).id).toBe(fileId);
    await expect(next.attach('private purpose')).rejects.toThrow('association unknown');expect([...f.values.values()].join('')).not.toContain('private purpose');
    const final=f.client();await final.recover();expect(final.pending()).toBeNull();
    expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(2);
    expect(f.request.mock.calls.some(call=>call[0].includes('knowledge'))).toBe(false);
  });
  it('does not cancel or repeat an unknown upload; ready cancellation preserves File',async()=>{
    const f=fixture(),client=f.client();await expect(client.upload(file,caps,1)).rejects.toThrow();expect(()=>client.cancel()).toThrow('结果未知');await expect(client.upload(file,caps,1)).rejects.toThrow();await client.recover();client.cancel();expect(client.pending()).toBeNull();expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  });
  it('retains unknown recovery through revocation without exposing File',async()=>{
    const f=fixture(),client=f.client();await expect(client.upload(file,caps,1)).rejects.toThrow();f.grant(false);await expect(client.recover()).rejects.toThrow('revoked');expect(client.pending()).toBe('upload');expect(f.request.mock.calls.some(call=>call[0]==='/files/'+fileId)).toBe(false);
  });
  it('isolates users and contexts and never reads another actors receipt',async()=>{
    const f=fixture(),client=f.client();await expect(client.upload(file,caps,1)).rejects.toThrow();expect(new AttachmentClient({request:f.request},fileId,actor,f.storage,f.token).pending()).toBeNull();expect(new AttachmentClient({request:f.request},context,fileId,f.storage,f.token).pending()).toBeNull();f.actor(fileId);await expect(client.recover()).rejects.toThrow('发起人');expect(f.request.mock.calls.some(call=>call[0].startsWith('/content-command-receipts/'))).toBe(false);
  });
  it('rejects a stale client before requests when authentication changes',async()=>{
    const f=fixture(),client=f.client();f.token.clear();await expect(client.page()).rejects.toThrow('身份已变化');expect(f.request).not.toHaveBeenCalled();
  });
  it('blocks duplicate submissions and only clears a proven absent receipt',async()=>{
    const f=fixture(),client=f.client();await expect(client.upload(file,caps,1)).rejects.toThrow();const before=f.request.mock.calls.length;await expect(client.upload(file,caps,1)).rejects.toThrow();expect(f.request).toHaveBeenCalledTimes(before);
    f.request.mockImplementation(async(path)=>{if(path==='/access/session')return {subject_id:actor,subject_type:'human'};if(path==='/conversations/'+context)return {};throw new HttpResponseError(404,'not_found','absent');});await expect(client.recover()).rejects.toThrow('absent');expect(client.pending()).toBeNull();
  });
  it('saves recovery metadata before writing and fails closed if storage fails',async()=>{
    const f=fixture();const client=new AttachmentClient({request:f.request},context,actor,{getItem:()=>null,setItem:()=>{throw new Error('storage unavailable');}},f.token);await expect(client.upload(file,caps,1)).rejects.toThrow('storage unavailable');expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
  });
  it('rejects a stale context revision before creating a File',async()=>{const f=fixture();await expect(f.client().upload(file,caps,2)).rejects.toThrow('修订已变化');expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);});
  it('preserves upload correlation when recording the accepted File fails',async()=>{
    const f=fixture();f.known();let writes=0;const storage={getItem:f.storage.getItem,setItem:(key:string,value:string)=>{if(++writes===2)throw new Error('storage interrupted');f.storage.setItem(key,value);}};
    const client=new AttachmentClient({request:f.request},context,actor,storage,f.token);await expect(client.upload(file,caps,1)).rejects.toThrow('storage interrupted');expect(client.pending()).toBe('upload');const reloaded=f.client();await reloaded.recover();expect(reloaded.pending()).toBe('ready');expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  });
  it('requires a separate explicit association after a successful upload',async()=>{
    const f=fixture();f.known();const client=f.client();await client.upload(file,caps,1);expect(client.pending()).toBe('ready');expect(f.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);await client.attach('purpose');expect(client.pending()).toBeNull();
  });
});


describe('instance attachment boundary',()=>{
  function instanceFixture(){
    const f=fixture();let terminal=false,creator=actor,deny=false;const calls:unknown[]=[];
    const attachment={id:fileId,instance_id:context,creator_id:actor,business_id:actor,business_version_id:context,business_hash:'b'.repeat(64),file_id:fileId,file_sha256:'a'.repeat(64),purpose:'support',revision:1,state:'attached',created_at:'now',removed_at:null};
    const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:actor,subject_type:'human'};
      if(deny)throw new HttpResponseError(403,'permission','revoked');
      if(path==='/business-instances/'+context)return {id:context,business_id:actor,version_id:context,applicant_id:fileId,workflow_state:terminal?'completed':'running',revision:3};
      if(path.endsWith('/attachments?limit=100&offset=0'))return {items:[{...attachment,creator_id:creator}],next_offset:null};
      if(path==='/files')return {operation:'file.create',idempotency_key:(body as {idempotency_key:string}).idempotency_key,resource_id:fileId,target_id:fileId,event_id:actor,accepted_revision:null,created_at:'now'};
      if(method==='POST'){calls.push(body);throw new DataError('network','unknown');}
      if(path.includes('/attachment-receipts/'))return {idempotency_key:path.split('/').at(-1)?.split('?')[0],operation:path.includes('operation=remove')?'remove':'attach',instance_id:context,attachment_id:fileId,accepted_revision:path.includes('operation=remove')?2:1,event_id:actor,created_at:'now'};
      throw new Error(path);
    });
    return {...f,request,calls,client:()=>new AttachmentClient({request},context,actor,f.storage,f.token,'instance'),terminal:()=>{terminal=true;},otherCreator:()=>{creator=fileId;},revoke:()=>{deny=true;}};
  }
  it('keeps Instance recovery separate from Conversation and sends exact expected revision',async()=>{
    const f=instanceFixture(),client=f.client();expect(await client.currentRevision()).toBe(3);
    await client.upload(file,caps,3);await expect(client.attach('support')).rejects.toThrow('unknown');
    expect(f.calls[0]).toMatchObject({expected_instance_revision:3,file_id:fileId});expect(f.calls[0]).not.toHaveProperty('expected_conversation_revision');
    expect(new AttachmentClient({request:f.request},context,actor,f.storage,f.token).pending()).toBeNull();
    const next=f.client();await next.recover();expect(next.pending()).toBeNull();expect(f.calls).toHaveLength(1);
  });
  it('allows shared read while creator-only UI removal cannot become ownership authority',async()=>{
    const f=instanceFixture(),client=f.client();f.otherCreator();const rows=await client.page();expect(rows).toHaveLength(1);expect(client.canRemove(rows[0])).toBe(false);
    await expect(client.remove(rows[0],3)).rejects.toThrow();expect(f.calls).toHaveLength(0);
  });
  it('does not upload into terminal instance and keeps original unknown receipt on revocation',async()=>{
    const f=instanceFixture(),client=f.client();const [row]=await client.page();await expect(client.remove(row,3)).rejects.toThrow('unknown');f.revoke();await expect(client.recover()).rejects.toThrow('revoked');expect(client.pending()).toBe('remove');
    const t=instanceFixture();t.terminal();expect(await t.client().currentRevision()).toBeNull();await expect(t.client().upload(file,caps,3)).rejects.toThrow('修订已变化');expect(t.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
  });
});
