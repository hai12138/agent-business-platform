import {useState} from 'react';
import type {CredentialSecret,RevealedCredential,StoredCredentialKind} from '../data/integration-api';
import {platform} from '../data/service';
import {Alert,Button,Field,Input,Modal,Select} from '../ui/components';
import {resourceError} from './resource-display';

export const credentialKindLabels:Record<StoredCredentialKind,string>={database_password:'数据库密码',bearer:'持有者令牌',api_key:'API 密钥',basic:'Basic 账号密码'};
const isStored=(kind:string):kind is StoredCredentialKind=>kind in credentialKindLabels;
export const storedKind=(kind:string):StoredCredentialKind|null=>isStored(kind)?kind:null;
const secretLabels:Record<string,string>={password:'密码',token:'令牌',value:'密钥值',username:'用户名'};
const fieldsOf:Record<StoredCredentialKind,string[]>={database_password:['password'],bearer:['token'],api_key:['value'],basic:['username','password']};

/** Write-only entry of one credential; the platform stores it encrypted and never returns it except by an audited reveal. */
export function CredentialFormModal({kind,sourceId,replaceId,initialName,onClose,onSaved}:{kind:StoredCredentialKind;sourceId?:string;replaceId?:string;initialName?:string;onClose:()=>void;onSaved:(id:string)=>void}){
 const [name,setName]=useState(initialName??''),[secret,setSecret]=useState<Record<string,string>>({}),[keyName,setKeyName]=useState(''),[keyIn,setKeyIn]=useState<'header'|'query'>('header');
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const complete=fieldsOf[kind].every(key=>(secret[key]??'').length>0)&&(replaceId?true:name.trim().length>0);
 async function save(){
  if(busy||!complete)return;setBusy(true);setError('');
  try{
   const body:CredentialSecret={...secret,...(kind==='api_key'&&keyName.trim()?{name:keyName.trim(),in:keyIn}:{})};
   const view=replaceId?await platform.http.integrations.replaceCredential(replaceId,{secret:body,...(name.trim()?{name:name.trim()}:{})}):await platform.http.integrations.createCredential({name:name.trim(),kind,secret:body,...(sourceId?{sourceId}:{})});
   onSaved(view.id);onClose();
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'凭据保存失败'));}
  finally{setBusy(false);}
 }
 return <Modal open title={(replaceId?'替换':'新建')+credentialKindLabels[kind]} onClose={onClose} dismissible={!busy} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={!complete} onClick={()=>void save()}>{replaceId?'替换凭据':'保存凭据'}</Button></>}>
  <form className="stack spaced" autoComplete="off" onSubmit={event=>{event.preventDefault();void save();}}>
   <p className="muted">密钥加密保存在平台数据库中；保存后列表只显示掩码。有该数据源管理权限的人可以在需要时点“显示”查看明文，每次查看都会记入审计。</p>
   <Field label="凭据名称" required={!replaceId} hint={replaceId?'留空则保留原名称':undefined}><Input aria-label="凭据名称" maxLength={160} value={name} onChange={event=>setName(event.target.value)}/></Field>
   {fieldsOf[kind].map(key=><Field key={key} label={secretLabels[key]} required><Input aria-label={secretLabels[key]} type={key==='username'?'text':'password'} autoComplete="new-password" value={secret[key]??''} onChange={event=>setSecret(current=>({...current,[key]:event.target.value}))}/></Field>)}
   {kind==='api_key'&&<><Field label="请求头或参数名称" hint="可留空，改在连接配置里填写；只含字母、数字、下划线和连字符。"><Input aria-label="请求头或参数名称" value={keyName} onChange={event=>setKeyName(event.target.value)}/></Field>
    <Field label="放置位置"><Select aria-label="放置位置" value={keyIn} onChange={event=>setKeyIn(event.target.value as 'header'|'query')}><option value="header">请求头</option><option value="query">查询参数</option></Select></Field></>}
   {error&&<Alert tone="red">{error}</Alert>}
  </form>
 </Modal>;
}

/** Plaintext view behind an explicit confirmation; each reveal is recorded by the platform. */
export function RevealCredentialModal({id,name,onClose}:{id:string;name:string;onClose:()=>void}){
 const [revealed,setRevealed]=useState<RevealedCredential|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function reveal(){
  setBusy(true);setError('');
  try{setRevealed(await platform.http.integrations.revealCredential(id));}
  catch(reason){setError(resourceError(reason instanceof Error?reason.message:'凭据读取失败'));}
  finally{setBusy(false);}
 }
 return <Modal open title={'显示凭据：'+name} onClose={onClose} dismissible={!busy} footer={<Button variant="secondary" onClick={onClose}>{revealed?'关闭并隐藏':'取消'}</Button>}>
  {!revealed?<div className="stack spaced">
   <Alert tone="amber" title="将显示真实密码或令牌">本次查看会记入审计（查看人和时间）。请确认周围没有旁人，且不要截屏或转发。</Alert>
   {error&&<Alert tone="red">{error}</Alert>}
   <div className="actions"><Button busy={busy} onClick={()=>void reveal()}>确认显示</Button></div>
  </div>:<dl className="detail-list">
   {Object.entries(revealed.secret).map(([key,value])=><div key={key}><dt>{secretLabels[key]??(key==='name'?'名称':key==='in'?'位置':key)}</dt><dd><code data-testid={'revealed-'+key}>{value}</code></dd></div>)}
   <p className="muted">修订 {revealed.revision}；关闭窗口后不再保留。</p>
  </dl>}
 </Modal>;
}
