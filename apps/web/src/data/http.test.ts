import { expect,it,vi } from 'vitest';
import { HttpRepository } from './http';
import { MemoryAccessToken } from './access';
it('maps organization writes to only the exact S1 DTO fields',async()=>{
  const fetcher=vi.fn<typeof fetch>().mockImplementation(async()=>new Response(JSON.stringify({id:'uuid',name:'示例',status:'enabled'})));
  const http=new HttpRepository('/api',fetcher);
  await http.create('organizations',{name:'示例',description:'frontend-only',fields:{code:'DEMO',extra:'not sent'}});
  expect(fetcher.mock.calls[0][0]).toBe('/api/v1/organizations');
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({name:'示例',code:'DEMO'});
  await http.create('units',{name:'产品部',description:'',fields:{organization_id:'org',code:'PRODUCT',parent_id:'',sort_order:2}});
  expect(fetcher.mock.calls[1][0]).toBe('/api/v1/organizations/org/units');
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({name:'产品部',code:'PRODUCT',parent_id:null,sort_order:2});
  await http.moveUnit('unit','parent');
  expect(fetcher.mock.calls[2][0]).toBe('/api/v1/organization-units/unit/parent');
  await http.lifecycle('units','unit','disabled');
  expect(fetcher.mock.calls[3][0]).toBe('/api/v1/organization-units/unit/lifecycle');
});
it('keeps membership and unbind requests isolated from frontend profile data',async()=>{
  const fetcher=vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify({id:'uuid',status:'active'})));
  const http=new HttpRepository('/api',fetcher);
  await http.create('memberships',{name:'not sent',description:'',fields:{platform_user_id:'user',organization_unit_id:'unit',membership_type:'employee',is_primary:true}});
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({platform_user_id:'user',organization_unit_id:'unit',membership_type:'employee',is_primary:true});
  fetcher.mockResolvedValueOnce(new Response(null,{status:204}));
  await http.removeById('bindings','binding/id');
  expect(fetcher.mock.calls[1][0]).toBe('/api/v1/identity-bindings/binding%2Fid');
  expect(fetcher.mock.calls[1][1]?.method).toBe('DELETE');
});


it.each(['replacement','same-session-policy-refresh'])('keeps HTTP 401 handling scoped to the issuing identity: %s',async change=>{
  const token=new MemoryAccessToken();token.accept('old-synthetic',60);
  let resolve!:(response:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const http=new HttpRepository('/api',transport,token),pending=http.request('/businesses');
  if(change==='replacement')token.accept('new-synthetic',60);else token.recheck();
  resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({status:401,code:'permission'});
  expect(token.read()).toBe(change==='replacement'?'new-synthetic':'');
});
