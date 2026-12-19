import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {integrationConfiguration,type ConfigurationIntent} from '../data/integration-configuration';
import {integrationDiscovery,type DiscoveryIntent} from '../data/integration-discovery';
import type {CapabilityTestReceipt,DiscoveryBinding,DiscoveryReceipt} from '../data/integration-api';
import {integrationWorkspace,type CapabilityTestIntent} from '../data/integration-workspace';
import {platform} from '../data/service';
import {Button,Checkbox,Input,Modal,Select,Textarea} from '../ui/components';
import {RealConnectionDialog} from './IntegrationConfigurationDialogs';
import {EventConfigurationEditor as RealEventDialog} from './EventConfigurationDialog';
import {EventConfigurationClient,type EventConfiguration} from '../data/event-configuration';
import {RealSchemaDiscovery} from './RealSchemaDiscovery';
import {CapabilityTestDialog} from './CapabilityTestDialog';
import {CapabilityContractDialog} from './CapabilityContractDialog';
import {IntegrationRecovery} from '../data/integration-recovery';
import {IntegrationCredentialSelect} from './IntegrationCredentialSelect';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>(()=>void))[],rows:{} as Record<string,unknown[]>,errors:{} as Record<string,string>,reload:vi.fn(),readFile:vi.fn(),recover:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useEffect:(effect:()=>()=>void)=>{h.effects.push(effect);},useMemo:(fn:()=>unknown)=>fn(),useRef:(value:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:value};return h.slots[i];}}));
vi.mock('./IntegrationCredentialSelect',()=>({IntegrationCredentialSelect:()=> <span>凭据</span>}));
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>({rows:h.rows[module]??[],loading:false,error:h.errors[module]??null,reload:h.reload})}));
vi.mock('../data/resource-registry',async original=>({...await original<typeof import('../data/resource-registry')>(),readApiDocumentFile:h.readFile}));
vi.mock('../ui/components',async original=>({...await original<typeof import('../ui/components')>(),Modal:({title,children,footer}:{title:string;children:ReactNode;footer?:ReactNode})=><section><h2>{title}</h2>{children}{footer}</section>}));

const source:RecordModel={id:'source-1',module:'data-sources',name:'原始 source',status:'enabled',description:'',revision:7,updatedAt:'',source:'api',fields:{kind:'postgresql',type:'PostgreSQL'},links:[]};
const capability:RecordModel={...source,id:'capability-1',module:'capabilities',name:'原始 Query',status:'Review',revision:3,fields:{provider:source.id,capability_id:'detected-1',kind:'Query',version:'1.2',input:'{"property_name":"integer"}'}};
const binding:DiscoveryBinding={id:'binding-1',revision:4,sourceId:source.id,relation:'public.orders',columns:['order_id'],enabled:true};
const run:DiscoveryReceipt={id:'run-1',sourceId:source.id,kind:'postgresql',candidates:[{id:'detected-1',name:'原始 Query',kind:'Query',locator:'public.orders'}],metadata:{bindingId:binding.id,revision:4,relation:'public.orders',columns:[{name:'order_id',type:'int8',nullable:false}]}};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function text(node:ReactNode):string{return Children.toArray(node).map(child=>isValidElement<Record<string,unknown>>(child)?text(child.props.children as ReactNode):String(child)).join('');}
function button(node:ReactNode,label:string){return elements(node).find(e=>e.type===Button&&text(e.props.children as ReactNode)===label)!;}
function click(node:ReactNode,label:string){(button(node,label).props.onClick as ()=>void)();}
function render<T>(component:()=>T):T{h.cursor=0;h.effects=[];return component();}
function field(node:ReactNode,name:string,value:string){if(['credential_ref','signing_credential_ref'].includes(name)){const control=elements(node).find(e=>e.type===IntegrationCredentialSelect)!;(control.props.onChange as (v:string)=>void)(value);(control.props.onAvailable as (v:boolean)=>void)(true);return;}const item=elements(node).find(e=>e.props.name===name)!;(item.props.change as (key:string,value:string)=>void)(name,value);}
function select(node:ReactNode,label:string,value:string){const item=elements(node).find(e=>e.type===Select&&e.props['aria-label']===label)!;(item.props.onChange as (event:unknown)=>void)({target:{value}});}
function submit(node:ReactNode){(elements(node).find(e=>e.type==='form')!.props.onSubmit as (event:unknown)=>void)({preventDefault:vi.fn()});}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
function deferred<T>(){let resolve!:(value:T)=>void,reject!:(reason:Error)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
let cleanups:(()=>void)[]=[];
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.rows={};h.errors={};h.reload.mockReset();h.readFile.mockReset();h.recover.mockReset();vi.stubGlobal('sessionStorage',{getItem:()=>null,setItem:()=>undefined});vi.spyOn(IntegrationRecovery.prototype,'pending').mockReturnValue(null);vi.spyOn(IntegrationRecovery.prototype,'clear').mockImplementation(()=>undefined);vi.spyOn(IntegrationRecovery.prototype,'remember').mockImplementation(async(kind:string,target:string,requestId:string,binding?:DiscoveryBinding)=>kind==='test'?{kind,target,requestId,actor:'actor'}:{kind:'discovery',target,requestId,actor:'actor',binding:binding!});vi.spyOn(IntegrationRecovery.prototype,'recover').mockImplementation(h.recover);});
afterEach(()=>{cleanups.forEach(cleanup=>cleanup());cleanups=[];vi.restoreAllMocks();vi.unstubAllGlobals();});

