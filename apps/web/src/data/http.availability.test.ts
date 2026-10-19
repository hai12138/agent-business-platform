import { expect,it,vi } from 'vitest';
import { MemoryAccessToken } from './access';
import { HttpRepository } from './http';

it.each(['expired','invalidated','cleared'])('never sends anonymous fallback or a write after %s',async change=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  if(change==='expired')now=1000;else if(change==='invalidated')token.invalidate();else token.clear();
  const transport=vi.fn<typeof fetch>();
  await expect(new HttpRepository('/api',transport,token).request('/synthetic','POST',{})).rejects.toMatchObject({code:'permission'});
  expect(transport).not.toHaveBeenCalled();
});

it('retains anonymous transport only for a never-authenticated initial instance',async()=>{
  const token=new MemoryAccessToken(),transport=vi.fn<typeof fetch>().mockResolvedValue(Response.json({synthetic:true}));
  const http=new HttpRepository('/api',transport,token);await expect(http.request('/synthetic')).resolves.toEqual({synthetic:true});
  expect(new Headers(transport.mock.calls[0][1]?.headers).has('Authorization')).toBe(false);
  token.clear();await expect(http.request('/synthetic')).rejects.toMatchObject({code:'permission'});expect(transport).toHaveBeenCalledTimes(1);
});

it('does not invalidate a nonexistent credential for an anonymous fixture refusal',async()=>{
  const token=new MemoryAccessToken(),transport=vi.fn<typeof fetch>().mockResolvedValueOnce(new Response(null,{status:401})).mockResolvedValueOnce(Response.json({synthetic:true}));
  const http=new HttpRepository('/api',transport,token);
  await expect(http.request('/synthetic')).rejects.toMatchObject({status:401,code:'permission'});
  expect(token.unavailableSnapshot()).toBe(false);await expect(http.request('/synthetic')).resolves.toEqual({synthetic:true});
  expect(transport).toHaveBeenCalledTimes(2);
});

it.each(['expired','invalidated','cleared','replaced','expired-and-rotated'])('rejects an HTTP JSON body that arrives after %s',async change=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  let finish!:(value:unknown)=>void;const response=Response.json({});
  const body=vi.spyOn(response,'json').mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=new HttpRepository('/api',vi.fn<typeof fetch>().mockResolvedValue(response),token).request('/synthetic');
  await vi.waitFor(()=>expect(body).toHaveBeenCalledTimes(1));
  if(change.startsWith('expired'))now=1000;
  if(change==='invalidated')token.invalidate();if(change==='cleared')token.clear();if(change==='replaced')token.accept('replacement',60);
  if(change==='expired-and-rotated')token.rotate('verified-synthetic',60,token.credentialSnapshot());
  finish({private:'synthetic-result'});await expect(pending).rejects.toMatchObject({code:'permission'});
});

it('checks actual expiry after a delayed download body, without relying on a timer',async()=>{
  let now=0;const token=new MemoryAccessToken(()=>now);token.accept('synthetic',1);
  let finish!:(value:Blob)=>void;const response=new Response('synthetic');
  const body=vi.spyOn(response,'blob').mockReturnValue(new Promise(done=>{finish=done;}));
  const pending=new HttpRepository('/api',vi.fn<typeof fetch>().mockResolvedValue(response),token).download('/synthetic');
  await vi.waitFor(()=>expect(body).toHaveBeenCalledTimes(1));now=1000;finish(new Blob(['synthetic']));
  await expect(pending).rejects.toMatchObject({code:'permission'});expect(token.read()).toBe('');
});

it('fences a late HTTP 204 receipt and retains the current 401 identity generation',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let finish!:(value:Response)=>void;const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{finish=done;}));
  const http=new HttpRepository('/api',transport,token),pending=http.request('/synthetic','POST',{});
  token.invalidate();finish(new Response(null,{status:204}));await expect(pending).rejects.toMatchObject({code:'permission'});
  token.accept('fresh-synthetic',60);const identity=token.sessionSnapshot(),policy=token.snapshot();transport.mockResolvedValueOnce(new Response(null,{status:401}));
  await expect(http.request('/synthetic')).rejects.toMatchObject({status:401,code:'permission'});
  expect(token.unavailableSnapshot()).toBe(true);expect(token.sessionSnapshot()).toBe(identity);expect(token.snapshot()).toBe(policy);
  expect(transport).toHaveBeenCalledTimes(2);
});
