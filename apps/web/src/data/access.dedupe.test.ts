import { expect,it,vi } from 'vitest';
import { AccessService, MemoryAccessToken } from './access';

const subject='e58e07e9-3097-4526-a888-1eccd6e6c406';
const sessionBody={subject_id:subject,subject_type:'human',policy_version:4};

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

it('coalesces concurrent session reads into one fetch',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  let resolve!:(response:Response)=>void;
  const transport=vi.fn<typeof fetch>().mockReturnValue(new Promise(done=>{resolve=done;}));
  const access=new AccessService('/api',transport,token);
  const first=access.session(),second=access.session();
  expect(transport).toHaveBeenCalledTimes(1);
  resolve(Response.json(sessionBody));
  await expect(Promise.all([first,second])).resolves.toEqual([
    {subject_id:subject,subject_type:'human',policy_version:4},
    {subject_id:subject,subject_type:'human',policy_version:4},
  ]);
});

it('returns deeply equal but distinct request results',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({rows:[{id:'a'}]}));
  const access=new AccessService('/api',transport,token);
  const [a,b]=await Promise.all([access.request('/catalog'),access.request('/catalog')]) as [{rows:{id:string}[]},{rows:{id:string}[]}];
  expect(transport).toHaveBeenCalledTimes(1);
  expect(a).toEqual(b);
  expect(a).not.toBe(b);
  a.rows[0].id='mutated';
  expect(b.rows[0].id).toBe('a');
});

it.each(['credential','availability','session'] as const)('does not coalesce when the %s snapshot changes between callers',async kind=>{
  const {token,bump}=mutableToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const access=new AccessService('/api',transport,token);
  const first=access.request('/catalog');
  bump(kind);
  const second=access.request('/catalog');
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

it('never coalesces non-GET requests',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const access=new AccessService('/api',transport,token);
  await Promise.all([access.request('/decisions','POST',{}),access.request('/decisions','POST',{})]);
  expect(transport).toHaveBeenCalledTimes(2);
});

it('fetches again once the shared request has settled',async()=>{
  const token=stubToken();
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>Response.json({ok:true}));
  const access=new AccessService('/api',transport,token);
  await access.request('/catalog');
  await access.request('/catalog');
  expect(transport).toHaveBeenCalledTimes(2);
});

it('invalidates the session once for a coalesced 401',async()=>{
  const token=new MemoryAccessToken();token.accept('synthetic',60);
  const invalidate=vi.spyOn(token,'invalidate');
  const transport=vi.fn<typeof fetch>().mockImplementation(async()=>new Response(null,{status:401}));
  const access=new AccessService('/api',transport,token);
  const results=await Promise.allSettled([access.session(),access.session()]);
  expect(transport).toHaveBeenCalledTimes(1);
  expect(results.every(result=>result.status==='rejected')).toBe(true);
  expect(invalidate).toHaveBeenCalledTimes(1);
  expect(token.read()).toBe('');
});