it('prefills the selected API binding and saves its exact identity without requiring a new document',async()=>{
 const api={...source,fields:{kind:'rest',type:'REST API'}},configuration={id:'binding-1',revision:4,origin:'https://example.invalid',path:'/old',method:'GET',authentication:'none',approved_addresses:['192.0.2.1']};
 const confirm=vi.fn().mockResolvedValue({source:api,binding:{...configuration,revision:5}}),intent=vi.spyOn(integrationConfiguration,'sourceIntent').mockReturnValue({confirm,snapshot:()=>({})} as unknown as ConfigurationIntent);
 const view=()=>render(()=>RealConnectionDialog({type:'REST API',source:api,binding:configuration,onClose:vi.fn(),onSaved:vi.fn()}));let node=view();
 expect(renderToStaticMarkup(node)).toContain('编辑 API 接口');
 expect(elements(node).find(e=>e.props.name==='name')?.props.locked).toBe(true);
 expect(elements(node).find(e=>e.type===Input&&e.props.type==='file')?.props.required).toBe(false);
 field(node,'path','/new');node=view();expect(button(node,'保存配置').props.disabled).toBe(false);submit(node);await flush();
 expect(intent).toHaveBeenCalledWith(expect.objectContaining({name:api.name,path:'/new',origin:'https://example.invalid',configure_binding:'true'}),'',api,configuration);
 expect(button(view(),'保存配置').props.disabled).toBe(true);
});

const manualAddresses=(view:()=>ReactElement,value:string):ReactElement=>{
 const box=(n:ReactElement)=>elements(n).find(e=>e.type===Checkbox&&String(e.props.label).startsWith('由平台解析'))!;
 (box(view()).props.onChange as (event:unknown)=>void)({target:{checked:false}});
 const input=elements(view()).find(e=>e.type===Input&&e.props['aria-label']==='审核 IP 地址')!;
 (input.props.onChange as (event:unknown)=>void)({target:{value}});return view();
};

