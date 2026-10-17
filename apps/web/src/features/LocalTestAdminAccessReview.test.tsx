import { Children,isValidElement,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach,beforeEach,expect,it,vi } from 'vitest';
import { LocalTestAdminAccessReview } from './LocalTestAdminAccessReview';
import { TestAdminGrantOperation,testAdminGroups,testAdminPolicies } from '../data/local-test-admin-grants';
import { accessToken } from '../data/access';
import { DataError } from '../data/contracts';
import { Button,Modal,Table } from '../ui/components';
const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>(()=>void))[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:(effect:()=>()=>void)=>{h.effects.push(effect);}}));
vi.mock('../ui/components',async original=>({...await original<typeof import('../ui/components')>(),Modal:({children}:{children:ReactNode})=><div>{children}</div>}));
const target='a7000000-0000-4000-8000-000000000001';
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
function fixture(){const inspect=vi.fn().mockResolvedValue({subjectId:target,policies:testAdminPolicies()}),apply=vi.fn(),close=vi.fn(),cancel=vi.fn();const operation={subjectId:target,inspect,apply,cancel} as unknown as TestAdminGrantOperation;return {inspect,apply,close,cancel,view:()=>{h.cursor=0;h.effects=[];return LocalTestAdminAccessReview({operation,onClose:close});}};}
let cleanups:(()=>void)[]=[];
function mount(){cleanups=h.effects.map(effect=>effect());}
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
function submit(node:ReactNode){const button=elements(node).find(e=>e.type===Button&&String(e.props.children).includes('提交'))!;return (button.props.onClick as ()=>void)();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];accessToken.accept('synthetic',600);});
afterEach(()=>{cleanups.forEach(f=>f());cleanups=[];vi.restoreAllMocks();accessToken.clear();});
it('shows the verified target and all 111 actions before any write',async()=>{
  const f=fixture(),view=f.view();mount();expect(f.apply).not.toHaveBeenCalled();expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);await flush();
  const ready=f.view(),html=renderToStaticMarkup(ready);expect(html).toContain('local-access-admin');expect(html).toContain(target);expect(html).toContain('111');expect(html).toContain('测试员保持不变');expect(html).toContain('测试环境测试、发布和部署');expect(html).toContain('本次不批准实际费用');expect((elements(ready).find(e=>e.type===Table)?.props.rows as unknown[])).toHaveLength(30);expect(f.apply).not.toHaveBeenCalled();
  expect(elements(ready).find(e=>e.type===Modal)?.props.title).toBe('本地测试环境管理员权限');
  for(const text of ['平台权限 / 允许 / 全部 / 测试环境','业务权限和生产环境不会自动获得授权','智能体测试与部署','当前人员所有者','不读取或保存 API 密钥','渠道/清单发布只保存测试环境元数据','全部 · 测试环境 · 允许','提交已批准的 111 项测试环境权限','模型凭据','测试连接'])expect(html).toContain(text);
  const table=elements(ready).find(e=>e.type===Table)!,groups=table.props.rows as ReturnType<typeof testAdminGroups>,before=structuredClone(groups);
  const columns=table.props.columns as {key:string;render:(row:typeof groups[number])=>ReactNode}[];
  for(const row of groups){expect(columns.find(column=>column.key==='resource')!.render(row)).toMatch(/[\u3400-\u9fff]/);const actions=String(columns.find(column=>column.key==='actions')!.render(row)).split(' · ');expect(actions).toHaveLength(row.actions.length);for(const action of actions)expect(action).toMatch(/[\u3400-\u9fff]/);expect((table.props.rowKey as (item:typeof row)=>string)(row)).toBe(row.resource_type);}
  expect(groups).toEqual(before);expect(groups).toEqual(testAdminGroups());expect(groups.flatMap(row=>row.actions)).toHaveLength(111);
});
it('requires successful identity inspection and contains its synchronous failure',async()=>{
  const f=fixture();f.inspect.mockImplementation(()=>{throw Error('private session');});f.view();mount();await flush();submit(f.view());expect(f.apply).not.toHaveBeenCalled();const html=renderToStaticMarkup(f.view());expect(html).toContain('未能核对批准的人员、当前动作目录或角色目录；本次未写入授权。');expect(html).not.toContain('private session');
});
it('single-flights explicit submit and never automatically repeats an unknown write',async()=>{
  const f=fixture();f.apply.mockRejectedValue(Error('private backend'));f.view();mount();await flush();const ready=f.view();submit(ready);submit(ready);await flush();
  expect(f.apply).toHaveBeenCalledExactlyOnceWith();submit(f.view());expect(f.apply).toHaveBeenCalledOnce();const html=renderToStaticMarkup(f.view());expect(html).toContain('请勿重复提交');expect(html).not.toContain('private backend');
});
it('clears an old result and makes an in-flight completion inert after logout',async()=>{
  const f=fixture(),late=deferred<unknown>();f.apply.mockReturnValue(late.promise);f.view();mount();await flush();submit(f.view());accessToken.clear();late.resolve({roleId:'old-private-result'});await flush();
  const view=f.view(),html=renderToStaticMarkup(view);expect(html).toContain('登录身份已改变');expect(html).not.toContain('old-private-result');expect(elements(view).find(e=>e.type===Button)?.props.disabled).toBe(true);(elements(view).find(e=>e.type===Modal)!.props.onClose as ()=>void)();expect(f.close).toHaveBeenCalledOnce();
});
it('renders only the verified role/member/count receipt without implying execution readiness',async()=>{
  const f=fixture();f.apply.mockResolvedValue({roleId:'verified-role',assignmentId:'verified-assignment',policyVersion:5,policyCount:111});f.view();mount();await flush();submit(f.view());await flush();
  const html=renderToStaticMarkup(f.view());expect(html).toContain('已重读确认');expect(html).toContain('verified-role');expect(html).toContain('111');expect(html).toContain('不代表模型调用已就绪');expect(html).toContain('请返回新模型页面录入密钥。');
});

it('blocks immediate close while submitting and cancels continuation on unmount',async()=>{
  const f=fixture(),late=deferred<unknown>();f.apply.mockReturnValue(late.promise);f.view();mount();await flush();const ready=f.view();submit(ready);
  (elements(ready).find(e=>e.type===Modal)!.props.onClose as ()=>void)();expect(f.close).not.toHaveBeenCalled();expect(elements(f.view()).find(e=>e.type===Modal)!.props.dismissible).toBe(false);
  cleanups.forEach(cleanup=>cleanup());cleanups=[];expect(f.cancel).toHaveBeenCalledOnce();late.resolve({roleId:'stale-result'});await flush();expect(renderToStaticMarkup(f.view())).not.toContain('stale-result');
});

it('keeps same-code conflict diagnostics bounded and prevents writes',async()=>{
  const f=fixture();f.inspect.mockRejectedValue(new DataError('conflict','private conflicting role'));f.view();mount();await flush();submit(f.view());
  const html=renderToStaticMarkup(f.view());expect(html).toContain('已有同名测试环境管理员角色，请核对其策略与成员；本次不覆盖。');expect(html).not.toContain('private conflicting role');expect(f.apply).not.toHaveBeenCalled();expect(elements(f.view()).find(e=>e.type===Button)?.props.disabled).toBe(true);
});
