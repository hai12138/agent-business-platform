import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import type {Module,RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import * as registry from '../data/resource-registry';
import {Button,Field,Input,Select,Table} from '../ui/components';
import {IntegrationWorkspace,MappingEditor,SchemaDiscovery} from './IntegrationWorkspace';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],rows:{} as Partial<Record<Module,RecordModel[]>>}));
vi.mock('react',async original=>{
 const actual=await original<typeof import('react')>();
 return {...actual,useEffect:(...args:Parameters<typeof actual.useEffect>)=>{if(!h.capture)actual.useEffect(...args);},useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 }};
});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.rows[module]??[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../ui/router',async original=>({...await original<typeof import('../ui/router')>(),useLocation:()=>'/resources/data-sources'+window.location.search}));
function record(module:Module,id:string,fields:RecordModel['fields']={},status='Draft'):RecordModel{return {module,id,name:'Custom '+id,description:'Original description',status,revision:2,updatedAt:'2026-10-18T00:00:00Z',source:'mock',fields,links:[]};}
function capture(render:()=>ReactElement){h.capture=true;h.cursor=0;try{return render();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const result=elements(node).find(element=>element.type===type&&match(element.props as T));if(!result)throw new Error('Expected component missing');return result as ReactElement<T>;}
const select=(node:ReactNode,label:string)=>find<Parameters<typeof Select>[0]>(node,Select,props=>props['aria-label']===label);
const input=(node:ReactNode,label:string)=>find<Parameters<typeof Input>[0]>(node,Input,props=>props['aria-label']===label);
function options(node:ReactElement<Parameters<typeof Select>[0]>){return Children.toArray(node.props.children).filter(isValidElement<{value:string;children:ReactNode}>).map(option=>[option.props.value,option.props.children]);}
function workspace(kind='capabilities'){return capture(()=>{const outer=IntegrationWorkspace({kind});return (outer.type as (props:typeof outer.props)=>ReactElement)(outer.props);});}
function click(node:ReactNode,label:string){find<Parameters<typeof Button>[0]>(node,Button,props=>props.children===label).props.onClick?.({} as never);}
function changeSelect(node:ReactNode,label:string,value:string){select(node,label).props.onChange?.({target:{value}} as ChangeEvent<HTMLSelectElement>);}
async function flush(){for(let i=0;i<12;i++)await Promise.resolve();}
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];h.rows={};vi.spyOn(platform,'modeFor').mockReturnValue('mock');vi.stubGlobal('window',{location:{search:''}});});
afterEach(()=>{vi.restoreAllMocks();vi.unstubAllGlobals();});

it('localizes preview plugin metadata while preserving names, manifest fields, references, versions and status tone',()=>{
 const row={...record('plugins','plugin',{type:'Capability Provider',version:'1.0.0',origin:'Built-in',compatibility:'compatible',security_review:'Approved',lifecycle:'Enabled',manifest:'configuration_schema / accepted_events / credential_refs / credential://preview/plugin',configuration_snapshot:'{"mechanism":"notification","version":"raw-v1"}',network_policy:'仅 https://approved.example'},'enabled'),name:'notification'},before=structuredClone(row);h.rows.plugins=[row];
 const tree=workspace('plugins'),html=renderToStaticMarkup(tree);
 for(const value of ['通用插件注册表','清单 / 配置结构定义','企业能力提供方','来源：内置','运行兼容性：兼容','安全审查：已批准','插件版本 1.0.0','配置快照','测试环境 / 生产环境运行绑定分离','业务绑定锁定版本与配置快照','默认无全库、全部凭据或任意网络权限','notification','configuration_schema / accepted_events / credential_refs / credential://preview/plugin','https://approved.example'])expect(html).toContain(value);
 expect(html).toContain('badge tone-blue">已启用');expect(html).toContain('badge tone-green">启用');
 expect(elements(tree).some(element=>element.type==='p'&&element.props.children===row.fields.manifest)).toBe(true);
 expect(elements(tree).some(element=>element.type==='p'&&Children.toArray(element.props.children as ReactNode).includes(String(row.fields.configuration_snapshot)))).toBe(true);
 const actions=elements(tree).filter(element=>element.type===Button).map(element=>element.props.children);for(const label of ['安装插件','启用插件','运行插件'])expect(actions).not.toContain(label);expect(row).toEqual(before);
});