it('preserves database connection fields and explicitly defaults to read-only mappings',async()=>{
 const confirm=vi.fn().mockResolvedValue({source,binding:{id:binding.id,revision:4}}),intent=vi.spyOn(integrationConfiguration,'sourceIntent').mockReturnValue({confirm,snapshot:()=>({})} as unknown as ConfigurationIntent),onSaved=vi.fn(),onClose=vi.fn();
 const view=()=>render(()=>RealConnectionDialog({type:'PostgreSQL',onSaved,onClose}));
 let node=view();const html=renderToStaticMarkup(node);
 expect(html).not.toContain('muted">。</p>');expect(html).toContain('value="PostgreSQL"');
 const values={name:'原始 source',host:'db.internal',port:'5432',database:'orders',username:'reader',credential_ref:'credential-id',schema_name:'public',table_name:'orders',columns:'order_id'};
 for(const [key,value] of Object.entries(values)){field(node,key,value);node=view();}
 node=manualAddresses(view,'192.0.2.1');
 submit(node);await flush();node=view();expect(intent).toHaveBeenCalledExactlyOnceWith({kind:'postgresql',environment:'TEST',register_permit:'false',operation:'select',row_limit:'100',filters:'[]',writes:'[]',idempotency_column:'',approved_addresses:'192.0.2.1',...values},'');expect(confirm).toHaveBeenCalledOnce();
 expect(onSaved).toHaveBeenCalledExactlyOnceWith(source);expect(onClose).toHaveBeenCalledOnce();
 expect(button(node,'保存数据源').props.disabled).toBe(true);submit(node);expect(intent).toHaveBeenCalledOnce();expect(renderToStaticMarkup(node)).not.toContain('muted">。</p>');
});

it('localizes API candidate and binding labels while retaining document, method, authentication and endpoint values',async()=>{
 const document='{"openapi":"3.1.0","paths":{"/orders":{"get":{}}}}',candidate={name:'Original Query',kind:'Query',endpoint:'GET /orders'};
 h.readFile.mockResolvedValue({text:document,candidates:[candidate]});
 const confirm=vi.fn().mockResolvedValue({source,discovery:{...run,kind:'openapi'}}),intent=vi.spyOn(integrationConfiguration,'sourceIntent').mockReturnValue({confirm,snapshot:()=>({})} as unknown as ConfigurationIntent);
 const view=()=>render(()=>RealConnectionDialog({type:'REST API',onClose:vi.fn(),onSaved:vi.fn()}));let node=view();
 expect(button(node,'保存候选能力').props.disabled).toBe(true);
 const upload=elements(node).find(e=>e.type===Input&&e.props.type==='file')!,file={name:'original.json'};
 await (upload.props.onChange as (event:unknown)=>Promise<void>)({target:{files:[file]}});node=view();
 expect(h.readFile).toHaveBeenCalledExactlyOnceWith(file);expect(renderToStaticMarkup(node)).toContain('GET /orders · 查询');
 const checkbox=elements(node).find(e=>e.type===Checkbox)!;expect(checkbox.props.label).toBe('同时保存明确审核的 REST 绑定');(checkbox.props.onChange as (event:unknown)=>void)({target:{checked:true}});node=view();
 expect(renderToStaticMarkup(node)).toContain('基础地址');field(node,'name','Original REST');field(node,'origin','https://service.example');field(node,'path','/orders');node=manualAddresses(view,'192.0.2.8');
 select(node,'请求方法','POST');select(view(),'认证方式','bearer');node=view();field(node,'credential_ref','credential-id');node=view();
 const methods=elements(elements(node).find(e=>e.type===Select&&e.props['aria-label']==='请求方法')!.props.children as ReactNode).filter(e=>e.type==='option');expect(methods.map(e=>e.props.children)).toEqual(['明确选择','GET','POST','PUT','PATCH','DELETE']);
 submit(node);await flush();expect(intent).toHaveBeenCalledExactlyOnceWith({kind:'rest',environment:'TEST',register_permit:'false',configure_binding:'true',timeout_seconds:'30',name:'Original REST',origin:'https://service.example',path:'/orders',approved_addresses:'192.0.2.8',method:'POST',authentication:'bearer',credential_ref:'credential-id'},document);
 expect(renderToStaticMarkup(view())).toContain('1 项已发现');expect(candidate).toEqual({name:'Original Query',kind:'Query',endpoint:'GET /orders'});
});

