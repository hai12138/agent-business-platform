import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import type {IntegrationCredentialKind,IntegrationCredentialReference} from '../data/integration-api';
import {platform} from '../data/service';
import {Alert,Button,Field,Select} from '../ui/components';
import {resourceError} from './resource-display';
import {CredentialFormModal,RevealCredentialModal,credentialKindLabels,storedKind} from './IntegrationCredentialEditor';
const stamp=()=>accessToken.sessionSnapshot()+':'+accessToken.availabilitySnapshot();

export function IntegrationCredentialSelect({kind,sourceId,value,disabled,onChange,onAvailable}:{
 kind:IntegrationCredentialKind;sourceId?:string;value:string;disabled:boolean;
 onChange:(value:string)=>void;onAvailable:(available:boolean)=>void;
}){
 const [rows,setRows]=useState<IntegrationCredentialReference[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[tick,setTick]=useState(0);
 const [form,setForm]=useState<'create'|'replace'|null>(null),[showing,setShowing]=useState(false);
 const stored=storedKind(kind),current=rows.find(row=>row.id===value&&row.stored);
 const session=useSyncExternalStore(accessToken.subscribe,stamp,stamp);
 useEffect(()=>{
  let active=true;setLoading(true);setRows([]);setError('');onAvailable(false);
  const original=session;
  void platform.http.integrations.credentialReferences(kind,sourceId).then(result=>{
   if(active&&stamp()===original){setRows(result);setLoading(false);}
  }).catch(reason=>{if(active){setError(resourceError(reason instanceof Error?reason.message:'凭据读取失败'));setLoading(false);}});
  return()=>{active=false;};
 },[kind,sourceId,tick,onAvailable,session]);
 const available=!loading&&!error&&rows.some(row=>row.id===value&&row.available);
 useEffect(()=>{onAvailable(available);},[available,onAvailable]);
 return <Field label="凭据" required>
  <Select aria-label="凭据" required disabled={disabled||loading||Boolean(error)} value={value} onChange={event=>onChange(event.target.value)}>
   <option value="">{loading?'正在读取凭据…':'选择已登记凭据'}</option>
   {value&&!rows.some(row=>row.id===value)&&<option value={value} disabled>原凭据当前不可用 · {value}</option>}
   {rows.map(row=><option key={row.id} value={row.id} disabled={!row.available}>{row.name}{row.available?'':' · 当前不可用'}</option>)}
  </Select>
  {!loading&&!error&&!rows.some(row=>row.available)&&<p className="muted">{stored?'还没有可用的'+credentialKindLabels[stored]+'：点“新建凭据”直接录入，不需要运维写环境变量。':'暂无可用凭据，请联系运维登记。'}</p>}
  {error&&<Alert tone="red">{error}</Alert>}
  {!loading&&<div className="actions">
   {stored&&<Button variant="secondary" disabled={disabled} onClick={()=>setForm('create')}>新建凭据</Button>}
   {current&&<Button variant="secondary" disabled={disabled} onClick={()=>setForm('replace')}>替换</Button>}
   {current&&<Button variant="secondary" disabled={disabled} onClick={()=>setShowing(true)}>显示</Button>}
   {current&&<Button variant="secondary" disabled={disabled} onClick={()=>{if(window.confirm('停用后这条凭据不再可用、不再列出，也不能再显示；使用它的数据源需要换用其他凭据。确定停用？'))void platform.http.integrations.disableCredential(current.id).then(()=>{onChange('');setTick(count=>count+1);},reason=>setError(resourceError(reason instanceof Error?reason.message:'停用失败')));}}>停用</Button>}
   <Button variant="secondary" disabled={disabled} onClick={()=>setTick(count=>count+1)}>刷新凭据</Button>
  </div>}
  {form&&stored&&<CredentialFormModal kind={stored} sourceId={sourceId} replaceId={form==='replace'?current?.id:undefined} initialName={form==='replace'?current?.name:undefined} onClose={()=>setForm(null)} onSaved={id=>{setTick(count=>count+1);onChange(id);}}/>}
  {showing&&current&&<RevealCredentialModal id={current.id} name={current.name} onClose={()=>setShowing(false)}/>}
 </Field>;
}