it('keeps plugin option values and original search fields while mapping only types and origin values',()=>{
 const rows=[{...record('plugins','service',{type:'Service',origin:'Built-in'}),name:'notification'},record('plugins','provider',{type:'Capability Provider',owner:'Built-in'},'disabled'),record('plugins','future',{type:'future-plugin',origin:'Custom origin'})];h.rows.plugins=rows;const before=structuredClone(rows),tree=workspace('plugins');
 expect(options(select(tree,'资源类型'))).toEqual([['','全部类型'],['Service','服务'],['Capability Provider','企业能力提供方'],['future-plugin','future-plugin']]);
 const table=find<Parameters<typeof Table<RecordModel>>[0]>(tree,Table),source=table.props.columns.find(column=>column.key==='source')!;
 expect(source.render(rows[0])).toBe('内置');expect(source.render(rows[1])).toBe('Built-in');expect(source.render(rows[2])).toBe('Custom origin');
 changeSelect(tree,'资源类型','Capability Provider');expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace('plugins'),Table).props.rows).toEqual([rows[1]]);
 changeSelect(workspace('plugins'),'资源类型','');input(workspace('plugins'),'搜索资源').props.onChange?.({target:{value:'notification'}} as ChangeEvent<HTMLInputElement>);expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace('plugins'),Table).props.rows).toEqual([rows[0]]);
 input(workspace('plugins'),'搜索资源').props.onChange?.({target:{value:'服务'}} as ChangeEvent<HTMLInputElement>);expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace('plugins'),Table).props.rows).toEqual([]);expect(rows).toEqual(before);
});

it('does not apply plugin type or origin translations to non-plugin resources',()=>{
 const rows=[record('data-sources','source',{type:'Service',origin:'Built-in'})];h.rows['data-sources']=rows;
 const tree=workspace('data-sources'),table=find<Parameters<typeof Table<RecordModel>>[0]>(tree,Table);
 expect(options(select(tree,'资源类型'))).toEqual([['','全部类型'],['Service','Service']]);expect(table.props.columns.find(column=>column.key==='type')!.render(rows[0])).toBe('Service');expect(table.props.columns.find(column=>column.key==='source')!.render(rows[0])).toBe('Built-in');
});

it('translates capability type options while preserving raw filtering, custom names and original search fields',()=>{
 const rows=[record('capabilities','Query',{scope:'enterprise',kind:'Query',version:'raw-v1'}),record('capabilities','Action',{scope:'enterprise',kind:'Action'}),record('capabilities','future',{scope:'enterprise',kind:'future-kind'})];h.rows.capabilities=rows;const before=structuredClone(rows);
 const tree=workspace(),html=renderToStaticMarkup(tree);
 expect(html).toContain('企业能力注册表');expect(html).toContain('查询 / 操作 / 事件');expect(html).toContain('Custom Query');
 expect(options(select(tree,'资源类型'))).toEqual([['','全部类型'],['Query','查询'],['Action','操作'],['future-kind','future-kind']]);
 changeSelect(tree,'资源类型','Action');
 expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace(),Table).props.rows).toEqual([rows[1]]);
 changeSelect(workspace(),'资源类型','');input(workspace(),'搜索资源').props.onChange?.({target:{value:'Original description'}} as ChangeEvent<HTMLInputElement>);
 expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace(),Table).props.rows).toEqual(rows);
 input(workspace(),'搜索资源').props.onChange?.({target:{value:'查询'}} as ChangeEvent<HTMLInputElement>);
 expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace(),Table).props.rows).toEqual([]);expect(rows).toEqual(before);
});

it('localizes asset dependencies and lifecycle labels while retaining owner names, selected values and status color',()=>{
 const asset=record('assets','asset',{owner:'Query',lifecycle:'Published'},'Published'),dependent={...record('agents','agent',{owner:'Team custom'},'Draft'),links:[asset.id]};const rows=[asset,dependent],before=structuredClone(rows);
 h.states=[null,'info',1,0,rows,'',false,asset.id,'list','','','','','',false,'','',false];
 const tree=workspace('assets'),html=renderToStaticMarkup(tree);
 for(const text of ['资产注册与谱系','直接依赖','下游依赖方','依赖方','Custom agent','已发布'])expect(html).toContain(text);
 expect(options(select(tree,'负责人筛选'))).toEqual([['','全部负责人'],['Query','Query'],['Team custom','Team custom']]);
 expect(options(select(tree,'生命周期筛选'))).toEqual([['','全部生命周期'],['Published','已发布'],['Draft','草稿']]);
 expect(html).toContain('badge tone-green');
 changeSelect(tree,'负责人筛选','Query');changeSelect(workspace('assets'),'生命周期筛选','Published');
 expect(find<Parameters<typeof Table<RecordModel>>[0]>(workspace('assets'),Table).props.rows).toEqual([asset]);expect(rows).toEqual(before);
});

