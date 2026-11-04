import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {HttpResponseError} from '../data/contracts';
import type {ManifestPage,PluginManifest,PublishedPluginManifest} from '../data/real-plugin-manifests';
import {PluginManifestClient} from '../data/real-plugin-manifests';
import {Button} from '../ui/components';
import {RealPluginRegistry,RealPluginRegistryView,type PluginRegistryViewProps} from './RealPluginRegistry';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],generation:1}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
 useState:(initial:unknown)=>{const index=h.cursor++;if(!(index in h.slots))h.slots[index]=typeof initial==='function'?initial():initial;return [h.slots[index],(value:unknown)=>{h.slots[index]=typeof value==='function'?value(h.slots[index]):value;}];},
 useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);},useCallback:(callback:unknown)=>callback,
 useSyncExternalStore:(_subscribe:unknown,snapshot:()=>number)=>snapshot(),
}));
vi.mock('../data/access',async original=>({...await original<typeof import('../data/access')>(),accessToken:{subscribe:vi.fn(),snapshot:()=>h.generation}}));
const id='a8800000-0000-4000-8000-000000000001',other='a8800000-0000-4000-8000-000000000002';
const record:PluginManifest={id,revision:3,selected_revision:2,configuration:{name:'保留的插件配置',mechanism:'sla',environment:'TEST',parameters:[],dependencies:[],timer_semantics:'elapsed',pause_policy:'retain_absolute_due_date',interrupting:false},configuration_digest:'a'.repeat(64),disabled:true,owner_id:other,actor_id:other,trace_id:other,reason:'历史说明',created_at:'2026-10-09T00:00:00Z'};
const publication:PublishedPluginManifest={id,version:2,configuration:record.configuration,configuration_digest:record.configuration_digest,disabled:true,published_at:record.created_at,schema_validated:true,execution_state:'blocked',blocker:'calendar_and_runtime_qualification_required'};
function props(changes:Partial<PluginRegistryViewProps>={}):PluginRegistryViewProps{return {selectedId:id,tab:'list',page:{state:'ready',value:{items:[{...record,selected_revision:3}],next_offset:null}},detail:{state:'ready',value:record},history:{state:'idle'},published:{state:'idle'},offset:0,historyOffset:0,version:'',inputError:'',onTab:vi.fn(),onPage:vi.fn(),onHistoryPage:vi.fn(),onRevision:vi.fn(),onVersion:vi.fn(),onReadVersion:vi.fn(),onRefresh:vi.fn(),...changes};}
function html(changes:Partial<PluginRegistryViewProps>={}){return renderToStaticMarkup(<RealPluginRegistryView {...props(changes)}/>);}
function nodes(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...nodes(child.props.children as ReactNode)]:[]);}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function client(){return {page:vi.fn().mockResolvedValue({items:[{...record,selected_revision:3}],next_offset:null}),get:vi.fn().mockResolvedValue(record),history:vi.fn().mockResolvedValue({items:[record],next_offset:null}),version:vi.fn().mockResolvedValue(publication)};}
function component(source:Parameters<typeof RealPluginRegistry>[0]['client'],selectedId:string|null=id){h.cursor=0;h.effects=[];return RealPluginRegistry({id:selectedId??undefined,client:source}).props as PluginRegistryViewProps;}
async function settle(){for(let turn=0;turn<8;turn++)await Promise.resolve();}
async function effects(){const cleanups=h.effects.map(effect=>effect());await settle();return ()=>cleanups.forEach(cleanup=>cleanup?.());}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.generation=1;vi.clearAllMocks();});

