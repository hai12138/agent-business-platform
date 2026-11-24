import { Children, isValidElement, type ChangeEvent, type FormEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { access, AccessService, accessToken, type AccessAction, type PolicyInput } from '../data/access';
import { DataError, type Module, type RecordModel } from '../data/contracts';
import type { AccountLabel } from '../data/account-labels';
import { roleAdministration } from '../data/role-administration';
import { securityDirectory,type PersonItem } from '../data/security-directory';
import { RolePolicyEditorService, rolePolicyEditor } from '../data/role-policy-editor';
import { platform } from '../data/service';
import { Button, Card, Checkbox, Field, Input, Select, Table, Textarea } from '../ui/components';
import { GranularRolePolicyEditor } from './GranularRolePolicyEditor';
import { PermissionTreeEditor } from './PermissionTreeEditor';
import { RealRoleAssignment, RealRoleEditor, RealRoles } from './RealRoleViews';
import { OrgTree } from './OrgTree';
import { RoleDisableImpact } from './RoleDisableImpact';
import { RoleEditor } from './RoleEditor';
import { RoleAssignment, Roles } from './SecurityActions';

const h=vi.hoisted(()=>({capture:false,cursor:0,scope:'',slots:{} as Record<string,unknown[]>,effects:[] as (()=>unknown)[],allowed:true,records:{} as Record<string,{rows:RecordModel[];loading:boolean;error:string;reload:()=>void}>,reload:vi.fn(),details:vi.fn(),configuration:vi.fn(),create:vi.fn(),disable:vi.fn(),assign:vi.fn(),names:new Map<string,AccountLabel>(),labels:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 const slot=(initial:unknown)=>{const slots=h.slots[h.scope]??(h.slots[h.scope]=[]),index=h.cursor++;if(!(index in slots))slots[index]=typeof initial==='function'?initial():initial;return {slots,index};};
 return {...actual,useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const {slots,index}=slot(initial);return [slots[index],(value:unknown)=>{slots[index]=typeof value==='function'?value(slots[index]):value;}];},
  useRef:(initial:unknown)=>{if(!h.capture)return actual.useRef(initial);const {slots,index}=slot({current:initial});return slots[index];},
  useEffect:(effect:()=>unknown,deps:unknown[])=>{if(!h.capture){actual.useEffect(effect as ()=>void,deps);return;}const {slots,index}=slot(undefined),previous=slots[index] as unknown[]|undefined;if(!previous||!deps||deps.some((value,i)=>!Object.is(value,previous[i]))){slots[index]=deps;h.effects.push(effect);}},
  useSyncExternalStore:(subscribe:()=>()=>void,snapshot:()=>unknown,server:()=>unknown)=>h.capture?snapshot():actual.useSyncExternalStore(subscribe,snapshot,server)};
});
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>h.records[module]??{rows:[],loading:false,error:'',reload:h.reload}}));
vi.mock('../ui/use-account-labels',()=>({useAccountLabels:h.labels}));
vi.mock('../ui/access',()=>({useAccessGrant:()=>h.allowed}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>'/security/platform-roles'}));
vi.mock('../data/security-config',async original=>({...await original<typeof import('../data/security-config')>(),saveRoleDetails:h.details,saveRoleConfiguration:h.configuration,createPreviewRole:h.create}));
vi.mock('../data/admin',async original=>({...await original<typeof import('../data/admin')>(),disablePreviewRole:h.disable,assignPreviewRoles:h.assign}));

