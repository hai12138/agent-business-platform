import {Children,isValidElement,type ReactElement,type ReactNode,type ChangeEvent} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {MyWork,Runtime} from './Operations';
import {RuntimeDetail} from './RuntimeDetail';
import {RuntimeTracePanel} from './RuntimeTracePanel';
import {RuntimeCallback} from './RuntimeCallback';
import {Audit} from './SecurityActions';
import {Button,Field,Select,Input,Checkbox,Table} from '../ui/components';
import {PlatformService} from '../data/service';
import {MockRepository} from '../data/mock';
import {HttpRepository} from '../data/http';
import type {Module,RecordModel} from '../data/contracts';
const h=vi.hoisted(()=>({capture:false,cursor:0,slots:[] as unknown[],records:{} as Partial<Record<Module,RecordModel[]>>,apply:vi.fn(),replay:vi.fn(),decide:vi.fn(),exportAudit:vi.fn()}));
vi.mock('react',async original=>{const actual=await original<typeof import('react')>();return {...actual,useEffect:(...args:Parameters<typeof actual.useEffect>)=>{if(!h.capture)return actual.useEffect(...args);},useState:(initial:unknown)=>{if(!h.capture)return actual.useState(initial);const i=h.cursor++;if(!(i in h.slots))h.slots[i]=typeof initial==='function'?initial():initial;return [h.slots[i],(value:unknown)=>{h.slots[i]=value;}];}};});
vi.mock('../data/hooks',()=>({useRecords:(module:Module)=>({rows:h.records[module]??[],loading:false,error:'',reload:vi.fn()})}));
vi.mock('../data/runtime',async original=>({...await original<typeof import('../data/runtime')>(),applyVerifiedCallback:h.apply,replayStoredCallback:h.replay}));
vi.mock('../data/operations',async original=>({...await original<typeof import('../data/operations')>(),decideWork:h.decide}));
vi.mock('../data/admin',async original=>({...await original<typeof import('../data/admin')>(),auditExport:h.exportAudit}));
const html=(node:ReactNode)=>renderToStaticMarkup(node);
function capture<T>(fn:()=>T):T{h.cursor=0;h.capture=true;try{return fn();}finally{h.capture=false;}}
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode),...elements(child.props.actions as ReactNode),...elements(child.props.footer as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown,match:(props:T)=>boolean=()=>true):ReactElement<T>{const found=elements(node).find(element=>element.type===type&&match(element.props as T));if(!found)throw Error('Expected public component');return found as ReactElement<T>;}
const button=(node:ReactNode,label:string)=>find<Parameters<typeof Button>[0]>(node,Button,p=>html(p.children)===label);
const field=(node:ReactNode,label:string)=>find<Parameters<typeof Field>[0]>(node,Field,p=>p.label===label).props.children;
const choices=(select:ReactElement<Parameters<typeof Select>[0]>)=>elements(select.props.children).filter(e=>e.type==='option').map(e=>[e.props.value,e.props.children]);
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
beforeEach(async()=>{h.capture=false;h.cursor=0;h.slots=[];h.records={};for(const mock of [h.apply,h.replay,h.decide,h.exportAudit])mock.mockReset();const service=setup();for(const module of ['instances','traces','users','work','business-roles','audit'] as const)h.records[module]=await service.list(module);});
it('localizes task and technical descriptions without granting non-assignees actions',()=>{
 const task=h.records.work!.find(r=>r.id==='work1')!;h.slots=[task,'意见（虚构）','',false,'待处理',null,false];
 const tree=capture(()=>MyWork({actorId:'u1'}));expect(html(tree)).toContain('跨智能体');expect(html(tree)).toContain('只读查看');expect(elements(tree).some(e=>e.type===Button&&html(e.props.children as ReactNode)==='通过')).toBe(false);expect(h.decide).not.toHaveBeenCalled();
 vi.stubGlobal('window',{location:{search:''}});h.slots=[];expect(html(capture(()=>Runtime({traces:true})))).toContain('查看主体、权限、业务能力、提供方、插件、模型与流程证据');vi.unstubAllGlobals();
});
it('keeps frozen business and workflow facts independent and workflow diagnostic read only',()=>{
 const instance=h.records.instances!.find(r=>r.id==='instance1')!;instance.status='Business raw（虚构）';const before=structuredClone(instance);
 h.slots=['overview',''];const render=()=>capture(()=>RuntimeDetail({id:instance.id,actorId:'u1'}));let tree=render();expect(html(tree)).toContain('等待人员办理');expect(html(tree)).toContain('未开始');expect(html(tree)).toContain('Business raw（虚构）');expect(html(tree)).toContain('查看技术跟踪');
 h.slots[0]='workflow';tree=render();expect(html(tree)).toContain('只读运行流程');expect(elements(tree).some(e=>e.type===Button&&html(e.props.children as ReactNode)==='催办')).toBe(false);expect(instance).toEqual(before);
});
it('labels trace evidence without displaying credentials or changing stage facts and outcome tones',()=>{
 const trace=structuredClone(h.records.traces![0]);trace.fields={...trace.fields,stage_evidence:JSON.stringify([{id:'raw',label:'Raw stage（虚构）',detail:'Raw detail（虚构）',outcome:'pending'}]),call_evidence:JSON.stringify({requestId:'RAW-ID',amount:5,itemsCount:2,idempotencyKey:'RAW-KEY',credentialRef:'credential://do-not-display'}),model_usage_evidence:JSON.stringify({tokens:17,cost:0.5,latencyMs:24,modelRef:'raw-model',policyRevision:'raw-r1'})};const before=structuredClone(trace);
 h.slots=[];const text=html(capture(()=>RuntimeTracePanel({traces:[trace],selectedId:trace.id,onSelect:vi.fn(),instances:h.records.instances!,onCallback:vi.fn()})));for(const label of ['技术跟踪','业务时间线、技术跟踪与审计记录分开呈现','请求 ID','幂等键','词元用量','延迟（毫秒）','Raw stage（虚构）','RAW-ID','RAW-KEY','outcome-pending','tone-amber'])expect(text).toContain(label);expect(text).not.toContain('credential://do-not-display');expect(trace).toEqual(before);
});
it('retains callback input identity, signature and ordering and terminal read-only boundary',async()=>{
 const target=structuredClone(h.records.instances![0]);target.fields={...target.fields,workflow_state:'WAITING_EXTERNAL',external_sequence:3,callback_source:'raw-source',external_request_id:'raw-request'};
 const props={instances:[target],traces:[],initialId:target.id,onClose:vi.fn(),onRefresh:vi.fn()};h.slots=[target.id,' event-raw ',false,'','','',undefined];h.apply.mockResolvedValue({duplicate:false});
 const render=()=>capture(()=>RuntimeCallback(props));let tree=render();expect(html(tree)).toContain('合成适配器提供的签名、来源与时间证据有效');await button(tree,'应用有效回调并继续').props.onClick?.({} as never);expect(h.apply.mock.calls[0][0]).toMatchObject({eventId:'event-raw',source:'raw-source',requestId:'raw-request',instanceId:target.id,version:target.fields.version,sequence:4,signatureVerified:false,result:'succeeded'});
 find<Parameters<typeof Input>[0]>(field(render(),'事件序号'),Input).props.onChange?.({target:{value:'7'}} as ChangeEvent<HTMLInputElement>);tree=render();await button(tree,'乱序示例').props.onClick?.({} as never);expect(h.apply.mock.calls[1][0].sequence).toBe(6);
 target.fields.workflow_state='COMPLETED';expect(html(render())).toContain('当前流程 已完成');expect(elements(render()).some(e=>e.type===Button&&html(e.props.children as ReactNode)==='应用有效回调并继续')).toBe(false);
});
it('keeps audit filter values, exported field keys and permission boundary unchanged',()=>{
 const record=h.records.audit![0];record.status='success';record.fields.environment='TEST';record.name='audit.raw.event';record.fields.previous='{"raw":"TEST"}';const before=structuredClone(record);
 h.slots=[true,'','',false,'','理由（虚构）','','','all',['id','event','actor','target','time'],'all','','','','','',false];const render=()=>capture(()=>Audit({actorId:'u1'}));let tree=render();const selects=elements(tree).filter(e=>e.type===Select);const result=selects.find(e=>e.props['aria-label']==='结果筛选')! as ReactElement<Parameters<typeof Select>[0]>;const env=selects.find(e=>e.props['aria-label']==='环境筛选')! as ReactElement<Parameters<typeof Select>[0]>;expect(choices(result)).toContainEqual(['success','成功']);expect(choices(env)).toContainEqual(['TEST','测试环境']);expect(elements(tree).filter(e=>e.type===Checkbox).map(e=>e.props.label)).toEqual(expect.arrayContaining(['记录 ID','事件','主体','目标','时间']));expect(button(tree,'提交导出任务示例').props.disabled).toBe(true);expect(h.exportAudit).not.toHaveBeenCalled();
 result.props.onChange?.({target:{value:'success'}} as ChangeEvent<HTMLSelectElement>);tree=render();expect(find<{rows:RecordModel[]}>(tree,Table).props.rows.every(r=>r.status==='success')).toBe(true);expect(html(tree)).toContain('audit.raw.event');expect(record).toEqual(before);
});
