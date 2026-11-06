import { Children,createElement,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { ConversationRuntimeClient,type PreparedActionOffer,type RuntimeActionReceipt } from '../data/conversation-runtime';
import { HttpResponseError } from '../data/contracts';
import { ConversationOpeningJournal } from '../data/conversation-opening';
import type { AccountLabel } from '../data/account-labels';
import { Button } from '../ui/components';
import { navigate } from '../ui/router';
import { receiptLabel, RealOrdinaryConversation, RealOrdinaryPortal } from './RealOrdinaryConversation';
import { RuntimeEndUserFrame } from './RuntimeEndUserFrame';

it('labels a pending receipt as unfinished', () => {
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'pending' })).toContain('尚未成功');
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'succeeded' })).toBe('当前回执已成功');
});

it('keeps ordinary portal and conversation free of a candidate entry and a success claim', () => {
  const portal = renderToStaticMarkup(createElement(RealOrdinaryPortal));
  const conversation = renderToStaticMarkup(createElement(RealOrdinaryConversation));
  expect(portal).not.toContain('候选测试会话不会出现');expect(portal).toContain('智能体门户');
  expect(portal).not.toContain('agent-test');
  expect(conversation).toContain("业务操作需单独确认。");
  expect(conversation).not.toContain('当前回执已成功');
  expect(conversation).toContain('请从门户进入');
});


