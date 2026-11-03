import {expect,it} from 'vitest';
import {HttpRepository} from './http';
import {MockRepository} from './mock';
import {PlatformService} from './service';
import {IntegrationConfigurationService} from './integration-configuration';

const sourceId='a4400000-0000-4000-8000-000000000011';
const credentialId='a4400000-0000-4000-8000-000000000012';
const source={id:sourceId,name:'Explicit metadata source',kind:'postgresql',enabled:true,revision:1,updated_at:'2026-09-23T00:00:00Z'};
const database={name:source.name,kind:'postgresql',host:'db.example.invalid',port:'5432',database:'external_fixture',username:'metadata_reader',credential_ref:credentialId,approved_addresses:'192.0.2.10',schema_name:'catalog',table_name:'records',columns:'id,name',environment:'TEST'};

it.each(['postgresql','rest'])('edits %s under the same source and binding, retaining pinned mapping and request configuration',async kind=>{
 const binding={id:credentialId,revision:3,source_id:sourceId,environment:'TEST',kind,enabled:true,...(kind==='postgresql'?{operation:'select',row_limit:12,filters:[]}:{request_mapping:{fields:[]}}),response_mapping:{fields:[{source:['id'],target:'id',required:true,transform:'identity'}]}};
 const writes:{path:string;body:Record<string,unknown>}[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input);if(init?.body){const body=JSON.parse(String(init.body));writes.push({path,body});return Response.json(body);}
  return Response.json(path.endsWith('/bindings')?[binding]:{...source,kind});
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const record=await platform.get('data-sources',sourceId);
 const fields:Record<string,string>=kind==='postgresql'?{...database,host:'new.example.invalid'}:{name:source.name,kind,environment:'TEST',configure_binding:'true',origin:'https://new.example.invalid',path:'/changed',method:'GET',authentication:'none',approved_addresses:'192.0.2.11'};
 const intent=new IntegrationConfigurationService(platform).sourceIntent(fields,'',record,binding);
 await Promise.all([intent.confirm(),intent.confirm()]);
 expect(writes).toHaveLength(1);expect(writes[0].path).toBe('/api/v1/data-sources/'+sourceId+'/bindings');
 expect(writes[0].body).toMatchObject({...binding,revision:4,...(kind==='rest'?{path:'/changed',origin:'https://new.example.invalid'}:{host:'new.example.invalid'})});
 expect(intent.snapshot().source?.id).toBe(sourceId);expect(intent.snapshot().discovery).toBeUndefined();
 expect(binding.revision).toBe(3);
});

it.each(['stale','disabled','denied','lost'])('does not recreate sources or repeat writes after %s edit failure',async failure=>{
 const binding={id:credentialId,revision:1,source_id:sourceId,environment:'TEST',kind:'postgresql',operation:'select',enabled:true};let writes=0;
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  if(init?.body){writes++;if(failure==='lost')throw new TypeError('lost');return Response.json({detail:'forbidden'},{status:403});}
  return Response.json(String(input).endsWith('/bindings')?[binding,...(failure==='stale'?[{...binding,revision:2}]:failure==='disabled'?[{...binding,revision:2,enabled:false}]:[])]:source);
 }),'mock',{'data-sources':'api'});
 const record=await platform.get('data-sources',sourceId),intent=new IntegrationConfigurationService(platform).sourceIntent(database,'',record,binding);
 await expect(intent.confirm()).rejects.toThrow();await expect(intent.confirm()).rejects.toThrow();
 expect(writes).toBe(['denied','lost'].includes(failure)?1:0);expect(intent.snapshot().binding).toBeUndefined();
});

it('adds an initial connection to an existing API without creating another source',async()=>{
 const writes:string[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  if(init?.body){writes.push(String(input));return Response.json(JSON.parse(String(init.body)));}return Response.json({...source,kind:'rest'});
 }),'mock',{'data-sources':'api'});
 const record=await platform.get('data-sources',sourceId);
 await new IntegrationConfigurationService(platform).sourceIntent({name:source.name,kind:'rest',environment:'TEST',configure_binding:'true',origin:'https://api.example.invalid',path:'/lookup',method:'GET',authentication:'none',approved_addresses:'192.0.2.10'},'',record).confirm();
 expect(writes).toEqual(['/api/v1/data-sources/'+sourceId+'/bindings']);
});

