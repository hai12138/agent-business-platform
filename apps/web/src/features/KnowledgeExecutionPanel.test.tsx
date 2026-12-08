import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {KnowledgeExecutionClient,type KnowledgeBudget,type KnowledgeReceipt,type ProcessingReport} from '../data/knowledge-execution';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import {Button,Checkbox,Input,Select} from '../ui/components';
import {KnowledgeExecutionPanel} from './KnowledgeExecutionPanel';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[]}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,
 useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},
 useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const i=h.cursor++,old=h.slots[i] as unknown[]|undefined;if(!old||deps.some((v,n)=>v!==old[n])){h.slots[i]=deps;h.effects.push(()=>{h.cleanups[i]?.();const cleanup=effect();if(cleanup)h.cleanups[i]=cleanup;});}},
 useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
};});
const asset='11111111-1111-4111-8111-111111111111',generation='22222222-2222-4222-8222-222222222222',id='33333333-3333-4333-8333-333333333333';
const bounds={max_requests:10,max_input_bytes:10000,max_tokens:10000,max_cost_minor:10,request_max_tokens:1000};
const budget:KnowledgeBudget={id,asset_id:asset,generation_id:generation,kind:'process',audience:'owner',owned:true,idempotency_key:id,limit:bounds,usage:{requests:0,input_bytes:0,tokens:0,cost_minor:0},currency:'CNY',expires_at:'2026-11-05T00:00:00Z',expired:false};
const report={command_id:id,generation_id:generation,sources:[{file_id:asset,citations:[{file_id:asset,quote:'处理完成后关闭工单。',start:0,end:33,original_bytes:true,locations:[{kind:'original',number:1,start:0,end:33}]}]}]} as ProcessingReport;
const receipt=(status:KnowledgeReceipt['state']['status']='completed',kind:'process'|'retrieve'='process'):KnowledgeReceipt=>({command:{id,actor_id:id,asset_id:asset,source_revision:2,generation_id:generation,kind},state:{command_id:id,revision:1,status,result:kind==='process'?report:{hits:[]}}} as KnowledgeReceipt);
let client:KnowledgeExecutionClient;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode)]:[]);}
function text(node:ReactNode):string{return Children.toArray(node).map(child=>isValidElement<Record<string,unknown>>(child)?text(child.props.children as ReactNode):String(child)).join('');}
function view(extra:Partial<Parameters<typeof KnowledgeExecutionPanel>[0]>={}){h.capture=true;h.cursor=0;try{return KnowledgeExecutionPanel({assetId:asset,generationId:generation,revision:2,client,...extra});}finally{h.capture=false;}}
function effects(){for(const effect of h.effects.splice(0))effect();}
async function flush(){for(let i=0;i<24;i++)await Promise.resolve();}
async function mount(extra:Partial<Parameters<typeof KnowledgeExecutionPanel>[0]>={}){view(extra);effects();await flush();return view(extra);}
function button(node:ReactNode,label:string){const row=elements(node).find(e=>e.type===Button&&text(e.props.children as ReactNode)===label);expect(row).toBeDefined();return row!;}
function click(node:ReactNode,label:string){(button(node,label).props.onClick as ()=>void)();}
function change(node:ReactNode,type:unknown,index:number,value:string|boolean){const row=elements(node).filter(e=>e.type===type)[index];expect(row).toBeDefined();(row.props.onChange as (event:unknown)=>void)({target:{value,checked:value}});}
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];h.cleanups=[];accessToken.accept('synthetic-normal-ui',600);client=new KnowledgeExecutionClient({request:async()=>null});vi.spyOn(client,'pending').mockReturnValue(null);vi.spyOn(client,'budgets').mockResolvedValue({items:[budget],next_offset:null});vi.spyOn(client,'restore').mockResolvedValue(null);vi.spyOn(client,'publication').mockResolvedValue(null);});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();accessToken.clear();});
it('starts processing without any user-created budget and never twice',async()=>{
 const start=vi.spyOn(client,'start').mockResolvedValue(receipt('queued'));await mount();expect(start).not.toHaveBeenCalled();expect(button(view(),'开始处理来源').props.disabled).toBe(false);click(view(),'开始处理来源');click(view(),'开始处理来源');await flush();expect(start).toHaveBeenCalledExactlyOnceWith(asset,generation,undefined,'process');
});
it('never auto-confirms publication after a completed report',async()=>{
 vi.mocked(client.restore).mockImplementation(async(_a,_g,kind)=>kind==='process'?receipt():null);vi.spyOn(client,'report').mockResolvedValue({report,digest:'a'.repeat(64)});const publish=vi.spyOn(client,'publish').mockResolvedValue({id,asset_id:asset,source_revision:2,generation_id:generation,command_id:id,report_digest:'a'.repeat(64),actor_id:id,idempotency_key:id,created_at:'2026-11-04T00:00:00Z'});
 await mount();click(view(),'发布知识修订');await flush();expect(button(view(),'确认发布').props.disabled).toBe(true);click(view(),'确认发布');await flush();expect(publish).not.toHaveBeenCalled();change(view(),Checkbox,0,true);click(view(),'确认发布');await flush();expect(publish).toHaveBeenCalledExactlyOnceWith(asset,2,report,'a'.repeat(64));
});
it('unknown original execution locks a new processing command and offers only same-id continuation',async()=>{
 vi.mocked(client.restore).mockImplementation(async(_a,_g,kind)=>kind==='process'?receipt('unknown'):null);const start=vi.spyOn(client,'start'),resume=vi.spyOn(client,'resume').mockResolvedValue(receipt('unknown'));await mount();expect(button(view(),'开始处理来源').props.disabled).toBe(true);click(view(),'开始处理来源');click(view(),'继续核实原请求');await flush();expect(start).not.toHaveBeenCalled();expect(resume).toHaveBeenCalledExactlyOnceWith(asset,id);
});
it('completed no-hit is displayed as an empty result, with no generated business answer',async()=>{
 vi.mocked(client.restore).mockImplementation(async(_a,_g,kind)=>kind==='retrieve'?receipt('completed','retrieve'):null);await mount();expect(renderToStaticMarkup(view())).toContain('未命中相关原文');
});
it('retrieve-only mode shows just the question, the search button and the hits',async()=>{
 vi.mocked(client.restore).mockImplementation(async(_a,_g,kind)=>kind==='retrieve'?receipt('completed','retrieve'):receipt());
 vi.mocked(client.publication).mockResolvedValue({id,asset_id:asset,source_revision:2,generation_id:generation,command_id:id,report_digest:'a'.repeat(64),actor_id:id,idempotency_key:id,created_at:'2026-11-04T00:00:00Z'});
 const start=vi.spyOn(client,'start').mockResolvedValue(receipt('queued','retrieve'));
 await mount({retrieveOnly:true});const page=view({retrieveOnly:true});const html=renderToStaticMarkup(page);
 for(const hidden of ['处理与发布','来源修订','来源处理','开始处理来源','查看原文报告','发布知识修订','预算','在线检索'])expect(html).not.toContain(hidden);
 expect(html).toContain('检索问题');expect(html).toContain('未命中相关原文');
 expect(elements(page).some(e=>e.type===Select)).toBe(false);
 change(page,Input,0,'报修后谁处理');click(view({retrieveOnly:true}),'检索');await flush();
 expect(start).toHaveBeenCalledWith(asset,generation,undefined,'retrieve','报修后谁处理',expect.any(String));
});
it('discarded account results and drafts cannot appear in the replacement session',async()=>{
 await mount();change(view(),Select,0,'retrieve');effects();await mount();change(view(),Input,0,'原人员的问题');expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('原人员的问题');accessToken.accept('other-account',600);expect(elements(view()).find(e=>e.type===Input)?.props.value).not.toBe('原人员的问题');
});
it('authority denial clears visible processing and retrieval evidence',async()=>{
 vi.mocked(client.restore).mockImplementation(async(_a,_g,kind)=>kind==='retrieve'?receipt('completed','retrieve'):null);vi.spyOn(client,'command').mockRejectedValue(new DataError('permission','权限已撤销'));await mount();expect(renderToStaticMarkup(view())).toContain('未命中相关原文');click(view(),'读取检索状态');await flush();expect(renderToStaticMarkup(view())).not.toContain('未命中相关原文');
});
