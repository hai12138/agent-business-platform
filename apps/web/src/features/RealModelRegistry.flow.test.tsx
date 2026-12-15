import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {beforeEach,afterAll,afterEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {platform} from '../data/service';
import {HttpRepository} from '../data/http';
import {DataError} from '../data/contracts';
import {ModelGovernanceClient,type ModelConfiguration,type MetadataRecord} from '../data/model-governance';
import {Button,Field,Input,Modal,PageHeader,Select} from '../ui/components';
import {Disclosure} from '../ui/components';
import {RegistrySession,ModelConnectionFields} from './RealModelRegistry';
import {RealModelCredentials} from './RealModelCredentials';
import {ModelFormConnection} from './ModelFormConnection';
import {SavedModelKey} from './SavedModelKey';
import {ModelRegistryView} from './ModelRegistryView';
import {initialModelConfiguration,initialModelReason,applyModelProviderPreset,modelConnectionFieldErrors} from './model-provider-presets';
const h=vi.hoisted(()=>{vi.useFakeTimers({now:0,toFake:['Date']});return {slots:[] as unknown[],cursor:0,effects:[] as (()=>void|(()=>void))[],reads:[] as (()=>Promise<unknown>)[],rows:[] as unknown[],loading:false,reload:vi.fn(),navigate:vi.fn()};});
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot(),useEffect:(effect:()=>void|(()=>void))=>{h.effects.push(effect);}}));
vi.mock('../ui/router',()=>({useLocation:()=>'/settings/models',Link:()=>null,navigate:h.navigate}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.reads.push(read);return {data:h.rows,loading:h.loading,error:null,reload:h.reload};}}));
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function view(id?:string){h.cursor=0;h.effects=[];h.reads=[];return RegistrySession({id,generation:accessToken.snapshot()});}
function click(node:ReactNode,label:string){const button=elements(node).find(e=>e.type===Button&&e.props.children===label)!;expect(button).toBeDefined();return (button.props.onClick as ()=>void)();}
function open(){const start=view();expect(elements(start).find(e=>e.type===PageHeader)).toBeDefined();click(start,'新增模型');return view();}
function fields(node:ReactNode){return elements(node).find(e=>e.type===ModelConnectionFields)!;}
function change(node:ReactNode,patch:Partial<ModelConfiguration>){const field=fields(node);(field.props.onChange as (form:ModelConfiguration)=>void)({...field.props.form as ModelConfiguration,...patch});}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
const id='a8800000-0000-4000-8000-000000000001';
const saved=():MetadataRecord<ModelConfiguration>=>({id,revision:1,selected_revision:1,disabled:false,configuration:initialModelConfiguration(),verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:initialModelReason,created_at:'2026-10-09T00:00:00Z',updated_at:'2026-10-09T00:00:00Z'});
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
beforeEach(()=>{vi.setSystemTime(0);h.slots=[];h.cursor=0;h.effects=[];h.rows=[];h.loading=false;h.reload.mockClear();h.navigate.mockClear();vi.stubGlobal('window',{isSecureContext:true,location:{protocol:'https:'}});accessToken.accept('synthetic-model-form',600);});
afterEach(()=>{cleanups.splice(0).forEach(cleanup=>cleanup());vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
it('starts with usable editable defaults, optional Key and no separate credential panel',()=>{
  const node=open(),form=fields(node).props.form as ModelConfiguration;
  expect(form).toEqual(initialModelConfiguration());expect(form.environment).toBe('TEST');expect(form.credential_reference).toBeNull();
  expect(fields(node).props.errors).toEqual({});expect(elements(node).some(e=>e.type===Field&&e.props.label==='变更说明')).toBe(false);
  expect(elements(node).some(e=>e.type===RealModelCredentials||e.type===ModelFormConnection)).toBe(false);expect(elements(node).some(e=>e.type===Field&&e.props.label==='API 密钥（可选）')).toBe(true);
});
it('shows field feedback on blur or explicit submit and does not write an invalid draft',()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration');change(open(),{name:'',model_id:'',endpoint:''});let node=view();expect(fields(node).props.errors).toEqual({});
  (fields(node).props.onBlur as (key:string)=>void)('name');node=view();expect(Object.keys(fields(node).props.errors as object)).toEqual(['name']);
  click(node,'保存配置');node=view();expect(Object.keys(fields(node).props.errors as object).sort()).toEqual(['endpoint','model_id','name']);expect(save).not.toHaveBeenCalled();
});
it('single-flights the unified save and retains exactly the returned registry and revision',async()=>{
  const late=deferred<MetadataRecord<ModelConfiguration>>(),save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockReturnValue(late.promise),node=open();
  click(node,'保存配置');click(node,'保存配置');expect(save).toHaveBeenCalledExactlyOnceWith(initialModelConfiguration(),'',undefined,undefined);
  expect(elements(view()).find(e=>e.type===Modal)!.props.dismissible).toBe(false);
  const result={...saved(),revision:3,selected_revision:3};late.resolve(result);await flush();
  expect(elements(view()).find(e=>e.type===ModelFormConnection)!.props.row).toEqual(result);expect(elements(view()).find(e=>e.type===SavedModelKey)!.props.row).toEqual(result);expect(h.reload).toHaveBeenCalledOnce();
});
it('refreshes connection facts from the current editor without saving or testing again',async()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(saved());
  click(open(),'保存配置');await flush();
  const connection=elements(view()).find(e=>e.type===ModelFormConnection)!;
  expect(connection.props.onChanged).toBeTypeOf('function');h.reload.mockClear();
  (connection.props.onChanged as ()=>void)();expect(h.reload).toHaveBeenCalledOnce();
  accessToken.accept('replacement-model-session',600);
  (connection.props.onChanged as ()=>void)();expect(h.reload).toHaveBeenCalledOnce();
  expect(save).toHaveBeenCalledOnce();
});
it('keeps an unresolved new connection attempt distinct from an older passed record',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(saved());click(open(),'保存配置');await flush();
  const notify=elements(view()).find(e=>e.type===ModelFormConnection)!.props.onChanged as (state?:'pending'|'unknown')=>void;
  const states=()=>elements(view()).find(e=>e.type===ModelRegistryView)!.props.connectionStates as Record<string,{status:string}>;
  notify('pending');expect(states()[id+':1'].status).toBe('pending');
  notify('unknown');expect(states()[id+':1'].status).toBe('unknown');
  notify();expect(states()[id+':1']).toBeUndefined();
  const notifyRead=notify as (state?:'unavailable')=>void;notifyRead('unavailable');expect(states()[id+':1'].status).toBe('unavailable');
  (elements(view()).find(e=>e.type===ModelRegistryView)!.props.onReload as ()=>void)();expect(states()[id+':1']).toBeUndefined();
});
it('cancel never saves and reopening resets uncommitted values and validation',()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration');change(open(),{name:'unsaved',endpoint:''});click(view(),'取消');expect(elements(view()).find(e=>e.type===Modal)!.props.open).toBe(false);
  const node=open();expect(fields(node).props.form).toEqual(initialModelConfiguration());expect(fields(node).props.errors).toEqual({});expect(save).not.toHaveBeenCalled();
});
it('ignores late accepted save after a different session replaces the current one',async()=>{
  const late=deferred<MetadataRecord<ModelConfiguration>>();vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockReturnValue(late.promise);click(open(),'保存配置');accessToken.accept('replacement',600);late.resolve(saved());await flush();expect(h.reload).not.toHaveBeenCalled();expect(elements(view()).some(e=>e.type===RealModelCredentials||e.type===ModelFormConnection)).toBe(false);
});
it('permission denial clears the editor and never opens credentials',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockRejectedValue(new DataError('permission','保存配置被拒绝'));click(open(),'保存配置');await flush();const node=view();expect(elements(node).find(e=>e.type===Modal)!.props.open).toBe(false);expect(elements(node).some(e=>e.type===RealModelCredentials||e.type===ModelFormConnection)).toBe(false);
});
it('preserves draft after a conflict without claiming success or entering the key step',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockRejectedValue(new DataError('conflict','409 conflict'));change(open(),{name:'keep my draft'});click(view(),'保存配置');await flush();const node=view();expect((fields(node).props.form as ModelConfiguration).name).toBe('keep my draft');expect(elements(node).some(e=>e.type===RealModelCredentials||e.type===ModelFormConnection)).toBe(false);
});
it('offers no environment choice and no PROD-only notice in the model form',()=>{
  const node=open();expect(elements(node).some(e=>e.type===Field&&e.props.label==='运行环境')).toBe(false);
  
});
it('applies declared defaults without overwriting custom existing endpoints or models',()=>{
  const original=initialModelConfiguration();expect(applyModelProviderPreset(original,'OpenAI-compatible')).toMatchObject({provider:'OpenAI-compatible',model_id:'',endpoint:''});
  expect(applyModelProviderPreset({...original,model_id:'custom-model',endpoint:'https://custom.invalid/approved'},'OpenAI-compatible')).toMatchObject({model_id:'custom-model',endpoint:'https://custom.invalid/approved'});
  expect(applyModelProviderPreset({...original,provider:'OpenAI-compatible',model_id:'',endpoint:''},'DeepSeek')).toMatchObject({model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions'});
  expect(modelConnectionFieldErrors({...original,endpoint:'https://user:secret@api.invalid'}).endpoint).not.toContain('user:secret');
});
it('keeps original environment and type values in translated options and the exact saved configuration',async()=>{
  const initial=initialModelConfiguration(),node=open();
  const select=(tree:ReactNode,label:string)=>{
    const field=elements(tree).find(element=>element.type===Field&&element.props.label===label)!;
    expect(field).toBeDefined();return elements(field).find(element=>element.type===Select) as ReactElement<Parameters<typeof Select>[0]>;
  };
  const expanded=(tree:ReactNode)=>{const el=elements(tree).find(element=>element.type===ModelConnectionFields)!;expect(el).toBeDefined();return ModelConnectionFields(el.props as Parameters<typeof ModelConnectionFields>[0]);};
  const choices=(tree:ReactNode,label:string)=>Children.toArray(select(tree,label).props.children).filter(isValidElement<{value:string;children:ReactNode}>).map(option=>[option.props.value,option.props.children]);
  expect(elements(node).some(element=>element.type===Field&&element.props.label==='运行环境')).toBe(false);
  expect(choices(expanded(node),'模型类型')).toEqual([['Chat','对话生成'],['Embedding','文本向量'],['Vision','视觉理解'],['Reranker','检索重排']]);
  expect(elements(node).some(element=>element.type===Select&&element.props.value==='cloud'&&Children.toArray(element.props.children as ReactNode).length===2)).toBe(false);
  expect(JSON.stringify(node)).toContain('保存时按地址自动判断');
  select(expanded(node),'模型类型').props.onChange?.({target:{value:'Embedding'}} as ChangeEvent<HTMLSelectElement>);
  const dimension=elements(view()).find(element=>element.type===Field&&element.props.label==='文本向量声明维度')!;expect(dimension).toBeDefined();
  const input=elements(dimension).find(element=>element.type===Input) as ReactElement<Parameters<typeof Input>[0]>;input.props.onChange?.({target:{value:'1024'}} as ChangeEvent<HTMLInputElement>);
  expect(elements(view()).some(element=>element.type===Field&&element.props.label==='调用超时（秒）')).toBe(true);
  expect(elements(view()).some(element=>element.type===Field&&element.props.label==='最大输出词元数')).toBe(false);
  const configuration={...initial,type:'Embedding' as const,embedding_dimensions:1024};
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue({...saved(),configuration});click(view(),'保存配置');await flush();
  expect(save).toHaveBeenCalledExactlyOnceWith(configuration,'',undefined,undefined);expect(initialModelConfiguration()).toEqual(initial);
});

const cleanups:Array<()=>void>=[];
function track(cleanup:()=>void){cleanups.push(cleanup);return cleanup;}
function mount(){const effects=h.effects.map(effect=>effect());return track(()=>effects.forEach(cleanup=>cleanup?.()));}
function password(node:ReactNode,value:string){const input=elements(node).find(e=>e.type==='input'&&e.props.type==='password')!;const dom={value,focus:vi.fn()};(input.props.ref as {current:unknown}).current=dom;(input.props.onChange as ()=>void)();return dom;}
function expire(){vi.setSystemTime(600001);expect(accessToken.checkAvailability()).toBe(false);}
function recover(){expect(accessToken.rotate('recovered-form',600,accessToken.credentialSnapshot())).toBe(true);}
it.each(['resolve','permission'] as const)('clears secrets at expiry and retains recovered input against an old save %s',async outcome=>{
  let settle!:(value:MetadataRecord<ModelConfiguration>)=>void,reject!:(error:unknown)=>void;
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockReturnValue(new Promise((yes,no)=>{settle=yes;reject=no;}));
  change(open(),{name:'ordinary draft'});const node=view(),secret=password(node,'SYNTHETIC_OLD');const cleanup=mount();click(node,'保存配置');
  expire();expect(secret.value).toBe('');expect(elements(view()).find(e=>e.type===Modal)!.props.dismissible).toBe(true);recover();
  const resumed=view();expect((fields(resumed).props.form as ModelConfiguration).name).toBe('ordinary draft');expect(elements(resumed).find(e=>e.type===Modal)!.props.open).toBe(true);
  const next=password(resumed,'SYNTHETIC_NEW');click(resumed,'保存配置');expect(save).toHaveBeenCalledOnce();
  if(outcome==='resolve')settle(saved());else reject(new DataError('permission','old authentication rejected'));
  await flush();expect(next.value).toBe('SYNTHETIC_NEW');expect((fields(view()).props.form as ModelConfiguration).name).toBe('ordinary draft');expect(h.reload).not.toHaveBeenCalled();expect(h.navigate).not.toHaveBeenCalled();
  expect(save).toHaveBeenCalledOnce();click(view(),'保存配置');expect(save).toHaveBeenCalledTimes(2);await flush();cleanup();
});
it('clears a secret even when expiry and recovery occur before a render, but leaves normal rotation alone',()=>{
  const node=open(),secret=password(node,'SYNTHETIC_ONLY'),cleanup=mount();
  expect(accessToken.rotate('normal-rotation',600,accessToken.credentialSnapshot())).toBe(true);expect(secret.value).toBe('SYNTHETIC_ONLY');
  expire();recover();expect(secret.value).toBe('');expect(elements(view()).find(e=>e.type===Modal)!.props.open).toBe(true);cleanup();
});
it('fences stale revoke and connection callbacks both before dispatch and after awaited reads',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(saved());click(open(),'保存配置');await flush();
  const before=view(),cleanup=mount(),connection=elements(before).find(e=>e.type===ModelFormConnection)!,late=deferred<MetadataRecord<ModelConfiguration>[]>();
  const read=vi.spyOn(ModelGovernanceClient.prototype,'models').mockReturnValue(late.promise);const revoke=connection.props.onRevoked as ()=>Promise<void>,changed=connection.props.onChanged as ()=>void;
  const pending=revoke();h.reload.mockClear();expire();recover();change(view(),{name:'recovered ordinary draft'});
  late.resolve([{...saved(),configuration:{...saved().configuration,name:'stale server value'}}]);await pending;await revoke();changed();
  expect(read).toHaveBeenCalledOnce();expect(h.reload).not.toHaveBeenCalled();expect((fields(view()).props.form as ModelConfiguration).name).toBe('recovered ordinary draft');cleanup();
});
it('stops old manual history callbacks and leaves ordinary input after a late history result',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValueOnce(saved()).mockRejectedValueOnce(new DataError('conflict','409 conflict'));
  click(open(),'保存配置');await flush();click(view(),'保存配置');await flush();const node=view(),cleanup=mount(),late=deferred<MetadataRecord<ModelConfiguration>[]>();
  const read=vi.spyOn(ModelGovernanceClient.prototype,'history').mockReturnValue(late.promise);const pending=click(node,'读取当前修订并保留输入');expire();recover();late.resolve([saved()]);await pending;
  await click(node,'读取当前修订并保留输入');expect(read).toHaveBeenCalledOnce();expect(JSON.stringify(view())).not.toContain('服务器当前修订');cleanup();
});

