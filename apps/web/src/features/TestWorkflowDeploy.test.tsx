import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import type {WorkflowDeploymentState} from '../data/workflow-deployment';
import {Button} from '../ui/components';
import {TestWorkflowDeploy,WorkflowDeploySession} from './TestWorkflowDeploy';

const h=vi.hoisted(()=>({allowed:true,identity:1,state:{} as WorkflowDeploymentState,grant:vi.fn(),submit:vi.fn(),refresh:vi.fn(),open:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useMemo:(factory:()=>unknown)=>factory(),useEffect:()=>undefined,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('../ui/access',()=>({useAccessGrant:(request:unknown)=>{h.grant(request);return h.allowed;}}));
vi.mock('../data/access',()=>({access:{},accessToken:{subscribe:()=>()=>undefined,sessionSnapshot:()=>h.identity}}));
vi.mock('../data/workflow-deployment',()=>({WorkflowDeploymentStore:class {},WorkflowDeploymentController:class {snapshot=()=>h.state;subscribe=()=>()=>undefined;activate=h.open;dispose=()=>undefined;submit=h.submit;refresh=h.refresh;open=h.open;}}));
vi.mock('../data/service',()=>({platform:{http:{}}}));
const id=(n:number)=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
const target={businessId:id(1),versionId:id(2),revision:3,integrityHash:'a'.repeat(64)};
const intent={actorId:id(3),businessId:id(1),versionId:id(2),key:id(4),commandId:id(5),deploymentId:id(6)};
const view=()=>WorkflowDeploySession(target);
const html=()=>renderToStaticMarkup(view());
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function button(label:string){const found=elements(view()).find(element=>element.type===Button&&element.props.children===label);if(!found)throw Error('Missing button '+label);return found as ReactElement<Parameters<typeof Button>[0]>;}
beforeEach(()=>{h.allowed=true;h.identity=1;h.grant.mockClear();h.submit.mockClear();h.refresh.mockClear();h.open.mockClear();h.state={busy:false,loaded:true,phase:'idle',checkError:'',message:'',check:{business_id:id(1),revision:3,executable:true,problem:null}};});

it('uses the exact Business selector and exposes no deployment action to denied users',()=>{
 expect(html()).toContain('部署到测试环境');expect(h.grant).toHaveBeenCalledWith({resource_type:'workflow_deployment',action:'deploy',resource_id:id(1)});
 h.allowed=false;expect(html()).toBe('');
});

it('separates matching Draft readiness from a different revision and missing checks',()=>{
 expect(html()).toContain('当前修订可部署');h.state.check={business_id:id(1),revision:3,executable:false,problem:'missing task assignment'};expect(html()).toContain('当前修订不可部署：missing task assignment');
 h.state.check={business_id:id(1),revision:4,executable:true,problem:null};expect(html()).toContain('当前草稿与该冻结版本修订不同');expect(html()).not.toContain('当前修订可部署');
 h.state.check=undefined;h.state.checkError='检查未取得；以冻结版本部署时编译结果为准';expect(html()).toContain(h.state.checkError);
});

it.each(['submitting','pending','dispatching','unknown','succeeded','failed','blocked'] as const)('locks every %s intent while keeping recovery read-only',phase=>{
 h.state={...h.state,phase,intent,message:'部署结果待核对'};expect(button('部署到测试环境').props.disabled).toBe(true);
 button('读取部署结果').props.onClick?.({} as never);expect(h.refresh).toHaveBeenCalledTimes(1);expect(h.submit).not.toHaveBeenCalled();
 expect(html()).toContain('命令 ID');expect(html()).toContain(intent.commandId);expect(html()).toContain(intent.deploymentId);
});

it('offers one explicit deploy only while idle and blocks even a retained intent with an idle label',()=>{
 expect(button('部署到测试环境').props.disabled).toBe(false);button('部署到测试环境').props.onClick?.({} as never);expect(h.submit).toHaveBeenCalledTimes(1);
 h.state.intent=intent;expect(button('部署到测试环境').props.disabled).toBe(true);h.state.busy=true;expect(button('读取部署结果').props.disabled).toBe(true);
});

it('keys the deployment view by identity and exact Business version',()=>{
 const first=TestWorkflowDeploy(target);h.identity=2;expect(TestWorkflowDeploy(target).key).not.toBe(first.key);expect(TestWorkflowDeploy({...target,versionId:id(88)}).key).not.toBe(first.key);
});