const uuid=(n:number)=>`00000000-0000-4000-8000-${String(n).padStart(12,'0')}`;
const fact=(module:Module,id:string,status='enabled',fields:RecordModel['fields']={}):RecordModel=>({module,id,name:'Custom Agent '+id,description:'Custom Business description',status,fields,source:'mock',revision:4,updatedAt:'2026-10-18T00:00:00Z',links:[]});
let role:RecordModel,user:RecordModel;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function view(scope:string,render:()=>ReactNode){h.capture=true;h.scope=scope;h.cursor=0;try{return render();}finally{h.capture=false;}}
function child(scope:string,element:ReactElement){return view(scope,()=>(element.type as (props:unknown)=>ReactNode)(element.props));}
const html=(node:ReactNode)=>renderToStaticMarkup(node);
const withTree=(tree:ReactNode):ReactNode=>{const element=elements(tree).find(item=>item.type===OrgTree);return element?[tree,(element.type as (props:unknown)=>ReactNode)(element.props)]:tree;};
const leaf=(tree:ReactNode,label:string)=>{const found=elements(withTree(tree)).find(item=>item.type==='input'&&item.props['aria-label']===label);if(!found)throw new Error('Expected person row was not rendered: '+label);return found.props as {checked:boolean;disabled:boolean;onChange:(event:unknown)=>void};};
const checkLeaf=(tree:ReactNode,label:string,checked=true)=>leaf(tree,label).onChange({target:{checked}});
const field=(tree:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(tree,Field,props=>props.label===label).props.children;
const button=(tree:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(tree,Button,props=>props.children===label);
const click=(tree:ReactNode,label:string)=>button(tree,label).props.onClick?.({} as never);
function cardButton(tree:ReactNode,cardTitle:string,label:string){
 const card=elements(tree).find(element=>element.type===Card&&element.props.title===cardTitle);
 if(!card)throw new Error('Expected card was not rendered: '+cardTitle);
 return find<Parameters<typeof Button>[0]>(card,Button,props=>props.children===label);
}
function cardClick(tree:ReactNode,cardTitle:string,label:string){cardButton(tree,cardTitle,label).props.onClick?.({} as never);}
function check(tree:ReactNode,label:string,checked=true){find<Parameters<typeof Checkbox>[0]>(tree,Checkbox,props=>props.label===label).props.onChange?.({target:{checked}} as ChangeEvent<HTMLInputElement>);}
function select(tree:ReactNode,label:string,value:string){find<Parameters<typeof Select>[0]>(field(tree,label),Select).props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);}
function input(tree:ReactNode,label:string,value:string){find<Parameters<typeof Input>[0]>(field(tree,label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);}
const submit=(tree:ReactNode)=>find<{onSubmit:(event:FormEvent<HTMLFormElement>)=>Promise<void>}>(tree,'form').props.onSubmit({preventDefault:vi.fn()} as unknown as FormEvent<HTMLFormElement>);
async function settle(){for(const effect of h.effects.splice(0))effect();for(let i=0;i<80;i++)await Promise.resolve();}
beforeEach(()=>{
 vi.restoreAllMocks();h.capture=false;h.slots={};h.effects=[];h.allowed=true;h.records={};for(const mock of [h.reload,h.details,h.configuration,h.create,h.disable,h.assign])mock.mockReset().mockResolvedValue(undefined);
 accessToken.accept('synthetic-display-test',60);vi.spyOn(platform,'modeFor').mockReturnValue('mock');vi.spyOn(securityDirectory,'organizations').mockResolvedValue({items:[],next_offset:null});
 role=fact('platform-roles',uuid(1),'enabled',{code:'custom_role',member_ids:JSON.stringify([uuid(2)]),menu_permissions:'{"security.view":true}'});
 user=fact('users',uuid(2),'enabled',{principal_kind:'human',control_plane_permissions:'["role.manage"]'});
 h.names=new Map([[user.id,{platform_user_id:user.id,status:'available',username:user.name}]]);h.labels.mockReset().mockImplementation(()=>h.names);
 for(const [module,rows] of [['platform-roles',[role]],['users',[user]],['business-roles',[]],['businesses',[]],['work',[]]] as const)h.records[module]={rows:[...rows],loading:false,error:'',reload:h.reload};
});
afterEach(()=>accessToken.clear());

it('shows an explicit Chinese Draft option while saving the original status, identity and custom text',async()=>{
 role.status='Draft';const before=structuredClone(role),saved=vi.fn(),render=()=>view('editor',()=>RoleEditor({business:false,record:role,actorId:user.id,onClose:vi.fn(),onSaved:saved}));
 const tree=render(),options=elements(find<Parameters<typeof Select>[0]>(field(tree,'状态'),Select).props.children);
 expect(options.map(option=>[option.props.value,option.props.children])).toEqual([['enabled','启用'],['disabled','停用'],['Draft','草稿']]);
 expect(find<Parameters<typeof Input>[0]>(field(tree,'稳定角色编码'),Input).props).toMatchObject({readOnly:true,value:'custom_role'});
 await submit(tree);expect(h.details).toHaveBeenCalledExactlyOnceWith(role,role.name,role.description,'Draft',undefined,user.id);expect(saved).toHaveBeenCalledOnce();expect(role).toEqual(before);
 user.fields.control_plane_permissions='[]';expect(find<{disabled:boolean}>(render(),'fieldset').props.disabled).toBe(true);
});

it('adds context only to opaque editor and disable errors while retaining requests and all disable guards',async()=>{
 for(const error of [new Error('ROLE_CONFLICT'),new DataError('validation','ROLE_CONFLICT'),new Error('unchanged diagnostic text')]){
  h.slots={};h.details.mockRejectedValue(error);const render=()=>view('preview-error',()=>RoleEditor({business:false,record:role,actorId:user.id,onClose:vi.fn(),onSaved:vi.fn()}));await submit(render());
  expect(html(render())).toContain(error.message==='ROLE_CONFLICT'?'操作未完成，请核对当前状态（错误码：ROLE_CONFLICT）':String(error));expect(error.message).toBe(error.message==='ROLE_CONFLICT'?'ROLE_CONFLICT':'unchanged diagnostic text');
 }
 const lifecycle=vi.spyOn(roleAdministration,'lifecycle').mockRejectedValue(new Error('ROLE_CONFLICT')),real=()=>view('real-error',()=>RealRoleEditor({business:false,record:role,onClose:vi.fn(),onSaved:vi.fn()}));await submit(real());expect(html(real())).toContain('操作未完成，请核对当前状态（错误码：ROLE_CONFLICT）');expect(lifecycle).toHaveBeenCalledExactlyOnceWith(role,'enabled');
 h.allowed=false;expect(find<{disabled:boolean}>(real(),'fieldset').props.disabled).toBe(true);
 const render=()=>view('disable',()=>RoleDisableImpact({role,actorId:user.id,onClose:vi.fn(),onSaved:vi.fn()}));
 for(const block of [()=>{role.fields.last_administrator=true;},()=>{h.records.work.rows=[fact('work','task','待补录',{role_ref:role.id})];},()=>{h.records.businesses.rows=[fact('businesses','business','enabled',{role_ref:role.id})];},()=>{h.records.work.loading=true;},()=>{h.records.businesses.error='READ_UNKNOWN';},()=>{user.fields.control_plane_permissions='[]';}]){
  block();expect(button(render(),'停用角色').props.disabled).toBe(true);role.fields.last_administrator=false;h.records.work.rows=[];h.records.businesses.rows=[];h.records.work.loading=false;h.records.businesses.error='';user.fields.control_plane_permissions='["role.manage"]';
 }
 expect(h.disable).not.toHaveBeenCalled();h.disable.mockRejectedValue(new Error('ROLE_CONFLICT'));await click(render(),'停用角色');expect(h.disable).toHaveBeenCalledExactlyOnceWith(role,undefined,user.id);expect(html(render())).toContain('操作未完成，请核对当前状态（错误码：ROLE_CONFLICT）');
});

it('localizes preview role displays but retains original filters, permission keys, names and publication confirmation',async()=>{
 const other=fact('platform-roles','other','disabled',{code:'other_code'});h.records['platform-roles'].rows.push(other);
 const render=()=>child('preview',Roles({business:false,actorId:user.id})),before=structuredClone(role);let tree=render();expect(html(tree)).toContain('不实现生产权限判定');expect(html(tree)).toContain('1 位成员 · 启用');expect(html(tree)).toContain(role.name);
 const status=find<Parameters<typeof Select>[0]>(tree,Select,props=>props['aria-label']==='角色状态');expect(elements(status.props.children).map(option=>option.props.value)).toEqual(['','enabled','disabled']);status.props.onChange?.({target:{value:'disabled'}} as ChangeEvent<HTMLSelectElement>);
 expect(elements(render()).filter(element=>element.type==='button'&&String(element.props.className).startsWith('role-choice')).map(element=>element.props.children)).toHaveLength(1);
 find<Parameters<typeof Input>[0]>(render(),Input,props=>props['aria-label']==='搜索角色').props.onChange?.({target:{value:'custom_role'}} as ChangeEvent<HTMLInputElement>);expect(elements(render()).filter(element=>element.type==='button'&&String(element.props.className).startsWith('role-choice'))).toHaveLength(0);
 find<Parameters<typeof Select>[0]>(render(),Select,props=>props['aria-label']==='角色状态').props.onChange?.({target:{value:''}} as ChangeEvent<HTMLSelectElement>);
 find<Parameters<typeof PermissionTreeEditor>[0]>(render(),PermissionTreeEditor).props.onChange('businesses.versions.publish',true);tree=render();expect(html(tree)).toContain('业务版本 · 发布 → 开启');
 find<Parameters<typeof Textarea>[0]>(field(tree,'变更说明'),Textarea).props.onChange?.({target:{value:'Custom reason TEST'}} as ChangeEvent<HTMLTextAreaElement>);check(render(),'已单独复核新增发布权限的影响范围');await click(render(),'预览受影响用户');expect(html(render())).toContain('不会改变业务角色');expect(html(render())).toContain('业务版本 · 发布：关闭 → 开启');
 await click(render(),'保存权限变更');expect(h.configuration).toHaveBeenCalledExactlyOnceWith(role,{'security.view':true,'businesses.versions.publish':true},'Custom reason TEST',undefined,true,user.id);expect(role).toEqual(before);
});

it('keeps preview role assignment commands and user labels intact while explaining per-item errors',async()=>{
 const items=[{roleId:role.id,userId:user.id,status:'ASSIGN_CONFLICT'}];h.assign.mockResolvedValue(items);const render=()=>child('assignment',RoleAssignment({actorId:user.id}));
 await click(render(),'批量赋角色');expect(html(render())).toContain('模拟配置预览，不执行生产权限判定');check(render(),user.name);check(render(),role.name+' · 平台角色');await click(render(),'确认追加分配');
 expect(h.assign).toHaveBeenCalledExactlyOnceWith([role.id],[user.id],undefined,user.id);expect(html(render())).toContain('操作未完成，请核对当前状态（错误码：ASSIGN_CONFLICT）');expect(items[0].status).toBe('ASSIGN_CONFLICT');expect(html(render())).toContain(user.name);
 user.fields.control_plane_permissions='[]';expect(button(render(),'确认追加分配').props.disabled).toBe(true);
});

it('projects real matrix resources and policies only at display while keeping raw status colors and change keys',async()=>{
 const rule={id:uuid(10),role_id:role.id,domain:'platform' as const,resource_type:'organization',action:'read',effect:'deny' as const,scope:'all' as const,environment:'TEST',resource_ids:[],business_id:null,business_version_id:null};
 const matrix={permissions:{'security.view':true},environment:'TEST',readOnly:false,readOnlyReason:'',snapshot:{policy_version:7,policies:[rule]},actions:[{domain:'platform' as const,resource_type:'organization',action:'read'}]},before=structuredClone(matrix);
 vi.spyOn(roleAdministration,'assignments').mockResolvedValue([]);vi.spyOn(roleAdministration,'policyMatrix').mockResolvedValue(matrix);
 const render=()=>view('real',()=>RealRoles({business:false}));render();await settle();let tree=render();expect(html(tree)).toContain(role.id+' · 启用');expect(html(tree)).toContain('矩阵环境：测试环境');expect(html(tree)).toContain('矩阵仅支持当前策略边界内全部资源的范围');
 find<Parameters<typeof PermissionTreeEditor>[0]>(tree,PermissionTreeEditor).props.onChange('security.edit',true);await click(render(),'预览受影响用户');tree=render();expect(html(tree)).toContain('组织与安全 · 编辑 → 开启');expect(html(tree)).toContain('组织 / 读取');expect(html(tree)).toContain('明确拒绝');expect(html(tree)).toContain('测试环境 / 当前策略边界内全部');expect(html(tree)).toContain('不会改变业务角色');expect(find<{rows:unknown[]}>(tree,Table).props.rows).toBe(matrix.snapshot.policies);
 const save=vi.spyOn(roleAdministration,'saveMatrix').mockResolvedValue({policy_version:8,policies:[rule]});find<Parameters<typeof Textarea>[0]>(field(tree,'变更说明'),Textarea).props.onChange?.({target:{value:'Raw matrix reason'}} as ChangeEvent<HTMLTextAreaElement>);expect(button(render(),'保存权限变更').props.disabled).toBe(true);check(render(),'已复核上述明确权限与成员影响范围');click(render(),'保存权限变更');await settle();expect(save).toHaveBeenCalledExactlyOnceWith(role,matrix.snapshot,{'security.edit':true},'Raw matrix reason');expect(matrix).toEqual(before);
 h.records['business-roles'].rows=[{...role,module:'business-roles',status:'disabled'}];expect(html(view('business',()=>RealRoles({business:true})))).toContain('badge tone-muted">停用');
});

function policy(change:Partial<PolicyInput>={}):PolicyInput{return {resource_type:'organization',action:'read',effect:'deny',scope:'all',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null,...change};}
function policyService(initial:PolicyInput[]=[policy()]){
 role.source='api';const catalog:AccessAction[]=[{domain:'platform',resource_type:'organization',action:'read'},{domain:'platform',resource_type:'organization',action:'update'},{domain:'platform',resource_type:'menu_models',action:'access'}];
 const state={version:7,rules:initial,unknown:false};const writes:{expected_version:number;policies:PolicyInput[]}[]=[];
 const stored=()=>state.rules.map((rule,index)=>({...rule,id:uuid(100+index),role_id:role.id,domain:'platform'}));
 const transport=vi.fn<typeof fetch>(async(url,init)=>{
  if(String(url).endsWith('/catalog'))return Response.json({actions:catalog});
  if(String(url).endsWith('/decisions'))return Response.json({...JSON.parse(String(init?.body)),subject_id:user.id,subject_type:'human',decision:'allow',decision_code:'synthetic',reason:'Synthetic decision',policy_version:state.version,trace_id:'synthetic-trace',timestamp:'2026-10-18T00:00:00Z'});
  if(init?.method==='PUT'){const body=JSON.parse(String(init.body));writes.push(body);state.rules=body.policies;state.version++;if(state.unknown)throw new TypeError('synthetic disconnected receipt');}
  return Response.json({policy_version:state.version,policies:stored()});
 });
 const service=new RolePolicyEditorService(new AccessService('/synthetic',transport,accessToken));vi.spyOn(rolePolicyEditor,'load').mockImplementation(record=>service.load(record));vi.spyOn(rolePolicyEditor,'save').mockImplementation((...args)=>service.save(...args));
 const saved=vi.fn(),render=()=>view('granular',()=>GranularRolePolicyEditor({role,onClose:vi.fn(),onSaved:saved}));return {state,writes,saved,render,catalog};
}

it('uses Chinese granular options while submitting the exact complete policies through the actual service',async()=>{
 const base=[policy(),policy({effect:'allow',scope:'explicit_resources',environment:'PROD',resource_ids:[uuid(3)]}),policy({effect:'allow',scope:'organization',environment:'default'}),policy({effect:'allow',scope:'organization_subtree',environment:'Custom_ENV'})],before=structuredClone(base),s=policyService(base);s.render();await settle();let tree=s.render();
 expect(html(tree)).not.toContain('当前主体所有使用服务端所有者事实');expect(html(tree)).toContain('模型菜单 · 当前及后续测试环境模型');
 expect(elements(find<Parameters<typeof Select>[0]>(field(tree,'资源与动作 1'),Select).props.children).map(option=>[option.props.value,html(option)])).toEqual([['/','<option value="/">请选择操作</option>'],['organization/read','<option value="organization/read">组织 / 读取</option>'],['organization/update','<option value="organization/update">组织 / 更新</option>'],['menu_models/access','<option value="menu_models/access">模型菜单 / 访问</option>']]);
 expect(elements(find<Parameters<typeof Select>[0]>(field(tree,'效果 1'),Select).props.children).map(option=>[option.props.value,option.props.children])).toEqual([['allow','允许'],['deny','明确拒绝']]);
 expect(elements(find<Parameters<typeof Select>[0]>(field(tree,'数据范围 1'),Select).props.children).map(option=>[option.props.value,option.props.children])).toEqual([['self_owned','当前主体所有'],['explicit_resources','精确资源 ID'],['organization','有效成员所属组织'],['organization_unit','直接成员部门'],['organization_subtree','成员部门及有效子树'],['all','当前策略边界内全部']]);
 for(const [index,value] of ['TEST','PROD','default','Custom_ENV'].entries())expect(find<Parameters<typeof Input>[0]>(field(tree,'环境 '+(index+1)),Input).props.value).toBe(value);
 select(tree,'资源与动作 2','organization/update');input(s.render(),'环境 4','Custom_Changed');click(s.render(),'预览精确变更');tree=s.render();expect(html(tree)).toContain("保存将替换全部策略。移除拒绝或扩大范围可能增加权限；空列表将移除全部策略。");for(const label of ['保存前策略','保存后策略','测试环境','生产环境','默认环境','Custom_Changed'])expect(html(tree)).toContain(label);
 expect(button(tree,'保存精确策略').props.disabled).toBe(true);click(tree,'保存精确策略');await settle();expect(s.writes).toEqual([]);check(s.render(),'已逐条确认资源、动作、效果、环境与数据范围');tree=s.render();click(tree,'保存精确策略');click(tree,'保存精确策略');await settle();
 const expected=structuredClone(base);expected[1].action='update';expected[3].environment='Custom_Changed';expect(s.writes).toEqual([{expected_version:7,policies:expected}]);expect(s.saved).toHaveBeenCalledOnce();expect(base).toEqual(before);
});

it('keeps a failed write draft locked until explicit reread and isolates a replaced identity',async()=>{
 const s=policyService();s.state.unknown=true;s.render();await settle();check(s.render(),'模型菜单 · 当前及后续测试环境模型');click(s.render(),'预览精确变更');check(s.render(),'已逐条确认资源、动作、效果、环境与数据范围');click(s.render(),'保存精确策略');await settle();
 expect(s.writes).toEqual([{expected_version:7,policies:[policy(),policy({resource_type:'menu_models',action:'access',effect:'allow'})]}]);expect(s.saved).not.toHaveBeenCalled();let tree=s.render();expect(html(tree)).toContain('策略提交结果未知');expect(html(tree)).toContain('草稿仍保留供比较，尚未自动合并或重试');expect(find<{disabled:boolean}>(tree,'fieldset').props.disabled).toBe(true);expect(button(tree,'保存精确策略').props.disabled).toBe(true);click(tree,'保存精确策略');await settle();expect(s.writes).toHaveLength(1);
 expect(button(tree,'重新读取策略').props.disabled).toBe(true);check(tree,'放弃当前草稿并重新读取策略');click(s.render(),'重新读取策略');await settle();tree=s.render();expect(find<{disabled:boolean}>(tree,'fieldset').props.disabled).toBe(false);expect(html(tree)).not.toContain('草稿仍保留供比较');expect(s.writes).toHaveLength(1);
 accessToken.accept('different-synthetic-person',60);expect(html(s.render())).toContain('登录身份已改变；原策略草稿已隔离');expect(s.writes).toHaveLength(1);
});

it('keeps unknown catalog labels raw and displays pure granular errors without rewriting normal diagnostics',async()=>{
 const s=policyService();s.render();await settle();for(const error of [new Error('POLICY_UNKNOWN'),new Error('unchanged diagnostic text')]){
  vi.mocked(rolePolicyEditor.save).mockRejectedValue(error);click(s.render(),'预览精确变更');check(s.render(),'已逐条确认资源、动作、效果、环境与数据范围');click(s.render(),'保存精确策略');await settle();expect(html(s.render())).toContain(error.message==='POLICY_UNKNOWN'?'操作未完成，请核对当前状态（错误码：POLICY_UNKNOWN）':String(error));expect(s.writes).toHaveLength(0);check(s.render(),'放弃当前草稿并重新读取策略');click(s.render(),'重新读取策略');await settle();
 }
 const load=vi.mocked(rolePolicyEditor.load),review=await load(role);load.mockResolvedValue({...review,snapshot:{...review.snapshot,policies:[{...review.snapshot.policies[0],resource_type:'constructor',action:'__proto__',environment:'TEST_custom'}]}});check(s.render(),'放弃当前草稿并重新读取策略');click(s.render(),'重新读取策略');await settle();const tree=s.render();expect(html(tree)).toContain('constructor / __proto__ · 目录中已不可用');expect(find<Parameters<typeof Select>[0]>(field(tree,'资源与动作 1'),Select).props.value).toBe('constructor/__proto__');expect(find<Parameters<typeof Input>[0]>(field(tree,'环境 1'),Input).props.value).toBe('TEST_custom');expect(s.writes).toHaveLength(0);
});

function presetRole(){Object.assign(role,{source:'api',name:'Access Control Administrator',description:'Explicit bounded access administration; no Business authority',fields:{...role.fields,code:'platform_access_administrator'}});return role;}
// Synthetic model suffix only; no installed role or account identifiers.
it.each([
 ['local-model-key-00000002-admin','Local exact TEST model Key and test','Approved four actions on one TEST model for one Human. No provider runtime, budget, egress or other credential authority.','本地指定模型密钥与测试权限（测试环境）','已批准一名人员对一个测试环境模型执行四项操作；不包含供应商运行、预算、数据出站或其他凭据权限。'],
 ['installation_super_admin','部署超级管理员','All known functions in this installation; DENY, Owner and execution safety remain mandatory.','部署超级管理员','本部署中的全部已知功能；仍须遵守明确拒绝、所有者约束及执行安全规则。'],
])('localizes the remaining %s preset across catalog, search and editors while preserving lifecycle requests',async(code,name,description,zhName,zhDescription)=>{
 Object.assign(role,{source:'api',name,description,fields:{...role.fields,code}});const before=structuredClone(role);
 vi.spyOn(roleAdministration,'assignments').mockResolvedValue([]);vi.spyOn(roleAdministration,'policyMatrix').mockResolvedValue({permissions:{},readOnly:true,readOnlyReason:'',snapshot:{policy_version:1,policies:[]},actions:[],environment:'TEST'});
 const render=()=>view('remaining-catalog',()=>RealRoles({business:false}));render();await settle();
 const markup=html(render());expect(markup).toContain(`<strong>${zhName}</strong>`);expect(markup).toContain(`<h2>${zhName}</h2>`);expect(markup).toContain(zhDescription);expect(markup).not.toContain(description);
 for(const query of [zhName,name,code,'absent-role']){
  find<Parameters<typeof Input>[0]>(render(),Input,props=>props['aria-label']==='搜索角色').props.onChange?.({target:{value:query}} as ChangeEvent<HTMLInputElement>);
  expect(elements(render()).filter(item=>item.type==='button'&&String(item.props.className).startsWith('role-choice'))).toHaveLength(query==='absent-role'?0:1);
 }
 const lifecycle=vi.spyOn(roleAdministration,'lifecycle').mockResolvedValue(role),editor=view('remaining-editor',()=>RealRoleEditor({business:false,record:role,onClose:vi.fn(),onSaved:vi.fn()}));
 expect(find<Parameters<typeof Input>[0]>(field(editor,'角色名称'),Input).props).toMatchObject({readOnly:true,value:zhName});
 expect(find<Parameters<typeof Textarea>[0]>(field(editor,'职责说明'),Textarea).props).toMatchObject({readOnly:true,value:zhDescription});
 expect(find<Parameters<typeof Input>[0]>(field(editor,'稳定角色编码'),Input).props.value).toBe(code);
 await submit(editor);expect(lifecycle).toHaveBeenCalledExactlyOnceWith(role,'enabled');
 const s=policyService();s.render();await settle();expect(html(s.render())).toContain(`<p>${zhName} · ${role.id} · 策略版本 7</p>`);expect(s.writes).toEqual([]);expect(role).toEqual(before);
});
it('shows preset labels in the real catalog and details while searching Chinese, original names and exact codes',async()=>{
 presetRole();const before=structuredClone(role);vi.spyOn(roleAdministration,'assignments').mockResolvedValue([]);vi.spyOn(roleAdministration,'policyMatrix').mockResolvedValue({permissions:{},readOnly:true,readOnlyReason:'',snapshot:{policy_version:1,policies:[]},actions:[],environment:'TEST'});
 const render=()=>view('localized-catalog',()=>RealRoles({business:false}));render();await settle();
 const markup=html(render());expect(markup).toContain('<strong>访问控制管理员</strong>');expect(markup).toContain('<h2>访问控制管理员</h2>');expect(markup).toContain('明确范围内的访问权限管理；不包含业务办理权限。');expect(markup).not.toContain(role.name);expect(markup).not.toContain(role.description);
 for(const query of ['访问控制管理员',role.name,String(role.fields.code),'absent-role']){
  find<Parameters<typeof Input>[0]>(render(),Input,props=>props['aria-label']==='搜索角色').props.onChange?.({target:{value:query}} as ChangeEvent<HTMLInputElement>);
  expect(elements(render()).filter(item=>item.type==='button'&&String(item.props.className).startsWith('role-choice'))).toHaveLength(query==='absent-role'?0:1);
 }
 expect(role).toEqual(before);
});
it('localizes read-only editor and granular headings without changing the role or lifecycle payload',async()=>{
 presetRole();const before=structuredClone(role),lifecycle=vi.spyOn(roleAdministration,'lifecycle').mockResolvedValue(role);
 const tree=view('localized-editor',()=>RealRoleEditor({business:false,record:role,onClose:vi.fn(),onSaved:vi.fn()}));
 expect(find<Parameters<typeof Input>[0]>(field(tree,'角色名称'),Input).props).toMatchObject({readOnly:true,value:'访问控制管理员'});
 expect(find<Parameters<typeof Textarea>[0]>(field(tree,'职责说明'),Textarea).props).toMatchObject({readOnly:true,value:'明确范围内的访问权限管理；不包含业务办理权限。'});
 expect(find<Parameters<typeof Input>[0]>(field(tree,'稳定角色编码'),Input).props.value).toBe(role.fields.code);await submit(tree);expect(lifecycle).toHaveBeenCalledExactlyOnceWith(role,'enabled');
 const s=policyService();s.render();await settle();expect(html(s.render())).toContain('访问控制管理员 · '+role.id);expect(s.writes).toEqual([]);expect(role).toEqual(before);
});
it('assigns the original business role to the selected people and keeps the role unchanged',async()=>{
 presetRole();role.module='business-roles';role.name='批量业务角色';const before=structuredClone(role);
 const person:PersonItem={platform_user_id:user.id,name:'批量成员',username:'batch-user',phone:null,email:null,status:'enabled',created_at:'2026-10-18T00:00:00Z',organizations:[]};
 vi.spyOn(platform,'modeFor').mockReturnValue('api');vi.spyOn(platform,'list').mockImplementation(async module=>module==='business-roles'?[role]:[]);
 vi.spyOn(securityDirectory,'people').mockResolvedValue({items:[person],total:1,limit:100,offset:0});vi.spyOn(access,'decide').mockResolvedValue({decision:'allow'} as Awaited<ReturnType<typeof access.decide>>);
 const assign=vi.spyOn(roleAdministration,'assign').mockResolvedValue([{roleId:role.id,userId:user.id,status:'assigned'}]),render=()=>view('localized-assignment',()=>RealRoleAssignment({onSaved:vi.fn()}));
 render();await settle();click(render(),'批量赋角色');await settle();checkLeaf(render(),'批量成员');check(render(),'批量业务角色');await click(render(),'确认追加分配');await settle();
 expect(assign).toHaveBeenCalledExactlyOnceWith(role,[user.id]);expect(html(render())).toContain('批量业务角色');expect(role).toEqual(before);
});

it.each([{stored:'登录成员甲',labels:true},{stored:null,labels:true},{stored:null,labels:false}])('labels the original assignment candidates without changing submitted IDs %j',async({stored,labels:hasLabels})=>{
 const expected=stored??(hasLabels?'登录成员甲':'账号不可用 · '+user.id.slice(0,8));
 presetRole();role.module='business-roles';role.name='批量业务角色';const before=structuredClone(user);
 const person:PersonItem={platform_user_id:user.id,name:stored,username:'batch-user',phone:null,email:null,status:'enabled',created_at:'2026-10-18T00:00:00Z',organizations:[]};
 h.names=hasLabels?new Map([[user.id,{platform_user_id:user.id,status:'available',username:'登录成员甲'}]]):new Map();
 vi.spyOn(platform,'modeFor').mockReturnValue('api');vi.spyOn(platform,'list').mockImplementation(async module=>module==='business-roles'?[role]:[]);
 vi.spyOn(securityDirectory,'people').mockResolvedValue({items:[person],total:1,limit:100,offset:0});vi.spyOn(access,'decide').mockResolvedValue({decision:'allow'} as Awaited<ReturnType<typeof access.decide>>);
 const assign=vi.spyOn(roleAdministration,'assign').mockResolvedValue([{roleId:role.id,userId:user.id,status:'assigned'}]);
 const render=()=>view('account-assignment',()=>RealRoleAssignment({}));render();await settle();
 expect(h.labels.mock.calls.every(([ids,enabled])=>!enabled&&ids.length===0)).toBe(true);
 click(render(),'批量赋角色');await settle();let tree=render();
 expect(h.labels).toHaveBeenLastCalledWith([user.id],true);
 const candidates=elements(withTree(tree)).filter(element=>element.type==='input'&&element.props['aria-label']===expected);
 expect(candidates).toHaveLength(1);expect(candidates[0].props.disabled).toBe(false);expect(html(withTree(tree))).toContain(user.id);
 checkLeaf(tree,expected);check(render(),'批量业务角色');await click(render(),'确认追加分配');await settle();tree=render();
 expect(assign).toHaveBeenCalledExactlyOnceWith(role,[user.id]);expect(html(tree)).toContain(expected);expect(html(tree)).toContain(user.id);
 expect(user).toEqual(before);expect(h.labels.mock.calls.flatMap(([ids])=>ids)).not.toContain(role.id);
});
it('lists only business roles, searches the loaded directory client-side and selects all enabled results',async()=>{
 presetRole();role.module='business-roles';role.name='批量业务角色';
 const enabled={platform_user_id:user.id,name:'成员甲',username:'u-one',phone:null,email:null,status:'enabled' as const,created_at:'2026-10-18T00:00:00Z',organizations:[]};
 const disabled={...enabled,platform_user_id:uuid(3),name:'成员乙',status:'disabled' as const};
 const list=vi.spyOn(platform,'list').mockResolvedValue([role]),people=vi.spyOn(securityDirectory,'people').mockResolvedValue({items:[enabled,disabled],total:2,limit:100,offset:0});
 vi.spyOn(platform,'modeFor').mockReturnValue('api');vi.spyOn(access,'decide').mockResolvedValue({decision:'allow'} as Awaited<ReturnType<typeof access.decide>>);
 const render=()=>view('role-search',()=>RealRoleAssignment({}));render();await settle();click(render(),'批量赋角色');await settle();let tree=render();
 expect(list).not.toHaveBeenCalledWith('platform-roles');expect(html(tree)).not.toContain('平台角色');
 cardClick(tree,'选择人员','全选');tree=render();
 expect(leaf(tree,'成员甲').checked).toBe(true);
 const off=leaf(tree,'成员乙');expect(off.disabled).toBe(true);expect(off.checked).toBe(false);
 cardClick(tree,'选择角色','全选');tree=render();
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox,props=>props.label==='批量业务角色').props.checked).toBe(true);
 cardClick(tree,'选择人员','全不选');cardClick(tree,'选择角色','全不选');tree=render();
 expect(leaf(tree,'成员甲').checked).toBe(false);
 expect(find<Parameters<typeof Checkbox>[0]>(tree,Checkbox,props=>props.label==='批量业务角色').props.checked).toBe(false);
 const search=elements(tree).find(element=>element.type===Input&&element.props['aria-label']==='搜索姓名、账号或部门')!;
 const loads=people.mock.calls.length;(search.props.onChange as (event:unknown)=>void)({target:{value:'成员乙'}});tree=render();
 expect(people).toHaveBeenCalledTimes(loads);expect(() => leaf(tree,'成员甲')).toThrow();expect(leaf(tree,'成员乙').disabled).toBe(true);
});

