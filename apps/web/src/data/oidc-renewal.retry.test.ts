import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { AccessService,MemoryAccessToken,type AccessSession } from './access';
import { OidcRenewal } from './oidc-renewal';

const human:AccessSession={subject_id:'e58e07e9-3097-4526-a888-1eccd6e6c406',subject_type:'human',policy_version:2};
const cleanups:OidcRenewal[]=[];
type Mode=(attempt:number,at:number)=>Response|Error;
function fixture(lifetime=60,mode:Mode=()=>new Error('synthetic offline')){
  const token=new MemoryAccessToken();token.accept('original',lifetime);
  const attempts:{at:number;refresh:string}[]=[];let count=0;
  const transport=vi.fn<typeof fetch>(async(input,init)=>{
    if(!String(input).endsWith('/token'))return Response.json(human);
    attempts.push({at:Date.now(),refresh:String((init?.body as URLSearchParams).get('refresh_token'))});
    const answer=mode(attempts.length,Date.now());if(answer instanceof Error)throw answer;return answer;
  });
  const renewal=new OidcRenewal({issuer:'https://identity.example/realms/company',clientId:'web',current:()=>true},new AccessService('/api',transport,token),transport);
  renewal.start(human,'initial-refresh',Date.now()+lifetime*1000);cleanups.push(renewal);
  return {token,transport,renewal,attempts,issue:()=>Response.json({access_token:'candidate-'+(++count),refresh_token:'initial-refresh',token_type:'Bearer',expires_in:lifetime})};
}
beforeEach(()=>vi.useFakeTimers({now:0}));
afterEach(()=>{for(const renewal of cleanups.splice(0))renewal.cancel();vi.useRealTimers();});

it('renews 60 s before expiry for a 300 s token',async()=>{
  const f=fixture(300);await vi.advanceTimersByTimeAsync(239999);expect(f.attempts).toHaveLength(0);
  await vi.advanceTimersByTimeAsync(1);expect(f.attempts.map(item=>item.at)).toEqual([240000]);
});
it('keeps the session after a transport failure and the retry uses the same refresh token',async()=>{
  const f:ReturnType<typeof fixture>=fixture(60,attempt=>attempt===1?new Error('synthetic offline'):f.issue());
  await vi.advanceTimersByTimeAsync(48000);
  expect(f.token.read()).toBe('original');expect(f.token.unavailableSnapshot()).toBe(false);
  await vi.advanceTimersByTimeAsync(2000);
  expect(f.attempts.map(item=>[item.at,item.refresh])).toEqual([[48000,'initial-refresh'],[50000,'initial-refresh']]);
  expect(f.token.read()).toBe('candidate-1');
});
it('keeps retrying after the access token has expired and recovers the token when it succeeds',async()=>{
  const f:ReturnType<typeof fixture>=fixture(60,(_attempt,at)=>at<70000?new Error('synthetic offline'):f.issue());
  const identity=f.token.sessionSnapshot();
  await vi.advanceTimersByTimeAsync(64000);
  expect(f.token.read()).toBe('');expect(f.token.unavailableSnapshot()).toBe(false);expect(f.token.sessionSnapshot()).toBe(identity);
  await vi.advanceTimersByTimeAsync(20000);
  expect(f.attempts.at(-1)).toEqual({at:80000,refresh:'initial-refresh'});
  expect(f.token.read()).toBe('candidate-1');expect(f.token.sessionSnapshot()).toBe(identity);expect(f.token.unavailableSnapshot()).toBe(false);
});
it('retries 2 s, 5 s, 10 s, then every 15 s from each failure',async()=>{
  const f=fixture();await vi.advanceTimersByTimeAsync(48000+2000+5000+10000+15000+15000+1);
  expect(f.attempts.map(item=>item.at)).toEqual([48000,50000,55000,65000,80000,95000]);
});
it.each([503,500,429])('retries after HTTP %i',async status=>{
  const f:ReturnType<typeof fixture>=fixture(60,attempt=>attempt===1?new Response(null,{status}):f.issue());
  await vi.advanceTimersByTimeAsync(48000+2000);
  expect(f.attempts).toHaveLength(2);expect(f.token.read()).toBe('candidate-1');
});
it.each([400,401,403])('ends the session at once on HTTP %i invalid_grant',async status=>{
  const f=fixture(60,()=>new Response(JSON.stringify({error:'invalid_grant'}),{status}));
  await vi.advanceTimersByTimeAsync(48000);
  expect(f.token.unavailableSnapshot()).toBe(true);expect(vi.getTimerCount()).toBe(0);
  await vi.advanceTimersByTimeAsync(60000);expect(f.attempts).toHaveLength(1);
});
it('ends the session when the retries would run past 30 minutes after the first failure',async()=>{
  const f=fixture();await vi.advanceTimersByTimeAsync(48000+30*60000-31000);
  expect(f.token.unavailableSnapshot()).toBe(false);
  await vi.advanceTimersByTimeAsync(31000);
  expect(f.token.unavailableSnapshot()).toBe(true);expect(vi.getTimerCount()).toBe(0);
  const calls=f.attempts.length;expect(f.attempts.at(-1)!.at-48000).toBeLessThanOrEqual(30*60000);
  await vi.advanceTimersByTimeAsync(120000);expect(f.attempts).toHaveLength(calls);
});
it('a success resets the retry schedule',async()=>{
  const f:ReturnType<typeof fixture>=fixture(60,attempt=>attempt===1||attempt===3?new Error('synthetic offline'):f.issue());
  await vi.advanceTimersByTimeAsync(50000); // fail at 48 s, succeed at 50 s
  expect(f.token.read()).toBe('candidate-1');
  await vi.advanceTimersByTimeAsync(48000); // next renewal at 98 s fails again
  await vi.advanceTimersByTimeAsync(2000);
  expect(f.attempts.map(item=>item.at)).toEqual([48000,50000,98000,100000]);
});
it.each(['cancel','replace'])('stops retrying after %s during a pending retry',async kind=>{
  const f=fixture();await vi.advanceTimersByTimeAsync(48000);expect(f.attempts).toHaveLength(1);expect(vi.getTimerCount()).toBe(1);
  if(kind==='cancel')f.renewal.cancel();else f.token.accept('replacement',60);
  expect(vi.getTimerCount()).toBe(0);await vi.advanceTimersByTimeAsync(120000);expect(f.attempts).toHaveLength(1);
});
it('a due retry also runs on a focus or visibility wake',async()=>{
  const f=fixture();await vi.advanceTimersByTimeAsync(48000);expect(f.attempts).toHaveLength(1);
  await f.renewal.wake();expect(f.attempts).toHaveLength(1); // not due yet
  vi.setSystemTime(51000);await f.renewal.wake();expect(f.attempts.map(item=>item.at)).toEqual([48000,51000]);
});
