import { useState } from 'react';
import type { RecordModel } from '../data/contracts';
import type { CapabilityTestReceipt } from '../data/integration-api';
import { integrationWorkspace, type CapabilityTestIntent } from '../data/integration-workspace';
import { Alert, Badge, Button, Field, Modal, Textarea } from '../ui/components';
import {resourceDisplay,resourceError,resourceTone} from './resource-display';

/** Existing catalog test action; TEST provider effects require a separate explicit confirmation. */
export function CapabilityTestDialog({record,onClose}:{record:RecordModel;onClose:()=>void}) {
 const [input,setInput]=useState('{}'),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [intent,setIntent]=useState<CapabilityTestIntent|null>(null),[receipt,setReceipt]=useState<CapabilityTestReceipt|null>(null);
 async function execute(refresh=false){
  if(busy)return;setBusy(true);setError('');
  try{
   if(refresh){if(intent)setReceipt(await intent.refresh());}
   else if(!intent){
    let parsed:Record<string,unknown>;
    try{parsed=JSON.parse(input) as Record<string,unknown>;}catch(reason){if(reason instanceof SyntaxError)throw new Error('测试输入 JSON 格式无效，请核对后重试。',{cause:reason});throw reason;}
    const next=integrationWorkspace.testIntent(record,parsed);setIntent(next);setReceipt(await next.confirm());
   }
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'测试请求失败'));}
  finally{setBusy(false);}
 }
 return <Modal open title="测试环境契约测试确认" onClose={onClose} dismissible={!busy} width={720}>
  <div className="stack">
   <p>{record.name} / v{String(record.fields.version)} / 修订 {record.revision}</p>
   <Alert tone="amber" title="这是真实测试环境调用，不是模拟预览">查询读取受控来源；操作可能改变测试系统状态。事件需另行提供可信签名证据。排队不等于验证通过，测试不自动审查、附加证据、发布或绑定业务。</Alert>
   <Field label="已确认的输入契约"><pre className="resource-code">{String(record.fields.input)}</pre></Field>
   <Field label="测试输入 JSON" required hint="仅填写契约定义的测试数据；不要输入凭据或真实客户数据。"><Textarea aria-label="测试输入 JSON" disabled={busy||intent!==null} value={input} onChange={event=>setInput(event.target.value)}/></Field>
   {intent&&<p className="muted">请求 ID：{intent.requestId}</p>}
   {receipt&&<><p>回执：{receipt.id} · 修订 {receipt.revision}</p><Badge tone={resourceTone(receipt.state)}>{resourceDisplay(receipt.state)}</Badge><Alert title={receipt.state==='passed'?'测试环境已通过，尚未发布':'测试状态以服务端回执为准'}>未验证输出不会作为结果展示。未知或失败状态不得盲目重复调用。</Alert>{receipt.state==='passed'&&<pre className="resource-code">{JSON.stringify(receipt.output,null,2)}</pre>}</>}
   {error&&<Alert tone="red">{error}{intent&&!receipt&&'；未取得成功回执，请按请求 ID 核查后再处理，不要重复执行。'}</Alert>}
   <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{receipt?<Button busy={busy} onClick={()=>void execute(true)}>刷新测试回执</Button>:<Button busy={busy} disabled={intent!==null} onClick={()=>void execute()}>确认运行测试环境测试</Button>}</footer>
  </div>
 </Modal>;
}
