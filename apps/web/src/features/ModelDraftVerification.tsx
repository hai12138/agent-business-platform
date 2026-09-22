import { useEffect,useState } from 'react';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { previewModelConnection,type ModelConnectionPreview,type ModelDraft } from '../data/system-admin';
import { Alert,Button,Field,Input,Modal,Status } from '../ui/components';

/** Unsaved form test: results remain local to this editor, never a Registry write. */
export function ModelDraftVerification({input,original,actorId,onReturn}:{input:ModelDraft;original?:RecordModel;actorId:string;onReturn:(result?:ModelConnectionPreview)=>void}){
 const [result,setResult]=useState<ModelConnectionPreview>(),[error,setError]=useState(''),[attempt,setAttempt]=useState(0),[busy,setBusy]=useState(true);
 useEffect(()=>{let current=true;setBusy(true);setError('');setResult(undefined);void previewModelConnection(input,original,platform,actorId).then(value=>{if(current)setResult(value);}).catch(reason=>{if(current)setError(String(reason));}).finally(()=>{if(current)setBusy(false);});return()=>{current=false;};},[input,original,actorId,attempt]);
 const passed=result?.health==='healthy';
 return <Modal open title={busy?'测试模型连接与能力':passed?'模型草稿验证通过':'模型检测失败'} onClose={()=>onReturn(result)} footer={<><Button variant="secondary" disabled={busy} onClick={()=>setAttempt(attempt+1)}>重新检测</Button><Button disabled={busy} onClick={()=>onReturn(result)}>返回模型配置</Button></>}><p className="muted">当前表单的合成 Adapter 检测；未创建模型记录，未修改生产修订，也未访问真实网关。</p><div className="grid-2">{[['provider','Provider / 兼容协议'],['environment','运行环境'],['type','模型类型'],['model_id','Model ID'],['location','部署位置'],['endpoint','Base URL']].map(([key,label])=><Field key={key} label={label}><Input readOnly value={String(input.fields[key]??'')}/></Field>)}</div><Field label="凭据引用"><Input readOnly value={String(input.fields.credential_ref??'')}/></Field>{busy?<Alert tone="amber">正在验证当前草稿的连接与用途能力…</Alert>:error?<Alert tone="red">{error}。返回后保留所有已填内容。</Alert>:<><Alert tone={passed?'green':'red'} title={passed?'合成检测完成':'连接与能力验证未通过'}>{result?.evidence[0].detail}</Alert>{result?.evidence.map(item=><div key={item.stage}><strong>{item.stage}</strong><p>{item.detail}</p><Status value={item.status}/></div>)}<p>用途能力：{result?.capabilities.join(' / ')||'没有可用验证证据'}</p><small className="muted">证据来源：synthetic-preview · {result?.checkedAt}。返回保存仍为未验证草稿。</small></>}</Modal>;
}
