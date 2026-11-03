import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {ContentLiveV2Client,type ReceiptV2} from '../data/content-live-v2';
import {accessToken} from '../data/access';
import {Button,Checkbox,Input,Select} from '../ui/components';
import {ContentPublicationReview} from './ContentPublicationReview';
import {asset,generation,key,id,caps,report,mappedReport,receipt,pending,budgetOffer,processBudgetOffer,prepare} from '../../tests/fixtures/content-v2';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[]}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,
 useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},
 useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},
 useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const i=h.cursor++,old=h.slots[i] as unknown[]|undefined;if(!old||deps.some((v,n)=>v!==old[n])){h.slots[i]=deps;h.effects.push(()=>{h.cleanups[i]?.();const cleanup=effect();if(cleanup)h.cleanups[i]=cleanup;});}},
 useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
};});
let service:ContentLiveV2Client;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function view(extra:Partial<Parameters<typeof ContentPublicationReview>[0]>={}){h.capture=true;h.cursor=0;try{return ContentPublicationReview({assetId:asset,revision:3,service,...extra});}finally{h.capture=false;}}
function effects(){for(const effect of h.effects.splice(0))effect();}
async function flush(){for(let i=0;i<24;i++)await Promise.resolve();}
async function mount(extra:Partial<Parameters<typeof ContentPublicationReview>[0]>={}){view(extra);effects();await flush();return view(extra);}
function button(node:ReactNode,label:string){const row=elements(node).find(e=>e.type===Button&&e.props.children===label);expect(row).toBeDefined();return row!;}
function click(node:ReactNode,label:string){(button(node,label).props.onClick as ()=>void)();}
function text(node:ReactNode):string{return Children.toArray(node).map(child=>isValidElement<Record<string,unknown>>(child)?[child.props.title,child.props.label,text(child.props.children as ReactNode)].filter(Boolean).join(' '):String(child)).join(' ');}
function change(node:ReactNode,type:unknown,index:number,value:string|boolean){const row=elements(node).filter(e=>e.type===type)[index];expect(row).toBeDefined();(row.props.onChange as (event:unknown)=>void)({target:{value,checked:value}});}
function formSubmit(node:ReactNode){(elements(node).find(e=>e.type==='form')!.props.onSubmit as (event:{preventDefault:()=>void})=>void)({preventDefault:vi.fn()});}
function deferred<T>(){let resolve!:(v:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function confirmCoverage(){change(view(),Select,1,report.quotes[0].id);change(view(),Checkbox,0,true);}
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.effects=[];h.cleanups=[];accessToken.accept('synthetic-v2-ui',600);service=new ContentLiveV2Client({request:async()=>null});vi.spyOn(service,'capabilities').mockResolvedValue(caps);vi.spyOn(service,'pending').mockReturnValue(null);vi.spyOn(service,'legacyPending').mockReturnValue(false);vi.spyOn(service,'restoreReport').mockResolvedValue(null);vi.spyOn(service,'requirements').mockResolvedValue({schema_version:'content-live/2',items:[{business_id:report.business_id,business_name:report.business_name,business_revision:report.business_revision,requirements:report.requirements}],next_offset:null});});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('selects existing requirements explicitly before generating a report',async()=>{
 const post=vi.spyOn(service,'submit').mockResolvedValue(receipt());await mount();expect(post).not.toHaveBeenCalled();expect(button(view(),'验证原文并生成报告').props.disabled).toBe(true);
 change(view(),Select,0,report.business_id);expect(button(view(),'验证原文并生成报告').props.disabled).toBe(true);change(view(),Checkbox,0,true);click(view(),'验证原文并生成报告');await flush();expect(post).toHaveBeenCalledExactlyOnceWith(asset,generation,prepare);
});
it('never confirms coverage automatically and publishes exact report and quote references after a separate click',async()=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);const post=vi.spyOn(service,'submit').mockResolvedValue(receipt({...pending,operation:'publish'}));await mount();expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);
 change(view(),Select,1,report.quotes[0].id);expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);change(view(),Checkbox,0,true);click(view(),'发布已确认的知识版本');expect(post).not.toHaveBeenCalled();click(view(),'确认发布到测试环境');await flush();expect(post).toHaveBeenCalledExactlyOnceWith(asset,generation,{operation:'publish',expected_revision:3,report_id:report.id,report_digest:report.digest,confirmations:[{requirement_id:report.requirements[0].id,quote_ids:[report.quotes[0].id],confirmed:true}]});
});
it('removing source support clears coverage confirmation and disables publication',async()=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);await mount();confirmCoverage();expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(false);click(view(),'移除此片段');expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);expect(elements(view()).filter(e=>e.type===Checkbox)[0].props.checked).toBe(false);
});
it.each([{disabled:true},{historical:true},{revision:4}])('keeps disabled, historical and different-revision reports read-only %#',async extra=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);const post=vi.spyOn(service,'submit');await mount(extra);expect(button(view(extra),'验证原文并生成报告').props.disabled).toBe(true);click(view(extra),'确认发布到测试环境');expect(post).not.toHaveBeenCalled();
});
it('budget read does not retrieve; only explicit valid consent dispatches once',async()=>{
 const offered=budgetOffer();vi.spyOn(service,'budgetOffer').mockResolvedValue(offered);const call=vi.spyOn(service,'retrieve').mockResolvedValue(receipt({...pending,operation:'retrieve'}));await mount();change(view(),Input,0,offered.offer.query);formSubmit(view());await flush();expect(call).not.toHaveBeenCalled();expect(text(view())).toContain('合成向量模型');expect(text(view())).toContain('最高费用');const before=view();click(before,'确认预算并运行检索');click(before,'确认预算并运行检索');await flush();expect(call).toHaveBeenCalledExactlyOnceWith(offered.offer_digest,offered.offer.bounds);
});
it('rejects a budget increase even if a disabled confirmation handler is invoked',async()=>{
 const offered=budgetOffer();vi.spyOn(service,'budgetOffer').mockResolvedValue(offered);const call=vi.spyOn(service,'retrieve');await mount();change(view(),Input,0,offered.offer.query);formSubmit(view());await flush();change(view(),Input,1,'2');expect(button(view(),'确认预算并运行检索').props.disabled).toBe(true);click(view(),'确认预算并运行检索');expect(call).not.toHaveBeenCalled();
});
it('a lost publish response keeps its lock and read-only recovery without new POST',async()=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);const late=deferred<ReceiptV2>(),post=vi.spyOn(service,'submit').mockReturnValue(late.promise);await mount();confirmCoverage();click(view(),'发布已确认的知识版本');const before=view();click(before,'确认发布到测试环境');click(before,'确认发布到测试环境');expect(post).toHaveBeenCalledOnce();vi.mocked(service.pending).mockReturnValue({...pending,operation:'publish'});late.resolve(receipt({...pending,operation:'publish'}));await flush();expect(text(view())).toContain('命令待核实');const recover=vi.spyOn(service,'recover').mockRejectedValue(new Error('404'));click(view(),'核实原命令');await flush();expect(recover).toHaveBeenCalledOnce();expect(post).toHaveBeenCalledOnce();expect(text(view())).toContain('命令待核实');
});
it('legacy unknown commands block v2 operations and expose only old receipt recovery',async()=>{
 vi.mocked(service.legacyPending).mockReturnValue(true);const post=vi.spyOn(service,'submit'),recover=vi.spyOn(service.legacy,'recover').mockResolvedValue(null);await mount();expect(button(view(),'查看检索调用条件').props.disabled).toBe(true);expect(button(view(),'验证原文并生成报告').props.disabled).toBe(true);click(view(),'核实原版命令');await flush();expect(recover).toHaveBeenCalledOnce();expect(post).not.toHaveBeenCalled();
});
it.each(['identity','asset'])('ignores stale publish handlers after %s switches',async changeTo=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);const post=vi.spyOn(service,'submit');await mount();confirmCoverage();const old=view();if(changeTo==='identity')accessToken.accept('other-human',600);else view({assetId:id(80)});click(old,'确认发布到测试环境');await flush();expect(post).not.toHaveBeenCalled();
});
it('hides revoked report source and clears old report data on a replacement identity',async()=>{
 vi.mocked(service.restoreReport).mockResolvedValue(report);await mount();confirmCoverage();expect(text(view())).toContain(report.quotes[0].text);vi.mocked(service.capabilities).mockRejectedValue(new Error('403'));click(view(),'刷新检索与发布条件');await flush();expect(text(view())).not.toContain(report.quotes[0].text);accessToken.accept('other-human',600);expect(text(view())).not.toContain(report.business_name);
});
it('preserves only ordinary draft input during same-Human expiry and renewal',async()=>{
 accessToken.accept('same-human',0.001);await mount();change(view(),Input,0,'尚未提交的问题');const identity=accessToken.sessionSnapshot();await vi.waitFor(()=>expect(accessToken.checkAvailability()).toBe(false));view();effects();await flush();expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('尚未提交的问题');accessToken.rotate('renewed',600,accessToken.credentialSnapshot());expect(accessToken.sessionSnapshot()).toBe(identity);view();effects();await flush();expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('尚未提交的问题');accessToken.accept('replacement',600);expect(elements(view()).find(e=>e.type===Input)!.props.value).toBe('');
});
it('renders original quotations literally, with exact byte evidence and no interpreted HTML',async()=>{
 const literal='<img src=x onerror=alert(1)>\n原文',value={...report,quotes:[{...report.quotes[0],text:literal,end_byte:new TextEncoder().encode(literal).byteLength}]};vi.mocked(service.restoreReport).mockResolvedValue(value);await mount();change(view(),Select,1,value.quotes[0].id);const html=renderToStaticMarkup(view());expect(html).toContain('&lt;img src=x onerror=alert(1)&gt;');expect(html).not.toContain('<img src="x"');expect(html).toContain('UTF-8');
});
it('an unrelated recovered receipt does not claim publication for the visible asset',async()=>{
 vi.mocked(service.pending).mockReturnValue({...pending,asset:id(70),operation:'publish'});vi.spyOn(service,'recover').mockResolvedValue({...receipt({...pending,asset:id(70),operation:'publish'},'completed'),result:{publication:{id:key,asset_id:id(70),generation_id:generation,source_revision:3,source_digest:'a'.repeat(64),report_id:report.id,report_digest:report.digest}}});await mount();click(view(),'核实原命令');await flush();expect(text(view())).not.toContain('知识版本发布完成');
});

