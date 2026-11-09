import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {Button,Table} from '../ui/components';
import {IntegrationIdentities} from './IntegrationIdentities';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,allowed:true,read:undefined as undefined|{data?:unknown;loading:boolean;error?:string},readers:[] as (()=>Promise<unknown>)[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useMemo:(fn:()=>unknown)=>fn(),useEffect:()=>undefined,useCallback:(fn:unknown)=>fn,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('../ui/access',()=>({useAccessGrant:()=>h.allowed}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.readers.push(read);return {...(h.read??{loading:false,data:undefined}),reload:vi.fn()};}}));

const svcA='b1000000-0000-4000-8000-00000000000a',svcB='b1000000-0000-4000-8000-00000000000b';
const roleId='b2000000-0000-4000-8000-000000000001',assignId='b3000000-0000-4000-8000-000000000001';
const time='2026-11-09T10:00:00Z';
const service=(id:string,name:string,status:'enabled'|'disabled'='enabled')=>({id,name,principal_kind:'service',status,created_at:time,updated_at:time});
const assignment=(serviceId:string)=>({id:assignId,service_identity_id:serviceId,role_id:roleId,status:'active',created_at:time,revoked_at:null});
const binding=(serviceId:string,status:'enabled'|'unbound'='enabled')=>({id:'b4000000-0000-4000-8000-000000000001',service_identity_id:serviceId,identity_provider_id:'b5000000-0000-4000-8000-000000000001',subject:'svc-subject',status,created_at:time,unbound_at:null});
const role={id:roleId,code:'ops',name:'运营角色',description:'',status:'active',role_kind:'business',created_at:time,updated_at:time};

function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function view(){h.cursor=0;const outer=IntegrationIdentities();const inner=(outer.type as (props:Record<string,unknown>)=>ReactNode)(outer.props as Record<string,unknown>);return inner as ReactNode;}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
function directory(node:ReactNode){const read=elements(node).find(row=>typeof row.props.children==='function')!;expect(read).toBeDefined();return elements((read.props.children as (value:unknown)=>ReactNode)(h.read!.data));}
function tableOf(node:ReactNode){const table=directory(node).find(row=>row.type===Table);expect(table).toBeDefined();return table!;}
function rowOf(node:ReactNode,id:string){const rows=tableOf(node).props.rows as {id:string}[];return rows.find(row=>row.id===id)!;}
function select(node:ReactNode,id:string){(tableOf(node).props.onRowSelect as (row:unknown)=>void)(rowOf(node,id));}

function mockTransport(overrides:Record<string,unknown>={}){
 const calls:string[]=[];
 vi.spyOn(platform.http,'request').mockImplementation(async(path:string)=>{
  calls.push(path);
  if(path.startsWith('/service-identities?'))return overrides.list??{items:[service(svcA,'自动提醒服务'),service(svcB,'外部同步','disabled')],next_offset:null};
  if(path===`/service-identities/${svcA}/business-role-assignments`)return overrides.assignmentsA??[assignment(svcA)];
  if(path===`/service-identities/${svcB}/business-role-assignments`)return overrides.assignmentsB??[];
  if(path===`/service-identities/${svcA}/identity-bindings`)return overrides.bindingsA??[binding(svcA)];
  if(path===`/service-identities/${svcB}/identity-bindings`)return overrides.bindingsB??[];
  if(path==='/business-roles')return overrides.roles??[role];
  throw new Error('unexpected request '+path);
 });
 return calls;
}

beforeEach(()=>{
 h.slots=[];h.cursor=0;h.readers=[];h.allowed=true;
 h.read={data:{items:[service(svcA,'自动提醒服务'),service(svcB,'外部同步','disabled')],next_offset:null},loading:false};
 accessToken.accept('synthetic-identities',600);
 (globalThis as Record<string,unknown>).window={sessionStorage:{getItem:()=>null,setItem:()=>undefined}};
});
afterEach(()=>{vi.restoreAllMocks();accessToken.clear();delete (globalThis as Record<string,unknown>).window;});

