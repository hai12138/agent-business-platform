import { expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken } from './access';

it('reads availability without notifying during render, then announces expiry on an explicit check',()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  const epoch=token.availabilitySnapshot(),listener=vi.fn();token.subscribe(listener);
  expect(token.isAvailable()).toBe(true);now=1000;expect(token.isAvailable()).toBe(false);
  expect(token.availabilitySnapshot()).toBe(epoch);expect(listener).not.toHaveBeenCalled();
  expect(token.checkAvailability()).toBe(false);expect(token.availabilitySnapshot()).toBe(epoch+1);expect(listener).toHaveBeenCalledTimes(1);
});

it('notifies natural expiry once without replacing identity or the candidate credential',()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  const identity=token.sessionSnapshot(),policy=token.snapshot(),credential=token.credentialSnapshot(),epoch=token.availabilitySnapshot();
  const listener=vi.fn();token.subscribe(listener);now=1000;
  expect(token.checkAvailability()).toBe(false);expect(token.read()).toBe('');
  expect(token.availabilitySnapshot()).toBe(epoch+1);expect(token.unavailableSnapshot()).toBe(false);
  expect(token.sessionSnapshot()).toBe(identity);expect(token.snapshot()).toBe(policy);expect(token.credentialSnapshot()).toBe(credential);
  expect(token.checkAvailability()).toBe(false);expect(listener).toHaveBeenCalledTimes(1);
  token.invalidate();expect(token.unavailableSnapshot()).toBe(true);expect(token.availabilitySnapshot()).toBe(epoch+2);
  expect(token.credentialSnapshot()).toBeGreaterThan(credential);expect(token.sessionSnapshot()).toBe(identity);expect(token.snapshot()).toBe(policy);
  expect(token.rotate('late-synthetic',60,credential)).toBe(false);
  token.invalidate();expect(token.availabilitySnapshot()).toBe(epoch+2);expect(listener).toHaveBeenCalledTimes(2);
});

it.each([true,false])('notifies a verified recovery after actual expiry, previously detected=%s',detected=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  const credential=token.credentialSnapshot(),identity=token.sessionSnapshot(),policy=token.snapshot();now=1000;
  if(detected)token.checkAvailability();
  const epoch=token.availabilitySnapshot(),listener=vi.fn();token.subscribe(listener);
  expect(token.rotate('verified-synthetic',60,credential)).toBe(true);
  expect(token.checkAvailability()).toBe(true);expect(token.unavailableSnapshot()).toBe(false);
  expect(token.availabilitySnapshot()).toBe(epoch+1);expect(listener).toHaveBeenCalledTimes(1);
  expect(token.sessionSnapshot()).toBe(identity);expect(token.snapshot()).toBe(policy);
});

it('keeps initial anonymous compatibility sealed after clear or final invalidation',()=>{
  const token=new MemoryAccessToken();expect(token.checkAvailability()).toBe(true);expect(token.read()).toBe('');
  const epoch=token.availabilitySnapshot();token.clear();expect(token.checkAvailability()).toBe(false);expect(token.unavailableSnapshot()).toBe(true);
  expect(token.availabilitySnapshot()).toBeGreaterThan(epoch);
  token.accept('synthetic',60);expect(token.checkAvailability()).toBe(true);expect(token.unavailableSnapshot()).toBe(false);
  const credential=token.credentialSnapshot();token.invalidate();expect(token.read()).toBe('');expect(token.checkAvailability()).toBe(false);
  expect(token.rotate('late-synthetic',60,credential)).toBe(false);
});

it.each(['expired','invalidated','cleared'])('blocks access before transport when %s',change=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  if(change==='expired')now=1000;else if(change==='invalidated')token.invalidate();else token.clear();
  const transport=vi.fn<typeof fetch>();
  return expect(new AccessService('/api',transport,token).session()).rejects.toMatchObject({code:'permission'}).then(()=>expect(transport).not.toHaveBeenCalled());
});

it.each(['expired','invalidated','cleared','replaced','expired-and-rotated'])('rejects an access success whose body arrives after %s',async change=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  let finish!:(value:unknown)=>void;
  const response=Response.json({});const body=vi.spyOn(response,'json').mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=new AccessService('/api',vi.fn<typeof fetch>().mockResolvedValue(response),token).request('/session');
  await vi.waitFor(()=>expect(body).toHaveBeenCalledTimes(1));
  if(change.startsWith('expired'))now=1000;
  if(change==='invalidated')token.invalidate();if(change==='cleared')token.clear();if(change==='replaced')token.accept('replacement',60);
  if(change==='expired-and-rotated')token.rotate('verified-synthetic',60,token.credentialSnapshot());
  finish({private:'synthetic-result'});await expect(pending).rejects.toMatchObject({code:'permission'});
});

it('keeps ordinary rotation compatible with an in-flight same-identity response',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let finish!:(value:Response)=>void;const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=new AccessService('/api',transport,token).request('/session');
  token.rotate('verified-synthetic',60,token.credentialSnapshot());finish(Response.json({synthetic:'same-identity'}));
  await expect(pending).resolves.toEqual({synthetic:'same-identity'});
});

it('fences access 204 responses and invalidates current 401 without replacing identity',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);const identity=token.sessionSnapshot(),policy=token.snapshot();
  let finish!:(value:Response)=>void;const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{finish=done;}));
  const service=new AccessService('/api',transport,token),pending=service.request('/synthetic');
  token.invalidate();finish(new Response(null,{status:204}));await expect(pending).rejects.toMatchObject({code:'permission'});
  token.accept('fresh-synthetic',60);const currentIdentity=token.sessionSnapshot();transport.mockResolvedValueOnce(new Response(null,{status:401}));
  await expect(service.session()).rejects.toMatchObject({code:'permission'});expect(token.unavailableSnapshot()).toBe(true);
  expect(token.sessionSnapshot()).toBe(currentIdentity);expect(currentIdentity).toBeGreaterThan(identity);expect(token.snapshot()).toBe(policy+1);
});
