import {describe,it,expect,vi} from 'vitest';
import {ContentClient} from './content';
import {MemoryAccessToken} from './access';
import {DataError,HttpResponseError} from './contracts';
const id='a6600000-0000-4000-8000-000000000001';
const asset={id,environment:'TEST',owner_id:id,revision:1,selected_revision:1,name:'Governed',description:'',sources:[],disabled:false,created_at:'now',actor_id:id,trace_id:id,reason:'explicit',published:false,runtime_eligible:false};
describe('content public transport boundary',()=>{
  it('explains the Human boundary in Chinese and rejects a non-Human before any command write',async()=>{
    const request=vi.fn().mockResolvedValue({subject_id:id,subject_type:'service_identity'}),storage={getItem:()=>null,setItem:vi.fn()};
    const client=new ContentClient({request},new MemoryAccessToken(),storage);
    await expect(client.command('knowledge_asset.create',null,{name:'FAQ raw',environment:'TEST'},id)).rejects.toMatchObject({code:'permission',message:'内容操作需要当前人员'});
    expect(request).toHaveBeenCalledExactlyOnceWith('/access/session','GET',undefined);expect(storage.setItem).not.toHaveBeenCalled();expect(client.pending()).toBe(false);
  });
  it('clears a proven missing content command receipt without replaying its original write',async()=>{
    const pending={actor:id,key:id,operation:'knowledge_asset.create',scope:'00000000-0000-0000-0000-000000000000'};
    const saved=new Map([['abp.content.receipt.v1',JSON.stringify(pending)]]),storage={getItem:(key:string)=>saved.get(key)??null,setItem:(key:string,value:string)=>{saved.set(key,value);},removeItem:(key:string)=>{saved.delete(key);}};
    const failure=new HttpResponseError(404,'not_found','not observed'),request=vi.fn().mockResolvedValueOnce({subject_id:id,subject_type:'human'}).mockRejectedValueOnce(failure);
    const client=new ContentClient({request},new MemoryAccessToken(),storage);
    await expect(client.recover()).rejects.toBe(failure);
    expect(request).toHaveBeenNthCalledWith(2,'/content-command-receipts/'+id+'?operation=knowledge_asset.create&scope_id='+pending.scope,'GET',undefined);
    expect(request).toHaveBeenCalledTimes(2);expect(client.pending()).toBe(false);expect(saved.size).toBe(0);
  });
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
  it('recovers a committed upload after reload and explicitly associates the same File',async()=>{
    const saved=new Map<string,string>();const storage={getItem:(k:string)=>saved.get(k)??null,setItem:(k:string,v:string)=>{saved.set(k,v);},removeItem:(k:string)=>{saved.delete(k);}};
    const token=new MemoryAccessToken(),fileId='a6600000-0000-4000-8000-000000000003';
    let uploadKey='',uploadCount=0,updateCount=0;
    const file={name:'recover.txt',size:6,arrayBuffer:async()=>new TextEncoder().encode('secret').buffer} as File;
    const caps={media_types:['text/plain'],file_max_bytes:1024,request_max_bytes:2048,stored_bytes_limit:4096,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]} as const;
    const accepted=(operation:string,key:string,resource_id:string)=>({idempotency_key:key,operation,resource_id,target_id:resource_id,accepted_revision:operation==='file.create'?null:2,event_id:id,created_at:'now'});
    const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:id,subject_type:'human'};
      if(path==='/knowledge-assets/'+id&&method!=='PUT')return asset;
      if(path==='/files'&&method==='POST'){uploadCount++;uploadKey=(body as {idempotency_key:string}).idempotency_key;throw new DataError('network','lost accepted reply');}
      if(path.startsWith('/content-command-receipts/'))return accepted('file.create',uploadKey,fileId);
      if(path==='/files/'+fileId)return {id:fileId,owner_id:id,name:'recover.txt',media_type:'text/plain',byte_length:6,sha256:'a'.repeat(64),disabled:false};
      if(method==='PUT'){updateCount++;expect(body).toMatchObject({expected_revision:1,sources:[{file_id:fileId,label:'recover.txt'}]});return accepted('knowledge_asset.update',(body as {idempotency_key:string}).idempotency_key,id);}
      throw new Error('unexpected public request '+path);
    });
    const client=new ContentClient({request},token,storage);
    await expect(client.uploadSource(file,{...caps,media_types:[...caps.media_types],blockers:[]},id)).rejects.toThrow('lost accepted reply');
    expect([...saved.values()].join('')).not.toContain('secret');
    const reloaded=new ContentClient({request},token,storage);
    await reloaded.recover();expect(reloaded.hasUpload()).toBe(true);expect(updateCount).toBe(0);
    await reloaded.associateUploaded();expect(uploadCount).toBe(1);expect(updateCount).toBe(1);expect(reloaded.hasUpload()).toBe(false);
  });
  it('does not let a late rejected request erase a new session pending receipt',async()=>{
    const token=new MemoryAccessToken();let currentActor=id,rejectOld!:(v:unknown)=>void,resolveNew!:(v:unknown)=>void;
    let posts=0;const request=vi.fn(async(path:string,method?:string):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:currentActor,subject_type:'human'};
      if(method==='POST'){posts++;return new Promise((resolve,reject)=>{if(posts===1)rejectOld=reject;else resolveNew=resolve;});}
      throw new Error('unexpected request');
    });
    const client=new ContentClient({request},token);const old=client.command('knowledge_asset.create',null,{},id);
    await vi.waitFor(()=>expect(posts).toBe(1));currentActor='a6600000-0000-4000-8000-000000000002';token.clear();
    await expect(client.recover()).rejects.toThrow();const newer=client.command('knowledge_asset.create',null,{},currentActor);
    await vi.waitFor(()=>expect(posts).toBe(2));rejectOld(new HttpResponseError(409,'conflict','late rejection'));await expect(old).rejects.toThrow();expect(client.pending()).toBe(true);
    resolveNew({operation:'knowledge_asset.create',idempotency_key:currentActor,resource_id:currentActor,target_id:currentActor,accepted_revision:1,event_id:id,created_at:'now'});await newer;
  });
  it('recovers a lost association response without another upload or update, after denied lookup',async()=>{
    const saved=new Map<string,string>();const storage={getItem:(k:string)=>saved.get(k)??null,setItem:(k:string,v:string)=>{saved.set(k,v);},removeItem:(k:string)=>{saved.delete(k);}};
    const fileId='a6600000-0000-4000-8000-000000000003';let uploads=0,updates=0,key='',denied=true;
    const ack=(operation:string,idempotency_key:string,resource_id:string)=>({operation,idempotency_key,resource_id,target_id:resource_id,event_id:id,accepted_revision:operation==='file.create'?null:2,created_at:'now'});
    const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:id,subject_type:'human'};
      if(path==='/knowledge-assets/'+id&&method!=='PUT')return asset;
      if(path==='/files'){uploads++;return ack('file.create',(body as {idempotency_key:string}).idempotency_key,fileId);}
      if(path==='/files/'+fileId)return {id:fileId,owner_id:id,name:'original.txt',media_type:'text/plain',byte_length:1,sha256:'a'.repeat(64),disabled:false};
      if(method==='PUT'){updates++;key=(body as {idempotency_key:string}).idempotency_key;throw new HttpResponseError(503,'network','unknown association');}
      if(path.startsWith('/content-command-receipts/')){if(denied)throw new HttpResponseError(403,'permission','revoked');return ack('knowledge_asset.update',key,id);}
      throw new Error('unexpected request');
    });
    const file={name:'original.txt',size:1,arrayBuffer:async()=>new Uint8Array([120]).buffer} as File;
    const caps={media_types:['text/plain'],file_max_bytes:10,request_max_bytes:20,stored_bytes_limit:100,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]} as const;
    await expect(new ContentClient({request},new MemoryAccessToken(),storage).uploadSource(file,{...caps,media_types:[...caps.media_types],blockers:[]},id)).rejects.toThrow('unknown association');
    const reloaded=new ContentClient({request},new MemoryAccessToken(),storage);await expect(reloaded.recover()).rejects.toThrow('revoked');expect(reloaded.pending()).toBe(true);expect(reloaded.hasUpload()).toBe(true);
    denied=false;expect(await reloaded.recover()).toMatchObject({operation:'knowledge_asset.update',resource_id:id,accepted_revision:2});expect(reloaded.hasUpload()).toBe(false);expect(reloaded.pending()).toBe(false);expect(uploads).toBe(1);expect(updates).toBe(1);
  });
  it.each(['revision drift','disabled source'])('retains the saved File but rejects association after %s',async mode=>{
    const fileId='a6600000-0000-4000-8000-000000000003';let reads=0,uploads=0,updates=0;
    const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:id,subject_type:'human'};
      if(path==='/knowledge-assets/'+id&&method!=='PUT'){reads++;return {...asset,revision:mode==='revision drift'&&reads>1?2:1};}
      if(path==='/files'){uploads++;return {operation:'file.create',idempotency_key:(body as {idempotency_key:string}).idempotency_key,resource_id:fileId,target_id:fileId,event_id:id,accepted_revision:null,created_at:'now'};}
      if(path==='/files/'+fileId)return {id:fileId,owner_id:id,name:'original.txt',media_type:'text/plain',byte_length:1,sha256:'a'.repeat(64),disabled:mode==='disabled source'};
      if(method==='PUT'){updates++;throw new Error('must not write');}throw new Error('unexpected request');
    });
    const client=new ContentClient({request});const file={name:'original.txt',size:1,arrayBuffer:async()=>new Uint8Array([120]).buffer} as File;
    const caps={media_types:['text/plain'],file_max_bytes:10,request_max_bytes:20,stored_bytes_limit:100,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]} as const;
    await expect(client.uploadSource(file,{...caps,media_types:[...caps.media_types],blockers:[]},id)).rejects.toThrow();await expect(client.associateUploaded()).rejects.toThrow();expect(client.hasUpload()).toBe(true);expect(uploads).toBe(1);expect(updates).toBe(0);
  });
});

