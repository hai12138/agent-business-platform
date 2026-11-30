import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {adaptBusiness,decodeBlueprint} from '../data/business-api';
import type {AnalystProposal} from '../data/analyst-contract';
import {Button,Input,Modal,Radio,Textarea} from '../ui/components';
import {BusinessInterview} from './BusinessWorkspace';
import {AnalystQuestionCard} from './AnalystQuestionCard';
import {AnalystProposalReview} from './AnalystProposalReview';
import {AnalystProposalRevision} from './AnalystProposalRevision';

const h=vi.hoisted(()=>({
 state:{} as Record<string,unknown>,clock:0,lane:'page',cursor:0,capture:false,
 states:{} as Record<string,unknown[]>,effects:[] as (()=>void)[],cleanups:new Set<()=>void>(),
 send:vi.fn<(name:string,text:string)=>Promise<boolean>>(),bind:vi.fn<()=>Promise<boolean>>(),
 end:vi.fn<()=>Promise<boolean>>(),next:vi.fn<()=>Promise<boolean>>(),decide:vi.fn<()=>Promise<boolean>>(),
}));
vi.mock('../data/access',async original=>{const actual=await original<typeof import('../data/access')>();return {...actual,accessToken:new actual.MemoryAccessToken(()=>h.clock)};});
vi.mock('./useAnalystInterview',()=>({useAnalystInterview:()=>h.state}));
vi.mock('../data/hooks',()=>({useBusinessRecords:()=>({rows:[],reload:()=>undefined}),useRecords:()=>({rows:[]})}));
vi.mock('./BusinessAgentShared',()=>({useWorkspaceCommand:()=>({busy:false}),BlueprintProjection:()=>null,useLaneNames:()=>undefined,ExpandableDiagram:({children}:{children:unknown})=>children,ReadinessSummary:()=>null,useBusinessReadiness:()=>({})}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
  useState:(initial:unknown)=>{
   if(!h.capture)return actual.useState(initial);
   const slots=h.states[h.lane]??=[],i=h.cursor++;if(!(i in slots))slots[i]=typeof initial==='function'?initial():initial;
   return [slots[i],(next:unknown)=>{slots[i]=typeof next==='function'?next(slots[i]):next;}];
  },
  useRef:(initial:unknown)=>{
   if(!h.capture)return actual.useRef(initial);const slots=h.states[h.lane]??=[],i=h.cursor++;
   if(!(i in slots))slots[i]={current:initial};return slots[i];
  },
  useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>{
   if(!h.capture)return actual.useSyncExternalStore(...args);
   const slots=h.states[h.lane]??=[],i=h.cursor++;
   if(!(i in slots)){slots[i]=true;const stop=args[0](()=>{});h.cleanups.add(stop);}
   return args[1]();
  },
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{
   if(!h.capture)return actual.useEffect(effect,deps);
   const slots=h.states[h.lane]??=[],i=h.cursor++,old=slots[i] as {deps:unknown[];cleanup?:()=>void}|undefined;
   if(!old||deps.some((value,j)=>!Object.is(value,old.deps[j]))){
    const entry={deps,cleanup:undefined as (()=>void)|undefined};slots[i]=entry;
    h.effects.push(()=>{old?.cleanup?.();if(old?.cleanup)h.cleanups.delete(old.cleanup);const cleanup=effect();if(cleanup){entry.cleanup=cleanup;h.cleanups.add(cleanup);}});
   }
  },
 };
});
const id=(n:number)=>'a8960000-0000-4000-8000-'+String(n).padStart(12,'0');
const blueprint=decodeBlueprint({
 schema_version:'4',metadata:{name:'合成业务',purpose:'输入保留'},
 workflow:{id:id(10),revision:1,bpmn_xml:'<definitions/>',nodes:[{id:id(11),name:'合成审核',kind:'human_task',role_requirement_id:id(12),capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:'审核员',capability_need:null}]},
 fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],
 requirements:[{id:id(12),kind:'business_role',description:'审核员',source_node_id:id(11),origin:'business_interview',mandatory:true,confirmed:true}],
 bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]},
});
const draft=adaptBusiness({id:id(1),draft_id:id(2),owner_id:id(3),revision:1,blueprint,created_at:'2026-10-20T00:00:00Z',updated_at:'2026-10-20T00:00:00Z'});
const proposal:AnalystProposal={id:id(30),business_id:id(1),base_revision:1,interview:{statement:'合成提案',operations:[]},proposed:{...blueprint,metadata:{...blueprint.metadata,purpose:'合成修改后的业务目标'}},diff:[{section:'metadata',before:'输入保留',after:'合成修改后的业务目标'}],actor_id:id(3),created_at:'2026-10-20T00:00:00Z',trace_id:id(31),status:'pending',provider:'deterministic'};
function capture(render:()=>ReactNode,lane='page'){
 h.capture=true;h.cursor=0;h.lane=lane;h.states[lane]??=[];try{return render();}finally{h.capture=false;}
}
const page=()=>capture(()=>BusinessInterview());
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{
 return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','actions','footer'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);
}
function find<T>(node:ReactNode,type:unknown,predicate:(props:T)=>boolean=()=>true):ReactElement<T>{
 const element=elements(node).find(row=>row.type===type&&predicate(row.props as T));if(!element)throw Error('Actual component missing');return element as ReactElement<T>;
}
function button(node:ReactNode,label:string){return find<Parameters<typeof Button>[0]>(node,Button,props=>Children.toArray(props.children).join('')===label);}
function click(label:string){button(page(),label).props.onClick?.({} as never);}
const modal=(title:string)=>find<Parameters<typeof Modal>[0]>(page(),Modal,props=>props.title===title);
const review=()=>find<Parameters<typeof AnalystProposalReview>[0]>(page(),AnalystProposalReview);
const composer=()=>find<Parameters<typeof Textarea>[0]>(page(),Textarea,props=>props['aria-label']==='补充说明');
function type(text:string){composer().props.onChange?.({target:{value:text}} as ChangeEvent<HTMLTextAreaElement>);}
function submit(){find<{onSubmit:(event:{preventDefault:()=>void})=>void}>(page(),'form').props.onSubmit({preventDefault:()=>{}});}
async function flush(){for(let round=0;round<3;round++){page();for(const effect of h.effects.splice(0))effect();for(let i=0;i<12;i++)await Promise.resolve();}}
function deferred(){
 let resolve!:(value:boolean)=>void,reject!:(reason:unknown)=>void;
 const promise=new Promise<boolean>((done,failed)=>{resolve=done;reject=failed;});return {promise,resolve,reject};
}
function lose(){h.clock+=60000;expect(accessToken.checkAvailability()).toBe(false);}
function recover(){expect(accessToken.rotate('synthetic-interview-renewed',60,accessToken.credentialSnapshot())).toBe(true);}
beforeEach(()=>{
 h.clock=0;h.states={};h.effects=[];h.cleanups.clear();h.capture=false;h.cursor=0;vi.clearAllMocks();
 for(const action of [h.send,h.bind,h.end,h.next,h.decide])action.mockReset().mockResolvedValue(true);
 accessToken.clear();accessToken.accept('synthetic-interview',60);
 h.state={draft,messages:[],roles:[{id:id(20),name:'合成审核员',usable:true,coverage:[],version:'1'}],models:[],modelId:'',api:true,busy:false,loading:false,sessionKey:'synthetic:one',sendBlocked:false,inputBlocked:false,waiting:false,rolesLoading:false,rolesError:'',conversation:{status:'active'},readiness:{facts:[]},canEndTurn:true,canStartNewRound:true,send:h.send,bindRole:h.bind,endCurrentTurn:h.end,startNewRound:h.next,decide:h.decide,proposal};
 vi.stubGlobal('fetch',vi.fn(()=>{throw Error('network forbidden');}));
});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup();h.cleanups.clear();expect(fetch).not.toHaveBeenCalled();vi.unstubAllGlobals();accessToken.clear();});

