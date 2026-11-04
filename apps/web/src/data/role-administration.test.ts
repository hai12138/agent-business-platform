import { expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessPolicy } from './access';
import type { RecordModel } from './contracts';
import { HttpRepository } from './http';
import { RoleAdministrationService } from './role-administration';
const roleId='ea700af6-5c9e-4949-94d2-539fe0adf431';const actorId='2f2c45f8-f7d8-44b3-ab55-75d61fc4ea68';
const role:RecordModel={id:roleId,module:'platform-roles',name:'Bounded',status:'enabled',description:'',source:'api',revision:0,updatedAt:'2026-09-22T00:00:00Z',fields:{code:'bounded'},links:[]};
const deny={id:actorId,role_id:roleId,domain:'platform',action:'delete',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null};
it.each(['default','TEST'])('writes finite security actions through HTTP in %s and preserves DENY without granting future or business operations',async environment=>{
  let written:unknown;
  const transport:typeof fetch=async(input,init)=>{
    const url=String(input);
    if(url.endsWith('/decisions'))return Response.json({subject_id:actorId,subject_type:'human',...JSON.parse(String(init?.body)),decision:'allow',decision_code:'allow',reason:'Allowed',policy_version:3,trace_id:'trace',timestamp:'2026-09-22T00:00:00Z'});
    if(url.endsWith('/catalog'))return Response.json({actions:[{domain:'platform',resource_type:'platform_role',action:'read'},{domain:'platform',resource_type:'platform_role',action:'create'},{domain:'platform',resource_type:'future_resource',action:'create'},{domain:'business',resource_type:'human_task',action:'approve'}]});
    if(init?.method==='PUT'){written=JSON.parse(String(init.body));return Response.json({policy_version:4,policies:[]});}
    return Response.json({policy_version:3,policies:[{...deny,environment}]});
  };
  const token=new MemoryAccessToken();token.accept('synthetic',60);const access=new AccessService('/api',transport,token);const service=new RoleAdministrationService(new HttpRepository('/api',transport,token),access);
  const matrix=await service.policyMatrix(role);expect(matrix.permissions).toEqual({'security.view':false,'security.edit':false});
  await service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'明确确认范围');
  expect(written).toEqual({expected_version:3,policies:[{action:'delete',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment,business_id:null,business_version_id:null},{action:'create',resource_type:'platform_role',effect:'allow',scope:'all',resource_ids:[],environment,business_id:null,business_version_id:null}]});
});
it('does not flatten scoped policies and preserves a conflicted draft without any write',async()=>{
  let writes=0;let version=3;
  const transport:typeof fetch=async(input,init)=>{
    if(init?.method==='PUT')writes++;
    if(String(input).endsWith('/decisions'))return Response.json({subject_id:actorId,subject_type:'human',...JSON.parse(String(init?.body)),decision:'allow',decision_code:'allow',reason:'Allowed',policy_version:version,trace_id:'trace',timestamp:'2026-09-22T00:00:00Z'});
    if(String(input).endsWith('/catalog'))return Response.json({actions:[{domain:'platform',resource_type:'platform_role',action:'read'}]});
    return Response.json({policy_version:version,policies:[{...deny,scope:'explicit_resources',resource_ids:[roleId]}]});
  };
  const token=new MemoryAccessToken();token.accept('synthetic',60);const service=new RoleAdministrationService(new HttpRepository('/api',transport,token),new AccessService('/api',transport,token));
  const matrix=await service.policyMatrix(role);expect(matrix.readOnly).toBe(true);
  await expect(service.saveMatrix(role,matrix.snapshot,{'security.view':true},'reason')).rejects.toMatchObject({code:'unsupported'});
  version=4;await expect(service.saveMatrix(role,matrix.snapshot,{'security.view':true},'reason')).rejects.toMatchObject({code:'conflict'});expect(writes).toBe(0);
});
it('rechecks create authority and rejects preview records before real mutation',async()=>{
  let writes=0;
  const transport:typeof fetch=async(input,init)=>{if(!String(input).endsWith('/decisions'))writes++;return Response.json({subject_id:actorId,subject_type:'human',...JSON.parse(String(init?.body)),resource_id:null,decision:'deny',decision_code:'default_deny',reason:'Denied',policy_version:7,trace_id:'trace',timestamp:'2026-09-22T00:00:00Z'});};
  const token=new MemoryAccessToken();token.accept('synthetic',60);const service=new RoleAdministrationService(new HttpRepository('/api',transport,token),new AccessService('/api',transport,token));
  await expect(service.create('platform-roles','name','code','')).rejects.toMatchObject({code:'permission'});
  await expect(service.lifecycle({...role,source:'mock'},'disabled')).rejects.toMatchObject({code:'validation'});expect(writes).toBe(0);
});

