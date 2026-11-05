import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
import { PlatformService } from './service';
import { IntegrationWorkspaceService } from './integration-workspace';
import { resourceImpact, saveEnterpriseMapping, simulateSourceQuery } from './resource-registry';

const sourceId='a4400000-0000-4000-8000-000000000001';
const capabilityId='a4400000-0000-4000-8000-000000000002';
const timestamp='2026-09-23T00:00:00Z';
const source={id:sourceId,name:'Governed source',kind:'rest',revision:3,enabled:true,created_at:timestamp,updated_at:timestamp};
const candidate={id:capabilityId,version:2,revision:4,name:'Record lookup',kind:'Query',source_id:sourceId,state:'Detected',created_at:timestamp,updated_at:timestamp,contract:null,contract_digest:null,test_evidence:null,published_at:null};

it('localizes fixed source and contract diagnostics while preserving raw catalog values and review gates',async()=>{
 const requests:string[]=[];
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  requests.push(init?.method??'GET');return Response.json(String(input).includes('/data-sources')?{...source,kind:'event'}:candidate);
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const origin=await service.get('data-sources',sourceId),record=await service.get('capabilities',capabilityId+'@2');
 expect(origin).toMatchObject({name:source.name,status:'enabled',fields:{kind:'event',type:'Event',endpoint:'由独立提供方绑定指定'}});
 expect(record).toMatchObject({name:candidate.name,status:'Detected',fields:{kind:'Query',scope:'enterprise',contract:'null'}});
 await expect(service.http.integrations.saveMapping(record,[])).rejects.toMatchObject({code:'conflict',message:'请先确认完整候选契约；已发布版本必须另建修订'});
 await expect(new IntegrationWorkspaceService(service).testIntent(record,{}).confirm()).rejects.toMatchObject({code:'conflict',message:'需完成独立审查后才能运行真实契约测试'});
 expect(requests.every(method=>method==='GET')).toBe(true);
});

it('reads the pinned mapping rather than a newer provider revision and never creates sample evidence',async()=>{
 const bindingId='a4400000-0000-4000-8000-000000000005';
 const contract={semantics:'Lookup',provider:{source_id:sourceId,binding_id:bindingId,revision:1},environment:'TEST',input_schema:{type:'object'},output_schema:{type:'object',properties:{result:{type:'string'}},required:['result']}};
 const binding={id:bindingId,revision:1,source_id:sourceId,environment:'TEST',kind:'rest',enabled:true,response_mapping:{fields:[{source:['data','raw'],target:'result',required:true,transform:'trim'}]}};
 const repository=new HttpRepository('/api',async(input)=>Response.json(String(input).endsWith('/bindings')?[{...binding,revision:2,response_mapping:{fields:[]}},binding]:{...candidate,state:'Review',contract}));
 const record=await repository.get('capabilities',capabilityId+'@2');
 expect(await repository.integrations.mapping(record)).toEqual([{source:'data.raw',target:'result',required:true,transform:'去除首尾空格',type:'string'}]);
 expect(record.fields.sample).toBeUndefined();
 expect(record.fields.mapping_validated).toBeUndefined();
});

it('retains an uncertain confirmation without retrying or claiming preview success',async()=>{
 let writes=0;
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(_input,init)=>{
  if(init?.method==='POST'){writes++;throw new Error('transport unavailable');}
  return Response.json({...candidate,state:'Review'});
 }),'mock',{capabilities:'api'});
 const intent=new IntegrationWorkspaceService(service).testIntent(await service.get('capabilities',capabilityId+'@2'),{});
 await expect(intent.confirm()).rejects.toMatchObject({code:'network'});
 await expect(intent.confirm()).rejects.toMatchObject({code:'network'});
 await expect(intent.refresh()).rejects.toMatchObject({code:'validation'});
 expect(writes).toBe(1);
 expect(intent.sent).toBe(true);
});

