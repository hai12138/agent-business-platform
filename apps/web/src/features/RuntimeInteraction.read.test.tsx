import {beforeEach,expect,it,vi} from 'vitest';
import {DataError,HttpResponseError} from '../data/contracts';
import {useRuntimeRead} from './RuntimeInteraction';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],generation:1,epoch:0,credential:1,available:true,check:vi.fn<()=>boolean>()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
 useState:(initial:unknown)=>{const index=h.cursor++;if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];},
 useRef:(initial:unknown)=>{const index=h.cursor++;if(!(index in h.slots))h.slots[index]={current:initial};return h.slots[index];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{const index=h.cursor++,old=h.slots[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>value!==old[i])){h.slots[index]=deps;h.effects.push(effect);}},
 useCallback:(callback:unknown,deps:unknown[])=>{const index=h.cursor++,old=h.slots[index] as {deps:unknown[];callback:unknown}|undefined;if(!old||deps.some((value,i)=>value!==old.deps[i]))h.slots[index]={deps,callback};return (h.slots[index] as {callback:unknown}).callback;},
 useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('../data/access',async original=>({...await original<typeof import('../data/access')>(),accessToken:{subscribe:vi.fn(),snapshot:()=>h.generation,availabilitySnapshot:()=>h.epoch,credentialSnapshot:()=>h.credential,checkAvailability:()=>h.check(),isAvailable:()=>h.available}}));
function readState(read:()=>Promise<string>){h.cursor=0;h.effects=[];return useRuntimeRead(read);}
async function settle(){for(let turn=0;turn<8;turn++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.generation=1;h.epoch=0;h.credential=1;h.available=true;h.check.mockReset().mockImplementation(()=>h.available);});
it.each(['synchronous','asynchronous'])('converts %s read errors into retryable state',async kind=>{
 const read=vi.fn<()=>Promise<string>>(()=>{if(kind==='synchronous')throw new Error('invalid resource');return Promise.reject(new Error('invalid resource'));});
 expect(readState(read).loading).toBe(true);expect(()=>h.effects[0]()).not.toThrow();await settle();
 const failed=readState(read);expect(failed).toMatchObject({loading:false,error:'invalid resource'});expect(failed.data).toBeUndefined();
 read.mockResolvedValue('verified result');failed.reload();expect(readState(read).loading).toBe(true);h.effects[0]();await settle();expect(readState(read)).toMatchObject({loading:false,data:'verified result'});
});
it('discards old failure state after identity replacement and cleanup',async()=>{
 const read=()=>{throw new Error('old failure');};readState(read);const cleanup=h.effects[0]();cleanup?.();h.generation++;await settle();
 expect(readState(read)).toMatchObject({loading:true,data:undefined,error:undefined});
});
it('does not expose old success while a replacement read is pending',async()=>{
 const first=async()=>'old result';readState(first);h.effects[0]();await settle();expect(readState(first).data).toBe('old result');
 const replacement=()=>new Promise<string>(()=>{});expect(readState(replacement)).toMatchObject({loading:true,data:undefined,error:undefined});
});

