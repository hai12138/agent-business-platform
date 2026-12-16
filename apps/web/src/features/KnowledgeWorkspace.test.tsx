import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {ContentClient,type ContentAsset,type ContentCapabilities,type ContentOperation,type ContentReceipt} from '../data/content';
import {ModelGovernanceClient} from '../data/model-governance';
import {HttpResponseError,type Module,type RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import * as resources from '../data/resources';
import {Button,Field,Input,Select,Table,Textarea} from '../ui/components';
import {PendingDeletions,StopProcessingButton} from './KnowledgeDocumentActions';
import {Knowledge,KnowledgeDetail,NewKnowledge,Retrieval} from './KnowledgeWorkspace';
import {KnowledgeSources} from './KnowledgeSources';
import {KnowledgeExecutionClient} from '../data/knowledge-execution';
import {KnowledgeExecutionPanel} from './KnowledgeExecutionPanel';
import {ContentConfigurationPanel} from './ContentConfigurationPanel';
import {ContentPublicationReview} from './ContentPublicationReview';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],effects:[] as (()=>void)[],cleanups:[] as (()=>void)[],rows:{} as Partial<Record<Module,RecordModel[]>>}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const index=h.cursor++;if(!(index in h.states))h.states[index]={current:initial};return h.states[index];},
  useSyncExternalStore:(...args:Parameters<typeof actual.useSyncExternalStore>)=>h.capture?args[1]():actual.useSyncExternalStore(...args),
  useEffect:(effect:()=>void|(()=>void),deps:unknown[])=>{if(!h.capture)return actual.useEffect(effect,deps);const index=h.cursor++,old=h.states[index] as unknown[]|undefined;if(!old||deps.some((value,i)=>value!==old[i])){h.states[index]=deps;h.effects.push(()=>{h.cleanups[index]?.();const cleanup=effect();if(cleanup)h.cleanups[index]=cleanup;});}},
 };
});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.rows[module]??[],loading:false,error:'',reload:vi.fn()})}));
const id='11111111-1111-4111-8111-111111111111',other='22222222-2222-4222-8222-222222222222';
const asset:ContentAsset={id,owner_id:other,environment:'TEST',revision:3,selected_revision:3,name:'Original FAQ library',description:'Original description',sources:[{id:other,file_id:other,sha256:'a'.repeat(64),label:'Original File.md',position:0}],disabled:false,created_at:'2026-10-18T00:00:00Z',actor_id:other,trace_id:other,reason:'Original reason',published:false,runtime_eligible:false};
const caps:ContentCapabilities={media_types:['text/plain','text/markdown'],file_max_bytes:1024,request_max_bytes:2048,stored_bytes_limit:4096,max_sources:20,processing_available:false,retrieval_available:false,publication_available:false,blockers:['engine_not_admitted']};
const receipt=(operation:ContentOperation):ContentReceipt=>({idempotency_key:other,operation,resource_id:id,target_id:id,accepted_revision:3,event_id:other,created_at:'2026-10-18T00:00:00Z'});
function record(module:Module,key:string,fields:RecordModel['fields']={},status='Draft'):RecordModel{return {module,id:key,name:'Original '+key,description:'Original description',status,revision:2,updatedAt:'2026-10-18T00:00:00Z',source:'mock',fields,links:[]};}
function capture(render:()=>ReactElement){h.capture=true;h.cursor=0;try{return render();}finally{h.capture=false;}}
function workspace(render:()=>ReactElement){return capture(()=>{const outer=render();return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);});}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const result=elements(node).find(element=>element.type===type&&match(element.props as T));if(!result)throw new Error('Expected component missing');return result as ReactElement<T>;}
function field(node:ReactNode,label:string){return find<Parameters<typeof Field>[0]>(node,Field,props=>props.label===label);}
function fill(node:ReactNode,label:string,value:string){find<Parameters<typeof Input>[0]>(field(node,label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);}
function choose(node:ReactNode,label:string,value:string){find<Parameters<typeof Select>[0]>(field(node,label),Select).props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);}
function button(node:ReactNode,label:string){return find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label);}
function click(node:ReactNode,label:string){button(node,label).props.onClick?.({} as never);}
function options(node:ReactNode,label:string){return Children.toArray(find<Parameters<typeof Select>[0]>(field(node,label),Select).props.children).filter(isValidElement<{value?:string;children:ReactNode}>).map(option=>[option.props.value??option.props.children,option.props.children]);}
async function submit(node:ReactNode){await find<{onSubmit:(event:{preventDefault:()=>void})=>Promise<void>|void}>(node,'form').props.onSubmit({preventDefault:vi.fn()});}
async function flush(){for(let i=0;i<12;i++)await Promise.resolve();}
async function mount(render:()=>ReactElement){const node=render();for(const effect of h.effects.splice(0))effect();await flush();return node;}
beforeEach(()=>{
 h.capture=false;h.cursor=0;h.states=[];h.effects=[];h.cleanups=[];h.rows={};vi.spyOn(platform,'modeFor').mockReturnValue('mock');vi.stubGlobal('window',{location:{search:'',pathname:'/resources/knowledge/'+id},history:{replaceState:vi.fn()}});vi.spyOn(KnowledgeExecutionClient.prototype,'publication').mockResolvedValue(null);
 vi.spyOn(ContentClient.prototype,'capabilities').mockResolvedValue(caps);vi.spyOn(ContentClient.prototype,'page').mockResolvedValue({items:[asset],next_offset:null});vi.spyOn(ContentClient.prototype,'asset').mockResolvedValue(asset);vi.spyOn(ContentClient.prototype,'intents').mockResolvedValue([]);vi.spyOn(ContentClient.prototype,'pending').mockReturnValue(false);vi.spyOn(ContentClient.prototype,'hasUpload').mockReturnValue(false);
});
afterEach(()=>{for(const cleanup of h.cleanups)cleanup?.();vi.restoreAllMocks();vi.unstubAllGlobals();});