it('translates preview environment options while preserving the exact saved connection input',async()=>{
 let tree=workspace('data-sources');click(tree,'添加数据库');tree=workspace('data-sources');
 const wrapper=elements(tree).find(element=>typeof element.type==='function'&&element.type.name==='ConnectionModal')!;
 const preview=(wrapper.type as (props:typeof wrapper.props)=>ReactElement)(wrapper.props);
 h.states=[];const view=()=>capture(()=>(preview.type as (props:typeof preview.props)=>ReactElement)(preview.props));
 const environment=()=>find<Parameters<typeof Select>[0]>(view(),Select);
 expect(options(environment())).toEqual([['TEST','测试环境'],['PROD','生产环境']]);
 expect(renderToStaticMarkup(view())).toContain("创建独立数据源。");
 for(const [label,value] of [['数据源名称','Original PostgreSQL'],['主机 / 端口','db.example.test:5432'],['数据库名称','raw_database'],['发现范围','public.raw_table'],['凭据引用','credential://preview/raw']]){
  const field=find<Parameters<typeof Field>[0]>(view(),Field,props=>props.label===label);find<Parameters<typeof Input>[0]>(field,Input).props.onChange?.({target:{value}} as ChangeEvent<HTMLInputElement>);
 }
 environment().props.onChange?.({target:{value:'PROD'}} as ChangeEvent<HTMLSelectElement>);
 const saved=record('data-sources','source'),save=vi.spyOn(registry,'registerDataSource').mockResolvedValue(saved);
 await find<{onSubmit:(event:{preventDefault:()=>void})=>Promise<void>}>(view(),'form').props.onSubmit({preventDefault:vi.fn()});
 expect(save).toHaveBeenCalledExactlyOnceWith({type:'PostgreSQL',environment:'PROD',name:'Original PostgreSQL',endpoint:'db.example.test:5432',database:'raw_database',discovery_scope:'public.raw_table',credential_ref:'credential://preview/raw'},'');
});

it('translates preview discovery guidance without rewriting candidate names or schema fields',()=>{
 const source=record('data-sources','source',{type:'PostgreSQL',environment:'TEST',discovery_scope:'public.raw_table',schema:JSON.stringify([{name:'raw_table',fields:[{name:'raw_id',type:'uuid',required:true,sensitivity:'内部'}]}]),discovery_candidates:JSON.stringify([{name:'Custom Query',kind:'Query',input:'id: string',output:'raw_id: uuid'}])});h.rows['data-sources']=[source];const before=structuredClone(source);
 const html=renderToStaticMarkup(capture(()=>SchemaDiscovery({id:source.id})));
 for(const text of ['候选企业能力','测试环境','查询','提交 1 项候选审查','Custom Query','raw_id','uuid','raw_id: uuid','结构变化需要重新验证'])expect(html).toContain(text);
 expect(html).not.toContain('Candidate Review');expect(source).toEqual(before);
});

it('localizes mapping guidance and result labels while retaining raw schemas, paths and validation values',async()=>{
 const mapping=[{source:'data.status',target:'raw_status',required:true,type:'string',transform:'保持原值'}],row=record('capabilities','capability',{scope:'enterprise',kind:'Query',version:'raw-v1',input:'id: string',mapping:JSON.stringify(mapping),sample:JSON.stringify({data:{status:'ready'}})});h.rows.capabilities=[row];const before=structuredClone(row),checks=[{name:'正常响应字段映射',result:'PASS'},{name:'缺少必要来源字段',result:'预期拒绝 PASS'}];
 const save=vi.spyOn(registry,'saveEnterpriseMapping').mockResolvedValue(row);vi.spyOn(registry,'validateEnterpriseMapping').mockResolvedValue({output:{raw_status:'ready'},checks});
 const view=()=>capture(()=>MappingEditor({id:row.id})),html=renderToStaticMarkup(view());
 for(const text of ['编辑能力与字段映射','候选草稿','完成审查与测试后发布','id: string','data.status','raw_status','string'])expect(html).toContain(text);
 click(view(),'运行映射验证');await flush();const result=renderToStaticMarkup(view());
 expect(result).toContain('正常响应字段映射：通过；缺少必要来源字段：预期拒绝通过');
 expect(save).toHaveBeenCalledExactlyOnceWith(row,mapping,{data:{status:'ready'}});expect(checks[0].result).toBe('PASS');expect(checks[1].result).toBe('预期拒绝 PASS');expect(row).toEqual(before);
});


it('opens a Published Event contract without creating a revision or using response mapping',async()=>{
 const row={...record('capabilities','event@1',{scope:'enterprise',kind:'Event',version:1,contract:'{"event":{"name":"equipment.received"}}'},'Published'),source:'api' as const};h.rows.capabilities=[row];
 const revise=vi.spyOn(platform,'revise');const router=await import('../ui/router');const navigate=vi.spyOn(router,'navigate').mockImplementation(()=>{});
 const tree=workspace('capabilities');click(tree,'查看事件契约');await flush();expect(navigate).toHaveBeenCalledExactlyOnceWith('/resources/capabilities/event@1');expect(revise).not.toHaveBeenCalled();
 h.states=[];const html=renderToStaticMarkup(capture(()=>MappingEditor({id:row.id})));
 expect(html).toContain('equipment.received');expect(html).toContain('查看完整能力契约');expect(html).not.toContain('保存契约草稿');expect(html).not.toContain('未启用');
});
it('keeps a Detected capability visibly unconfigured instead of claiming publication',()=>{
 const row={...record('capabilities','detected@1',{scope:'enterprise',kind:'Query',version:1},'Detected'),source:'api' as const};h.rows.capabilities=[row];h.states=[null,null,null,'',false,{record:row,fields:[],error:''}];
 const html=renderToStaticMarkup(capture(()=>MappingEditor({id:row.id})));
 expect(html).toContain('已发现');expect(html).not.toContain('已发布只读版本');expect(html).toContain('查看完整能力契约');
});
