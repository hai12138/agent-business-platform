import {Children,isValidElement,type ReactElement,type ReactNode,type ChangeEvent} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {ContentLiveClient,type LiveCapabilities,type LivePending,type LiveReceipt} from '../data/content-live';
import {accessToken} from '../data/access';
import {HttpResponseError} from '../data/contracts';
import {Button,Input,Modal} from '../ui/components';
import {ContentLiveActions} from './ContentLiveActions';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[]}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,
 useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},
 useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const i=h.cursor++,old=h.slots[i] as unknown[]|undefined;if(!old||deps.some((v,n)=>v!==old[n])){h.slots[i]=deps;h.effects.push(()=>{h.cleanups[i]?.();const cleanup=effect();if(cleanup)h.cleanups[i]=cleanup;});}},
 useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
};});
const asset='a0000000-0000-4000-8000-000000000001',generation='a0000000-0000-4000-8000-000000000002',key='a0000000-0000-4000-8000-000000000003';
const caps:LiveCapabilities={schema_version:'content-live/1',asset_id:asset,environment:'TEST',source_revision:2,generation_id:generation,processing_state:'complete',retrieve_allowed:true,publish_allowed:true,blockers:[],current_publication:null};
const pending:LivePending={actor:asset,key,asset,generation,operation:'publish'};
const receipt:LiveReceipt={schema_version:'content-live/1',id:asset,asset_id:asset,generation_id:generation,idempotency_key:key,operation:'publish',status:'accepted',diagnostic_code:null,result:null};
let service:ContentLiveClient;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function view(extra:Partial<Parameters<typeof ContentLiveActions>[0]>={}){h.capture=true;h.cursor=0;try{return ContentLiveActions({assetId:asset,revision:2,service,...extra});}finally{h.capture=false;}}
function effects(){for(const effect of h.effects.splice(0))effect();}
async function flush(){for(let i=0;i<16;i++)await Promise.resolve();}
async function mount(extra:Partial<Parameters<typeof ContentLiveActions>[0]>={}){view(extra);effects();await flush();return view(extra);}
function button(node:ReactNode,label:string){const row=elements(node).find(e=>e.type===Button&&e.props.children===label);expect(row).toBeDefined();return row!;}
function click(node:ReactNode,label:string){return (button(node,label).props.onClick as ()=>void)();}
function text(node:ReactNode):string{return Children.toArray(node).map(child=>isValidElement<Record<string,unknown>>(child)?[child.props.title,text(child.props.children as ReactNode)].filter(Boolean).join(' '):String(child)).join(' ');}
function fill(node:ReactNode,value:string){(elements(node).find(e=>e.type===Input)!.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{value}} as ChangeEvent<HTMLInputElement>);}
function submit(node:ReactNode){return (elements(node).find(e=>e.type==='form')!.props.onSubmit as (event:{preventDefault:()=>void})=>void)({preventDefault:vi.fn()});}
function deferred<T>(){let resolve!:(v:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];h.cleanups=[];accessToken.accept('synthetic-live-test',600);service=new ContentLiveClient({request:async()=>null});vi.spyOn(service,'capabilities').mockResolvedValue(caps);vi.spyOn(service,'pending').mockReturnValue(null);});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('only reads on mount and requires explicit confirmation for publication',async()=>{
 const publish=vi.spyOn(service,'submit').mockResolvedValue(receipt);await mount();expect(publish).not.toHaveBeenCalled();click(view(),'发布知识版本');expect(elements(view()).find(e=>e.type===Modal)!.props.open).toBe(true);expect(publish).not.toHaveBeenCalled();click(view(),'确认发布到测试环境');await flush();expect(publish).toHaveBeenCalledExactlyOnceWith(asset,generation,{operation:'publish',expected_revision:2,confirmed:true});expect(text(view())).not.toContain('知识版本发布完成');
});
it('keeps unadmitted retrieval and publication closed even on direct handler invocation',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,retrieve_allowed:false,publish_allowed:false,blockers:['live_qualification_unavailable']});const post=vi.spyOn(service,'submit');await mount();fill(view(),'报修单提交后由谁处理');expect(button(view(),'运行检索').props.disabled).toBe(true);submit(view());click(view(),'确认发布到测试环境');await flush();expect(post).not.toHaveBeenCalled();expect(text(view())).toContain('引擎或模型准入证据尚未齐备');
});
it.each([{disabled:true},{historical:true},{revision:3}])('keeps disabled, historical and stale source revisions read-only %#',async extra=>{
 const post=vi.spyOn(service,'submit');await mount(extra);fill(view(extra),'测试问题');submit(view(extra));click(view(extra),'确认发布到测试环境');expect(post).not.toHaveBeenCalled();expect(button(view(extra),'发布知识版本').props.disabled).toBe(true);
});
it('double confirmation dispatches once, and a lost response closes the dialog but retains recovery',async()=>{
 const late=deferred<LiveReceipt>(),post=vi.spyOn(service,'submit').mockReturnValue(late.promise);await mount();click(view(),'发布知识版本');const before=view();click(before,'确认发布到测试环境');click(before,'确认发布到测试环境');expect(post).toHaveBeenCalledOnce();vi.mocked(service.pending).mockReturnValue(pending);late.resolve(receipt);await flush();expect(elements(view()).find(e=>e.type===Modal)!.props.open).toBe(false);expect(text(view())).toContain('命令待核实');expect(button(view(),'发布知识版本').props.disabled).toBe(true);
});
it('404 recovery remains unknown and never becomes a replay',async()=>{
 vi.mocked(service.pending).mockReturnValue(pending);const post=vi.spyOn(service,'submit'),recover=vi.spyOn(service,'recover').mockRejectedValue(new HttpResponseError(404,'not_found','服务请求失败（404）'));
 await mount();click(view(),'核实检索或发布命令');await flush();expect(recover).toHaveBeenCalledOnce();expect(post).not.toHaveBeenCalled();expect(text(view())).toContain('命令待核实');expect(button(view(),'发布知识版本').props.disabled).toBe(true);
});
it('accepted commands poll only their read-only receipt',async()=>{
 vi.useFakeTimers();vi.spyOn(service,'submit').mockResolvedValue(receipt);vi.spyOn(service,'recover').mockResolvedValue({...receipt,status:'pending_verification',diagnostic_code:'live_dispatch_unknown'});vi.mocked(service.pending).mockReturnValueOnce(null).mockReturnValue(pending);
 await mount();click(view(),'发布知识版本');click(view(),'确认发布到测试环境');await flush();view();effects();await vi.advanceTimersByTimeAsync(1500);await flush();expect(service.recover).toHaveBeenCalledOnce();expect(service.submit).toHaveBeenCalledOnce();
});
it('hides the previous session question and result immediately, and discards a late response',async()=>{
 const late=deferred<LiveReceipt>();vi.spyOn(service,'submit').mockReturnValue(late.promise);await mount();fill(view(),'private prior Human question');submit(view());accessToken.accept('replacement-human',600);
 const next=view();expect(elements(next).find(e=>e.type===Input)!.props.value).toBe('');expect(text(next)).not.toContain('召回片段');effects();await flush();late.resolve({...receipt,operation:'retrieve',status:'completed',result:{retrieval:{generation_id:generation,passages:[],published:false,runtime_eligible:false}}});await flush();expect(text(view())).not.toContain('召回片段');
});
it('does not show previous publication evidence after access is revoked',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,current_publication:{id:asset,asset_id:asset,generation_id:generation,source_revision:2,source_digest:'a'.repeat(64)}});await mount();expect(text(view())).toContain('已有正式发布记录');vi.mocked(service.capabilities).mockRejectedValue(new HttpResponseError(403,'permission','当前人员无权读取'));click(view(),'刷新检索与发布条件');await flush();expect(text(view())).not.toContain('已有正式发布记录');expect(button(view(),'发布知识版本').props.disabled).toBe(true);
});
it('renders exact extracted text as escaped text and does not invent citations or publication',async()=>{
 const source='<img src=x onerror=alert(1)>\n原文';vi.spyOn(service,'submit').mockResolvedValue({...receipt,operation:'retrieve',status:'completed',result:{retrieval:{generation_id:generation,passages:[{reference:'a'.repeat(64),source_id:asset,file_id:key,sha256:'b'.repeat(64),text:source,provenance:'engine_extracted_unverified'}],published:false,runtime_eligible:false}}});await mount();fill(view(),'测试问题');submit(view());await flush();const html=renderToStaticMarkup(view());expect(html).toContain('&lt;img src=x onerror=alert(1)&gt;');expect(html).not.toContain('<img src="x"');expect(text(view())).toContain(source);expect(text(view())).toContain('检索结果不代表知识版本已经发布');
});

it('preserves unsubmitted input across natural expiry and verified same-Human renewal',async()=>{
 accessToken.accept('same-human',0.001);await mount();fill(view(),'尚未提交的问题');const identity=accessToken.sessionSnapshot();
 await vi.waitFor(()=>expect(accessToken.checkAvailability()).toBe(false));view();effects();await flush();
 expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('尚未提交的问题');
 expect(accessToken.rotate('same-human-renewed',600,accessToken.credentialSnapshot())).toBe(true);expect(accessToken.sessionSnapshot()).toBe(identity);view();effects();await flush();
 expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('尚未提交的问题');
 accessToken.accept('different-human',600);expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('');
});

it.each(['identity','asset'])('rejects a stale confirmation or submit handler after %s changes',async change=>{
 const post=vi.spyOn(service,'submit');await mount();fill(view(),'旧页面问题');click(view(),'发布知识版本');const old=view();
 if(change==='identity')accessToken.accept('new-human',600);else view({assetId:key});
 click(old,'确认发布到测试环境');submit(old);await flush();expect(post).not.toHaveBeenCalled();
});