it.each([401,403,404,409,422])('distinguishes explicit HTTP %i rejection from an uncertain dispatch',async status=>{
 let writes=0;
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(_input,init)=>{
  if(init?.method==='POST'){writes++;return new Response(null,{status});}
  return Response.json({...candidate,state:'Review'});
 }),'mock',{capabilities:'api'});
 const intent=new IntegrationWorkspaceService(service).testIntent(await service.get('capabilities',capabilityId+'@2'),{});
 await expect(intent.confirm()).rejects.toMatchObject({status});expect(intent.sent).toBe(false);
 await expect(intent.confirm()).rejects.toMatchObject({status});expect(writes).toBe(1);
 await expect(intent.refresh()).rejects.toMatchObject({code:'conflict'});
});

it('previews explicit sample transformations locally without generating real TEST evidence',()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{throw new Error('Sample must not be uploaded');}),'mock',{capabilities:'api'});
 const workspace=new IntegrationWorkspaceService(service);
 const fields=[{source:'data.phone',target:'phone',required:true,transform:'按手机号规则脱敏',type:'string'},{source:'data.name',target:'name',required:false,transform:'去除首尾空格',type:'string'}];
 expect(workspace.previewMapping({data:{phone:'13800138000',name:' Alice '}},fields)).toEqual({phone:'138****8000',name:'Alice'});
 expect(workspace.previewMapping({data:{phone:'13800138000'}},fields)).toEqual({phone:'138****8000'});
 expect(()=>workspace.previewMapping({data:{phone:'bad'}},fields)).toThrow();
 expect(()=>workspace.previewMapping({data:{}},fields)).toThrow();
});

it('one confirmed test intent queues once and refreshes through reads only',async()=>{
 const runId='a4400000-0000-4000-8000-000000000004';
 const requests:string[]=[];
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input);requests.push((init?.method??'GET')+' '+path);
  if(!path.endsWith('/tests')&&!path.includes('/capability-tests/'))return Response.json({...candidate,state:'Review'});
  return Response.json({id:runId,request_id:init?.body?JSON.parse(String(init.body)).request_id:requestId,revision:1,capability:{capability_id:capabilityId,version:2},state:'queued',output:{},updated_at:timestamp});
 }),'mock',{capabilities:'api'});
 const requestId='a4400000-0000-4000-8000-000000000003';
 const intent=new IntegrationWorkspaceService(service).testIntent(await service.get('capabilities',capabilityId+'@2'),{record_id:'explicit-user-input'},requestId);
 const [one,two]=await Promise.all([intent.confirm(),intent.confirm()]);
 expect(one.id).toBe(two.id);expect(one.state).toBe('queued');
 expect((await intent.refresh()).id).toBe(runId);
 expect(requests.filter(value=>value.startsWith('POST '))).toEqual(['POST /api/v1/enterprise-capabilities/'+capabilityId+'/versions/2/tests']);
 expect(requests.at(-1)).toBe('GET /api/v1/capability-tests/'+runId);
});

it('keeps real publication and new version commands separate and revision-bound',async()=>{
 const writes:{path:string;body:unknown}[]=[];
 const http=new HttpRepository('/api',async(input,init)=>{
  const path=String(input);if(init?.body)writes.push({path,body:JSON.parse(String(init.body))});
  return Response.json({...candidate,state:path.endsWith('/publish')?'Published':path.endsWith('/revise')?'Candidate':'Test',revision:path.endsWith('/publish')?5:path.endsWith('/revise')?1:4,version:path.endsWith('/revise')?3:2});
 });
 const service=new PlatformService(new MockRepository(),http,'mock',{capabilities:'api'});
 const tested=await service.get('capabilities',capabilityId+'@2');
 const published=await service.publish(tested);
 expect(published.status).toBe('Published');
 const revised=await service.revise(published);
 expect(revised).toMatchObject({id:capabilityId+'@3',status:'Candidate',revision:1,source:'api'});
 expect(writes).toEqual([
  {path:'/api/v1/enterprise-capabilities/'+capabilityId+'/versions/2/publish',body:{expected_revision:4}},
  {path:'/api/v1/enterprise-capabilities/'+capabilityId+'/versions/2/revise',body:{expected_revision:5}},
 ]);
});