it('reports Chinese configuration diagnostics without admitting production or unused bindings',()=>{
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{throw new Error('No request allowed');}),'mock',{'data-sources':'api',capabilities:'api'});
 const service=new IntegrationConfigurationService(platform),fields={name:'Untranslated source',kind:'rest',environment:'TEST',configure_binding:'true',origin:'not-a-url',path:'/lookup'};
 const document='{"openapi":"3.0.3","paths":{"/lookup":{"get":{}}}}';
 expect(()=>service.sourceIntent({...database,environment:'PROD'})).toThrow('当前配置只接受明确测试环境数据库');
 expect(()=>service.sourceIntent({...fields,configure_binding:'false'},document)).toThrow('仅导入文档时不得携带未使用的绑定配置');
 expect(()=>service.sourceIntent(fields,document)).toThrow('基础地址格式无效');
 expect(fields).toMatchObject({name:'Untranslated source',environment:'TEST',origin:'not-a-url',path:'/lookup'});
});

it('rejects leftover REST binding fields when import-only was selected',()=>{
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{throw new Error('No request allowed');}),'mock',{'data-sources':'api',capabilities:'api'});
 expect(()=>new IntegrationConfigurationService(platform).sourceIntent({name:'docs',kind:'rest',environment:'TEST',configure_binding:'false',origin:'https://ignored.example.invalid'},'{"openapi":"3.0.3","paths":{"/lookup":{"get":{}}}}')).toThrow();
});

it('rejects document operations that the server would omit from discovery',()=>{
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{throw new Error('No request allowed');}),'mock',{'data-sources':'api',capabilities:'api'});
 const service=new IntegrationConfigurationService(platform),fields={name:'docs',kind:'rest',environment:'TEST',configure_binding:'false'};
 expect(()=>service.sourceIntent(fields,JSON.stringify({openapi:'3.0.3',paths:{'/lookup':{get:{},head:{}}}}))).toThrow();
 expect(()=>service.sourceIntent(fields,JSON.stringify({openapi:'3.1.0',paths:{'/lookup':{get:{}}},webhooks:{recorded:{post:{}}}}))).toThrow();
});

it('keeps an unknown source write uncertain and does not recreate it when confirmed again',async()=>{
 let writes=0;
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{writes++;throw new TypeError('Network response lost');}),'mock',{'data-sources':'api'});
 const intent=new IntegrationConfigurationService(platform).sourceIntent(database);
 await expect(intent.confirm()).rejects.toThrow();await expect(intent.confirm()).rejects.toThrow();
 expect(writes).toBe(1);expect(intent.snapshot()).toEqual({});
});

it('rejects unsupported security/protocol fields before any command instead of silently ignoring them',()=>{
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>{throw new Error('No request allowed');}),'mock',{'data-sources':'api',capabilities:'api'});
 const service=new IntegrationConfigurationService(platform);
 expect(()=>service.sourceIntent({...database,password:'never-upload'})).toThrow();
 expect(()=>service.sourceIntent({...database,columns:''})).toThrow();
 expect(()=>service.sourceIntent({...database,approved_addresses:'db.example.invalid'})).toThrow();
 expect(()=>service.sourceIntent({...database,environment:'PROD'})).toThrow();
 expect(()=>service.eventIntent({name:'event',source:sourceId,service_identity_id:credentialId,signing_credential_ref:credentialId,environment:'TEST',correlation:'externalRequestId'})).toThrow();
});

it('imports a local API document as Detected only, without inventing a provider binding',async()=>{
 const writes:{path:string;body:Record<string,unknown>}[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input),body=JSON.parse(String(init?.body));writes.push({path,body});
  return Response.json(path.endsWith('/openapi')?{id:credentialId,source_id:sourceId,kind:'openapi',candidates:[{capability_id:credentialId,name:'lookup',kind:'Query',locator:'GET /lookup'}]}:{...source,kind:'rest'});
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const document='openapi: 3.0.3\npaths:\n  /lookup:\n    get:\n      operationId: lookup';
 const receipt=await new IntegrationConfigurationService(platform).sourceIntent({name:source.name,kind:'rest',environment:'TEST',configure_binding:'false'},document).confirm();
 expect(receipt.binding).toBeUndefined();
 expect(receipt.discovery?.candidates).toMatchObject([{name:'lookup',kind:'Query'}]);
 expect(writes.map(row=>row.path)).toEqual(['/api/v1/data-sources','/api/v1/data-sources/'+sourceId+'/discovery/openapi']);
 expect(writes[1].body).toEqual({document:{openapi:'3.0.3',paths:{'/lookup':{get:{operationId:'lookup'}}}}});
});