it('labels the FAQ option in Chinese while preserving its original creation payload and custom names',async()=>{
 const row=record('knowledge','saved'),save=vi.spyOn(resources,'createKnowledgeLibrary').mockResolvedValue(row),onSaved=vi.fn();
 const view=()=>capture(()=>NewKnowledge({open:true,onClose:vi.fn(),onSaved}));
 expect(options(view(),'内容来源')).toEqual([['上传文档','上传文档'],['网页','网页'],['FAQ','常见问题']]);
 fill(view(),'知识库名称','Original FAQ name');fill(view(),'说明','Original content');choose(view(),'向量模型','raw-model');choose(view(),'重排模型','raw-reranker');choose(view(),'访问范围','Raw Role');choose(view(),'内容来源','FAQ');await submit(view());
 expect(save).toHaveBeenCalledExactlyOnceWith({name:'Original FAQ name',description:'Original content',model:'raw-model',reranker:'raw-reranker',access:'Raw Role',sourceType:'FAQ'});expect(onSaved).toHaveBeenCalledExactlyOnceWith(row);
});
it('localizes source fields while submitting the original faq kind and unchanged question, answer and name',async()=>{
 const library=record('knowledge','library',{version:'raw-v1'}),doc=record('documents','doc'),save=vi.spyOn(resources,'createKnowledgeSource').mockResolvedValue(doc),process=vi.spyOn(resources,'processDocument').mockResolvedValue(doc),onSaved=vi.fn();
 const view=()=>capture(()=>KnowledgeSources({library,onSaved}));
 expect(renderToStaticMarkup(view())).toContain('网页与常见问题知识来源');expect(options(view(),'来源类型')).toEqual([['web','网页'],['faq','常见问题']]);
 fill(view(),'来源名称','Original FAQ source');fill(view(),'常见问题','  Original question?  ');find<Parameters<typeof Textarea>[0]>(field(view(),'常见问题答案'),Textarea).props.onChange?.({target:{value:'  Original answer  '}} as ChangeEvent<HTMLTextAreaElement>);await submit(view());
 expect(save).toHaveBeenCalledExactlyOnceWith(library,'faq','Original FAQ source','  Original question?  \n  Original answer  ','');expect(process).toHaveBeenCalledExactlyOnceWith(doc);expect(onSaved).toHaveBeenCalledOnce();
});
it('localizes preview boundaries and terminal document states without changing status tone, names or raw records',()=>{
 const library=record('knowledge','library',{version:'raw-v1'}),doc=record('documents','doc',{knowledge:'library',content:'Original FAQ passage'},'passed'),before=structuredClone(doc);h.rows.knowledge=[library];h.rows.documents=[doc];
 const list=renderToStaticMarkup(workspace(Knowledge));expect(list).toContain("新版本不修改历史引用。");expect(list).toContain('历史引用');
 h.states=[];const detail=renderToStaticMarkup(workspace(()=>KnowledgeDetail({id:'library'})));
 expect(detail).toContain('业务 / 智能体绑定');expect(detail).toContain('badge tone-blue">通过');expect(detail).toContain('Original FAQ passage');expect(detail).toContain('Original doc');expect(doc).toEqual(before);
});
it.each([['file.create','上传文件'],['file.disable','停用文件'],['knowledge_asset.create','创建知识草稿'],['knowledge_asset.update','更新知识草稿'],['knowledge_asset.ingest','记录处理请求'],['knowledge_asset.disable','停用知识库']] as const)('shows recovered %s in Chinese without changing its receipt or resending commands',async(operation,label)=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');let pending=true;vi.mocked(ContentClient.prototype.pending).mockImplementation(()=>pending);const recovered=receipt(operation),before=structuredClone(recovered),recover=vi.spyOn(ContentClient.prototype,'recover').mockImplementation(async()=>{pending=false;return recovered;}),command=vi.spyOn(ContentClient.prototype,'command'),upload=vi.spyOn(ContentClient.prototype,'uploadSource');
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);expect(recover).not.toHaveBeenCalled();click(view(),'核实命令');await flush();const html=renderToStaticMarkup(view());
 expect(html).toContain('已核实 '+label+' · '+id+' · 修订 3');expect(recover).toHaveBeenCalledOnce();expect(command).not.toHaveBeenCalled();expect(upload).not.toHaveBeenCalled();expect(recovered).toEqual(before);
});
it('keeps authorized drafts readable when capabilities return 403 and keeps unadmitted processing controls disabled',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');vi.mocked(ContentClient.prototype.capabilities).mockRejectedValue(new HttpResponseError(403,'permission','denied'));const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);const node=view(),html=renderToStaticMarkup(node);
 for(const text of ['Original FAQ library','Original File.md','独立文件或知识创建权限'])expect(html).toContain(text);
 for(const label of ['上传文档','添加常见问题','添加网页','开始处理'])expect(button(node,label).props.disabled).toBe(true);
 expect(html).toContain('a'.repeat(64));expect(asset.environment).toBe('TEST');expect(renderToStaticMarkup(<Retrieval/>)).toContain("选择知识库，输入问题，查看命中的原文。");
 // CR-KNOWLEDGE-SIMPLIFY-20261207: no manual processing / publication review on the detail page
 expect(()=>find(node,ContentPublicationReview)).toThrow('Expected component missing');expect(html).toContain('平台自动解析、建立索引并生效');
});
it('retains the exact TEST command payload when creating an API draft',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const command=vi.spyOn(ContentClient.prototype,'command').mockResolvedValue(receipt('knowledge_asset.create')),view=()=>workspace(Knowledge);await mount(view);click(view(),'新建知识库');fill(view(),'知识库名称','Original FAQ library');fill(view(),'说明','  Original body  ');expect(button(view(),'创建知识库').props.disabled).toBe(false);await submit(view());await flush();
 expect(command).toHaveBeenCalledExactlyOnceWith('knowledge_asset.create',null,{name:'Original FAQ library',description:'  Original body  ',environment:'TEST',reason:'独立创建知识资源草稿'});
});
it('adds a Chinese explanation to an unknown recovery code while retaining the pending write and no automatic resend',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');vi.mocked(ContentClient.prototype.pending).mockReturnValue(true);const recover=vi.spyOn(ContentClient.prototype,'recover').mockRejectedValue(new Error('CONTENT_RESULT_UNKNOWN')),command=vi.spyOn(ContentClient.prototype,'command'),upload=vi.spyOn(ContentClient.prototype,'uploadSource');
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);expect(recover).not.toHaveBeenCalled();click(view(),'核实命令');await flush();const html=renderToStaticMarkup(view());
 expect(html).toContain('资源操作未完成，请核对当前状态（错误码：CONTENT_RESULT_UNKNOWN）');expect(html).toContain('命令待核实');expect(html).toContain('不自动重发');expect(recover).toHaveBeenCalledOnce();expect(command).not.toHaveBeenCalled();expect(upload).not.toHaveBeenCalled();
});

