import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import type {RecordModel} from '../data/contracts';
import {securityDirectory,type Organization,type OrganizationUnit} from '../data/security-directory';
import {platform} from '../data/service';
import {Button,Checkbox,Field,Input,Select} from '../ui/components';
import {PeopleImport} from './PeopleImport';
import {loadEnabledBusinessRoles,loadEnabledOrganizations,loadOrganizationUnits} from './import-reads';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useEffect:()=>undefined,useSyncExternalStore:(_s:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('./import-reads',()=>({loadEnabledOrganizations:vi.fn(),loadEnabledBusinessRoles:vi.fn(),loadOrganizationUnits:vi.fn()}));
const id='a9000000-0000-4000-8000-000000000001',unitId='a9000000-0000-4000-8000-000000000002',roleId='a9000000-0000-4000-8000-000000000003',personId='a9000000-0000-4000-8000-000000000004',time='2026-10-10T10:00:00Z';
const org:Organization={id,name:'Synthetic Org',code:'SYN',status:'enabled',created_at:time,updated_at:time};
const unit:OrganizationUnit={...org,id:unitId,organization_id:id,parent_id:null,sort_order:0,code:'DEPT01'};
const role:RecordModel={module:'business-roles',id:roleId,name:'业务角色',description:'',status:'enabled',fields:{code:'BR01'},source:'api',revision:1,updatedAt:time,links:[]};
const csv='姓名,登录账号,手机号,邮箱,部门编码,业务角色编码\n张三,zhangsan,13800000000,a@b.com,DEPT01,BR01\n';
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function click(node:ReactNode,label:string){const button=elements(node).find(row=>row.type===Button&&row.props.children===label)!;expect(button).toBeDefined();return (button.props.onClick as ()=>void)();}
function field(node:ReactNode,label:string){const found=elements(node).find(row=>row.type===Field&&row.props.label===label);expect(found).toBeDefined();return found;}
function inputs(node:ReactNode){return elements(node).filter(row=>row.type===Input);}
function check(node:ReactNode,label:string){const box=elements(node).find(row=>row.type===Checkbox&&String(row.props.label).includes(label))!;(box.props.onChange as (event:unknown)=>void)({target:{checked:true}});}
function file(node:ReactNode,name:string,content:string){const input=inputs(node).find(row=>row.props.type==='file')!;(input.props.onChange as (event:unknown)=>void)({target:{files:[new File([content],name,{type:'text/csv'})]}});}
function select(node:ReactNode,label:string,value:string){const found=field(node,label);const control=elements(found).find(row=>row.type===Select)!;(control.props.onChange as (event:unknown)=>void)({target:{value}});}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;vi.clearAllMocks();accessToken.accept('synthetic-import',600);
 vi.mocked(loadEnabledOrganizations).mockResolvedValue([org]);vi.mocked(loadEnabledBusinessRoles).mockResolvedValue([role]);vi.mocked(loadOrganizationUnits).mockResolvedValue([unit]);
 vi.spyOn(platform,'modeFor').mockReturnValue('api');});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
