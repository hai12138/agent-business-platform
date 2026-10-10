import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {securityMetadata,type HumanProfileSnapshot,type OrganizationMetadata} from '../data/security-metadata';
import {Button,Checkbox,Input,Modal} from '../ui/components';
import {HumanProfilePanel,RealHumanProfileEditor,RealOrganizationMetadataEditor} from './RealSecurityMetadataEditors';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,effects:[] as (()=>unknown)[],allowed:true,read:undefined as undefined|{data?:unknown;loading:boolean;error?:string},readers:[] as (()=>Promise<unknown>)[]}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=typeof value==='function'?value(h.slots[i]):value;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useEffect:(effect:()=>unknown,deps:unknown[])=>{const i=h.cursor++,previous=h.slots[i] as unknown[]|undefined;if(!previous||deps.some((value,j)=>value!==previous[j])){h.slots[i]=deps;h.effects.push(effect);}},useCallback:(fn:unknown)=>fn,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('../ui/access',()=>({useAccessGrant:()=>h.allowed}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.readers.push(read);return {...(h.read??{loading:false,data:null}),reload:vi.fn()};}}));
const id='a9000000-0000-4000-8000-000000000001',orgId='a9000000-0000-4000-8000-000000000010',time='2026-10-10T10:00:00Z';
const profile={name:'原姓名',username:'LocalAlias',phone:'+12345678901',email:'synthetic@example.invalid'},snapshot:HumanProfileSnapshot={platform_user_id:id,revision:3,profile,updated_at:time};
const org:OrganizationMetadata={id:orgId,name:'原组织',code:'ORG',status:'enabled',created_at:time,updated_at:time,revision:4};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function button(node:ReactNode,label:string){const item=elements(node).find(row=>row.type===Button&&row.props.children===label);expect(item).toBeDefined();return item!;}
function click(node:ReactNode,label:string){return (button(node,label).props.onClick as ()=>void)();}
function input(node:ReactNode,index:number,value:string){(elements(node).filter(row=>row.type===Input)[index].props.onChange as (event:unknown)=>void)({target:{value}});}
function check(node:ReactNode,label:string){const box=elements(node).find(row=>row.type===Checkbox&&row.props.label===label);expect(box).toBeDefined();(box!.props.onChange as (event:unknown)=>void)({target:{checked:true}});}
function deferred<T>(){let resolve!:(value:T)=>void,reject!:(reason:unknown)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
async function flush(){for(let i=0;i<8;i++)await Promise.resolve();}
function editor(){const onSaved=vi.fn(),onClose=vi.fn();const view=()=>{h.cursor=0;const node=RealHumanProfileEditor({userId:id,onSaved,onClose});for(const effect of h.effects.splice(0))effect();return node;};return {view,onSaved,onClose};}
const confirm='我已核对资料与当前版本，确认保存';
beforeEach(()=>{h.slots=[];h.cursor=0;h.effects=[];h.readers=[];h.read=undefined;h.allowed=true;accessToken.accept('synthetic-metadata-ui',600);vi.spyOn(securityMetadata,'profile').mockResolvedValue(snapshot);});
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('loads a real version once; absent profile uses revision zero and one explicit complete PUT',async()=>{
 vi.mocked(securityMetadata.profile).mockResolvedValue({platform_user_id:id,revision:0,profile:null,updated_at:null});const pending=deferred<HumanProfileSnapshot>(),save=vi.spyOn(securityMetadata,'saveProfile').mockReturnValue(pending.promise),{view,onSaved}=editor();
 view();await flush();let node=view();expect(renderToStaticMarkup(node)).toContain('尚无资料');input(node,0,'  新姓名  ');input(view(),1,'Alias');input(view(),2,'+123456789');check(view(),confirm);node=view();click(node,'保存资料');click(node,'保存资料');expect(save).toHaveBeenCalledExactlyOnceWith(id,0,{name:'新姓名',username:'Alias',phone:'+123456789',email:null});expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(false);
 const receipt={...snapshot,revision:1};pending.resolve(receipt);await flush();expect(onSaved).toHaveBeenCalledExactlyOnceWith(receipt);
});
it('invalid fields retain the draft without sending or entering an uncertain-write state',async()=>{
 const save=vi.spyOn(securityMetadata,'saveProfile'),{view}=editor();view();await flush();input(view(),2,'not a phone');check(view(),confirm);click(view(),'保存资料');await flush();expect(save).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('尚未提交');expect(renderToStaticMarkup(view())).not.toContain('结果待核实');expect(elements(view()).filter(row=>row.type===Input)[2].props.value).toBe('not a phone');
});
it('409 keeps base and draft, fetches latest only explicitly and requires a new review before resubmission',async()=>{
 const save=vi.spyOn(securityMetadata,'saveProfile').mockRejectedValueOnce(new HttpResponseError(409,'conflict','private server data')),next={...snapshot,revision:5,profile:{...profile,name:'他人已保存'}};const {view,onSaved}=editor();view();await flush();input(view(),0,'保留草稿');check(view(),confirm);click(view(),'保存资料');await flush();expect(securityMetadata.profile).toHaveBeenCalledTimes(1);expect(onSaved).not.toHaveBeenCalled();expect(elements(view()).filter(row=>row.type===Input)[0].props.value).toBe('保留草稿');expect(button(view(),'保存资料').props.disabled).toBe(true);
 vi.mocked(securityMetadata.profile).mockResolvedValue(next);const feedback=elements(view()).find(row=>row.props.editor&&typeof row.type==='function')!;let fragment=(feedback.type as (props:typeof feedback.props)=>ReactNode)(feedback.props);click(fragment,'读取最新版本');await flush();expect(save).toHaveBeenCalledTimes(1);expect(elements(view()).filter(row=>row.type===Input)[0].props.value).toBe('保留草稿');
 const f2=elements(view()).find(row=>row.props.editor)!;fragment=(f2.type as (props:typeof f2.props)=>ReactNode)(f2.props);expect(renderToStaticMarkup(fragment)).toContain('他人已保存');check(fragment,'我已核对草稿与最新版本，保留草稿开始新一轮审核');const f3=elements(view()).find(row=>row.props.editor)!;fragment=(f3.type as (props:typeof f3.props)=>ReactNode)(f3.props);click(fragment,'使用最新版本作为基线，保留草稿');expect(button(view(),'保存资料').props.disabled).toBe(true);expect(save).toHaveBeenCalledTimes(1);check(view(),confirm);save.mockResolvedValue({...next,revision:6,profile:{...profile,name:'保留草稿'}});click(view(),'保存资料');await flush();expect(save).toHaveBeenLastCalledWith(id,5,{...profile,name:'保留草稿'});expect(onSaved).toHaveBeenCalledOnce();
});
it.each(['network','malformed'])('unknown %s outcome allows current-fact GET only, never retry or a false success',async kind=>{
 const save=vi.spyOn(securityMetadata,'saveProfile').mockRejectedValue(new DataError(kind==='network'?'network':'validation','private response')),{view,onSaved}=editor();view();await flush();check(view(),confirm);const original=view();click(original,'保存资料');await flush();click(original,'保存资料');expect(save).toHaveBeenCalledTimes(1);expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('结果待核实');
 const feedback=elements(view()).find(row=>row.props.editor)!;click((feedback.type as (props:typeof feedback.props)=>ReactNode)(feedback.props),'读取当前事实核实');await flush();expect(securityMetadata.profile).toHaveBeenCalledTimes(2);const html=renderToStaticMarkup(view());expect(html).toContain('不能据此确认刚才的请求已成功');expect(html).not.toContain('使用最新版本作为基线');expect(html).not.toContain('private response');expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(true);
});
it('permission rejection preserves draft but does not display private server errors',async()=>{
 vi.spyOn(securityMetadata,'saveProfile').mockRejectedValue(new HttpResponseError(403,'permission','secret phone +123456789'));const {view,onSaved}=editor();view();await flush();input(view(),0,'草稿');check(view(),confirm);click(view(),'保存资料');await flush();expect(renderToStaticMarkup(view())).toContain('403');expect(renderToStaticMarkup(view())).not.toContain('secret phone');expect(elements(view()).filter(row=>row.type===Input)[0].props.value).toBe('草稿');expect(onSaved).not.toHaveBeenCalled();
});
it.each(['expired-receipt','expired-network'])('natural expiry during %s always clears the write spinner and permits dismissal',async kind=>{
 vi.useFakeTimers();accessToken.accept('short',1);const pending=deferred<HumanProfileSnapshot>();vi.spyOn(securityMetadata,'saveProfile').mockReturnValue(pending.promise);const {view,onSaved}=editor();view();await flush();check(view(),confirm);click(view(),'保存资料');vi.advanceTimersByTime(1500);pending.reject(new DataError(kind==='expired-receipt'?'permission':'network','expired'));await flush();expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(true);expect(renderToStaticMarkup(view())).toContain('结果待核实');expect(onSaved).not.toHaveBeenCalled();
});
it('session replacement cannot publish the prior request receipt',async()=>{
 const pending=deferred<HumanProfileSnapshot>();vi.spyOn(securityMetadata,'saveProfile').mockReturnValue(pending.promise);const {view,onSaved}=editor();view();await flush();check(view(),confirm);click(view(),'保存资料');accessToken.accept('replacement',600);pending.resolve({...snapshot,revision:4});await flush();expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('登录身份已变化');
});
it('same-target parent refresh does not replace the draft or its expected revision',async()=>{
 const {view}=editor();view();await flush();input(view(),0,'草稿');vi.mocked(securityMetadata.profile).mockResolvedValue({...snapshot,revision:9});view();await flush();expect(securityMetadata.profile).toHaveBeenCalledTimes(1);expect(elements(view()).filter(row=>row.type===Input)[0].props.value).toBe('草稿');expect(renderToStaticMarkup(view())).toContain('资料版本：3');
});
it('revision exhaustion is a known local rejection with no request or uncertain outcome',async()=>{
 vi.mocked(securityMetadata.profile).mockResolvedValue({...snapshot,revision:1_000_000_000});const save=vi.spyOn(securityMetadata,'saveProfile'),{view}=editor();view();await flush();check(view(),confirm);click(view(),'保存资料');await flush();expect(save).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('支持上限');expect(renderToStaticMarkup(view())).not.toContain('结果待核实');
});
it('metadata editor gets its own version and sends only name/code/sort to the unit command',async()=>{
 const unit={...org,id,organization_id:orgId,parent_id:null,sort_order:7},read=vi.spyOn(securityMetadata,'unit').mockResolvedValue(unit),save=vi.spyOn(securityMetadata,'saveUnit').mockResolvedValue({...unit,revision:5,name:'新部门',sort_order:-2}),onSaved=vi.fn();const view=()=>{h.cursor=0;const node=RealOrganizationMetadataEditor({target:{kind:'unit',id,organizationId:orgId},onClose:vi.fn(),onSaved});for(const effect of h.effects.splice(0))effect();return node;};view();await flush();expect(read).toHaveBeenCalledExactlyOnceWith(id,orgId);input(view(),0,'新部门');input(view(),2,'-2');check(view(),'我已核对组织资料与当前版本，确认保存');click(view(),'保存组织资料');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(id,orgId,4,{name:'新部门',code:'ORG',sort_order:-2});expect(onSaved).toHaveBeenCalledOnce();
});
it('organization metadata sends exactly name/code, with no unit-only draft or lifecycle fields',async()=>{
 const read=vi.spyOn(securityMetadata,'organization').mockResolvedValue(org),save=vi.spyOn(securityMetadata,'saveOrganization').mockResolvedValue({...org,revision:5,name:'新组织'}),onSaved=vi.fn();const view=()=>{h.cursor=0;const node=RealOrganizationMetadataEditor({target:{kind:'organization',id:orgId},onClose:vi.fn(),onSaved});for(const effect of h.effects.splice(0))effect();return node;};view();await flush();expect(read).toHaveBeenCalledExactlyOnceWith(orgId);input(view(),0,' 新组织 ');check(view(),'我已核对组织资料与当前版本，确认保存');click(view(),'保存组织资料');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(orgId,4,{name:'新组织',code:'ORG'});expect(onSaved).toHaveBeenCalledOnce();
});
it('personal profile reads require both an explicit readable parent and independent profile permission',async()=>{
 const read=vi.mocked(securityMetadata.profile);read.mockClear();h.allowed=false;h.cursor=0;const denied=HumanProfilePanel({userId:id,parentReadable:true,enabled:true});await h.readers.at(-1)!();expect(read).not.toHaveBeenCalled();expect(renderToStaticMarkup(denied)).toContain('独立读取许可');h.allowed=true;h.cursor=0;HumanProfilePanel({userId:id,parentReadable:false,enabled:true});await h.readers.at(-1)!();expect(read).not.toHaveBeenCalled();h.cursor=0;HumanProfilePanel({userId:id,parentReadable:true,enabled:true});await h.readers.at(-1)!();expect(read).toHaveBeenCalledExactlyOnceWith(id);
});
it('profile detail masks contact facts and prevents disabled Human edits',()=>{
 h.read={loading:false,data:snapshot};h.cursor=0;const node=HumanProfilePanel({userId:id,parentReadable:true,enabled:false}),html=renderToStaticMarkup(node);expect(html).toContain(profile.name);expect(html).not.toContain(profile.phone);expect(html).not.toContain(profile.email);expect(html).toContain('已停用');expect(button(node,'编辑资料').props.disabled).toBe(true);
});