it('does not issue engine reads or writes when the authoritative capabilities remain unadmitted',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const request=vi.spyOn(platform.http,'request').mockRejectedValue(new Error('unexpected transport'));const command=vi.spyOn(ContentClient.prototype,'command');const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);
 // automatic processing uses the normal path (CR-KNOWLEDGE-SIMPLIFY-20261207), never the unadmitted legacy engine
 click(view(),'开始处理');await flush();expect(command).not.toHaveBeenCalled();expect(request.mock.calls.filter(call=>String(call[0]).includes('/engine-'))).toHaveLength(0);
});
it('uses the independently guarded live component and never calls legacy engine retrieval on selection',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const request=vi.spyOn(platform.http,'request').mockRejectedValue(new Error('unexpected transport'));const view=()=>workspace(Retrieval);await mount(view);choose(view(),'知识库',id);await mount(view);await mount(view);expect(()=>find(view(),ContentPublicationReview)).toThrow('Expected component missing');expect(()=>find(view(),KnowledgeExecutionPanel)).toThrow('Expected component missing');expect(renderToStaticMarkup(view())).toContain('这个知识库还没有可检索的内容，上传文档后会自动处理并生效。');expect(renderToStaticMarkup(view())).not.toContain('来源修订');expect(request).not.toHaveBeenCalled();
});

