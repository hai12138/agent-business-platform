import { Children,createElement,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { ConversationRuntimeClient,type PreparedActionOffer,type RuntimeActionReceipt } from '../data/conversation-runtime';
import { Button } from '../ui/components';
import { navigate } from '../ui/router';
import { receiptLabel, RealOrdinaryConversation, RealOrdinaryPortal } from './RealOrdinaryConversation';

it('labels a pending receipt as unfinished', () => {
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'pending' })).toContain('尚未成功');
  expect(receiptLabel({ invocationId: 'a1100000-0000-4000-8000-000000000001', state: 'succeeded' })).toBe('当前回执已成功');
});

it('keeps ordinary portal and conversation free of a candidate entry and a success claim', () => {
  const portal = renderToStaticMarkup(createElement(RealOrdinaryPortal));
  const conversation = renderToStaticMarkup(createElement(RealOrdinaryConversation));
  expect(portal).toContain('候选测试会话不会出现');
  expect(portal).not.toContain('agent-test');
  expect(conversation).toContain('待处理回执不是办理成功');
  expect(conversation).not.toContain('当前回执已成功');
  expect(conversation).toContain('请从门户进入');
});


const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[],location:'/portal'}));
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
beforeEach(()=>{reset();h.location='/portal';vi.stubGlobal('window',{setTimeout,clearTimeout});});
afterEach(()=>{reset();vi.restoreAllMocks();vi.unstubAllGlobals();});

it('localizes the ordinary portal while keeping entry names, exact version and original open payload',async()=>{
 const runtime=client(),open=vi.spyOn(runtime,'open').mockResolvedValue({...saved,channel:'h5'}),original=structuredClone(entry),view=()=>capture(()=>RealOrdinaryPortal({mobile:true,client:runtime}));const tree=await mount(view),html=renderToStaticMarkup(tree);
 for(const text of ['智能体门户','当前平台用户','智能体 / 版本','能力范围','固定智能体版本','本智能体 · 我的工作','当前测试环境受众','部署受众','智能体访问策略','用户权限 / 渠道','同一组运行时任务和业务实例','Original Agent（虚构）','Original TEST purpose（虚构）','Original Query（虚构）',entry.versionId])expect(html).toContain(text);
 expect(runtime.entries).toHaveBeenCalledExactlyOnceWith('h5',100,0);expect(open).not.toHaveBeenCalled();await button(tree,'进入对话').props.onClick?.({} as never);await flush();
 expect(open).toHaveBeenCalledExactlyOnceWith({configurationId:entry.configurationId,channel:'h5',title:entry.name,idempotencyKey:expect.stringMatching(/^open-/)});expect(navigate).toHaveBeenCalledExactlyOnceWith('/h5?conversation='+saved.id);expect(entry).toEqual(original);
});
it('adds Chinese context to pure read codes and keeps arbitrary diagnostics unchanged without creating a conversation',async()=>{
 for(const message of ['CONVERSATION_READ_UNKNOWN','Original diagnostic sentence（虚构）']){
  reset();const runtime=client(),error=new Error(message),open=vi.spyOn(runtime,'open');vi.mocked(runtime.subject).mockRejectedValue(error);const view=()=>capture(()=>RealOrdinaryPortal({client:runtime}));const tree=await mount(view),html=renderToStaticMarkup(tree);
  expect(html).toContain(message==='CONVERSATION_READ_UNKNOWN'?'操作未完成，请核对当前状态（错误码：CONVERSATION_READ_UNKNOWN）':message);expect(open).not.toHaveBeenCalled();expect(error.message).toBe(message);
 }
});
it('shows retained task and receipt labels without changing facts or automatically confirming or sending messages',async()=>{
 h.location='/conversation/'+saved.agentId+'?conversation='+saved.id;const runtime=client();const offer:PreparedActionOffer={id:uuid('7'),integrityHash:'b'.repeat(64),conversationRevision:3,taskId:uuid('8'),conversationId:saved.id,turnId:uuid('9'),request:{publication_id:uuid('4'),target:{kind:'task_action',task_id:uuid('8')},fields:{},expected_conversation_revision:3,expected_task_revision:4,idempotency_key:'original-offer'}};
 const receipt:RuntimeActionReceipt={invocationId:uuid('7'),state:'pending'},retained={kind:'action' as const,offer,confirmationId:uuid('7'),confirmationKey:'original-confirm',receipt},before=structuredClone(retained);
 vi.mocked(runtime.messages).mockResolvedValue([{id:uuid('7'),turnId:uuid('9'),text:'Original message（虚构）'}]);vi.spyOn(runtime,'turnStatus').mockResolvedValue({id:uuid('9'),conversationId:saved.id,revision:3,turnRevision:2,status:'failed'});vi.spyOn(runtime,'operations').mockResolvedValue([retained]);const confirm=vi.spyOn(runtime,'confirm'),send=vi.spyOn(runtime,'send'),prepare=vi.spyOn(runtime,'prepareOffer');
 const view=()=>capture(()=>RealOrdinaryConversation({client:runtime})),tree=await mount(view),html=renderToStaticMarkup(tree);
 for(const text of ['人工任务 '+offer.taskId,'当前回执尚未成功：等待处理','Original message（虚构）','对话与查询不自动执行业务动作','平台用户：'+saved.ownerId,'打开我的工作','本轮回复失败，不会自动重试模型调用'])expect(html).toContain(text);
 expect(confirm).not.toHaveBeenCalled();expect(send).not.toHaveBeenCalled();expect(prepare).not.toHaveBeenCalled();expect(retained).toEqual(before);expect(button(tree,'确认执行').props.disabled).toBe(true);
});