it('source processing shows its own budget consent then requires explicit readback verification',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,processing_state:'queued',process_allowed:true,verify_process_allowed:false,retrieve_allowed:false,publish_allowed:false,prepare_publication_allowed:false});
 const offered=processBudgetOffer(),offer=vi.spyOn(service,'processBudgetOffer').mockResolvedValue(offered),process=vi.spyOn(service,'process').mockResolvedValue(receipt({...pending,operation:'process'},'completed',{processing:{generation_id:generation,processing_state:'pending_verification',completion_id:null}})),verify=vi.spyOn(service,'submit').mockResolvedValue(receipt({...pending,operation:'verify_process'},'completed',{processing:{generation_id:generation,processing_state:'complete',completion_id:id(90)}}));
 await mount();click(view(),'查看来源处理条件');await flush();expect(offer).toHaveBeenCalledExactlyOnceWith(asset,generation,3);expect(process).not.toHaveBeenCalled();expect(text(view())).toContain('确认本次来源处理');
 vi.mocked(service.capabilities).mockResolvedValue({...caps,processing_state:'pending_verification',process_allowed:false,verify_process_allowed:true,retrieve_allowed:false,publish_allowed:false,prepare_publication_allowed:false});
 click(view(),'确认预算并处理来源');await flush();expect(process).toHaveBeenCalledExactlyOnceWith(offered.offer_digest,offered.offer.bounds);expect(text(view())).toContain("解析已受理，索引尚待核实。请继续验证来源。");expect(verify).not.toHaveBeenCalled();expect(button(view(),'验证原文并生成报告').props.disabled).toBe(true);
 vi.mocked(service.capabilities).mockResolvedValue(caps);click(view(),'验证来源处理结果');await flush();expect(verify).toHaveBeenCalledExactlyOnceWith(asset,generation,{operation:'verify_process',expected_revision:3});expect(text(view())).toContain("处理已完成，可继续检索和原文验证。");expect(service.requirements).toHaveBeenCalledExactlyOnceWith(asset);
});
it('an unknown processing command locks both processing and verification',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,process_allowed:true,verify_process_allowed:true});vi.mocked(service.pending).mockReturnValue({...pending,operation:'process'});const submit=vi.spyOn(service,'submit'),offer=vi.spyOn(service,'processBudgetOffer');await mount();expect(button(view(),'查看来源处理条件').props.disabled).toBe(true);expect(button(view(),'验证来源处理结果').props.disabled).toBe(true);click(view(),'查看来源处理条件');click(view(),'验证来源处理结果');await flush();expect(submit).not.toHaveBeenCalled();expect(offer).not.toHaveBeenCalled();
});

