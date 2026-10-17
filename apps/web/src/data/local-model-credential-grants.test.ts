import {expect,it,vi} from 'vitest';
import {AccessService,MemoryAccessToken,type AccessPolicy} from './access';
import {DataError,type RecordModel} from './contracts';
import {HttpRepository,type RoleAssignmentDto} from './http';
import {ModelCredentialGrantOperation,modelCredentialPolicies,modelCredentialRoleCode,modelGrantInspectionMessage} from './local-model-credential-grants';
const admin='a7000000-0000-4000-8000-000000000001',tester='a7000000-0000-4000-8000-000000000002',roleId='a7000000-0000-4000-8000-000000000003',assignmentId='a7000000-0000-4000-8000-000000000004',registryId='a7000000-0000-4000-8000-000000000005';
function fixture(){
  const token=new MemoryAccessToken();token.accept('synthetic-operator',3600);
  const service=new AccessService('/api',vi.fn(),token),http=new HttpRepository('/api',vi.fn(),token);
  let version=3;const state={policies:[] as AccessPolicy[],members:[] as RoleAssignmentDto[],roles:[] as RecordModel[],model:{id:registryId,revision:1,selected_revision:1,configuration:{name:'Synthetic model',provider:'synthetic',model_id:'synthetic-chat',endpoint:'https://provider.example/chat',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null},disabled:false,verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:admin,trace_id:roleId,reason:'Synthetic',created_at:'synthetic',updated_at:'synthetic'}};
  vi.spyOn(service,'session').mockImplementation(async()=>({subject_id:admin,subject_type:'human',policy_version:version}));
  vi.spyOn(http,'request').mockImplementation(async path=>{expect(path).toBe('/model-registry/'+registryId);return structuredClone(state.model);});
  vi.spyOn(http,'list').mockImplementation(async()=>state.roles);
  vi.spyOn(http,'create').mockImplementation(async(module,input)=>{const role:RecordModel={id:roleId,module,name:input.name,description:input.description,fields:input.fields,status:'enabled',revision:0,updatedAt:'synthetic',links:[],source:'api'};state.roles.push(role);return role;});
  vi.spyOn(http,'get').mockImplementation(async()=>state.roles.find(row=>row.id===roleId)!);
  vi.spyOn(service,'rolePolicies').mockImplementation(async()=>({policy_version:version,policies:structuredClone(state.policies)}));
  vi.spyOn(service,'replaceRolePolicies').mockImplementation(async(_kind,_id,expected,policies)=>{expect(expected).toBe(version);version++;state.policies=policies.map((p,i)=>({...p,id:'a7000000-0000-4000-9000-'+String(i+1).padStart(12,'0'),role_id:roleId,domain:'platform'}));return {policy_version:version,policies:structuredClone(state.policies)};});
  vi.spyOn(http,'roleAssignments').mockImplementation(async()=>structuredClone(state.members));
  vi.spyOn(http,'assignRole').mockImplementation(async(_module,_id,userId)=>{version++;const value:RoleAssignmentDto={id:assignmentId,role_id:roleId,role_kind:'platform',platform_user_id:userId,status:'active',created_at:'synthetic',updated_at:'synthetic',revoked_at:null};state.members.push(value);return value;});
  vi.spyOn(service,'decide').mockImplementation(async input=>({subject_id:admin,subject_type:'human',policy_version:version,...input,resource_id:registryId,decision:['read','provision'].includes(input.action)?'allow':'deny',decision_code:'synthetic-current-policy',reason:'synthetic',trace_id:roleId,timestamp:'synthetic'}));
  return {token,service,http,state,operation:new ModelCredentialGrantOperation(service,http,admin,registryId)};
}
it('binds exactly five TEST explicit single-resource actions, without parent metadata or global grants',()=>{
  const policies=modelCredentialPolicies(registryId);expect(policies.map(p=>p.resource_type+'/'+p.action)).toEqual(['model_credential/read','model_credential/provision','model_credential/use','model_credential/revoke','model_registry/test_connection']);
  for(const p of policies)expect(p).toMatchObject({effect:'allow',scope:'explicit_resources',environment:'TEST',resource_ids:[registryId],business_id:null,business_version_id:null});
  expect(()=>modelCredentialPolicies('external-id')).toThrow();
});
it('requires an explicit reviewed model and Human before any write',async()=>{
  const f=fixture();await expect(f.operation.apply()).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();
  const review=await f.operation.inspect();expect(review.model.id).toBe(registryId);expect(review.model.revision).toBe(1);expect(f.http.create).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it.each(['wrong-human','service','expired','denied','foreign-model','prod','disabled','historic'])('rejects %s before creating a role',async fault=>{
  const f=fixture();
  if(fault==='wrong-human')vi.mocked(f.service.session).mockResolvedValue({subject_id:tester,subject_type:'human',policy_version:3});
  if(fault==='service')vi.mocked(f.service.session).mockResolvedValue({subject_id:admin,subject_type:'service',policy_version:3});
  if(fault==='expired')f.token.clear();if(fault==='denied')vi.mocked(f.http.list).mockRejectedValue(Error('403'));
  if(fault==='foreign-model')f.state.model.id=tester;if(fault==='prod')f.state.model.configuration.environment='PROD';if(fault==='disabled')f.state.model.disabled=true;if(fault==='historic')f.state.model.revision=2;
  await expect(f.operation.inspect()).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();
});
it.each(['identity','environment'])('localizes %s denial without changing its issue or making writes',async fault=>{
  const f=fixture();
  if(fault==='identity')vi.mocked(f.service.session).mockResolvedValue({subject_id:tester,subject_type:'human',policy_version:3});else f.state.model.configuration.environment='PROD';
  await expect(f.operation.inspect()).rejects.toMatchObject(fault==='identity'?{stage:'identity',issue:'wrong_actor',message:'当前登录身份与批准的唯一人员不一致。请使用批准账号重新打开此链接。'}:{stage:'model',issue:'wrong_environment',message:'已批准模型不在测试环境，已停止核对，未扩大授权范围。'});
  expect(f.http.create).not.toHaveBeenCalled();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it('identifies a readable disabled revision separately from role or identity failure, with zero writes',async()=>{
  const f=fixture();f.state.model.disabled=true;f.state.model.revision=2;f.state.model.selected_revision=2;
  let failure:unknown;try{await f.operation.inspect();}catch(error){failure=error;}
  expect(failure).toMatchObject({stage:'model',issue:'disabled_model'});
  expect(modelGrantInspectionMessage(failure)).toContain('已停用（当前修订 2）');
  expect(f.http.list).toHaveBeenCalledOnce();expect(f.http.create).not.toHaveBeenCalled();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
  await expect(f.operation.apply()).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();
});
it.each(['identity','roles','model'] as const)('labels %s read failure without surfacing arbitrary backend detail',async stage=>{
  const f=fixture();const method=stage==='identity'?f.service.session:stage==='roles'?f.http.list:f.http.request;
  vi.mocked(method).mockRejectedValue(new DataError('permission','private server detail'));
  let failure:unknown;try{await f.operation.inspect();}catch(error){failure=error;}
  expect(failure).toMatchObject({stage,issue:'permission'});expect(modelGrantInspectionMessage(failure)).toContain('读取被拒绝');expect(modelGrantInspectionMessage(failure)).not.toContain('private server detail');expect(f.http.create).not.toHaveBeenCalled();
});
it('separates duplicate role from model failure and discards a previously reviewed model after failed reread',async()=>{
  const f=fixture();await f.operation.inspect();f.state.roles.push({id:roleId,module:'platform-roles',name:'Existing',status:'enabled',description:'Preserve',revision:0,updatedAt:'synthetic',source:'api',links:[],fields:{code:modelCredentialRoleCode}} as RecordModel);
  await expect(f.operation.inspect()).rejects.toMatchObject({stage:'roles',issue:'existing_role'});
  await expect(f.operation.apply()).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();
});
it('preserves the shared role, creates one distinct role, assigns only admin and displays actual missing-child decisions',async()=>{
  const f=fixture();const shared={id:tester,module:'platform-roles',name:'Shared',status:'enabled',description:'Preserve',revision:0,updatedAt:'synthetic',source:'api',links:[],fields:{code:'local-product-test-20261009'}} as RecordModel;f.state.roles.push(shared);
  await f.operation.inspect();const result=await f.operation.apply();expect(result.policyCount).toBe(5);expect(result.policyVersion).toBe(5);expect(f.state.roles[0]).toBe(shared);
  expect(f.http.assignRole).toHaveBeenCalledExactlyOnceWith('platform-roles',roleId,admin);expect(f.service.replaceRolePolicies).toHaveBeenCalledExactlyOnceWith('platform',roleId,3,modelCredentialPolicies(registryId));
  expect(f.http.create).toHaveBeenCalledExactlyOnceWith('platform-roles',{name:'Local model credential TEST access',description:'Approved five TEST model credential permissions for one reviewed Registry and one Human; no Provider admission.',fields:{code:'local-model-credential-test-20261009'},links:[]});
  expect(result.advisories.map(row=>row.decision)).toEqual(['allow','allow','deny','deny','deny']);
  for(const [request] of vi.mocked(f.service.decide).mock.calls)expect(request.resource_id).toBe(registryId);
  expect(vi.mocked(f.http.request).mock.calls.every(call=>call[0]==='/model-registry/'+registryId&&call[1]===undefined)).toBe(true);
});
it('retains explicit deny results without granting extra policies to make advisory green',async()=>{
  const f=fixture();const decide=vi.mocked(f.service.decide).getMockImplementation()!;vi.mocked(f.service.decide).mockImplementation(async input=>({...await decide(input),decision:'deny'}));
  await f.operation.inspect();expect((await f.operation.apply()).advisories.every(row=>row.decision==='deny')).toBe(true);expect(f.state.policies).toHaveLength(5);
});
it.each(['same-code','revision-change','empty-policies','extra-member'])('stops %s without assignment or overwriting another operation',async fault=>{
  const f=fixture();await f.operation.inspect();
  if(fault==='same-code')f.state.roles.push({id:roleId,module:'platform-roles',name:'Existing',status:'enabled',description:'Preserve',revision:0,updatedAt:'synthetic',source:'api',links:[],fields:{code:modelCredentialRoleCode}} as RecordModel);
  if(fault==='revision-change'){f.state.model.revision=2;f.state.model.selected_revision=2;}
  if(fault==='empty-policies')f.state.policies.push({...modelCredentialPolicies(registryId)[0],id:tester,role_id:roleId,domain:'platform'});
  if(fault==='extra-member')f.state.members.push({platform_user_id:tester} as RoleAssignmentDto);
  await expect(f.operation.apply()).rejects.toThrow();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it('does not repeat an unknown write, even on the same operation object',async()=>{
  const f=fixture();await f.operation.inspect();vi.mocked(f.service.replaceRolePolicies).mockRejectedValue(Error('unknown'));
  await expect(f.operation.apply()).rejects.toThrow();await expect(f.operation.apply()).rejects.toThrow();expect(f.http.create).toHaveBeenCalledOnce();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it.each(['create','policy','assignment'])('rejects a replacement session after %s',async boundary=>{
  const f=fixture();await f.operation.inspect();const method=boundary==='create'?f.http.create:boundary==='policy'?f.service.replaceRolePolicies:f.http.assignRole;
  const original=vi.mocked(method).getMockImplementation()!;
  vi.mocked(method).mockImplementation((async(...args:unknown[])=>{const result=await (original as (...args:unknown[])=>Promise<unknown>)(...args);f.token.clear();f.token.accept('new-synthetic',60);return result;}) as never);
  await expect(f.operation.apply()).rejects.toThrow();if(boundary==='create')expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();if(boundary!=='assignment')expect(f.http.assignRole).not.toHaveBeenCalled();expect(f.token.read()).toBe('new-synthetic');
});
it.each(['all','self_owned','prod','second-id','foreign-member','version','disabled-role'])('rejects %s drift without claiming completion',async fault=>{
  const f=fixture();await f.operation.inspect();const assign=vi.mocked(f.http.assignRole).getMockImplementation()!;
  vi.mocked(f.http.assignRole).mockImplementation(async(...args)=>{const result=await assign(...args);if(fault==='all'||fault==='self_owned')f.state.policies[0].scope=fault;if(fault==='prod')f.state.policies[0].environment='PROD';if(fault==='second-id')f.state.policies[0].resource_ids.push(tester);if(fault==='foreign-member')f.state.members[0].platform_user_id=tester;if(fault==='disabled-role')f.state.roles[0].status='disabled';return result;});
  if(fault==='version'){const decide=vi.mocked(f.service.decide).getMockImplementation()!;vi.mocked(f.service.decide).mockImplementation(async input=>({...await decide(input),policy_version:99}));}
  await expect(f.operation.apply()).rejects.toThrow();
});
it('cancels further writes when the review unmounts while a create response is in flight',async()=>{
  const f=fixture();await f.operation.inspect();const create=vi.mocked(f.http.create).getMockImplementation()!;vi.mocked(f.http.create).mockImplementation(async(...args)=>{const role=await create(...args);f.operation.cancel();return role;});
  await expect(f.operation.apply()).rejects.toThrow();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();
});