describe('retained source text',()=>{
  async function source(){
    const text='问题：\n提交后由谁处理？\n\n答案：\n调度人员转交。',body=new Blob([text]);
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await body.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join('');
    const file={id,owner_id:id,name:'原文.txt',media_type:'text/plain',byte_length:body.size,sha256:hash,disabled:false};
    return {text,body,file,ref:{id,file_id:id,sha256:hash,label:'原文.txt',position:0}};
  }
  it('reads exact original bytes through independent file authority without an engine call',async()=>{
    const s=await source(),request=vi.fn().mockResolvedValueOnce(s.file).mockResolvedValueOnce(s.body);
    expect(await new ContentClient({request}).sourceText(s.ref)).toEqual({file:s.file,text:s.text});
    expect(request.mock.calls).toEqual([['/files/'+id,'GET',undefined],['/files/'+id+'/content','GET',undefined,'blob']]);
  });
  it.each(['changed digest','disabled','invalid UTF8','wrong byte length','changed session','revoked content read'])('does not expose source for %s',async failure=>{
    const s=await source(),token=new MemoryAccessToken();
    if(failure==='changed digest')s.ref.sha256='0'.repeat(64);
    if(failure==='disabled')s.file.disabled=true;
    if(failure==='wrong byte length')s.body=new Blob(['other']);
    if(failure==='invalid UTF8'){
      s.body=new Blob([new Uint8Array([255,254])]);s.file.byte_length=s.body.size;
      s.file.sha256=s.ref.sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await s.body.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join('');
    }
    const request=vi.fn().mockResolvedValueOnce(s.file).mockImplementationOnce(async()=>{
      if(failure==='changed session')token.clear();
      if(failure==='revoked content read')throw new HttpResponseError(403,'permission','denied');
      return s.body;
    });
    await expect(new ContentClient({request},token).sourceText(s.ref)).rejects.toThrow();
    expect(request.mock.calls.every(call=>call[1]==='GET')).toBe(true);
  });
});

