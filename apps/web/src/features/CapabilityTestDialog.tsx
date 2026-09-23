import { useState } from 'react';
import type { RecordModel } from '../data/contracts';
import type { CapabilityTestReceipt } from '../data/integration-api';
import { integrationWorkspace, type CapabilityTestIntent } from '../data/integration-workspace';
import { Alert, Button, Field, Modal, Status, Textarea } from '../ui/components';

/** Existing catalog test action; TEST provider effects require a separate explicit confirmation. */
export function CapabilityTestDialog({record,onClose}:{record:RecordModel;onClose:()=>void}) {
 const [input,setInput]=useState('{}'),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [intent,setIntent]=useState<CapabilityTestIntent|null>(null),[receipt,setReceipt]=useState<CapabilityTestReceipt|null>(null);
 async function execute(refresh=false){
  if(busy)return;setBusy(true);setError('');
  try{
   if(refresh){if(intent)setReceipt(await intent.refresh());}
   else if(!intent){const next=integrationWorkspace.testIntent(record,JSON.parse(input) as Record<string,unknown>);setIntent(next);setReceipt(await next.confirm());}
  }catch(reason){setError(reason instanceof Error?reason.message:'测试请求失败');}
  finally{setBusy(false);}
 }
 return <Modal open title="TEST 契约测试确认" onClose={onClose} dismissible={!busy} width={720}>
  <div className="stack">
   <p>{record.name} / v{String(record.fields.version)} / 修订 {record.revision}</p>
   <Alert tone="amber" title="这是真实 TEST 调用，不是模拟预览">Query 读取受控来源；Action 可能改变测试系统状态。Event 需另行提供可信签名证据。排队不等于验证通过，测试不自动 Review、附加证据、Publish 或绑定 Business。</Alert>
   <Field label="已确认的输入契约"><pre className="resource-code">{String(record.fields.input)}</pre></Field>
   <Field label="测试输入 JSON" required hint="仅填写契约定义的测试数据；不要输入凭据或真实客户数据。"><Textarea aria-label="测试输入 JSON" disabled={busy||intent!==null} value={input} onChange={event=>setInput(event.target.value)}/></Field>
   {intent&&<p className="muted">请求 ID：{intent.requestId}</p>}
   {receipt&&<><p>回执：{receipt.id} · 修订 {receipt.revision}</p><Status value={receipt.state}/><Alert title={receipt.state==='passed'?'TEST 已通过，尚未发布':'测试状态以服务端回执为准'}>未验证输出不会作为结果展示。未知或失败状态不得盲目重复调用。</Alert>{receipt.state==='passed'&&<pre className="resource-code">{JSON.stringify(receipt.output,null,2)}</pre>}</>}
   {error&&<Alert tone="red">{error}{intent&&!receipt&&'；未取得成功回执，请按请求 ID 核查后再处理，不要重复执行。'}</Alert>}
   <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{receipt?<Button busy={busy} onClick={()=>void execute(true)}>刷新测试回执</Button>:<Button busy={busy} disabled={intent!==null} onClick={()=>void execute()}>确认运行 TEST 测试</Button>}</footer>
  </div>
 </Modal>;
}