function fillText(node:ReactNode,label:string,value:string){find<Parameters<typeof Textarea>[0]>(field(node,label),Textarea).props.onChange?.({target:{value}} as ChangeEvent<HTMLTextAreaElement>);}
it('saves FAQ source through the real upload/association path, preserving input and starting automatic processing',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const request=vi.spyOn(platform.http,'request').mockResolvedValue({source_revision:4,state:'processing',error_code:null,publication_id:null});const upload=vi.spyOn(ContentClient.prototype,'uploadSource').mockResolvedValue(receipt('knowledge_asset.update')),command=vi.spyOn(ContentClient.prototype,'command'),preview=vi.spyOn(resources,'createKnowledgeSource'),view=()=>workspace(()=>KnowledgeDetail({id}));
 await mount(view);click(view(),'添加常见问题');expect(button(view(),'保存常见问题').props.disabled).toBe(true);
 fill(view(),'来源名称',' 报修流程 ');fillText(view(),'问题','  提交后谁处理？  ');fillText(view(),'答案','调度人员转交。\n处理后关闭。');await submit(view());await flush();
 expect(upload).toHaveBeenCalledOnce();const [file,limits,target]=upload.mock.calls[0];expect(file.name).toBe('报修流程.txt');expect(file.type).toBe('text/plain');expect(await file.text()).toBe('问题：\n  提交后谁处理？  \n\n答案：\n调度人员转交。\n处理后关闭。');expect(limits).toBe(caps);expect(target).toBe(id);
 expect(command).not.toHaveBeenCalled();expect(preview).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('常见问题已保存，正在自动处理');
 expect(request.mock.calls.filter(call=>call[0]==='/knowledge-assets/'+id+'/auto-process'&&call[1]==='POST')).toHaveLength(1);
});
it('retains a lost FAQ upload and recovers its original receipt without resubmitting text',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');let pending=false;vi.mocked(ContentClient.prototype.pending).mockImplementation(()=>pending);const upload=vi.spyOn(ContentClient.prototype,'uploadSource').mockImplementation(async()=>{pending=true;throw new Error('CONTENT_RESULT_UNKNOWN');}),recover=vi.spyOn(ContentClient.prototype,'recover').mockImplementation(async()=>{pending=false;return receipt('file.create');}),view=()=>workspace(()=>KnowledgeDetail({id}));
 await mount(view);click(view(),'添加常见问题');fill(view(),'来源名称','待核实来源');fillText(view(),'问题','原问题');fillText(view(),'答案','原答案');await submit(view());await flush();expect(button(view(),'保存常见问题').props.disabled).toBe(true);expect(find<Parameters<typeof Textarea>[0]>(field(view(),'答案'),Textarea).props.value).toBe('原答案');
 click(view(),'核实命令');await flush();expect(upload).toHaveBeenCalledOnce();expect(recover).toHaveBeenCalledOnce();expect(renderToStaticMarkup(view())).toContain('已核实 上传文件');
});
it('clears FAQ text after current authority is denied and does not treat saved drafts as unpublished facts',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const upload=vi.spyOn(ContentClient.prototype,'uploadSource').mockRejectedValue(new HttpResponseError(403,'permission','denied')),view=()=>workspace(()=>KnowledgeDetail({id}));
 await mount(view);click(view(),'添加常见问题');fill(view(),'来源名称','来源');fillText(view(),'问题','保密问题');fillText(view(),'答案','保密答案');await submit(view());await flush();expect(upload).toHaveBeenCalledOnce();expect(h.states).not.toContain('保密问题');expect(h.states).not.toContain('保密答案');expect(renderToStaticMarkup(view())).not.toContain('保密答案');
 h.states=[];h.effects=[];const list=()=>workspace(Knowledge);await mount(list);expect(renderToStaticMarkup(list())).not.toContain('草稿 · 未发布');
});

