import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { LocalModelCredentialAccessReview } from './LocalModelCredentialAccessReview';
import { ModelCredentialGrantOperation,ModelGrantInspectionError,modelCredentialPolicies } from '../data/local-model-credential-grants';
import { accessToken } from '../data/access';
import { Button,Modal,Table } from '../ui/components';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:(effect:()=>()=>void)=>{h.effects.push(effect);}}));
vi.mock('../ui/components',async original=>({...await original<typeof import('../ui/components')>(),Modal:({children}:{children:ReactNode})=><div>{children}</div>}));
const target='a7000000-0000-4000-8000-000000000001',registry='a7000000-0000-4000-8000-000000000005';
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function fixture(){const inspect=vi.fn().mockResolvedValue({subjectId:target,model:{id:registry,revision:1,configuration:{name:'Synthetic model',provider:'synthetic',model_id:'chat'}},policies:modelCredentialPolicies(registry)}),apply=vi.fn(),close=vi.fn(),cancel=vi.fn();const operation={subjectId:target,registryId:registry,inspect,apply,cancel} as unknown as ModelCredentialGrantOperation;return {inspect,apply,close,cancel,view:()=>{h.cursor=0;h.effects=[];return LocalModelCredentialAccessReview({operation,onClose:close});}};}
let cleanups:(()=>void)[]=[];
function mount(){cleanups=h.effects.map(effect=>effect());}
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
function submit(node:ReactNode){const button=elements(node).find(e=>e.type===Button&&String(e.props.children).includes('提交'))!;return (button.props.onClick as ()=>void)();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];accessToken.accept('synthetic',600);});
afterEach(()=>{cleanups.forEach(f=>f());cleanups=[];vi.restoreAllMocks();accessToken.clear();});
it('shows the verified target and all five exact policies before any write',async()=>{
  const f=fixture(),view=f.view();mount();expect(f.apply).not.toHaveBeenCalled();expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);await flush();
  const ready=f.view(),html=renderToStaticMarkup(ready);expect(html).toContain('local-access-admin');expect(html).toContain(target);expect(html).toContain('共 5 项平台允许策略，范围仅为测试环境中的指定资源');expect(html).toContain('不分配给 tester');expect((elements(ready).find(e=>e.type===Table)?.props.rows as unknown[])).toHaveLength(5);expect(f.apply).not.toHaveBeenCalled();
  expect(elements(ready).find(e=>e.type===Modal)!.props.title).toBe('本模型的测试环境凭据权限');
  expect(elements(ready).find(e=>e.type===Table)!.props.rows).toEqual(modelCredentialPolicies(registry));
  for(const label of ['模型凭据','模型注册表','读取','录入','使用','撤销','连接测试','仅上述模型 ID · 测试环境','授权不保存或读取 API 密钥'])expect(html).toContain(label);
  expect(html).not.toContain('API Key');expect(html).not.toContain('explicit_resources');expect(html).not.toContain('model_credential');
});
it('requires successful identity inspection and contains its synchronous failure',async()=>{
  const f=fixture();f.inspect.mockImplementation(()=>{throw Error('private session');});f.view();mount();await flush();submit(f.view());expect(f.apply).not.toHaveBeenCalled();const html=renderToStaticMarkup(f.view());expect(html).toContain('无法核对');expect(html).not.toContain('private session');
});
it('shows the precise disabled-model condition and keeps submission disabled',async()=>{
  const f=fixture();f.inspect.mockRejectedValue(new ModelGrantInspectionError('model','disabled_model','已批准的模型已停用（当前修订 2）。本次核对未创建角色或写入授权。'));
  f.view();mount();await flush();const view=f.view();expect(renderToStaticMarkup(view)).toContain('已停用（当前修订 2）');expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);submit(view);expect(f.apply).not.toHaveBeenCalled();
});
it('single-flights explicit submit and never automatically repeats an unknown write',async()=>{
  const f=fixture();f.apply.mockRejectedValue(Error('private backend'));f.view();mount();await flush();const ready=f.view();submit(ready);submit(ready);await flush();
  expect(f.apply).toHaveBeenCalledExactlyOnceWith();submit(f.view());expect(f.apply).toHaveBeenCalledOnce();const html=renderToStaticMarkup(f.view());expect(html).toContain('请勿重复提交');expect(html).not.toContain('private backend');
});
it('clears an old result and makes an in-flight completion inert after logout',async()=>{
  const f=fixture(),late=deferred<unknown>();f.apply.mockReturnValue(late.promise);f.view();mount();await flush();submit(f.view());accessToken.clear();late.resolve({roleId:'old-private-result'});await flush();
  const view=f.view(),html=renderToStaticMarkup(view);expect(html).toContain('登录身份已改变');expect(html).not.toContain('old-private-result');expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);(elements(view).find(e=>e.type===Modal)!.props.onClose as ()=>void)();expect(f.close).toHaveBeenCalledOnce();
});
it('renders the reread matrix and actual DENY decisions without declaring general feature acceptance',async()=>{
  const f=fixture();f.apply.mockResolvedValue({roleId:'verified-role',assignmentId:'verified-assignment',policyVersion:5,policies:modelCredentialPolicies(registry),advisories:[{resource_type:'plugin_manifest',action:'read',decision:'deny'}]});f.view();mount();await flush();submit(f.view());await flush();
  const html=renderToStaticMarkup(f.view());expect(html).toContain('已重读确认');expect(html).toContain('verified-role');expect(html).toContain('拒绝');expect(html).toContain('不代表测试准入');
});

it('blocks immediate close while submitting and cancels continuation on unmount',async()=>{
  const f=fixture(),late=deferred<unknown>();f.apply.mockReturnValue(late.promise);f.view();mount();await flush();const ready=f.view();submit(ready);
  (elements(ready).find(e=>e.type===Modal)!.props.onClose as ()=>void)();expect(f.close).not.toHaveBeenCalled();expect(elements(f.view()).find(e=>e.type===Modal)!.props.dismissible).toBe(false);
  cleanups.forEach(cleanup=>cleanup());cleanups=[];expect(f.cancel).toHaveBeenCalledOnce();late.resolve({roleId:'stale-result'});await flush();expect(renderToStaticMarkup(f.view())).not.toContain('stale-result');
});
it('localizes returned model actions while preserving the exact permission records and current decisions',async()=>{
  const f=fixture(),policies=modelCredentialPolicies(registry),advisories=[{resource_type:'model_credential',action:'provision',decision:'allow'},{resource_type:'model_registry',action:'test_connection',decision:'deny'}];
  f.apply.mockResolvedValue({roleId:'verified-role',assignmentId:'verified-assignment',policyVersion:5,policies,advisories});f.view();mount();await flush();submit(f.view());await flush();
  const node=f.view(),tables=elements(node).filter(e=>e.type===Table),html=renderToStaticMarkup(node);
  expect(tables[0].props.rows).toEqual(policies);expect(tables[1].props.rows).toEqual(advisories);expect(f.apply).toHaveBeenCalledExactlyOnceWith();
  for(const text of ['模型凭据','模型注册表','录入','连接测试','允许','拒绝','首次录入会独立检查读取、录入、使用权限'])expect(html).toContain(text);
  expect(html).not.toContain('read/provision/use');expect(html).not.toContain('model_registry');expect(html).not.toContain('test_connection');
});
