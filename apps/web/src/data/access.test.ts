import { expect,it,vi } from 'vitest';
import { AccessService, MemoryAccessToken } from './access';

const subject='e58e07e9-3097-4526-a888-1eccd6e6c406';
it('resolves the trusted platform session using a memory-only bearer, never a preview actor',async()=>{
  const token=new MemoryAccessToken();
  const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify({subject_id:subject,subject_type:'human',policy_version:4})));
  const access=new AccessService('/api',transport,token);
  await expect(access.session()).rejects.toMatchObject({code:'permission'});
  expect(transport).not.toHaveBeenCalled();
  token.accept('synthetic-access-token',60);
  expect(await access.session()).toEqual({subject_id:subject,subject_type:'human',policy_version:4});
  expect(transport.mock.calls[0][0]).toBe('/api/v1/access/session');
  expect(new Headers(transport.mock.calls[0][1]?.headers).get('Authorization')).toBe('Bearer synthetic-access-token');
  token.clear();
  await expect(access.session()).rejects.toMatchObject({code:'permission'});
});
it('reads typed policies and writes only an explicit optimistic version, preserving DENY rules',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const rule={id:subject,role_id:subject,domain:'platform',action:'create',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null};
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(JSON.stringify({policy_version:2,policies:[rule]}))).mockResolvedValueOnce(new Response(null,{status:409}));
  const access=new AccessService('/api',transport,token);const snapshot=await access.rolePolicies('platform',subject);
  expect(snapshot.policies[0].effect).toBe('deny');
  await expect(access.replaceRolePolicies('platform',subject,snapshot.policy_version,snapshot.policies)).rejects.toMatchObject({code:'conflict'});
  expect(JSON.parse(String(transport.mock.calls[1][1]?.body))).toEqual({expected_version:2,policies:[{action:'create',resource_type:'platform_role',effect:'deny',scope:'all',resource_ids:[],environment:'default',business_id:null,business_version_id:null}]});
});
it('rechecks decisions and policy versions instead of caching an allow after revocation',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const decision={subject_id:subject,subject_type:'human',action:'create',resource_type:'platform_role',resource_id:null,decision_code:'policy_match',reason:'Allowed',trace_id:'trace-1',timestamp:'2026-09-22T00:00:00Z'};
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(JSON.stringify({...decision,decision:'allow',policy_version:4}))).mockResolvedValueOnce(new Response(JSON.stringify({...decision,decision:'deny',policy_version:5})));
  const access=new AccessService('/api',transport,token);
  expect((await access.decide({action:'create',resource_type:'platform_role'})).decision).toBe('allow');
  await expect(access.require({action:'create',resource_type:'platform_role'})).rejects.toMatchObject({code:'permission'});
});
it('expires credentials and never converts a real HTTP denial into preview authority',async()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(null,{status:403})).mockResolvedValueOnce(new Response(null,{status:401}));
  const access=new AccessService('/api',transport,token);
  await expect(access.session()).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('synthetic');
  await expect(access.session()).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('');
  token.accept('synthetic',1);now=1001;
  await expect(access.session()).rejects.toMatchObject({code:'permission'});expect(transport).toHaveBeenCalledTimes(2);
});
it('fails closed for mismatched decisions, malformed identities and unavailable permission services',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json({subject_id:'keycloak-sub',subject_type:'human',policy_version:2})).mockResolvedValueOnce(Response.json({subject_id:subject,subject_type:'human',resource_type:'platform_role',resource_id:null,action:'delete',decision:'allow',policy_version:2})).mockRejectedValueOnce(new Error('offline'));
  const access=new AccessService('/api',transport,token);
  await expect(access.session()).rejects.toMatchObject({code:'validation'});
  await expect(access.decide({action:'create',resource_type:'platform_role'})).rejects.toMatchObject({code:'validation'});
  await expect(access.require({action:'create',resource_type:'platform_role'})).rejects.toMatchObject({code:'network'});
});

it('does not clear a newer bearer when an older request returns 401',async()=>{
  const token=new MemoryAccessToken();token.accept('old-synthetic',60);
  let resolve!:(value:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const pending=new AccessService('/api',transport,token).session();token.accept('new-synthetic',60);
  resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('new-synthetic');
});

it('separates policy rechecks from identity changes to preserve page drafts',()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);const generation=token.sessionSnapshot(),policy=token.snapshot();
  token.recheck();expect(token.sessionSnapshot()).toBe(generation);expect(token.snapshot()).toBeGreaterThan(policy);
  token.clear();expect(token.sessionSnapshot()).toBeGreaterThan(generation);
});

it('still ends the same invalid session when a policy recheck happens before its 401',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let resolve!:(value:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const pending=new AccessService('/api',transport,token).session();token.recheck();resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('');
});

it('exposes bounded 401/503 refusal codes while preserving status, kind and credential rules',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const transport=vi.fn<typeof fetch>()
    .mockResolvedValueOnce(new Response(JSON.stringify({code:'account_not_provisioned',detail:'UNTRUSTED_PRIVATE'}),{status:401,headers:{'Content-Type':'application/json'}}))
    .mockResolvedValueOnce(new Response(JSON.stringify({code:'identity_provider_unavailable'}),{status:503,headers:{'Content-Type':'application/json'}}));
  const access=new AccessService('/api',transport,token);
  const denied=await access.session().catch(reason=>reason);
  expect(denied).toMatchObject({status:401,reason:'account_not_provisioned',code:'permission',message:'该账号尚未在平台开通或已停用'});
  expect(JSON.stringify(denied)).not.toContain('UNTRUSTED_PRIVATE');expect(token.read()).toBe('');
  token.accept('synthetic',60);
  const unavailable=await access.session().catch(reason=>reason);
  expect(unavailable).toMatchObject({status:503,reason:'identity_provider_unavailable',code:'network',message:'平台暂时无法连接企业身份服务'});
  expect(token.read()).toBe('synthetic');
});
it.each([
  ['oversized',JSON.stringify({code:'account_not_provisioned',pad:'x'.repeat(1100)}),'application/json',401],
  ['wrong content type',JSON.stringify({code:'account_not_provisioned'}),'text/plain',401],
  ['malformed','{not json','application/json',401],
  ['unknown code',JSON.stringify({code:'PRIVATE_PROVIDER_REASON'}),'application/json',401],
  ['empty body',null,'application/json',503],
] as const)('falls back without a reason for unusable refusal evidence: %s',async(_kind,body,contentType,status)=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const transport=vi.fn<typeof fetch>().mockResolvedValue(new Response(body,{status,headers:{'Content-Type':contentType}}));
  const error=await new AccessService('/api',transport,token).session().catch(reason=>reason);
  expect(error).toMatchObject({status,reason:undefined});expect(JSON.stringify(error)).not.toContain('PRIVATE');
});