it('shows automatic processing state instead of processing selection and hides obsolete engine state',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);
 const next=view();expect(()=>find(next,ContentConfigurationPanel)).toThrow('Expected component missing');expect(()=>find(next,KnowledgeExecutionPanel)).toThrow('Expected component missing');
 const html=renderToStaticMarkup(next);expect(html).toContain('状态');expect(html).not.toContain('尚未解析 / 建立索引');expect(html).not.toContain('处理版本');
});
it('ignores a legacy processing selection in the URL',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');window.location.search='?processing='+other;
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);
 expect(()=>find(view(),KnowledgeExecutionPanel)).toThrow('Expected component missing');expect(renderToStaticMarkup(view())).toContain('Original File.md');
});
it('shows the exact normal publication in effect after reload',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');vi.mocked(KnowledgeExecutionClient.prototype.publication).mockResolvedValue({id:other,asset_id:id,source_revision:3,generation_id:other,command_id:other,report_digest:'a'.repeat(64),actor_id:other,idempotency_key:other,created_at:'2026-11-04T00:00:00Z'});
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);await mount(view);
 expect(()=>find(view(),KnowledgeExecutionPanel)).toThrow('Expected component missing');
 expect(renderToStaticMarkup(view())).toContain('当前生效：修订 3');
});
it('standalone retrieval opens exact published normal generation in query mode without dispatch',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');window.location.search='?library='+id+'&revision=3';
 vi.mocked(KnowledgeExecutionClient.prototype.publication).mockResolvedValue({id:other,asset_id:id,source_revision:3,generation_id:other,command_id:other,report_digest:'a'.repeat(64),actor_id:other,idempotency_key:other,created_at:'2026-11-04T00:00:00Z'});
 const start=vi.spyOn(KnowledgeExecutionClient.prototype,'start'),view=()=>workspace(Retrieval);await mount(view);await mount(view);
 expect(find<Parameters<typeof KnowledgeExecutionPanel>[0]>(view(),KnowledgeExecutionPanel).props).toMatchObject({assetId:id,revision:3,generationId:other,historical:true,initialOperation:'retrieve',retrieveOnly:true});expect(renderToStaticMarkup(view())).toContain('当前生效：修订 3');expect(renderToStaticMarkup(view())).not.toContain('来源修订');expect(start).not.toHaveBeenCalled();
});
it('publication read failure never falls through to a legacy retrieval write path',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');window.location.search='?library='+id;
 vi.mocked(KnowledgeExecutionClient.prototype.publication).mockRejectedValue(new Error('synthetic publication read failure'));
 const view=()=>workspace(Retrieval);await mount(view);await mount(view);
 expect(renderToStaticMarkup(view())).toContain('synthetic publication read failure');
 expect(elements(view()).some(element=>element.type===ContentPublicationReview||element.type===KnowledgeExecutionPanel)).toBe(false);
});

