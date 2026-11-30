import { Children, isValidElement, type ChangeEvent, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { adaptBusiness } from '../data/business-api';
import type { RecordModel } from '../data/contracts';
import type { Blueprint, BusinessReadiness } from '../data/business-workspace';
import { businessWorkspace } from '../data/business-workspace';
import { Button, Select, Table } from '../ui/components';
import { BlueprintProjection, ReadinessPanel } from './BusinessAgentShared';
import { BusinessDependencyEvidence } from './BusinessDependencyEvidence';
import { BusinessDetail } from './BusinessDetailWorkspace';
import { BusinessVersionComparison } from './BusinessVersionComparison';
import { Businesses } from './BusinessWorkspace';
import {displayBusinessEvidence,displayBusinessFact,displayBusinessFieldType,displayBusinessResourceKind,displayBusinessSection,displayBusinessState} from './business-display';

const h=vi.hoisted(()=>({capture:false,cursor:0,states:[] as unknown[],record:undefined as RecordModel|undefined}));
vi.mock('react',async importOriginal=>{
 const actual=await importOriginal<typeof import('react')>();
 return {...actual,useSyncExternalStore:()=>0,useState:(initial:unknown)=>{
  if(!h.capture)return actual.useState(initial);
  const index=h.cursor++;
  if(!(index in h.states))h.states[index]=typeof initial==='function'?initial():initial;
  return [h.states[index],(next:unknown)=>{h.states[index]=typeof next==='function'?next(h.states[index]):next;}];
 }};
});
vi.mock('../data/hooks',()=>({useRecords:()=>({rows:h.record?[h.record]:[],reload:vi.fn()}),useBusinessRecords:()=>({rows:[],reload:vi.fn()}),useBusinessVersions:()=>({rows:[],reload:vi.fn()})}));
vi.mock('./BusinessAnalystResume',()=>({BusinessAnalystResume:()=>null}));
vi.mock('./BusinessAgentShared',async importOriginal=>({...await importOriginal<typeof import('./BusinessAgentShared')>(),useBusinessReadiness:()=>({}),useLaneNames:()=>undefined,useWorkspaceCommand:()=>({busy:false,run:(action:()=>unknown)=>action()})}));

const id='a1100000-0000-4000-8000-000000000001';
const definition={schema_version:'4',metadata:{name:'示例业务',purpose:'字段保留原值'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[],status_mappings:[]}};
const projected:Blueprint={nodes:[{id:'node-1',name:'审核',kind:'human',roleRef:'',capabilityRef:'',mode:'internal',precondition:''}],fields:[{id:'field-1',name:'说明',code:'description',type:'string',required:true,sensitive:false,nodes:['node-1'],validation:''}],requiredKnowledge:[],extraDependencies:[],permission:'',rules:'',sla:''};
function record(blueprint=projected):RecordModel {
 const row=adaptBusiness({id,draft_id:id,owner_id:id,revision:1,blueprint:definition,created_at:'2026-10-17T00:00:00Z',updated_at:'2026-10-17T00:00:00Z'});
 return {...row,fields:{...row.fields,blueprint:JSON.stringify(blueprint)}};
}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[] {
 return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...['children','footer','actions'].flatMap(key=>elements(child.props[key] as ReactNode))]:[]);
}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T> {
 const result=elements(node).find(element=>element.type===type&&match(element.props as T));
 if(!result)throw new Error('Expected actual component was not rendered');
 return result as ReactElement<T>;
}
function detail() {
 h.capture=true;h.cursor=0;
 try {const context=BusinessDetail({id,view:'designer'});return (context.type as (props:typeof context.props)=>ReactElement)(context.props);}
 finally {h.capture=false;}
}
beforeEach(()=>{h.capture=false;h.cursor=0;h.states=[];h.record=record();});
afterEach(()=>vi.restoreAllMocks());

it('submits original field enums from translated options through the actual field editor',()=>{
 find<Parameters<typeof BlueprintProjection>[0]>(detail(),BlueprintProjection).props.onSelect?.('node-1');
 find<Parameters<typeof Button>[0]>(detail(),Button,props=>props.children==='编辑字段与预览表单').props.onClick?.({} as never);
 const select=find<Parameters<typeof Select>[0]>(detail(),Select,props=>props.value==='string');
 const options=Children.toArray(select.props.children).filter(isValidElement<{value:string;children:string}>);
 expect(options.map(option=>[option.props.value,option.props.children])).toEqual([['string','文本'],['integer','整数'],['decimal','小数'],['boolean','布尔值'],['date','日期'],['datetime','日期时间'],['choice','选项'],['file','文件']]);
 select.props.onChange?.({target:{value:'integer'}} as ChangeEvent<HTMLSelectElement>);
 const save=vi.spyOn(businessWorkspace,'saveField').mockResolvedValue(h.record!);
 find<Parameters<typeof Button>[0]>(detail(),Button,props=>props.children==='保存字段配置').props.onClick?.({} as never);
 expect(save).toHaveBeenCalledExactlyOnceWith(h.record,expect.objectContaining({type:'integer',id:'field-1'}));
});

it('localizes fact headings while retaining exact fact keys, details and original status colors',()=>{
 const value:BusinessReadiness={facts:[{label:'requirement/'+id,state:'Missing Dependency',detail:'Exact original detail'},{label:'Enterprise Capability',state:'Confirmed',detail:'Original capability'}],confirmed:1,total:2,design:true,test:false,production:false};
 const original=structuredClone(value),html=renderToStaticMarkup(<ReadinessPanel value={value}/>);
 expect(html).toContain('资源需求 / '+id);expect(html).toContain('<strong>企业能力</strong>');expect(html).toContain('Exact original detail');
 expect(html).toContain('<span class="badge tone-amber">缺少依赖</span>');expect(html).toContain('<span class="badge tone-green">已确认</span>');
 expect(value).toEqual(original);expect(value.facts.find(fact=>fact.label==='requirement/'+id)?.state).toBe('Missing Dependency');
});