it.each(['send','end','next','bind','decide','revise'] as const)('isolates late %s success through loss and recovery',async kind=>{
 const pending=deferred();await flush();type('合成未发送输入');
 if(kind==='send'){h.send.mockReturnValueOnce(pending.promise);submit();}
 else if(kind==='end'){h.end.mockReturnValueOnce(pending.promise);click('结束本轮，保留记录');click('确认结束本轮');}
 else if(kind==='next'){h.next.mockReturnValueOnce(pending.promise);click('保留记录，开始新一轮');click('确认准备新一轮');}
 else if(kind==='bind'){
  h.bind.mockReturnValueOnce(pending.promise);click('指定已有角色');
  find<Parameters<typeof Radio>[0]>(page(),Radio).props.onChange?.({} as ChangeEvent<HTMLInputElement>);click('确认角色映射');
 }else{
  click('查看变更提案');const props=review().props;
  if(kind==='decide'){h.decide.mockReturnValueOnce(pending.promise);void props.onDecide(true).then(ok=>{if(ok)props.onClose();});}
  else{h.send.mockReturnValueOnce(pending.promise);void props.onRevise!('合成修改').then(ok=>{if(ok)props.onClose();});}
 }
 lose();recover();await flush();type('恢复后仍未发送');pending.resolve(true);await flush();
 expect(composer().props.value).toBe('恢复后仍未发送');
 if(kind==='end')expect(modal('结束本轮分析').props.open).toBe(true);
 if(kind==='next')expect(modal('保留记录，开始新一轮').props.open).toBe(true);
 if(kind==='bind')expect(modal('确认业务角色映射').props.open).toBe(true);
 if(kind==='decide'||kind==='revise')expect(review().props.open).toBe(true);
 expect(h.send.mock.calls.length+h.end.mock.calls.length+h.next.mock.calls.length+h.bind.mock.calls.length+h.decide.mock.calls.length).toBe(1);
});
it.each([['end','结束本轮，保留记录','确认结束本轮','结束本轮分析'],['next','保留记录，开始新一轮','确认准备新一轮','保留记录，开始新一轮']] as const)('closes %s only on a current true result',async(kind,open,confirm,title)=>{
 await flush();const action=kind==='end'?h.end:h.next;action.mockResolvedValueOnce(false);click(open);click(confirm);await flush();
 expect(modal(title).props.open).toBe(true);action.mockResolvedValueOnce(true);click(confirm);await flush();
 expect(elements(page()).some(row=>row.type===Modal&&row.props.title===title)).toBe(false);
});
it('preserves an open role dialog and its search when recovery has no current candidates',async()=>{
 await flush();click('指定已有角色');
 const search=()=>find<Parameters<typeof Input>[0]>(page(),Input,props=>props.placeholder?.startsWith('搜索已有角色')===true);
 find<Parameters<typeof Radio>[0]>(page(),Radio).props.onChange?.({} as ChangeEvent<HTMLInputElement>);
 search().props.onChange?.({target:{value:'合成搜索'}} as ChangeEvent<HTMLInputElement>);
 lose();h.state.roles=[];h.state.rolesLoading=true;await flush();expect(modal('确认业务角色映射').props.open).toBe(true);
 expect(search().props.value).toBe('合成搜索');recover();h.state.rolesLoading=false;await flush();
 expect(modal('确认业务角色映射').props.open).toBe(true);expect(button(page(),'确认角色映射').props.disabled).toBe(true);
 button(page(),'确认角色映射').props.onClick?.({} as never);await flush();expect(h.bind).not.toHaveBeenCalled();
});
it.each([true,false])('releases the actual proposal editor waiting on loss without replay (late success=%s)',async success=>{
 await flush();click('查看变更提案');const pending=deferred();h.send.mockReturnValueOnce(pending.promise);
 const revision=()=>{
  const editable=AnalystProposalReview(review().props) as ReactElement<Record<string,unknown>>;
  const dialog=capture(()=>(editable.type as (props:Record<string,unknown>)=>ReactNode)(editable.props),'review');
  const props=find<Parameters<typeof AnalystProposalRevision>[0]>(dialog,AnalystProposalRevision).props;
  return capture(()=>AnalystProposalRevision(props),'revision');
 };
 find<Parameters<typeof Textarea>[0]>(revision(),Textarea).props.onChange?.({target:{value:'合成修改要求'}} as ChangeEvent<HTMLTextAreaElement>);
 button(revision(),'重新生成方案').props.onClick?.({} as never);expect(button(revision(),'重新生成方案').props.busy).toBe(true);
 h.state.readIssue=true;lose();await flush();expect(button(revision(),'重新生成方案').props.busy).toBe(false);
 expect(find<Parameters<typeof Textarea>[0]>(revision(),Textarea).props).toMatchObject({value:'合成修改要求',disabled:false});
 recover();await flush();pending.resolve(success);await flush();expect(review().props.open).toBe(true);expect(h.send).toHaveBeenCalledOnce();
});
it('keeps name, composition and dialogs through healthy rotation but clears them on a new identity',async()=>{
 h.state.draft=undefined;await flush();
 find<Parameters<typeof Input>[0]>(page(),Input,props=>props.required===true).props.onChange?.({target:{value:'合成名称'}} as ChangeEvent<HTMLInputElement>);
 type('合成普通输入');click('结束本轮，保留记录');
 expect(accessToken.rotate('synthetic-healthy',60,accessToken.credentialSnapshot())).toBe(true);await flush();
 expect(find<Parameters<typeof Input>[0]>(page(),Input,props=>props.required===true).props.value).toBe('合成名称');
 expect(composer().props.value).toBe('合成普通输入');expect(modal('结束本轮分析').props.open).toBe(true);
 accessToken.accept('synthetic-other-human',60);h.state.sessionKey='synthetic:two';await flush();
 expect(composer().props.value).toBe('');expect(find<Parameters<typeof Input>[0]>(page(),Input,props=>props.required===true).props.value).toBe('');
 expect(elements(page()).some(row=>row.type===Modal&&row.props.title==='结束本轮分析')).toBe(false);expect(h.send).not.toHaveBeenCalled();
});
it('rejects an old scope after identity ABA and releases a pending UI result on unmount',async()=>{
 await flush();const old=review().props.onRevise!,pending=deferred();h.send.mockReturnValueOnce(pending.promise);
 const answer=old('合成修改');let resolved:unknown;void answer.then(value=>{resolved=value;});
 h.state.sessionKey='synthetic:two';page();h.state.sessionKey='synthetic:one';page();
 pending.resolve(true);await flush();expect(await answer).toBe(false);
 const held=deferred();h.send.mockReturnValueOnce(held.promise);const latest=review().props.onRevise!('仍在等待');void latest.then(value=>{resolved=value;});
 for(const cleanup of h.cleanups)cleanup();h.cleanups.clear();for(let i=0;i<12;i++)await Promise.resolve();
 expect(resolved).toBe(false);held.resolve(true);expect(await latest).toBe(false);
});
it('checks ownership again after synchronous expiry recovery before dispatch',async()=>{
 await flush();type('合成输入');const oldSubmit=find<{onSubmit:(event:{preventDefault:()=>void})=>void}>(page(),'form').props.onSubmit;
 const stop=accessToken.subscribe(()=>{if(!accessToken.isAvailable())recover();});
 try{h.clock=60000;oldSubmit({preventDefault:()=>{}});await flush();expect(h.send).not.toHaveBeenCalled();expect(composer().props.value).toBe('合成输入');}
 finally{stop();}
});