describe('binary source text projection',()=>{
 it.each([false,true])('checks extraction provenance and hash; tampered=%s',async tampered=>{
  const text='处理完成后关闭工单。',raw=new TextEncoder().encode(text),digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('');
  const file={id,owner_id:id,name:'原文.pdf',media_type:'application/pdf',byte_length:123,sha256:'a'.repeat(64),disabled:false},ref={id,file_id:id,sha256:file.sha256,label:file.name,position:0};
  const projection={file_id:id,source_sha256:file.sha256,profile:'platform-document-text/1;pypdf=6.21.4',text,text_sha256:tampered?'b'.repeat(64):digest,byte_length:raw.length,locations:[{kind:'page',number:1,start:0,end:raw.length}],original_bytes:false};
  const request=vi.fn().mockResolvedValueOnce(file).mockResolvedValueOnce(projection),result=new ContentClient({request}).sourceText(ref);
  if(tampered)await expect(result).rejects.toThrow();else expect(await result).toEqual({file,text,locations:projection.locations,derived:true});
  expect(request.mock.calls[1]).toEqual(['/files/'+id+'/text','GET',undefined]);
 });
});

describe('normal web source capture',()=>{
 it('recovers the original captured File then associates it without another capture',async()=>{
  const values=new Map<string,string>(),storage={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);},removeItem:(k:string)=>{values.delete(k);}};
  const fileId='a6600000-0000-4000-8000-000000000003';let key='',captures=0;
  const accepted=(operation:string,k:string,resource:string)=>({idempotency_key:k,operation,resource_id:resource,target_id:resource,accepted_revision:operation==='file.create'?null:2,event_id:id,created_at:'now'});
  const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
   if(path==='/access/session')return {subject_id:id,subject_type:'human'};
   if(path==='/knowledge-assets/'+id&&method!=='PUT')return asset;
   if(path==='/web-source-captures'){captures++;expect(body).toMatchObject({url:'https://localhost:19443/source.html',name:'网页说明',environment:'TEST'});key=(body as {idempotency_key:string}).idempotency_key;throw new DataError('network','lost capture reply');}
   if(path.startsWith('/content-command-receipts/'))return accepted('file.create',key,fileId);
   if(path==='/files/'+fileId)return {id:fileId,owner_id:id,name:'网页说明',media_type:'text/html',byte_length:20,sha256:'a'.repeat(64),disabled:false};
   if(method==='PUT'){expect(body).toMatchObject({sources:[{file_id:fileId,label:'网页说明'}]});return accepted('knowledge_asset.update',(body as {idempotency_key:string}).idempotency_key,id);}
   throw Error('unexpected request');
  });
  await expect(new ContentClient({request},new MemoryAccessToken(),storage).captureWebSource('https://localhost:19443/source.html','网页说明',id)).rejects.toThrow('lost capture reply');
  const restored=new ContentClient({request},new MemoryAccessToken(),storage);await restored.recover();await restored.associateUploaded();expect(captures).toBe(1);expect(restored.hasUpload()).toBe(false);expect(values.size).toBe(0);
 });
 it.each(['javascript:alert(1)','https://u:p@localhost:19443/page','https://localhost:19443/#fragment'])('rejects invalid capture URL before a write: %s',async url=>{
  const request=vi.fn();await expect(new ContentClient({request}).captureWebSource(url,'网页',id)).rejects.toThrow();expect(request).not.toHaveBeenCalled();
 });
 it('reads HTML projection and its exact capture origin without rendering HTML',async()=>{
  const text='报修完成后关闭工单。',bytes=new TextEncoder().encode(text),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
  const file={id,owner_id:id,name:'网页',media_type:'text/html',byte_length:100,sha256:'a'.repeat(64),disabled:false},source={id,file_id:id,sha256:file.sha256,label:file.name,position:0};
  const origin={file_id:id,url:'https://localhost:19443/page',captured_at:'2026-11-04T00:00:00Z',response_status:200,media_type:'text/html',encoding:'utf-8'};
  const projection={file_id:id,source_sha256:file.sha256,profile:'platform-html-text/1',text,text_sha256:hash,byte_length:bytes.length,locations:[{kind:'paragraph',number:1,start:0,end:bytes.length}],original_bytes:false};
  const request=vi.fn().mockResolvedValueOnce(file).mockResolvedValueOnce(projection).mockResolvedValueOnce(origin);
  expect(await new ContentClient({request}).sourceText(source)).toMatchObject({text,derived:true,origin});expect(request).toHaveBeenLastCalledWith('/files/'+id+'/web-origin','GET',undefined);
 });
});