function environmentFixture(environment='TEST'){
  const rule:AccessPolicy={...deny,effect:'allow',domain:'platform',scope:'all',environment,action:'read'};
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const access=new AccessService('/api',vi.fn(),token),service=new RoleAdministrationService(new HttpRepository('/api',vi.fn(),token),access);
  const state={policy_version:3,policies:[rule,{...rule,id:roleId,action:'delete',effect:'deny' as const},{...rule,id:actorId,resource_type:'model_registry',action:'read'}]};
  vi.spyOn(access,'rolePolicies').mockImplementation(async()=>structuredClone(state));
  vi.spyOn(access,'catalog').mockResolvedValue([{domain:'platform',resource_type:'platform_role',action:'read'},{domain:'platform',resource_type:'platform_role',action:'create'},{domain:'platform',resource_type:'model_registry',action:'read'},{domain:'platform',resource_type:'future_resource',action:'read'}]);
  vi.spyOn(access,'require').mockResolvedValue({} as never);
  vi.spyOn(access,'replaceRolePolicies').mockImplementation(async(_kind,_id,_version,policies)=>({policy_version:4,policies:policies.map((p,i)=>({...p,id:String(i),role_id:roleId,domain:'platform'}))}));
  return {service,access,state,token};
}
it.each(['TEST','PROD'])('edits only supported actions in the stored unique %s environment, retaining DENY and other grants',async environment=>{
  const f=environmentFixture(environment),matrix=await f.service.policyMatrix(role);
  expect(matrix).toMatchObject({readOnly:false,environment,permissions:{'security.view':true,'security.edit':false}});
  await f.service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'reviewed');
  const rules=vi.mocked(f.access.replaceRolePolicies).mock.calls[0][3];expect(rules.every(p=>p.environment===environment)).toBe(true);expect(rules).toHaveLength(4);expect(rules).toContainEqual(f.state.policies[1]);expect(rules).toContainEqual(f.state.policies[2]);expect(rules.some(p=>p.resource_type==='future_resource')).toBe(false);expect(f.access.require).toHaveBeenCalledWith({resource_type:'permission_policy',action:'update',resource_id:roleId});
});
it.each(['mixed','self_owned','explicit_resources','business'])('keeps %s policies read-only without any PUT',async kind=>{
  const f=environmentFixture();if(kind==='mixed')f.state.policies[1].environment='PROD';else if(kind==='business')f.state.policies[0].business_id=actorId;else{f.state.policies[0].scope=kind as 'self_owned'|'explicit_resources';if(kind==='explicit_resources')f.state.policies[0].resource_ids=[roleId];}
  const matrix=await f.service.policyMatrix(role);expect(matrix.readOnly).toBe(true);expect(matrix.readOnlyReason).toBeTruthy();await expect(f.service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'reviewed')).rejects.toMatchObject({code:'unsupported'});expect(f.access.replaceRolePolicies).not.toHaveBeenCalled();
  expect(matrix.readOnlyReason).toBe(kind==='mixed'?'此角色包含多个环境；简化矩阵不能合并环境。':'此角色包含本人所有、精确资源或其他细分范围；简化矩阵不能覆盖这些规则。');
  expect(matrix.snapshot).toEqual(f.state);
});
it('explains the business context boundary in Chinese before reading or writing any policy',async()=>{
  const f=environmentFixture(),businessRole:RecordModel={...role,module:'business-roles',name:'Business role（虚构）',fields:{code:'synthetic_business_role'}};
  const original=structuredClone(businessRole);
  await expect(f.service.policyMatrix(businessRole)).rejects.toMatchObject({code:'unsupported',message:'业务策略必须绑定明确的业务与版本'});
  expect(f.access.rolePolicies).not.toHaveBeenCalled();expect(f.access.catalog).not.toHaveBeenCalled();expect(f.access.replaceRolePolicies).not.toHaveBeenCalled();expect(businessRole).toEqual(original);
});
it.each(['SYNTHETIC_ASSIGNMENT_DENIED','已有中文拒绝说明','An arbitrary synthetic failure sentence'])('retains assignment error %s and target IDs for terminal display without a write',async message=>{
  const f=environmentFixture();vi.mocked(f.access.require).mockRejectedValue(new Error(message));
  const history=vi.spyOn(f.service.http,'roleAssignments'),assign=vi.spyOn(f.service.http,'assignRole');
  expect(await f.service.assign(role,[actorId])).toEqual([{roleId,userId:actorId,status:message}]);
  expect(f.access.require).toHaveBeenCalledExactlyOnceWith({resource_type:'platform_role_assignment',action:'assign',resource_id:roleId});
  expect(history).not.toHaveBeenCalled();expect(assign).not.toHaveBeenCalled();expect(f.access.replaceRolePolicies).not.toHaveBeenCalled();
});
it('keeps empty-role default explicit and never infers TEST',async()=>{
  const f=environmentFixture();f.state.policies=[];expect(await f.service.policyMatrix(role)).toMatchObject({environment:'default',readOnly:false});
});
it.each(['version','environment'])('rejects %s drift after review before any PUT',async kind=>{
  const f=environmentFixture(),matrix=await f.service.policyMatrix(role);if(kind==='version')f.state.policy_version++;else f.state.policies.forEach(row=>row.environment='PROD');
  await expect(f.service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'reviewed')).rejects.toMatchObject({code:'conflict'});expect(f.access.replaceRolePolicies).not.toHaveBeenCalled();
});
it.each(['decision','read','write'])('does not continue or claim success after session replacement at %s',async stage=>{
  const f=environmentFixture(),matrix=await f.service.policyMatrix(role);const method=stage==='decision'?f.access.require:stage==='read'?f.access.rolePolicies:f.access.replaceRolePolicies;const original=vi.mocked(method).getMockImplementation()!;
  vi.mocked(method).mockImplementation((async(...args:unknown[])=>{const response=await (original as (...args:unknown[])=>Promise<unknown>)(...args);f.token.clear();f.token.accept('new-synthetic',60);return response;}) as never);
  await expect(f.service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'reviewed')).rejects.toMatchObject({code:'permission'});if(stage!=='write')expect(f.access.replaceRolePolicies).not.toHaveBeenCalled();expect(f.token.read()).toBe('new-synthetic');
});