async function openPreview(content=csv){const onClose=vi.fn();const view=()=>{h.cursor=0;return PeopleImport({onClose});};file(view(),'people.csv',content);await flush();await flush();return {view,onClose};}
function password(node:ReactNode,pw='InitPass1!',confirm='InitPass1!'){const fields=inputs(node).filter(row=>row.props.type==='password');(fields[0].props.onChange as (e:unknown)=>void)({target:{value:pw}});(fields[1].props.onChange as (e:unknown)=>void)({target:{value:confirm}});}
it('downloads a UTF-8 BOM template with the fixed headers and example row',()=>{
 const blobs:Blob[]=[];const createObjectURL=vi.fn((blob:Blob)=>{blobs.push(blob);return 'blob:template';});
 vi.stubGlobal('URL',{...URL,createObjectURL,revokeObjectURL:vi.fn()});
 const anchor={href:'',download:'',click:vi.fn()};vi.stubGlobal('document',{createElement:()=>anchor});
 const node=PeopleImport({onClose:vi.fn()});click(node,'下载模板');
 expect(createObjectURL).toHaveBeenCalledOnce();
 const blob=blobs[0];expect(anchor.download).toBe('人员导入模板.csv');
 return blob.arrayBuffer().then(async bytes=>{expect([...new Uint8Array(bytes).slice(0,3)]).toEqual([0xEF,0xBB,0xBF]);const text=await blob.text();expect(text).toContain('姓名,登录账号,手机号,邮箱,部门编码,业务角色编码');expect(text).toContain('zhangsan');expect(text).toContain('BR001;BR002');});
});
it('rejects a file missing a required header with a clear error',async()=>{
 const {view}=await openPreview('姓名,登录账号\n张三,zhangsan\n');
 expect(renderToStaticMarkup(view())).toContain('缺少必需列');expect(renderToStaticMarkup(view())).toContain('手机号');
});
it('previews per-row validation: duplicates, unknown dept and role codes',async()=>{
 const content='姓名,登录账号,手机号,部门编码,业务角色编码\n张三,zhangsan,13800000000,NOPE,BR01\n李四,zhangsan,13900000000,DEPT01,NOPE\n王五,wangwu,13800000000,DEPT01,BR01\n';
 const {view}=await openPreview(content);select(view(),'目标组织',id);await flush();
 const html=renderToStaticMarkup(view());expect(html).toContain('部门编码不存在：NOPE');expect(html).toContain('业务角色编码不存在：NOPE');expect(html).toContain('登录账号与第 2 行重复');expect(html).toContain('手机号与第 2 行重复');expect(html).toContain('可导入');
});
it('commits rows in order person then membership then role, and clears the password',async()=>{
 const calls:string[]=[];
 vi.spyOn(securityDirectory,'createPerson').mockImplementation(async()=>{calls.push('person');return {platform_user_id:personId,username:'zhangsan',binding_id:'b1'};});
 vi.spyOn(platform,'apiCreate').mockImplementation(async()=>{calls.push('membership');return {} as never;});
 vi.spyOn(platform.http,'assignRole').mockImplementation(async()=>{calls.push('role');return {} as never;});
 const {view,onClose}=await openPreview();select(view(),'目标组织',id);await flush();password(view());check(view(),'我确认导入');await click(view(),'开始导入');await flush();
 expect(calls).toEqual(['person','membership','role']);
 const html=renderToStaticMarkup(view());expect(html).toContain('导入处理结果');expect(html).toContain('成功');
 const pw=inputs(view()).filter(row=>row.props.type==='password');expect(pw.every(row=>row.props.value==='')).toBe(true);
 click(view(),'完成');expect(onClose).toHaveBeenCalled();
});
it('marks a conflict row failed, continues, and stops remaining rows on an uncertain outcome',async()=>{
 const content='姓名,登录账号,手机号\n张三,zhangsan,13800000000\n李四,lisi,13900000000\n王五,wangwu,13700000000\n';
 let count=0;
 vi.spyOn(securityDirectory,'createPerson').mockImplementation(async input=>{count++;if(count===1)throw new HttpResponseError(409,'conflict','x','account_username_exists');if(count===2)throw new DataError('network','连接失败');return {platform_user_id:personId,username:String(input.username),binding_id:'b'};});
 const {view}=await openPreview(content);password(view());check(view(),'我确认导入');await click(view(),'开始导入');await flush();
 expect(count).toBe(2);
 const html=renderToStaticMarkup(view());expect(html).toContain('该登录账号已存在');expect(html).toContain('待核实');expect(html).toContain('未尝试');
});
it('reports a created person with a failed role as partial without rollback',async()=>{
 vi.spyOn(securityDirectory,'createPerson').mockResolvedValue({platform_user_id:personId,username:'zhangsan',binding_id:'b'});
 vi.spyOn(platform,'apiCreate').mockResolvedValue({} as never);
 vi.spyOn(platform.http,'assignRole').mockRejectedValue(new HttpResponseError(403,'permission','服务请求失败（403）'));
 const {view}=await openPreview();select(view(),'目标组织',id);await flush();password(view());check(view(),'我确认导入');await click(view(),'开始导入');await flush();
 const html=renderToStaticMarkup(view());expect(html).toContain('部分完成');expect(html).toContain('角色 BR01 未完成');
});
it('blocks commit until the password is valid and confirmed',async()=>{
 const create=vi.spyOn(securityDirectory,'createPerson');
 const {view}=await openPreview();check(view(),'我确认导入');await click(view(),'开始导入');await flush();
 expect(create).not.toHaveBeenCalled();expect(renderToStaticMarkup(view())).toContain('密码须为');
});