it('saves explicit database configuration once without inferring permits, columns or connection readiness',async()=>{
 const writes:{path:string;body:Record<string,unknown>}[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const body=JSON.parse(String(init?.body));writes.push({path:String(input),body});
  return Response.json(String(input).endsWith('/bindings')?body:source);
 }),'mock',{'data-sources':'api'});
 const intent=new IntegrationConfigurationService(platform).sourceIntent(database);
 const [first,second]=await Promise.all([intent.confirm(),intent.confirm()]);
 expect(second).toEqual(first);
 expect(first.source).toMatchObject({id:sourceId,source:'api'});
 expect(first.binding).toMatchObject({source_id:sourceId,kind:'postgresql',revision:1,username:'metadata_reader',columns:['id','name'],operation:'select',credential_ref:credentialId});
 expect(writes.map(row=>row.path)).toEqual(['/api/v1/data-sources','/api/v1/data-sources/'+sourceId+'/bindings']);
 expect(writes[0].body).toEqual({name:source.name,kind:'postgresql'});
 expect(writes[1].body).not.toHaveProperty('network_permits');
 expect(first).not.toHaveProperty('connection_verified');
});

it('retains a saved REST source/binding when discovery fails and never silently resubmits',async()=>{
 const writes:string[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input);writes.push(path);
  if(path.endsWith('/openapi'))return new Response(null,{status:403});
  return Response.json(path.endsWith('/bindings')?JSON.parse(String(init?.body)):{...source,kind:'rest'});
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const intent=new IntegrationConfigurationService(platform).sourceIntent({name:source.name,kind:'rest',environment:'TEST',configure_binding:'true',origin:'https://api.example.invalid',path:'/lookup',method:'GET',authentication:'bearer',credential_ref:credentialId,approved_addresses:'192.0.2.10'},'{"openapi":"3.0.3","paths":{"/lookup":{"get":{}}}}');
 await expect(intent.confirm()).rejects.toMatchObject({code:'permission'});
 expect(intent.snapshot()).toMatchObject({source:{id:sourceId},binding:{source_id:sourceId,revision:1,authentication:'bearer',credential_ref:credentialId}});
 await expect(intent.confirm()).rejects.toMatchObject({code:'permission'});
 expect(writes).toHaveLength(3);
 expect(intent.snapshot().discovery).toBeUndefined();
});

it('records explicit callback machine and signing references without turning protocol examples into runtime authority',async()=>{
 const writes:Record<string,unknown>[]=[];
 const platform=new PlatformService(new MockRepository(),new HttpRepository('/api',async(input,init)=>{
  const path=String(input),body=init?.body?JSON.parse(String(init.body)):undefined;if(body)writes.push(body);
  if(path.endsWith('/bindings'))return Response.json(body);
  if(path.endsWith('/enterprise-capabilities'))return Response.json({id:credentialId,version:1,revision:1,name:'external.recorded',kind:'Event',source_id:sourceId,state:'Detected',updated_at:source.updated_at,contract:null,contract_digest:null,test_evidence:null});
  return Response.json({...source,kind:'event'});
 }),'mock',{'data-sources':'api',capabilities:'api'});
 const receipt=await new IntegrationConfigurationService(platform).eventIntent({name:'external.recorded',source:sourceId,service_identity_id:credentialId,signing_credential_ref:credentialId,environment:'TEST'}).confirm();
 expect(receipt.capability).toMatchObject({status:'Detected',fields:{kind:'Event',contract:'null'}});
 expect(receipt.binding).toMatchObject({kind:'event',service_identity_id:credentialId,signing_credential_ref:credentialId});
 expect(writes).toHaveLength(2);
 expect(writes.some(row=>'actor_id' in row||'policy' in row||'signature' in row)).toBe(false);
});
