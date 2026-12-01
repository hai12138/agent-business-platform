import {displayBusinessFact,displayBusinessFieldType} from './business-display';
import {readinessDetail} from '../data/readiness-text';
import {accessToken} from '../data/access';
import {platform} from '../data/service';
import {BusinessDependencyEvidence} from './BusinessDependencyEvidence';
import { useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from 'react';
import type { RecordModel } from '../data/contracts';
import type { Blueprint, BusinessReadiness } from '../data/business-workspace';
import { businessWorkspace } from '../data/business-workspace';
import { Alert, Button, Card, Status, Toast } from '../ui/components';
import { Link } from '../ui/router';
import { BusinessBlueprintGraph } from './BusinessBlueprintGraph';
import { laneNamesOf, lanePeople, needsLaneNames, nodeHandlerLabel, projectRoleLanes, type LaneNames } from '../data/business-lanes';
import { accountLabels } from '../data/account-labels';
import { loadDirectoryData } from '../data/organization-directory';

export function useWorkspaceCommand(refresh:()=>void) {
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[error,setError]=useState('');
  const run=async(action:()=>Promise<unknown>,after?:()=>void)=>{setBusy(true);setError('');setNotice('');try{const result=await action();refresh();setNotice('已保存当前修订');after?.();return result;}catch(reason){setError(reason instanceof Error?reason.message:'操作失败，输入已保留');return undefined;}finally{setBusy(false);}};
  return {busy,notice,error,run,feedback:<>{error&&<Alert tone="red">{error}</Alert>}{notice&&<Toast onClose={()=>setNotice('')}>{notice}</Toast>}</>};
}
export function useBusinessReadiness(record:RecordModel|undefined) {
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const context=useMemo(()=>({record,generation}),[record,generation]);
  const [result,setResult]=useState<{context:typeof context;value?:BusinessReadiness;error:string}>();
  useEffect(()=>{let active=true;if(record)void (record.source==='api'?platform.http.businesses.inspection(record):businessWorkspace.readiness(record)).then(value=>{if(active)setResult({context,value,error:''});}).catch(reason=>{if(active)setResult({context,error:reason instanceof Error?reason.message:'准备状态加载失败'});});return()=>{active=false;};},[context,record]);
  return result?.context===context?{value:result.value,error:result.error}:{value:undefined,error:''};
}
export function BusinessTabs({id,view}:{id:string;view:string}) {return <nav className="tabs formal-tabs" aria-label="业务详情">{[['overview','概览',''],['designer','业务设计器','/designer'],['capabilities','能力','/capabilities'],['knowledge','数据与知识','/knowledge'],['data','数据','/data'],['data-access','数据权限','/data-access'],['versions','版本','/versions']].map(([key,label,suffix])=><Link className={view===key?'active':''} key={key} href={'/businesses/'+id+suffix}>{label}</Link>)}</nav>;}
export function AgentTabs({id,view}:{id:string;view:string}) {return <nav className="tabs formal-tabs" aria-label="智能体详情">{[['overview','概览',''],['builder','装配','/builder'],['capabilities','能力','/capabilities'],['knowledge','知识','/knowledge'],['testing','测试','/testing'],['versions','版本','/versions'],['releases','发布','/releases'],['references','资源引用','/references']].map(([key,label,suffix])=><Link className={view===key?'active':''} key={key} href={'/agents/'+id+suffix}>{label}</Link>)}</nav>;}
export function ReadinessSummary({value}:{value:BusinessReadiness|undefined}) {return <div className="formal-readiness">{value?<><span>已确认事实 {value.confirmed} / {value.total}</span><Status value={value.design?'Design Ready':'Needs Confirmation'}/><Status value={value.test?'Test Ready':'Missing Dependency'}/><Status value={value.production?'Production Ready':'Needs Confirmation'}/></>:<span className="muted">正在读取准备状态…</span>}</div>;}
/** A diagram that can fill the window for long processes; Escape or the same button restores it. */
export function ExpandableDiagram({title,children}:{title:string;children:ReactNode}) {
  const [expanded,setExpanded]=useState(false);
  useEffect(()=>{
    if(!expanded)return;
    const onKey=(event:KeyboardEvent)=>{if(event.key==='Escape')setExpanded(false);};
    const overflow=document.body.style.overflow;
    document.addEventListener('keydown',onKey);document.body.style.overflow='hidden';
    return()=>{document.removeEventListener('keydown',onKey);document.body.style.overflow=overflow;};
  },[expanded]);
  return <div className={'diagram-frame'+(expanded?' expanded':'')} role={expanded?'dialog':undefined} aria-modal={expanded||undefined} aria-label={expanded?title:undefined}>
    <div className="diagram-frame-bar">{expanded&&<strong>{title}</strong>}<Button variant="ghost" onClick={()=>setExpanded(!expanded)}>{expanded?'退出放大':'放大查看'}</Button></div>
    {children}
  </div>;
}
/** People and department names for handler lanes, read when a lane needs them; unreadable sources keep generic labels. */
export function useLaneNames(blueprint:Blueprint|undefined) {
  const people=lanePeople(blueprint).join(','),active=needsLaneNames(blueprint);
  const [state,setState]=useState<{key:string;names:LaneNames}>();
  useEffect(()=>{
    if(!active||state?.key===people)return;
    let live=true;
    void (async()=>{
      const data=await loadDirectoryData(),usernames=new Map<string,string>();
      const unnamed=people.split(',').filter(id=>id&&!data.people.some(row=>row.id===id&&(row.hasName!==false||row.account)));
      for(let index=0;index<unnamed.length;index+=10){try{for(const label of await accountLabels.read(unnamed.slice(index,index+10)))if(label.username)usernames.set(label.platform_user_id,label.username);}catch{/* Directory names remain. */}}
      if(live)setState({key:people,names:laneNamesOf(data,usernames)});
    })().catch(()=>undefined);
    return()=>{live=false;};
  },[active,people,state]);
  return state?.names;
}
export function BlueprintProjection({blueprint,roles,capabilities,view,selected,onSelect,xml,names}:{blueprint:Blueprint;roles:RecordModel[];capabilities:RecordModel[];view:'workflow'|'roles'|'capability'|'data';selected?:string;onSelect?:(id:string)=>void;xml?:string;names?:LaneNames}) {
  const roleName=(id:string)=>roles.find(role=>role.id===id)?.name;
  // Role lanes: a saved laned graph first, else lanes projected from the saved BPMN, else the original list.
  const stored=view==='roles'?blueprint.projections?.roles:undefined;
  const lanes=view==='roles'&&!stored?.lanes?.length&&xml?projectRoleLanes(xml,blueprint.nodes,roleName,names):undefined;
  if(lanes)return <BusinessBlueprintGraph graph={lanes} blueprint={blueprint} view="roles" selected={selected} onSelect={onSelect}/>;
  if(view!=='workflow'&&blueprint.projections?.[view])return <BusinessBlueprintGraph graph={blueprint.projections[view]} blueprint={blueprint} view={view} selected={selected} onSelect={onSelect}/>;
  if(view==='capability')return <div className="formal-projection" aria-label="业务能力关系图"><div className="projection-root">同一业务蓝图</div><div className="projection-branches">{blueprint.nodes.map(node=><button className={'projection-node tone-'+(node.kind==='human'?'blue':'green')} key={node.id} onClick={()=>onSelect?.(node.id)}>{node.name}<small>{capabilities.find(cap=>cap.id===node.capabilityRef)?.name??'业务节点'}</small></button>)}</div><div className="projection-foot">全局角色与业务授权 · 企业能力 · 知识版本</div></div>;
  if(view==='data')return <div className="formal-projection" aria-label="业务数据流图"><div className="projection-root">业务资料表单 · {blueprint.fields.length} 个字段</div><div className="projection-branches">{blueprint.fields.map(field=><div className="projection-node tone-blue" key={field.id}>{field.name}<small>{field.code} · {field.sensitive?'默认脱敏':displayBusinessFieldType(field.type)}</small></div>)}</div><div className="projection-root">已确认输入 → 请求参数</div><div className="projection-branches">{blueprint.nodes.filter(node=>node.kind!=='human').map(node=><button className="projection-node tone-green" key={node.id} onClick={()=>onSelect?.(node.id)}>{node.name}<small>{node.mode==='internal'?'平台记录':node.mode==='hybrid'?'平台记录 + 外部执行':'API映射 → 可信事件'}</small></button>)}</div><div className="projection-foot">业务记录与结果 · 与同一业务蓝图版本一致</div></div>;
  return <div className="formal-flow" aria-label={view==='roles'?'业务处理人泳道':'业务流程投影'}><span className="flow-terminal">开始</span>{blueprint.nodes.map(node=><div className={'flow-lane '+(selected===node.id?'selected':'')} key={node.id}>{view==='roles'&&<small>{nodeHandlerLabel(node,roleName,names)??'待确认处理人'}</small>}<span className="flow-arrow" aria-hidden="true">↓</span><Button variant="secondary" className={'flow-node node-'+node.kind} onClick={()=>onSelect?.(node.id)}>{node.name}{node.kind==='reminder'&&<small>{node.hours} 小时后提醒</small>}</Button>{node.precondition&&<small className="flow-condition">{node.precondition}</small>}</div>)}<span className="flow-arrow" aria-hidden="true">↓</span><span className="flow-terminal">完成</span></div>;
}
export function ReadinessPanel({value,error}:{value:BusinessReadiness|undefined;error?:string}) {return <Card title="业务版本发布检查">{error?<Alert tone="red">{error}</Alert>:<ReadinessSummary value={value}/>}{value?.evidenceOrigin&&<p className="muted">检查证据：{value.evidenceOrigin==='synthetic'?'合成验证，未执行真实资源':'当前服务事实'}</p>}{value?.dependencies&&<BusinessDependencyEvidence rows={value.dependencies}/>}<div className="stack spaced">{value?.facts.map((fact,index)=><div className="formal-fact" key={fact.label+':'+index}><div><strong>{displayBusinessFact(fact.label)}</strong><small title={readinessDetail(fact.label,fact.detail).title}>{readinessDetail(fact.label,fact.detail).text}</small></div><Status value={fact.state}/></div>)}</div></Card>;}