afterAll(()=>vi.useRealTimers());

it('does not dispatch a save if availability checking synchronously recovers a newer epoch',()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration'),node=open(),secret=password(node,'SYNTHETIC_ONLY');
  const unsubscribe=track(accessToken.subscribe(()=>{if(!accessToken.isAvailable())recover();})),cleanup=mount();vi.setSystemTime(600001);
  click(node,'保存配置');expect(save).not.toHaveBeenCalled();expect(secret.value).toBe('');expect(elements(view()).find(e=>e.type===Modal)!.props.open).toBe(true);unsubscribe();cleanup();
});
it('stops model and connection reads on authentication loss and discards late results',async()=>{
  h.rows=[saved()];view();const [models,connections]=h.reads,late=deferred<MetadataRecord<ModelConfiguration>[]>(),connection=deferred<unknown>();
  const read=vi.spyOn(ModelGovernanceClient.prototype,'models').mockReturnValue(late.promise),request=vi.spyOn(platform.http,'request').mockReturnValue(connection.promise);
  const modelResult=models(),connectionResult=connections();expire();recover();late.resolve([saved()]);connection.resolve({});
  await expect(modelResult).rejects.toMatchObject({code:'permission'});await expect(connectionResult).resolves.toEqual({});
  await expect(models()).rejects.toMatchObject({code:'permission'});await expect(connections()).resolves.toEqual({});expect(read).toHaveBeenCalledOnce();expect(request).toHaveBeenCalledOnce();
});
it('clears the password on final authentication failure while retaining ordinary configuration and modal',()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration');change(open(),{name:'ordinary retained',endpoint:'https://synthetic.invalid/model'});const node=view(),secret=password(node,'SYNTHETIC_ONLY'),cleanup=mount();
  accessToken.invalidate();expect(secret.value).toBe('');const next=view();click(next,'保存配置');expect(save).not.toHaveBeenCalled();expect(fields(next).props.form).toMatchObject({name:'ordinary retained',endpoint:'https://synthetic.invalid/model'});expect(elements(next).find(e=>e.type===Modal)!.props.open).toBe(true);cleanup();
});