it('select-all chooses only enabled people and roles the actor may assign',async()=>{
 presetRole();role.module='business-roles';role.name='可分配角色';
 const denied={...role,id:uuid(8),name:'无权角色',fields:{...role.fields,code:'denied_role'}};
 const disabledRole={...role,id:uuid(9),name:'停用角色',status:'disabled',fields:{...role.fields,code:'off_role'}};
 const members:PersonItem[]=[
  {platform_user_id:user.id,name:'成员甲',username:'u-one',phone:null,email:null,status:'enabled',created_at:'2026-10-18T00:00:00Z',organizations:[]},
  {platform_user_id:uuid(3),name:'成员乙',username:'u-two',phone:null,email:null,status:'disabled',created_at:'2026-10-18T00:00:00Z',organizations:[]},
 ];
 vi.spyOn(platform,'modeFor').mockReturnValue('api');vi.spyOn(platform,'list').mockResolvedValue([role,denied,disabledRole]);
 vi.spyOn(securityDirectory,'people').mockResolvedValue({items:members,total:2,limit:100,offset:0});
 vi.spyOn(access,'decide').mockImplementation(async request=>({decision:request.resource_id===role.id?'allow':'deny'} as Awaited<ReturnType<typeof access.decide>>));
 const render=()=>view('select-all-gate',()=>RealRoleAssignment({}));render();await settle();click(render(),'批量赋角色');await settle();let tree=render();
 cardClick(tree,'选择人员','全选');cardClick(tree,'选择角色','全选');tree=render();
 const box=(label:string)=>label.startsWith('成员')?leaf(tree,label):find<Parameters<typeof Checkbox>[0]>(tree,Checkbox,props=>props.label===label).props;
 expect(box('成员甲').checked).toBe(true);
 expect(box('成员乙').disabled).toBe(true);expect(box('成员乙').checked).toBe(false);
 expect(box('可分配角色').checked).toBe(true);
 expect(box('无权角色').checked).toBe(false);
 expect(box('停用角色').checked).toBe(false);
 cardClick(tree,'选择人员','全不选');cardClick(tree,'选择角色','全不选');tree=render();
 expect(box('成员甲').checked).toBe(false);expect(box('可分配角色').checked).toBe(false);
});
it.each([false,true])('labels only active role members in the displayed scope (business=%s)',async business=>{
 const member={id:uuid(90),role_kind:business?'business' as const:'platform' as const,platform_user_id:user.id,role_id:role.id,status:'active' as const,created_at:'2026-10-18T00:00:00Z',updated_at:'2026-10-18T00:00:00Z',revoked_at:null};
 if(business){role={...role,module:'business-roles'};h.records['business-roles'].rows=[role];}
 h.names.set(user.id,{platform_user_id:user.id,status:'available',username:'已授权登录成员'});
 vi.spyOn(roleAdministration,'assignments').mockResolvedValue([member,{...member,id:uuid(91),platform_user_id:uuid(3),status:'disabled'}]);
 vi.spyOn(roleAdministration,'policyMatrix').mockResolvedValue({permissions:{},readOnly:true,readOnlyReason:'',snapshot:{policy_version:1,policies:[]},actions:[],environment:'TEST'});
 const render=()=>view('account-members',()=>RealRoles({business}));render();await settle();
 if(!business){expect(h.labels.mock.calls.every(([ids,enabled])=>!enabled&&ids.length===0)).toBe(true);click(render(),'预览受影响用户');}
 const tree=render();expect(h.labels).toHaveBeenLastCalledWith([user.id],true);expect(html(tree)).toContain('已授权登录成员');expect(html(tree)).toContain(user.id);
 expect(h.labels.mock.calls.flatMap(([ids])=>ids)).not.toContain(uuid(3));
 h.names.clear();expect(html(render())).toContain('账号不可用 · '+user.id.slice(0,8));
});
