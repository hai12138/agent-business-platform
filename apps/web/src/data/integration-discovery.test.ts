import {expect,it} from 'vitest';
import {HttpRepository} from './http';
import {MockRepository} from './mock';
import {PlatformService} from './service';
import {IntegrationDiscoveryService} from './integration-discovery';

const source='b4400000-0000-4000-8000-000000000001',binding='b4400000-0000-4000-8000-000000000002',job='b4400000-0000-4000-8000-000000000003',run='b4400000-0000-4000-8000-000000000004';
const reference={source_id:source,binding_id:binding,revision:2};
const config={id:binding,source_id:source,revision:2,kind:'postgresql',environment:'TEST',enabled:true,schema_name:'public',table_name:'records',columns:['id'],operation:'select'};
it('localizes binding guards while refusing stale discovery without writes',async()=>{
 const requests:string[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(_input,init)=>{
  requests.push(init?.method??'GET');return Response.json([{...config,revision:3,enabled:false}]);
 }),'mock',{'data-sources':'api'});
 const service=new IntegrationDiscoveryService(platform),selected={id:binding,sourceId:source,revision:2,relation:'public.records',columns:['id'],enabled:true};
 expect(()=>service.intent(source,{...selected,enabled:false})).toThrow('请选择当前启用的精确测试环境绑定');
 const intent=service.intent(source,selected);
 await expect(intent.confirm()).rejects.toMatchObject({code:'conflict',message:'绑定已更新或停用；不会重新启用旧配置'});
 await expect(intent.confirm()).rejects.toMatchObject({code:'conflict'});
 expect(requests).toEqual(['GET']);expect(selected).toEqual({id:binding,sourceId:source,revision:2,relation:'public.records',columns:['id'],enabled:true});
});
it('reads actual metadata and confirms one pinned discovery job, then refreshes without redispatch',async()=>{
 const requests:{path:string;method:string}[]=[];let requestId='';
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input),method=init?.method??'GET';requests.push({path,method});
  if(path.endsWith('/bindings'))return Response.json([{...config,revision:1,enabled:true},config]);
  if(path.endsWith('/discovery'))return Response.json([{id:run,source_id:source,kind:'postgresql',candidates:[{capability_id:job,name:'Query records',kind:'Query',locator:'public.records'}],metadata:{binding:reference,schema_name:'public',table_name:'records',columns:[{name:'id',data_type:'uuid',nullable:false}]}}]);
  if(method==='POST'){const body=JSON.parse(String(init?.body));expect(body.binding_id).toBe(binding);expect(body.binding_revision).toBe(2);requestId=body.request_id;}
  return Response.json({id:job,request_id:requestId,binding:reference,revision:method==='POST'?1:3,state:method==='POST'?'queued':'completed',result_id:method==='POST'?null:run});
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const service=new IntegrationDiscoveryService(platform),view=await service.load(source);
 expect(view.bindings).toHaveLength(1);expect(view.runs[0].metadata?.columns).toEqual([{name:'id',type:'uuid',nullable:false}]);
 const intent=service.intent(source,view.bindings[0]);
 expect((await Promise.all([intent.confirm(),intent.confirm()])).map(row=>row.state)).toEqual(['queued','queued']);
 expect(await intent.refresh()).toMatchObject({state:'completed',resultId:run});
 expect(requests.filter(row=>row.method==='POST')).toHaveLength(1);
});