it('renders public metadata, formal list/detail regions and no installation or execution controls',()=>{
 const markup=html();for(const text of ['通用插件注册表','resource-layout','清单详情','清单 / 配置结构定义','保留的插件配置','当前修订 3','所查看修订 2','当前已停用','插件配置','稳定 ID'])expect(markup).toContain(text);
 expect(markup).toContain('href="/resources/plugins/'+id+'"');expect(markup).not.toContain('安装插件');expect(markup).not.toContain('部署成功');
});
it('keeps a resource-scoped detail usable when directory authority is denied',()=>{
 const markup=html({page:{state:'error',message:'目录读取被拒绝（403）'}});expect(markup).toContain('目录读取被拒绝（403）');expect(markup).toContain('保留的插件配置');expect(markup).not.toContain('本页 0 条');expect(markup).not.toContain('当前目录页没有插件');
});
it('labels revision history separately and never infers a published version from it',()=>{
 const markup=html({tab:'version',history:{state:'ready',value:{items:[record],next_offset:null}}});
 for(const text of ['不可变修订历史','历史说明','发布状态请查看精确版本','精确发布版本'])expect(markup).toContain(text);
 expect(markup).not.toContain('已发布清单 · 版本');expect(markup).not.toContain('结构定义：已验证');
});
it('keeps exact published schema evidence, disabled availability and blocked execution distinct',()=>{
 const markup=html({tab:'version',published:{state:'ready',value:publication}});
 for(const text of ['已发布清单 · 版本 2','已停用（适用于历史版本）','结构定义：已验证','执行仍被阻断','运行前需验证日历与执行资格'])expect(markup).toContain(text);
});
it('localizes every mechanism while keeping custom names and configuration values intact',()=>{
 for(const [mechanism,label] of [['sla','服务时限'],['calendar','日历'],['trigger','触发器'],['notification','通知']] as const){
  const row:PluginManifest={...record,configuration:{...record.configuration,name:'notification',mechanism,timer_semantics:mechanism==='notification'?'none':'elapsed'}},original=structuredClone(row);
  const markup=html({page:{state:'ready',value:{items:[row],next_offset:null}},detail:{state:'ready',value:row}});
  expect(markup).toContain('>'+label+'<');expect(markup).toContain('>notification<');expect(markup).toContain('测试环境');expect(markup).not.toContain('>TEST<');expect(row).toEqual(original);
 }
});
it('localizes parameter and dependency kinds without rewriting identifiers, bounds or exact references',()=>{
 const row:PluginManifest={...record,configuration:{...record.configuration,parameters:[
  {name:'raw_boolean',kind:'boolean',required:false,minimum:null,maximum:null,max_length:null},
  {name:'raw_integer',kind:'integer',required:true,minimum:0,maximum:60,max_length:null},
  {name:'raw_text',kind:'text',required:false,minimum:null,maximum:null,max_length:100},
  {name:'raw_reference',kind:'resource_reference',required:true,minimum:null,maximum:null,max_length:null},
 ],dependencies:(['plugin','calendar','service_identity','channel','data_egress_policy'] as const).map(kind=>({kind,reference:{resource_id:other,version:'raw-'+kind+'-v2'}}))}},original=structuredClone(row);
 const markup=html({detail:{state:'ready',value:row}});
 for(const label of ['布尔值','整数','文本','资源引用','插件','日历','服务身份','渠道','数据外发策略'])expect(markup).toContain('>'+label+'<');
 for(const parameter of row.configuration.parameters)expect(markup).toContain('>'+parameter.name+'<');
 for(const dependency of row.configuration.dependencies)expect(markup).toContain('版本 '+dependency.reference.version);
 expect(markup).toContain(other);expect(markup).toContain('0–60');expect(markup).toContain('最多 100 字符');expect(markup).toContain('true / false');expect(row).toEqual(original);
});
it('shows empty results only after a successful page read and bounds navigation at offset 10000',()=>{
 expect(html({page:{state:'loading'}})).not.toContain('当前目录页没有插件');
 const markup=html({offset:10000,page:{state:'ready',value:{items:[],next_offset:10050}}});expect(markup).toContain('当前目录页没有插件');expect(markup).toContain('已达到当前目录读取上限');
 expect(markup).toMatch(/disabled=""[^>]*>下一页/);
});
it('uses explicit refresh and version submit callbacks without offering mutations',()=>{
 const p=props({tab:'version'}),tree=RealPluginRegistryView(p);
 const form=nodes(tree).find(node=>node.type==='form')!;const preventDefault=vi.fn();(form.props.onSubmit as (event:unknown)=>void)({preventDefault});expect(preventDefault).toHaveBeenCalledOnce();expect(p.onReadVersion).toHaveBeenCalledOnce();
 const header=nodes(tree).find(node=>node.props.title==='通用插件注册表')!;const button=header.props.actions as ReactElement<{onClick:()=>void}>;expect(button.type).toBe(Button);button.props.onClick();expect(p.onRefresh).toHaveBeenCalledOnce();
});
it('reads exact detail even if the independent directory returns 403; does not automatically read history or publication',async()=>{
 const source=client();source.page.mockRejectedValue(new HttpResponseError(403,'permission','private'));
 component(source);await effects();const state=component(source);expect(state.page.state).toBe('error');expect(state.detail).toEqual({state:'ready',value:record});expect(source.get).toHaveBeenCalledWith(id,undefined);expect(source.history).not.toHaveBeenCalled();expect(source.version).not.toHaveBeenCalled();
});
it('does not retain old detail while changing plugin, identity or policy generation',async()=>{
 const source=client();component(source);await effects();expect(component(source).detail.state).toBe('ready');
 expect(component(source,other).detail.state).toBe('loading');h.generation++;expect(component(source).detail.state).toBe('loading');
});
it('drops late results after cleanup and generation changes',async()=>{
 const source=client(),pending=deferred<PluginManifest>();source.get.mockReturnValue(pending.promise);
 component(source);const cleanup=await effects();cleanup();h.generation++;pending.resolve(record);await Promise.resolve();await Promise.resolve();
 expect(component(source).detail.state).toBe('loading');
});
it('prevents an older detail request from replacing a newer plugin result',async()=>{
 const source=client(),old=deferred<PluginManifest>();source.get.mockReturnValueOnce(old.promise).mockResolvedValue({...record,id:other});
 component(source);const cleanup=await effects();cleanup();component(source,other);await effects();old.resolve(record);await Promise.resolve();
 expect(component(source,other).detail).toEqual({state:'ready',value:{...record,id:other}});
});
it('reads only selected history and explicitly requested canonical published version',async()=>{
 const source=client();let state=component(source);state.onTab('version');state=component(source);await effects();expect(source.history).toHaveBeenCalledWith(id,0);expect(source.version).not.toHaveBeenCalled();
 state.onVersion('latest');state=component(source);state.onReadVersion();expect(component(source).inputError).toContain('精确整数');expect(source.version).not.toHaveBeenCalled();
 state.onVersion('2');state=component(source);state.onReadVersion();component(source);await effects();expect(source.version).toHaveBeenCalledWith(id,2);expect(component(source).published.state).toBe('ready');
 expect(component(source,other).published.state).toBe('idle');
});
it('clears retained results immediately on refresh and shows a subsequent denial',async()=>{
 const source=client();component(source);await effects();const state=component(source);state.onRefresh();source.get.mockRejectedValue(new HttpResponseError(403,'permission','private'));
 expect(component(source).detail.state).toBe('loading');await effects();expect(component(source).detail).toMatchObject({state:'error',message:expect.stringContaining('403')});
});
it('loads no inferred default resource when a successfully read directory is empty',async()=>{
 const source=client();source.page.mockResolvedValue({items:[],next_offset:null} satisfies ManifestPage);component(source,null);await effects();
 const state=component(source,null);expect(state.selectedId).toBeUndefined();expect(state.detail.state).toBe('idle');state.onTab('version');component(source,null);await effects();expect(source.get).not.toHaveBeenCalled();expect(source.history).not.toHaveBeenCalled();expect(source.version).not.toHaveBeenCalled();
});
it.each(['page','get','history','version'] as const)('renders a synchronous %s failure without throwing from an effect',async operation=>{
 const source=client();source[operation].mockImplementation(()=>{throw new Error('private synchronous failure');});
 let state=component(source);state.onTab('version');state.onVersion('2');state=component(source);state.onReadVersion();component(source);
 await expect(effects()).resolves.toBeTypeOf('function');state=component(source);
 const result=operation==='get'?state.detail:operation==='version'?state.published:state[operation];
 expect(result).toMatchObject({state:'error',message:expect.stringContaining('读取未完成')});
 const markup=renderToStaticMarkup(<RealPluginRegistryView {...state}/>);expect(markup).not.toContain('private synchronous failure');
});
it('renders an invalid route ID using the real client validator without issuing a resource request',async()=>{
 const request=vi.fn().mockResolvedValue({items:[],next_offset:null});
 const source=new PluginManifestClient({request},{session:async()=>({subject_id:other,subject_type:'human',policy_version:1}),generation:()=>h.generation});
 component(source,'not-a-uuid');await expect(effects()).resolves.toBeTypeOf('function');
 const state=component(source,'not-a-uuid');expect(state.detail).toMatchObject({state:'error',message:expect.stringContaining('响应无效')});
 expect(renderToStaticMarkup(<RealPluginRegistryView {...state}/>)).toContain('响应无效');
 expect(request.mock.calls).toEqual([['/plugin-manifests?limit=50&offset=0']]);
});
it.each(['generation','cleanup'] as const)('discards synchronous failures after %s instead of overwriting replacement state',async change=>{
 const source=client();source.get.mockImplementation(()=>{throw new Error('private stale failure');});component(source);
 const cleanups=h.effects.map(effect=>effect());if(change==='generation')h.generation++;else cleanups.forEach(cleanup=>cleanup?.());
 await settle();expect(component(source).detail.state).toBe('loading');
});

it('directs a published notification manifest to explicit deployment activation',()=>{
 const value={...publication,disabled:false,configuration:{...publication.configuration,mechanism:'notification' as const,timer_semantics:'none' as const}};
 const markup=html({tab:'version',published:{state:'ready',value}});
 expect(markup).toContain('在业务版本的测试部署中启用通知');expect(markup).not.toContain('执行仍被阻断');expect(markup).not.toContain('通知已启用');
});