it.each([{disabled:true},{historical:true}])('invalidates captured write and budget handlers when eligibility changes %#',async extra=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,process_allowed:true,verify_process_allowed:true});vi.mocked(service.restoreReport).mockResolvedValue(report);const submit=vi.spyOn(service,'submit'),offer=vi.spyOn(service,'processBudgetOffer'),query=vi.spyOn(service,'budgetOffer');await mount();
 change(view(),Input,0,'尚未提交的问题');change(view(),Select,0,report.business_id);change(view(),Checkbox,0,true);change(view(),Select,1,report.quotes[0].id);change(view(),Checkbox,1,true);const old=view();
 expect(button(old,'验证原文并生成报告').props.disabled).toBe(false);expect(button(old,'确认发布到测试环境').props.disabled).toBe(false);view(extra);
 click(old,'验证原文并生成报告');click(old,'确认发布到测试环境');click(old,'验证来源处理结果');click(old,'查看来源处理条件');formSubmit(old);await flush();expect(submit).not.toHaveBeenCalled();expect(offer).not.toHaveBeenCalled();expect(query).not.toHaveBeenCalled();
});


it('labels mapped extraction separately and still requires explicit original-source coverage',async()=>{
 vi.mocked(service.restoreReport).mockResolvedValue(mappedReport);const post=vi.spyOn(service,'submit');await mount();
 expect(text(view())).toContain('映射验证');expect(text(view())).toContain('结构换行');
 expect(text(view())).toContain('116');expect(text(view())).toContain('114');
 expect(text(view())).not.toContain('解析片段与原文逐字节一致');
 expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);
 change(view(),Select,1,mappedReport.quotes[0].id);expect(text(view())).toContain(mappedReport.quotes[0].text);
 expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);expect(post).not.toHaveBeenCalled();
});
it('shows exact-byte fidelity on its own source instead of a global mapped label',async()=>{
 const quote={...report.quotes[0],id:'6'.repeat(64),source_id:id(61),file_id:id(62)};
 vi.mocked(service.restoreReport).mockResolvedValue({...mappedReport,quotes:[...mappedReport.quotes,quote],fidelity:[...mappedReport.fidelity,{source_id:quote.source_id,kind:'exact_bytes'}]});await mount();
 expect(text(view())).toContain('映射验证');expect(text(view())).toContain('原字节验证');
 expect(text(view())).toContain('解析片段与原文逐字节一致');
});


