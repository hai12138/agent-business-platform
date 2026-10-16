import { useEffect,useState } from 'react';
import type { RecordModel } from '../data/contracts';
import { businessReadModel,type BusinessCapabilityDetail } from '../data/business-read-model';
import { Badge,Button,Card,ErrorState,Select,Skeleton,Table } from '../ui/components';
import { navigate } from '../ui/router';
import {displayBusinessVersion,displayBusinessCapabilityKind,displayBusinessFieldType,displayBusinessState} from './business-display';
import './business-capability.css';

/** Read-only contract and provenance; no permission decision or inferred execution facts. */
export function BusinessCapabilityView({business,capability,capabilities,onSelect}:{business:RecordModel;capability:RecordModel;capabilities:RecordModel[];onSelect:(id:string)=>void}){
 const [detail,setDetail]=useState<BusinessCapabilityDetail>(),[error,setError]=useState(''),[attempt,setAttempt]=useState(0);
 useEffect(()=>{let active=true;setDetail(undefined);setError('');void businessReadModel.capability(business.id,capability.id).then(value=>{if(active)setDetail(value);}).catch(reason=>{if(active)setError(String(reason));});return()=>{active=false;};},[business.id,business.revision,capability.id,capability.revision,attempt]);
 if(error)return <ErrorState message={error} onRetry={()=>setAttempt(attempt+1)}/>;
 if(!detail)return <Skeleton/>;
 const current=detail.capability;
 return <div className="business-capability-detail"><div className="stack">
  <Card><div className="business-contract-heading"><Select className="business-contract-selector" aria-label="当前业务能力" value={current.id} onChange={event=>onSelect(event.target.value)}>{capabilities.map(row=><option value={row.id} key={row.id}>{row.name}</option>)}</Select><Badge>{String(current.fields.code??'未声明编码')}</Badge><Badge tone="amber">{displayBusinessCapabilityKind(String(current.fields.kind??'待声明用途'))}</Badge></div><p className="muted spaced">{current.description}</p><dl className="business-contract-facts"><div><dt>业务归属</dt><dd>{business.name} v{String(current.fields.business_version??displayBusinessVersion(business))}</dd></div><div><dt>实现方式</dt><dd>业务能力契约 → 企业能力</dd></div></dl></Card>
  <Card title="输入与输出"><Table caption="业务能力输入契约" rows={detail.inputs} rowKey={row=>row.code} columns={[{key:'code',title:'输入字段',render:row=>row.code},{key:'type',title:'类型 / 必填',render:row=>displayBusinessFieldType(row.type)+' / '+(row.required===null?'必填性待声明':row.required?'必填':'选填')},{key:'meaning',title:'业务含义',render:row=>row.meaning}]}/><p className="spaced business-contract-output">输出：{String(current.fields.output??'待声明')}</p><p className="muted">校验：{String(current.fields.precondition??'待声明业务前置条件')}</p></Card>
  <Card title="执行与异常"><p className="business-contract-output">权限校验 → 输入校验 → {detail.bindings.map(row=>row.name).join(' / ')||'执行绑定待声明'} → 保存执行结果</p><dl className="business-contract-facts"><div><dt>运行入口</dt><dd>{detail.runtimeEntry||'待声明运行入口'}</dd></div><div><dt>成功条件</dt><dd>{detail.successCondition||'待声明成功条件'}</dd></div><div><dt>异常处理</dt><dd>{detail.exceptionPolicy||'待声明异常处理契约'}</dd></div><div><dt>事件</dt><dd>{detail.events.join(' / ')||'尚未声明事件契约'}</dd></div></dl><Button variant="secondary" onClick={()=>navigate('/businesses/'+business.id+'/designer')}>打开业务设计器</Button></Card>
 </div><Card className="business-contract-context" title="权限与资源引用">
  <Badge>{String(current.fields.version)} · {current.status==='Published'?'只读':'草稿'}</Badge>
  <h3>允许角色</h3><p>{detail.roles.length?detail.roles.map(row=>row.name).join('、')+'（全局角色引用）':'尚未声明角色引用；运行时重新授权'}</p>
  <h3>业务权限</h3><p className="business-contract-permission muted">{String(current.fields.permission??'待声明业务权限策略')}</p>
  <h3>数据与集成</h3><div className="stack">{detail.bindings.length?detail.bindings.map(row=><div className="business-contract-binding" key={row.id}><strong>{row.name}</strong><small>企业能力 v{String(row.fields.version??'未声明')}<br/>提供方绑定: {String(row.fields.provider??'未绑定')} · {displayBusinessState(row.status)}</small></div>):<p className="muted">未声明企业执行绑定</p>}</div>
  <h3>知识需求</h3>{detail.knowledge.length?detail.knowledge.map(row=><p key={row.id} className="muted">{row.name} v{String(row.fields.version)}</p>):<p className="muted">当前业务未声明必需知识</p>}
  <h3>使用情况</h3><p className="muted">{detail.agentCount} 个智能体 · {detail.deploymentCount} 个生产部署</p><p className="muted">替换版本需执行影响分析与回归。</p><Button variant="secondary" className="spaced" onClick={()=>navigate('/resources/dependencies?asset='+current.id)}>查看依赖影响</Button>
  <p className="muted spaced">模型仅选择和填充能力参数；授权和业务规则由平台执行。</p>{detail.evidenceSource&&<small className="muted business-contract-source">合成契约来源：{detail.evidenceSource}；不代表生产执行或审核结果。</small>}
 </Card></div>;
}
