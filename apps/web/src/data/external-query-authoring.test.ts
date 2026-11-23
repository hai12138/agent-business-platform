import {describe,expect,it} from 'vitest';
import type {BusinessBlueprint} from './business-modeling-contract';
import type {RecordModel} from './contracts';
import {actionDeclarations,CALLER_UNITS,CALLER_USER,externalActionBinding,externalQueryBinding,FIELD_PREFIX,interviewRequirementId,outputProperties,queryDeclarations,writeContractUsable} from './external-query-authoring';

const id=(n:number)=>'a8870000-0000-4000-8000-'+String(n).padStart(12,'0');
const schema=(properties:Record<string,unknown>)=>({type:'object',properties});
const contract={schema_version:'1',kind:'Query',semantics:'读取',side_effect:'none',risk:'low',classification:'Internal',authorization_action:'query',environment:'TEST',intent:'sync',timeout_seconds:5,
 input_schema:schema({key:{type:'string'},user:{type:'string'},units:{type:'array'}}),
 output_schema:schema({count:{type:'integer'},rows:{type:'array',items:schema({id:{type:'integer'},label:{type:'string'}})}})};
const capability={id:id(7)+'@2',name:'读取记录',source:'api',module:'capabilities',status:'Published',fields:{version:'2',capability_id:id(7),contract:JSON.stringify(contract)}} as unknown as RecordModel;
const field=(n:number,kind='PlatformOwned')=>({id:id(n),name:'f'+n,field_type:'text',source:{kind}});
const blueprint={fields:[field(1),field(2),field(3),field(4,'ExternalReference')],capabilities:[{id:id(9),kind:'Query',input_fields:[id(1)],output_fields:[id(2),id(3),id(4)],capability_requirement_ids:[]},{id:id(10),kind:'Action',input_fields:[],output_fields:[],capability_requirement_ids:[]}],runtime_definition:{human_tasks:[],status_mappings:[],capability_queries:[]}} as unknown as BusinessBlueprint;
const form={declarationId:id(9),serviceId:id(8),inputs:{key:FIELD_PREFIX+id(1),user:CALLER_USER,units:CALLER_UNITS},mode:'rows' as const,rowsPath:'rows',outputs:{id:id(2),label:id(3)},maxRows:20};

describe('external query authoring',()=>{
 it('derives a rows binding with field and caller sources and bounded output',()=>{
  const binding=externalQueryBinding(blueprint,form,capability);
  expect(binding.input_mapping?.fields.map(f=>[f.source.join('.'),f.target])).toEqual([['fields.'+id(1),'key'],['caller.user_id','user'],['caller.organization_unit_ids','units']]);
  expect(binding.rows).toMatchObject({source:['rows'],max_rows:20});
  expect(binding.rows?.item_mapping.fields.map(f=>[f.source[0],f.target])).toEqual([['id',id(2)],['label',id(3)]]);
  expect(binding.result_mapping).toBeUndefined();
  expect(binding.capability).toEqual({capability_id:id(7),version:2});
 });
 it('derives a single-record binding and lists array paths for rows',()=>{
  const binding=externalQueryBinding(blueprint,{...form,mode:'record',rowsPath:'',outputs:{count:id(2)}},capability);
  expect(binding.result_mapping?.fields).toHaveLength(1);expect(binding.rows).toBeUndefined();
  expect(outputProperties(JSON.parse(String(capability.fields.contract)),'rows','rows')).toEqual(['id','label']);
 });
 it('rejects undeclared inputs, non-owned outputs, bad row limits and non-read-only capabilities',()=>{
  expect(()=>externalQueryBinding(blueprint,{...form,inputs:{key:FIELD_PREFIX+id(2)}},capability)).toThrow('输入只可来自');
  expect(()=>externalQueryBinding(blueprint,{...form,outputs:{id:id(4)}},capability)).toThrow('平台自有输出字段');
  expect(()=>externalQueryBinding(blueprint,{...form,maxRows:21},capability)).toThrow('最多 20 行');
  expect(()=>externalQueryBinding(blueprint,{...form,outputs:{}},capability)).toThrow('至少映射');
  const action={...capability,fields:{...capability.fields,contract:JSON.stringify({...contract,side_effect:'external_write'})}} as RecordModel;
  expect(()=>externalQueryBinding(blueprint,form,action)).toThrow('只读');
  expect(()=>externalQueryBinding(blueprint,{...form,declarationId:id(10)},capability)).toThrow('尚未绑定');
 });
 it('offers only unbound Query declarations',()=>{
  expect(queryDeclarations(blueprint).map(c=>c.id)).toEqual([id(9)]);
  const bound={...blueprint,runtime_definition:{...blueprint.runtime_definition,capability_queries:[{declaration_id:id(9)}]}} as unknown as BusinessBlueprint;
  expect(queryDeclarations(bound)).toEqual([]);
 });
 it('derives the same requirement id as the server uuid5 rule',async()=>{
  expect(await interviewRequirementId('外部查询：X v1（d）')).toBe('48f82ade-8db5-5dd9-8f37-e4e9c1008410');
  expect(await interviewRequirementId('外部查询：X v1（d）')).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
 });
});