it('connects mixed-source fidelity labels to each option and selected original quotation',async()=>{
 const quote={...report.quotes[0],id:'6'.repeat(64),source_id:id(61),file_id:id(62)};
 const mixed={...mappedReport,quotes:[...mappedReport.quotes,quote],fidelity:[...mappedReport.fidelity,{source_id:quote.source_id,kind:'exact_bytes' as const}]};
 vi.mocked(service.restoreReport).mockResolvedValue(mixed);const post=vi.spyOn(service,'submit');await mount();
 const options=elements(view()).filter(row=>row.type==='option');
 expect(text(options.find(row=>row.props.value===quote.id))).toContain('来源 2 · 原字节验证');
 expect(text(options.find(row=>row.props.value===mappedReport.quotes[0].id))).toContain('来源 1 · 映射验证');
 change(view(),Select,1,quote.id);change(view(),Select,1,mappedReport.quotes[0].id);
 const selected=elements(view()).filter(row=>row.type==='div'&&Children.toArray(row.props.children as ReactNode).some(child=>isValidElement(child)&&child.type==='blockquote'));
 expect(selected).toHaveLength(2);
 expect(text(selected[0])).toContain('来源 2 · 原字节验证');expect(text(selected[0])).toContain(quote.text);
 expect(text(selected[1])).toContain('来源 1 · 映射验证');expect(text(selected[1])).toContain(mappedReport.quotes[0].text);
 expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);expect(post).not.toHaveBeenCalled();
});


