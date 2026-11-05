import {useMemo,useRef,useState,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {EventConfigurationClient,type EventConfiguration} from '../data/event-configuration';
import {useRecords} from '../data/hooks';
import {platform} from '../data/service';
import {Alert,Button,ErrorState,Field,Input,Modal,Select} from '../ui/components';
import {IntegrationCredentialSelect} from './IntegrationCredentialSelect';
import {resourceError} from './resource-display';

export function EventConfigurationDialog(props:{onClose:()=>void;onSaved:()=>void}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <EventConfigurationEditor key={generation} {...props}/>;
}
export function EventConfigurationEditor({onClose,onSaved}:{onClose:()=>void;onSaved:()=>void}){
 const sources=useRecords('data-sources');
 const client=useMemo(()=>new EventConfigurationClient(platform.http.integrations,()=>access.session(),sessionStorage),[]);
 const [source,setSource]=useState(''),[sourceName,setSourceName]=useState(''),[name,setName]=useState(''),[service,setService]=useState(''),[credential,setCredential]=useState('');
 const [pending,setPending]=useState<EventConfiguration|null>(()=>client.pending()),[busy,setBusy]=useState(false),[error,setError]=useState(''),[available,setAvailable]=useState(false);
 const flight=useRef(false),locked=busy||!!pending,complete=pending?.phase==='done';
 async function run(fn:()=>Promise<unknown>){if(flight.current)return;flight.current=true;setBusy(true);setError('');try{await fn();}catch(e){setError(resourceError(e instanceof Error?e.message:'事件配置失败'));}finally{setPending(client.pending());flight.current=false;setBusy(false);}}
 const close=()=>{if(pending?.source)onSaved();onClose();};
 const save=()=>{if(!locked&&available&&!sources.error)void run(()=>client.start({source:source==='new'?'':source,sourceName,name,service,credential}));};
 const label=pending?.uncertain?'核实原事件配置':pending?'继续保存事件配置':'保存事件配置';
 return <Modal open title="配置外部事件接入" width={720} scrollBody dismissible={!busy} onClose={close} footer={<><Button variant="secondary" disabled={busy} onClick={close}>关闭</Button>{complete?<Button onClick={()=>{client.finish();onSaved();onClose();}}>完成配置</Button>:<Button busy={busy} disabled={busy||(!pending&&(!available||!source||!name.trim()||!service.trim()||source==='new'&&!sourceName.trim()||!!sources.error))} onClick={()=>pending?void run(()=>pending.uncertain?client.recover():client.continue()):save()}>{label}</Button>}</>}>
  <div className="stack">
   {error&&<Alert tone="red">{error}</Alert>}
   {pending?<Alert tone={complete?'green':'amber'} title={complete?'事件配置已保存':pending.uncertain?'原操作待核实':'已核实当前步骤'}>
    <p>{pending.input.name}</p>{pending.source&&<p>来源：{pending.source.name} · {pending.source.id}</p>}
    <p>绑定：{pending.bindingId} · 修订 1</p>{pending.capability&&<p>候选：{pending.capability.name} · {pending.capability.id}</p>}
    {!complete&&<p>当前步骤：{{source:'登记来源',binding:'保存回调配置',candidate:'登记候选',done:'完成'}[pending.phase]}</p>}
   </Alert>:<form className="stack" onSubmit={e=>{e.preventDefault();save();}}>
    <Field label="事件名称" required><Input aria-label="事件名称" value={name} maxLength={160} disabled={locked} onChange={e=>setName(e.target.value)}/></Field>
    <Field label="来源系统" required><Select aria-label="来源系统" value={source} disabled={locked||sources.loading} onChange={e=>{setSource(e.target.value);setCredential('');}}><option value="">选择事件来源</option><option value="new">登记新事件来源</option>{sources.rows.filter(r=>r.source==='api'&&r.fields.kind==='event'&&r.status==='enabled').map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field>
    {source==='new'&&<Field label="来源名称" required><Input aria-label="来源名称" value={sourceName} maxLength={160} disabled={locked} onChange={e=>setSourceName(e.target.value)}/></Field>}
    <Field label="服务身份 ID" required hint="已登记的机器主体，不使用人员 ID。"><Input aria-label="服务身份 ID" value={service} disabled={locked} onChange={e=>setService(e.target.value)}/></Field>
    {source&&<IntegrationCredentialSelect kind="callback_secret" sourceId={source==='new'?undefined:source} value={credential} disabled={locked} onChange={setCredential} onAvailable={setAvailable}/>}
    <Field label="运行环境"><Input readOnly value="测试环境"/></Field>
    <Field label="回调地址"><Input readOnly value="/v1/capability-invocations/{invocation_id}/callbacks"/></Field>
    <p className="muted">HMAC-SHA256 签名；按 event_id 去重，按 invocation_id 和固定版本关联。</p>
   </form>}
   {sources.error&&<ErrorState message={resourceError(sources.error)} onRetry={sources.reload}/>}
  </div>
 </Modal>;
}