it('keeps partial configuration receipts and locks an unknown write without claiming completion',async()=>{
 const confirm=vi.fn().mockRejectedValue(Error('unknown_write')),intent=vi.spyOn(integrationConfiguration,'sourceIntent').mockReturnValue({confirm,snapshot:()=>({source,binding:{id:binding.id,revision:4}})} as unknown as ConfigurationIntent),onSaved=vi.fn();
 const view=()=>render(()=>RealConnectionDialog({type:'PostgreSQL',onClose:vi.fn(),onSaved}));field(view(),'credential_ref','credential-id');submit(view());await flush();let node=view();
 const html=renderToStaticMarkup(node);expect(html).toContain('已取得的分步回执');expect(html).toContain('来源：source-1');expect(html).toContain('绑定：binding-1');expect(html).toContain('错误码：unknown_write');expect(html).not.toContain('配置保存回执');
 expect(button(node,'保存数据源').props.disabled).toBe(true);submit(node);await flush();node=view();expect(intent).toHaveBeenCalledOnce();expect(confirm).toHaveBeenCalledOnce();click(node,'关闭');expect(onSaved).toHaveBeenCalledExactlyOnceWith(source);
});

function eventField(node:ReactNode,label:string,value:string){const e=elements(node).find(e=>e.type===Input&&e.props['aria-label']===label)!;(e.props.onChange as (event:unknown)=>void)({target:{value}});}
const eventPending=(phase:EventConfiguration['phase'],uncertain=false)=>({actor:'actor',input:{source:'event-1',sourceName:'',name:'Original Event',service:'service-id',credential:'signing-id'},sourceRequest:'source-request',candidateRequest:'candidate-request',bindingId:binding.id,phase,uncertain,source:{...source,id:'event-1',fields:{kind:'event'}},capability:phase==='done'?{...capability,name:'Original Event'}:null}) as EventConfiguration;
it('offers new event sources, filters existing sources and preserves the fixed callback protocol',async()=>{
 h.rows['data-sources']=[{...source,id:'event-1',fields:{kind:'event'}},{...source,id:'disabled-event',status:'disabled',fields:{kind:'event'}},{...source,id:'mock-event',source:'mock',fields:{kind:'event'}},source];
 let retained:EventConfiguration|null=null;vi.spyOn(EventConfigurationClient.prototype,'pending').mockImplementation(()=>retained);
 const start=vi.spyOn(EventConfigurationClient.prototype,'start').mockImplementation(async()=>retained=eventPending('done')),onSaved=vi.fn();
 const view=()=>render(()=>RealEventDialog({onClose:vi.fn(),onSaved}));let node=view();const html=renderToStaticMarkup(node);
 expect(html).toContain('服务身份 ID');expect(html).toContain('不使用人员 ID');expect(html).toContain('HMAC-SHA256');expect(html).toContain('event_id');expect(html).toContain('invocation_id');
 const values=elements(node).filter(e=>e.type===Input&&e.props.readOnly).map(e=>e.props.value);expect(values).toEqual(['/v1/capability-invocations/{invocation_id}/callbacks']);
 const options=elements(elements(node).find(e=>e.type===Select)!.props.children as ReactNode).filter(e=>e.type==='option');expect(options.map(e=>e.props.value)).toEqual(['','new','event-1']);
 eventField(node,'事件名称','Original Event');eventField(view(),'服务身份 ID','service-id');select(view(),'来源系统','event-1');field(view(),'signing_credential_ref','signing-id');submit(view());await flush();node=view();
 expect(start).toHaveBeenCalledExactlyOnceWith({source:'event-1',sourceName:'',name:'Original Event',service:'service-id',credential:'signing-id'});expect(renderToStaticMarkup(node)).toContain('事件配置已保存');expect(renderToStaticMarkup(node)).toContain('capability-1');expect(button(node,'保存事件配置')).toBeUndefined();click(node,'关闭');expect(onSaved).toHaveBeenCalledOnce();
});
it('locks event input during submission and recovers a partial binding read-only before continuing',async()=>{
 let retained:EventConfiguration|null=null;vi.spyOn(EventConfigurationClient.prototype,'pending').mockImplementation(()=>retained);
 const late=deferred<EventConfiguration>(),start=vi.spyOn(EventConfigurationClient.prototype,'start').mockReturnValue(late.promise),onSaved=vi.fn();
 const recover=vi.spyOn(EventConfigurationClient.prototype,'recover').mockImplementation(async()=>retained=eventPending('candidate'));
 const view=()=>render(()=>RealEventDialog({onClose:vi.fn(),onSaved}));eventField(view(),'事件名称','Original Event');eventField(view(),'服务身份 ID','service-id');select(view(),'来源系统','event-1');field(view(),'signing_credential_ref','signing-id');submit(view());const pending=view();expect(elements(pending).find(e=>e.type===Modal)!.props.dismissible).toBe(false);expect(elements(pending).find(e=>e.type===Select)!.props.disabled).toBe(true);submit(pending);expect(start).toHaveBeenCalledOnce();
 retained=eventPending('binding',true);late.reject(Error('event_unknown'));await flush();let node=view();expect(renderToStaticMarkup(node)).toContain('错误码：event_unknown');expect(renderToStaticMarkup(node)).toContain('原操作待核实');expect(button(node,'保存事件配置')).toBeUndefined();click(node,'核实原事件配置');await flush();node=view();expect(recover).toHaveBeenCalledOnce();expect(button(node,'继续保存事件配置')).toBeDefined();expect(start).toHaveBeenCalledOnce();click(node,'关闭');expect(onSaved).toHaveBeenCalledOnce();
});
it('keeps event submission disabled when source access fails and explains the original code',()=>{
 h.errors['data-sources']='access_denied';vi.spyOn(EventConfigurationClient.prototype,'pending').mockReturnValue(null);const start=vi.spyOn(EventConfigurationClient.prototype,'start'),node=render(()=>RealEventDialog({onClose:vi.fn(),onSaved:vi.fn()}));
 expect(button(node,'保存事件配置').props.disabled).toBe(true);expect(renderToStaticMarkup(node)).toContain('资源操作未完成，请核对当前状态（错误码：access_denied）');expect(start).not.toHaveBeenCalled();
});

