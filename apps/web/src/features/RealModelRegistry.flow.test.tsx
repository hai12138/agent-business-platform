import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import {ModelGovernanceClient,type ModelConfiguration,type MetadataRecord} from '../data/model-governance';
import {Button,Field,Input,Modal,PageHeader,Select} from '../ui/components';
import {RegistrySession,ModelConnectionFields} from './RealModelRegistry';
import {RealModelCredentials} from './RealModelCredentials';
import {ModelFormConnection} from './ModelFormConnection';
import {SavedModelKey} from './SavedModelKey';
import {ModelRegistryView} from './ModelRegistryView';
import {initialModelConfiguration,initialModelReason,applyModelProviderPreset,modelConnectionFieldErrors} from './model-provider-presets';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,rows:[] as unknown[],reload:vi.fn(),navigate:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useEffect:()=>undefined}));
vi.mock('../ui/router',()=>({useLocation:()=>'/settings/models',Link:()=>null,navigate:h.navigate}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:()=>({data:h.rows,loading:false,error:null,reload:h.reload})}));
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function view(){h.cursor=0;return RegistrySession({generation:accessToken.snapshot()});}
function click(node:ReactNode,label:string){const button=elements(node).find(e=>e.type===Button&&e.props.children===label)!;expect(button).toBeDefined();return (button.props.onClick as ()=>void)();}
function open(){const start=view();expect(elements(start).find(e=>e.type===PageHeader)).toBeDefined();click(start,'新增模型');return view();}
function fields(node:ReactNode){return elements(node).find(e=>e.type===ModelConnectionFields)!;}
function change(node:ReactNode,patch:Partial<ModelConfiguration>){const field=fields(node);(field.props.onChange as (form:ModelConfiguration)=>void)({...field.props.form as ModelConfiguration,...patch});}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
const id='a8800000-0000-4000-8000-000000000001';
const saved=():MetadataRecord<ModelConfiguration>=>({id,revision:1,selected_revision:1,disabled:false,configuration:initialModelConfiguration(),verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id,trace_id:id,reason:initialModelReason,created_at:'2026-10-09T00:00:00Z',updated_at:'2026-10-09T00:00:00Z'});
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.rows=[];h.reload.mockClear();h.navigate.mockClear();vi.stubGlobal('window',{isSecureContext:true,location:{protocol:'https:'}});accessToken.accept('synthetic-model-form',600);});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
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
  click(node,'保存配置');click(node,'保存配置');expect(save).toHaveBeenCalledExactlyOnceWith(initialModelConfiguration(),'',undefined);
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
it('PROD creation remains metadata only and never opens TEST key entry',async()=>{
  const record={...saved(),configuration:{...initialModelConfiguration(),environment:'PROD' as const}};vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue(record);change(open(),{environment:'PROD'});click(view(),'保存配置');await flush();expect(elements(view()).some(e=>e.type===RealModelCredentials||e.type===ModelFormConnection)).toBe(false);expect(elements(view()).some(e=>e.type===SavedModelKey)).toBe(true);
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
  const choices=(tree:ReactNode,label:string)=>Children.toArray(select(tree,label).props.children).filter(isValidElement<{value:string;children:ReactNode}>).map(option=>[option.props.value,option.props.children]);
  expect(choices(node,'运行环境')).toEqual([['TEST','测试环境'],['PROD','生产环境']]);
  expect(choices(node,'模型类型')).toEqual([['Chat','对话生成'],['Embedding','文本向量'],['Vision','视觉理解'],['Reranker','检索重排']]);
  expect(choices(node,'部署位置')).toEqual([['cloud','云端'],['local','本地']]);
  select(node,'模型类型').props.onChange?.({target:{value:'Embedding'}} as ChangeEvent<HTMLSelectElement>);
  const dimension=elements(view()).find(element=>element.type===Field&&element.props.label==='文本向量声明维度')!;expect(dimension).toBeDefined();
  const input=elements(dimension).find(element=>element.type===Input) as ReactElement<Parameters<typeof Input>[0]>;input.props.onChange?.({target:{value:'1024'}} as ChangeEvent<HTMLInputElement>);
  expect(elements(view()).some(element=>element.type===Field&&element.props.label==='最大输出词元数')).toBe(true);
  const configuration={...initial,type:'Embedding' as const,embedding_dimensions:1024};
  const save=vi.spyOn(ModelGovernanceClient.prototype,'saveConfiguration').mockResolvedValue({...saved(),configuration});click(view(),'保存配置');await flush();
  expect(save).toHaveBeenCalledExactlyOnceWith(configuration,'',undefined);expect(initialModelConfiguration()).toEqual(initial);
});
