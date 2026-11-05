import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {HttpResponseError,type RecordModel} from './contracts';
import {EventConfigurationClient} from './event-configuration';
import type {IntegrationRepository} from './integration-api';
const id=(n:number)=>'a6000000-0000-4000-8000-'+String(n).padStart(12,'0');
function fixture(lost=''){
 const data=new Map<string,string>(),store={getItem:(key:string)=>data.get(key)??null,setItem:(key:string,value:string)=>{data.set(key,value);}};
 let actor=id(1),binding:Record<string,unknown>={};
 const source:RecordModel={id:id(2),name:'Local event',source:'api',module:'data-sources',status:'enabled',revision:1,updatedAt:'',description:'',fields:{kind:'event'},links:[]};
 const cap:RecordModel={...source,id:id(3)+'@1',name:'Callback',module:'capabilities',status:'Detected',fields:{provider:source.id,kind:'Event'}};
 const api={createSource:vi.fn(async()=>{if(lost==='source')throw Error('lost');return source;}),get:vi.fn(async()=>source),sourceCreationRequest:vi.fn(async()=>source),bind:vi.fn(async(_id:string,value:Record<string,unknown>)=>{binding=value;if(lost==='binding')throw Error('lost');return value;}),bindings:vi.fn(async()=>[binding]),detect:vi.fn(async()=>{if(lost==='candidate')throw Error('lost');return cap;}),creationRequest:vi.fn(async()=>cap)};
 const make=()=>new EventConfigurationClient(api as unknown as IntegrationRepository,async()=>({subject_id:actor,subject_type:'human'}),store,new MemoryAccessToken());
 return {api,source,cap,make,setActor:(value:string)=>{actor=value;},input:{source:'',sourceName:'Local event',name:'Callback',service:id(4),credential:id(5)}};
}
it.each(['source','binding','candidate'])('reads the retained %s after reopening without repeating commands',async stage=>{
 const f=fixture(stage),first=f.make();await expect(first.start(f.input)).rejects.toThrow('lost');
 expect(first.pending()?.uncertain).toBe(true);
 const reopened=f.make(),counts=[f.api.createSource.mock.calls.length,f.api.bind.mock.calls.length,f.api.detect.mock.calls.length];
 await expect(reopened.start(f.input)).rejects.toThrow('原事件配置');await expect(reopened.continue()).rejects.toThrow('核实原事件配置');
 await reopened.recover();expect([f.api.createSource.mock.calls.length,f.api.bind.mock.calls.length,f.api.detect.mock.calls.length]).toEqual(counts);
 if(stage!=='candidate')await reopened.continue();
 expect(reopened.pending()?.phase).toBe('done');expect(f.api.createSource).toHaveBeenCalledTimes(1);expect(f.api.bind).toHaveBeenCalledTimes(1);expect(f.api.detect).toHaveBeenCalledTimes(1);
 reopened.finish();expect(reopened.pending()).toBeNull();
});
it('reuses an explicitly selected source and keeps exact binding identity',async()=>{
 const f=fixture(),client=f.make();await client.start({...f.input,source:f.source.id});expect(f.api.createSource).not.toHaveBeenCalled();expect(f.api.get).toHaveBeenCalledWith('data-sources',f.source.id);
 expect(f.api.bind.mock.calls[0][1]).toMatchObject({source_id:f.source.id,service_identity_id:id(4),signing_credential_ref:id(5),environment:'TEST',revision:1});
});
it.each(['actor','404','binding-mismatch'])('preserves the unknown lock for %s',async kind=>{
 const f=fixture('binding'),client=f.make();await expect(client.start(f.input)).rejects.toThrow();const original=client.pending();
 if(kind==='actor')f.setActor(id(9));else if(kind==='404')f.api.bindings.mockRejectedValue(new HttpResponseError(404,'not_found','missing'));else f.api.bindings.mockResolvedValue([{...f.api.bind.mock.calls[0][1],service_identity_id:id(9)}]);
 await expect(f.make().recover()).rejects.toThrow();expect(client.pending()).toEqual(original);expect(f.api.bind).toHaveBeenCalledTimes(1);expect(f.api.detect).not.toHaveBeenCalled();
});
it('permits continuing only after an explicit non-accepting response',async()=>{
 const f=fixture(),client=f.make();f.api.bind.mockRejectedValueOnce(new HttpResponseError(403,'permission','denied'));
 await expect(client.start(f.input)).rejects.toThrow();expect(client.pending()).toMatchObject({phase:'binding',uncertain:false});await client.continue();expect(client.pending()?.phase).toBe('done');expect(f.api.createSource).toHaveBeenCalledTimes(1);
});