describe('external write authoring',()=>{
 const write={...contract,kind:'Action',side_effect:'external_write',authorization_action:'action',idempotency:'provider_key',verification:{field_path:['status'],expected:'created',query:{capability_id:id(70),version:1}}};
 const action={...capability,id:id(7)+'@3',fields:{version:'3',capability_id:id(7),contract:JSON.stringify(write)}} as unknown as RecordModel;
 const actionBlueprint={...blueprint,capabilities:[{id:id(9),kind:'Query',input_fields:[id(1)],output_fields:[],capability_requirement_ids:[]},{id:id(11),kind:'Action',input_fields:[id(1)],output_fields:[],capability_requirement_ids:[]}]} as unknown as BusinessBlueprint;
 const input={declarationId:id(11),serviceId:id(8),inputs:{key:FIELD_PREFIX+id(1),user:CALLER_USER,units:CALLER_UNITS},mode:'record' as const,rowsPath:'',outputs:{},maxRows:20};
 it('derives a binding with field and caller sources and no result mapping',()=>{
  const binding=externalActionBinding(actionBlueprint,input,action);
  expect(binding.input_mapping?.fields.map(f=>[f.source.join('.'),f.target])).toEqual([['fields.'+id(1),'key'],['caller.user_id','user'],['caller.organization_unit_ids','units']]);
  expect(binding).not.toHaveProperty('result_mapping');
  expect(binding.capability).toEqual({capability_id:id(7),version:3});
 });
 it('offers only unbound Action declarations and keeps queries out of the list',()=>{
  expect(actionDeclarations(actionBlueprint).map(c=>c.id)).toEqual([id(11)]);
  const bound={...actionBlueprint,runtime_definition:{capability_actions:[{declaration_id:id(11)}]}} as unknown as BusinessBlueprint;
  expect(actionDeclarations(bound)).toEqual([]);
  const queryBound={...actionBlueprint,runtime_definition:{capability_queries:[{declaration_id:id(11)}]}} as unknown as BusinessBlueprint;
  expect(actionDeclarations(queryBound)).toEqual([]);
 });
 it('rejects non-write or unverifiable capabilities, undeclared inputs and query declarations',()=>{
  expect(writeContractUsable(write as never)).toBe(true);
  expect(writeContractUsable({...write,idempotency:'none'} as never)).toBe(false);
  expect(writeContractUsable({...write,verification:{field_path:['status'],expected:'x'}} as never)).toBe(false);
  expect(()=>externalActionBinding(actionBlueprint,input,capability)).toThrow('带核实查询');
  expect(()=>externalActionBinding(actionBlueprint,{...input,inputs:{key:FIELD_PREFIX+id(2)}},action)).toThrow('输入只可来自');
  expect(()=>externalActionBinding(actionBlueprint,{...input,declarationId:id(9)},action)).toThrow('尚未配置外部写入');
 });
});
