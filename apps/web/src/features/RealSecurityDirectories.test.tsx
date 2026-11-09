import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {AccountLabel} from '../data/account-labels';
import {DataError,HttpResponseError} from '../data/contracts';
import {securityDirectory,type Organization} from '../data/security-directory';
import {securityMetadata} from '../data/security-metadata';
import {Button,Card,Checkbox,Input,Modal,PageHeader,Select,Status,Table} from '../ui/components';
import {DirectoryPaging,HumanBindingDirectory,HumanCommandDialog,HumanDetail,HumanDirectory,OrganizationCommandDialog,OrganizationDirectory,ProviderDirectory,RealSecurityDirectories} from './RealSecurityDirectories';
import {HumanProfilePanel,RealOrganizationMetadataEditor} from './RealSecurityMetadataEditors';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,read:undefined as undefined|{data?:unknown;loading:boolean;error?:string},callbacks:[] as (()=>Promise<unknown>)[],reload:vi.fn(),labels:vi.fn<(ids:readonly string[],enabled?:boolean)=>ReadonlyMap<string,AccountLabel>>()}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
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
beforeEach(()=>{h.slots=[];h.cursor=0;h.read=undefined;h.callbacks=[];h.reload.mockClear();h.labels.mockReset().mockReturnValue(new Map());accessToken.accept('synthetic-ui',600);});
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('shows a read Human account name while keeping the directory route on its stable ID',()=>{
 const profile=vi.spyOn(securityMetadata,'profile');
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:[user]};
 h.labels.mockReturnValue(new Map([[id,{platform_user_id:id,status:'available',username:'Synthetic login 用户'}]]));
 const node=HumanDirectory(),read=elements(node).find(row=>typeof row.props.children==='function')!;
 const html=renderToStaticMarkup((read.props.children as (data:unknown)=>ReactNode)([user]));
 expect(html).toContain('Synthetic login 用户');expect(html).toContain('href="/security/users/'+id+'"');expect(html).toContain(id);
 expect(h.labels).toHaveBeenCalledWith([id],true);
 expect(h.callbacks).toHaveLength(1);expect(profile).not.toHaveBeenCalled();
});
it('shows authorized pages only, and disables next at the authorized-result horizon without source counts',()=>{
 const items=Array.from({length:50},(_,index)=>index);
 let html=renderToStaticMarkup(<DirectoryPaging page={{items,next_offset:50}} offset={0} onNext={()=>undefined}/>);expect(html).toContain('已授权结果尚未读完');expect(html).toContain('授权结果起点');expect(html).toMatch(/aria-busy="false">下一窗口/);expect(html).not.toMatch(/源窗口|源目录|共 0/);
 html=renderToStaticMarkup(<DirectoryPaging page={{items,next_offset:10050}} offset={10000} onPrevious={()=>undefined} onNext={()=>undefined}/>);expect(html).toContain('读取窗口上限');expect(html).toMatch(/disabled="" aria-busy="false">下一窗口/);expect(html).not.toContain('已到已授权结果末页');
 html=renderToStaticMarkup(<DirectoryPaging page={{items:[],next_offset:null}} offset={0}/>);expect(html).toContain("已到当前可读结果末页。");expect(html).not.toContain('不代表源全量记录');
});
it.each([{loading:true},{loading:false,error:'服务请求失败（403）'},{loading:false,data:{items:[],next_offset:null}}])('separates loading, denied and empty authorized directory states %j',state=>{
 h.read=state;const html=renderToStaticMarkup(<ProviderDirectory/>);
 if(state.loading)expect(html).toContain('正在加载');else if('error' in state)expect(html).toContain('403');else expect(html).toContain("已到当前可读结果末页。");
 expect(html).not.toMatch(/确认绑定|新增身份源|private|测试管理员/);
});
it('shows authorized provider fields without inventing user or binding counts',()=>{
 h.read={loading:false,data:{items:[{id,name:'Synthetic source',issuer:'https://source.invalid',status:'disabled',created_at:time,updated_at:time}],next_offset:null}};
 const html=renderToStaticMarkup(<ProviderDirectory/>);expect(html).toContain('Synthetic source');expect(html).toContain('https://source.invalid');expect(html).toContain('停用');expect(html).not.toMatch(/已绑定.*人|注册成功/);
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
 const view=()=>{h.cursor=0;return HumanCommandDialog({user,onClose:vi.fn(),onSaved});};let node=view();expect(renderToStaticMarkup(node)).toContain("停用后无法继续访问，历史任务与记录保留。最后一位有效管理员不可停用。");(elements(node).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});confirm(view());click(view(),'确认提交');await flush();node=view();expect(save).toHaveBeenCalledExactlyOnceWith(id,'disabled');expect(onSaved).not.toHaveBeenCalled();expect(elements(node).find(row=>row.type===Select)!.props.value).toBe('disabled');expect(renderToStaticMarkup(node)).toContain('管理员保护');expect(elements(node).find(row=>row.type===Modal)!.props.dismissible).toBe(true);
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
it('localizes provider and binding labels while preserving source names, issuer, subject and raw badge tones',()=>{
 h.read={loading:false,data:{items:[{id,name:'enabled',issuer:'https://source.invalid/Subject',status:'disabled',created_at:time,updated_at:time}],next_offset:null}};
 const providerHtml=renderToStaticMarkup(<ProviderDirectory/>);expect(providerHtml).toContain('查看人员身份映射');expect(providerHtml).toContain('签发方');expect(providerHtml).toContain('<strong>enabled</strong>');expect(providerHtml).toContain('https://source.invalid/Subject');expect(providerHtml).toContain('badge tone-muted');
 h.slots=[];h.read={loading:false,data:[{id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time}]};const view=()=>{h.cursor=0;return HumanBindingDirectory();};const initial=view(),read=elements(initial).find(row=>typeof row.props.children==='function')!;const selection=(read.props.children as (data:unknown)=>ReactNode)(h.read.data);const option=elements(selection).find(row=>row.type==='option'&&row.props.value===id)!;expect(renderToStaticMarkup(option)).toContain(id+' · 启用');expect(option.props.value).toBe(id);
 (elements(selection).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:id}});const binding=elements(view()).find(row=>row.props.userId===id)!;
 const record={id:other,platform_user_id:id,identity_provider_id:third,subject:'active',status:'unbound',created_at:time,unbound_at:time};h.slots=[];h.read={loading:false,data:{items:[record],next_offset:null}};const bindingView=()=>{h.cursor=0;return (binding.type as (props:typeof binding.props)=>ReactNode)(binding.props);};let node=bindingView();const bindingRead=elements(node).find(row=>typeof row.props.children==='function')!;const table=elements((bindingRead.props.children as (data:unknown)=>ReactNode)(h.read.data)).find(row=>row.type===Table)!;const columns=table.props.columns as {key:string;render:(row:typeof record)=>ReactNode}[];const selected=columns.find(row=>row.key==='binding')!.render(record) as ReactElement<{onClick:()=>void}>;selected.props.onClick();node=bindingView();const html=renderToStaticMarkup(node);expect(html).toContain('人员身份映射记录');expect(html).toContain('来源内主体标识');expect(html).toContain('<dt>平台用户</dt>');expect(html).toContain('<dt>身份提供方</dt>');expect(html).toContain('>active<');expect(html).toContain('badge tone-blue');expect(html).toContain('已解绑');expect(html).toContain(third);
});
it('keeps stable ID search and raw status filtering while showing Chinese principals and creation receipts',()=>{
 const first={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time},second={...first,id:other,status:'disabled'};h.read={loading:false,data:[first,second]};const view=()=>{h.cursor=0;return HumanDirectory();};let node=view();const projection=()=>{const read=elements(view()).find(row=>typeof row.props.children==='function')!;return elements((read.props.children as (data:unknown)=>ReactNode)(h.read!.data)).find(row=>row.type===Table)!;};let table=projection();expect(table.props.rows).toEqual([first,second]);const columns=table.props.columns as {key:string;title:string;render:(row:typeof first)=>ReactNode}[];expect(columns.find(row=>row.key==='id')!.title).toBe('平台用户');expect(columns.find(row=>row.key==='kind')!.render(first)).toBe('人员');const badge=columns.find(row=>row.key==='status')!.render(first) as ReactElement<{value:string}>;expect(badge.type).toBe(Status);expect(badge.props.value).toBe('enabled');expect(renderToStaticMarkup(badge)).toContain('badge tone-green');
 (elements(node).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});table=projection();expect(table.props.rows).toEqual([second]);input(view(),0,'000001');expect(projection().props.rows).toEqual([]);input(view(),0,other);expect(projection().props.rows).toEqual([second]);node=view();expect(elements(node).find(row=>row.type===Select)!.props.value).toBe('disabled');
 click(node,'新增用户');const dialog=elements(view()).find(row=>row.type===HumanCommandDialog)!;(dialog.props.onSaved as (row:unknown)=>void)(first);node=view();const receipt=elements(node).find(row=>row.props.tone==='green')!;expect(renderToStaticMarkup(receipt)).toContain('已创建稳定平台用户');expect(renderToStaticMarkup(receipt)).toContain(' · 启用');expect(first.status).toBe('enabled');
});
it('titles the directory 人员 and keeps only the business-role entry in the identity card',()=>{
 h.read={loading:false,data:[]};const node=HumanDirectory();
 expect(elements(node).find(row=>row.type===PageHeader)!.props.title).toBe('人员');
 const card=elements(node).find(row=>row.type===Card&&row.props.title==='角色与身份')!;
 const html=renderToStaticMarkup(card);expect(html).toContain('管理业务角色');
 for(const removed of ['管理平台角色','查看身份映射','查看身份源'])expect(html).not.toContain(removed);
});
it('shows Chinese command choices with unchanged lifecycle values and exact submit arguments',async()=>{
 const user={id,status:'enabled' as const,principal_kind:'human' as const,created_at:time,updated_at:time},save=vi.spyOn(securityDirectory,'setUserStatus').mockResolvedValue({...user,status:'disabled'}),onSaved=vi.fn();const view=()=>{h.cursor=0;return HumanCommandDialog({user,onClose:vi.fn(),onSaved});};let node=view();expect(elements(node).filter(row=>row.type==='option').map(row=>[row.props.value,row.props.children])).toEqual([['enabled','启用'],['disabled','停用']]);(elements(node).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});confirm(view());click(view(),'确认提交');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(id,'disabled');expect(onSaved).toHaveBeenCalledExactlyOnceWith({...user,status:'disabled'});
 h.slots=[];h.cursor=0;node=HumanCommandDialog({onClose:vi.fn(),onSaved});expect(elements(node).find(row=>row.type===Modal)!.props.title).toBe('新增人员');expect(renderToStaticMarkup(node)).toContain('我确认创建新的稳定平台用户');
 h.slots=[];h.cursor=0;node=OrganizationCommandDialog({command:{kind:'organization_status',organization:org},onClose:vi.fn(),onSaved:vi.fn()});expect(elements(node).filter(row=>row.type==='option').map(row=>[row.props.value,row.props.children])).toEqual([['enabled','启用'],['disabled','停用'],['archived','归档']]);
});
it('localizes Human detail and status receipts but keeps open membership values untouched',()=>{
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:user};const view=()=>{h.cursor=0;return HumanDetail({id});};let node=view();const read=elements(node).find(row=>typeof row.props.children==='function')!,detail=(read.props.children as (data:unknown)=>ReactNode)(user);expect(renderToStaticMarkup(detail)).toContain('主体类型：人员');click(detail,'变更用户状态');const dialog=elements(view()).find(row=>row.type===HumanCommandDialog)!;(dialog.props.onSaved as (row:unknown)=>void)({...user,status:'disabled'});node=view();expect(elements(node).some(row=>row.props.title==='人员详情')).toBe(true);const receipt=elements(node).find(row=>row.props.tone==='green')!;expect(renderToStaticMarkup(receipt)).toContain(' · 停用 · ');
 const memberships=elements(node).find(row=>typeof row.type==='function'&&row.type.name==='Memberships')!;h.read={loading:false,data:[{id:other,organization_unit_id:third,membership_type:'enabled',is_primary:true,status:'active',effective_from:time,effective_to:null}]};h.cursor=0;const html=renderToStaticMarkup((memberships.type as (props:typeof memberships.props)=>ReactNode)(memberships.props));expect(html).toContain('>enabled</td>');expect(html).toContain('badge tone-green');expect(html).not.toContain('记录处于有效状态也不能单独证明当前权限有效');expect(html).toContain(third);
});
it('renders verified organization status as Chinese without rewriting names or receipt objects',()=>{
 h.read={loading:false,data:{items:[],next_offset:null}};const view=()=>{h.cursor=0;return OrganizationDirectory();};click(view(),'新增组织');const dialog=elements(view()).find(row=>row.type===OrganizationCommandDialog)!,receipt={...org,name:'disabled',status:'disabled'};(dialog.props.onSaved as (row:unknown)=>void)(receipt);const notice=elements(view()).find(row=>row.props.tone==='green')!;const html=renderToStaticMarkup(notice);expect(html).toContain('已确认 disabled · '+id+' · 停用 · 更新 ');expect(receipt.status).toBe('disabled');expect(h.reload).toHaveBeenCalledOnce();
});
it.each([['permission_denied','操作未完成，请核对当前状态（错误码：permission_denied）'],['当前权限已变化','当前权限已变化']])('formats only the final known-rejection message %s and retains the original error and draft',async(message,display)=>{
 const reason=new HttpResponseError(403,'permission',message),save=vi.spyOn(securityDirectory,'createOrganization').mockRejectedValue(reason),{view,onSaved}=createDialog();input(view(),0,'保留名称');input(view(),1,'RAW');confirm(view());click(view(),'确认提交');await flush();expect(renderToStaticMarkup(view())).toContain(display);expect(elements(view()).filter(row=>row.type===Input).map(row=>row.props.value)).toEqual(['保留名称','RAW']);expect(reason.message).toBe(message);expect(reason.status).toBe(403);expect(save).toHaveBeenCalledExactlyOnceWith('保留名称','RAW');expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).not.toContain('结果待核实');
});
it.each(['missing','unavailable'])('keeps Human routes and full IDs when the account label is %s',mode=>{
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:[user]};
 if(mode==='unavailable')h.labels.mockReturnValue(new Map([[id,{platform_user_id:id,status:'unavailable',username:null}]]));
 const read=elements(HumanDirectory()).find(row=>typeof row.props.children==='function')!;
 const html=renderToStaticMarkup((read.props.children as (data:unknown)=>ReactNode)([user]));
 expect(html).toContain('账号不可用 · '+id.slice(0,8));expect(html).toContain(id);expect(html).toContain('href="/security/users/'+id+'"');
});
it.each([{loading:true},{loading:false},{loading:false,error:'403'},{loading:false,data:{id,principal_kind:'service'}}])('does not query labels from a route before a successful Human read: %j',state=>{
 h.read=state;const node=HumanDetail({id});expect(h.labels).toHaveBeenCalledExactlyOnceWith([],false);
 expect(elements(node).find(row=>row.type===HumanProfilePanel)?.props.userId).toBe(id);
});
it('renders a verified Human label independently of the profile panel and clears it on invalidation',()=>{
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:user};
 const labels=new Map<string,AccountLabel>([[id,{platform_user_id:id,status:'available',username:'Verified account'}]]);h.labels.mockReturnValue(labels);
 const view=()=>{h.cursor=0;return HumanDetail({id});};let node=view();const profile=elements(node).find(row=>row.type===HumanProfilePanel)!;
 const read=elements(node).find(row=>typeof row.props.children==='function')!;
 const html=renderToStaticMarkup((read.props.children as (data:unknown)=>ReactNode)(user));expect(html).toContain('Verified account');expect(html).toContain(id);
 expect(h.labels).toHaveBeenLastCalledWith([id],true);expect(profile.props).toMatchObject({userId:id,parentReadable:true,enabled:true});
 const binding=elements(node).find(row=>typeof row.type==='function'&&row.type.name==='BindingWindow')!;expect(binding.props.labels).toBe(labels);
 h.read={loading:true};node=view();expect(h.labels).toHaveBeenLastCalledWith([],false);
 const pending=elements(node).find(row=>row.type===HumanProfilePanel)!;expect(pending.key).toBe(profile.key);expect(pending.props).toMatchObject({userId:id,parentReadable:false,enabled:false});
});
it('reuses the parent Human label in binding facts without rewriting provider, binding or external subject IDs',()=>{
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:[user]};
 const labels=new Map<string,AccountLabel>([[id,{platform_user_id:id,status:'available',username:'Binding account'}]]);h.labels.mockReturnValue(labels);
 const view=()=>{h.cursor=0;return HumanBindingDirectory();};const read=elements(view()).find(row=>typeof row.props.children==='function')!;
 const selection=(read.props.children as (data:unknown)=>ReactNode)([user]),option=elements(selection).find(row=>row.type==='option'&&row.props.value===id)!;
 expect(renderToStaticMarkup(option)).toContain('Binding account · '+id+' · 启用');expect(option.props.value).toBe(id);
 (elements(selection).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:id}});
 const child=elements(view()).find(row=>typeof row.type==='function'&&row.type.name==='BindingWindow')!;expect(child.props.labels).toBe(labels);
 const record={id:other,platform_user_id:id,identity_provider_id:third,subject:'External/subject',status:'active',created_at:time,unbound_at:null};
 h.slots=[];h.read={loading:false,data:{items:[record],next_offset:null}};h.labels.mockClear();
 const bindingView=()=>{h.cursor=0;return (child.type as (props:typeof child.props)=>ReactNode)(child.props);};
 const bindingRead=elements(bindingView()).find(row=>typeof row.props.children==='function')!;
 const table=elements((bindingRead.props.children as (data:unknown)=>ReactNode)(h.read.data)).find(row=>row.type===Table)!;
 const columns=table.props.columns as {key:string;render:(row:typeof record)=>ReactNode}[];
 (columns.find(row=>row.key==='binding')!.render(record) as ReactElement<{onClick:()=>void}>).props.onClick();
 const html=renderToStaticMarkup(bindingView());expect(html).toContain('Binding account');expect(html).toContain(id);expect(html).toContain(other);expect(html).toContain(third);expect(html).toContain('External/subject');
 expect(h.labels).not.toHaveBeenCalled();
});
it('labels a known Human command while preserving the exact stable-ID mutation and receipt',async()=>{
 const user={id,status:'enabled' as const,principal_kind:'human' as const,created_at:time,updated_at:time},saved={...user,status:'disabled' as const};
 const save=vi.spyOn(securityDirectory,'setUserStatus').mockResolvedValue(saved),onSaved=vi.fn();
 h.labels.mockReturnValue(new Map([[id,{platform_user_id:id,status:'available',username:'Command account'}]]));
 const view=()=>{h.cursor=0;return HumanCommandDialog({user,onClose:vi.fn(),onSaved});};const html=renderToStaticMarkup(view());expect(html).toContain('Command account');expect(html).toContain(id);expect(h.labels).toHaveBeenLastCalledWith([id],true);
 (elements(view()).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});confirm(view());click(view(),'确认提交');await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith(id,'disabled');expect(onSaved).toHaveBeenCalledExactlyOnceWith(saved);
 h.slots=[];h.cursor=0;h.labels.mockClear();HumanCommandDialog({onClose:vi.fn(),onSaved});expect(h.labels).toHaveBeenCalledExactlyOnceWith([],false);
});
it('does not ask for Human labels on provider or organization pages',()=>{
 h.read={loading:false,data:{items:[],next_offset:null}};ProviderDirectory();h.slots=[];h.cursor=0;OrganizationDirectory();expect(h.labels).not.toHaveBeenCalled();
});