const embModel='33333333-3333-4333-8333-333333333333',rerankModel='44444444-4444-4444-8444-444444444444';
const apiModelRow=(mid:string,type:'Embedding'|'Reranker')=>({id:mid,revision:2,selected_revision:2,disabled:false,configuration:{name:type+'（虚构）',provider:'synthetic',model_id:'m-'+type,endpoint:'https://model.example.test/v1',type,location:'cloud',environment:'TEST',credential_reference:null}});
const apiQualification=(mid:string)=>({registry_id:mid,registry_revision:2,credential:{registry_id:mid,registry_revision:2,credential_reference:'credential://encrypted/'+other+'/'+id,generation:id,owner_id:other,status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'provider'},test:{id:other,registry_id:mid,registry_revision:2,credential_generation:id,status:'passed',evidence_kind:'real_provider',code:null,attempt_count:1,created_at:'2026-10-18T00:00:00Z',completed_at:'2026-10-18T00:00:00Z',provider_completion_id:other},runtime_eligible:true,evidence_kind:'real_provider'});
const knowledgeDefaults=(embedding:string|null,rerank:string|null)=>({items:[
 {purpose:'business_analysis',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0},
 {purpose:'agent_default',registry_id:null,model_name:null,type_required:'Chat',status:'unset',revision:0},
 {purpose:'knowledge_embedding',registry_id:embedding,model_name:embedding?'Embedding（虚构）':null,type_required:'Embedding',status:embedding?'set':'unset',revision:embedding?1:0},
 {purpose:'knowledge_rerank',registry_id:rerank,model_name:rerank?'Reranker（虚构）':null,type_required:'Reranker',status:rerank?'set':'unset',revision:rerank?1:0}]});

async function apiKnowledgeDialog(defaultsPayload:unknown){
 vi.mocked(platform.modeFor).mockReturnValue('api');
 vi.spyOn(ModelGovernanceClient.prototype,'models').mockResolvedValue([apiModelRow(embModel,'Embedding'),apiModelRow(rerankModel,'Reranker')] as never);
 vi.spyOn(platform.http,'request').mockImplementation(async(path:string)=>{
  if(path==='/model-defaults'){if(defaultsPayload instanceof Error)throw defaultsPayload;return defaultsPayload;}
  const match=/^\/model-registry\/([^/]+)\/connection-tests\/qualification$/.exec(path);
  if(match)return apiQualification(match[1]);
  throw new Error('unexpected request '+path);
 });
 const view=()=>workspace(Knowledge);
 await mount(view);
 click(view(),'新建知识库');
 for(let i=0;i<40;i++)await Promise.resolve();
 return view();
}

