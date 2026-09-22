import { expect,it } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';
import type { RecordModel } from './contracts';
import { HttpRepository } from './http';
import { RoleAdministrationService } from './role-administration';
const roleId='ea700af6-5c9e-4949-94d2-539fe0adf431';const actorId='2f2c45f8-f7d8-44b3-ab55-75d61fc4ea68';
const role:RecordModel={id:roleId,module:'platform-roles',name:'Bounded',status:'enabled',description:'',source:'api',revision:0,updatedAt:'2026-09-22T00:00:00Z',fields:{code:'bounded'},links:[]};
const deny={id:actorId,role_id:roleId,domain:'platform',action:'delete',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null};
it('writes explicit finite security actions and preserves DENY without granting future or business operations',async()=>{
  let written:unknown;
  const transport:typeof fetch=async(input,init)=>{
    const url=String(input);
    if(url.endsWith('/decisions'))return Response.json({subject_id:actorId,subject_type:'human',...JSON.parse(String(init?.body)),decision:'allow',decision_code:'allow',reason:'Allowed',policy_version:3,trace_id:'trace',timestamp:'2026-09-22T00:00:00Z'});
    if(url.endsWith('/catalog'))return Response.json({actions:[{domain:'platform',resource_type:'platform_role',action:'read'},{domain:'platform',resource_type:'platform_role',action:'create'},{domain:'platform',resource_type:'future_resource',action:'create'},{domain:'business',resource_type:'human_task',action:'approve'}]});
    if(init?.method==='PUT'){written=JSON.parse(String(init.body));return Response.json({policy_version:4,policies:[]});}
    return Response.json({policy_version:3,policies:[deny]});
  };
  const token=new MemoryAccessToken();token.accept('synthetic',60);const access=new AccessService('/api',transport,token);const service=new RoleAdministrationService(new HttpRepository('/api',transport,token),access);
  const matrix=await service.policyMatrix(role);expect(matrix.permissions).toEqual({'security.view':false,'security.edit':false});
  await service.saveMatrix(role,matrix.snapshot,{'security.edit':true},'明确确认范围');
  expect(written).toEqual({expected_version:3,policies:[{action:'delete',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null},{action:'create',resource_type:'platform_role',effect:'allow',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null}]});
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
