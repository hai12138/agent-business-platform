import {expect,it,vi} from 'vitest';
import {AccessService,MemoryAccessToken,type AccessPolicy} from './access';
import type {RecordModel} from './contracts';
import {HttpRepository,type RoleAssignmentDto} from './http';
import {TestAdminGrantOperation,testAdminGroups,testAdminPolicies,testAdminRoleCode} from './local-test-admin-grants';
const admin='a8000000-0000-4000-8000-000000000001',tester='a8000000-0000-4000-8000-000000000002',roleId='a8000000-0000-4000-8000-000000000003',assignmentId='a8000000-0000-4000-8000-000000000004';
function fixture(){
  const token=new MemoryAccessToken();token.accept('synthetic-operator',3600);
  const service=new AccessService('/api',vi.fn(),token),http=new HttpRepository('/api',vi.fn(),token);
  let version=3;const state={policies:[] as AccessPolicy[],members:[] as RoleAssignmentDto[],roles:[] as RecordModel[]};
  vi.spyOn(service,'session').mockImplementation(async()=>({subject_id:admin,subject_type:'human',policy_version:version}));
  vi.spyOn(service,'catalog').mockResolvedValue(testAdminPolicies().map(p=>({resource_type:p.resource_type,action:p.action,domain:'platform'})));
  vi.spyOn(http,'list').mockImplementation(async()=>state.roles);
  vi.spyOn(http,'create').mockImplementation(async(module,input)=>{const role:RecordModel={id:roleId,module,name:input.name,description:input.description,fields:input.fields,status:'enabled',revision:0,updatedAt:'synthetic',links:[],source:'api'};state.roles.push(role);return role;});
  vi.spyOn(http,'get').mockImplementation(async()=>state.roles.find(row=>row.id===roleId)!);
  vi.spyOn(service,'rolePolicies').mockImplementation(async()=>({policy_version:version,policies:structuredClone(state.policies)}));
  vi.spyOn(service,'replaceRolePolicies').mockImplementation(async(_kind,_id,expected,policies)=>{expect(expected).toBe(version);version++;state.policies=policies.map((p,i)=>({...p,id:'a8000000-0000-4000-9000-'+String(i+1).padStart(12,'0'),role_id:roleId,domain:'platform'}));return {policy_version:version,policies:structuredClone(state.policies)};});
  vi.spyOn(http,'roleAssignments').mockImplementation(async()=>structuredClone(state.members));
  vi.spyOn(http,'assignRole').mockImplementation(async(_module,_id,userId)=>{version++;const value:RoleAssignmentDto={id:assignmentId,role_id:roleId,role_kind:'platform',platform_user_id:userId,status:'active',created_at:'synthetic',updated_at:'synthetic',revoked_at:null};state.members.push(value);return value;});
  return {token,service,http,state,operation:new TestAdminGrantOperation(service,http,admin)};
}
it('freezes 111 unique Platform actions across 30 resources, explicitly all TEST without wildcards',()=>{
  const policies=testAdminPolicies();expect(testAdminGroups()).toHaveLength(30);expect(policies).toHaveLength(111);expect(new Set(policies.map(p=>p.resource_type+'/'+p.action)).size).toBe(111);
  for(const p of policies)expect(p).toMatchObject({effect:'allow',scope:'all',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null});
  expect(policies.some(p=>p.resource_type==='human_task'||p.resource_type==='plugin_runtime'||p.action==='*')).toBe(false);
  expect(policies.filter(p=>p.resource_type==='model_credential').map(p=>p.action)).toEqual(['read','provision','use','revoke']);expect(policies).toContainEqual(expect.objectContaining({resource_type:'model_registry',action:'test_connection'}));
  const groups=testAdminGroups();groups[0].actions.push('unexpected');expect(testAdminPolicies()).toHaveLength(111);
});
it('inspects without writes and installs only the fixed independent role for admin, preserving existing roles',async()=>{
  const f=fixture();const shared:RecordModel={id:tester,module:'platform-roles',name:'Shared',status:'enabled',description:'Preserve',revision:0,updatedAt:'synthetic',source:'api',links:[],fields:{code:'local-product-test-20261009'}};f.state.roles.push(shared);
  await expect(f.operation.apply()).rejects.toThrow();await f.operation.inspect();expect(f.http.create).not.toHaveBeenCalled();const result=await f.operation.apply();expect(result).toMatchObject({policyCount:111,subjectId:admin,roleId,assignmentId,policyVersion:5});
  expect(f.http.create).toHaveBeenCalledExactlyOnceWith('platform-roles',{name:'Local Platform TEST administrator',description:'Approved fixed 111 Platform ALLOW all TEST actions for one Human; no fee or execution admission.',fields:{code:testAdminRoleCode},links:[]});
  expect(f.state.roles[0]).toBe(shared);expect(f.http.assignRole).toHaveBeenCalledExactlyOnceWith('platform-roles',roleId,admin);expect(f.service.replaceRolePolicies).toHaveBeenCalledExactlyOnceWith('platform',roleId,3,testAdminPolicies());
});
it.each(['wrong-human','service','expired','missing-action','duplicate-action','denied'])('rejects %s before creation',async fault=>{
  const f=fixture();if(fault==='wrong-human')vi.mocked(f.service.session).mockResolvedValue({subject_id:tester,subject_type:'human',policy_version:3});if(fault==='service')vi.mocked(f.service.session).mockResolvedValue({subject_id:admin,subject_type:'service',policy_version:3});if(fault==='expired')f.token.clear();
  const actions=await f.service.catalog();if(fault==='missing-action')vi.mocked(f.service.catalog).mockResolvedValue(actions.slice(1));if(fault==='duplicate-action')vi.mocked(f.service.catalog).mockResolvedValue([...actions,actions[0]]);if(fault==='denied')vi.mocked(f.http.list).mockRejectedValue(Error('private'));
  await expect(f.operation.inspect()).rejects.toThrow();expect(f.http.create).not.toHaveBeenCalled();
});
it('never grants new catalog actions or Business actions',async()=>{
  const f=fixture();vi.mocked(f.service.catalog).mockResolvedValue([...await f.service.catalog(),{domain:'platform',resource_type:'future_type',action:'future_action'},{domain:'business',resource_type:'human_task',action:'approve'}]);
  await f.operation.inspect();await f.operation.apply();expect(f.state.policies).toHaveLength(111);expect(f.state.policies.some(p=>p.resource_type==='future_type'||p.resource_type==='human_task')).toBe(false);
});
it.each(['existing','catalog-change','nonempty-policy','nonempty-member','wrong-created-role'])('stops %s without assignment',async fault=>{
  const f=fixture();await f.operation.inspect();if(fault==='existing')f.state.roles.push({fields:{code:testAdminRoleCode}} as unknown as RecordModel);if(fault==='catalog-change')vi.mocked(f.service.catalog).mockResolvedValue([]);if(fault==='nonempty-policy')f.state.policies.push({...testAdminPolicies()[0],id:tester,role_id:roleId,domain:'platform'});if(fault==='nonempty-member')f.state.members.push({platform_user_id:tester} as RoleAssignmentDto);
  if(fault==='wrong-created-role'){const create=vi.mocked(f.http.create).getMockImplementation()!;vi.mocked(f.http.create).mockImplementation(async(...args)=>({...await create(...args),description:'foreign'}));}
  await expect(f.operation.apply()).rejects.toThrow();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it.each(['prod','self','extra-policy','foreign-member','disabled','version'])('refuses to report success after %s drift',async fault=>{
  const f=fixture();await f.operation.inspect();const assign=vi.mocked(f.http.assignRole).getMockImplementation()!;vi.mocked(f.http.assignRole).mockImplementation(async(...args)=>{const result=await assign(...args);if(fault==='prod')f.state.policies[0].environment='PROD';if(fault==='self')f.state.policies[0].scope='self_owned';if(fault==='extra-policy')f.state.policies.push(f.state.policies[0]);if(fault==='foreign-member')f.state.members[0].platform_user_id=tester;if(fault==='disabled')f.state.roles[0].status='disabled';return result;});
  if(fault==='version'){const get=vi.mocked(f.http.get).getMockImplementation()!;vi.mocked(f.http.get).mockImplementation(async(...args)=>{const result=await get(...args);const read=vi.mocked(f.service.rolePolicies).getMockImplementation()!;vi.mocked(f.service.rolePolicies).mockImplementation(async(...args)=>({...await read(...args),policy_version:99}));return result;});}
  await expect(f.operation.apply()).rejects.toThrow();
});
it.each(['catalog','create','policy','member'])('stops following writes on session replacement after %s',async stage=>{
  const f=fixture();await f.operation.inspect();const method=stage==='catalog'?f.service.catalog:stage==='create'?f.http.create:stage==='policy'?f.service.replaceRolePolicies:f.http.assignRole;const original=vi.mocked(method).getMockImplementation()!;
  vi.mocked(method).mockImplementation((async(...args:unknown[])=>{const result=await (original as (...args:unknown[])=>Promise<unknown>)(...args);f.token.clear();f.token.accept('new-synthetic',60);return result;}) as never);
  await expect(f.operation.apply()).rejects.toThrow();if(stage==='catalog')expect(f.http.create).not.toHaveBeenCalled();if(stage==='create')expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();if(stage!=='member')expect(f.http.assignRole).not.toHaveBeenCalled();expect(f.token.read()).toBe('new-synthetic');
});
it('single-flights apply and preserves uncertain partial writes without retry or cleanup',async()=>{
  const f=fixture();await f.operation.inspect();vi.mocked(f.service.replaceRolePolicies).mockRejectedValue(Error('private'));
  const results=await Promise.allSettled([f.operation.apply(),f.operation.apply()]);expect(results.every(r=>r.status==='rejected')).toBe(true);await expect(f.operation.apply()).rejects.toThrow();expect(f.http.create).toHaveBeenCalledOnce();expect(f.http.assignRole).not.toHaveBeenCalled();
});
it('cancels following writes on unmount',async()=>{
  const f=fixture();await f.operation.inspect();const create=vi.mocked(f.http.create).getMockImplementation()!;vi.mocked(f.http.create).mockImplementation(async(...args)=>{const row=await create(...args);f.operation.cancel();return row;});await expect(f.operation.apply()).rejects.toThrow();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();
});

it('localizes duplicate-role diagnostics while retaining code and zero-write refusal',async()=>{
  const f=fixture();f.state.roles.push({fields:{code:testAdminRoleCode}} as unknown as RecordModel);
  await expect(f.operation.inspect()).rejects.toMatchObject({code:'conflict',message:'已有同名测试环境管理员角色，请核对其策略与成员；本次不重复创建或覆盖。'});expect(f.http.create).not.toHaveBeenCalled();expect(f.service.replaceRolePolicies).not.toHaveBeenCalled();expect(f.http.assignRole).not.toHaveBeenCalled();
});
