import { expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';
import { OidcLogin } from './oidc';
const config={issuer:'https://identity.example/realms/company',clientId:'platform-web',redirectUri:'https://platform.example/login'};
const subject='e58e07e9-3097-4526-a888-1eccd6e6c406';
function storage(){const values=new Map<string,string>();return {values,getItem:(key:string)=>values.get(key)??null,setItem:(key:string,value:string)=>{values.set(key,value);},removeItem:(key:string)=>{values.delete(key);}};}
it('completes a PKCE redirect into a verified platform session without persisting tokens',async()=>{
  const saved=storage();const token=new MemoryAccessToken();
  const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(JSON.stringify({access_token:'synthetic-bearer',token_type:'Bearer',expires_in:60,refresh_token:'must-discard'}))).mockResolvedValueOnce(new Response(JSON.stringify({subject_id:subject,subject_type:'human',policy_version:2})));
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport);
  const start=new URL(await login.begin('/security/platform-roles'));
  expect(start.origin+start.pathname).toBe(config.issuer+'/protocol/openid-connect/auth');
  expect(start.searchParams.get('code_challenge_method')).toBe('S256');
  expect(start.searchParams.get('response_type')).toBe('code');
  const callback=config.redirectUri+'?code=synthetic-code&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer);
  expect(await login.complete(callback)).toEqual({returnTo:'/security/platform-roles',session:{subject_id:subject,subject_type:'human',policy_version:2}});
  expect(saved.values.size).toBe(0);expect(token.read()).toBe('synthetic-bearer');
  await expect(login.complete(callback)).rejects.toMatchObject({code:'permission'});
});
it('rejects state, issuer and callback-origin mismatches before exchange and ignores preview storage',async()=>{
  for(const mismatch of ['state','issuer','origin']){
    const saved=storage();const transport=vi.fn<typeof fetch>();const login=new OidcLogin(config,saved,new AccessService('/api',transport,new MemoryAccessToken()),transport);
    const start=new URL(await login.begin('//evil.example'));
    const callback=(mismatch==='origin'?'https://evil.example/login':config.redirectUri)+'?code=c&state='+(mismatch==='state'?'wrong':start.searchParams.get('state'))+'&iss='+encodeURIComponent(mismatch==='issuer'?'https://evil.example':config.issuer);
    await expect(login.complete(callback)).rejects.toMatchObject({code:'permission'});expect(transport).not.toHaveBeenCalled();expect(saved.values.size).toBe(0);
  }
});
it('rejects a Service Identity at the Human login boundary and removes the bearer',async()=>{
  const saved=storage();const token=new MemoryAccessToken();const transport=vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json({access_token:'service-token',expires_in:60,token_type:'Bearer'})).mockResolvedValueOnce(Response.json({subject_id:subject,subject_type:'service',policy_version:2}));
  const login=new OidcLogin(config,saved,new AccessService('/api',transport,token),transport);const start=new URL(await login.begin('/dashboard'));
  await expect(login.complete(config.redirectUri+'?code=c&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission'});
  expect(token.read()).toBe('');expect(saved.values.size).toBe(0);
});
it('rejects aged PKCE attempts and insecure non-loopback configuration before sending secrets',async()=>{
  let now=0;const saved=storage();const transport=vi.fn<typeof fetch>();const service=new AccessService('/api',transport,new MemoryAccessToken());const login=new OidcLogin(config,saved,service,transport,()=>now);const start=new URL(await login.begin('/dashboard'));now=600001;
  await expect(login.complete(config.redirectUri+'?code=c&state='+start.searchParams.get('state')+'&iss='+encodeURIComponent(config.issuer))).rejects.toMatchObject({code:'permission'});
  await expect(new OidcLogin({...config,issuer:'http://identity.example/realm',allowInsecureLoopback:true},saved,service,transport).begin('/dashboard')).rejects.toMatchObject({code:'permission'});expect(transport).not.toHaveBeenCalled();
});