describe('content capabilities decoder',()=>{
  const base={media_types:['text/plain'],file_max_bytes:1024,request_max_bytes:2048,stored_bytes_limit:4096,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[] as string[]};
  const read=(row:unknown)=>new ContentClient({request:vi.fn().mockResolvedValue(row)},new MemoryAccessToken(),{getItem:()=>null,setItem:vi.fn()}).capabilities();
  it('accepts a real boolean for processing and keeps retrieval and publication closed',async()=>{
    expect((await read({...base,processing_available:true})).processing_available).toBe(true);
    expect((await read(base)).processing_available).toBe(false);
    await expect(read({...base,processing_available:'yes'})).rejects.toThrow();
    await expect(read({...base,retrieval_available:true})).rejects.toThrow();
  });
});

describe('table files as knowledge sources',()=>{
  it.each([['orders.csv','text/csv'],['report.XLSX','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],['notes.md','text/markdown']])('sends %s as %s when the platform offers it',async(name,type)=>{
    const sent:string[]=[];
    const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{
      if(path==='/access/session')return {subject_id:id,subject_type:'human'};
      if(path==='/knowledge-assets/'+id&&method!=='PUT')return asset;
      if(path==='/files'&&method==='POST'){sent.push((body as {media_type:string}).media_type);throw new DataError('network','stop after the upload request');}
      throw new Error('unexpected public request '+path);
    });
    const client=new ContentClient({request},new MemoryAccessToken());
    const caps={media_types:['text/plain','text/markdown','text/csv','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'],file_max_bytes:1024,request_max_bytes:4096,stored_bytes_limit:8192,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]} as const;
    const file={name,size:4,arrayBuffer:async()=>new TextEncoder().encode('a,b\n').buffer} as File;
    await expect(client.uploadSource(file,{...caps,media_types:[...caps.media_types],blockers:[]},id)).rejects.toThrow('stop after the upload request');
    expect(sent).toEqual([type]);
  });
  it('refuses a table file the platform does not list',async()=>{
    const client=new ContentClient({request:vi.fn(async(path:string)=>path==='/knowledge-assets/'+id?asset:({subject_id:id,subject_type:'human'}))},new MemoryAccessToken());
    const caps={media_types:['text/plain'],file_max_bytes:1024,request_max_bytes:4096,stored_bytes_limit:8192,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:[]} as const;
    await expect(client.uploadSource({name:'a.csv',size:4,arrayBuffer:async()=>new ArrayBuffer(4)} as File,{...caps,media_types:[...caps.media_types],blockers:[]},id)).rejects.toThrow();
  });
});

