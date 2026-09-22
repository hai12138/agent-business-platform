import { expect,it,vi } from 'vitest';
import { HttpRepository } from './http';
import { PlatformService } from './service';
import { MockRepository } from './mock';
const id='ea700af6-5c9e-4949-94d2-539fe0adf431';
const user='2f2c45f8-f7d8-44b3-ab55-75d61fc4ea68';
const role={id,role_kind:'platform',name:'有限角色',code:'bounded',description:'职责',status:'active',created_at:'2026-09-22T00:00:00Z',updated_at:'2026-09-22T00:00:00Z'};
it('loads only real Human User catalog facts without joining preview profiles',async()=>{
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json([{id:user,status:'enabled',principal_kind:'human',created_at:role.created_at,updated_at:role.updated_at}])).mockResolvedValueOnce(Response.json([{id:user,status:'enabled',principal_kind:'service'}]));
  const http=new HttpRepository('/api',transport);const users=await http.list('users');
  expect(users[0]).toMatchObject({id:user,name:user,source:'api',fields:{principal_kind:'human'}});expect(users[0].fields.phone).toBeUndefined();
  expect(transport.mock.calls[0][0]).toBe('/api/v1/platform-users');
  await expect(http.list('users')).rejects.toMatchObject({code:'validation'});
});
it('adapts active S1 roles without fabricated preview grants or profile fields',async()=>{
  const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify([role])));
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api',transport),'hybrid',{'platform-roles':'api'});
  const result=await service.list('platform-roles');
  expect(result[0]).toMatchObject({id,name:'有限角色',status:'enabled',source:'api',fields:{code:'bounded',role_kind:'platform'}});
  expect(result[0].fields.menu_permissions).toBeUndefined();
  expect(result[0].fields.member_ids).toBeUndefined();
});
it('uses only platform UUIDs and the exact assignment DTO; revoked history remains visible',async()=>{
  const assignment={id,role_kind:'platform',platform_user_id:user,role_id:id,status:'active',created_at:role.created_at,updated_at:role.updated_at,revoked_at:null};
  const transport=vi.fn<typeof fetch>().mockImplementation(async(_input,init)=>new Response(JSON.stringify(init?.method==='DELETE'?{...assignment,status:'disabled',revoked_at:role.updated_at}:init?.method==='POST'?assignment:[assignment])));
  const http=new HttpRepository('/api',transport);
  await expect(http.assignRole('platform-roles',id,'u1')).rejects.toMatchObject({code:'validation'});
  expect(transport).not.toHaveBeenCalled();
  expect((await http.assignRole('platform-roles',id,user)).platform_user_id).toBe(user);
  expect(JSON.parse(String(transport.mock.calls[0][1]?.body))).toEqual({platform_user_id:user});
  expect((await http.revokeRole('platform-roles',id,id)).status).toBe('disabled');
  expect((await http.roleAssignments('platform-roles',id))[0].id).toBe(id);
});
it('does not fall back to Mock when real role reads are denied',async()=>{
  const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response(null,{status:403}));
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api',transport),'hybrid',{'platform-roles':'api'});
  await expect(service.list('platform-roles')).rejects.toMatchObject({code:'permission'});
});