async function discovery(rows:RecordModel[]=[capability],runs:DiscoveryReceipt[]=[run],currentSource=source){
 h.rows.capabilities=rows;vi.spyOn(integrationDiscovery,'load').mockResolvedValue({bindings:[binding],runs});
 const view=()=>render(()=>RealSchemaDiscovery({source:currentSource}));view();cleanups=h.effects.map(effect=>effect());await flush();return view;
}
it.each([['Event','事件'],['REST API','REST API'],['PostgreSQL','PostgreSQL'],['Future source','Future source']])('localizes source type %s as %s without translating database metadata types',async(type,label)=>{
 const currentSource={...source,fields:{...source.fields,type}},metadataRun={...run,metadata:{...run.metadata!,columns:[{name:'event_type',type:'Event',nullable:false}]}},view=await discovery([capability],[metadataRun],currentSource),html=renderToStaticMarkup(view());
 expect(html).toContain(label+'');expect(html).toContain('结构变化需要重新验证');expect(html).not.toContain('Schema 变化');expect(html).toContain('<td>Event</td>');expect(currentSource.fields.type).toBe(type);expect(metadataRun.metadata.columns[0].type).toBe('Event');
});
it('localizes discovery kinds and lifecycle while retaining exact metadata, source and binding revision filtering',async()=>{
 const old={...run,id:'old-run',metadata:{...run.metadata!,revision:3},candidates:[{id:'old-detected',name:'old',kind:'Action' as const,locator:'/old'}]},view=await discovery([capability,{...capability,id:'unrelated',fields:{...capability.fields,provider:'other-source'}},{...capability,id:'old-capability',fields:{...capability.fields,capability_id:'old-detected'}}],[old,run]);
 const node=view(),html=renderToStaticMarkup(node);for(const value of ['查看元数据','PostgreSQL','候选企业能力','查询 · 审查中','public.orders','order_id','int8','发现结果用于后续契约配置'])expect(html).toContain(value);
 expect(elements(node).filter(e=>e.type===Checkbox)).toHaveLength(1);expect(html).not.toContain('old-capability');expect(source.fields.kind).toBe('postgresql');expect(capability.status).toBe('Review');expect(binding.revision).toBe(4);
 expect(button(node,'测试只读查询').props.disabled).toBe(true);const check=elements(node).find(e=>e.type===Checkbox)!;(check.props.onChange as (event:unknown)=>void)({target:{checked:true}});const selected=view();expect(button(selected,'测试只读查询').props.disabled).toBe(false);expect(button(selected,'提交 1 项候选契约审查').props.disabled).toBe(true);click(selected,'测试只读查询');expect(elements(view()).find(e=>e.type===CapabilityTestDialog)!.props.record).toBe(capability);
});
it('submits Candidate review with the unchanged record and action and does not admit Detected',async()=>{
 const candidate={...capability,status:'Candidate'},view=await discovery([candidate]),transition=vi.spyOn(platform.http.integrations,'transition').mockResolvedValue(candidate);
 (elements(view()).find(e=>e.type===Checkbox)!.props.onChange as (event:unknown)=>void)({target:{checked:true}});const node=view();expect(button(node,'提交 1 项候选契约审查').props.disabled).toBe(false);expect(button(node,'测试只读查询').props.disabled).toBe(true);click(node,'提交 1 项候选契约审查');await flush();expect(transition).toHaveBeenCalledExactlyOnceWith(candidate,'review');
 h.rows.capabilities=[{...candidate,status:'Detected'}];const detected=view();expect(button(detected,'提交 1 项候选契约审查').props.disabled).toBe(true);click(detected,'提交 1 项候选契约审查');await flush();expect(transition).toHaveBeenCalledOnce();expect(renderToStaticMarkup(view())).toContain("请先配置完整能力契约，再提交审查。");
});
it('opens the selected discovered contract editor without starting a test or a review',async()=>{
 const detected={...capability,status:'Detected'},view=await discovery([detected]);
 const transition=vi.spyOn(platform.http.integrations,'transition'),test=vi.spyOn(integrationWorkspace,'testIntent');
 expect(button(view(),'配置能力契约').props.disabled).toBe(true);
 (elements(view()).find(e=>e.type===Checkbox)!.props.onChange as (event:unknown)=>void)({target:{checked:true}});
 click(view(),'配置能力契约');
 const editor=elements(view()).find(e=>e.type===CapabilityContractDialog)!;expect(editor.props.record).toBe(detected);
 expect(transition).not.toHaveBeenCalled();expect(test).not.toHaveBeenCalled();
 (editor.props.onSaved as ()=>void)();expect(h.reload).toHaveBeenCalledOnce();expect(elements(view()).some(e=>e.type===CapabilityContractDialog)).toBe(false);
});
it('refreshes discovery through one exact intent and blocks a new scan after an unknown write',async()=>{
 const confirm=vi.fn().mockRejectedValue(Error('discovery_unknown')),refresh=vi.fn(),intent=vi.spyOn(integrationDiscovery,'intent').mockReturnValue({requestId:'request-1',sent:true,confirm,refresh} as unknown as DiscoveryIntent),view=await discovery();
 click(view(),'重新扫描结构');await flush();const node=view();expect(intent).toHaveBeenCalledExactlyOnceWith(source.id,binding);expect(button(node,'读取原结构回执').props.disabled).not.toBe(true);expect(renderToStaticMarkup(node)).toContain('状态：未知');expect(renderToStaticMarkup(node)).toContain('错误码：discovery_unknown');expect(confirm).toHaveBeenCalledOnce();expect(refresh).not.toHaveBeenCalled();
});
it('uses the same discovery intent for receipt reads and displays the returned state in Chinese',async()=>{
 const receipt={id:'job-1',requestId:'request-1',bindingId:binding.id,bindingRevision:4,state:'queued' as const,resultId:null},confirm=vi.fn().mockResolvedValue(receipt),refresh=vi.fn().mockResolvedValue({...receipt,state:'completed',resultId:run.id}),intent=vi.spyOn(integrationDiscovery,'intent').mockReturnValue({requestId:'request-1',sent:true,confirm,refresh} as unknown as DiscoveryIntent),view=await discovery();
 h.recover.mockImplementation(refresh);click(view(),'重新扫描结构');await flush();expect(renderToStaticMarkup(view())).toContain('状态：已排队');click(view(),'刷新结构回执');await flush();expect(renderToStaticMarkup(view())).toContain('状态：已完成');expect(intent).toHaveBeenCalledOnce();expect(confirm).toHaveBeenCalledOnce();expect(refresh).toHaveBeenCalledOnce();
});

