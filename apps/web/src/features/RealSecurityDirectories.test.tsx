import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {securityDirectory,type Organization} from '../data/security-directory';
import {Button,Checkbox,Input,Modal,Select} from '../ui/components';
import {DirectoryPaging,HumanBindingDirectory,HumanCommandDialog,HumanDetail,OrganizationCommandDialog,OrganizationDirectory,ProviderDirectory,RealSecurityDirectories} from './RealSecurityDirectories';
import {HumanProfilePanel,RealOrganizationMetadataEditor} from './RealSecurityMetadataEditors';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,read:undefined as undefined|{data?:unknown;loading:boolean;error?:string},callbacks:[] as (()=>Promise<unknown>)[],reload:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useEffect:()=>undefined,useSyncExternalStore:(_subscribe:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('./RuntimeInteraction',()=>({useRuntimeRead:(read:()=>Promise<unknown>)=>{h.callbacks.push(read);return {...(h.read??{data:[],loading:false}),reload:h.reload};}}));
vi.mock('../ui/router',()=>({Link:({href,children}:{href:string;children:ReactNode})=><a href={href}>{children}</a>}));
const id='a9000000-0000-4000-8000-000000000001',other='a9000000-0000-4000-8000-000000000002',third='a9000000-0000-4000-8000-000000000003',time='2026-10-10T10:00:00Z';
const org:Organization={id,name:'Synthetic Org',code:'SYNTH',status:'enabled',created_at:time,updated_at:time};
const unit={...org,id:other,organization_id:id,parent_id:null,sort_order:0};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function click(node:ReactNode,label:string){const button=elements(node).find(row=>row.type===Button&&row.props.children===label)!;expect(button).toBeDefined();return (button.props.onClick as ()=>void)();}
function confirm(node:ReactNode){const box=elements(node).find(row=>row.type===Checkbox)!;(box.props.onChange as (event:unknown)=>void)({target:{checked:true}});}
function input(node:ReactNode,index:number,value:string){const field=elements(node).filter(row=>row.type===Input)[index];(field.props.onChange as (event:unknown)=>void)({target:{value}});}
function deferred<T>(){let resolve!:(value:T)=>void;let reject!:(value:unknown)=>void;const promise=new Promise<T>((done,fail)=>{resolve=done;reject=fail;});return {promise,resolve,reject};}
async function flush(){for(let i=0;i<6;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;h.read=undefined;h.callbacks=[];h.reload.mockClear();accessToken.accept('synthetic-ui',600);});
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('shows authorized pages only, and disables next at the authorized-result horizon without source counts',()=>{
 const items=Array.from({length:50},(_,index)=>index);
 let html=renderToStaticMarkup(<DirectoryPaging page={{items,next_offset:50}} offset={0} onNext={()=>undefined}/>);expect(html).toContain('已授权结果尚未读完');expect(html).toContain('授权结果起点');expect(html).toMatch(/aria-busy="false">下一窗口/);expect(html).not.toMatch(/源窗口|源目录|共 0/);
 html=renderToStaticMarkup(<DirectoryPaging page={{items,next_offset:10050}} offset={10000} onPrevious={()=>undefined} onNext={()=>undefined}/>);expect(html).toContain('读取窗口上限');expect(html).toMatch(/disabled="" aria-busy="false">下一窗口/);expect(html).not.toContain('已到已授权结果末页');
 html=renderToStaticMarkup(<DirectoryPaging page={{items:[],next_offset:null}} offset={0}/>);expect(html).toContain('已到已授权结果末页');expect(html).toContain('不代表源全量记录');
});
it.each([{loading:true},{loading:false,error:'服务请求失败（403）'},{loading:false,data:{items:[],next_offset:null}}])('separates loading, denied and empty authorized directory states %j',state=>{
 h.read=state;const html=renderToStaticMarkup(<ProviderDirectory/>);
 if(state.loading)expect(html).toContain('正在加载');else if('error' in state)expect(html).toContain('403');else expect(html).toContain('已到已授权结果末页');
 expect(html).not.toMatch(/确认绑定|新增身份源|private|测试管理员/);
});
it('shows authorized provider fields without inventing user or binding counts',()=>{
 h.read={loading:false,data:{items:[{id,name:'Synthetic source',issuer:'https://source.invalid',status:'disabled',created_at:time,updated_at:time}],next_offset:null}};
 const html=renderToStaticMarkup(<ProviderDirectory/>);expect(html).toContain('Synthetic source');expect(html).toContain('https://source.invalid');expect(html).toContain('disabled');expect(html).not.toMatch(/已绑定.*人|注册成功/);
});
it('starts Human mapping with an explicit readable-user selection and resets the child identity on replacement',()=>{
 h.read={loading:false,data:[{id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time},{id:other,status:'disabled',principal_kind:'human',created_at:time,updated_at:time}]};
 const view=()=>{h.cursor=0;return HumanBindingDirectory();};let node=view();expect(elements(node).some(row=>row.props.userId)).toBe(false);
 // The selector is supplied through the read-state render child; render it to inspect its controlled selection.
 const state=elements(node).find(row=>typeof row.props.children==='function')!;const selection=(state.props.children as (value:unknown)=>ReactNode)(h.read.data);
 (elements(selection).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:id}});node=view();expect(elements(node).find(row=>row.props.userId)?.key).toBe('.$'+id);
 (elements(selection).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:other}});node=view();expect(elements(node).find(row=>row.props.userId)?.key).toBe('.$'+other);
});
it('keys the full directory session by current Human-session generation',()=>{
 let node=RealSecurityDirectories({view:'bindings'});const original=node.key;accessToken.accept('replacement',600);node=RealSecurityDirectories({view:'bindings'});expect(node.key).not.toBe(original);
});
function createDialog(){const onSaved=vi.fn(),onClose=vi.fn();const view=()=>{h.cursor=0;return OrganizationCommandDialog({command:{kind:'create_organization'},onClose,onSaved});};return {onSaved,onClose,view};}
it('requires explicit confirmation, sends no lifecycle/binding writes on mount and single-flights a creation',async()=>{
 const pending=deferred<Organization>(),save=vi.spyOn(securityDirectory,'createOrganization').mockReturnValue(pending.promise),{view,onSaved}=createDialog();
 click(view(),'确认提交');expect(save).not.toHaveBeenCalled();input(view(),0,'Synthetic Org');input(view(),1,'SYNTH');confirm(view());const node=view();click(node,'确认提交');click(node,'确认提交');expect(save).toHaveBeenCalledExactlyOnceWith('Synthetic Org','SYNTH');expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(false);
 pending.resolve(org);await flush();expect(onSaved).toHaveBeenCalledExactlyOnceWith(org);
});
it('preserves draft on a current permission rejection and never reports success',async()=>{
 vi.spyOn(securityDirectory,'createOrganization').mockRejectedValue(new HttpResponseError(403,'permission','服务请求失败（403）'));const {view,onSaved}=createDialog();input(view(),0,'retained');input(view(),1,'CODE');confirm(view());click(view(),'确认提交');await flush();expect(elements(view()).filter(row=>row.type===Input)[0].props.value).toBe('retained');expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('403');expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(true);
});
it('unknown outcomes keep a synchronous no-retry lock and offer a directory readback',async()=>{
 const save=vi.spyOn(securityDirectory,'createOrganization').mockRejectedValue(new DataError('network','network'));const {view,onSaved,onClose}=createDialog();input(view(),0,'Synthetic Org');input(view(),1,'SYNTH');confirm(view());const old=view();click(old,'确认提交');await flush();expect(renderToStaticMarkup(view())).toContain('结果待核实');click(old,'确认提交');expect(save).toHaveBeenCalledTimes(1);expect(onSaved).not.toHaveBeenCalled();click(view(),'返回目录核实');expect(onClose).toHaveBeenCalledOnce();
});
it('late accepted mutations cannot publish a receipt or success into a replacement session',async()=>{
 const pending=deferred<Organization>();vi.spyOn(securityDirectory,'createOrganization').mockReturnValue(pending.promise);const {view,onSaved}=createDialog();input(view(),0,'Synthetic Org');input(view(),1,'SYNTH');confirm(view());click(view(),'确认提交');accessToken.accept('replacement',600);pending.resolve(org);await flush();expect(onSaved).not.toHaveBeenCalled();
});
it.each(['expired-receipt','expired-network'])('natural token expiry during %s leaves a closeable uncertain result',async mode=>{
 vi.useFakeTimers();accessToken.accept('short-lived',1);const pending=deferred<Organization>();vi.spyOn(securityDirectory,'createOrganization').mockReturnValue(pending.promise);const {view,onSaved}=createDialog();input(view(),0,'Synthetic Org');input(view(),1,'SYNTH');confirm(view());click(view(),'确认提交');vi.advanceTimersByTime(1500);
 pending.reject(new DataError(mode==='expired-receipt'?'permission':'network','not accepted'));await flush();expect(onSaved).not.toHaveBeenCalled();expect(elements(view()).find(row=>row.type===Modal)!.props.dismissible).toBe(true);expect(renderToStaticMarkup(view())).toContain('结果待核实');
});
it('target candidates include another authorized root and explicitly loaded branch, with no hidden whole-tree read',async()=>{
 const sibling={...unit,id:third,name:'Other root'},descendant={...unit,id:'a9000000-0000-4000-8000-000000000004',parent_id:third,name:'Other child'};
 const read=vi.spyOn(securityDirectory,'descendants').mockResolvedValue([descendant]);const save=vi.spyOn(securityDirectory,'moveUnit').mockResolvedValue({...unit,parent_id:descendant.id}),onSaved=vi.fn();
 const command={kind:'move_unit' as const,unit,candidates:[unit,sibling],roots:[unit,sibling]};const view=()=>{h.cursor=0;return OrganizationCommandDialog({command,onClose:vi.fn(),onSaved});};let node=view();expect(read).not.toHaveBeenCalled();expect(renderToStaticMarkup(node)).toContain('Other root');
 (elements(node).filter(row=>row.type===Select)[0].props.onChange as (event:unknown)=>void)({target:{value:third}});view();await h.callbacks.at(-1)!();expect(read).toHaveBeenCalledExactlyOnceWith(id,third);
 h.read={loading:false,data:[descendant]};node=view();expect(renderToStaticMarkup(node)).toContain('Other child');(elements(node).filter(row=>row.type===Select)[1].props.onChange as (event:unknown)=>void)({target:{value:descendant.id}});confirm(view());click(view(),'确认提交');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(unit,descendant.id);expect(onSaved).toHaveBeenCalledOnce();
});
it('Human create has no guessed profile fields and requires confirmation with single-flight',async()=>{
 const saved={id,status:'enabled' as const,principal_kind:'human' as const,created_at:time,updated_at:time},pending=deferred<typeof saved>(),save=vi.spyOn(securityDirectory,'createUser').mockReturnValue(pending.promise),onSaved=vi.fn();
 const view=()=>{h.cursor=0;return HumanCommandDialog({onClose:vi.fn(),onSaved});};expect(elements(view()).filter(row=>row.type===Input)).toEqual([]);click(view(),'确认提交');expect(save).not.toHaveBeenCalled();confirm(view());const node=view();click(node,'确认提交');click(node,'确认提交');expect(save).toHaveBeenCalledTimes(1);pending.resolve(saved);await flush();expect(onSaved).toHaveBeenCalledExactlyOnceWith(saved);
});
it('Human disable explains impact and retains selected status on server last-admin rejection',async()=>{
 const user={id,status:'enabled' as const,principal_kind:'human' as const,created_at:time,updated_at:time},save=vi.spyOn(securityDirectory,'setUserStatus').mockRejectedValue(new HttpResponseError(409,'conflict','last_admin')),onSaved=vi.fn();
 const view=()=>{h.cursor=0;return HumanCommandDialog({user,onClose:vi.fn(),onSaved});};let node=view();expect(renderToStaticMarkup(node)).toContain('历史任务和业务事实保留');(elements(node).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});confirm(view());click(view(),'确认提交');await flush();node=view();expect(save).toHaveBeenCalledExactlyOnceWith(id,'disabled');expect(onSaved).not.toHaveBeenCalled();expect(elements(node).find(row=>row.type===Select)!.props.value).toBe('disabled');expect(renderToStaticMarkup(node)).toContain('最后管理员保护');expect(elements(node).find(row=>row.type===Modal)!.props.dismissible).toBe(true);
});
it('Human unknown creation cannot be repeated and session replacement cannot publish a receipt',async()=>{
 const pending=deferred<never>(),save=vi.spyOn(securityDirectory,'createUser').mockReturnValue(pending.promise),onSaved=vi.fn();const view=()=>{h.cursor=0;return HumanCommandDialog({onClose:vi.fn(),onSaved});};confirm(view());const old=view();click(old,'确认提交');pending.reject(new DataError('network','network'));await flush();click(old,'确认提交');expect(save).toHaveBeenCalledTimes(1);expect(renderToStaticMarkup(view())).toContain('勿重复创建');expect(onSaved).not.toHaveBeenCalled();
});
it('keeps the independent profile panel mounted when basic identity reads invalidate',()=>{
 h.read={loading:false,data:{id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time}};const view=()=>{h.cursor=0;return HumanDetail({id});};let node=view();const panel=elements(node).find(row=>row.type===HumanProfilePanel);expect(panel?.props).toMatchObject({userId:id,parentReadable:true,enabled:true});
 h.read={loading:true};node=view();const pending=elements(node).find(row=>row.type===HumanProfilePanel);expect(pending).toBeDefined();expect(pending?.key).toBe(panel?.key);expect(pending?.props).toMatchObject({userId:id,parentReadable:false,enabled:false});
});
it('stores the metadata modal outside the directory projection so invalidation preserves its verified receipt',()=>{
 h.read={loading:false,data:{items:[org],next_offset:null}};const view=()=>{h.cursor=0;return OrganizationDirectory();};let node=view();
 const read=elements(node).find(row=>typeof row.props.children==='function')!;const table=(read.props.children as (value:unknown)=>ReactNode)(h.read.data);const tableElement=elements(table).find(row=>Array.isArray(row.props.columns))!;const column=(tableElement.props.columns as {key:string;render:(row:Organization)=>ReactNode}[]).find(row=>row.key==='name')!;const nameButton=column.render(org) as ReactElement<{onClick:()=>void}>;nameButton.props.onClick();
 node=view();const units=elements(node).find(row=>row.props.onMetadata)!;(units.props.onMetadata as (target:unknown)=>void)({kind:'organization',id});node=view();expect(elements(node).some(row=>row.type===RealOrganizationMetadataEditor)).toBe(true);
 h.read={loading:true};node=view();const modal=elements(node).find(row=>row.type===RealOrganizationMetadataEditor)!;expect(modal).toBeDefined();(modal.props.onSaved as (row:unknown)=>void)({...org,revision:8,name:'已存组织'});node=view();expect(elements(node).some(row=>row.type===RealOrganizationMetadataEditor)).toBe(false);expect(renderToStaticMarkup(node)).toContain('资料保存已确认：已存组织');expect(renderToStaticMarkup(node)).toContain('版本 8');expect(h.reload).toHaveBeenCalled();
});
