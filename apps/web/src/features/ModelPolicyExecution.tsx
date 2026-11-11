import { formatDateTime } from '../ui/datetime';
import {useCallback} from 'react';
import {platform} from '../data/service';
import {readModelExecution} from '../data/policy-execution';
import {modelError} from '../data/model-display';
import {Button,Card,Empty,ErrorState,Skeleton} from '../ui/components';
import {Link} from '../ui/router';
import {useRuntimeRead} from './RuntimeInteraction';

const taskNames:Record<string,string>={fast:'快速模型',reasoning:'推理模型',vision:'视觉模型',reranker:'重排模型',fallback:'回退模型',business_modeling:'业务建模',structured_extraction:'结构提取',workflow_analysis:'流程分析',document_vision:'文档视觉',test_generation:'测试生成',background_evaluation:'后台评估'};
const stateNames={configured:'配置已解析',runtime_bound:'运行路径已装配',unavailable:'引用不可用',pending:'处理中',passed:'完成',unknown:'结果待核实',blocked:'未完成'};
const reasons:Record<string,string>={runtime_binding_unavailable:'该任务尚未装配执行路径',execution_model_revision_changed:'模型配置已更新，请明确选择新的模型修订',execution_policy_unavailable:'策略已停用',execution_parent_unavailable:'父策略不可用',execution_model_unavailable:'模型引用不可用'};
export function ModelPolicyExecution({identity,revision}:{identity:string;revision:number}){
 const read=useCallback(()=>readModelExecution(platform.http,{resource_id:identity,version:String(revision)}),[identity,revision]);
 const state=useRuntimeRead(read),data=state.data;
 return <Card title="执行与用量" actions={<Button variant="secondary" onClick={state.reload}>刷新记录</Button>}>
  {state.loading?<Skeleton/>:state.error?<ErrorState message={modelError(state.error)} onRetry={state.reload}/>:data?<div className="stack">
    {data.routes.length?data.routes.map(route=><div key={route.task}><strong>{taskNames[route.task]??route.task}</strong><p>{route.model_name??'模型'} · 修订 {route.model.version} · {stateNames[route.state]}</p>{route.reason&&<small className="muted">{reasons[route.reason]??route.reason}</small>}</div>):<Empty title="尚未配置任务模型"/>}
    <p>处理中 {data.usage.active} · 最近一分钟 {data.usage.minute_requests} 次</p>
    <p>今日词元 {data.usage.daily_tokens.toLocaleString()}（含未结算预占）</p>
    <small className="muted">按 UTC 汇总；词元预占使用模型完整上下文加输出上限。</small>
    <h3>本策略最近 {data.call_limit} 次调用</h3>
    <div style={{maxHeight:360,overflowY:'auto'}}>{data.calls.length?data.calls.map(call=><div key={call.id} style={{padding:'12px 0',borderBottom:'1px solid var(--border)',overflowWrap:'anywhere'}}>
      <strong>{stateNames[call.state]}</strong><small> · 策略修订 {call.policy_revision} · {call.evidence_kind==='real_provider'?'真实模型':call.evidence_kind==='synthetic_transport'?'合成验证':'用量待核实'}</small>
      <p>{formatDateTime(call.created_at)} · 模型修订 {call.model.version}</p>
      <p>{call.cost_minor_units===null?'预占 '+(call.reserved_minor_units/100).toFixed(2):'计量 '+(call.cost_minor_units/100).toFixed(2)} {call.currency} · 输入 {call.input_tokens??'—'} / 输出 {call.output_tokens??'—'}</p>
      <Link href={'/runtime/traces?q='+encodeURIComponent(call.trace_id)}>查看关联执行</Link>
    </div>):<Empty title="暂无调用记录"/>}</div>
  </div>:null}
 </Card>;
}