const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[],location:'/portal',labels:vi.fn<(ids:readonly string[],enabled?:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();return {...actual,
  useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]={current:initial};return h.states[index];},
  useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const index=h.cursor++,old=h.states[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>value!==old[i])){h.states[index]=deps;h.effects.push(()=>{h.cleanups[index]?.();const cleanup=effect();if(cleanup)h.cleanups[index]=cleanup;});}},
 };
});
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>h.location,navigate:vi.fn()}));
const uuid=(digit:string)=>'a1100000-0000-4000-8000-00000000000'+digit;
const entry={configurationId:uuid('1'),configurationRevision:2,agentId:uuid('2'),name:'Original Agent（虚构）',description:'Original TEST purpose（虚构）',versionId:uuid('3'),hash:'a'.repeat(64),capabilities:[{publicationId:uuid('4'),name:'Original Query（虚构）',kind:'Query' as const}]};
const saved={id:uuid('5'),ownerId:uuid('6'),agentId:entry.agentId,mode:'runtime' as const,channel:'web' as const,title:'Original Conversation（虚构）',revision:3};
function capture(render:()=>ReactElement){h.capture=true;h.cursor=0;try{const outer=render();return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function button(node:ReactNode,label:string){const found=elements(node).find(element=>element.type===Button&&element.props.children===label);if(!found)throw new Error('Expected button missing');return found as ReactElement<Parameters<typeof Button>[0]>;}
async function flush(){for(let i=0;i<12;i++)await Promise.resolve();}
async function mount(render:()=>ReactElement){for(let i=0;i<4;i++){render();for(const effect of h.effects.splice(0))effect();await flush();}return render();}
function client(){const runtime=new ConversationRuntimeClient({request:async()=>{throw new Error('Unexpected request（虚构）');}});vi.spyOn(runtime,'subject').mockResolvedValue(saved.ownerId);vi.spyOn(runtime,'list').mockResolvedValue([saved]);vi.spyOn(runtime,'entries').mockResolvedValue([entry]);vi.spyOn(runtime,'get').mockResolvedValue(saved);vi.spyOn(runtime,'messages').mockResolvedValue([]);return runtime;}
function reset(){for(const cleanup of h.cleanups)cleanup?.();h.capture=false;h.cursor=0;h.states=[];h.effects=[];h.cleanups=[];}
beforeEach(()=>{reset();h.location='/portal';h.labels.mockReset().mockReturnValue(new Map());vi.stubGlobal('window',{setTimeout,clearTimeout});const storage=new Map<string,string>();vi.stubGlobal('localStorage',{getItem:(key:string)=>storage.get(key)??null,setItem:(key:string,value:string)=>storage.set(key,value),removeItem:(key:string)=>storage.delete(key)});});
afterEach(()=>{reset();vi.restoreAllMocks();vi.unstubAllGlobals();});

it('localizes the ordinary portal while keeping entry names, exact version and original open payload',async()=>{
 const runtime=client(),open=vi.spyOn(runtime,'openReleased').mockResolvedValue({...saved,channel:'h5'}),original=structuredClone(entry),view=()=>capture(()=>RealOrdinaryPortal({mobile:true,client:runtime}));const tree=await mount(view),html=renderToStaticMarkup(tree);
 for(const text of ['智能体门户','当前平台用户','智能体 / 版本','能力范围','固定智能体版本','本智能体 · 我的工作','打开全局我的工作','可用智能体','当前主体','Original Agent（虚构）','Original TEST purpose（虚构）','Original Query（虚构）',entry.versionId])expect(html).toContain(text);
 expect(runtime.entries).toHaveBeenCalledExactlyOnceWith('h5',100,0);expect(open).not.toHaveBeenCalled();await button(tree,'进入对话').props.onClick?.({} as never);await flush();
 expect(open).toHaveBeenCalledExactlyOnceWith({agentId:entry.agentId,configurationId:entry.configurationId,channel:'h5',title:entry.name,idempotencyKey:expect.stringMatching(/^open-/)});expect(navigate).toHaveBeenCalledExactlyOnceWith('/h5?conversation='+saved.id);expect(entry).toEqual(original);
});
it('adds Chinese context to pure read codes and keeps arbitrary diagnostics unchanged without creating a conversation',async()=>{
 for(const message of ['CONVERSATION_READ_UNKNOWN','Original diagnostic sentence（虚构）']){
  reset();const runtime=client(),error=new Error(message),open=vi.spyOn(runtime,'openReleased');vi.mocked(runtime.subject).mockRejectedValue(error);const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));const tree=await mount(view),html=renderToStaticMarkup(tree);
  expect(html).toContain(message==='CONVERSATION_READ_UNKNOWN'?'操作未完成，请核对当前状态（错误码：CONVERSATION_READ_UNKNOWN）':message);expect(open).not.toHaveBeenCalled();expect(error.message).toBe(message);
 }
});
it('does not queue history or entry reads after an abandoned identity read',async()=>{
 const runtime=client();let resolve!:(id:string)=>void;vi.mocked(runtime.subject).mockReturnValue(new Promise(done=>{resolve=done;}));
 const view=()=>capture(()=>RealOrdinaryPortal({mobile:true,client:runtime}));await mount(view);
 expect(runtime.list).not.toHaveBeenCalled();expect(runtime.entries).not.toHaveBeenCalled();
 reset();resolve(saved.ownerId);await flush();
 expect(runtime.list).not.toHaveBeenCalled();expect(runtime.entries).not.toHaveBeenCalled();
});
it('restores an unknown opening after remount and recovers through GET without another POST',async()=>{
 const runtime=client(),open=vi.spyOn(runtime,'openReleased').mockRejectedValue(new Error('Synthetic response lost'));
 const recover=vi.spyOn(runtime,'recoverOpening').mockResolvedValue(saved);
 const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));let tree=await mount(view);
 await button(tree,'进入对话').props.onClick?.({} as never);await flush();tree=view();
 expect(button(tree,'进入对话').props.disabled).toBe(true);expect(renderToStaticMarkup(tree)).toContain('会话结果待核实');
 const key=open.mock.calls[0][0].idempotencyKey;
 reset();tree=await mount(view);expect(button(tree,'进入对话').props.disabled).toBe(true);
 await button(tree,'核实原会话').props.onClick?.({} as never);await flush();
 expect(recover).toHaveBeenCalledExactlyOnceWith(key);expect(open).toHaveBeenCalledOnce();
 expect(navigate).toHaveBeenCalledWith('/conversation/'+saved.agentId+'?conversation='+saved.id);
});
it('keeps 404 and mismatched opening receipts locked without creating another conversation',async()=>{
 const runtime=client(),open=vi.spyOn(runtime,'openReleased').mockRejectedValue(new Error('Synthetic lost'));
 const recover=vi.spyOn(runtime,'recoverOpening').mockRejectedValueOnce(new HttpResponseError(404,'not_found','Synthetic missing')).mockResolvedValue({...saved,ownerId:uuid('9')});
 const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));let tree=await mount(view);
 await button(tree,'进入对话').props.onClick?.({} as never);await flush();
 for(let i=0;i<2;i++){tree=view();await button(tree,'核实原会话').props.onClick?.({} as never);await flush();expect(button(view(),'进入对话').props.disabled).toBe(true);}
 expect(open).toHaveBeenCalledOnce();expect(recover).toHaveBeenCalledTimes(2);expect(navigate).not.toHaveBeenCalled();
});
it('keeps an unresolved opening visible when a slower portal read finishes',async()=>{
 const runtime=client();let resolve!:(rows:typeof entry[])=>void;vi.mocked(runtime.entries).mockReturnValue(new Promise(done=>{resolve=done;}));
 new ConversationOpeningJournal(localStorage).begin({owner:saved.ownerId,agent:saved.agentId,channel:'web',key:'open-'+uuid('1')});
 vi.spyOn(runtime,'recoverOpening').mockRejectedValue(new HttpResponseError(404,'not_found','Synthetic missing'));
 const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));let tree=await mount(view);
 await button(tree,'核实原会话').props.onClick?.({} as never);await flush();
 expect(renderToStaticMarkup(view())).toContain('暂未找到原会话');resolve([entry]);await flush();tree=await mount(view);
 expect(renderToStaticMarkup(tree)).toContain('暂未找到原会话');expect(button(tree,'进入对话').props.disabled).toBe(true);
});
it('does not submit when opening storage fails and preserves a late original result after unmount',async()=>{
 const runtime=client(),open=vi.spyOn(runtime,'openReleased');
 vi.spyOn(localStorage,'setItem').mockImplementation(()=>{throw new Error('Synthetic quota');});
 const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));let tree=await mount(view);
 await button(tree,'进入对话').props.onClick?.({} as never);await flush();expect(open).not.toHaveBeenCalled();expect(button(view(),'进入对话').props.disabled).toBe(true);
 vi.mocked(localStorage.setItem).mockRestore();reset();let resolve!:(value:typeof saved)=>void;open.mockReturnValue(new Promise(done=>{resolve=done;}));
 tree=await mount(view);button(tree,'进入对话').props.onClick?.({} as never);await flush();reset();resolve(saved);await flush();
 tree=await mount(view);expect(button(tree,'进入对话').props.disabled).toBe(true);expect(button(tree,'核实原会话')).toBeDefined();expect(navigate).not.toHaveBeenCalled();
});
it('waits for history before entry discovery and stops an abandoned history continuation',async()=>{
 const runtime=client();let resolve!:(rows:typeof saved[])=>void;vi.mocked(runtime.list).mockReturnValue(new Promise(done=>{resolve=done;}));
 const view=()=>capture(()=>RealOrdinaryPortal({mobile:true,client:runtime}));await mount(view);
 expect(runtime.subject).toHaveBeenCalledOnce();expect(runtime.list).toHaveBeenCalledOnce();expect(runtime.entries).not.toHaveBeenCalled();
 reset();resolve([saved]);await flush();expect(runtime.entries).not.toHaveBeenCalled();
});
it('starts entry discovery only after the current history and identity have been verified',async()=>{
 const runtime=client();let resolve!:(rows:typeof saved[])=>void;vi.mocked(runtime.list).mockReturnValue(new Promise(done=>{resolve=done;}));
 const view=()=>capture(()=>RealOrdinaryPortal({mobile:true,client:runtime}));await mount(view);
 expect(runtime.entries).not.toHaveBeenCalled();resolve([saved]);await flush();const tree=await mount(view);
 expect(runtime.entries).toHaveBeenCalledExactlyOnceWith('h5',100,0);expect(renderToStaticMarkup(tree)).toContain(entry.name);
});
it('shows retained task and receipt labels without changing facts or automatically confirming or sending messages',async()=>{
 h.location='/conversation/'+saved.agentId+'?conversation='+saved.id;const runtime=client();const offer:PreparedActionOffer={id:uuid('7'),integrityHash:'b'.repeat(64),conversationRevision:3,taskId:uuid('8'),conversationId:saved.id,turnId:uuid('9'),request:{publication_id:uuid('4'),target:{kind:'task_action',task_id:uuid('8')},fields:{},expected_conversation_revision:3,expected_task_revision:4,idempotency_key:'original-offer'}};
 const receipt:RuntimeActionReceipt={invocationId:uuid('7'),state:'pending'},retained={kind:'action' as const,offer,confirmationId:uuid('7'),confirmationKey:'original-confirm',receipt},before=structuredClone(retained);
 vi.mocked(runtime.messages).mockResolvedValue([{id:uuid('7'),turnId:uuid('9'),text:'Original message（虚构）'}]);vi.spyOn(runtime,'turnStatus').mockResolvedValue({id:uuid('9'),conversationId:saved.id,revision:3,turnRevision:2,status:'failed'});vi.spyOn(runtime,'operations').mockResolvedValue([retained]);const confirm=vi.spyOn(runtime,'confirm'),send=vi.spyOn(runtime,'send'),prepare=vi.spyOn(runtime,'prepareOffer');
 const view=()=>capture(()=>RealOrdinaryConversation({client:runtime})),tree=await mount(view),html=renderToStaticMarkup(tree);
 for(const text of ['人工任务 '+offer.taskId,'当前回执尚未成功：等待处理','Original message（虚构）','可用操作','平台用户：'+saved.ownerId,'打开我的工作','本轮回复失败，不会自动重试模型调用'])expect(html).toContain(text);
 expect(confirm).not.toHaveBeenCalled();expect(send).not.toHaveBeenCalled();expect(prepare).not.toHaveBeenCalled();expect(retained).toEqual(before);expect(button(tree,'确认执行').props.disabled).toBe(true);
});