it.each(['decision','write'])('does not continue or report revocation success after identity change at %s',async stage=>{
  const f=environmentFixture(),assignmentId='3d560017-b933-4fd8-91fa-58b5e284961b';
  const receipt={id:assignmentId,role_kind:'platform' as const,platform_user_id:actorId,role_id:roleId,status:'disabled' as const,created_at:'',updated_at:'',revoked_at:'2026-11-04T00:00:00Z'};
  const write=vi.spyOn(f.service.http,'revokeRole').mockResolvedValue(receipt);
  if(stage==='decision')vi.mocked(f.access.require).mockImplementation(async()=>{f.token.clear();f.token.accept('other',60);return {} as never;});
  else write.mockImplementation(async()=>{f.token.clear();f.token.accept('other',60);return receipt;});
  await expect(f.service.revoke(role,assignmentId)).rejects.toMatchObject({code:'permission'});
  if(stage==='decision')expect(write).not.toHaveBeenCalled();
});
it.each(['wrong-id','active','missing-time'])('requires the exact terminal revocation receipt: %s',async kind=>{
  const f=environmentFixture(),id='3d560017-b933-4fd8-91fa-58b5e284961b';
  vi.spyOn(f.service.http,'revokeRole').mockResolvedValue({id:kind==='wrong-id'?actorId:id,role_kind:'platform',platform_user_id:actorId,role_id:roleId,status:kind==='active'?'active':'disabled',created_at:'',updated_at:'',revoked_at:kind==='missing-time'?null:'2026-11-04T00:00:00Z'});
  await expect(f.service.revoke(role,id)).rejects.toMatchObject({code:'validation'});
});
it('allows same-person credential renewal while revoking the exact assignment',async()=>{
  const f=environmentFixture(),id='3d560017-b933-4fd8-91fa-58b5e284961b';
  vi.mocked(f.access.require).mockImplementation(async()=>{f.token.rotate('renewed',60,f.token.credentialSnapshot());return {} as never;});
  const receipt={id,role_kind:'platform' as const,platform_user_id:actorId,role_id:roleId,status:'disabled' as const,created_at:'',updated_at:'',revoked_at:'2026-11-04T00:00:00Z'};
  vi.spyOn(f.service.http,'revokeRole').mockResolvedValue(receipt);
  await expect(f.service.revoke(role,id)).resolves.toEqual(receipt);
});
