import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import type {AccountLabel} from '../data/account-labels';
import {DataError,HttpResponseError} from '../data/contracts';
import {securityDirectory,type Organization} from '../data/security-directory';
import {securityMetadata} from '../data/security-metadata';
import {Button,Card,Checkbox,Input,Modal,PageHeader,Pagination,Select,Status,Table} from '../ui/components';
import {DirectoryPaging,HumanBindingDirectory,HumanDetail,HumanDirectory,OrganizationCommandDialog,OrganizationDirectory,PersonCreateDialog,ProviderDirectory,RealSecurityDirectories} from './RealSecurityDirectories';
import {HumanProfilePanel,RealOrganizationMetadataEditor} from './RealSecurityMetadataEditors';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0,read:undefined as undefined|{data?:unknown;loading:boolean;error?:string},callbacks:[] as (()=>Promise<unknown>)[],reload:vi.fn(),labels:vi.fn<(ids:readonly string[],enabled?:boolean)=>ReadonlyMap<string,AccountLabel>>(),grant:vi.fn<(request:{action:string;resource_type:string;resource_id?:string}|undefined)=>boolean>(()=>false)}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('../ui/access',()=>({useAccessGrant:(request:{action:string;resource_type:string;resource_id?:string}|undefined)=>h.grant(request)}));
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
beforeEach(()=>{h.slots=[];h.cursor=0;h.read=undefined;h.callbacks=[];h.reload.mockClear();h.labels.mockReset().mockReturnValue(new Map());h.grant.mockReset().mockReturnValue(false);accessToken.accept('synthetic-ui',600);});
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers();accessToken.clear();});
it('shows a read Human account name while keeping the directory route on its stable ID',()=>{
 const profile=vi.spyOn(securityMetadata,'profile');
 const person={platform_user_id:id,name:null,username:null,phone:null,email:null,status:'enabled' as const,created_at:time,organizations:[]};
 h.read={loading:false,data:{items:[person],total:1,limit:20,offset:0}};
 h.labels.mockReturnValue(new Map([[id,{platform_user_id:id,status:'available',username:'Synthetic login 用户'}]]));
 const node=HumanDirectory(),read=elements(node).find(row=>typeof row.props.children==='function')!;
 const html=renderToStaticMarkup((read.props.children as (data:unknown)=>ReactNode)(h.read.data));
 expect(html).toContain('Synthetic login 用户');expect(html).toContain('href="/security/users/'+id+'"');expect(html).toContain(id);
 expect(h.labels).toHaveBeenCalledWith([id],true);
 expect(h.callbacks).toHaveLength(2);expect(profile).not.toHaveBeenCalled();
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
const person={name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:null,password:'synthetic-pass-1'};
function personDialog(){const onSaved=vi.fn(),onClose=vi.fn();const view=()=>{h.cursor=0;return PersonCreateDialog({onClose,onSaved});};return {onSaved,onClose,view};}
function fillPerson(view:()=>ReactNode,mode:'create'|'link'='create'){
 if(mode==='link')(elements(view()).find(row=>row.props.children==='关联已有登录账号')!.props.onClick as ()=>void)();
 input(view(),0,person.name);input(view(),1,person.username);input(view(),2,person.phone);input(view(),3,'person@example.invalid');
 if(mode==='create'){input(view(),4,person.password);input(view(),5,person.password);}
}
it('creates a login account with the exact bounded payload and clears passwords after submit',async()=>{
 const created={platform_user_id:id,username:person.username,binding_id:other},save=vi.spyOn(securityDirectory,'createPerson').mockResolvedValue(created),{view,onSaved}=personDialog();
 fillPerson(view);confirm(view());const node=view();click(node,'创建人员');click(node,'创建人员');await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith({name:person.name,username:person.username,phone:person.phone,email:'person@example.invalid',password:person.password});
 expect(onSaved).toHaveBeenCalledExactlyOnceWith({id,status:'enabled'});
 const after=elements(view()).filter(row=>row.type===Input&&row.props.type==='password');expect(after.map(row=>row.props.value)).toEqual(['','']);
});
it('links an existing login account with a single createPerson call and no orchestration',async()=>{
 const created={platform_user_id:id,username:person.username,binding_id:other},save=vi.spyOn(securityDirectory,'createPerson').mockResolvedValue(created);
 const create=vi.spyOn(securityDirectory,'createUser'),profile=vi.spyOn(securityMetadata,'saveProfile'),link=vi.spyOn(securityDirectory,'linkAccount');
 const {view,onSaved}=personDialog();
 fillPerson(view,'link');confirm(view());click(view(),'创建并关联');await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith({name:person.name,username:person.username,phone:person.phone,email:'person@example.invalid',existing_username:person.username});
 expect(create).not.toHaveBeenCalled();expect(profile).not.toHaveBeenCalled();expect(link).not.toHaveBeenCalled();
 expect(onSaved).toHaveBeenCalledExactlyOnceWith({id,status:'enabled'});
});
it.each([
 ['admin username',{username:'admin'}],
 ['uppercase username',{username:'Bad-Name'}],
 ['mismatched passwords',{password:'synthetic-pass-1',confirm:'different-pass-2'}],
 ['short password',{password:'short'}],
 ['invalid phone',{phone:'123'}],
 ['missing name',{name:'  '}],
])('blocks submit for invalid person fields %s',async(_label,override)=>{
 const save=vi.spyOn(securityDirectory,'createPerson').mockResolvedValue({platform_user_id:id,username:person.username,binding_id:other}),{view,onSaved}=personDialog();
 const fields={...person,...override};input(view(),0,fields.name);input(view(),1,fields.username);input(view(),2,fields.phone);input(view(),3,'');input(view(),4,'confirm'in override?override.confirm as string:fields.password);input(view(),5,fields.password);
 confirm(view());click(view(),'创建人员');await flush();expect(save).not.toHaveBeenCalled();expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('role="alert"');
});
it.each([
 [409,'account_username_exists','该登录账号已存在。可换一个登录账号，或选择“关联已有登录账号”。'],
 [409,'account_binding_unconfirmed','登录账号已创建，但平台人员未确认创建。请改用“关联已有登录账号”，填写同一登录账号完成创建。'],
 [404,'account_not_found','找不到该登录账号。'],
 [503,'identity_admin_unavailable','账号服务暂不可用，请稍后重试或联系管理员。'],
 [409,'last_administrator','不能停用最后一位有效管理员。'],
 [409,'account_role_unavailable','未找到平台管理员角色，无法授予权限，请联系管理员。'],
])('maps bounded account reason %s %s to fixed copy',async(status,reason,copy)=>{
 vi.spyOn(securityDirectory,'createPerson').mockRejectedValue(new HttpResponseError(status,'conflict','x',reason as never));const {view,onSaved}=personDialog();
 fillPerson(view);confirm(view());click(view(),'创建人员');await flush();expect(renderToStaticMarkup(view())).toContain(copy);expect(onSaved).not.toHaveBeenCalled();
});
it('shows the fixed validation copy for a 422 rejection',async()=>{
 vi.spyOn(securityDirectory,'createPerson').mockRejectedValue(new HttpResponseError(422,'validation','x'));const {view}=personDialog();
 fillPerson(view);confirm(view());click(view(),'创建人员');await flush();expect(renderToStaticMarkup(view())).toContain('请检查填写内容：登录账号仅限小写字母、数字及 . _ @ -');
});
it('link-mode rejection shows bounded copy with no partial-state UI or automatic resubmit',async()=>{
 const save=vi.spyOn(securityDirectory,'createPerson').mockRejectedValue(new HttpResponseError(404,'not_found','x','account_not_found' as never)),{view,onSaved}=personDialog();
 fillPerson(view,'link');confirm(view());click(view(),'创建并关联');await flush();
 expect(save).toHaveBeenCalledTimes(1);const html=renderToStaticMarkup(view());
 expect(html).toContain('找不到该登录账号。');expect(html).not.toContain('打开人员详情');expect(html).not.toContain('未完成');expect(onSaved).not.toHaveBeenCalled();
});
it('unknown person-creation outcomes cannot be repeated and keep a session guard',async()=>{
 const pending=deferred<never>(),save=vi.spyOn(securityDirectory,'createPerson').mockReturnValue(pending.promise),{view,onSaved}=personDialog();
 fillPerson(view);confirm(view());const old=view();click(old,'创建人员');pending.reject(new DataError('network','network'));await flush();click(old,'创建人员');expect(save).toHaveBeenCalledTimes(1);expect(renderToStaticMarkup(view())).toContain('勿重复创建');expect(onSaved).not.toHaveBeenCalled();
});
it('keeps the independent profile panel mounted when basic identity reads invalidate',()=>{
 h.read={loading:false,data:{id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time}};const view=()=>{h.cursor=0;return HumanDetail({id});};let node=view();const panel=elements(node).find(row=>row.type===HumanProfilePanel);expect(panel?.props).toMatchObject({userId:id,parentReadable:true,enabled:true});
 h.read={loading:true};node=view();const pending=elements(node).find(row=>row.type===HumanProfilePanel);expect(pending).toBeDefined();expect(pending?.key).toBe(panel?.key);expect(pending?.props).toMatchObject({userId:id,parentReadable:false,enabled:false});
});
const liveData=(organizations:Organization[]=[])=>({organizations:organizations.map(row=>({id:row.id,name:row.name,code:row.code,status:row.status})),units:[],memberships:[],people:[],partial:false,raw:{organizations,units:[]}});
it('stores the metadata modal outside the directory projection so invalidation preserves its verified receipt',()=>{
 h.read={loading:false,data:liveData([org])};const view=()=>{h.cursor=0;return OrganizationDirectory();};let node=view();
 const edit=elements(node).find(row=>row.type===Button&&row.props.children==='编辑组织资料')!;(edit.props.onClick as ()=>void)();node=view();expect(elements(node).some(row=>row.type===RealOrganizationMetadataEditor)).toBe(true);
 h.read={loading:true};node=view();const modal=elements(node).find(row=>row.type===RealOrganizationMetadataEditor)!;expect(modal).toBeDefined();(modal.props.onSaved as (row:unknown)=>void)({...org,revision:8,name:'已存组织'});node=view();expect(elements(node).some(row=>row.type===RealOrganizationMetadataEditor)).toBe(false);expect(renderToStaticMarkup(node)).toContain('资料保存已确认：已存组织');expect(renderToStaticMarkup(node)).toContain('版本 8');expect(h.reload).toHaveBeenCalled();
});
it('localizes provider and binding labels while preserving source names, issuer, subject and raw badge tones',()=>{
 h.read={loading:false,data:{items:[{id,name:'enabled',issuer:'https://source.invalid/Subject',status:'disabled',created_at:time,updated_at:time}],next_offset:null}};
 const providerHtml=renderToStaticMarkup(<ProviderDirectory/>);expect(providerHtml).toContain('查看人员身份映射');expect(providerHtml).toContain('签发方');expect(providerHtml).toContain('<strong>enabled</strong>');expect(providerHtml).toContain('https://source.invalid/Subject');expect(providerHtml).toContain('badge tone-muted');
 h.slots=[];h.read={loading:false,data:[{id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time}]};const view=()=>{h.cursor=0;return HumanBindingDirectory();};const initial=view(),read=elements(initial).find(row=>typeof row.props.children==='function')!;const selection=(read.props.children as (data:unknown)=>ReactNode)(h.read.data);const option=elements(selection).find(row=>row.type==='option'&&row.props.value===id)!;expect(renderToStaticMarkup(option)).toContain(id+' · 启用');expect(option.props.value).toBe(id);
 (elements(selection).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:id}});const binding=elements(view()).find(row=>row.props.userId===id)!;
 const record={id:other,platform_user_id:id,identity_provider_id:third,subject:'active',status:'unbound',created_at:time,unbound_at:time};h.slots=[];h.read={loading:false,data:{items:[record],next_offset:null}};const bindingView=()=>{h.cursor=0;return (binding.type as (props:typeof binding.props)=>ReactNode)(binding.props);};let node=bindingView();const bindingRead=elements(node).find(row=>typeof row.props.children==='function')!;const table=elements((bindingRead.props.children as (data:unknown)=>ReactNode)(h.read.data)).find(row=>row.type===Table)!;const columns=table.props.columns as {key:string;render:(row:typeof record)=>ReactNode}[];const selected=columns.find(row=>row.key==='binding')!.render(record) as ReactElement<{onClick:()=>void}>;selected.props.onClick();node=bindingView();const html=renderToStaticMarkup(node);expect(html).toContain('人员身份映射记录');expect(html).toContain('来源内主体标识');expect(html).toContain('<dt>平台用户</dt>');expect(html).toContain('<dt>身份提供方</dt>');expect(html).toContain('>active<');expect(html).toContain('badge tone-blue');expect(html).toContain('已解绑');expect(html).toContain(third);
});
it('lists people with profile columns, detail links, status filter and server-side paging',()=>{
 const first={platform_user_id:id,name:'Synthetic Person',username:'synthetic-login',phone:'+8613800138000',email:null,status:'enabled' as const,created_at:time,organizations:[
  {organization_unit_id:'a9000000-0000-4000-8000-000000000011',unit_name:'研发中心',organization_name:'平台组织',is_primary:true},
  {organization_unit_id:'a9000000-0000-4000-8000-000000000012',unit_name:'测试部',organization_name:'平台组织',is_primary:false},
  {organization_unit_id:'a9000000-0000-4000-8000-000000000013',unit_name:'运维部',organization_name:'平台组织',is_primary:false},
 ]};
 const second={platform_user_id:other,name:null,username:null,phone:null,email:null,status:'disabled' as const,created_at:time,organizations:[{organization_unit_id:'a9000000-0000-4000-8000-000000000014',unit_name:'客服组',organization_name:'平台组织',is_primary:false}]};
 const page={items:[first,second],total:42,limit:20,offset:0};h.read={loading:false,data:page};
 const view=()=>{h.cursor=0;return HumanDirectory();};
 const projection=()=>{const read=elements(view()).find(row=>typeof row.props.children==='function')!;return elements((read.props.children as (data:unknown)=>ReactNode)(page));};
 const table=()=>projection().find(row=>row.type===Table)!;
 expect(table().props.rows).toEqual([first,second]);
 const columns=table().props.columns as {key:string;title:string;render:(row:unknown)=>ReactNode}[];
 expect(columns.map(row=>row.title)).toEqual(['姓名','登录账号','手机号','所属组织','组织归属','删除','账号类型','状态','创建时间']);
 const named=renderToStaticMarkup(columns[0].render(first));expect(named).toContain('Synthetic Person');expect(named).toContain('href="/security/users/'+id+'"');
 const fallback=renderToStaticMarkup(columns[0].render(second));expect(fallback).toContain(other);expect(fallback).toContain('href="/security/users/'+other+'"');
 const badge=columns.find(row=>row.key==='status')!.render(first) as ReactElement<{value:string}>;expect(badge.type).toBe(Status);expect(badge.props.value).toBe('enabled');
 const orgColumn=columns.find(row=>row.key==='organizations')!;
 const orgHtml=renderToStaticMarkup(orgColumn.render(first));expect(orgHtml).toContain('研发中心（主）');expect(orgHtml).toContain('测试部');expect(orgHtml).toContain('等 3 个');expect(orgHtml).toContain('title="平台组织 / 研发中心（主）、平台组织 / 测试部、平台组织 / 运维部"');
 const singleOrg=renderToStaticMarkup(orgColumn.render(second));expect(singleOrg).toContain('客服组');expect(singleOrg).not.toContain('等');
 expect(renderToStaticMarkup(orgColumn.render({...second,organizations:[]}))).toBe('—');
 const search=elements(view()).find(row=>row.type===Input)!;expect(search.props.placeholder).toBe('姓名 / 登录账号 / 手机号');expect(search.props['aria-label']).toBe('搜索姓名、登录账号或手机号');
 const paging=projection().find(row=>row.type===Pagination)!;expect(paging.props).toMatchObject({page:1,count:42,pageSize:20});
 (paging.props.onChange as (page:number)=>void)(2);view();
 const people=vi.spyOn(securityDirectory,'people').mockResolvedValue(page);void h.callbacks.at(-2)!();
 expect(people).toHaveBeenCalledWith({query:undefined,status:undefined,limit:20,offset:20});
 let node=view();(elements(node).find(row=>row.type===Select)!.props.onChange as (event:unknown)=>void)({target:{value:'disabled'}});node=view();
 void h.callbacks.at(-2)!();expect(people).toHaveBeenLastCalledWith({query:undefined,status:'disabled',limit:20,offset:0});
 click(node,'新增人员');const dialog=elements(view()).find(row=>row.type===PersonCreateDialog)!;(dialog.props.onSaved as (row:unknown)=>void)({id:first.platform_user_id,status:'enabled'});node=view();const receipt=elements(node).find(row=>row.props.tone==='green')!;expect(renderToStaticMarkup(receipt)).toContain('已创建平台用户');expect(renderToStaticMarkup(receipt)).not.toContain('尚未绑定外部身份');expect(renderToStaticMarkup(receipt)).toContain(' · 启用');
});
it('titles the directory 人员 without business-role entries',()=>{
 h.read={loading:false,data:{items:[],total:0,limit:20,offset:0}};const node=HumanDirectory();
 expect(elements(node).find(row=>row.type===PageHeader)!.props.title).toBe('人员');
 expect(elements(node).some(row=>row.type===Card&&row.props.title==='角色与身份')).toBe(false);
 const html=renderToStaticMarkup(<>{node}</>);
 for(const removed of ['管理业务角色','批量赋角色','管理平台角色','查看身份映射','查看身份源'])expect(html).not.toContain(removed);
});
it('shows Chinese person-create choices, the full-permission notice and unchanged organization lifecycle values',()=>{
 const {view}=personDialog();const node=view();expect(elements(node).find(row=>row.type===Modal)!.props.title).toBe('新增人员');const html=renderToStaticMarkup(node);expect(html).toContain('我确认创建登录账号与平台人员');expect(html).toContain('创建登录账号');expect(html).toContain('关联已有登录账号');expect(html).toContain('新增的人员默认为普通成员，不含平台管理权限；需要管理权限时请在人员详情中设为管理员。');
 h.slots=[];h.cursor=0;const orgNode=OrganizationCommandDialog({command:{kind:'organization_status',organization:org},onClose:vi.fn(),onSaved:vi.fn()});expect(elements(orgNode).filter(row=>row.type==='option').map(row=>[row.props.value,row.props.children])).toEqual([['enabled','启用'],['disabled','停用'],['archived','归档']]);
});
it('localizes Human detail with the account card and keeps open membership values untouched',()=>{
 const user={id,status:'enabled',principal_kind:'human',created_at:time,updated_at:time};h.read={loading:false,data:user};const view=()=>{h.cursor=0;return HumanDetail({id});};const node=view();const read=elements(node).find(row=>typeof row.props.children==='function')!,detail=(read.props.children as (data:unknown)=>ReactNode)(user);const html=renderToStaticMarkup(detail);expect(html).toContain('主体类型：人员');expect(html).toContain('登录账号');expect(html).toContain('渠道身份');expect(html).not.toContain('变更用户状态');expect(elements(node).some(row=>row.type==='summary'&&row.props.children==='外部身份绑定（高级）')).toBe(true);expect(elements(node).some(row=>typeof row.type==='function'&&row.type.name==='BindingWindow')).toBe(true);
 const memberships=elements(node).find(row=>typeof row.type==='function'&&row.type.name==='Memberships')!;h.read={loading:false,data:[{id:other,organization_unit_id:third,membership_type:'enabled',is_primary:true,status:'active',effective_from:time,effective_to:null}]};h.cursor=0;const memberHtml=renderToStaticMarkup((memberships.type as (props:typeof memberships.props)=>ReactNode)(memberships.props));expect(memberHtml).toContain('>enabled</td>');expect(memberHtml).toContain('badge tone-green');expect(memberHtml).not.toContain('记录处于有效状态也不能单独证明当前权限有效');expect(memberHtml).toContain(third);
});
it('renders verified organization status as Chinese without rewriting names or receipt objects',()=>{
 h.read={loading:false,data:liveData()};const view=()=>{h.cursor=0;return OrganizationDirectory();};click(view(),'新增组织');const dialog=elements(view()).find(row=>row.type===OrganizationCommandDialog)!,receipt={...org,name:'disabled',status:'disabled'};(dialog.props.onSaved as (row:unknown)=>void)(receipt);const notice=elements(view()).find(row=>row.props.tone==='green')!;const html=renderToStaticMarkup(notice);expect(html).toContain('已确认 disabled · '+id+' · 停用 · 更新 ');expect(receipt.status).toBe('disabled');expect(h.reload).toHaveBeenCalledOnce();
});
it.each([['permission_denied','操作未完成，请核对当前状态（错误码：permission_denied）'],['当前权限已变化','当前权限已变化']])('formats only the final known-rejection message %s and retains the original error and draft',async(message,display)=>{
 const reason=new HttpResponseError(403,'permission',message),save=vi.spyOn(securityDirectory,'createOrganization').mockRejectedValue(reason),{view,onSaved}=createDialog();input(view(),0,'保留名称');input(view(),1,'RAW');confirm(view());click(view(),'确认提交');await flush();expect(renderToStaticMarkup(view())).toContain(display);expect(elements(view()).filter(row=>row.type===Input).map(row=>row.props.value)).toEqual(['保留名称','RAW']);expect(reason.message).toBe(message);expect(reason.status).toBe(403);expect(save).toHaveBeenCalledExactlyOnceWith('保留名称','RAW');expect(onSaved).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).not.toContain('结果待核实');
});
it.each(['missing','unavailable'])('keeps Human routes and full IDs when the account label is %s',mode=>{
 const person={platform_user_id:id,name:null,username:null,phone:null,email:null,status:'enabled' as const,created_at:time,organizations:[]};h.read={loading:false,data:{items:[person],total:1,limit:20,offset:0}};
 if(mode==='unavailable')h.labels.mockReturnValue(new Map([[id,{platform_user_id:id,status:'unavailable',username:null}]]));
 const read=elements(HumanDirectory()).find(row=>typeof row.props.children==='function')!;
 const html=renderToStaticMarkup((read.props.children as (data:unknown)=>ReactNode)(h.read.data));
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
it('does not ask for Human labels on provider or organization pages',()=>{
 h.read={loading:false,data:{items:[],next_offset:null}};ProviderDirectory();h.slots=[];h.cursor=0;h.read={loading:false,data:liveData()};OrganizationDirectory();expect(h.labels).not.toHaveBeenCalled();
});
const accountHuman={id,status:'enabled' as const,principal_kind:'human' as const,created_at:time,updated_at:time};
const accountView=(over:Record<string,unknown>={})=>({platform_user_id:id,username:'synthetic-login',enabled:true,binding_id:other,managed:true,available:true,...over});
const accountDialogs=['ResetPasswordDialog','AccountStatusDialog','LinkAccountDialog'];
/** One deterministic render pass: card hooks first, then the open dialog's hooks. */
function accountPass(account:unknown,user:typeof accountHuman=accountHuman){
 h.cursor=0;h.read={loading:false,data:account};
 const node=HumanDetail({id});const read=elements(node).find(row=>typeof row.props.children==='function')!;
 const detail=(read.props.children as (data:unknown)=>ReactNode)(user);
 const card=elements(detail).find(row=>typeof row.type==='function'&&row.type.name==='LoginAccountCard')!;
 const tree=(card.type as (props:typeof card.props)=>ReactNode)(card.props);
 const dialog=elements(tree).find(row=>typeof row.type==='function'&&accountDialogs.includes((row.type as {name?:string}).name??''));
 const dialogTree=dialog?(dialog.type as (props:unknown)=>ReactNode)(dialog.props):undefined;
 const inner=elements(tree).find(row=>typeof row.props.children==='function');
 const body=inner?(inner.props.children as (data:unknown)=>ReactNode)(account):undefined;
 return {tree,dialogTree,body};
}
it('shows a managed account with status, source and granted actions',()=>{
 h.grant.mockImplementation(request=>request?.action==='update'&&request.resource_type==='platform_user');
 const html=renderToStaticMarkup(accountPass(accountView()).tree);
 expect(html).toContain('synthetic-login');expect(html).toContain('平台创建');expect(html).toContain('重置密码');expect(html).toContain('停用账号');
});
it('shows a linked external account source without the managed label',()=>{
 const html=renderToStaticMarkup(accountPass(accountView({managed:false})).tree);expect(html).toContain('已关联的外部账号');expect(html).not.toContain('平台创建');
});
it('shows platform status only when the account service is unavailable',()=>{
 const html=renderToStaticMarkup(accountPass(accountView({username:null,enabled:null,managed:false,available:false})).tree);expect(html).toContain('账号服务暂不可用，仅显示平台状态');expect(html).toContain('启用');
});
it('offers linking only for an unbound account and only with the binding grant',()=>{
 const unbound=accountView({username:null,enabled:null,binding_id:null,managed:false,available:false});
 h.grant.mockImplementation(request=>request?.action==='create'&&request.resource_type==='identity_binding');
 let html=renderToStaticMarkup(accountPass(unbound).tree);expect(html).toContain('尚未关联登录账号');expect(html).toContain('关联已有登录账号');
 h.grant.mockReset().mockReturnValue(false);html=renderToStaticMarkup(accountPass(unbound).tree);expect(html).toContain('尚未关联登录账号');expect(html).not.toContain('关联已有登录账号');
});
it('hides account actions without the platform-user update grant',()=>{
 const html=renderToStaticMarkup(accountPass(accountView()).tree);expect(html).not.toContain('重置密码');expect(html).not.toContain('停用账号');
});
it('resets a password through the bounded dialog and confirms the receipt',async()=>{
 h.grant.mockReturnValue(true);const reset=vi.spyOn(securityDirectory,'resetPassword').mockResolvedValue(undefined);
 let pass=accountPass(accountView());(elements(pass.tree).find(row=>row.type===Button&&row.props.children==='重置密码')!.props.onClick as ()=>void)();
 pass=accountPass(accountView());expect(pass.dialogTree).toBeDefined();
 const fields=elements(pass.dialogTree!).filter(row=>row.type===Input);expect(fields).toHaveLength(2);
 (fields[0].props.onChange as (e:unknown)=>void)({target:{value:'new-pass-123'}});(fields[1].props.onChange as (e:unknown)=>void)({target:{value:'new-pass-123'}});
 pass=accountPass(accountView());click(pass.dialogTree!,'确认重置');await flush();expect(reset).toHaveBeenCalledExactlyOnceWith(id,'new-pass-123');
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.tree)).toContain('密码已重置，下次登录生效。');
});
it('rejects mismatched reset passwords before transport',async()=>{
 h.grant.mockReturnValue(true);const reset=vi.spyOn(securityDirectory,'resetPassword');
 let pass=accountPass(accountView());(elements(pass.tree).find(row=>row.type===Button&&row.props.children==='重置密码')!.props.onClick as ()=>void)();
 pass=accountPass(accountView());const fields=elements(pass.dialogTree!).filter(row=>row.type===Input);
 (fields[0].props.onChange as (e:unknown)=>void)({target:{value:'new-pass-123'}});(fields[1].props.onChange as (e:unknown)=>void)({target:{value:'other-pass-1'}});
 pass=accountPass(accountView());click(pass.dialogTree!,'确认重置');await flush();expect(reset).not.toHaveBeenCalled();
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.dialogTree!)).toContain('两次输入的密码不一致');
});
it('toggles account status through the account endpoint and reports sync state',async()=>{
 h.grant.mockReturnValue(true);const save=vi.spyOn(securityDirectory,'setAccountStatus').mockResolvedValue({status:'disabled',keycloak_synced:true});
 let pass=accountPass(accountView());(elements(pass.tree).find(row=>row.type===Button&&row.props.children==='停用账号')!.props.onClick as ()=>void)();
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.dialogTree!)).toContain('最后一位有效管理员不可停用');
 confirm(pass.dialogTree!);pass=accountPass(accountView());click(pass.dialogTree!,'确认停用');await flush();expect(save).toHaveBeenCalledExactlyOnceWith(id,false);
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.tree)).toContain('账号状态已更新为停用。');
});
it('warns when the platform status updated but login-service sync is unconfirmed',async()=>{
 h.grant.mockReturnValue(true);vi.spyOn(securityDirectory,'setAccountStatus').mockResolvedValue({status:'disabled',keycloak_synced:false});
 let pass=accountPass(accountView());(elements(pass.tree).find(row=>row.type===Button&&row.props.children==='停用账号')!.props.onClick as ()=>void)();
 pass=accountPass(accountView());confirm(pass.dialogTree!);pass=accountPass(accountView());click(pass.dialogTree!,'确认停用');await flush();
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.tree)).toContain('平台状态已更新，登录服务同步未确认');
});
it('lets an unbound person change status with a green receipt and no password action',async()=>{
 h.grant.mockImplementation(request=>request?.action==='update'&&request.resource_type==='platform_user');
 const save=vi.spyOn(securityDirectory,'setAccountStatus').mockResolvedValue({status:'disabled',keycloak_synced:false});
 const unbound=accountView({username:null,enabled:null,binding_id:null,managed:false,available:false});
 let pass=accountPass(unbound);const html=renderToStaticMarkup(pass.tree);expect(html).toContain('停用账号');expect(html).not.toContain('重置密码');
 (elements(pass.tree).find(row=>row.type===Button&&row.props.children==='停用账号')!.props.onClick as ()=>void)();
 pass=accountPass(unbound);confirm(pass.dialogTree!);pass=accountPass(unbound);click(pass.dialogTree!,'确认停用');await flush();
 expect(save).toHaveBeenCalledExactlyOnceWith(id,false);
 pass=accountPass(unbound);const receipt=renderToStaticMarkup(pass.tree);expect(receipt).toContain('账号状态已更新为停用。');expect(receipt).not.toContain('登录服务同步未确认');
});
it('surfaces the last-administrator refusal inside the status dialog',async()=>{
 h.grant.mockReturnValue(true);vi.spyOn(securityDirectory,'setAccountStatus').mockRejectedValue(new HttpResponseError(409,'conflict','x','last_administrator' as never));
 let pass=accountPass(accountView());(elements(pass.tree).find(row=>row.type===Button&&row.props.children==='停用账号')!.props.onClick as ()=>void)();
 pass=accountPass(accountView());confirm(pass.dialogTree!);pass=accountPass(accountView());click(pass.dialogTree!,'确认停用');await flush();
 pass=accountPass(accountView());expect(renderToStaticMarkup(pass.dialogTree!)).toContain('不能停用最后一位有效管理员');
});
it('links an existing login account from the unbound card',async()=>{
 h.grant.mockImplementation(request=>request?.action==='create'&&request.resource_type==='identity_binding');
 const link=vi.spyOn(securityDirectory,'linkAccount').mockResolvedValue({id:other,platform_user_id:id,identity_provider_id:third,subject:'sub',status:'enabled' as const,created_at:time,unbound_at:null});
 const unbound=accountView({username:null,enabled:null,binding_id:null,managed:false,available:false});
 let pass=accountPass(unbound);(elements(pass.body!).find(row=>row.type===Button&&row.props.children==='关联已有登录账号')!.props.onClick as ()=>void)();
 pass=accountPass(unbound);const field=elements(pass.dialogTree!).find(row=>row.type===Input)!;
 (field.props.onChange as (e:unknown)=>void)({target:{value:'existing-login'}});confirm(pass.dialogTree!);pass=accountPass(unbound);click(pass.dialogTree!,'确认关联');await flush();
 expect(link).toHaveBeenCalledExactlyOnceWith(id,'existing-login');pass=accountPass(accountView());expect(renderToStaticMarkup(pass.tree)).toContain('登录账号已关联');
});