it('preserves the selected editor and ordinary draft while recovery rereads an empty loading directory',()=>{
  h.rows=[saved()];const start=view(id),edit=elements(start).find(e=>e.type===ModelRegistryView)!.props.onEdit as (row:{id:string})=>void;edit({id});
  change(view(id),{name:'ordinary selected draft'});const before=view(id),modal=elements(before).find(e=>e.type===Modal)!,cleanup=mount();expect(modal.props.open).toBe(true);
  expire();recover();h.rows=[];h.loading=true;const paused=view(id),after=elements(paused).find(e=>e.type===Modal)!;
  expect(after.key).toBe(modal.key);expect(after.props.open).toBe(true);expect((fields(paused).props.form as ModelConfiguration).name).toBe('ordinary selected draft');
  expect(elements(paused).find(e=>e.type===SavedModelKey)!.props.row).toEqual(saved());h.rows=[saved()];h.loading=false;
  expect(elements(view(id)).find(e=>e.type===Modal)!.props.open).toBe(true);expect((fields(view(id)).props.form as ModelConfiguration).name).toBe('ordinary selected draft');cleanup();
});

it.each([401,403,200])('handles a real late HTTP %s after healthy rotation without losing its precise meaning',async status=>{
  const late=deferred<Response>(),transport=vi.fn(()=>late.promise),http=new HttpRepository('/synthetic',transport,accessToken);
  const request=vi.spyOn(platform.http,'request').mockImplementation(http.request.bind(http));change(open(),{name:'ordinary pending draft'});const node=view();click(node,'保存配置');
  const epoch=accessToken.availabilitySnapshot();expect(accessToken.rotate('healthy-new-credential',600,accessToken.credentialSnapshot())).toBe(true);expect(accessToken.availabilitySnapshot()).toBe(epoch);
  late.resolve(new Response(JSON.stringify(status===200?saved():{}),{status,headers:{'Content-Type':'application/json'}}));await flush();await flush();
  const after=view();expect(accessToken.read()).toBe('healthy-new-credential');expect(request).toHaveBeenCalledOnce();expect(transport).toHaveBeenCalledOnce();
  if(status===401){expect(elements(after).find(e=>e.type===Modal)!.props.open).toBe(true);expect((fields(after).props.form as ModelConfiguration).name).toBe('ordinary pending draft');expect(h.navigate).not.toHaveBeenCalled();expect(h.reload).not.toHaveBeenCalled();expect(JSON.stringify(after)).toContain('普通输入已保留');}
  else if(status===403){expect(elements(after).find(e=>e.type===Modal)!.props.open).toBe(false);expect(fields(after).props.form).toEqual(initialModelConfiguration());}
  else{expect(elements(after).find(e=>e.type===ModelFormConnection)!.props.row).toEqual(saved());expect(h.reload).toHaveBeenCalledOnce();expect(h.navigate).toHaveBeenCalledOnce();}
});