function accountView(page:string,mobile:boolean,runtime:ConversationRuntimeClient){
 h.location=page==='portal'?(mobile?'/h5':'/portal'):(mobile?'/h5':'/conversation/'+saved.agentId)+'?conversation='+saved.id;
 return ()=>capture(()=>page==='portal'?RealOrdinaryPortal({mobile,client:runtime}):RealOrdinaryConversation({mobile,client:runtime}));
}
it('recovers a lost query result through retained reads without resending the message or query',async()=>{
 h.location='/conversation/'+saved.agentId+'?conversation='+saved.id;
 const runtime=client(),turn={id:uuid('9'),conversationId:saved.id,revision:3,turnRevision:2,status:'completed' as const};
 const projection={kind:'instances' as const,value:{items:[],next_cursor:null}};
 vi.mocked(runtime.messages).mockResolvedValue([{id:uuid('7'),turnId:turn.id,text:'Original query（虚构）'}]);
 vi.spyOn(runtime,'turnStatus').mockResolvedValue(turn);
 const operations=vi.spyOn(runtime,'operations').mockResolvedValue([]);
 vi.spyOn(runtime,'interactionView').mockResolvedValue({response:{id:uuid('7'),conversationId:saved.id,turnId:turn.id,text:'Original response（虚构）',outcome:'single_match',clarification:null,evidenceKind:'test_adapter'},choices:[{...entry.capabilities[0],description:'Original query（虚构）',projections:[projection]}]});
 const prepare=vi.spyOn(runtime,'prepareQuery').mockResolvedValue({id:uuid('8'),executionId:uuid('0')}),send=vi.spyOn(runtime,'send');
 const receipt=vi.spyOn(runtime,'awaitQueryReceipt').mockRejectedValue(new Error('Synthetic result read lost'));
 const view=()=>capture(()=>RealOrdinaryConversation({client:runtime}));let tree=await mount(view);
 const query=elements(tree).find(element=>element.type===Button&&renderToStaticMarkup(element).includes('Original Query（虚构） · 查询记录'));
 expect(query).toBeDefined();await (query?.props.onClick as ()=>void)();await flush();tree=await mount(view);
 expect(renderToStaticMarkup(tree)).toContain('Synthetic result read lost');
 const retained={kind:'query' as const,id:uuid('8'),executionId:uuid('0'),result:projection};operations.mockResolvedValue([retained]);
 await button(tree,'重新读取本轮记录').props.onClick?.({} as never);await flush();tree=await mount(view);
 const html=renderToStaticMarkup(tree);expect(html).toContain('已保留的查询');expect(html).toContain('当前授权范围内没有记录');expect(html).not.toContain('Synthetic result read lost');
 expect(operations).toHaveBeenCalledTimes(2);expect(operations).toHaveBeenLastCalledWith(saved.id,turn.id,saved.ownerId);
 expect(prepare).toHaveBeenCalledOnce();expect(receipt).toHaveBeenCalledOnce();expect(send).not.toHaveBeenCalled();
});
it.each(['portal','conversation'].flatMap(page=>[false,true].flatMap(mobile=>[true,false].map(available=>({page,mobile,available})))))('shows only the verified account for $page mobile=$mobile available=$available without duplicate Frame reads',async({page,mobile,available})=>{
 const label:AccountLabel=available?{platform_user_id:saved.ownerId,status:'available',username:'Synthetic current account'}:{platform_user_id:saved.ownerId,status:'unavailable',username:null};
 h.labels.mockReturnValue(new Map([[saved.ownerId,label]]));
 const runtime=client(),view=accountView(page,mobile,runtime);view();expect(h.labels).toHaveBeenLastCalledWith([],false);
 const tree=await mount(view),name=available?'Synthetic current account':'账号不可用 · '+saved.ownerId.slice(0,8);
 expect(tree.type).toBe(RuntimeEndUserFrame);expect(tree.props).toMatchObject({subjectId:saved.ownerId,subjectLabel:name,mobile});
 expect(h.labels).toHaveBeenLastCalledWith([saved.ownerId],true);
 const calls=h.labels.mock.calls.length,html=renderToStaticMarkup(tree);
 expect(h.labels).toHaveBeenCalledTimes(calls);expect(html).toContain(name);expect(html).toContain('平台用户：'+saved.ownerId);expect(html).toContain('title="'+saved.ownerId+'"');
 expect(h.labels.mock.calls.filter(([,enabled])=>enabled).every(([ids])=>ids.length===1&&ids[0]===saved.ownerId)).toBe(true);
 expect(runtime.subject).toHaveBeenCalledOnce();
 if(page==='portal'){expect(runtime.list).toHaveBeenCalledOnce();expect(runtime.entries).toHaveBeenCalledExactlyOnceWith(mobile?'h5':'web',100,0);expect(runtime.messages).not.toHaveBeenCalled();}
 else{expect(runtime.get).toHaveBeenCalledExactlyOnceWith(saved.id);expect(runtime.messages).toHaveBeenCalledExactlyOnceWith(saved.id,saved.ownerId);expect(runtime.entries).not.toHaveBeenCalled();}
});
it.each(['portal','conversation'].flatMap(page=>['denied','owner_mismatch'].map(reason=>({page,reason}))))('does not query or display an account for $page when identity is $reason',async({page,reason})=>{
 h.labels.mockReturnValue(new Map([[saved.ownerId,{platform_user_id:saved.ownerId,status:'available',username:'Must stay hidden'}]]));
 const runtime=client(),open=vi.spyOn(runtime,'openReleased');
 if(reason==='denied')vi.mocked(runtime.subject).mockRejectedValue(new Error('Synthetic identity denied'));
 else{vi.mocked(runtime.list).mockResolvedValue([{...saved,ownerId:uuid('0')}]);vi.mocked(runtime.get).mockResolvedValue({...saved,ownerId:uuid('0')});}
 const tree=await mount(accountView(page,false,runtime));expect(tree.props).toMatchObject({subjectId:undefined,subjectLabel:undefined});
 const html=renderToStaticMarkup(tree);expect(html).not.toContain('Must stay hidden');
 expect(html).toContain(reason==='denied'?'Synthetic identity denied':page==='portal'?'会话目录主体不匹配':'会话不属于当前主体');
 expect(h.labels).toHaveBeenLastCalledWith([],false);expect(h.labels.mock.calls.every(([ids,enabled])=>ids.length===0&&!enabled)).toBe(true);
 expect(runtime.messages).not.toHaveBeenCalled();expect(open).not.toHaveBeenCalled();expect(runtime.subject).toHaveBeenCalledOnce();
});
