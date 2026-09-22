import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { resourceImpact, deprecateResource, deleteUnusedConnection, discoverCandidates, registerDataSource, validateEnterpriseMapping, saveEventConfiguration, mapEnterpriseOutput, saveEnterpriseMapping } from './resource-registry';
it('keeps runtime-referenced connections while deprecation only prevents new bindings',async()=>{
  const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
  const source=await service.create('data-sources',{name:'测试连接',description:'',status:'enabled',fields:{environment:'TEST',endpoint:'https://example.test',discovery_candidates:JSON.stringify([{name:'查询状态',kind:'Query',input:'id',output:'status'}])}});
  const candidates=await discoverCandidates(source,service);
  expect(candidates[0].fields.scope).toBe('enterprise');
  expect(candidates[0].status).toBe('Draft');
  expect(candidates[0].fields.business).toBeUndefined();
  const instance=await service.create('instances',{name:'历史实例',description:'',fields:{},links:[candidates[0].id]});
  expect((await resourceImpact(source.id,service)).map(row=>row.id)).toContain(instance.id);
  await expect(deleteUnusedConnection(source,service)).rejects.toThrow('引用');
  const deprecated=await deprecateResource(source,'已有引用迁移后下线',service);
  expect(deprecated.status).toBe('Deprecated');
  expect((await service.get('instances',instance.id)).id).toBe(instance.id);
  await expect(discoverCandidates(deprecated,service)).rejects.toThrow('弃用');
});
it('discovers only checked known candidates and refuses missing or altered required output types',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
 const source=await registerDataSource({name:'只读目录',type:'PostgreSQL',endpoint:'db.example.test:5432',credential_ref:'credential://preview/catalog',database:'preview',discovery_scope:'public.asset,public.location',environment:'TEST'},'',service);
 const selected=await discoverCandidates(source,service,['查询 asset']);expect(selected.map(row=>row.name)).toEqual(['查询 asset']);
 await expect(discoverCandidates(source,service,[])).rejects.toThrow('选择');
 await expect(discoverCandidates(source,service,['unknown'])).rejects.toThrow('候选');
 const contract=await service.create('capabilities',{name:'typed contract',description:'',status:'Draft',fields:{scope:'enterprise',mapping:JSON.stringify([{source:'status',target:'status',required:true,type:'string',transform:'保持原值'}])}});
 expect(()=>mapEnterpriseOutput({status:42},[{source:'status',target:'status',required:true,type:'string',transform:'保持原值'}])).toThrow('类型');
 await expect(saveEnterpriseMapping(contract,[{source:'status',target:'status',required:false,type:'string',transform:'保持原值'}],{status:'ready'},service)).rejects.toThrow('必要输出');
 expect(()=>mapEnterpriseOutput({status:'unknown'},[{source:'status',target:'status',required:true,type:'string',enum:['ready'],transform:'保持原值'}])).toThrow('枚举');
});
it('rejects an event binding to an unknown or deprecated source',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
 const input={name:'外部结果',source:'missing',signature_ref:'credential://preview/signature',event_id:'eventId',correlation:'instanceId'};
 await expect(saveEventConfiguration(input,service)).rejects.toThrow();
 const source=await service.create('data-sources',{name:'历史来源',description:'',status:'Deprecated',fields:{environment:'TEST'}});
 await expect(saveEventConfiguration({...input,source:source.id},service)).rejects.toThrow('弃用');
 expect(await service.list('events')).toEqual([]);
});
it('records a configured Event as an Enterprise candidate with no Business binding',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
 const source=await service.create('data-sources',{name:'受控来源',description:'',status:'enabled',fields:{environment:'TEST'}});
 const event=await saveEventConfiguration({name:'外部完成事件',source:source.id,signature_ref:'credential://preview/event',event_id:'eventId',correlation:'instanceId'},service);
 const candidate=(await service.list('capabilities')).find(row=>row.fields.event_config===event.id);
 expect(candidate?.fields.kind).toBe('Event');expect(candidate?.fields.scope).toBe('enterprise');expect(candidate?.status).toBe('Draft');expect(candidate?.fields.business).toBeUndefined();
 expect(await service.list('instances')).toEqual([]);
});
it('takes a new preview database through bounded discovery and a testable Enterprise mapping without binding a Business',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
 const source=await registerDataSource({name:'只读目录',type:'PostgreSQL',endpoint:'db.example.test:5432',credential_ref:'credential://preview/catalog',database:'preview',discovery_scope:'public.asset',environment:'TEST'},'',service);
 expect(JSON.parse(String(source.fields.schema))).toMatchObject([{name:'asset',fields:[{name:'id',required:true},{name:'status',required:true},{name:'updated_at',required:false}]}]);
 const [candidate]=await discoverCandidates(source,service);
 expect(candidate.fields.scope).toBe('enterprise');
 expect(candidate.fields.business).toBeUndefined();
 const validation=await validateEnterpriseMapping(candidate,service);
 expect(validation.output).toMatchObject({id:'preview-record-001'});
 expect((await service.get('capabilities',candidate.id)).status).toBe('Draft');
});
it('imports OpenAPI response fields as reviewable mappings without making a production call',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
 const source=await registerDataSource({name:'测试 API',type:'REST API',endpoint:'https://api.example.test',credential_ref:'credential://preview/api',environment:'TEST'},JSON.stringify({openapi:'3.0.0',paths:{'/status':{get:{summary:'查询状态',responses:{'200':{content:{'application/json':{schema:{type:'object',required:['id'],properties:{id:{type:'string',example:'example-1'},status:{type:'string',example:'ready'}}}}}}}}}}}),service);
 const [candidate]=await discoverCandidates(source,service);
 expect(candidate.status).toBe('Draft');expect(candidate.fields.kind).toBe('Query');
 expect((await validateEnterpriseMapping(candidate,service)).output).toEqual({id:'example-1',status:'ready'});
 expect(await service.list('instances')).toEqual([]);
});