const testStates=[['queued','已排队','blue'],['dispatching','发送中','blue'],['passed','通过','blue'],['failed','失败','red'],['result_unknown','结果未知','blue'],['rejected','已拒绝','blue']] as const;
it.each(testStates)('localizes test receipt %s as %s and retains its original %s tone without exposing unverified output',async(state,label,tone)=>{
 const receipt:CapabilityTestReceipt={id:'test-1',requestId:'request-1',revision:2,capabilityId:capability.id,version:1,state,output:{verified_output:'only-if-passed'},updatedAt:'2026-10-18T00:00:00Z'},confirm=vi.fn().mockResolvedValue(receipt),refresh=vi.fn().mockResolvedValue(receipt),intent=vi.spyOn(integrationWorkspace,'testIntent').mockReturnValue({requestId:'request-1',sent:true,confirm,refresh} as unknown as CapabilityTestIntent);
 const view=()=>render(()=>CapabilityTestDialog({record:capability,onClose:vi.fn()}));let node=view();const input='{"property_name":7}';
 expect(renderToStaticMarkup(node)).toContain('契约测试确认');expect(renderToStaticMarkup(node)).toContain("操作测试可能改变测试系统状态；事件测试需签名证据。完成后仍需审查与发布。");expect(elements(node).find(e=>e.type==='pre')!.props.children).toBe(capability.fields.input);expect(intent).not.toHaveBeenCalled();
 (elements(node).find(e=>e.type===Textarea)!.props.onChange as (event:unknown)=>void)({target:{value:input}});click(view(),'确认运行测试运行');await flush();node=view();const html=renderToStaticMarkup(node);
 expect(html).toContain('class="badge tone-'+tone+'">'+label+'</span>');expect(html.includes('verified_output')).toBe(state==='passed');expect(intent).toHaveBeenCalledExactlyOnceWith(capability,{property_name:7});expect(elements(node).find(e=>e.type===Textarea)!.props.value).toBe(input);expect(elements(node).find(e=>e.type===Textarea)!.props.disabled).toBe(true);expect(receipt.state).toBe(state);
 h.recover.mockImplementation(refresh);click(node,'刷新测试回执');await flush();expect(intent).toHaveBeenCalledOnce();expect(confirm).toHaveBeenCalledOnce();expect(refresh).toHaveBeenCalledOnce();
});
it('retains the request ID and prevents a second test intent after an unknown write',async()=>{
 const confirm=vi.fn().mockRejectedValue(Error('test_unknown')),intent=vi.spyOn(integrationWorkspace,'testIntent').mockReturnValue({requestId:'request-1',sent:true,confirm,refresh:vi.fn()} as unknown as CapabilityTestIntent),view=()=>render(()=>CapabilityTestDialog({record:capability,onClose:vi.fn()}));
 click(view(),'确认运行测试运行');await flush();const node=view();expect(button(node,'确认运行测试运行')).toBeUndefined();expect(button(node,'读取原测试回执')).toBeDefined();expect(renderToStaticMarkup(node)).toContain('错误码：test_unknown');expect(renderToStaticMarkup(node)).toContain('请求 ID：request-1');expect(renderToStaticMarkup(node)).toContain('原请求待核实');await flush();expect(intent).toHaveBeenCalledOnce();expect(confirm).toHaveBeenCalledOnce();
});
it('keeps invalid JSON local and does not create a test intent',async()=>{
 const intent=vi.spyOn(integrationWorkspace,'testIntent'),view=()=>render(()=>CapabilityTestDialog({record:capability,onClose:vi.fn()}));const node=view();(elements(node).find(e=>e.type===Textarea)!.props.onChange as (event:unknown)=>void)({target:{value:'{invalid'}});click(view(),'确认运行测试运行');await flush();expect(intent).not.toHaveBeenCalled();expect(button(view(),'确认运行测试运行').props.disabled).toBe(false);expect(renderToStaticMarkup(view())).toContain('测试输入 JSON 格式无效，请核对后重试。');
});
it('recovers adopted test evidence after a lost reply without another attach command',async()=>{
 const receipt:CapabilityTestReceipt={id:'test-1',requestId:'request-1',revision:3,capabilityId:capability.id,version:1,state:'passed',output:{},updatedAt:'2026-11-05T00:00:00Z'};
 vi.spyOn(integrationWorkspace,'testIntent').mockReturnValue({requestId:'request-1',sent:true,confirm:vi.fn().mockResolvedValue(receipt)} as unknown as CapabilityTestIntent);
 const get=vi.spyOn(platform,'get').mockResolvedValue({...capability,fields:{...capability.fields,test_evidence:'null'}});
 const attach=vi.spyOn(platform.http.integrations,'attachTest').mockRejectedValue(new Error('reply lost'));
 const view=()=>render(()=>CapabilityTestDialog({record:capability,onClose:vi.fn()}));
 click(view(),'确认运行测试运行');await flush();click(view(),'采用测试结果');await flush();
 expect(attach).toHaveBeenCalledExactlyOnceWith('test-1',capability.id);
 click(view(),'核实测试结果采用状态');await flush();expect(attach).toHaveBeenCalledOnce();
 expect(renderToStaticMarkup(view())).not.toContain('测试结果已采用');
 get.mockResolvedValue({...capability,fields:{...capability.fields,test_evidence:JSON.stringify({passed:true,evidence_ref:'capability-test:test-1'})}});
 click(view(),'核实测试结果采用状态');await flush();expect(attach).toHaveBeenCalledOnce();
 expect(renderToStaticMarkup(view())).toContain('测试结果已采用');
});
it('keeps an asynchronous API SyntaxError distinct from invalid input and preserves the unknown intent lock',async()=>{
 const confirm=vi.fn().mockRejectedValue(new SyntaxError('synthetic API parse failure')),intent=vi.spyOn(integrationWorkspace,'testIntent').mockReturnValue({requestId:'request-1',sent:true,confirm,refresh:vi.fn()} as unknown as CapabilityTestIntent),view=()=>render(()=>CapabilityTestDialog({record:capability,onClose:vi.fn()}));
 click(view(),'确认运行测试运行');await flush();const node=view(),html=renderToStaticMarkup(node);expect(html).toContain('synthetic API parse failure');expect(html).not.toContain('测试输入 JSON 格式无效');expect(html).toContain('原请求待核实');expect(button(node,'确认运行测试运行')).toBeUndefined();expect(button(node,'读取原测试回执')).toBeDefined();await flush();expect(intent).toHaveBeenCalledOnce();expect(confirm).toHaveBeenCalledOnce();
});