const questionCard=()=>find<Parameters<typeof AnalystQuestionCard>[0]>(page(),AnalystQuestionCard).props;
async function questionPage(){
 h.state.turn={id:id(400),revision:3,status:'questions',questions:['谁负责？','还需要什么？']};
 h.state.modelQualification={runtime_eligible:true};await flush();
}
function answerQuestions(){
 questionCard().onAnswer('1',{kind:'custom',text:'申请人'});
 questionCard().onShow(1);questionCard().onAnswer('2',{kind:'custom',text:'保留记录'});questionCard().onShow(2);
}
it('submits one card message through the shared action lock and preserves ordinary input',async()=>{
 await questionPage();type('普通输入尚未提交');answerQuestions();
 expect(h.send).not.toHaveBeenCalled();expect(questionCard().draft.page).toBe(2);
 const pending=deferred();h.send.mockReturnValueOnce(pending.promise);
 const submitCard=questionCard().onSubmit;submitCard();submitCard();submit();
 expect(h.send).toHaveBeenCalledExactlyOnceWith('',`回答问题（来源 ${id(400)}，修订 3）\n1. 申请人\n2. 保留记录`);
 h.state.turn={id:id(401),revision:1,status:'accepted'};pending.resolve(true);await flush();
 expect(composer().props.value).toBe('普通输入尚未提交');expect(questionCard().draft.retired).toBe(true);
 questionCard().onSubmit();expect(h.send).toHaveBeenCalledOnce();
});
it('does not append card answers to ordinary text and retires the old set on free-text acceptance',async()=>{
 await questionPage();answerQuestions();type('独立补充说明');submit();
 expect(h.send).toHaveBeenCalledExactlyOnceWith('','独立补充说明');
 h.state.turn={id:id(402),revision:1,status:'generating'};await flush();
 expect(questionCard().draft.retired).toBe(true);expect(composer().props.value).toBe('');
 expect(questionCard().draft.answers['1']).toEqual({kind:'custom',text:'申请人'});
});
it.each(['sendBlocked','modelLoading','archived','unqualified'])('honors the original %s gate on card submission',async gate=>{
 await questionPage();answerQuestions();
 if(gate==='archived')h.state.conversation={status:'archived'};
 else if(gate==='unqualified')h.state.modelQualification={runtime_eligible:false,runtime_blocker:"not_tested"};
 else h.state[gate]=true;
 expect(questionCard().submitBlocked).toBe(true);questionCard().onSubmit();await flush();expect(h.send).not.toHaveBeenCalled();
});
it('does not send incomplete answers and retains parent answers while the child is hidden',async()=>{
 await questionPage();questionCard().onAnswer('1',{kind:'custom',text:'未完成'});questionCard().onShow(2);
 questionCard().onSubmit();expect(h.send).not.toHaveBeenCalled();
 h.state.loading=true;expect(elements(page()).some(row=>row.type===AnalystQuestionCard)).toBe(false);
 h.state.loading=false;expect(questionCard().draft.answers['1']).toEqual({kind:'custom',text:'未完成'});
 expect(questionCard().draft.page).toBe(2);
});