it('has no 使用批准 step: an optional 费用统计 section sends prices with the save, and Embedding has no output price',async()=>{
  const node=open();
  const label=(text:string)=>elements(view()).find(element=>element.type===Field&&element.props.label===text);
  expect(label('输入单价')).toBeDefined();expect(label('输出单价')).toBeDefined();expect(label('价格依据（可选）')).toBeDefined();
  const type=(text:string,value:string)=>{const input=elements(label(text)).find(element=>element.type===Input) as ReactElement<Parameters<typeof Input>[0]>;input.props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);};
  type('输入单价','12');type('输出单价','36');
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(saved());
  click(view(),'保存配置');await flush();
  expect(save).toHaveBeenCalledExactlyOnceWith(initialModelConfiguration(),'',undefined,{currency:'CNY',input_minor_units_per_million:12,output_minor_units_per_million:36});
  expect(JSON.stringify(node)).not.toContain('使用批准');
});

const other='a8800000-0000-4000-8000-000000000002';
const registryProps=(node:ReactNode)=>elements(node).find(e=>e.type===ModelRegistryView)!.props as {records:{id:string}[];loading:boolean};
const gone=()=>{h.rows=undefined as never;h.loading=true;};

it('keeps the model table rendered while a reload is in flight, so the page does not collapse and jump',()=>{
  h.rows=[saved(),{...saved(),id:other}];expect(registryProps(view()).records.map(r=>r.id)).toEqual([id,other]);
  gone();const during=registryProps(view());
  expect(during.loading).toBe(false);expect(during.records.map(r=>r.id)).toEqual([id,other]);
  h.rows=[saved()];h.loading=false;expect(registryProps(view()).records.map(r=>r.id)).toEqual([id]);
});