const securityAcceptance={environment:'TEST' as const,disposition:'accepted_test_only' as const,finding_status:'OPEN' as const,open_findings:68,decision_digest:'a'.repeat(64),scan_digest:'b'.repeat(64),waived_checks:['no_unresolved_security_gate' as const]};
it('shows TEST acceptance with OPEN findings beside the report and in the existing publish dialog without auto-confirming',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,security_acceptance:securityAcceptance});vi.mocked(service.restoreReport).mockResolvedValue(report);const post=vi.spyOn(service,'submit');await mount();
 expect(text(view())).toContain('测试环境安全豁免');expect(text(view())).toContain('68 项安全发现未关闭');expect(text(view())).toContain('OPEN');
 expect(button(view(),'发布已确认的知识版本').props.disabled).toBe(true);confirmCoverage();click(view(),'发布已确认的知识版本');
 const modal=elements(view()).find(e=>e.props.title==='确认知识版本发布');expect(modal?.props.open).toBe(true);expect(text(modal)).toContain('测试环境安全豁免');expect(post).not.toHaveBeenCalled();
});
it('retains the recorded acceptance on an already published revision without claiming current qualification',async()=>{
 vi.mocked(service.capabilities).mockResolvedValue({...caps,publish_allowed:false,prepare_publication_allowed:false,current_publication:{id:key,asset_id:asset,source_revision:3,generation_id:generation,source_digest:report.source_digest,report_id:report.id,report_digest:report.digest},security_acceptance:securityAcceptance});await mount();
 expect(text(view())).toContain('已有正式发布记录');expect(text(view())).toContain('68 项安全发现未关闭');expect(text(view())).toContain("发布时的风险接受记录；安全问题仍未修复，当前运行资格另行核验。");
});
it('does not invent acceptance for legacy capabilities or retain it after authority changes',async()=>{
 await mount();expect(text(view())).not.toContain('测试环境安全豁免');
 vi.mocked(service.capabilities).mockResolvedValue({...caps,security_acceptance:securityAcceptance});click(view(),'刷新检索与发布条件');await flush();expect(text(view())).toContain('测试环境安全豁免');
 vi.mocked(service.capabilities).mockRejectedValue(new Error('403'));click(view(),'刷新检索与发布条件');await flush();expect(text(view())).not.toContain('测试环境安全豁免');
});

it('offers explicit same-request continuation only for complete original verification metadata',async()=>{
 vi.mocked(service.pending).mockReturnValue({...pending,operation:'verify_process',expected_revision:3});
 const resume=vi.spyOn(service,'continueVerification').mockResolvedValue(receipt({...pending,operation:'verify_process'}));
 await mount();expect(button(view(),'继续原核验').props.disabled).toBe(false);expect(resume).not.toHaveBeenCalled();
 click(view(),'继续原核验');await flush();expect(resume).toHaveBeenCalledExactlyOnceWith(asset,3);
});
it('keeps unknown continuation locked and hides it for a different revision or incomplete metadata',async()=>{
 vi.mocked(service.pending).mockReturnValue({...pending,operation:'verify_process',expected_revision:3});
 vi.spyOn(service,'continueVerification').mockRejectedValue(new Error('lost'));
 await mount();click(view(),'继续原核验');await flush();expect(text(view())).toContain('命令待核实');expect(button(view(),'验证来源处理结果').props.disabled).toBe(true);
 vi.mocked(service.pending).mockReturnValue({...pending,operation:'verify_process'});expect(text(view())).not.toContain('继续原核验');
 vi.mocked(service.pending).mockReturnValue({...pending,operation:'verify_process',expected_revision:4});expect(text(view())).not.toContain('继续原核验');
});
