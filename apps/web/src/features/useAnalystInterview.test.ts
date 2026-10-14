import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError, HttpResponseError} from '../data/contracts';
import {ConfiguredAnalystClient} from '../data/model-execution';
import type {MetadataRecord, ModelConfiguration} from '../data/model-governance';
import {initialModelConfiguration} from './model-provider-presets';
import {useAnalystInterview} from './useAnalystInterview';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0,
  effects: [] as (() => void | (() => void))[], cleanups: [] as (() => void)[],
  request: vi.fn(), get: vi.fn(),
  analyst: {start:vi.fn(), send:vi.fn(), messages:vi.fn(), turn:vi.fn(), readiness:vi.fn(), resources:vi.fn()},
}));
vi.mock('react', async original => ({...await original<typeof import('react')>(),
  useState:(initial:unknown) => {const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
  useRef:(initial:unknown) => {const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useEffect:(effect:()=>void|(()=>void), deps:unknown[]) => {const i=h.cursor++;const prior=h.slots[i] as unknown[]|undefined;if(!prior||deps.some((value,index)=>!Object.is(value,prior[index]))){h.slots[i]=deps;h.effects.push(effect);}},
  useSyncExternalStore:(_subscribe:unknown, snapshot:()=>number) => snapshot(),
}));
vi.mock('../data/service', () => ({platform:{http:{request:h.request},modeFor:()=> 'api',get:h.get}}));
vi.mock('../data/analyst-workspace', () => ({createAnalystWorkspace:()=>h.analyst,analystDraftDefinition:vi.fn()}));
vi.mock('../ui/router', () => ({useLocation:()=>window.location.pathname+window.location.search,navigate:(path:string)=>{window.location.href=new URL(path,window.location.origin).href;}}));
const id=(n:number)=>'a8870000-0000-4000-8000-'+String(n).padStart(12,'0');
const row={id:id(1),revision:2,selected_revision:2,disabled:false,configuration:initialModelConfiguration()} as MetadataRecord<ModelConfiguration>;
const credential={registry_id:row.id,registry_revision:2,credential_reference:`credential://encrypted/${id(90)}/${id(10)}`,generation:id(10),owner_id:id(90),status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'provider'};
const stamp='2026-10-14T00:00:00Z';
const q={registry_id:row.id,registry_revision:2,credential,test:{id:id(60),registry_id:row.id,registry_revision:2,credential_generation:id(10),status:'passed',evidence_kind:'real_provider',code:null,attempt_count:1,created_at:stamp,completed_at:stamp,provider_completion_id:id(60)},runtime_eligible:true,evidence_kind:'real_provider',diagnostic_code:null,runtime_blocker:null};
let sequence=100;
function render(){h.cursor=0;return useAnalystInterview();}
async function flush(){for(let i=0;i<30;i++)await Promise.resolve();}
async function mount(){render();for(const effect of h.effects.splice(0)){const cleanup=effect();if(cleanup)h.cleanups.push(cleanup);}await flush();render();for(const effect of h.effects.splice(0)){const cleanup=effect();if(cleanup)h.cleanups.push(cleanup);}await flush();return render();}
beforeEach(()=>{
  h.slots=[];h.effects=[];h.cleanups=[];h.cursor=0;vi.clearAllMocks();
  accessToken.clear();accessToken.accept('synthetic-analyst-hook',600);
  vi.stubGlobal('window',{location:new URL('https://app.invalid/businesses/new?model='+row.id)});
  vi.spyOn(ConfiguredAnalystClient.prototype,'models').mockResolvedValue([row]);
  const conversation={id:id(++sequence),owner_id:id(90),business_id:id(21),status:'active',revision:1};
  const turn={id:id(++sequence),conversation_id:conversation.id,owner_id:id(90),business_id:id(21),status:'accepted'};
  h.request.mockImplementation(async (_path:string,method?:string)=>method==='POST'?{conversation_id:conversation.id,turn_id:turn.id}:q);
  h.analyst.start.mockResolvedValue(conversation);h.analyst.send.mockResolvedValue(turn);
  h.analyst.messages.mockResolvedValue([]);h.analyst.turn.mockResolvedValue({...turn,status:'failed'});
  h.analyst.readiness.mockResolvedValue({facts:[]});h.analyst.resources.mockResolvedValue({candidates:[]});
  h.get.mockResolvedValue({id:id(21),module:'businesses',revision:1,name:'Synthetic business',fields:{},links:[]});
});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
it.each([['models',401],['models',403],['qualification',401],['qualification',403],['invoke',401],['invoke',403]] as const)('preserves %s HTTP %s without raw error details or a retry',async(stage,status)=>{
  const error=new HttpResponseError(status,'permission','UNTRUSTED_RESPONSE_DETAIL');
  if(stage==='models')vi.mocked(ConfiguredAnalystClient.prototype.models).mockRejectedValue(error);
  if(stage==='qualification')h.request.mockRejectedValue(error);
  if(stage==='invoke')h.request.mockImplementation(async (_path:string,method?:string)=>{if(method==='POST')throw error;return q;});
  let state=await mount();
  if(stage==='invoke'){expect(await state.send('Synthetic business','Synthetic requirement')).toBe(true);state=render();}
  const message=stage==='invoke'?state.error:state.modelError;
  expect(message).toContain('（'+status+'）');
  expect(message).not.toContain('UNTRUSTED_RESPONSE_DETAIL');
  expect(message).not.toContain('尚未确认模型调用结果');
  if(stage==='invoke'){
    expect(state.dispatchIssue).toBe(true);
    await state.readAnalysis();
    expect(render().turn?.status).toBe('failed');
    expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  }else expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['network', 'HTTP 503'])('retains an uncertain %s invocation and only reads recovery without resending the accepted turn',async fault=>{
  h.request.mockImplementation(async (_path:string,method?:string)=>{if(method==='POST')throw fault==='network'?new DataError('network','Synthetic response loss'):new HttpResponseError(503,'network','UNTRUSTED_RESPONSE_DETAIL');return q;});
  let state=await mount();expect(await state.send('Synthetic business','Synthetic requirement')).toBe(true);state=render();
  expect(state.error).toContain('尚未确认模型调用结果');expect(state.error).not.toContain('UNTRUSTED_RESPONSE_DETAIL');if(fault==='HTTP 503')expect(state.error).toContain('HTTP 503');expect(state.dispatchIssue).toBe(true);
  await state.send('Synthetic business','Synthetic requirement');state=render();
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  await state.readAnalysis();
  expect(h.analyst.turn).toHaveBeenCalledOnce();expect(render().turn?.status).toBe('failed');
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