it('cannot revive a disabled newer binding by editing a historical mapping',async()=>{
 const bindingId='a4400000-0000-4000-8000-000000000005';
 const contract={semantics:'Lookup',provider:{source_id:sourceId,binding_id:bindingId,revision:1},environment:'TEST',input_schema:{type:'object'},output_schema:{type:'object',properties:{result:{type:'string'}},required:['result']}};
 const binding={id:bindingId,revision:1,kind:'rest',source_id:sourceId,environment:'TEST',enabled:true};
 const writes:unknown[]=[];
 const http=new HttpRepository('/api',async(input,init)=>{
  if(init?.body)writes.push(JSON.parse(String(init.body)));
  if(String(input).endsWith('/bindings'))return Response.json(init?.body?JSON.parse(String(init.body)):[binding,{...binding,revision:2,enabled:false}]);
  return Response.json({...candidate,state:'Candidate',contract});
 });
 const service=new PlatformService(new MockRepository(),http,'mock',{capabilities:'api'});
 await expect(saveEnterpriseMapping(await service.get('capabilities',capabilityId+'@2'),[{source:'raw',target:'result',required:true,transform:'保持原值'}],{},service)).rejects.toMatchObject({code:'conflict'});
 expect(writes).toEqual([]);
});

it('saves a mapping against an exact existing contract without changing classification or saving the sample',async()=>{
 const bindingId='a4400000-0000-4000-8000-000000000005';
 const schema={type:'object',properties:{result:{type:'string'}},required:['result']};
 const contract={kind:'Query',semantics:'Lookup approved record',provider:{source_id:sourceId,binding_id:bindingId,revision:1},environment:'TEST',input_schema:{type:'object'},output_schema:schema,classification:'Sensitive',risk:'medium'};
 const binding={id:bindingId,revision:1,kind:'rest',source_id:sourceId,environment:'TEST',origin:'https://example.invalid',path:'/lookup',method:'GET',approved_addresses:['192.0.2.1'],enabled:true,authentication:'none',credential_ref:null,response_mapping:{fields:[{source:['raw'],target:'result',required:true,transform:'identity'}]}};
 const writes:{path:string;body:unknown}[]=[];
 const http=new HttpRepository('/api',async(input,init)=>{
  const path=String(input),body=init?.body?JSON.parse(String(init.body)):undefined;
  if(body)writes.push({path,body});
  if(path.endsWith('/bindings'))return Response.json(body??[binding]);
  return Response.json({...candidate,state:'Candidate',contract:body?.contract??contract,revision:body?5:4});
 });
 const service=new PlatformService(new MockRepository(),http,'mock',{capabilities:'api','data-sources':'api'});
 const before=await service.mock.list('capabilities');
 const saved=await saveEnterpriseMapping(await service.get('capabilities',capabilityId+'@2'),[{source:'raw',target:'result',required:true,transform:'去除首尾空格',type:'string'}],{raw:' never-persist-this-sample '},service);
 expect(saved.revision).toBe(5);
 expect(writes).toEqual([
  {path:'/api/v1/data-sources/'+sourceId+'/bindings',body:{...binding,revision:2,response_mapping:{fields:[{source:['raw'],target:'result',required:true,transform:'trim'}]}}},
  {path:'/api/v1/enterprise-capabilities/'+capabilityId+'/versions/2/contract',body:{expected_revision:4,contract:{...contract,provider:{...contract.provider,revision:2}}}},
 ]);
 expect(await service.mock.list('capabilities')).toEqual(before);
});

