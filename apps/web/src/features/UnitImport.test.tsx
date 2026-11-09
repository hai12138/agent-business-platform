import {Children,isValidElement,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {securityDirectory,type Organization,type OrganizationUnit} from '../data/security-directory';
import {Button,Checkbox,Input} from '../ui/components';
import {UnitImport} from './UnitImport';
import {loadOrganizationUnits} from './import-reads';

const h=vi.hoisted(()=>({slots:[] as unknown[],cursor:0}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),useState:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(v:unknown)=>{h.slots[i]=typeof v==='function'?v(h.slots[i]):v;}];},useRef:(initial:unknown)=>{const i=h.cursor++;if(!(i in h.slots))h.slots[i]={current:initial};return h.slots[i];},useCallback:(fn:unknown)=>fn,useEffect:()=>undefined,useSyncExternalStore:(_s:unknown,snapshot:()=>unknown)=>snapshot()}));
vi.mock('./import-reads',()=>({loadOrganizationUnits:vi.fn(),loadEnabledOrganizations:vi.fn(),loadEnabledBusinessRoles:vi.fn()}));
const orgId='a9000000-0000-4000-8000-000000000001',unitId='a9000000-0000-4000-8000-000000000002',createdId='a9000000-0000-4000-8000-000000000009',time='2026-10-10T10:00:00Z';
const org:Organization={id:orgId,name:'Synthetic Org',code:'SYN',status:'enabled',created_at:time,updated_at:time};
const existing:OrganizationUnit={...org,id:unitId,organization_id:orgId,parent_id:null,sort_order:0,code:'OLD01'};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.footer as ReactNode),...elements(child.props.actions as ReactNode)]:[]);}
function click(node:ReactNode,label:string){const button=elements(node).find(row=>row.type===Button&&row.props.children===label)!;expect(button).toBeDefined();return (button.props.onClick as ()=>void)();}
function inputs(node:ReactNode){return elements(node).filter(row=>row.type===Input);}
function check(node:ReactNode){const box=elements(node).find(row=>row.type===Checkbox)!;(box.props.onChange as (event:unknown)=>void)({target:{checked:true}});}
function file(node:ReactNode,name:string,content:string){const input=inputs(node).find(row=>row.props.type==='file')!;(input.props.onChange as (event:unknown)=>void)({target:{files:[new File([content],name,{type:'text/csv'})]}});}
async function flush(){for(let i=0;i<10;i++)await Promise.resolve();}
beforeEach(()=>{h.slots=[];h.cursor=0;vi.clearAllMocks();accessToken.accept('synthetic-unit',600);vi.mocked(loadOrganizationUnits).mockResolvedValue([existing]);});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();accessToken.clear();});
async function openPreview(content:string,name='units.csv'){const onClose=vi.fn();const view=()=>{h.cursor=0;return UnitImport({organization:org,onClose});};file(view(),name,content);await flush();await flush();return {view,onClose};}
it('downloads a UTF-8 BOM template with unit headers',()=>{
 const createObjectURL=vi.fn((blob:Blob)=>{void blob;return 'blob:unit';});vi.stubGlobal('URL',{...URL,createObjectURL,revokeObjectURL:vi.fn()});
 const anchor={href:'',download:'',click:vi.fn()};vi.stubGlobal('document',{createElement:()=>anchor});
 const node=UnitImport({organization:org,onClose:vi.fn()});click(node,'下载模板');
 const blob=createObjectURL.mock.calls[0][0] as Blob;expect(anchor.download).toBe('组织单元导入模板.csv');
 return blob.arrayBuffer().then(async bytes=>{expect([...new Uint8Array(bytes).slice(0,3)]).toEqual([0xEF,0xBB,0xBF]);const text=await blob.text();expect(text).toContain('单元编码,名称,上级编码');expect(text).toContain('DEPT001-01');});
});
it('rejects a file missing required headers',async()=>{
 const {view}=await openPreview('编码,名称\nA,甲\n');
 expect(renderToStaticMarkup(view())).toContain('缺少必需列');
});
it('previews duplicates, self-parent, cycles, missing parents and existing-code skips',async()=>{
 const content='单元编码,名称,上级编码\nA,甲,A\nB,乙,C\nC,丙,B\nD,丁,\nD,戊,\nE,上戊,GHOST\nOLD01,旧有,\n';
 const {view}=await openPreview(content);
 const html=renderToStaticMarkup(view());
 expect(html).toContain('上级编码不能与本行单元编码相同');expect(html).toContain('上级编码不存在：GHOST');expect(html).toContain('循环');expect(html).toContain('单元编码与第');expect(html).toContain('已存在，跳过');
});
it('creates parents before children and skips children of a failed parent',async()=>{
 const calls:string[]=[];
 vi.spyOn(securityDirectory,'createUnit').mockImplementation(async(_org,name,code,parentId)=>{calls.push(code+':'+(parentId?'p':'root'));if(code==='NEW01')throw new HttpResponseError(422,'validation','服务请求失败（422）');return {...existing,id:createdId,code,name,parent_id:parentId,sort_order:0};});
 const content='单元编码,名称,上级编码\nNEW01,新部门,\nNEW01-01,新组,NEW01\nNEW02,另一组,\n';
 const {view}=await openPreview(content);check(view());await click(view(),'开始导入');await flush();
 expect(calls.map(call=>call.split(':')[0])).toEqual(['NEW01','NEW02']);
 expect(calls[0]).toBe('NEW01:root');expect(calls[1]).toBe('NEW02:root');
 const html=renderToStaticMarkup(view());expect(html).toContain('上级未创建，跳过');expect(html).toContain('失败');
});
it('stops remaining rows on an uncertain outcome',async()=>{
 let count=0;vi.spyOn(securityDirectory,'createUnit').mockImplementation(async()=>{count++;if(count===1)throw new DataError('network','连接失败');return {...existing,id:createdId,code:'X',name:'x',parent_id:null,sort_order:0};});
 const {view}=await openPreview('单元编码,名称,上级编码\nN1,一,\nN2,二,\nN3,三,\n');check(view());await click(view(),'开始导入');await flush();
 expect(count).toBe(1);expect(renderToStaticMarkup(view())).toContain('待核实');expect(renderToStaticMarkup(view())).toContain('未尝试');
});
it('attaches children to an existing parent unit without recreating it',async()=>{
 const calls:string[]=[];vi.spyOn(securityDirectory,'createUnit').mockImplementation(async(_o,_n,code,parentId)=>{calls.push(code+':'+parentId);return {...existing,id:createdId,code,name:'n',parent_id:parentId,sort_order:0};});
 const {view}=await openPreview('单元编码,名称,上级编码\nNEW01,新部门,OLD01\n');check(view());await click(view(),'开始导入');await flush();
 expect(calls).toEqual(['NEW01:'+unitId]);
});