it('keeps the source made by a rejected binding step and reuses it on retry instead of creating another',async()=>{
 const confirm=vi.fn().mockRejectedValueOnce(new HttpResponseError(422,'validation','普通 http 只允许用于本机或内网地址')).mockResolvedValueOnce({source,binding:{id:binding.id,revision:1}});
 const snapshot=vi.fn().mockReturnValueOnce({source}).mockReturnValue({source,binding:{id:binding.id,revision:1}});
 const intent=vi.spyOn(integrationConfiguration,'sourceIntent').mockReturnValue({confirm,snapshot} as unknown as ConfigurationIntent);
 const view=()=>render(()=>RealConnectionDialog({type:'MySQL',onClose:vi.fn(),onSaved:vi.fn()}));
 field(view(),'credential_ref','credential-id');submit(view());await flush();
 const node=view();expect(renderToStaticMarkup(node)).toContain('普通 http 只允许用于本机或内网地址');
 expect(button(node,'保存数据源').props.disabled).toBe(false);
 submit(node);await flush();
 expect(intent).toHaveBeenCalledTimes(2);expect(intent.mock.calls[0][2]).toBeUndefined();expect(intent.mock.calls[1][2]).toBe(source);
 expect(confirm).toHaveBeenCalledTimes(2);
});