it('prefills the create dialog embedding and rerank selects from platform defaults',async()=>{
 const dialog=await apiKnowledgeDialog(knowledgeDefaults(embModel,rerankModel));
 expect(find<Parameters<typeof Select>[0]>(field(dialog,'向量模型'),Select).props.value).toBe(embModel);
 expect(find<Parameters<typeof Select>[0]>(field(dialog,'重排模型'),Select).props.value).toBe(rerankModel);
});

it.each([
 ['no defaults',new Error('defaults unavailable（虚构）')],
 ['unset defaults',knowledgeDefaults(null,null)],
 ['defaults outside admitted models',knowledgeDefaults(id,other)],
] as const)('keeps knowledge model selects empty when %s',async(_label,payload)=>{
 const dialog=await apiKnowledgeDialog(payload);
 expect(find<Parameters<typeof Select>[0]>(field(dialog,'向量模型'),Select).props.value).toBe('');
 expect(find<Parameters<typeof Select>[0]>(field(dialog,'重排模型'),Select).props.value).toBe('');
});

it('shows the 向量模型 banner only while knowledge processing is not available',async()=>{
 const banner='请先在 系统设置 → 模型配置 中设置知识库向量模型';
 vi.mocked(platform.modeFor).mockReturnValue('api');
 const page=async(available:boolean)=>{
  h.states=[];h.effects=[];vi.mocked(ContentClient.prototype.capabilities).mockResolvedValue({...caps,processing_available:available});
  const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);return renderToStaticMarkup(view());
 };
 expect(await page(false)).toContain(banner);
 expect(await page(true)).not.toContain(banner);
});

it('keeps the page and shows the error inline when stopping or retrying a deletion is refused (403)',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');
 const processing={source_revision:3,state:'processing',error_code:null,publication_id:null,progress:null};
 const failed={file_id:other,label:'合同.pdf',engine_state:'failed',engine_code:'knowledge_engine_delete_failed',attempts:1};
 vi.spyOn(platform.http,'request').mockImplementation(async(path:string,method?:string)=>{
  if(path.endsWith('/auto-process')&&!method)return processing;
  if(path.endsWith('/document-deletions'))return [failed];
  throw new HttpResponseError(403,'permission','denied');
 });
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);await mount(view);await mount(view);
 const documents=find<{rows:{id:string}[];columns:{key:string;render:(row:never)=>ReactNode}[]}>(view(),Table,props=>props.columns.some(column=>column.key==='remove'));
 const cell=documents.props.columns.find(column=>column.key==='state')!.render(documents.props.rows[0] as never);
 const stop=find<Parameters<typeof StopProcessingButton>[0]>(cell,StopProcessingButton);
 await (stop.props.onStop() as Promise<unknown>);await flush();
 const after=view();
 expect(renderToStaticMarkup(after)).toContain('没有权限执行此操作');
 expect(renderToStaticMarkup(after)).not.toContain('知识库不可用');
 const pending=find<Parameters<typeof PendingDeletions>[0]>(after,PendingDeletions);
 pending.props.onRetry(other);await flush();
 expect(find<Parameters<typeof PendingDeletions>[0]>(view(),PendingDeletions).props.items).toHaveLength(1);
 expect(renderToStaticMarkup(view())).toContain('没有权限执行此操作');
});
it('degrades to a small notice when the document deletion states cannot be read',async()=>{
 vi.mocked(platform.modeFor).mockReturnValue('api');
 vi.spyOn(platform.http,'request').mockImplementation(async(path:string)=>{
  if(path.endsWith('/document-deletions'))throw new HttpResponseError(403,'permission','denied');
  return null;
 });
 const view=()=>workspace(()=>KnowledgeDetail({id}));await mount(view);await mount(view);await mount(view);
 const html=renderToStaticMarkup(view());
 expect(html).toContain('暂时无法读取文档删除状态');
 expect(html).toContain(asset.name);
 expect(html).not.toContain('知识库不可用');
});