it('fails closed on denied catalog reads, foreign versions and unknown test outcomes',async()=>{
 const denied=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>new Response(null,{status:403})),'mock',{capabilities:'api'});
 await expect(denied.list('capabilities')).rejects.toMatchObject({code:'permission'});
 const foreign=new HttpRepository('/api',async()=>Response.json({...candidate,version:3}));
 await expect(foreign.get('capabilities',capabilityId+'@2')).rejects.toMatchObject({code:'validation'});
 const runId='a4400000-0000-4000-8000-000000000004';
 const unknown=new HttpRepository('/api',async()=>Response.json({id:runId,request_id:runId,revision:2,capability:{capability_id:capabilityId,version:2},state:'result_unknown',output:{verified:true},updated_at:timestamp}));
 const result=await unknown.integrations.testResult(runId,capabilityId+'@2');
 expect(result.state).toBe('result_unknown');
 expect(result.output).toEqual({});
});

it('queues one explicit TEST request and reads its receipt without attaching or publishing',async()=>{
 const requestId='a4400000-0000-4000-8000-000000000003',runId='a4400000-0000-4000-8000-000000000004';
 const requests:{path:string;method:string;body:unknown}[]=[];
 const repository=new HttpRepository('/api',async(input,init)=>{
  const path=String(input);requests.push({path,method:init?.method??'GET',body:init?.body?JSON.parse(String(init.body)):null});
  return Response.json({id:runId,request_id:requestId,revision:1,capability:{capability_id:capabilityId,version:2},state:'queued',output:{},created_at:timestamp,updated_at:timestamp});
 });
 const run=await repository.integrations.prepareTest(capabilityId+'@2',requestId,{record_id:'input-42'});
 expect(run).toMatchObject({id:runId,state:'queued',capabilityId,version:2,output:{}});
 expect(await repository.integrations.testResult(run.id,capabilityId+'@2')).toEqual(run);
 expect(requests).toEqual([
  {path:'/api/v1/enterprise-capabilities/'+capabilityId+'/versions/2/tests',method:'POST',body:{request_id:requestId,input:{record_id:'input-42'}}},
  {path:'/api/v1/capability-tests/'+runId,method:'GET',body:null},
 ]);
});

it('never presents preview samples or preview dependency counts as real source evidence',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input)=>Response.json(String(input).includes('?')?[source]:source)),'mock',{'data-sources':'api'});
 const record=await service.get('data-sources',sourceId);
 await expect(simulateSourceQuery({...record,fields:{...record.fields,schema:'[{"name":"fake"}]',discovery_candidates:'[{"name":"fake","sample":{"verified":true}}]'}},service)).rejects.toMatchObject({code:'unsupported'});
 await expect(resourceImpact(record.id,service)).rejects.toMatchObject({code:'unsupported'});
});

it('reads exact real catalog versions without replacing preview facts or inventing test evidence',async()=>{
 const paths:string[]=[];
 const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input)=>{
  const path=String(input);paths.push(path);
  if(path.includes('/data-sources'))return Response.json(path.includes('?')?[source]:source);
  return Response.json(path.includes('?')?[candidate,{...candidate,version:1,state:'Published'}]:candidate);
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const before=await service.mock.list('capabilities');
 expect(await service.list('data-sources')).toMatchObject([{id:sourceId,revision:3,status:'enabled',source:'api',fields:{type:'REST API'}}]);
 const rows=await service.list('capabilities');
 expect(rows).toMatchObject([{id:capabilityId+'@2',revision:4,status:'Detected',source:'api',fields:{capability_id:capabilityId,version:2,scope:'enterprise',contract_validation:'待验证'}},{id:capabilityId+'@1',status:'Published'}]);
 expect((await service.get('capabilities',rows[0].id)).id).toBe(capabilityId+'@2');
 expect(paths).toContain('/api/v1/enterprise-capabilities/'+capabilityId+'/versions/2');
 expect(rows[0].fields.mapping_validated).not.toBe(true);
 expect(await service.mock.list('capabilities')).toEqual(before);
});
