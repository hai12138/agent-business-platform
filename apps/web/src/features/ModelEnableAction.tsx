import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {ModelGovernanceClient,type MetadataRecord,type ModelConfiguration} from '../data/model-governance';
import {modelDisplay,modelError} from '../data/model-display';
import {platform} from '../data/service';
import {useAccessGrant} from '../ui/access';
import {Alert,Button,Checkbox,Field,Modal,Textarea} from '../ui/components';

const client=new ModelGovernanceClient(platform.http);
export function ModelEnableAction({row,onChanged}:{row:MetadataRecord<ModelConfiguration>;onChanged:()=>void}){
 const read=useAccessGrant({resource_type:'model_registry',action:'read',resource_id:row.id});
 const enable=useAccessGrant({resource_type:'model_registry',action:'enable',resource_id:row.id});
 const [open,setOpen]=useState(false),[confirmed,setConfirmed]=useState(false),[reason,setReason]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[submitted,setSubmitted]=useState(false);
 const active=useRef(true),lock=useRef(false),generation=useRef(accessToken.snapshot());
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 const current=()=>active.current&&generation.current===accessToken.snapshot();
 const allowed=read&&enable&&row.disabled&&row.configuration.environment==='TEST';
 async function submit(){
  if(lock.current||!current()||!allowed||!confirmed||!reason.trim()||submitted)return;
  lock.current=true;setBusy(true);setSubmitted(true);setError('');
  try{await client.enable(row,reason,true);if(current()){setOpen(false);onChanged();}}
  catch(e){if(current())setError(modelError(e instanceof Error?e.message:'未取得启用结果')+'；请关闭并重新读取当前修订后核对，不要重复提交。');}
  finally{lock.current=false;if(current())setBusy(false);}
 }
 return <><Button disabled={!allowed} title={!allowed?'需要模型菜单权限或现有启用授权':undefined} onClick={()=>{setConfirmed(false);setReason('');setError('');setSubmitted(false);setOpen(true);}}>启用模型</Button>
 {!allowed&&<p role="status">仅支持测试环境；请取得模型菜单权限或现有启用及读取授权。</p>}
 <Modal open={open} title="确认启用模型" dismissible={!busy} onClose={()=>{if(!busy){setOpen(false);if(submitted)onChanged();}}} footer={<><Button variant="secondary" disabled={busy} onClick={()=>{setOpen(false);if(submitted)onChanged();}}>关闭</Button><Button busy={busy} disabled={!allowed||!confirmed||!reason.trim()||submitted} onClick={()=>void submit()}>确认启用</Button></>}>
  <p>{row.configuration.name} · {modelDisplay('TEST')} · 修订 {row.revision}</p><p className="muted">模型 ID：{row.id}</p>
  <Alert>仅解除该模型的停用状态并新增修订。不会恢复 API 密钥、切换策略版本、授予出境或预算权限，也不会调用供应商。启用后仍未验证、不可运行。服务需已部署启用迁移。</Alert>
  <Field label="启用原因" required><Textarea value={reason} maxLength={500} disabled={busy||submitted} onChange={e=>setReason(e.target.value)}/></Field>
  <Checkbox label="我已核对上述模型与修订，确认启用" checked={confirmed} disabled={busy||submitted} onChange={e=>setConfirmed(e.target.checked)}/>
  {!allowed&&<Alert tone="amber">当前授权未允许启用，请关闭后核对权限。</Alert>}{error&&<Alert tone="red">{error}</Alert>}
 </Modal></>;
}
