import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError, HttpResponseError} from '../data/contracts';
import {HttpRepository} from '../data/http';
import {ConfiguredAnalystClient} from '../data/model-execution';
import type {MetadataRecord, ModelConfiguration} from '../data/model-governance';
import {initialModelConfiguration} from './model-provider-presets';
import {analystDraftDefinition} from '../data/analyst-workspace';
import {useAnalystInterview} from './useAnalystInterview';
import {useAnalystQuestions} from './useAnalystQuestions';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, clock:0,
  effects: [] as (() => void | (() => void))[], cleanups: [] as (() => void)[],
  request: vi.fn(), get: vi.fn(),
  analyst: {start:vi.fn(), get:vi.fn(), send:vi.fn(), messages:vi.fn(), turn:vi.fn(), executionStatus:vi.fn(), proposal:vi.fn(), confirm:vi.fn(), reject:vi.fn(), bind:vi.fn(), cancel:vi.fn(), readiness:vi.fn(), resources:vi.fn()},
}));
vi.mock('../data/access',async original=>{const actual=await original<typeof import('../data/access')>();return {...actual,accessToken:new actual.MemoryAccessToken(()=>h.clock)};});
vi.mock('react', async original => ({...await original<typeof import('react')>(),
  useState:(initial:unknown) => {const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},
  useRef:(initial:unknown) => {const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
  useEffect:(effect:()=>void|(()=>void), deps:unknown[]) => {const i=h.cursor++;const prior=h.slots[i] as unknown[]|undefined;if(!prior||deps.some((value,index)=>!Object.is(value,prior[index]))){h.slots[i]=deps;h.effects.push(()=>{h.cleanups[i]?.();const cleanup=effect();h.cleanups[i]=cleanup??(()=>undefined);});}},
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
  h.clock=0;h.slots=[];h.effects=[];h.cleanups=[];h.cursor=0;vi.clearAllMocks();
  accessToken.clear();accessToken.accept('synthetic-analyst-hook',600);
  vi.stubGlobal('window',{location:new URL('https://app.invalid/businesses/new?model='+row.id)});
  vi.spyOn(ConfiguredAnalystClient.prototype,'models').mockResolvedValue([row]);
  const conversation={id:id(++sequence),owner_id:id(90),business_id:id(21),status:'active',revision:1};
  const turn={id:id(++sequence),conversation_id:conversation.id,owner_id:id(90),business_id:id(21),status:'accepted',job:null};
  h.request.mockImplementation(async (_path:string,method?:string)=>method==='POST'?{conversation_id:conversation.id,turn_id:turn.id}:q);
  h.analyst.start.mockResolvedValue(conversation);h.analyst.get.mockResolvedValue(conversation);h.analyst.send.mockResolvedValue(turn);
  h.analyst.messages.mockResolvedValue([]);h.analyst.turn.mockResolvedValue({...turn,status:'failed'});
  h.analyst.executionStatus.mockImplementation(async(_conversation,retained)=>({conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state:'pending',diagnostic_code:null,completed_at:null}));
  h.analyst.readiness.mockResolvedValue({facts:[]});h.analyst.resources.mockResolvedValue({candidates:[]});
  h.get.mockResolvedValue({id:id(21),module:'businesses',revision:1,name:'Synthetic business',fields:{},links:[]});
});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.useRealTimers();vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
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
  expect(state.error).toContain('尚未确认模型调用结果');expect(state.error).not.toContain('UNTRUSTED_RESPONSE_DETAIL');if(fault==='HTTP 503')expect(state.error).toContain('状态码：503');expect(state.dispatchIssue).toBe(true);
  await state.send('Synthetic business','Synthetic requirement');state=render();
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
  await state.readAnalysis();
  expect(h.analyst.turn).toHaveBeenCalledOnce();expect(render().turn?.status).toBe('failed');
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});

