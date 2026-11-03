import {Children,isValidElement,type ReactElement,type ReactNode,type ChangeEvent} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {Button,Checkbox,Field,Input,Select,Table} from '../ui/components';
import {ImportUsers} from './UserImport';
import {OrganizationImport} from './OrganizationImport';
import {RoleImport} from './RoleImport';
import {ImportMapping} from './ImportMapping';
import type {ImportTable} from '../data/import-table';
import type {UserImportRow} from '../data/admin';
import type {OrganizationImportRow} from '../data/organization-import';

const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],allowed:true,read:vi.fn(),users:vi.fn(),organizations:vi.fn(),roles:vi.fn(),commitUsers:vi.fn(),commitOrganizations:vi.fn(),commitRoles:vi.fn(),feedback:vi.fn()}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=value;}];}};});
vi.mock('../data/hooks',()=>({useRecords:(module:string)=>({rows:module==='organizations'?[{id:'org1',name:'TEST Organization（虚构）',status:'enabled'}]:module==='users'?[{id:'u1',source:'mock',module:'users',status:'enabled',fields:{principal_kind:'human',control_plane_permissions:h.allowed?'["role.manage"]':'[]'}}]:[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../data/import-table',async original=>({...await original<typeof import('../data/import-table')>(),readImportTable:h.read}));
vi.mock('../data/import-workspace',async original=>({...await original<typeof import('../data/import-workspace')>(),previewMappedUsers:h.users}));
vi.mock('../data/admin',async original=>({...await original<typeof import('../data/admin')>(),commitUserImport:h.commitUsers}));
vi.mock('../data/organization-import',async original=>({...await original<typeof import('../data/organization-import')>(),previewMappedOrganizations:h.organizations,commitOrganizationImport:h.commitOrganizations}));
vi.mock('../data/role-import',async original=>({...await original<typeof import('../data/role-import')>(),previewRoleImport:h.roles,commitRoleImport:h.commitRoles}));
vi.mock('../data/feedback',()=>({previewFeedback:{show:h.feedback}}));
const html=(node:ReactNode)=>renderToStaticMarkup(node);
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw Error('Expected public component');return found as ReactElement<T>;}
function view(render:()=>ReactNode){h.capture=true;h.cursor=0;try{return render();}finally{h.capture=false;}}
const field=(tree:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(tree,Field,props=>props.label===label).props.children;
const button=(tree:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(tree,Button,props=>html(props.children)===label);
const click=(tree:ReactNode,label:string)=>button(tree,label).props.onClick?.({} as never);
const input=(tree:ReactNode,label:string,value:string)=>find<Parameters<typeof Input>[0]>(field(tree,label),Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);
const confirm=(tree:ReactNode)=>find<Parameters<typeof Checkbox>[0]>(tree,Checkbox).props.onChange?.({target:{checked:true}} as ChangeEvent<HTMLInputElement>);
async function upload(tree:ReactNode,label:string){const file={name:'TEST disabled（虚构）.csv'} as File;await find<Parameters<typeof Input>[0]>(field(tree,label),Input).props.onChange?.({target:{files:[file]}} as unknown as ChangeEvent<HTMLInputElement>);expect(h.read).toHaveBeenLastCalledWith(file);}
let table:ImportTable;
beforeEach(()=>{h.capture=false;h.cursor=0;h.slots=[];h.allowed=true;for(const mock of [h.read,h.users,h.organizations,h.roles,h.commitUsers,h.commitOrganizations,h.commitRoles,h.feedback])mock.mockReset();table={name:'TEST disabled（虚构）.csv',format:'csv',headers:['external_id','name','department','phone','operation','code','parent_code','description','status'],rows:[['external-id','TEST','platform','13812345678','upsert','custom_code','','原职责（虚构）','disabled']],lineNumbers:[2],rowErrors:['']};h.read.mockResolvedValue(table);});

it('keeps uploaded columns, source, user difference values and confirmation inputs intact',async()=>{
 const rows:UserImportRow[]=[{line:2,name:'TEST（虚构）',phone:'13812345678',department:'platform',unitId:'unit2',source:'disabled',externalId:'external-id',operation:'upsert',existingId:'person-id',expectedRevision:4,differences:[{field:'name',before:'platform',after:'TEST',authority:'disabled'}],error:''}];
 const before=structuredClone({rows,table});h.users.mockResolvedValue(rows);h.commitUsers.mockResolvedValue([{line:2,status:'IMPORT_CONFLICT'}]);const saved=vi.fn(),render=()=>view(()=>ImportUsers({onSaved:saved}));
 await upload(render(),'导入文件');input(render(),'外部来源','disabled');let tree=render();const mapping=find<Parameters<typeof ImportMapping>[0]>(tree,ImportMapping).props;
 expect(mapping.table).toBe(table);expect(mapping.value).toEqual(Object.fromEntries(mapping.fields.map(item=>[item.key,item.key])));expect(mapping.fields.find(item=>item.key==='operation')?.label).toContain('新增或更新');
 const mapped=ImportMapping(mapping);for(const option of elements(mapped).filter(element=>element.type==='option'&&element.props.value))expect(option.props.children).toBe(option.props.value);
 await click(tree,'进入导入结果预览');tree=render();expect(h.users).toHaveBeenCalledExactlyOnceWith(table,mapping.value,'disabled');expect(html(tree)).toContain('姓名：platform → TEST（权威：disabled）');expect(find<{rows:unknown[]}>(tree,Table).props.rows).toBe(rows);
 expect(button(tree,'导入 1 条通过记录').props.disabled).toBe(true);expect(h.commitUsers).not.toHaveBeenCalled();confirm(tree);await click(render(),'导入 1 条通过记录');
 expect(h.commitUsers).toHaveBeenCalledExactlyOnceWith(rows);expect(saved).toHaveBeenCalledOnce();expect(html(render())).toContain('导入只更新平台用户与成员关系');expect(html(render())).toContain('操作未完成，请核对当前状态（错误码：IMPORT_CONFLICT）');expect({rows,table}).toEqual(before);
});

it('translates organization field labels while retaining authority, parent codes and original commit parameters',async()=>{
 const rows:OrganizationImportRow[]=[{line:2,code:'custom_code',name:'TEST（虚构）',parentCode:'platform',externalId:'external-id',existingId:'unit-id',expectedRevision:3,action:'update',differences:[{field:'code',before:'disabled',after:'enabled',authority:'TEST'}],error:''}];const before=structuredClone(rows);h.organizations.mockResolvedValue(rows);h.commitOrganizations.mockResolvedValue([{code:'custom_code',status:'arbitrary upstream sentence'}]);const render=()=>view(()=>OrganizationImport({onSaved:vi.fn()}));
 expect(html(render())).toContain('外部明确删除映射为停用');await upload(render(),'组织导入文件');input(render(),'外部来源','TEST');find<Parameters<typeof Select>[0]>(field(render(),'目标企业组织'),Select).props.onChange?.({target:{value:'org1'}} as ChangeEvent<HTMLSelectElement>);
 const mapping=find<Parameters<typeof ImportMapping>[0]>(render(),ImportMapping).props.value;await click(render(),'进入导入结果预览');expect(h.organizations).toHaveBeenCalledExactlyOnceWith(table,mapping,'org1','TEST');expect(html(render())).toContain('编码：disabled → enabled（权威：TEST）');expect(html(render())).toContain('platform');
 expect(button(render(),'导入 1 条通过记录').props.disabled).toBe(true);expect(h.commitOrganizations).not.toHaveBeenCalled();confirm(render());await click(render(),'导入 1 条通过记录');expect(h.commitOrganizations).toHaveBeenCalledExactlyOnceWith(rows,'org1','TEST');expect(html(render())).toContain('arbitrary upstream sentence');expect(rows).toEqual(before);
});

it('shows only valid imported lifecycle labels without translating raw role content or granting access',async()=>{
 const rows=[{name:'Draft（虚构）',code:'custom_code',description:'TEST platform（虚构）',status:'disabled',error:''},{name:'无效角色（虚构）',code:'invalid_code',description:'原说明',status:'Published',error:'INVALID_IMPORT'}];const original=structuredClone(rows);h.roles.mockResolvedValue(rows);h.commitRoles.mockResolvedValue([{code:'custom_code',status:'IMPORT_CONFLICT'}]);const render=()=>view(()=>RoleImport({onSaved:vi.fn()}));
 expect(html(render())).toContain('全局业务角色独立于任何业务');expect(html(render())).toContain('需另行分配用户与绑定业务');await upload(render(),'CSV 文件');await click(render(),'预览字段与差异');
 expect(h.roles.mock.calls[0][0].split('\n')[0]).toBe('"code","name","description","status"');expect(h.roles.mock.calls[0][0]).toContain('disabled');expect(html(render())).toContain('Draft（虚构）');expect(html(render())).toContain('停用');expect(html(render())).toContain('Published');expect(html(render())).toContain('错误码：INVALID_IMPORT');
 expect(button(render(),'确认导入有效角色').props.disabled).toBe(true);expect(h.commitRoles).not.toHaveBeenCalled();confirm(render());expect(button(render(),'确认导入有效角色').props.disabled).toBe(false);await click(render(),'确认导入有效角色');expect(h.commitRoles).toHaveBeenCalledExactlyOnceWith(rows,undefined,'u1');expect(h.feedback).toHaveBeenCalledWith(expect.objectContaining({description:'custom_code：操作未完成，请核对当前状态（错误码：IMPORT_CONFLICT）'}));expect(rows).toEqual(original);
 h.allowed=false;expect(button(render(),'确认导入有效角色').props.disabled).toBe(true);
});

it.each(['IMPORT_DENIED','plain upstream sentence'])('preserves original upload errors while explaining complete code %s',async message=>{
 h.read.mockRejectedValue(new Error(message));for(const [component,label] of [[()=>ImportUsers({onSaved:vi.fn()}),'导入文件'],[()=>OrganizationImport({onSaved:vi.fn()}),'组织导入文件'],[()=>RoleImport({onSaved:vi.fn()}),'CSV 文件']] as const){h.slots=[];const render=()=>view(component);await upload(render(),label);expect(html(render())).toContain(message==='IMPORT_DENIED'?'错误码：IMPORT_DENIED':'Error: plain upstream sentence');}
 expect(h.commitUsers).not.toHaveBeenCalled();expect(h.commitOrganizations).not.toHaveBeenCalled();expect(h.commitRoles).not.toHaveBeenCalled();
});