it.each(['toString','__proto__','constructor','future/section','node/example/future'])('preserves unknown fact and resource identifiers %s',value=>{
 for(const display of [displayBusinessEvidence,displayBusinessFact,displayBusinessFieldType,displayBusinessResourceKind,displayBusinessSection,displayBusinessState])expect(display(value)).toBe(value);
 const readiness:BusinessReadiness={facts:[{label:value,state:'unknown_state',detail:value}],confirmed:0,total:1,design:false,test:false,production:false};
 expect(renderToStaticMarkup(<ReadinessPanel value={readiness}/>)).toContain('<strong>'+value+'</strong>');
 expect(renderToStaticMarkup(<BusinessDependencyEvidence rows={[{kind:value,resource_id:id,version:'r2',path:'original/path'}]}/>)).toContain('<td>'+value+'</td>');
});

it('shows resource kinds in Chinese without changing dependency identities, versions or paths',()=>{
 const rows=[{kind:'plugin',resource_id:id,version:'other-version',path:'configuration/plugins'}],original=structuredClone(rows);
 const html=renderToStaticMarkup(<BusinessDependencyEvidence rows={rows}/>);
 for(const value of ['<td>插件</td>',id,'other-version','configuration/plugins'])expect(html).toContain(value);
 expect(rows).toEqual(original);
});

it('retains raw comparison sections and deduplicates dependency/SLA rows before rendering their labels',()=>{
 const tree=BusinessVersionComparison({record:record(),source:record(),dependencies:[],sourceDependencies:[]});
 const table=find<Parameters<typeof Table<{section:string;before:string;after:string;changed:boolean|null}>>[0]>(tree,Table);
 expect(table.props.rows.filter(row=>row.section==='Dependency Snapshot')).toHaveLength(1);
 expect(table.props.rows.filter(row=>row.section==='SLA')).toHaveLength(0);
 const snapshot=table.props.rows.find(row=>row.section==='Dependency Snapshot')!;
 expect(table.props.rowKey(snapshot)).toBe('Dependency Snapshot');expect(snapshot.changed).toBe(false);
 const html=renderToStaticMarkup(tree);expect(html).toContain('<td>依赖快照</td>');expect(html).toContain('<td>服务时限 / 日历</td>');expect(html).toContain('<td>业务规则</td>');
});

it('compares original kind and field type values even when their displayed translations coincide',()=>{
 const before=record({...projected,fields:[{...projected.fields[0],type:'text'}]}),after=record();
 const dependency={resource_id:id,version:'r2',path:'configuration/plugins'};
 const tree=BusinessVersionComparison({record:after,source:before,sourceDependencies:[{...dependency,kind:'plugin'}],dependencies:[{...dependency,kind:'插件'}]});
 const table=find<Parameters<typeof Table<{section:string;before:string;after:string;changed:boolean|null}>>[0]>(tree,Table);
 const field=table.props.rows.find(row=>row.section==='Data / UI Schema')!,snapshot=table.props.rows.find(row=>row.section==='Dependency Snapshot')!;
 expect(field.changed).toBe(true);expect(snapshot.changed).toBe(true);
 expect(field.before).toContain('text');expect(field.after).toContain('string');expect(snapshot.before).toContain('plugin');
 const html=renderToStaticMarkup(tree);expect(html.match(/description \/ 文本/g)).toHaveLength(2);expect(html.match(new RegExp('插件 '+id+' @ r2','g'))).toHaveLength(2);
});

it('renders generated revision labels in Chinese across business list, overview and comparison without changing stored versions',()=>{
 const draft=record(),frozen={...record(),status:'Frozen',fields:{...record().fields,version:'Frozen · r1'}};
 const original=structuredClone([draft,frozen]);h.record=draft;
 expect(renderToStaticMarkup(<Businesses/>)).toContain('<td>草稿 · r1</td>');
 h.record={...draft,source:'mock'};
 expect(renderToStaticMarkup(<Businesses/>)).toContain('<td>草稿 · r1</td>');h.record=draft;
 expect(renderToStaticMarkup(<BusinessDetail id={id} view="overview"/>)).toContain('草稿 · r1');
 const html=renderToStaticMarkup(<BusinessVersionComparison record={draft} source={frozen}/>);
 expect(html).toContain('已冻结 · r1');expect(html).toContain('草稿 · r1');
 expect([draft,frozen]).toEqual(original);expect(draft.fields.version).toBe('Draft · r1');expect(frozen.fields.version).toBe('Frozen · r1');
});

it('preserves explicit version identities and leaves unmatched or unstructured revision strings unchanged',()=>{
 const current=record();
 for(const version of ['1.2.3','Draft · r99','Frozen · r1','future-version','constructor']){
  const row={...current,fields:{...current.fields,version}},original=structuredClone(row);
  expect(renderToStaticMarkup(<BusinessVersionComparison record={row}/>)).toContain(version);
  expect(row).toEqual(original);
 }
 const legacy={...current,source:'mock' as const,fields:{...current.fields}};delete legacy.fields.s2_blueprint;
 expect(renderToStaticMarkup(<BusinessVersionComparison record={legacy}/>)).toContain('Draft · r1');
});