async function effects(){for(const effect of h.effects.splice(0))effect();await flush();}
async function reopen(status='accepted'){
  const conversation=await h.analyst.get(),turn=await h.analyst.send();
  window.location.href='https://app.invalid/businesses/new?analyst='+conversation.id+'&model='+row.id;
  h.analyst.messages.mockResolvedValue([{id:id(500),role:'user',turn_id:turn.id,text:'第一段\n\n第二段'}]);
  h.analyst.turn.mockResolvedValue({...turn,status});
  return mount();
}
it.each(['accepted','generating'])('restores %s without invoking and prevents a second concurrent message',async status=>{
  const state=await reopen(status);
  expect(state.turn?.status).toBe(status);expect(state.waiting).toBe(true);expect(state.sendBlocked).toBe(true);
  expect(state.messages[0].text).toBe('第一段\n\n第二段');
  const sends=h.analyst.send.mock.calls.length;
  expect(await state.send('New','Must not send concurrently')).toBe(false);
  expect(h.analyst.send.mock.calls).toHaveLength(sends);
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
  expect(state.canContinue).toBe(status==='accepted');
});
it('keeps normal 202 pending, disables a fresh continuation and never sends on polling',async()=>{
  let state=await mount();await state.send('Synthetic','Natural description');state=render();
  expect(state.turn?.status).toBe('accepted');expect(state.canContinue).toBe(false);
  expect(state.sendBlocked).toBe(true);expect(await state.send('Synthetic','second')).toBe(false);
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('recovers a polling network error with a manual GET while preserving the generating state',async()=>{
  vi.useFakeTimers();await reopen('generating');await effects();
  h.analyst.turn.mockRejectedValueOnce(new DataError('network','读取失败'));
  await vi.advanceTimersByTimeAsync(300);let state=render();await effects();
  expect(state.readIssue).toBe(true);expect(state.sendBlocked).toBe(true);expect(state.error).toBe('读取失败');
  await state.readAnalysis();state=render();expect(state.readIssue).toBe(false);expect(state.turn?.status).toBe('generating');
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('shows questions then accepts a natural follow-up in the same retained conversation',async()=>{
  let state=await reopen('questions');expect(state.sendBlocked).toBe(false);
  const conversation=state.conversation;
  expect(await state.send('Synthetic','我补充第二点，保留上一轮上下文。')).toBe(true);
  state=render();expect(state.conversation?.id).toBe(conversation?.id);
  expect(h.analyst.start).not.toHaveBeenCalled();
  expect(h.analyst.send).toHaveBeenLastCalledWith(conversation,1,'我补充第二点，保留上一轮上下文。',expect.any(String));
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('clears retained dialogue immediately on account change and rejects a late old read',async()=>{
  let state=await reopen('questions');expect(state.messages).toHaveLength(1);
  accessToken.clear();accessToken.accept('synthetic-next-owner',600);
  h.analyst.get.mockRejectedValue(new HttpResponseError(403,'permission','UNTRUSTED'));
  state=render();expect(state.messages).toHaveLength(0);expect(state.draft).toBeUndefined();await effects();state=render();await effects();
  expect(state.messages).toHaveLength(0);expect(state.error).toContain('（403）');
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('ignores restore results from a route that is no longer current',async()=>{
  const old=await h.analyst.get();let resolve!:(value:unknown)=>void;
  h.analyst.get.mockReturnValue(new Promise(done=>{resolve=done;}));
  window.location.href='https://app.invalid/businesses/new?analyst='+old.id;
  render();void effects();await flush();
  window.location.href='https://app.invalid/businesses';resolve(old);await flush();
  expect(render().messages).toHaveLength(0);expect(render().conversation).toBeUndefined();
  expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});

it('does not let a late send from route A release route B submission or report success',async()=>{
 let state=await mount();let finishA!:()=>void,finishB!:()=>void;
 const invoke=vi.spyOn(ConfiguredAnalystClient.prototype,'invoke');
 invoke.mockImplementationOnce(()=>new Promise<void>(resolve=>{finishA=resolve;})).mockImplementationOnce(()=>new Promise<void>(resolve=>{finishB=resolve;}));
 const a=state.send('Synthetic A','First description');await flush();render();await effects();
 const bConversation={...(await h.analyst.get()),id:id(900)};
 const bTurn={...(await h.analyst.send()),id:id(901),conversation_id:bConversation.id,status:'questions'};
 h.analyst.get.mockResolvedValue(bConversation);h.analyst.messages.mockResolvedValue([{id:id(902),role:'user',turn_id:bTurn.id,text:'Second context'}]);h.analyst.turn.mockResolvedValue(bTurn);
 h.analyst.send.mockResolvedValue({...bTurn,id:id(903),status:'accepted'});
 window.location.href='https://app.invalid/businesses/new?analyst='+bConversation.id+'&model='+row.id;
 render();await effects();render();await effects();state=render();
 const b=state.send('Synthetic B','Keep B input');await flush();expect(render().busy).toBe(true);
 finishA();expect(await a).toBe(false);expect(render().busy).toBe(true);
 expect(await render().send('B','Do not overlap B')).toBe(false);expect(invoke).toHaveBeenCalledTimes(2);
 finishB();expect(await b).toBe(true);expect(render().busy).toBe(false);
});

it('invalidates old qualification across A to B to A before any message or invocation POST',async()=>{
 let state=await reopen('questions');const original=state.conversation!;
 const qualification=await new ConfiguredAnalystClient({request:h.request}).qualification(row);
 let finish!:()=>void;
 vi.spyOn(ConfiguredAnalystClient.prototype,'qualification').mockImplementationOnce(()=>new Promise(resolve=>{finish=()=>resolve(qualification);}));
 const sends=h.analyst.send.mock.calls.length;
 const pending=state.send('Synthetic','This old operation must stop');await flush();
 const other={...original,id:id(920)};
 h.analyst.get.mockResolvedValue(other);
 window.location.href='https://app.invalid/businesses/new?analyst='+other.id+'&model='+row.id;
 render();await effects();render();await effects();
 h.analyst.get.mockResolvedValue(original);
 window.location.href='https://app.invalid/businesses/new?analyst='+original.id+'&model='+row.id;
 render();await effects();state=render();await effects();
 expect(state.conversation?.id).toBe(original.id);
 finish();expect(await pending).toBe(false);
 expect(h.analyst.send.mock.calls).toHaveLength(sends);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('keeps archived accepted history read-only without send, continuation, or role binding',async()=>{
 const conversation={...(await h.analyst.get()),status:'archived'};
 h.analyst.get.mockResolvedValue(conversation);
 const state=await reopen('accepted');const sends=h.analyst.send.mock.calls.length;
 expect(state.sendBlocked).toBe(true);expect(state.canContinue).toBe(false);
 expect(await state.send('Archived','Do not send')).toBe(false);
 await state.continueAnalysis();expect(await state.bindRole(id(930),id(931))).toBe(false);
 expect(h.analyst.send.mock.calls).toHaveLength(sends);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('recovers a pre-dispatch continuation read failure but never unlocks an uncertain submitted POST',async()=>{
 let state=await reopen('accepted');
 const continuation=vi.spyOn(ConfiguredAnalystClient.prototype,'continueAccepted').mockRejectedValueOnce(new HttpResponseError(403,'permission','UNTRUSTED'));
 await state.continueAnalysis();state=render();
 expect(state.readIssue).toBe(true);expect(state.dispatchIssue).toBe(false);expect(state.error).toContain('（403）');expect(state.error).not.toContain('UNTRUSTED');
 expect(state.canContinue).toBe(false);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
 await state.readAnalysis();state=render();expect(state.canContinue).toBe(true);
 continuation.mockImplementationOnce(async(_row,_conversation,_turn,_current,onDispatch)=>{onDispatch?.();throw new DataError('network','Synthetic response loss');});
 await state.continueAnalysis();state=render();expect(state.dispatchIssue).toBe(true);expect(state.canContinue).toBe(false);
 await state.readAnalysis();state=render();expect(state.turn?.status).toBe('accepted');expect(state.dispatchIssue).toBe(true);expect(state.canContinue).toBe(false);
 await state.continueAnalysis();expect(continuation).toHaveBeenCalledTimes(2);
});
it('bounds unchanged generating polling and keeps manual recovery read-only without rearming it',async()=>{
 vi.useFakeTimers();await reopen('generating');await effects();
 await vi.advanceTimersByTimeAsync(61000);let state=render();await effects();
 const reads=h.analyst.turn.mock.calls.length;
 expect(reads).toBeLessThanOrEqual(15);expect(state.pollingPaused).toBe(true);expect(state.sendBlocked).toBe(true);
 await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads);
 await state.readAnalysis();state=render();await effects();
 expect(state.turn?.status).toBe('generating');expect(state.pollingPaused).toBe(true);
 const manualReads=h.analyst.turn.mock.calls.length;expect(manualReads).toBe(reads+1);
 await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(manualReads);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('acknowledges each unchanged manual read and rejects duplicate clicks before a render',async()=>{
 vi.useFakeTimers();await reopen('generating');await effects();await vi.advanceTimersByTimeAsync(61000);let state=render();await effects();
 const retained=state.turn;let finish!:(value:unknown)=>void;
 h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));const before=h.analyst.turn.mock.calls.length;
 const first=state.readAnalysis();const duplicate=state.readAnalysis();state=render();
 expect(state.reading).toBe(true);expect(h.analyst.turn).toHaveBeenCalledTimes(before+1);
 finish(retained);await Promise.all([first,duplicate]);state=render();await effects();
 expect(state.reading).toBe(false);expect(state.readFeedback).toMatchObject({sequence:1,message:expect.stringContaining('仍在处理')});
 await state.readAnalysis();state=render();await effects();expect(state.readFeedback?.sequence).toBe(2);expect(state.pollingPaused).toBe(true);expect(state.sendBlocked).toBe(true);
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(610000);expect(h.analyst.turn).toHaveBeenCalledTimes(reads);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each([['unknown','结果未知'],['blocked','调用未完成'],['result_pending','业务结果仍待核实']] as const)('acknowledges the actual %s receipt after manual reading instead of retaining pending feedback',async(execution_state,message)=>{
 const legacy=await h.analyst.send();h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:2,status:'generating'});
 let state=await reopen('generating');
 h.analyst.executionStatus.mockImplementation(async(_conversation,retained)=>({conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state,diagnostic_code:'unknown',completed_at:stamp}));
 await state.readAnalysis();state=render();expect(state.executionStatus?.execution_state).toBe(execution_state);expect(state.readFeedback?.message).toContain(message);expect(state.readFeedback?.message).not.toContain('仍在处理');expect(state.pollingPaused).toBe(true);expect(state.sendBlocked).toBe(true);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('reports manual terminal and finite error feedback without retaining a previous successful read',async()=>{
 let state=await reopen('generating');const turn=state.turn;h.analyst.turn.mockResolvedValue({...turn,status:'questions'});
 await state.readAnalysis();state=render();expect(state.readFeedback).toMatchObject({sequence:1,message:expect.stringContaining('已取得分析问题')});
 h.analyst.turn.mockRejectedValueOnce(new HttpResponseError(503,'network','UNTRUSTED'));
 await state.readAnalysis();state=render();expect(state.reading).toBe(false);expect(state.readFeedback?.sequence).toBe(2);expect(state.readFeedback?.message).toContain('状态码：503');expect(state.readFeedback?.message).not.toContain('UNTRUSTED');expect(state.readFeedback?.message).not.toContain('已取得分析问题');expect(state.readIssue).toBe(true);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('discards late manual feedback and does not release the next route read lock',async()=>{
 let state=await reopen('generating');const oldTurn=state.turn;let first!:(value:unknown)=>void,second!:(value:unknown)=>void;
 h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{first=resolve;}));const pending=state.readAnalysis();render();
 const conversation=await h.analyst.get();h.analyst.get.mockResolvedValue({...conversation,id:id(991)});
 state=await reopen('generating');expect(state.reading).toBe(false);expect(state.readFeedback).toBeUndefined();
 const newTurn=state.turn;h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{second=resolve;}));const next=state.readAnalysis();render();
 first({...oldTurn,status:'questions'});await pending;state=render();expect(state.reading).toBe(true);expect(state.readFeedback).toBeUndefined();expect(state.busy).toBe(true);
 second(newTurn);await next;state=render();expect(state.reading).toBe(false);expect(state.readFeedback?.sequence).toBe(1);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('observes the approved maximum reasoning profile beyond 60 seconds with a finite 600-second budget',async()=>{
 vi.useFakeTimers();h.request.mockResolvedValue({...q,analyst_execution_profile:'business-analyst-max/1'});
 await reopen('generating');await effects();await vi.advanceTimersByTimeAsync(61000);let state=render();await effects();
 expect(state.pollingPaused).toBe(false);expect(state.sendBlocked).toBe(true);
 await vi.advanceTimersByTimeAsync(540000);state=render();await effects();expect(state.pollingPaused).toBe(true);
 const reads=h.analyst.turn.mock.calls.length;expect(reads).toBeLessThanOrEqual(81);await vi.advanceTimersByTimeAsync(610000);expect(h.analyst.turn).toHaveBeenCalledTimes(reads);
 await state.readAnalysis();state=render();await effects();expect(state.pollingPaused).toBe(true);const manual=h.analyst.turn.mock.calls.length;expect(manual).toBe(reads+1);
 await vi.advanceTimersByTimeAsync(610000);expect(h.analyst.turn).toHaveBeenCalledTimes(manual);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('automatically observes a maximum-profile unknown completed after 155 seconds and stops further reads',async()=>{
 vi.useFakeTimers();h.request.mockResolvedValue({...q,analyst_execution_profile:'business-analyst-max/1'});
 const legacy=await h.analyst.send();h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:2,status:'generating'});
 await reopen('generating');await effects();await vi.advanceTimersByTimeAsync(155000);
 h.analyst.executionStatus.mockImplementation(async(_conversation,retained)=>({conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state:'unknown',diagnostic_code:'unknown',completed_at:stamp}));
 await vi.advanceTimersByTimeAsync(10000);const state=render();await effects();expect(state.executionStatus?.execution_state).toBe('unknown');expect(state.pollingPaused).toBe(true);expect(state.sendBlocked).toBe(true);
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(610000);expect(h.analyst.turn).toHaveBeenCalledTimes(reads);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['unknown','blocked','result_pending'] as const)('reads provider %s once and stops automatic polling without unlocking the generating turn',async execution_state=>{
 vi.useFakeTimers();const legacy=await h.analyst.send();
 h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:2,status:'generating'});
 h.analyst.executionStatus.mockImplementation(async(_conversation,retained)=>({conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state,diagnostic_code:execution_state==='unknown'?'timeout':null,completed_at:stamp}));
 await reopen('generating');await effects();await vi.advanceTimersByTimeAsync(1000);const state=render();await effects();
 expect(state.executionStatus?.execution_state).toBe(execution_state);expect(state.pollingPaused).toBe(true);expect(state.sendBlocked).toBe(true);expect(state.canContinue).toBe(false);
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each([409,503])('stops when provider status is HTTP %s and keeps manual recovery to one read',async status=>{
 vi.useFakeTimers();const legacy=await h.analyst.send();h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:2,status:'generating'});
 h.analyst.executionStatus.mockRejectedValueOnce(new HttpResponseError(status,'validation','UNTRUSTED'));
 let state=await reopen('generating');await effects();
 expect(state.readIssue).toBe(true);expect(state.error).toContain(String(status));expect(state.error).not.toContain('UNTRUSTED');
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads);
 await state.readAnalysis();state=render();await effects();expect(state.readIssue).toBe(false);expect(state.pollingPaused).toBe(true);
 await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads+1);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('never locks the composer for a failed turn whose completion is unknown (the turn is over)',async()=>{
 const legacy=await h.analyst.send();h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:3,status:'failed'});
 h.analyst.executionStatus.mockImplementation(async(_conversation,retained)=>({conversation_id:retained.conversation_id,turn_id:retained.id,turn_revision:retained.revision,execution_state:'unknown',diagnostic_code:null,completed_at:stamp}));
 const state=await reopen('failed'),sends=h.analyst.send.mock.calls.length;
 expect(state.executionStatus?.execution_state).toBe('unknown');expect(state.sendBlocked).toBe(false);
 expect(h.analyst.send.mock.calls).toHaveLength(sends);
});
it('does not renew the observation deadline when accepted becomes generating',async()=>{
 vi.useFakeTimers();await reopen('accepted');await effects();await vi.advanceTimersByTimeAsync(45000);
 const accepted=await h.analyst.send();h.analyst.turn.mockResolvedValue({...accepted,status:'generating'});
 await vi.advanceTimersByTimeAsync(8000);render();await effects();await vi.advanceTimersByTimeAsync(8000);
 expect(render().pollingPaused).toBe(true);
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads);
 expect(h.analyst.executionStatus).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('stops at the observation deadline while a read is in flight and ignores its late result',async()=>{
 vi.useFakeTimers();await reopen('generating');await effects();const generating=await h.analyst.send();
 let release!:(value:unknown)=>void;h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{release=resolve;}));
 await vi.advanceTimersByTimeAsync(300);await vi.advanceTimersByTimeAsync(60000);
 expect(render().pollingPaused).toBe(true);const histories=h.analyst.messages.mock.calls.length;
 release({...generating,status:'questions'});await flush();expect(render().turn?.status).toBe('generating');expect(h.analyst.messages.mock.calls).toHaveLength(histories);
});
it('uses an explicit terminal read after the budget without inventing a failure or resending',async()=>{
 vi.useFakeTimers();await reopen('generating');await effects();await vi.advanceTimersByTimeAsync(61000);let state=render();await effects();
 const retained=await h.analyst.send();h.analyst.turn.mockResolvedValue({...retained,status:'questions'});
 await state.readAnalysis();state=render();await effects();expect(state.turn?.status).toBe('questions');expect(state.pollingPaused).toBe(false);expect(state.sendBlocked).toBe(false);
 const reads=h.analyst.turn.mock.calls.length;await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn.mock.calls).toHaveLength(reads);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('discards a late execution-status projection after the account and route have changed',async()=>{
 const legacy=await h.analyst.send();h.analyst.send.mockResolvedValue({...legacy,execution_kind:'provider_execution',revision:2,status:'generating'});
 let release!:(value:unknown)=>void;h.analyst.executionStatus.mockReturnValueOnce(new Promise(resolve=>{release=resolve;}));
 await reopen('generating');
 accessToken.clear();accessToken.accept('synthetic-next-owner',600);window.location.href='https://app.invalid/businesses/new';render();await effects();
 release({conversation_id:legacy.conversation_id,turn_id:legacy.id,turn_revision:2,execution_state:'unknown',diagnostic_code:'timeout',completed_at:stamp});await flush();const state=render();
 expect(state.executionStatus).toBeUndefined();expect(state.turn).toBeUndefined();expect(state.messages).toHaveLength(0);expect(state.pollingPaused).toBe(false);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('requires a fresh unstarted read after an explicit invoke 403 before offering manual continuation',async()=>{
 h.request.mockImplementation(async(_path:string,method?:string)=>{if(method==='POST')throw new HttpResponseError(403,'permission','UNTRUSTED');return q;});
 let state=await mount();expect(await state.send('Synthetic','First description')).toBe(true);state=render();expect(state.dispatchIssue).toBe(true);
 const accepted=await h.analyst.send();h.analyst.turn.mockResolvedValue(accepted);
 await state.readAnalysis();state=render();expect(state.dispatchIssue).toBe(false);expect(state.canContinue).toBe(true);expect(state.sendBlocked).toBe(true);expect(state.inputBlocked).toBe(false);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('starts one bounded observation window only after an explicit continued invocation is accepted',async()=>{
 vi.useFakeTimers();const accepted=await h.analyst.send();let deny=true;
 const fresh={...accepted,request:{expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'synthetic-input',text:'Fictitious description'},input_hash:'a'.repeat(64),message_id:id(951),revision:1,evidence_kind:'test_adapter',questions:[],proposal_id:null,result_hash:null,trace_id:id(952),created_at:stamp,updated_at:stamp};
 h.request.mockImplementation(async(path:string,method?:string)=>{if(method==='POST'){if(deny)throw new HttpResponseError(403,'permission','Denied');return {conversation_id:accepted.conversation_id,turn_id:accepted.id};}return path.startsWith('/analyst-conversations/')?fresh:q;});
 let state=await mount();await state.send('Synthetic','Description');state=render();await effects();
 h.analyst.turn.mockResolvedValue(accepted);await state.readAnalysis();state=render();await effects();
 expect(state.pollingPaused).toBe(true);expect(state.canContinue).toBe(true);const before=h.analyst.turn.mock.calls.length;
 await vi.advanceTimersByTimeAsync(61000);expect(h.analyst.turn.mock.calls).toHaveLength(before);
 deny=false;await state.continueAnalysis();state=render();await effects();expect(state.pollingPaused).toBe(false);expect(state.canContinue).toBe(false);
 h.analyst.turn.mockResolvedValue({...accepted,status:'generating'});await vi.advanceTimersByTimeAsync(300);state=render();await effects();expect(state.turn?.status).toBe('generating');expect(h.analyst.turn.mock.calls.length).toBeGreaterThan(before);
 await vi.advanceTimersByTimeAsync(61000);state=render();await effects();expect(state.pollingPaused).toBe(true);const after=h.analyst.turn.mock.calls.length;
 await vi.advanceTimersByTimeAsync(61000);expect(h.analyst.turn.mock.calls).toHaveLength(after);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(2);
});
it('observes an explicit continuation from an already active restored observation window',async()=>{
 vi.useFakeTimers();let state=await reopen('accepted');await effects();expect(state.pollingPaused).toBe(false);
 const accepted=await h.analyst.send();const fresh={...accepted,request:{expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'synthetic-input',text:'Fictitious description'},input_hash:'a'.repeat(64),message_id:id(953),revision:1,evidence_kind:'test_adapter',questions:[],proposal_id:null,result_hash:null,trace_id:id(954),created_at:stamp,updated_at:stamp};
 h.request.mockImplementation(async(path:string,method?:string)=>method==='POST'?{conversation_id:accepted.conversation_id,turn_id:accepted.id}:path.startsWith('/analyst-conversations/')?fresh:q);
 const before=h.analyst.turn.mock.calls.length;await state.continueAnalysis();render();await effects();
 h.analyst.turn.mockResolvedValue({...accepted,status:'generating'});await vi.advanceTimersByTimeAsync(300);state=render();await effects();expect(state.turn?.status).toBe('generating');expect(h.analyst.turn.mock.calls.length).toBeGreaterThan(before);
 await vi.advanceTimersByTimeAsync(61000);state=render();await effects();expect(state.pollingPaused).toBe(true);const after=h.analyst.turn.mock.calls.length;
 await vi.advanceTimersByTimeAsync(61000);expect(h.analyst.turn.mock.calls).toHaveLength(after);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it.each([['analyst_scope_denied','测试范围'],['access_denied','当前账号无权'],['unexpected_reason','当前请求被拒绝']] as const)('displays finite %s from the actual HTTP decoder without reflecting details',async(code,message)=>{
 const http=new HttpRepository('/api',async()=>Response.json({code,detail:'UNTRUSTED_PRIVATE_DETAIL'},{status:403}));
 h.request.mockImplementation(async(path:string,method?:string)=>method==='POST'?http.request(path,method):q);
 let state=await mount();await state.send('Synthetic','Description');state=render();expect(state.error).toContain(message);expect(state.error).toContain('（403）');expect(state.error).not.toContain('UNTRUSTED');
 if(code!=='access_denied')expect(state.error).not.toContain('当前账号无权');
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it.each(['network',408,409,422,503] as const)('never treats %s as a recoverable explicit invoke refusal',async fault=>{
 h.request.mockImplementation(async(_path:string,method?:string)=>{if(method==='POST')throw fault==='network'?new DataError('network','Synthetic response loss'):new HttpResponseError(fault,'validation','UNTRUSTED');return q;});
 let state=await mount();await state.send('Synthetic','Description');state=render();const accepted=await h.analyst.send();h.analyst.turn.mockResolvedValue(accepted);
 await state.readAnalysis();state=render();expect(state.dispatchIssue).toBe(true);expect(state.canContinue).toBe(false);expect(state.inputBlocked).toBe(false);await state.continueAnalysis();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('does not classify a qualification GET 403 as an invoke POST refusal',async()=>{
 let state=await mount(),reads=0;h.request.mockImplementation(async(_path:string,method?:string)=>{if(method==='POST')throw new Error('Must not POST');if(++reads===2)throw new HttpResponseError(403,'permission','GET denial');return q;});
 await state.send('Synthetic','Description');state=render();expect(state.readIssue).toBe(true);expect(state.dispatchIssue).toBe(false);expect(state.error).toContain('尚未开始本轮调用');expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('keeps a 403-refused invocation locked if the fresh read has already started generation',async()=>{
 h.request.mockImplementation(async(_path:string,method?:string)=>{if(method==='POST')throw new HttpResponseError(403,'permission','Denied');return q;});
 let state=await mount();await state.send('Synthetic','Description');state=render();const accepted=await h.analyst.send();h.analyst.turn.mockResolvedValue({...accepted,status:'generating',job:{id:id(950)}});
 await state.readAnalysis();state=render();expect(state.sendBlocked).toBe(true);expect(state.canContinue).toBe(false);expect(state.inputBlocked).toBe(false);await state.continueAnalysis();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});

async function reopenUnknown(status='generating',execution_state='unknown'){
 const retained=await h.analyst.send();h.analyst.send.mockResolvedValue({...retained,execution_kind:'provider_execution',revision:2,status});
 h.analyst.executionStatus.mockImplementation(async(_conversation,current)=>({conversation_id:current.conversation_id,turn_id:current.id,turn_revision:current.revision,execution_state,diagnostic_code:execution_state==='unknown'?'timeout':null,completed_at:execution_state==='pending'?null:stamp}));
 return reopen(status);
}
it('ends a retained unknown only on a Human action and a fresh cancelled read, then sends a distinct turn in the same conversation',async()=>{
 let state=await reopenUnknown();const original=state.turn!,conversation=state.conversation!,sends=h.analyst.send.mock.calls.length;
 expect(state.canEndTurn).toBe(true);expect(state.sendBlocked).toBe(true);expect(h.analyst.cancel).not.toHaveBeenCalled();
 const cancelled={...original,status:'cancelled',revision:3};h.analyst.cancel.mockResolvedValue(cancelled);
 let finish!:(value:unknown)=>void;h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
 const ending=state.endCurrentTurn();await flush();state=render();expect(state.sendBlocked).toBe(true);
 await state.endCurrentTurn();expect(h.analyst.cancel).toHaveBeenCalledOnce();expect(h.analyst.cancel).toHaveBeenCalledWith(conversation,original);
 finish(cancelled);expect(await ending).toBe(true);state=render();
 expect(state.turn?.status).toBe('cancelled');expect(state.executionStatus?.execution_state).toBe('unknown');expect(state.sendBlocked).toBe(false);expect(state.canEndTurn).toBe(false);
 expect(h.analyst.send.mock.calls).toHaveLength(sends);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
 const next={...original,id:id(970),status:'accepted',revision:1,execution_kind:undefined,job:null};h.analyst.send.mockResolvedValue(next);h.request.mockImplementation(async(_path:string,method?:string)=>method==='POST'?{conversation_id:conversation.id,turn_id:next.id}:q);
 expect(await state.send('Retained','继续补充新说明')).toBe(true);expect(h.analyst.start).not.toHaveBeenCalled();
 expect(h.analyst.send).toHaveBeenLastCalledWith(conversation,1,'继续补充新说明',expect.any(String));expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 expect(render().turn?.id).toBe(next.id);expect(render().executionStatus).toBeUndefined();
});
it.each(['POST response lost','GET failed','GET still generating'])('keeps %s cancellation locked until a manual exact cancelled read without a second POST',async fault=>{
 let state=await reopenUnknown();const original=state.turn!,cancelled={...original,status:'cancelled',revision:3};
 h.analyst.cancel.mockResolvedValue(cancelled);
 if(fault==='POST response lost')h.analyst.cancel.mockRejectedValueOnce(new DataError('network','Synthetic cancellation response loss'));
 else if(fault==='GET failed')h.analyst.turn.mockRejectedValueOnce(new HttpResponseError(503,'network','UNTRUSTED'));
 expect(await state.endCurrentTurn()).toBe(false);state=render();expect(state.sendBlocked).toBe(true);expect(state.canEndTurn).toBe(false);
 await state.endCurrentTurn();expect(h.analyst.cancel).toHaveBeenCalledOnce();
 h.analyst.turn.mockResolvedValue(cancelled);await state.readAnalysis();state=render();
 expect(state.turn?.status).toBe('cancelled');expect(state.executionStatus?.execution_state).toBe('unknown');expect(state.sendBlocked).toBe(false);
 expect(h.analyst.cancel).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each([['failed','unknown']])('does not offer unknown cancellation for %s / %s',async(status,evidence)=>{
 const state=await reopenUnknown(status,evidence);expect(state.canEndTurn).toBe(false);expect(state.canStop).toBe(false);expect(await state.endCurrentTurn()).toBe(false);expect(h.analyst.cancel).not.toHaveBeenCalled();
});
it.each([['generating','pending'],['generating','result_pending']])('keeps the unknown-completion end closed for %s / %s, but a running turn can still be stopped',async(status,evidence)=>{
 const state=await reopenUnknown(status,evidence);expect(state.canEndTurn).toBe(false);expect(state.canStop).toBe(true);
});
it('ignores an old cancellation read after leaving and returning to the same route',async()=>{
 let state=await reopenUnknown();const original=state.turn!,href=window.location.href,cancelled={...original,status:'cancelled',revision:3};
 h.analyst.cancel.mockResolvedValue(cancelled);let finish!:(value:unknown)=>void;h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
 const ending=state.endCurrentTurn();await flush();window.location.href='https://app.invalid/businesses';render();await effects();window.location.href=href;render();await effects();render();await effects();
 finish(cancelled);expect(await ending).toBe(false);state=render();expect(state.turn?.status).toBe('generating');expect(state.sendBlocked).toBe(true);expect(h.analyst.cancel).toHaveBeenCalledOnce();
});
it('recovers the confirmed Draft and Proposal with reads after the confirmation succeeded but Draft GET failed',async()=>{
 const accepted=await h.analyst.send();h.analyst.send.mockResolvedValue({...accepted,proposal_id:id(975)});h.analyst.proposal.mockResolvedValue({id:id(975),business_id:id(21),base_revision:1,status:'pending'});
 await reopen('proposal');await effects();let state=render();expect(state.proposal?.status).toBe('pending');
 h.analyst.confirm.mockResolvedValue({business_revision:2});h.get.mockRejectedValueOnce(new HttpResponseError(503,'network','UNTRUSTED'));
 expect(await state.decide(true)).toBe(false);state=render();expect(state.draft?.revision).toBe(1);expect(state.readIssue).toBe(true);
 expect(await state.decide(true)).toBe(false);expect(h.analyst.confirm).toHaveBeenCalledOnce();
 h.get.mockResolvedValue({id:id(21),module:'businesses',revision:2,name:'Confirmed synthetic business',fields:{},links:[]});h.analyst.proposal.mockResolvedValue({id:id(975),business_id:id(21),base_revision:1,status:'confirmed'});
 await state.readAnalysis();state=render();expect(state.draft?.revision).toBe(2);expect(state.draft?.name).toBe('Confirmed synthetic business');expect(state.proposal?.status).toBe('confirmed');expect(state.readIssue).toBe(false);
 expect(h.analyst.confirm).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('does not release confirmation recovery on a stale Draft paired with a confirmed Proposal',async()=>{
 const accepted=await h.analyst.send(),pending={id:id(976),business_id:id(21),base_revision:1,status:'pending'};
 h.analyst.send.mockResolvedValue({...accepted,proposal_id:pending.id});h.analyst.proposal.mockResolvedValue(pending);
 await reopen('proposal');await effects();let state=render();
 h.analyst.confirm.mockRejectedValueOnce(new DataError('network','Synthetic confirmation response loss'));
 expect(await state.decide(true)).toBe(false);state=render();
 h.analyst.proposal.mockResolvedValue({...pending,status:'confirmed'});
 await state.readAnalysis();state=render();expect(state.readIssue).toBe(true);expect(state.draft?.revision).toBe(1);expect(state.proposal?.status).toBe('pending');expect(state.sendBlocked).toBe(true);
 expect(await state.decide(true)).toBe(false);expect(h.analyst.confirm).toHaveBeenCalledOnce();
 h.get.mockResolvedValue({id:id(21),module:'businesses',revision:2,name:'Committed synthetic business',fields:{},links:[]});
 await state.readAnalysis();state=render();expect(state.readIssue).toBe(false);expect(state.draft?.revision).toBe(2);expect(state.proposal?.status).toBe('confirmed');expect(h.analyst.confirm).toHaveBeenCalledOnce();
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['draft business','proposal business','proposal id'])('rejects mismatched %s in a manual confirmation read before changing the visible Draft',async fault=>{
 const accepted=await h.analyst.send(),pending={id:id(977),business_id:id(21),base_revision:1,status:'pending'};
 h.analyst.send.mockResolvedValue({...accepted,proposal_id:pending.id});h.analyst.proposal.mockResolvedValue(pending);
 await reopen('proposal');await effects();let state=render();
 h.get.mockResolvedValue({id:fault==='draft business'?id(980):id(21),module:'businesses',revision:2,name:'Uncorrelated synthetic result',fields:{},links:[]});
 h.analyst.proposal.mockResolvedValue({...pending,id:fault==='proposal id'?id(981):pending.id,business_id:fault==='proposal business'?id(982):id(21),status:'confirmed'});
 await state.readAnalysis();state=render();expect(state.readIssue).toBe(true);expect(state.draft?.revision).toBe(1);expect(state.proposal?.status).toBe('pending');expect(h.analyst.confirm).not.toHaveBeenCalled();
});
it('opens a distinct round from historical failed unknown only after an explicit action and fresh read, never a cancel or old invocation',async()=>{
 let state=await reopenUnknown('failed');const original=state.turn!,conversation=state.conversation!,sends=h.analyst.send.mock.calls.length;
 expect(state.sendBlocked).toBe(false);expect(state.canStartNewRound).toBe(true);expect(state.canEndTurn).toBe(false);
 expect(await state.startNewRound()).toBe(true);state=render();expect(state.historicalRoundReleased).toBe(true);expect(state.sendBlocked).toBe(false);
 expect(state.turn?.status).toBe('failed');expect(state.executionStatus?.execution_state).toBe('unknown');expect(h.analyst.cancel).not.toHaveBeenCalled();expect(h.analyst.send.mock.calls).toHaveLength(sends);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
 const next={...original,id:id(985),revision:1,status:'accepted',execution_kind:undefined,job:null};h.analyst.send.mockResolvedValue(next);h.request.mockImplementation(async(_path:string,method?:string)=>method==='POST'?{conversation_id:conversation.id,turn_id:next.id}:q);
 expect(await state.send('Retained','Explicit separate follow-up')).toBe(true);expect(render().turn?.id).toBe(next.id);expect(h.analyst.cancel).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it.each(['pending','result_pending','wrong turn','generating','read failure'])('still lets the person write after a fresh %s read of a historical failed round',async fault=>{
 let state=await reopenUnknown('failed');const original=state.turn!;
 if(fault==='read failure')h.analyst.turn.mockRejectedValueOnce(new HttpResponseError(503,'network','UNTRUSTED'));
 else if(fault==='wrong turn'||fault==='generating')h.analyst.turn.mockResolvedValue({...original,id:fault==='wrong turn'?id(987):original.id,status:fault==='generating'?'generating':'failed'});
 else h.analyst.executionStatus.mockImplementation(async(_conversation,current)=>({conversation_id:current.conversation_id,turn_id:current.id,turn_revision:current.revision,execution_state:fault,diagnostic_code:null,completed_at:fault==='pending'?null:stamp}));
 expect(await state.startNewRound()).toBe(false);state=render();expect(state.sendBlocked).toBe(false);expect(state.historicalRoundReleased).toBe(false);expect(h.analyst.cancel).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('releases a failed round that was blocked before dispatch without resending it',async()=>{
 let state=await reopenUnknown('failed');
 h.analyst.executionStatus.mockImplementation(async(_conversation,current)=>({conversation_id:current.conversation_id,turn_id:current.id,turn_revision:current.revision,execution_state:'blocked',diagnostic_code:'unknown',completed_at:stamp}));
 expect(await state.startNewRound()).toBe(true);state=render();expect(state.historicalRoundReleased).toBe(true);expect(h.analyst.cancel).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['account','route ABA'])('ignores a historical acknowledgement after a %s change, including duplicate clicks before the read finishes',async change=>{
 let state=await reopenUnknown('failed');const original=state.turn!,href=window.location.href,reads=h.analyst.turn.mock.calls.length;
 let finish!:(value:unknown)=>void;h.analyst.turn.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
 const opening=state.startNewRound();await flush();expect(await state.startNewRound()).toBe(false);expect(h.analyst.turn.mock.calls).toHaveLength(reads+1);
 if(change==='account'){accessToken.clear();accessToken.accept('synthetic-next-owner',600);}
 window.location.href='https://app.invalid/businesses';render();await effects();window.location.href=href;render();await effects();render();await effects();
 finish(original);expect(await opening).toBe(false);state=render();expect(state.historicalRoundReleased).toBe(false);expect(state.sendBlocked).toBe(false);expect(state.turn?.status).toBe('failed');
 expect(h.analyst.cancel).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('discards a late manual Draft recovery after an account change without applying it to the next session',async()=>{
 const state=await reopen('questions');let finish!:(value:unknown)=>void;
 h.get.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));const reading=state.readAnalysis();await flush();
 accessToken.clear();accessToken.accept('synthetic-different-owner',600);window.location.href='https://app.invalid/businesses/new';render();await effects();render();await effects();
 finish({id:id(21),module:'businesses',revision:9,name:'Must remain in old session',fields:{},links:[]});await reading;
 expect(render().draft).toBeUndefined();expect(render().messages).toHaveLength(0);expect(render().turn).toBeUndefined();
 expect(h.analyst.confirm).not.toHaveBeenCalled();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});

function expireReadSession(){h.clock+=600001;expect(accessToken.checkAvailability()).toBe(false);}
function renewReadSession(){expect(accessToken.rotate('synthetic-analyst-renewed',600,accessToken.credentialSnapshot())).toBe(true);}
async function settleReads(){for(let i=0;i<4;i++){render();await effects();}return render();}
function pendingRead(){let resolve!:(value:unknown)=>void,reject!:(reason:unknown)=>void;const promise=new Promise<unknown>((yes,no)=>{resolve=yes;reject=no;});void promise.catch(()=>undefined);return {promise,resolve,reject};}
async function proposalPage(){const turn=await h.analyst.send();h.analyst.send.mockResolvedValue({...turn,proposal_id:id(990)});h.analyst.proposal.mockResolvedValue({id:id(990),business_id:id(21),base_revision:1,status:'pending'});await reopen('proposal');return settleReads();}
it.each(['models','qualification','restore','poll','proposal','readiness'] as const)('isolates late %s success and error after availability changes without cleanup',async stage=>{
 vi.useFakeTimers();if(stage==='poll')await reopen('generating');else await proposalPage();await settleReads();
 const pending=pendingRead();let target;
 if(stage==='models')target=vi.mocked(ConfiguredAnalystClient.prototype.models);
 else if(stage==='qualification')target=vi.spyOn(ConfiguredAnalystClient.prototype,'qualification');
 else target=h.analyst[stage==='restore'?'get':stage==='poll'?'turn':stage];
 target.mockReturnValueOnce(pending.promise as never);const calls=target.mock.calls.length;
 if(stage==='poll')await vi.advanceTimersByTimeAsync(300);else{expireReadSession();await settleReads();renewReadSession();await settleReads();}
 expect(target.mock.calls.length).toBeGreaterThan(calls);const before=render();expireReadSession();renewReadSession();
 pending.resolve(stage==='models'?[{...row,id:id(999)}]:stage==='qualification'?{...q,runtime_eligible:false}:stage==='restore'?{...before.conversation,id:id(999)}:stage==='poll'?{...before.turn,status:'failed'}:stage==='proposal'?{...before.proposal,status:'rejected'}:{facts:[{key:'obsolete',state:'Ready'}]});await flush();
 const current=render();for(const key of ['models','modelQualification','conversation','draft','messages','turn','proposal','readiness','roles','modelLoading','error','modelError','rolesError'] as const)expect(current[key]).toEqual(before[key]);
 const failure=pendingRead(),beforeFailure=target.mock.calls.length;target.mockReturnValueOnce(failure.promise as never);await settleReads();
 if(stage==='poll')await vi.advanceTimersByTimeAsync(300);expect(target.mock.calls.length).toBeGreaterThan(beforeFailure);const retained=render();expireReadSession();renewReadSession();failure.reject(new Error('OBSOLETE_READ'));await flush();
 expect(render().error).toBe(retained.error);expect(render().modelError).toBe(retained.modelError);expect(render().rolesError).toBe(retained.rolesError);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['network','403','success'] as const)('retains the loaded page and unresolved confirmation on recovery %s',async result=>{
 let state=await proposalPage();h.analyst.confirm.mockRejectedValueOnce(new DataError('network','确认结果未知'));expect(await state.decide(true)).toBe(false);state=render();
 const draft=state.draft,session=state.sessionKey,messages=state.messages;expect(state.readIssue).toBe(true);
 expireReadSession();state=await settleReads();expect(state.loading).toBe(false);expect(state.draft).toBe(draft);
 if(result!=='success')h.analyst.get.mockRejectedValue(result==='network'?new DataError('network','恢复读取失败'):new HttpResponseError(403,'permission','UNTRUSTED'));
 const gets=h.analyst.get.mock.calls.length;renewReadSession();expect(render()).toMatchObject({loading:false,sessionKey:session});state=await settleReads();
 expect(h.analyst.get.mock.calls.length).toBeGreaterThan(gets);expect(state.loading).toBe(false);expect(state.draft).toBe(draft);expect(state.messages).toEqual(messages);expect(state.sessionKey).toBe(session);expect(state.readIssue).toBe(true);expect(state.sendBlocked).toBe(true);
 expect(await state.decide(true)).toBe(false);expect(h.analyst.confirm).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('resumes polling only inside its original observation deadline and read budget',async()=>{
 vi.useFakeTimers();await reopen('generating');await settleReads();await vi.advanceTimersByTimeAsync(20000);const before=h.analyst.turn.mock.calls.length;
 expireReadSession();await settleReads();await vi.advanceTimersByTimeAsync(20000);expect(h.analyst.turn).toHaveBeenCalledTimes(before);
 renewReadSession();let state=await settleReads();expect(state.loading).toBe(false);await vi.advanceTimersByTimeAsync(21000);state=render();await effects();expect(state.pollingPaused).toBe(true);
 const after=h.analyst.turn.mock.calls.length;expect(after).toBeLessThanOrEqual(15);await vi.advanceTimersByTimeAsync(120000);expect(h.analyst.turn).toHaveBeenCalledTimes(after);expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('does not reread any effect on a healthy rotation or dispatch API reads without a credential',async()=>{
 const state=await proposalPage(),counts=[h.analyst.get.mock.calls.length,h.request.mock.calls.length,h.analyst.proposal.mock.calls.length,h.analyst.readiness.mock.calls.length];renewReadSession();const next=await settleReads();expect(next.draft).toBe(state.draft);expect(next.sessionKey).toBe(state.sessionKey);expect([h.analyst.get.mock.calls.length,h.request.mock.calls.length,h.analyst.proposal.mock.calls.length,h.analyst.readiness.mock.calls.length]).toEqual(counts);
 accessToken.clear();await settleReads();expect([h.analyst.get.mock.calls.length,h.request.mock.calls.length,h.analyst.proposal.mock.calls.length,h.analyst.readiness.mock.calls.length]).toEqual(counts);
});
it('checks synchronous availability replacement before dispatch and before a restore follow-up',async()=>{
 const notify=vi.spyOn(accessToken,'checkAvailability').mockImplementationOnce(()=>{accessToken.clear();accessToken.accept('synthetic-other',600);return true;});render();await effects();expect(notify).toHaveBeenCalled();expect(vi.mocked(ConfiguredAnalystClient.prototype.models)).not.toHaveBeenCalled();
 vi.restoreAllMocks();vi.spyOn(ConfiguredAnalystClient.prototype,'models').mockResolvedValue([row]);await settleReads();
 const conversation=await h.analyst.get(),pending=pendingRead();h.analyst.get.mockReturnValueOnce(pending.promise);window.location.href='https://app.invalid/businesses/new?analyst='+conversation.id;render();await effects();
 const reads=h.get.mock.calls.length;const replace=vi.spyOn(accessToken,'checkAvailability').mockImplementationOnce(()=>{accessToken.clear();return false;});pending.resolve(conversation);await flush();expect(replace).toHaveBeenCalled();expect(h.get).toHaveBeenCalledTimes(reads);expect(render().conversation).toBeUndefined();
});

const writes=()=>h.request.mock.calls.filter(call=>call[1]==='POST').length;
async function recoverActions(){expireReadSession();renewReadSession();return settleReads();}
it.each(['send','read','confirm','reject','continue','cancel','round','bind'] as const)('blocks an unavailable %s action without changing the retained input scope',async action=>{
 if(action==='bind'){vi.mocked(analystDraftDefinition).mockReturnValue({requirements:[{id:id(991),source_node_id:'node',kind:'business_role'}],workflow:{nodes:[{id:'node'}]}} as never);h.analyst.resources.mockResolvedValue({candidates:[{id:id(992),usable:true}]});}
 const state=action==='confirm'||action==='reject'||action==='bind'?await proposalPage():action==='cancel'?await reopenUnknown('generating'):action==='round'?await reopenUnknown('failed'):await reopen(action==='continue'?'accepted':'questions');
 const calls=Object.values(h.analyst).reduce((n,fn)=>n+fn.mock.calls.length,0)+h.request.mock.calls.length;expireReadSession();
 if(action==='send')await state.send('Synthetic','Keep input');else if(action==='read')await state.readAnalysis();else if(action==='confirm'||action==='reject')await state.decide(action==='confirm');else if(action==='continue')await state.continueAnalysis();else if(action==='cancel')await state.endCurrentTurn();else if(action==='round')await state.startNewRound();else await state.bindRole('node',id(992));
 expect(Object.values(h.analyst).reduce((n,fn)=>n+fn.mock.calls.length,0)+h.request.mock.calls.length).toBe(calls);expect(render().sessionKey).toBe(state.sessionKey);expect(render().draft).toBe(state.draft);
});
it('keeps old setDraft and late read finally from altering the recovered page or its new read',async()=>{
 const state=await reopen('questions'),first=pendingRead(),second=pendingRead();h.analyst.turn.mockReturnValueOnce(first.promise);const old=state.readAnalysis();await flush();
 let current=await recoverActions();expect(current.busy).toBe(false);const draft=current.draft;state.setDraft({...draft!,name:'Obsolete save'});expect(render().draft).toBe(draft);
 h.analyst.turn.mockReturnValueOnce(second.promise);const active=current.readAnalysis();await flush();first.resolve({...state.turn,status:'failed'});await old;current=render();expect(current.busy).toBe(true);expect(current.reading).toBe(true);expect(current.turn?.status).toBe('questions');
 second.resolve(state.turn);await active;expect(render().busy).toBe(false);expect(writes()).toBe(0);
});
it('keeps a start without an identifier locked through recovery and a late failure',async()=>{
 const state=await mount(),pending=pendingRead();h.analyst.start.mockReturnValueOnce(pending.promise);const sending=state.send('Synthetic','Original description');await flush();
 let current=await recoverActions();expect(current.busy).toBe(false);expect(current.sendBlocked).toBe(true);expect(await current.send('Changed','Different text')).toBe(false);expect(h.analyst.start).toHaveBeenCalledOnce();
 pending.reject(new DataError('network','Unknown start'));expect(await sending).toBe(false);current=render();expect(current.sendBlocked).toBe(true);await current.readAnalysis();await settleReads();expect(h.analyst.start).toHaveBeenCalledOnce();expect(writes()).toBe(0);
});
it('retains a known start before the following Business GET can lose authentication',async()=>{
 const state=await mount(),pending=pendingRead();h.get.mockReturnValueOnce(pending.promise);const sending=state.send('Synthetic','Original description');await flush();
 expect(render().conversation?.id).toBe((await h.analyst.get()).id);expect(window.location.search).toContain('analyst=');await recoverActions();pending.reject(new DataError('network','Old GET'));expect(await sending).toBe(false);expect(h.analyst.start).toHaveBeenCalledOnce();expect(h.analyst.send).not.toHaveBeenCalled();expect(writes()).toBe(0);
});
it.each([false,true])('releases an unknown send only for its exact read-back key (matching=%s)',async matching=>{
 const state=await reopen('questions'),pending=pendingRead();h.analyst.send.mockReturnValueOnce(pending.promise);const sending=state.send('Synthetic','Original text');await flush();const key=h.analyst.send.mock.calls.at(-1)![3];
 let current=await recoverActions();expect(current.busy).toBe(false);expect(current.sendBlocked).toBe(true);expect(await current.send('Changed','Changed text')).toBe(false);
 const candidate={...state.turn,id:id(995),status:'questions',request:{idempotency_key:matching?key:'different-key'}};h.analyst.messages.mockResolvedValue([{id:id(996),role:'user',turn_id:candidate.id,text:'Accepted input'}]);h.analyst.turn.mockResolvedValue(candidate);
 await current.readAnalysis();current=render();expect(current.sendBlocked).toBe(!matching);expect(writes()).toBe(0);expect(h.analyst.send.mock.calls.at(-1)![3]).toBe(key);
 pending.resolve(candidate);expect(await sending).toBe(false);expect(render().sendBlocked).toBe(!matching);
});
it.each(['pending','other proposal','stale draft','matching'] as const)('retains an unknown confirmation until exact matching facts: %s',async result=>{
 const state=await proposalPage(),pending=pendingRead();h.analyst.confirm.mockReturnValueOnce(pending.promise);const confirming=state.decide(true);await flush();let current=await recoverActions();expect(current.busy).toBe(false);expect(await current.decide(true)).toBe(false);
 const proposal={...state.proposal,status:result==='pending'?'pending':'confirmed',id:result==='other proposal'?id(998):state.proposal!.id};h.analyst.proposal.mockResolvedValue(proposal);h.get.mockResolvedValue({...state.draft,revision:result==='stale draft'?1:2});
 await current.readAnalysis();current=render();expect(current.sendBlocked).toBe(result!=='matching');expect(h.analyst.confirm).toHaveBeenCalledOnce();
 pending.resolve({business_revision:2});expect(await confirming).toBe(false);expect(render().sendBlocked).toBe(result!=='matching');expect(writes()).toBe(0);
});
it.each(['send','continue'] as const)('records %s invocation at onDispatch and retains its unknown lock after recovery reads',async action=>{
 const state=await reopen(action==='send'?'questions':'accepted'),pending=pendingRead();
 const retained={...state.turn,revision:1,request:{expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'synthetic-existing',text:'Synthetic'},input_hash:'a'.repeat(64),message_id:id(997),evidence_kind:'test_adapter',questions:[],proposal_id:null,result_hash:null,trace_id:id(999),created_at:stamp,updated_at:stamp};
 h.request.mockImplementation(async(path,method)=>method==='POST'?pending.promise:path.includes('/turns/')?retained:q);
 const acting=action==='send'?state.send('Synthetic','Original text'):state.continueAnalysis();await flush();expect(writes()).toBe(1);expect(render().canContinue).toBe(false);h.analyst.turn.mockResolvedValue({...state.turn,status:'accepted'});
 let current=await recoverActions();expect(current.busy).toBe(false);await current.readAnalysis();current=render();expect(current.canContinue).toBe(false);expect(current.sendBlocked).toBe(true);await current.continueAnalysis();expect(writes()).toBe(1);
 pending.reject(new HttpResponseError(403,'permission','Old refusal'));await acting;expect(render().canContinue).toBe(false);expect(writes()).toBe(1);
});
it.each([403,401,'success'] as const)('keeps a healthy rotation outcome %s on the original invocation path',async outcome=>{
 const state=await reopen('questions');h.request.mockImplementation(async(_path,method,body)=>{if(method!=='POST')return q;renewReadSession();if(outcome!=='success')throw new HttpResponseError(outcome,'permission','Synthetic refusal');return body;});
 expect(await state.send('Synthetic','Original text')).toBe(true);expect(writes()).toBe(1);let current=render();expect(current.dispatchIssue).toBe(outcome!=='success');
 h.analyst.turn.mockResolvedValue({...current.turn,status:'accepted',execution_kind:undefined,job:null});await current.readAnalysis();current=render();expect(current.canContinue).toBe(outcome===403);expect(writes()).toBe(1);
});

it.each(['start','send','confirm'] as const)('retains an old credential 401 as an unknown %s write after healthy rotation',async action=>{
 const state=action==='start'?await mount():action==='confirm'?await proposalPage():await reopen('questions');
 h.analyst[action].mockImplementationOnce(async()=>{renewReadSession();throw new HttpResponseError(401,'permission','Old credential');});
 if(action==='confirm')await state.decide(true);else await state.send('Synthetic','Original input');let current=render();expect(current.sendBlocked).toBe(true);
 await current.readAnalysis();current=render();expect(current.sendBlocked).toBe(true);const calls=h.analyst[action].mock.calls.length;
 if(action==='confirm')expect(await current.decide(true)).toBe(false);else expect(await current.send('Changed','Changed input')).toBe(false);expect(h.analyst[action]).toHaveBeenCalledTimes(calls);expect(writes()).toBe(0);
});

function questionPair(){const interview=render();return {interview,questions:useAnalystQuestions(interview.sessionKey,interview.turn)};}
async function retainedQuestions(){
 const base=await h.analyst.send();h.analyst.send.mockResolvedValue({...base,questions:['谁负责？'],revision:3});
 await reopen('questions');h.analyst.send.mockClear();
 let pair=questionPair();pair.questions.answer('1',{kind:'custom',text:'合成负责人'});pair=questionPair();return pair;
}
it('observes actual send acceptance before a failed history read and never replays the retired set',async()=>{
 let pair=await retainedQuestions();const old=pair.questions.draft!.source.turnId;
 h.analyst.send.mockResolvedValue({...pair.interview.turn,id:id(800),revision:1,status:'accepted',questions:[]});
 h.analyst.messages.mockRejectedValueOnce(new DataError('network','Synthetic history unavailable'));
 expect(await pair.interview.send('Synthetic',pair.questions.message!.ok?pair.questions.message!.text:'')).toBe(false);
 pair=questionPair();expect(pair.interview.turn?.id).not.toBe(old);expect(pair.interview.readIssue).toBe(true);
 expect(pair.questions.draft?.retired).toBe(true);expect(pair.questions.draft?.answers['1']).toEqual({kind:'custom',text:'合成负责人'});
 expect(await pair.interview.send('Synthetic','must not replay')).toBe(false);
 expect(h.analyst.send).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('keeps actual unknown send locked until exact idempotency readback retires its questions',async()=>{
 let pair=await retainedQuestions();const original=pair.interview.turn!;
 h.analyst.send.mockRejectedValueOnce(new DataError('network','Synthetic response loss'));
 expect(await pair.interview.send('Synthetic','one bounded answer')).toBe(false);
 pair=questionPair();expect(pair.interview.sendBlocked).toBe(true);expect(pair.questions.draft?.retired).toBe(false);
 expect(await pair.interview.send('Synthetic','must not replay')).toBe(false);expect(h.analyst.send).toHaveBeenCalledOnce();
 const key=h.analyst.send.mock.calls[0][3];
 const retained={...original,id:id(801),revision:1,status:'accepted',questions:[],request:{...original.request,idempotency_key:key}};
 h.analyst.messages.mockResolvedValue([{id:id(802),role:'user',turn_id:retained.id,text:'one bounded answer'}]);h.analyst.turn.mockResolvedValue(retained);
 await pair.interview.readAnalysis();pair=questionPair();
 expect(pair.interview.turn?.id).toBe(retained.id);expect(pair.interview.readIssue).toBe(false);
 expect(pair.questions.draft?.retired).toBe(true);expect(pair.questions.draft?.answers['1']).toEqual({kind:'custom',text:'合成负责人'});
 expect(h.analyst.send).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it('dispatches one actual invocation for one serialized card message',async()=>{
 const pair=await retainedQuestions();const message=pair.questions.message;if(!message?.ok)throw Error('fixture');
 h.analyst.send.mockResolvedValue({...pair.interview.turn,id:id(803),revision:1,status:'accepted',questions:[]});
 expect(await pair.interview.send('Synthetic',message.text)).toBe(true);
 expect(h.analyst.send).toHaveBeenCalledOnce();expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
 expect(questionPair().questions.draft?.retired).toBe(true);
});

const defaultsPayload=(registryId:string|null,status='set')=>({items:[
 {purpose:'business_analysis',registry_id:registryId,model_name:registryId?'Chat（虚构）':null,type_required:'Chat',status,revision:registryId?1:0},
 {purpose:'agent_default',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0},
 {purpose:'knowledge_embedding',registry_id:null,model_name:null,type_required:'Embedding',status:'unset',revision:0},
 {purpose:'knowledge_rerank',registry_id:null,model_name:null,type_required:'Reranker',status:'unset',revision:0}]});
function mockDefaults(payload:unknown){h.request.mockImplementation(async(path:string,method?:string)=>{if(path==='/model-defaults'){if(payload instanceof Error)throw payload;return payload;}return method==='POST'?{conversation_id:id(1),turn_id:id(2)}:q;});}

it('prefills the business analysis model from an eligible platform default',async()=>{
 vi.stubGlobal('window',{location:new URL('https://app.invalid/businesses/new')});
 mockDefaults(defaultsPayload(row.id));
 const state=await mount();
 expect(state.modelId).toBe(row.id);
});

it.each([
 ['no default',defaultsPayload(null,'unset')],
 ['unavailable default',defaultsPayload(row.id,'unavailable')],
 ['default outside selectable models',defaultsPayload(id(999))],
 ['defaults read failure',new DataError('network','synthetic defaults loss')],
] as const)('keeps the model choice empty when the default is %s',async(_label,payload)=>{
 vi.stubGlobal('window',{location:new URL('https://app.invalid/businesses/new')});
 mockDefaults(payload);
 const state=await mount();
 expect(state.modelId).toBe('');
});

async function reopenFailedProvider(code:string,key='user-key'){
 const retained=await h.analyst.send();
 const failed={...retained,execution_kind:'provider_execution',revision:2,status:'failed',request:{idempotency_key:key},message_id:id(700),failure:{code}};
 h.analyst.send.mockResolvedValue({...failed,status:'generating',failure:undefined});
 await reopen('generating');await effects();
 h.analyst.turn.mockResolvedValue(failed);
 await vi.advanceTimersByTimeAsync(600);render();await effects();render();await effects();
 return {state:render(),failed};
}
async function reopenHistoricalFailure(code:string){
 const retained=await h.analyst.send();
 const failed={...retained,execution_kind:'provider_execution',revision:2,status:'failed',request:{idempotency_key:'user-key'},message_id:id(700),failure:{code}};
 h.analyst.send.mockResolvedValue(failed);
 return {state:await reopen('failed'),failed};
}
const repairHistory=(failedId:string)=>[{id:id(700),role:'user',turn_id:failedId},{id:id(701),role:'assistant',turn_id:failedId},{id:id(702),role:'user',turn_id:id(800)}];
it('follows the automatic repair turn after a repairable failure and keeps sending blocked meanwhile',async()=>{
 vi.useFakeTimers();const {state,failed}=await reopenFailedProvider('analyst_output_schema');
 expect(state.repairing).toBe(true);expect(state.sendBlocked).toBe(true);expect(await state.send('Synthetic','again')).toBe(false);
 h.analyst.messages.mockResolvedValue(repairHistory(failed.id));
 const repair={...failed,id:id(800),status:'generating',request:{idempotency_key:'analyst-repair:'+failed.id},message_id:id(702),failure:undefined};
 h.analyst.turn.mockImplementation(async(_c,turnId)=>turnId===id(800)?repair:failed);
 await vi.advanceTimersByTimeAsync(2000);await effects();
 const next=render();expect(next.turn?.id).toBe(id(800));expect(next.repairing).toBe(false);expect(next.secondFailure).toBe(false);
});
it('shows the second-failure text when the repair turn itself fails',async()=>{
 vi.useFakeTimers();const {failed}=await reopenFailedProvider('analyst_output_invalid_json');
 h.analyst.messages.mockResolvedValue(repairHistory(failed.id));
 const repair={...failed,id:id(800),status:'failed',request:{idempotency_key:'analyst-repair:'+failed.id},message_id:id(702),failure:{code:'analyst_output_schema'}};
 h.analyst.turn.mockImplementation(async(_c,turnId)=>turnId===id(800)?repair:failed);
 await vi.advanceTimersByTimeAsync(2000);await effects();
 const next=render();expect(next.turn?.id).toBe(id(800));expect(next.secondFailure).toBe(true);expect(next.repairing).toBe(false);
});
it('does not wait for a repair after truncation or after a repair turn failure',async()=>{
 vi.useFakeTimers();const {state}=await reopenFailedProvider('analyst_output_truncated');
 const reads=h.analyst.messages.mock.calls.length;
 expect(state.repairing).toBe(false);await vi.advanceTimersByTimeAsync(20000);
 expect(h.analyst.messages.mock.calls).toHaveLength(reads);
});
it('falls back to the manual hint when no repair turn appears within the window',async()=>{
 vi.useFakeTimers();const {failed}=await reopenFailedProvider('analyst_output_schema');
 h.analyst.messages.mockResolvedValue([{id:id(700),role:'user',turn_id:failed.id}]);
 await vi.advanceTimersByTimeAsync(16000);await effects();
 const next=render();expect(next.turn?.id).toBe(failed.id);expect(next.repairing).toBe(false);expect(next.secondFailure).toBe(false);
});
it('falls back to the manual hint when the repair turn was cancelled',async()=>{
 vi.useFakeTimers();const {failed}=await reopenFailedProvider('analyst_output_schema');
 h.analyst.messages.mockResolvedValue(repairHistory(failed.id));
 const repair={...failed,id:id(800),status:'cancelled',request:{idempotency_key:'analyst-repair:'+failed.id},message_id:id(702),failure:undefined};
 h.analyst.turn.mockImplementation(async(_c,turnId)=>turnId===id(800)?repair:failed);
 await vi.advanceTimersByTimeAsync(2000);await effects();
 const next=render();expect(next.repairCancelled).toBe(true);expect(next.repairing).toBe(false);
});

it('does not wait for a repair when a repairable failed turn is already the last turn at load',async()=>{
 vi.useFakeTimers();const {state}=await reopenHistoricalFailure('analyst_output_schema');
 const reads=h.analyst.messages.mock.calls.length;
 expect(state.repairing).toBe(false);expect(state.sendBlocked).toBe(false);
 await vi.advanceTimersByTimeAsync(20000);await effects();
 expect(h.analyst.messages.mock.calls).toHaveLength(reads);expect(render().repairing).toBe(false);
});

it('reports the accepted text, including the first send that creates the conversation',async()=>{
  let state=await mount();expect(state.acceptedInput).toBeUndefined();
  expect(await state.send('Synthetic business','Synthetic requirement')).toBe(true);state=render();
  expect(h.analyst.start).toHaveBeenCalledTimes(1);expect(state.acceptedInput).toEqual({text:'Synthetic requirement',sequence:1});
});
it('does not report acceptance when the server refuses the message so the input can be retried',async()=>{
  let state=await mount();
  h.analyst.send.mockRejectedValue(new HttpResponseError(500,'network','refused'));
  expect(await state.send('Synthetic business','Synthetic requirement')).toBe(false);state=render();
  expect(state.acceptedInput).toBeUndefined();
});

it.each(['accepted','generating'])('offers 终止 for a %s turn, cancels once, and returns to an editable input with the history kept',async status=>{
 let state=await reopen(status);const original=state.turn!,conversation=state.conversation!;
 expect(state.canStop).toBe(true);expect(state.sendBlocked).toBe(true);expect(h.analyst.cancel).not.toHaveBeenCalled();
 const cancelled={...original,status:'cancelled',revision:original.revision+1};h.analyst.cancel.mockResolvedValue(cancelled);h.analyst.turn.mockResolvedValue(cancelled);
 const messages=state.messages.length,draft=state.draft;
 expect(await state.endCurrentTurn()).toBe(true);
 expect(h.analyst.cancel).toHaveBeenCalledOnce();expect(h.analyst.cancel).toHaveBeenCalledWith(conversation,original);
 state=render();
 expect(state.turn?.status).toBe('cancelled');expect(state.canStop).toBe(false);expect(state.sendBlocked).toBe(false);expect(state.inputBlocked).toBe(false);
 expect(state.messages).toHaveLength(messages);expect(state.draft).toEqual(draft);
 expect(h.request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
});
it.each(['questions','proposal','failed','cancelled'])('does not offer 终止 once the turn is %s',async status=>{
 const state=await reopen(status);
 expect(state.canStop).toBe(false);expect(await state.endCurrentTurn()).toBe(false);expect(h.analyst.cancel).not.toHaveBeenCalled();
});
it('keeps the unknown-completion 结束本轮 working next to 终止',async()=>{
 const state=await reopenUnknown();
 expect(state.canEndTurn).toBe(true);expect(state.canStop).toBe(true);
});
it('reports a refused stop (the turn already finished) without pretending it ended',async()=>{
 let state=await reopen('generating');
 h.analyst.cancel.mockRejectedValue(new HttpResponseError(409,'conflict','x'));
 expect(await state.endCurrentTurn()).toBe(false);state=render();
 expect(state.turn?.status).toBe('generating');expect(state.error).toContain('尚未确认本轮已经结束');expect(state.readIssue).toBe(true);
});

describe('the composer is open whenever no turn is running', () => {
  it('survives the revision race of a routed turn: evidence for a newer revision is re-read, not an error', async () => {
    vi.useFakeTimers();
    let state = await reopenUnknown('generating', 'pending');await effects();
    const original = state.turn!;
    h.analyst.executionStatus.mockImplementation(async (_conversation, current) => ({conversation_id: current.conversation_id, turn_id: current.id, turn_revision: current.revision, execution_state: 'completed', diagnostic_code: null, completed_at: stamp}));
    h.analyst.executionStatus.mockRejectedValueOnce(new DataError('conflict', '证据与当前修订不一致'));
    h.analyst.turn.mockResolvedValueOnce({...original, status: 'generating'}).mockResolvedValue({...original, status: 'questions', revision: original.revision + 2, questions: ['请问改成什么名称？']});
    await vi.advanceTimersByTimeAsync(300);state = render();await effects();
    expect(state.turn?.status).toBe('questions');expect(state.readIssue).toBe(false);expect(state.error).toBe('');
    expect(state.sendBlocked).toBe(false);expect(state.canStop).toBe(false);
  });
  it.each([['questions', 'result_pending'], ['questions', 'unknown'], ['questions', 'pending'], ['proposal', 'result_pending'], ['failed', 'unknown'], ['failed', 'blocked'], ['cancelled', 'unknown']])('does not block after a %s turn whose evidence says %s', async (status, evidence) => {
    const state = await reopenUnknown(status, evidence);
    expect(state.sendBlocked).toBe(false);expect(state.inputBlocked).toBe(false);
    expect(h.request.mock.calls.filter(call => call[1] === 'POST')).toHaveLength(0);
  });
  it('does not block after a reply turn (a bubble, never a question)', async () => {
    const retained = await h.analyst.send();
    h.analyst.send.mockResolvedValue({...retained, execution_kind: 'provider_execution', revision: 4, status: 'questions', questions: ['你好！'], provider_result: {reply: true, response: {kind: 'questions', questions: ['你好！']}}});
    h.analyst.executionStatus.mockImplementation(async (_conversation, current) => ({conversation_id: current.conversation_id, turn_id: current.id, turn_revision: current.revision, execution_state: 'completed', diagnostic_code: null, completed_at: stamp}));
    const state = await reopen('questions');
    expect(state.sendBlocked).toBe(false);
  });
  it.each(['accepted', 'generating'])('still waits, and offers 终止, while a turn is %s', async status => {
    const state = await reopen(status);
    expect(state.sendBlocked).toBe(true);expect(state.canStop).toBe(true);
  });
  it('a send whose outcome was unknown is never re-sent, and the composer opens once the read shows a finished turn', async () => {
    h.request.mockImplementation(async (_path: string, method?: string) => {if (method === 'POST') throw new DataError('network', 'Synthetic response loss');return q;});
    let state = await mount();expect(await state.send('Synthetic business', 'Synthetic requirement')).toBe(true);state = render();
    expect(state.dispatchIssue).toBe(true);expect(state.sendBlocked).toBe(true);
    const accepted = state.turn!;
    h.analyst.turn.mockResolvedValue({...accepted, execution_kind: 'provider_execution', status: 'questions', revision: 4, questions: ['谁审批？']});
    h.analyst.executionStatus.mockImplementation(async (_conversation, current) => ({conversation_id: current.conversation_id, turn_id: current.id, turn_revision: current.revision, execution_state: 'result_pending', diagnostic_code: null, completed_at: stamp}));
    await state.readAnalysis();state = render();
    expect(state.turn?.status).toBe('questions');expect(state.sendBlocked).toBe(false);
    expect(h.request.mock.calls.filter(call => call[1] === 'POST')).toHaveLength(1);
  });
});
