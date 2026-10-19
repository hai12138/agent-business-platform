import { expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';

it('rotates a current credential without notifying identity or policy consumers',()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('first-synthetic',10);
  const identity=token.sessionSnapshot(),policy=token.snapshot(),credential=token.credentialSnapshot();
  const listener=vi.fn();token.subscribe(listener);now=1000;
  expect(token.rotate('second-synthetic',20,credential)).toBe(true);
  expect(token.read()).toBe('second-synthetic');expect(token.credentialSnapshot()).toBeGreaterThan(credential);
  expect(token.sessionSnapshot()).toBe(identity);expect(token.snapshot()).toBe(policy);expect(listener).not.toHaveBeenCalled();
  now=10000;expect(token.read()).toBe('second-synthetic');now=21000;expect(token.read()).toBe('');
});

it('can rotate after same-identity candidate verification when the old bearer has naturally expired',()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('first-synthetic',10);
  const credential=token.credentialSnapshot(),identity=token.sessionSnapshot();now=10000;
  expect(token.read()).toBe('');
  expect(token.rotate('verified-synthetic',60,credential)).toBe(true);
  expect(token.read()).toBe('verified-synthetic');expect(token.sessionSnapshot()).toBe(identity);
});

it.each(['rotated','replaced','cleared','empty'])('does not revive or overwrite a changed credential: %s',change=>{
  const token=new MemoryAccessToken();
  if(change!=='empty')token.accept('first-synthetic',10);
  const credential=token.credentialSnapshot();
  if(change==='rotated')token.rotate('current-synthetic',20,credential);
  if(change==='replaced')token.accept('current-synthetic',20);
  if(change==='cleared')token.clear();
  const before={bearer:token.read(),identity:token.sessionSnapshot(),policy:token.snapshot(),credential:token.credentialSnapshot()};
  expect(token.rotate('late-synthetic',60,credential)).toBe(false);
  expect({bearer:token.read(),identity:token.sessionSnapshot(),policy:token.snapshot(),credential:token.credentialSnapshot()}).toEqual(before);
});

it.each([['',60],['bad token',60],['synthetic',0],['synthetic',-1],['synthetic',NaN],['synthetic',Infinity]] as const)('rejects malformed rotation without replacing the valid credential (%s, %s)',(bearer,seconds)=>{
  const token=new MemoryAccessToken();token.accept('current-synthetic',60);
  const credential=token.credentialSnapshot();
  expect(()=>token.rotate(bearer,seconds,credential)).toThrow('认证响应无效');
  expect(token.read()).toBe('current-synthetic');expect(token.credentialSnapshot()).toBe(credential);
});

it('advances credential identity on accept and clear but not policy recheck',()=>{
  const token=new MemoryAccessToken(),initial=token.credentialSnapshot();token.accept('synthetic',60);
  const accepted=token.credentialSnapshot();expect(accepted).toBeGreaterThan(initial);
  token.recheck();expect(token.credentialSnapshot()).toBe(accepted);
  expect(token.rotate('renewed-synthetic',60,accepted)).toBe(true);
  const rotated=token.credentialSnapshot();token.clear();expect(token.credentialSnapshot()).toBeGreaterThan(rotated);
});

it('rejects an old access 401 without clearing a verified rotation or replaying its request',async()=>{
  const token=new MemoryAccessToken();token.accept('first-synthetic',60);
  let resolve!:(value:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const service=new AccessService('/api',transport,token),pending=service.session();
  token.rotate('renewed-synthetic',60,token.credentialSnapshot());
  resolve(new Response(null,{status:401}));
  await expect(pending).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('renewed-synthetic');
  expect(transport).toHaveBeenCalledTimes(1);
  transport.mockResolvedValueOnce(new Response(null,{status:401}));token.recheck();
  await expect(service.session()).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('');
  expect(transport).toHaveBeenCalledTimes(2);
  expect(new Headers(transport.mock.calls[1][1]?.headers).get('Authorization')).toBe('Bearer renewed-synthetic');
});
