import { expect,it,vi } from 'vitest';
import { HttpRepository } from './http';
import { MemoryAccessToken } from './access';

function stubToken(overrides:Record<string,unknown>={}):MemoryAccessToken{
  return {
    checkAvailability:()=>true,read:()=>'synthetic-bearer',
    credentialSnapshot:()=>0,availabilitySnapshot:()=>0,sessionSnapshot:()=>0,
    invalidate:vi.fn(),unavailableSnapshot:()=>false,isAvailable:()=>true,snapshot:()=>0,
    subscribe:()=>()=>{},accept:()=>{},rotate:()=>false,clear:()=>{},recheck:()=>{},
    ...overrides,
  } as unknown as MemoryAccessToken;
}

function mutableToken():{token:MemoryAccessToken;bump:(kind:'credential'|'availability'|'session')=>void}{
  const state={credential:0,availability:0,session:0};
  const token=stubToken({
    credentialSnapshot:()=>state.credential,
    availabilitySnapshot:()=>state.availability,
    sessionSnapshot:()=>state.session,
  });
  return {token,bump:kind=>{state[kind]+=1;}};
}

it('coalesces concurrent identical JSON GETs into one fetch and clones each result',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let resolve!:(response:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const http=new HttpRepository('/api',transport,token);
  const first=http.request('/businesses'),second=http.request('/businesses');
  expect(transport).toHaveBeenCalledTimes(1);
  resolve(Response.json({items:[{id:'a'}]}));
  const [a,b]=await Promise.all([first,second]);
  expect(a).toEqual(b);
  expect(a).not.toBe(b);
  (a as {items:{id:string}[]}).items[0].id='mutated';
  expect((b as {items:{id:string}[]}).items[0].id).toBe('a');
});

it.each(['credential','availability','session'] as const)('does not coalesce when the %s snapshot changes between callers',async kind=>{
  const {token,bump}=mutableToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const http=new HttpRepository('/api',transport,token);
  const first=http.request('/businesses');
  bump(kind);
  const second=http.request('/businesses');
  const outcomes=await Promise.allSettled([first,second]);
  expect(transport).toHaveBeenCalledTimes(2);
  if(kind==='availability'){
    // The first caller's captured epoch is stale once availability moves; only it rejects.
    expect(outcomes[0].status).toBe('rejected');
    if(outcomes[0].status==='rejected')expect(outcomes[0].reason).toMatchObject({code:'permission'});
    expect(outcomes[1].status).toBe('fulfilled');
  }else{
    expect(outcomes.every(outcome=>outcome.status==='fulfilled')).toBe(true);
  }
});

it('never coalesces POST bodies or blob responses',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const http=new HttpRepository('/api',transport,token);
  await Promise.all([http.request('/x','POST',{}),http.request('/x','POST',{})]);
  expect(transport).toHaveBeenCalledTimes(2);
  await Promise.all([
    http.request('/x','GET',undefined,'blob'),
    http.request('/x','GET',undefined,'blob'),
  ]);
  expect(transport).toHaveBeenCalledTimes(4);
});

it('never coalesces sendEventSpecimen calls',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const http=new HttpRepository('/api',transport,token);
  const runId='a6a00000-0000-4000-8000-000000000001';
  const specimen={body:'{}',timestamp:'1700000000',signature:'a'.repeat(64)};
  await Promise.all([
    http.sendEventSpecimen(runId,specimen.body,specimen.timestamp,specimen.signature),
    http.sendEventSpecimen(runId,specimen.body,specimen.timestamp,specimen.signature),
  ]);
  expect(transport).toHaveBeenCalledTimes(2);
});

it('fetches again once the shared request has settled',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({n:1}));
  const http=new HttpRepository('/api',transport,token);
  await http.request('/x');
  await http.request('/x');
  expect(transport).toHaveBeenCalledTimes(2);
});

it('rejects only the caller whose own signal aborts',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let resolve!:(response:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const http=new HttpRepository('/api',transport,token);
  const controller=new AbortController();
  const aborted=http.request('/x','GET',undefined,'json',controller.signal);
  const survivor=http.request('/x');
  controller.abort();
  await expect(aborted).rejects.toMatchObject({code:'network'});
  resolve(Response.json({ok:true}));
  await expect(survivor).resolves.toEqual({ok:true});
  expect(transport).toHaveBeenCalledTimes(1);
});

it('invalidates the session once for a coalesced 401',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const invalidate=vi.spyOn(token,'invalidate');
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>new Response(null,{status:401}));
  const http=new HttpRepository('/api',transport,token);
  const results=await Promise.allSettled([http.request('/x'),http.request('/x')]);
  expect(transport).toHaveBeenCalledTimes(1);
  expect(results.every(result=>result.status==='rejected')).toBe(true);
  expect(invalidate).toHaveBeenCalledTimes(1);
  expect(token.read()).toBe('');
});
