import { useState } from 'react';
import type { RecordModel } from '../data/contracts';
import type { CapabilityTestReceipt } from '../data/integration-api';
import { integrationWorkspace, type CapabilityTestIntent } from '../data/integration-workspace';
import {IntegrationRecovery,type PendingIntegrationRequest} from '../data/integration-recovery';
import {platform} from '../data/service';
import { Alert, Badge, Button, Field, Modal, Textarea } from '../ui/components';
import {resourceDisplay,resourceError,resourceTone} from './resource-display';
import {EventTestEvidence} from './EventTestEvidence';

/** Existing catalog test action; TEST provider effects require a separate explicit confirmation. */
export function CapabilityTestDialog({record,onClose}:{record:RecordModel;onClose:()=>void}) {
 const [input,setInput]=useState('{}'),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [intent,setIntent]=useState<CapabilityTestIntent|null>(null),[receipt,setReceipt]=useState<CapabilityTestReceipt|null>(null);
 const [recovery]=useState(()=>new IntegrationRecovery()),[pending,setPending]=useState<PendingIntegrationRequest|null>(()=>recovery.pending('test',record.id));
 const [attachSent,setAttachSent]=useState(false),[attached,setAttached]=useState(false);
 async function attach(){
  if(busy||!receipt||receipt.state!=='passed'||attached)return;setBusy(true);setError('');
  try{
   const current=await platform.get('capabilities',record.id),evidence=JSON.parse(String(current.fields.test_evidence));
   if(!evidence?.passed||evidence.evidence_ref!=='capability-test:'+receipt.id){
    if(attachSent)throw new Error('当前版本尚未核实采用此测试结果');
    setAttachSent(true);await platform.http.integrations.attachTest(receipt.id,record.id);
   }
   setAttached(true);
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'采用测试结果失败'));}finally{setBusy(false);}
 }
 async function execute(refresh=false){
  if(busy)return;setBusy(true);setError('');
  try{
   if(refresh){if(pending){const value=await recovery.recover(pending,platform.http.integrations);if(!('capabilityId' in value))throw new Error('测试回执类型不符');setReceipt(value);}else if(intent)setReceipt(await intent.refresh());}
   else if(!intent){
    let parsed:Record<string,unknown>;
    try{parsed=JSON.parse(input) as Record<string,unknown>;}catch(reason){if(reason instanceof SyntaxError)throw new Error('测试输入 JSON 格式无效，请核对后重试。',{cause:reason});throw reason;}
    const next=integrationWorkspace.testIntent(record,parsed),saved=await recovery.remember('test',record.id,next.requestId);setPending(saved);setIntent(next);
    try{setReceipt(await next.confirm());}catch(reason){if(!next.sent){recovery.clear(saved);setPending(null);setIntent(null);}throw reason;}
   }
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'测试请求失败'));}
  finally{setBusy(false);}
 }
 return <Modal open scrollBody footer={<> <Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{pending||receipt?<Button busy={busy} onClick={()=>void execute(true)}>{receipt?'刷新测试回执':'读取原测试回执'}</Button>:<Button busy={busy} disabled={intent!==null} onClick={()=>void execute()}>确认运行测试环境测试</Button>}{pending&&receipt&&['passed','failed','rejected'].includes(receipt.state)&&<Button variant="secondary" disabled={busy} onClick={()=>{recovery.clear(pending);setPending(null);setIntent(null);setReceipt(null);setInput('{}');setError('');setAttachSent(false);setAttached(false);}}>准备新测试</Button>} </>} title="测试环境契约测试确认" onClose={onClose} dismissible={!busy} width={720}>
  <div className="stack">
   <p>{record.name} / v{String(record.fields.version)}{!pending&&' / 修订 '+record.revision}</p>
   <Alert tone="amber" title={record.fields.kind==='Event'?'验证签名事件样本':'这是真实测试环境调用，不是模拟预览'}>{record.fields.kind==='Event'?'验证来源签名与样本契约；业务运行使用独立回调。':'操作测试可能改变测试系统状态；事件测试需签名证据。完成后仍需审查与发布。'}</Alert>
   {(!pending||intent)&&<><Field label="已确认的输入契约"><pre className="resource-code">{String(record.fields.input)}</pre></Field>
   <Field label="测试输入 JSON" required hint="仅填写契约定义的测试数据；不要输入凭据或真实客户数据。"><Textarea aria-label="测试输入 JSON" disabled={busy||intent!==null||pending!==null} value={input} onChange={event=>setInput(event.target.value)}/></Field></>}
   {(pending||intent)&&<p className="muted">请求 ID：{pending?.requestId??intent?.requestId}</p>}
   {receipt&&<><p>回执：{receipt.id} · 修订 {receipt.revision}</p><Badge tone={resourceTone(receipt.state)}>{resourceDisplay(receipt.state)}</Badge><Alert title={receipt.state==='passed'?'契约测试已通过':'测试状态'}>未验证输出不会作为结果展示。未知或失败状态不得盲目重复调用。</Alert>{receipt.state==='passed'&&<pre className="resource-code">{JSON.stringify(receipt.output,null,2)}</pre>}</>}
   {error&&<Alert tone="red">{error}{pending&&!receipt&&'；原请求待核实，请读取回执。'}</Alert>}
   {record.fields.kind==='Event'&&receipt?.state==='queued'&&<EventTestEvidence key={receipt.id} record={record} run={receipt} onRead={setReceipt}/>}
   {receipt?.state==='passed'&&<div className="actions">{attached?<Alert>测试结果已采用，可返回目录发布。</Alert>:<Button variant="secondary" busy={busy} onClick={()=>void attach()}>{attachSent?'核实测试结果采用状态':'采用测试结果'}</Button>}</div>}

  </div>
 </Modal>;
}
