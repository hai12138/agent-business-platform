import { expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessPolicy } from './access';
import type { RecordModel } from './contracts';
import { HttpRepository,type RoleAssignmentDto } from './http';
import { ProductTestGrantOperation,productTestPolicies } from './local-product-grants';
const admin='a7000000-0000-4000-8000-000000000001',tester='a7000000-0000-4000-8000-000000000002',roleId='a7000000-0000-4000-8000-000000000003',assignmentId='a7000000-0000-4000-8000-000000000004';
function fixture(){
  const token=new MemoryAccessToken();token.accept('synthetic-operator',3600);
  const service=new AccessService('/api',vi.fn(),token),http=new HttpRepository('/api',vi.fn(),token);
  let version=3;const state={policies:[] as AccessPolicy[],members:[] as RoleAssignmentDto[],roles:[] as RecordModel[]};
  vi.spyOn(service,'session').mockImplementation(async()=>({subject_id:admin,subject_type:'human',policy_version:version}));
  vi.spyOn(http,'list').mockImplementation(async()=>state.roles);
  vi.spyOn(http,'create').mockImplementation(async(module,input)=>{const role:RecordModel={id:roleId,module,name:input.name,description:input.description,fields:input.fields,status:'enabled',revision:0,updatedAt:'synthetic',links:[],source:'api'};state.roles.push(role);return role;});
  vi.spyOn(http,'get').mockImplementation(async()=>state.roles[0]);
  vi.spyOn(service,'rolePolicies').mockImplementation(async()=>({policy_version:version,policies:structuredClone(state.policies)}));
  vi.spyOn(service,'replaceRolePolicies').mockImplementation(async(_kind,_id,expected,policies)=>{expect(expected).toBe(version);version++;state.policies=policies.map((p,i)=>({...p,id:'a7000000-0000-4000-9000-'+String(i+1).padStart(12,'0'),role_id:roleId,domain:'platform'}));return {policy_version:version,policies:structuredClone(state.policies)};});
  vi.spyOn(http,'roleAssignments').mockImplementation(async()=>structuredClone(state.members));
  vi.spyOn(http,'assignRole').mockImplementation(async(_module,_id,userId)=>{version++;const value:RoleAssignmentDto={id:assignmentId,role_id:roleId,role_kind:'platform',platform_user_id:userId,status:'active',created_at:'synthetic',updated_at:'synthetic',revoked_at:null};state.members.push(value);return value;});
  vi.spyOn(service,'decide').mockImplementation(async input=>({subject_id:admin,subject_type:'human',policy_version:version,...input,resource_id:null,decision:input.resource_type==='model_credential'||['publish','test_connection'].includes(input.action)?'deny':'allow',decision_code:'synthetic-current-policy',reason:'synthetic',trace_id:roleId,timestamp:'synthetic'}));
  vi.spyOn(http,'revokeRole').mockImplementation(async()=>{state.members[0].status='disabled';return state.members[0];});
  vi.spyOn(http,'roleLifecycle').mockImplementation(async()=>{state.roles[0].status='disabled';return state.roles[0];});
  return {token,service,http,state,operation:new ProductTestGrantOperation(service,http)};
}
it('contains exactly the approved 25 actions with six SELF scopes and no execution or publication',()=>{
  const policies=productTestPolicies();expect(policies).toHaveLength(25);
  expect(policies.map(p=>p.resource_type+'/'+p.action).sort()).toEqual([
    ...['create','read','update','propose','confirm','bind','freeze'].map(a=>'business_definition/'+a),
    ...['read','create','update','freeze'].map(a=>'agent_definition/'+a),
    ...['read','create','update','disable'].map(a=>'model_registry/'+a),
    ...['read','create','update'].map(a=>'model_policy/'+a),
    ...['read','create','update','ingest'].map(a=>'knowledge_asset/'+a),
    ...['read','create'].map(a=>'file/'+a),'plugin_manifest/read',
  ].sort());
  for(const p of policies){expect(p.effect).toBe('allow');expect(p.environment).toBe('TEST');expect(p.resource_ids).toEqual([]);expect(p.business_id).toBeNull();expect(p.business_version_id).toBeNull();expect(p.scope).toBe(p.resource_type==='business_definition'&&p.action!=='create'?'self_owned':'all');}
});
it('inspection reads the verified Human and roles without writing',async()=>{
  const f=fixture();expect((await f.operation.inspect(admin)).policies).toHaveLength(25);expect(f.http.create).not.toHaveBeenCalled();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it.each(['wrong-target','service','expired','denied'])('rejects %s before creating any product role',async kind=>{
  const f=fixture();
  if(kind==='service')vi.mocked(f.service.session).mockResolvedValue({subject_id:admin,subject_type:'service',policy_version:3});
  if(kind==='expired')f.token.clear();
  if(kind==='denied')vi.mocked(f.http.list).mockRejectedValue(new Error('403'));
  await expect(f.operation.apply(kind==='wrong-target'?tester:admin)).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it('adds a distinct exact role only to the verified admin, rereads policy/membership and advisory results',async()=>{
  const f=fixture(),result=await f.operation.apply(admin);
  expect(result.subjectId).toBe(admin);expect(result.policyCount).toBe(25);expect(result.policyVersion).toBe(5);expect(result.policies).toHaveLength(25);
  expect(f.http.assignRole).toHaveBeenCalledExactlyOnceWith('platform-roles',roleId,admin);
  expect(f.http.create).toHaveBeenCalledExactlyOnceWith('platform-roles',{name:'Local product TEST access',description:'Approved P1-P5: 25 Platform ALLOW TEST policies; no bootstrap or tester changes.',fields:{code:'local-product-test-20261009'},links:[]});
  expect(f.service.replaceRolePolicies).toHaveBeenCalledExactlyOnceWith('platform',roleId,3,productTestPolicies());
  expect(f.service.rolePolicies).toHaveBeenCalledTimes(4);expect(f.http.roleAssignments).toHaveBeenCalledTimes(3);
  expect(result.advisories).toHaveLength(11);expect(result.advisories.filter(d=>d.decision==='deny')).toHaveLength(3);
  expect(f.state.members.some(m=>m.platform_user_id===tester)).toBe(false);
});
it('preserves explicit deny results instead of converting the 25 saved policies to effective access claims',async()=>{
  const f=fixture();vi.mocked(f.service.decide).mockImplementation(async input=>({...await originalDecision(input),decision:'deny'}));
  async function originalDecision(input:Parameters<AccessService['decide']>[0]){return {subject_id:admin,subject_type:'human' as const,policy_version:5,...input,resource_id:null,decision:'deny' as const,decision_code:'explicit_deny',reason:'Denied',trace_id:roleId,timestamp:'synthetic'};}
  const result=await f.operation.apply(admin);expect(result.advisories.every(d=>d.decision==='deny')).toBe(true);
});
it('never adopts a same-code role or retries a partially completed operation',async()=>{
  const f=fixture();vi.mocked(f.service.replaceRolePolicies).mockRejectedValue(new Error('unknown write'));
  await expect(f.operation.apply(admin)).rejects.toThrow();expect(f.state.roles).toHaveLength(1);expect(f.http.assignRole).not.toHaveBeenCalled();
  await expect(f.operation.apply(admin)).rejects.toThrow();expect(f.http.create).toHaveBeenCalledOnce();
});
it.each(['create','policy','assignment'])('does not continue under a replacement session after %s',async boundary=>{
  const f=fixture();const method=boundary==='create'?f.http.create:boundary==='policy'?f.service.replaceRolePolicies:f.http.assignRole;
  const original=vi.mocked(method).getMockImplementation()!;
  // Return valid data from the old request after the session has been replaced.
  vi.mocked(method).mockImplementation((async(...args:unknown[])=>{const result=await (original as (...args:unknown[])=>Promise<unknown>)(...args);f.token.clear();f.token.accept('new-synthetic-session',60);return result;}) as never);
  await expect(f.operation.apply(admin)).rejects.toThrow();
  if(boundary==='create')expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();
  if(boundary!=='assignment')expect(f.http.assignRole).not.toHaveBeenCalled();
  expect(f.token.read()).toBe('new-synthetic-session');
});
it.each(['broader-policy','foreign-member','concurrent-policy'])('rejects %s instead of claiming exact success',async fault=>{
  const f=fixture();const assign=vi.mocked(f.http.assignRole).getMockImplementation()!;
  vi.mocked(f.http.assignRole).mockImplementation(async(...args)=>{const result=await assign(...args);if(fault==='broader-policy')f.state.policies[0].environment='PROD';if(fault==='foreign-member')f.state.members[0].platform_user_id=tester;return result;});
  if(fault==='concurrent-policy')vi.mocked(f.service.decide).mockImplementation(async input=>({subject_id:admin,subject_type:'human',policy_version:999,...input,resource_id:null,decision:'allow',decision_code:'changed',reason:'changed',trace_id:roleId,timestamp:'synthetic'}));
  await expect(f.operation.apply(admin)).rejects.toThrow();expect(f.http.revokeRole).not.toHaveBeenCalled();
});
it('rollback revokes only the exact recorded membership and disables the role while retaining history',async()=>{
  const f=fixture();await f.operation.apply(admin);expect(await f.operation.rollback(admin,roleId,assignmentId)).toMatchObject({status:'disabled',historyRetained:true});
  expect(f.http.revokeRole).toHaveBeenCalledExactlyOnceWith('platform-roles',roleId,assignmentId);expect(f.state.members[0].status).toBe('disabled');expect(f.state.policies).toHaveLength(25);
});
it('rollback refuses unrelated membership or edited policy instead of overwriting concurrent work',async()=>{
  const f=fixture();await f.operation.apply(admin);f.state.policies[0].scope='explicit_resources';await expect(f.operation.rollback(admin,roleId,assignmentId)).rejects.toThrow();expect(f.http.revokeRole).not.toHaveBeenCalled();expect(f.http.roleLifecycle).not.toHaveBeenCalled();
});

it('localizes the finite diagnostic without changing its code or writing grants',async()=>{
  const f=fixture();await expect(f.operation.inspect(tester)).rejects.toMatchObject({code:'permission',message:'本次测试环境授权条件不匹配；请保留现状并复核。'});expect(f.http.create).not.toHaveBeenCalled();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
