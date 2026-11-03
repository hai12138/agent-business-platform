import { Children, isValidElement, type ChangeEvent, type FormEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import { DataError, type Module, type RecordModel } from '../data/contracts';
import { projectSecurityOverview } from '../data/security-overview';
import { platform } from '../data/service';
import { Button, Checkbox, Field, Input, Select, Table } from '../ui/components';
import { IdentityBindings, Organizations, UserDetail, Users } from './Security';
import { UserProfileEditor } from './UserProfileEditor';
import { ApiOperations } from './ApiOperations';

const h=vi.hoisted(()=>({capture:false,cursor:0,scope:'',slots:{} as Record<string,unknown[]>,records:{} as Record<string,{rows:RecordModel[];loading:boolean;error:string;reload:()=>void}>,overview:undefined as unknown,reload:vi.fn(),save:vi.fn(),bind:vi.fn()}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);const slots=h.slots[h.scope]??(h.slots[h.scope]=[]),index=h.cursor++;
  if(!(index in slots))slots[index]=typeof initial==='function'?initial():initial;
  return [slots[index],(value:unknown)=>{slots[index]=typeof value==='function'?value(slots[index]):value;}];
 },useMemo:(factory:()=>unknown,deps:unknown[])=>h.capture?factory():actual.useMemo(factory,deps),useEffect:(effect:()=>void,deps:unknown[])=>{if(!h.capture)actual.useEffect(effect,deps);},
 useSyncExternalStore:(subscribe:()=>()=>void,snapshot:()=>unknown,server:()=>unknown)=>h.capture?h.overview:actual.useSyncExternalStore(subscribe,snapshot,server)};
});
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>h.records[module]??{rows:[],loading:false,error:'',reload:h.reload}}));
vi.mock('../data/user-profile',()=>({saveUserProfile:h.save}));
vi.mock('../data/admin',()=>({bindVerifiedIdentity:h.bind}));
vi.mock('./SecurityActions',()=>({ImportUsers:()=>null,RoleAssignment:()=>null}));
vi.mock('./OrganizationImport',()=>({OrganizationImport:()=>null}));
const fact=(module:Module,id:string,name:string,status:string,fields:RecordModel['fields']={}):RecordModel=>({module,id,name,status,fields,description:'自定义说明（虚构）',revision:2,updatedAt:'2026-10-18T00:00:00Z',source:'mock',links:[]});
let facts:RecordModel[],user:RecordModel,binding:RecordModel;
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw new Error('Expected actual component was not rendered');return found as ReactElement<T>;}
function view(scope:string,render:()=>ReactNode){h.capture=true;h.scope=scope;h.cursor=0;try{return render();}finally{h.capture=false;}}
const html=(node:ReactNode)=>renderToStaticMarkup(node);
const field=(tree:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(tree,Field,props=>props.label===label).props.children;
function input(tree:ReactNode,label:string,value:string){find<Parameters<typeof Input>[0]>(field(tree,label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);}
function select(tree:ReactNode,label:string,value:string){find<Parameters<typeof Select>[0]>(field(tree,label),Select).props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);}
const form=(tree:ReactNode)=>find<{onSubmit:(event:FormEvent<HTMLFormElement>)=>Promise<void>}>(tree,'form');
const submit=(tree:ReactNode)=>form(tree).props.onSubmit({preventDefault:vi.fn()} as unknown as FormEvent<HTMLFormElement>);
const button=(tree:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(tree,Button,props=>props.children===label);
function overview(error=''){h.overview={view:projectSecurityOverview(facts),loading:false,error};}
beforeEach(()=>{
 vi.restoreAllMocks();h.capture=false;h.cursor=0;h.slots={};h.records={};h.reload.mockReset();h.save.mockReset().mockResolvedValue(undefined);h.bind.mockReset().mockResolvedValue(undefined);
 user=fact('users','human-id','Agent User（虚构）','enabled',{principal_kind:'human',username:'HumanAlias',phone:'13800001111',email:'human@example.test',department:'Human Department（虚构）',control_plane_permissions:'["role.manage"]'});
 binding=fact('bindings','binding-id','Identity Record（虚构）','pending',{platform_user_id:user.id,identity_provider_id:'provider-id',issuer:'https://issuer.example.test/TEST',subject:'Subject/Agent',verification:'verified',enterprise_verified:true,identity_verified:true,candidate_ids:'["human-id"]',principal_kind:'human'});
 facts=[user,fact('users','disabled-id','Disabled User（虚构）','disabled',{principal_kind:'human',phone:'13900002222'}),fact('organizations','org-id','Business Organization（虚构）','enabled'),fact('units','unit-id','Human Department（虚构）','enabled',{organization_id:'org-id',parent_id:'',code:'TEST_CODE'}),fact('units','old-unit','Old Department（虚构）','disabled',{organization_id:'org-id',parent_id:'unit-id',code:'OLD_CODE'}),fact('memberships','member-id','Membership（虚构）','active',{platform_user_id:user.id,organization_unit_id:'unit-id',is_primary:true,source_system:'CUSTOM_SOURCE'}),fact('business-roles','business-role','Business Role（虚构）','enabled',{member_ids:'["human-id"]'}),fact('platform-roles','platform-role','Platform Role（虚构）','enabled',{member_ids:'["human-id"]'}),fact('providers','provider-id','Identity Provider（虚构）','enabled'),binding,fact('audit','audit-id','Pending Record（虚构）','pending',{event:'identity.custom'})];
 for(const module of new Set(facts.map(row=>row.module)))h.records[module]={rows:facts.filter(row=>row.module===module),loading:false,error:'',reload:h.reload};overview();
});

it('localizes security overviews without changing raw filters, names, sources or masked personal data',()=>{
 const before=structuredClone(facts),render=()=>view('users',()=>Users({actorId:user.id}));let tree=render(),markup=html(tree);
 expect(markup).toContain('管理平台用户、组织、平台角色、业务角色、身份映射与审计。');expect(markup).toContain('人员平台主体');expect(markup).toContain('· 待处理');
 for(const text of [user.name,'Human Department（虚构）','Business Role（虚构）','Platform Role（虚构）','Identity Provider（虚构）','Pending Record（虚构）','138****1111'])expect(markup).toContain(text);expect(markup).not.toContain('13800001111');
 const status=find<Parameters<typeof Select>[0]>(tree,Select,props=>props['aria-label']==='用户状态');expect(elements(status.props.children).map(option=>option.props.value)).toEqual(['','enabled','disabled']);
 status.props.onChange?.({target:{value:'disabled'}} as ChangeEvent<HTMLSelectElement>);tree=render();expect(find<{rows:{user:RecordModel}[]}>(tree,Table).props.rows.map(row=>row.user.id)).toEqual(['disabled-id']);expect(html(tree)).toContain('badge tone-muted">停用');
 tree=view('organizations',()=>Organizations({actorId:user.id}));markup=html(tree);expect(markup).toContain('外部来源字段以权威来源为准，业务角色独立分配。');expect(markup).not.toContain('组织维护成员事实，业务角色独立分配');expect(markup).toContain('<small>停用</small>');expect(markup).toContain('TEST_CODE');expect(markup).toContain('CUSTOM_SOURCE');expect(facts).toEqual(before);
});

it('keeps identity evidence and lower-case status colors independent of translated labels',async()=>{
 const render=()=>view('binding',()=>IdentityBindings()),before=structuredClone(facts);let tree=render();const markup=html(tree);
 expect(markup).toContain("核对外部身份与平台人员的对应关系。");expect(markup).toContain('服务身份独立管理，不转换为人员');expect(markup).toContain('human-id · 人员');expect(markup).toContain(String(binding.fields.issuer));expect(markup).toContain(String(binding.fields.subject));
 for(const [raw,label,tone] of [['pending','待处理','blue'],['unmapped','待映射','blue'],['conflict','冲突','blue'],['active','有效','green'],['Draft','草稿','amber'],['Frozen','已冻结','blue'],['Published','已发布','green'],['constructor','constructor','blue'],['__proto__','__proto__','blue']]){binding.status=raw;expect(html(render())).toContain('badge tone-'+tone+'">'+label);}
 binding.status='pending';expect(button(render(),'确认绑定到平台用户').props.disabled).toBe(false);
 for(const patch of [{verification:'unverified'},{enterprise_verified:false},{identity_verified:false},{candidate_ids:'["human-id","disabled-id"]'},{principal_kind:'service'}]){const original={...binding.fields};Object.assign(binding.fields,patch);expect(button(render(),'确认绑定到平台用户').props.disabled).toBe(true);binding.fields=original;}
 user.fields.principal_kind='service';expect(html(render())).toContain('human-id · 服务身份');expect(button(render(),'确认绑定到平台用户').props.disabled).toBe(true);user.fields.principal_kind='human';user.status='disabled';expect(button(render(),'确认绑定到平台用户').props.disabled).toBe(true);user.status='enabled';
 expect(h.bind).not.toHaveBeenCalled();tree=render();await button(tree,'确认绑定到平台用户').props.onClick?.({} as never);expect(h.bind).toHaveBeenCalledExactlyOnceWith(binding,user.id);expect(h.bind.mock.calls[0][0]).toBe(binding);expect(h.reload).toHaveBeenCalledOnce();expect(facts).toEqual(before);
});

it('preserves stable user and binding facts in the detail and explains opaque read failures only at display',()=>{
 const tree=view('detail',()=>UserDetail({id:user.id,actorId:user.id})),markup=html(tree);expect(markup).toContain('平台用户 · human-id');expect(markup).toContain('人员 · 稳定平台主体');expect(markup).toContain('HumanAlias');expect(markup).toContain('https://issuer.example.test/TEST');expect(markup).toContain('Subject/Agent');expect(markup).toContain('badge tone-blue">待处理');
 for(const code of ['SOURCE_CHANGED','DataError: SOURCE_CHANGED','Error: unchanged diagnostic text']){
  h.records.users.error=code;h.overview={view:null,loading:false,error:code};
  const expected=code.startsWith('Error: unchanged')?code:'操作未完成，请核对当前状态（错误码：SOURCE_CHANGED）';
  expect(html(view('error-detail',()=>UserDetail({id:user.id})))).toContain(expected);expect(html(view('error-users',()=>Users()))).toContain(expected);expect(html(view('error-org',()=>Organizations()))).toContain(expected);expect(h.records.users.error).toBe(code);
 }
 expect(h.reload).not.toHaveBeenCalled();
});

it('preserves profile fields, stable IDs, role IDs, actor and independent role-management qualification',async()=>{
 const saved=vi.fn(),props={record:user,actorId:user.id,onClose:vi.fn(),onSaved:saved},render=()=>view('profile',()=>UserProfileEditor(props));let tree=render();
 expect(find<Parameters<typeof Input>[0]>(field(tree,'平台用户 ID'),Input).props).toMatchObject({readOnly:true,value:'human-id'});
 expect(elements(find<Parameters<typeof Select>[0]>(field(tree,'所属部门'),Select).props.children).map(option=>option.props.value)).toEqual(['','unit-id']);
 input(tree,'姓名','Custom Agent（虚构）');input(render(),'用户名','NewAlias');input(render(),'手机号','13700003333');input(render(),'邮箱','new@example.test');select(render(),'账号状态','disabled');
 find<Parameters<typeof Checkbox>[0]>(field(render(),'业务角色（显式追加）'),Checkbox).props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);select(render(),'平台角色（显式追加）','platform-role');await submit(render());
 expect(h.save).toHaveBeenCalledExactlyOnceWith({name:'Custom Agent（虚构）',username:'NewAlias',phone:'13700003333',email:'new@example.test',unitId:'unit-id',status:'disabled',roleIds:['business-role','platform-role']},user,undefined,user.id);expect(saved).toHaveBeenCalledOnce();expect(user.name).toBe('Agent User（虚构）');
 user.fields.control_plane_permissions='[]';tree=render();expect(html(tree)).toContain('role.manage');expect(find<Parameters<typeof Checkbox>[0]>(field(tree,'业务角色（显式追加）'),Checkbox).props.disabled).toBe(true);expect(find<Parameters<typeof Select>[0]>(field(tree,'平台角色（显式追加）'),Select).props.disabled).toBe(true);
});

it('adds Chinese context to pure profile and binding errors without changing retained error objects or normal messages',async()=>{
 for(const error of [new Error('PROFILE_CONFLICT'),new DataError('validation','PROFILE_CONFLICT'),new Error('unchanged diagnostic text')]){
  h.slots={};h.save.mockRejectedValue(error);const render=()=>view('profile-error',()=>UserProfileEditor({record:user,onClose:vi.fn(),onSaved:vi.fn(),actorId:user.id}));await submit(render());
  expect(html(render())).toContain(error.message==='PROFILE_CONFLICT'?'操作未完成，请核对当前状态（错误码：PROFILE_CONFLICT）':String(error));expect(error.message).toBe(error.message==='PROFILE_CONFLICT'?'PROFILE_CONFLICT':'unchanged diagnostic text');
 }
 h.slots={};const error=new Error('BINDING_CONFLICT');h.bind.mockRejectedValue(error);const render=()=>view('binding-error',()=>IdentityBindings());await button(render(),'确认绑定到平台用户').props.onClick?.({} as never);expect(html(render())).toContain('操作未完成，请核对当前状态（错误码：BINDING_CONFLICT）');expect(error.message).toBe('BINDING_CONFLICT');
});

const apiOptions=[['resolve','解析身份签发方与外部主体'],['create-user','创建平台用户'],['provider','注册身份提供方'],['bind','绑定身份'],['unbind','解绑身份'],['user-enabled','启用平台用户'],['user-disabled','停用平台用户'],['org','创建组织'],['unit','创建组织单元'],['move','移动组织单元'],['org-enabled','启用组织'],['org-disabled','停用组织'],['unit-enabled','启用组织单元'],['unit-disabled','停用组织单元'],['delete','删除无引用叶节点'],['membership','创建成员关系'],['memberships','查询用户成员关系'],['path','查询组织路径'],['ancestors','查询祖先'],['descendants','查询后代'],['external-org','绑定外部组织'],['external-unit','绑定外部组织单元']];
const apiView=()=>view('api',()=>ApiOperations());
it('localizes all API operation labels and field labels while retaining all 22 operation IDs',()=>{
 let tree=apiView();expect(html(tree)).toContain('平台 API · 明确操作');expect(html(tree)).toContain('错误不会回退为模拟成功');
 expect(elements(find<Parameters<typeof Select>[0]>(field(tree,'操作'),Select).props.children).map(option=>[option.props.value,option.props.children])).toEqual(apiOptions);
 for(const [operation,labels] of [['resolve',['身份签发方','外部主体标识']],['unit',['组织 ID','名称','编码','上级组织单元 ID（根节点留空）']],['bind',['平台用户 ID','身份签发方','外部主体标识']],['unbind',['身份绑定 ID']],['membership',['平台用户 ID','组织单元 ID','成员关系类型']],['external-unit',['目标平台 ID','外部来源','外部标识']]] as const){select(tree,'操作',operation);tree=apiView();for(const label of labels)expect(find<Parameters<typeof Field>[0]>(tree,Field,props=>props.label===label)).toBeDefined();}
});

it('sends exact API inputs and protocol JSON while preserving destructive confirmation and reset',async()=>{
 const result={status:'enabled',principal_kind:'human',subject:'Subject/Agent',future_code:'CUSTOM'},create=vi.spyOn(platform,'apiCreate').mockResolvedValue(result as never),lifecycle=vi.spyOn(platform,'apiLifecycle').mockResolvedValue(result as never),move=vi.spyOn(platform,'apiMoveUnit').mockResolvedValue(result as never);
 select(apiView(),'操作','bind');input(apiView(),'平台用户 ID','exact-user-id');input(apiView(),'身份签发方','https://issuer.example.test/TEST');input(apiView(),'外部主体标识','Subject/Agent');await submit(apiView());
 expect(create).toHaveBeenCalledExactlyOnceWith('bindings',{name:'',description:'',fields:{platform_user_id:'exact-user-id',issuer:'https://issuer.example.test/TEST',subject:'Subject/Agent'}});expect(find<{children:string}>(apiView(),'pre').props.children).toBe(JSON.stringify(result,null,2));
 select(apiView(),'操作','membership');input(apiView(),'组织单元 ID','unit-raw');input(apiView(),'成员关系类型','CustomMembership');find<Parameters<typeof Checkbox>[0]>(apiView(),Checkbox,props=>props.label==='主归属').props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);await submit(apiView());
 expect(create).toHaveBeenLastCalledWith('memberships',{name:'',description:'',fields:{platform_user_id:'exact-user-id',organization_unit_id:'unit-raw',membership_type:'CustomMembership',is_primary:true}});
 select(apiView(),'操作','move');input(apiView(),'上级组织单元 ID（根节点留空）','');await submit(apiView());expect(move).toHaveBeenCalledExactlyOnceWith('exact-user-id',null);
 select(apiView(),'操作','user-disabled');expect(button(apiView(),'执行 API 操作').props.disabled).toBe(true);await submit(apiView());expect(lifecycle).not.toHaveBeenCalled();find<Parameters<typeof Checkbox>[0]>(apiView(),Checkbox,props=>props.label==='确认对上述实际平台资源执行操作').props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);await submit(apiView());expect(lifecycle).toHaveBeenCalledExactlyOnceWith('users','exact-user-id','disabled');
 select(apiView(),'操作','unbind');expect(button(apiView(),'执行 API 操作').props.disabled).toBe(true);expect(elements(apiView()).filter(element=>element.type==='pre')).toHaveLength(0);
});

it('explains pure API codes without rewriting ordinary failures or retrying requests',async()=>{
 const resolve=vi.spyOn(platform,'apiResolve');
 for(const error of [new Error('IDENTITY_UNKNOWN'),new Error('unchanged diagnostic text')]){h.slots={};resolve.mockRejectedValue(error);input(apiView(),'身份签发方','issuer-raw');input(apiView(),'外部主体标识','subject-raw');await submit(apiView());expect(html(apiView())).toContain(error.message==='IDENTITY_UNKNOWN'?'操作未完成，请核对当前状态（错误码：IDENTITY_UNKNOWN）':String(error));}
 expect(resolve.mock.calls).toEqual([['issuer-raw','subject-raw'],['issuer-raw','subject-raw']]);
});