describe('table files in the public decoders',()=>{
  const xlsx='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  it('reads the capabilities payload the server sends now that it lists csv and xlsx',async()=>{
    const payload={media_types:['text/plain','text/markdown','application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document',xlsx,'text/csv'],file_max_bytes:1048576,request_max_bytes:2097152,stored_bytes_limit:104857600,max_sources:20,processing_available:true,retrieval_available:false,publication_available:false,blockers:[]};
    const caps=await new ContentClient({request:vi.fn().mockResolvedValue(payload)},new MemoryAccessToken(),{getItem:()=>null,setItem:vi.fn()}).capabilities();
    expect(caps.media_types).toContain('text/csv');expect(caps.media_types).toContain(xlsx);
    await expect(new ContentClient({request:vi.fn().mockResolvedValue({...payload,media_types:['text/plain','application/zip']})},new MemoryAccessToken(),{getItem:()=>null,setItem:vi.fn()}).capabilities()).rejects.toThrow();
  });
  it.each([['订单.csv','text/csv'],['报表.xlsx',xlsx]])('reads the text projection of %s with the table profile',async(name,type)=>{
    const text='订单 第 2 行：编号: 1；客户: 甲',raw=new TextEncoder().encode(text),digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),b=>b.toString(16).padStart(2,'0')).join('');
    const file={id,owner_id:id,name,media_type:type,byte_length:123,sha256:'a'.repeat(64),disabled:false},ref={id,file_id:id,sha256:file.sha256,label:name,position:0};
    const projection={file_id:id,source_sha256:file.sha256,profile:'platform-table-text/1',text,text_sha256:digest,byte_length:raw.length,locations:[{kind:'paragraph',number:1,start:0,end:raw.length}],original_bytes:false};
    const read=await new ContentClient({request:vi.fn().mockResolvedValueOnce(file).mockResolvedValueOnce(projection)}).sourceText(ref);
    expect(read.text).toBe(text);expect(read.derived).toBe(true);
    const wrong=new ContentClient({request:vi.fn().mockResolvedValueOnce(file).mockResolvedValueOnce({...projection,profile:'platform-document-text/1;pypdf=6.21.4'})}).sourceText(ref);
    await expect(wrong).rejects.toThrow();
  });
});
