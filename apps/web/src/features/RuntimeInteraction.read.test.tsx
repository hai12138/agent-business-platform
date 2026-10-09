import {beforeEach,expect,it,vi} from 'vitest';
import {useRuntimeRead} from './RuntimeInteraction';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],generation:1}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
 useState:(initial:unknown)=>{const index=h.cursor++;if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];},
 useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);},useCallback:(callback:unknown)=>callback,
 useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('../data/access',async original=>({...await original<typeof import('../data/access')>(),accessToken:{subscribe:vi.fn(),snapshot:()=>h.generation}}));
function readState(read:()=>Promise<string>){h.cursor=0;h.effects=[];return useRuntimeRead(read);}
async function settle(){for(let turn=0;turn<8;turn++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.generation=1;});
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