it('renders the read-only directory with name, status and platform id and no mutation controls',()=>{
 const node=view(),html=renderToStaticMarkup(node);
 expect(html).toContain('集成身份是平台自动任务');
 expect(html).toContain('不能登录页面');
 expect(html).toContain('自动提醒服务');
 expect(html).toContain('外部同步');
 expect(html).toContain(svcA);
 const buttons=elements(node).filter(row=>row.type===Button).map(row=>String(row.props.children));
 expect(buttons).toEqual(['上一页','下一页']);
 for(const forbidden of ['新增服务身份','分配业务角色','撤销','停用服务','启用服务','核对并采用当前状态','刷新服务目录'])expect(html).not.toContain(forbidden);
});

it('shows assigned business roles and the bound credential line for a selected identity',async()=>{
 const calls=mockTransport();
 let node=view();
 select(node,svcA);
 await flush();node=view();
 const html=renderToStaticMarkup(node);
 expect(html).toContain('已分配业务角色');
 expect(html).toContain('运营角色 · 有效');
 expect(html).toContain('已绑定外部程序凭据');
 expect(calls).toContain(`/service-identities/${svcA}/business-role-assignments`);
 expect(calls).toContain(`/service-identities/${svcA}/identity-bindings`);
 expect(calls).toContain('/business-roles');
});

it('shows 未绑定 and empty roles for an identity without bindings or assignments',async()=>{
 mockTransport({assignmentsB:[],bindingsB:[]});
 let node=view();
 select(node,svcB);
 await flush();node=view();
 const html=renderToStaticMarkup(node);
 expect(html).toContain('未绑定');
 expect(html).toContain('暂无已分配业务角色');
});

it('maps a 403 directory read to the bounded 无权查看集成身份 permission error',async()=>{
 mockTransport();view();
 vi.mocked(platform.http.request).mockRejectedValueOnce(new HttpResponseError(403,'permission','服务请求失败（403）'));
 const failure=await h.readers[0]!().then(()=>undefined,(reason:unknown)=>reason);
 expect(failure).toBeInstanceOf(DataError);
 expect((failure as DataError).code).toBe('permission');
 expect((failure as Error).message).toContain('无权查看集成身份');
});

it('renders the 无权查看集成身份 empty state when the read grant is absent',()=>{
 h.allowed=false;const node=view(),html=renderToStaticMarkup(node);
 expect(html).toContain('无权查看集成身份');
 expect(html).not.toContain('自动提醒服务');
});

it('renders the empty table state when the directory has no rows',()=>{
 h.read={data:{items:[],next_offset:null},loading:false};
 const node=view(),html=renderToStaticMarkup(node);
 expect(html).toContain('暂无数据');
 expect(tableOf(node).props.rows).toEqual([]);
});

it('requests the next offset window when 下一页 is activated',async()=>{
 h.read={data:{items:[service(svcA,'自动提醒服务')],next_offset:50},loading:false};
 const calls=mockTransport();
 view();
 const next=elements(view()).find(row=>row.type===Button&&row.props.children==='下一页')!;
 expect(next.props.disabled).toBe(false);
 (next.props.onClick as ()=>void)();
 await flush();view();
 await h.readers[h.readers.length-1]!();
 expect(calls.some(path=>path==='/service-identities?limit=50&offset=50')).toBe(true);
});

it('keeps detail errors bounded and retryable without mutation paths',async()=>{
 mockTransport();
 vi.mocked(platform.http.request).mockImplementation(async(path:string)=>{
  if(path===`/service-identities/${svcA}/business-role-assignments`)throw new HttpResponseError(403,'permission','服务请求失败（403）');
  if(path.startsWith('/service-identities?'))return {items:[service(svcA,'自动提醒服务')],next_offset:null};
  if(path==='/business-roles')return [role];
  if(path===`/service-identities/${svcA}/identity-bindings`)return [];
  throw new Error('unexpected '+path);
 });
 let node=view();
 select(node,svcA);
 await flush();node=view();
 const html=renderToStaticMarkup(node);
 expect(html).toContain('无权查看集成身份');
 for(const forbidden of ['新增服务身份','分配业务角色','撤销','核对并采用当前状态'])expect(html).not.toContain(forbidden);
});