function pause(){h.available=false;h.epoch++;}
function recover(){h.available=true;h.epoch++;h.credential++;}
function deferred(){let resolve!:(value:string)=>void,reject!:(reason:unknown)=>void;const promise=new Promise<string>((yes,no)=>{resolve=yes;reject=no;});void promise.catch(()=>undefined);return {promise,resolve,reject};}
async function run(read:()=>Promise<string>){readState(read);for(const effect of h.effects)effect();await settle();return readState(read);}
it('retains loaded data on loss and the first recovery frame, then replaces it without a loading reset',async()=>{
 const pending=deferred(),read=vi.fn<()=>Promise<string>>().mockResolvedValueOnce('loaded').mockReturnValue(pending.promise);
 await run(read);const oldReload=readState(read).reload;pause();expect(await run(read)).toMatchObject({data:'loaded',loading:false});expect(read).toHaveBeenCalledTimes(1);
 oldReload();recover();expect(readState(read)).toMatchObject({data:'loaded',loading:false});for(const effect of h.effects)effect();await settle();expect(read).toHaveBeenCalledTimes(2);
 oldReload();expect(readState(read).data).toBe('loaded');pending.resolve('recovered');await settle();expect(readState(read)).toMatchObject({data:'recovered',loading:false});
});
it('keeps the available tokenless preview seam and does not reread on healthy credential rotation',async()=>{
 const read=vi.fn(async()=>'preview');await run(read);h.credential++;expect(await run(read)).toMatchObject({data:'preview',loading:false});expect(read).toHaveBeenCalledOnce();
});
it('does not dispatch a queued read after loss or start one while unavailable',async()=>{
 const read=vi.fn(async()=>'late');readState(read);h.effects[0]();pause();await settle();expect(read).not.toHaveBeenCalled();expect(await run(read).then(s=>s.loading)).toBe(false);expect(read).not.toHaveBeenCalled();
});
it.each(['resolve','reject'] as const)('isolates a late %s across loss and recovery even before effect cleanup',async outcome=>{
 const pending=deferred(),read=vi.fn<()=>Promise<string>>().mockReturnValueOnce(pending.promise).mockResolvedValue('current');readState(read);h.effects[0]();await settle();pause();recover();
 if(outcome==='resolve')pending.resolve('old');else pending.reject(new Error('old'));await settle();expect(readState(read)).toMatchObject({loading:true,data:undefined,error:undefined});
 for(const effect of h.effects)effect();await settle();expect(readState(read).data).toBe('current');
});
it('fences old scope callbacks through a target ABA before passive cleanup',async()=>{
 const pending=deferred(),first=()=>pending.promise,other=async()=>'other';readState(first);h.effects[0]();await settle();const oldReload=readState(first).reload;
 readState(other);readState(first);oldReload();pending.resolve('old A');await settle();expect(readState(first)).toMatchObject({data:undefined,error:undefined,loading:true});
});
it.each(['dispatch','result','reload'] as const)('rechecks ownership after synchronous availability notification at %s',async stage=>{
 const pending=deferred(),read=vi.fn<()=>Promise<string>>(()=>pending.promise);readState(read);const effect=h.effects[0];
 if(stage!=='dispatch'){effect();await settle();}
 const reload=readState(read).reload,notify=vi.fn(()=>{h.generation++;return true;});h.check.mockImplementationOnce(notify);
 if(stage==='reload')reload();else if(stage==='result'){pending.resolve('obsolete');await settle();}else{effect();await settle();}
 expect(notify).toHaveBeenCalledOnce();expect(h.generation).toBe(2);expect(readState(read)).toMatchObject({data:undefined,error:undefined,loading:true});if(stage==='dispatch')expect(read).not.toHaveBeenCalled();
});
it('does not let an old reload erase recovered inputs or a changed scope',async()=>{
 const read=vi.fn(async()=>'retained');await run(read);const oldReload=readState(read).reload;pause();recover();await run(read);oldReload();expect(readState(read)).toMatchObject({data:'retained',loading:false});
 const currentReload=readState(read).reload;currentReload();expect(readState(read).loading).toBe(true);
});
it.each([
 ['network',new DataError('network','连接失败'),true],['503',new HttpResponseError(503,'validation','服务暂不可用'),true],
 ['500',new HttpResponseError(500,'validation','服务暂不可用'),true],['403',new HttpResponseError(403,'permission','没有权限'),false],
 ['404',new HttpResponseError(404,'not_found','资源不存在'),false],['permission',new DataError('permission','没有权限'),false],
 ['validation',new DataError('validation','输入无效'),false],['conflict',new DataError('conflict','修订已变化'),false],['unknown',new Error('未知故障'),false],
] as const)('classifies recovery %s without broad permission or unknown-error retention',async(_label,error,retained)=>{
 const read=vi.fn(async()=>'loaded');await run(read);pause();await run(read);recover();read.mockRejectedValue(error);const state=await run(read);
 expect(state.loading).toBe(false);expect(state.data).toBe(retained?'loaded':undefined);expect(state.error).toBe(retained?undefined:error.message);expect(state.backgroundError).toEqual(retained?expect.any(String):undefined);expect(read).toHaveBeenCalledTimes(2);
});
it.each([401,403,'permission'] as const)('retains only a real old 401 during recovery (%s)',async status=>{
 const pending=deferred(),read=vi.fn<()=>Promise<string>>().mockResolvedValueOnce('loaded').mockReturnValue(pending.promise);await run(read);pause();await run(read);recover();await run(read);h.credential++;
 pending.reject(status==='permission'?new DataError('permission','没有权限'):new HttpResponseError(status,'permission','没有权限'));await settle();const state=readState(read);
 expect(state.data).toBe(status===401?'loaded':undefined);expect(state.error).toBe(status===401?undefined:'没有权限');expect(state.backgroundError).toEqual(status===401?expect.stringContaining('凭证已更新'):undefined);expect(read).toHaveBeenCalledTimes(2);
});
it.each(['initial','manual'] as const)('keeps %s network failures on the original explicit error path',async kind=>{
 const read=vi.fn(async()=>'loaded');if(kind==='manual'){await run(read);readState(read).reload();}read.mockRejectedValue(new DataError('network','连接失败'));const state=await run(read);expect(state).toMatchObject({error:'连接失败',loading:false});expect(state.data).toBeUndefined();
});