it('retires an accepted card even when later history reading returns false',async()=>{
 await questionPage();answerQuestions();type('普通输入保留');
 const pending=deferred();h.send.mockReturnValueOnce(pending.promise);questionCard().onSubmit();
 h.state.turn={id:id(403),revision:1,status:'accepted'};h.state.readIssue=true;h.state.sendBlocked=true;
 pending.resolve(false);await flush();
 expect(questionCard().draft.retired).toBe(true);expect(composer().props.value).toBe('普通输入保留');
 expect(questionCard().draft.answers['2']).toEqual({kind:'custom',text:'保留记录'});
 questionCard().onSubmit();expect(h.send).toHaveBeenCalledOnce();
});
it('preserves unknown answers through recovery but uses the original write lock until readback',async()=>{
 await questionPage();answerQuestions();h.send.mockResolvedValueOnce(false);questionCard().onSubmit();
 h.state.readIssue=true;h.state.sendBlocked=true;await flush();
 const answers=questionCard().draft.answers;lose();await flush();
 expect(questionCard().readOnly).toBe(true);recover();await flush();
 expect(questionCard().draft.answers).toBe(answers);expect(questionCard().draft.retired).toBe(false);
 questionCard().onSubmit();expect(h.send).toHaveBeenCalledOnce();
 h.state.turn={id:id(404),revision:1,status:'accepted'};await flush();
 expect(questionCard().draft.retired).toBe(true);expect(questionCard().draft.answers).toBe(answers);
});
it('retains the same answers and page on healthy renewal without any send',async()=>{
 await questionPage();answerQuestions();questionCard().onShow(0);const answers=questionCard().draft.answers;
 expect(accessToken.rotate('synthetic-card-renewal',60,accessToken.credentialSnapshot())).toBe(true);await flush();
 expect(questionCard().draft.answers).toBe(answers);expect(questionCard().draft.page).toBe(0);expect(h.send).not.toHaveBeenCalled();
});
it.each(['synthetic:other-conversation','synthetic:other-human'])('clears answers and isolates a late submit on %s',async scope=>{
 await questionPage();answerQuestions();const old=questionCard(),pending=deferred();h.send.mockReturnValueOnce(pending.promise);old.onSubmit();
 h.state.sessionKey=scope;await flush();expect(questionCard().draft.answers).toEqual({});
 questionCard().onAnswer('1',{kind:'custom',text:'新的私有回答'});pending.resolve(true);await flush();
 expect(questionCard().draft.answers).toEqual({'1':{kind:'custom',text:'新的私有回答'}});
 old.onSubmit();old.onAnswer('1',{kind:'custom',text:'晚回调'});expect(h.send).toHaveBeenCalledOnce();
 expect(questionCard().draft.answers['1']).toEqual({kind:'custom',text:'新的私有回答'});
});
it('cancels a waiting UI callback on auth loss without automatically resending after recovery',async()=>{
 await questionPage();answerQuestions();const pending=deferred();h.send.mockReturnValueOnce(pending.promise);
 questionCard().onSubmit();lose();h.state.sendBlocked=true;h.state.readIssue=true;await flush();recover();await flush();
 pending.resolve(true);await flush();expect(questionCard().draft.retired).toBe(false);
 expect(questionCard().draft.answers['1']).toEqual({kind:'custom',text:'申请人'});
 questionCard().onSubmit();expect(h.send).toHaveBeenCalledOnce();
});