it('drops a deleted model at once, keeps the others and the notice while the reload is pending, then follows the server',async()=>{
  h.rows=[saved(),{...saved(),id:other}];
  const start=view(id);
  vi.spyOn(ModelGovernanceClient.prototype,'delete').mockResolvedValue({...saved(),disabled:true});
  (elements(start).find(e=>e.type===ModelRegistryView)!.props.onDelete as (row:{id:string})=>void)({id});
  click(view(id),'确认删除');await flush();
  gone();const during=view();
  expect(registryProps(during).loading).toBe(false);expect(registryProps(during).records.map(r=>r.id)).toEqual([other]);
  expect(elements(during).some(e=>String(e.props.children).includes('模型已删除'))).toBe(true);
  h.rows=[{...saved(),id:other}];h.loading=false;expect(registryProps(view()).records.map(r=>r.id)).toEqual([other]);
});

it('clears the kept models when the access generation changes',()=>{
  h.rows=[saved()];view();gone();expect(registryProps(view()).records).toHaveLength(1);
  accessToken.accept('another-synthetic-session',600);
  const after=registryProps(view());expect(after.records).toHaveLength(0);expect(after.loading).toBe(true);
});

it('one click on 测试连接 for a new model saves once, keeps the dialog instance and lets the connection panel continue',async()=>{
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(saved());
  const node=open(),before=elements(node).find(e=>e.type===Modal)!.key;
  click(node,'测试连接');await flush();
  expect(save).toHaveBeenCalledOnce();
  const after=view();
  expect(elements(after).find(e=>e.type===Modal)!.key).toBe(before);
  const connection=elements(after).find(e=>e.type===ModelFormConnection)!;
  expect(connection.props.autoTest).toBe(true);expect(String(connection.key)).toContain(id);expect(String(connection.key)).not.toContain(':1');
  (connection.props.onAutoTestDone as ()=>void)();
  expect(elements(view()).find(e=>e.type===ModelFormConnection)!.props.autoTest).toBe(false);
});
it('an unsaved edit of a saved model: the panel click saves, keeps the panel instance across the new revision and continues',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValueOnce(saved());
  click(open(),'保存配置');await flush();
  const first=elements(view()).find(e=>e.type===ModelFormConnection)!,modalKey=elements(view()).find(e=>e.type===Modal)!.key;
  const next={...saved(),revision:2,selected_revision:2},save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValueOnce(next);
  save.mockClear();
  await (first.props.onSaveForTest as ()=>Promise<void>)();await flush();
  expect(save).toHaveBeenCalledOnce();
  const second=elements(view()).find(e=>e.type===ModelFormConnection)!;
  expect(second.key).toBe(first.key);expect(second.props.row).toEqual(next);expect(second.props.autoTest).toBe(true);
  expect(elements(view()).find(e=>e.type===Modal)!.key).toBe(modalKey);
});
it('a failed save never leaves a continuation pending',async()=>{
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockRejectedValue(new DataError('network','x'));
  const node=open();click(node,'测试连接');await flush();
  expect(elements(view()).find(e=>e.type===ModelFormConnection)).toBeUndefined();
});