it('filters people by department: options, request parameters, checkbox state and offset reset',()=>{
 const page={items:[],total:0,limit:20,offset:0};h.read={loading:false,data:page};
 const view=()=>{h.cursor=0;return HumanDirectory();};
 const department=(node:ReactNode)=>elements(node).find(row=>row.type===Select&&row.props['aria-label']==='按组织/部门筛选')!;
 const checkbox=(node:ReactNode)=>elements(node).find(row=>row.type===Checkbox&&row.props.label==='包含下级部门')!;
 const unit='a9000000-0000-4000-8000-000000000014',org='a9000000-0000-4000-8000-000000000001';
 const people=vi.spyOn(securityDirectory,'people').mockResolvedValue(page);
 const run=()=>{view();void h.callbacks.at(-2)!();return people.mock.lastCall![0];};
 expect(renderToStaticMarkup(department(view()))).toContain('全部组织/部门');
 expect(checkbox(view()).props.disabled).toBe(true);expect(checkbox(view()).props.checked).toBe(true);
 expect(run()).toEqual({query:undefined,status:undefined,limit:20,offset:0});
 // directory unreadable: the people read still works and only 全部部门 is offered
 expect(renderToStaticMarkup(department(view()))).not.toContain('未分配部门');
 // a readable directory offers every choice
 h.read={loading:false,data:Object.assign([{value:'',label:'全部组织/部门'},{value:'unassigned',label:'未分配部门'},{value:unit,label:'客服组'}],page)};
 const options=renderToStaticMarkup(department(view()));expect(options).toContain('未分配部门');expect(options).toContain('客服组');
 h.read={loading:false,data:page};
 const choose=(value:string)=>(department(view()).props.onChange as (event:unknown)=>void)({target:{value}});
 choose(unit);expect(run()).toEqual({query:undefined,status:undefined,limit:20,offset:0,unit_id:unit,include_descendants:true});
 expect(checkbox(view()).props.disabled).toBe(false);
 (checkbox(view()).props.onChange as (event:unknown)=>void)({target:{checked:false}});
 expect(run()).toMatchObject({unit_id:unit,include_descendants:false});
 choose('organization:'+org);expect(run()).toEqual({query:undefined,status:undefined,limit:20,offset:0,organization_id:org});
 expect(checkbox(view()).props.disabled).toBe(true);expect(checkbox(view()).props.checked).toBe(true);
 choose('unassigned');expect(run()).toEqual({query:undefined,status:undefined,limit:20,offset:0,unassigned:true});
 expect(checkbox(view()).props.disabled).toBe(true);
 choose('');expect(run()).toEqual({query:undefined,status:undefined,limit:20,offset:0});
 // changing the department returns to the first page
 h.read={loading:false,data:{...page,total:42}};
 const read=elements(view()).find(row=>typeof row.props.children==='function')!;
 const paging=elements((read.props.children as (data:unknown)=>ReactNode)({...page,total:42})).find(row=>row.type===Pagination)!;
 (paging.props.onChange as (page:number)=>void)(2);expect(run()).toMatchObject({offset:20});
 choose(unit);expect(run()).toMatchObject({offset:0,unit_id:unit});
 (paging.props.onChange as (page:number)=>void)(3);expect(run()).toMatchObject({offset:40});
 (checkbox(view()).props.onChange as (event:unknown)=>void)({target:{checked:false}});expect(run()).toMatchObject({offset:0,include_descendants:false});
});

