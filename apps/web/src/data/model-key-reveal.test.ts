import {expect,it,vi} from 'vitest';
import {ModelKeyRevealClient} from './model-key-reveal';
const id=(n:number)=>'a9920000-0000-4000-8000-'+String(n).padStart(12,'0');
const row={id:id(1),revision:7,selected_revision:7,disabled:false,configuration:{environment:'TEST' as const}};
const status={registry_id:row.id,registry_revision:7,generation:id(2),status:'stored' as const,feature_enabled:true,reveal_allowed:true};
const reply={registry_id:row.id,registry_revision:7,generation:id(2),secret:'SYNTHETIC_KEY_FOR_REVEAL_ONLY'};
it('only explicit reveal reads a transient value with exact fields, no replacement-Key payload',async()=>{
 const request=vi.fn(async(_path:string,method?:string)=>method==='POST'?reply:status),client=new ModelKeyRevealClient({request});
 expect(await client.status(row)).toEqual(status);expect(request).toHaveBeenCalledTimes(1);
 const c=new AbortController();expect(await client.reveal(row,status,c.signal)).toBe(reply.secret);
 expect(request.mock.calls[1][0]).toBe('/model-registry/'+row.id+'/credential/reveal');
 expect(JSON.stringify(request.mock.calls)).not.toContain(reply.secret);
});
it.each(['off','permission','revision','generation','mask','extra','cancel'])('rejects %s without adopting plaintext',async fault=>{
 const s={...status},value={...reply},controller=new AbortController();
 if(fault==='off'){s.feature_enabled=false;s.reveal_allowed=false;}
 if(fault==='permission')s.reveal_allowed=false;
 if(fault==='revision')value.registry_revision++;
 if(fault==='generation')value.generation=id(3);
 if(fault==='mask')value.secret='••••••••';
 if(fault==='extra')Object.assign(value,{unsafe:reply.secret});
 if(fault==='cancel')controller.abort();
 const request=vi.fn(async()=>value),client=new ModelKeyRevealClient({request});
 await expect(client.reveal(row,s,controller.signal)).rejects.toThrow();
 if(['off','permission','cancel'].includes(fault))expect(request).not.toHaveBeenCalled();
});
it('mismatched or invented status cannot arm a reveal',async()=>{
 for(const value of [{...status,registry_revision:8},{...status,feature_enabled:false},{...status,generation:null},{...status,status:'available'}]){
  await expect(new ModelKeyRevealClient({request:async()=>value}).status(row)).rejects.toThrow();
 }
});