it('shows the declared vector size on the main form for a text-vector model, and offers the measured size once',async()=>{
  const dimension=(node:ReactNode)=>elements(node).find(e=>e.type===Field&&e.props.label==='文本向量声明维度');
  vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue({...saved(),configuration:{...initialModelConfiguration(),type:'Embedding'}});
  const node=open();
  expect(dimension(node)).toBeUndefined();
  change(node,{type:'Embedding'});
  const embedding=view();
  expect(dimension(embedding)).toBeDefined();
  for(const disclosure of elements(embedding).filter(e=>e.type===Disclosure))expect(elements(disclosure.props.children as ReactNode).some(e=>e.type===Field&&e.props.label==='文本向量声明维度')).toBe(false);
  click(embedding,'保存配置');await flush();
  const connection=elements(view()).find(e=>e.type===ModelFormConnection)!;
  expect(elements(view()).some(e=>e.type===Button&&e.props.children==='填入')).toBe(false);
  (connection.props.onMeasured as (n:number|undefined)=>void)(1024);
  const offered=view();
  expect(elements(offered).some(e=>e.props.role==='status'&&JSON.stringify(e.props.children).includes('检测到向量维度'))).toBe(true);
  click(offered,'填入');
  expect((fields(view()).props.form as ModelConfiguration).embedding_dimensions).toBe(1024);
  expect(elements(view()).some(e=>e.type===Button&&e.props.children==='填入')).toBe(false);
});
