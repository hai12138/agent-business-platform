import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { LocalProductTestAccessReview } from './LocalProductTestAccessReview';
import { ProductTestGrantOperation,productTestPolicies } from '../data/local-product-grants';
import { accessToken } from '../data/access';
import { Button,Modal,Table } from '../ui/components';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:(effect:()=>()=>void)=>{h.effects.push(effect);}}));
vi.mock('../ui/components',async original=>({...await original<typeof import('../ui/components')>(),Modal:({children}:{children:ReactNode})=><div>{children}</div>}));
const target='a7000000-0000-4000-8000-000000000001';
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function fixture(){const inspect=vi.fn().mockResolvedValue({subjectId:target,policies:productTestPolicies()}),apply=vi.fn(),close=vi.fn();const operation={inspect,apply} as unknown as ProductTestGrantOperation;return {inspect,apply,close,view:()=>{h.cursor=0;h.effects=[];return LocalProductTestAccessReview({expectedActorId:target,operation,onClose:close});}};}
let cleanups:(()=>void)[]=[];
function mount(){cleanups=h.effects.map(effect=>effect());}
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
function submit(node:ReactNode){const button=elements(node).find(e=>e.type===Button&&String(e.props.children).includes('提交'))!;return (button.props.onClick as ()=>void)();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];accessToken.accept('synthetic',600);});
afterEach(()=>{cleanups.forEach(f=>f());cleanups=[];vi.restoreAllMocks();accessToken.clear();});
it('shows the verified target and all 25 exact policies before any write',async()=>{
  const f=fixture(),view=f.view();mount();expect(f.apply).not.toHaveBeenCalled();expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);await flush();
  const ready=f.view(),html=renderToStaticMarkup(ready);expect(html).toContain('local-access-admin');expect(html).toContain(target);expect(html).toContain('本人所有');expect(html).toContain('不分配给测试员');expect((elements(ready).find(e=>e.type===Table)?.props.rows as unknown[])).toHaveLength(25);expect(f.apply).not.toHaveBeenCalled();
  expect(elements(ready).find(e=>e.type===Modal)?.props.title).toBe('本地测试环境产品权限提交');
  for(const text of ['平台权限允许 · 测试环境','不含发布、生产环境、API 密钥使用或模型调用','测试环境内全部','提交已批准的 25 项测试环境权限'])expect(html).toContain(text);
  const table=elements(ready).find(e=>e.type===Table)!,policies=table.props.rows as ReturnType<typeof productTestPolicies>,before=structuredClone(policies);
  const columns=table.props.columns as {key:string;render:(row:typeof policies[number])=>ReactNode}[];
  for(const row of policies){for(const key of ['resource','action']){const label=columns.find(column=>column.key===key)!.render(row);expect(label).toMatch(/[\u3400-\u9fff]/);expect(label).not.toBe(key==='resource'?row.resource_type:row.action);}expect((table.props.rowKey as (item:typeof row)=>string)(row)).toBe(row.resource_type+'/'+row.action);}
  expect(policies).toEqual(before);expect(policies).toEqual(productTestPolicies());expect(policies.filter(row=>row.scope==='self_owned')).toHaveLength(6);
  for(const row of policies)expect(row).toMatchObject({effect:'allow',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null});
});
it('requires successful identity inspection and contains its synchronous failure',async()=>{
  const f=fixture();f.inspect.mockImplementation(()=>{throw Error('private session');});f.view();mount();await flush();submit(f.view());expect(f.apply).not.toHaveBeenCalled();const html=renderToStaticMarkup(f.view());expect(html).toContain('无法核对');expect(html).not.toContain('private session');
});
it('single-flights explicit submit and never automatically repeats an unknown write',async()=>{
  const f=fixture();f.apply.mockRejectedValue(Error('private backend'));f.view();mount();await flush();const ready=f.view();submit(ready);submit(ready);await flush();
  expect(f.apply).toHaveBeenCalledExactlyOnceWith(target);submit(f.view());expect(f.apply).toHaveBeenCalledOnce();const html=renderToStaticMarkup(f.view());expect(html).toContain('请勿重复提交');expect(html).not.toContain('private backend');
});
it('clears an old result and makes an in-flight completion inert after logout',async()=>{
  const f=fixture(),late=deferred<unknown>();f.apply.mockReturnValue(late.promise);f.view();mount();await flush();submit(f.view());accessToken.clear();late.resolve({roleId:'old-private-result'});await flush();
  const view=f.view(),html=renderToStaticMarkup(view);expect(html).toContain('登录身份已改变');expect(html).not.toContain('old-private-result');expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);(elements(view).find(e=>e.type===Modal)!.props.onClose as ()=>void)();expect(f.close).toHaveBeenCalledOnce();
});
it('renders the reread matrix and actual DENY decisions without declaring general feature acceptance',async()=>{
  // Synthetic display-only advisory values (虚构) do not extend the service catalog.
  const f=fixture(),policies=productTestPolicies(),advisories=[{resource_type:'plugin_manifest',action:'read',decision:'deny'},{resource_type:'CUSTOM_RESOURCE/TEST',action:'CUSTOM_ACTION',decision:'allow'}],before=structuredClone({policies,advisories});f.apply.mockResolvedValue({roleId:'verified-role',assignmentId:'verified-assignment',policyVersion:5,policies,advisories});f.view();mount();await flush();submit(f.view());await flush();
  const html=renderToStaticMarkup(f.view());expect(html).toContain('已重读确认');expect(html).toContain('verified-role');expect(html).toContain('拒绝');expect(html).toContain('不是功能验收');expect(html).toContain('插件清单');expect(html).toContain('读取');expect(html).toContain('CUSTOM_RESOURCE/TEST');expect(html).toContain('CUSTOM_ACTION');expect(html).toContain('允许');
  const tables=elements(f.view()).filter(e=>e.type===Table);expect(tables[0].props.rows).toBe(policies);expect(tables[1].props.rows).toBe(advisories);expect({policies,advisories}).toEqual(before);
});
