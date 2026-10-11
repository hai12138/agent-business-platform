import {useCallback,useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {credentialError,credentialTargetAllows,ModelCredentialsClient,type ConnectionTest,type CredentialState,type CredentialTarget} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {useAccessGrant} from '../ui/access';
import {Alert,Button,Field,Skeleton,Textarea} from '../ui/components';
import {ManualModelProbe} from './ManualModelProbe';

const client=new ModelCredentialsClient(platform.http);
const stateLabels:Record<CredentialState['status'],string>={missing:'尚未录入',available:'临时可用',expired:'已过期，请重新录入',revoked:'已撤销',unavailable:'当前进程不可用，请重新录入'};
const testLabels:Record<ConnectionTest['status'],string>={accepted:'已受理，尚无测试结果',passed:'连接测试通过',failed:'测试失败',unknown:'结果未知，请勿重复提交',blocked:'测试被拒绝；已发送请求不能撤回'};
/** This component is mounted only for one saved TEST revision, inside the existing model dialog. */
export function RealModelCredentials({row,generation,onChanged,onReload,onClose}:{row:MetadataRecord<ModelConfiguration>;generation:number;onChanged:(state:CredentialState)=>void;onReload:()=>void;onClose:()=>void}){
  const secretInput=useRef<HTMLInputElement>(null),active=useRef(false),locked=useRef(false),readSequence=useRef(0);
  const [hasSecret,setHasSecret]=useState(false),[reason,setReason]=useState(''),[busy,setBusy]=useState(false),[loading,setLoading]=useState(false);
  const [state,setState]=useState<CredentialState>(),[test,setTest]=useState<ConnectionTest>();
  const [error,setError]=useState(''),[denied,setDenied]=useState(false),[mustRefresh,setMustRefresh]=useState(false),[testRequested,setTestRequested]=useState(false);
  const registryRead=useAccessGrant({resource_type:'model_registry',action:'read',resource_id:row.id});
  const registryUpdate=useAccessGrant({resource_type:'model_registry',action:'update',resource_id:row.id});
  const credentialRead=useAccessGrant({resource_type:'model_credential',action:'read',resource_id:row.id});
  const provision=useAccessGrant({resource_type:'model_credential',action:'provision',resource_id:row.id});
  const use=useAccessGrant({resource_type:'model_credential',action:'use',resource_id:row.id});
  const revoke=useAccessGrant({resource_type:'model_credential',action:'revoke',resource_id:row.id});
  const testConnection=useAccessGrant({resource_type:'model_registry',action:'test_connection',resource_id:row.id});
  const readable=credentialTargetAllows(row,'read')&&registryRead&&credentialRead;
  const writable=credentialTargetAllows(row,'provision')&&readable&&registryUpdate&&provision&&(state?.status==='missing'||use)&&!denied;
  const testable=credentialTargetAllows(row,'test')&&readable&&use&&testConnection;
  const secureEntry=typeof window!=='undefined'&&window.location.protocol==='https:'&&window.isSecureContext;
  const clearSecret=useCallback(()=>{if(secretInput.current)secretInput.current.value='';setHasSecret(false);setReason('');},[]);
  const current=useCallback(()=>active.current&&generation===accessToken.snapshot(),[generation]);
  const fail=useCallback((failure:unknown)=>{
    clearSecret();if(!current())return;
    const safe=credentialError(failure);setError(safe.message);setMustRefresh(true);
    if(safe.code==='permission'){setDenied(true);setState(undefined);setTest(undefined);}
  },[clearSecret,current]);
  useEffect(()=>{
    active.current=true;
    const input=secretInput.current;
    const unsubscribe=accessToken.subscribe(()=>{if(input)input.value='';});
    return()=>{active.current=false;readSequence.current++;if(input)input.value='';unsubscribe();};
  },[]);
  useEffect(()=>{if(!writable)clearSecret();},[writable,clearSecret]);
  const load=useCallback(async()=>{
    if(!readable||locked.current)return;
    const sequence=++readSequence.current;setLoading(true);setError('');
    try{const result=await client.state(row);if(current()&&sequence===readSequence.current){setState(result);setMustRefresh(false);setDenied(false);}}
    catch(failure){if(current()&&sequence===readSequence.current)fail(failure);}
    finally{if(current()&&sequence===readSequence.current)setLoading(false);}
  },[readable,row,current,fail]);
  useEffect(()=>{void load();return()=>{readSequence.current++;};},[load]);
  async function command(kind:'provision'|'revoke'|'test'|'refresh'){
    if(locked.current||loading||!current())return;
    if(kind==='provision'&&(!writable||!secureEntry||!hasSecret||!reason.trim()||mustRefresh)||kind==='revoke'&&(!readable||!registryUpdate||!revoke||!state?.generation||!reason.trim()||mustRefresh)||kind==='test'&&(!testable||state?.status!=='available'||!['synthetic','provider'].includes(state.test_admission)||testRequested||mustRefresh)||kind==='refresh'&&(!readable||!testConnection||!state||!test))return;
    locked.current=true;readSequence.current++;setBusy(true);setError('');
    try{
      if(kind==='provision'){
        const pending=client.provision(row,secretInput.current?.value??'',reason,crypto.randomUUID());
        clearSecret();
        const result=await pending;if(current())onChanged(result);
      }else if(kind==='revoke'&&state){
        clearSecret();const result=await client.revoke(row,state,reason,crypto.randomUUID());if(current())onChanged(result);
      }else if(kind==='test'&&state){
        clearSecret();setTestRequested(true);
        const result=await client.startTest(row,state,crypto.randomUUID());if(current())setTest(result);
      }else if(kind==='refresh'&&state&&test){
        const result=await client.test(row,state,test.id);if(current())setTest(result);
      }
    }catch(failure){fail(failure);}
    finally{clearSecret();locked.current=false;if(current())setBusy(false);}
  }
  const close=()=>{clearSecret();onClose();};
  return <div className="model-credentials-form stack">
    <p className="muted">基本配置已保存。API Key 单独授权，保存不会调用模型。</p>
    <Alert>TEST 临时凭据仅保存在后端进程内存，不回显、不落盘。有效期 30 分钟，到期不可用。服务重启后需本人重新填写。</Alert>
    <p>模型：{row.configuration.name} · 已保存修订 {row.revision}</p><p className="muted">Provider：{row.configuration.provider} · Model ID：{row.configuration.model_id}。请使用该模型供应商签发的 API Key；平台登录密码不是 API Key。</p>
    {!secureEntry&&readable&&<Alert tone="amber">安全录入需要可信 HTTPS 页面。当前不可填写或提交 API Key。</Alert>}
    {!readable?<Alert tone="amber">模型配置已保存。密钥读取权限尚未确认或未授予，请联系访问管理员。模型配置与 API Key 分别授权。</Alert>:loading?<Skeleton rows={1}/>:state&&<p role="status">凭据状态：{stateLabels[state.status]}{state.expires_at&&<> · 到期 {state.expires_at}</>}</p>}
    {row.disabled&&<Alert tone="amber">模型已停用；可读取凭据状态或撤销当前凭据，不能录入或发起连接测试。</Alert>}
    {readable&&!writable&&!row.disabled&&<Alert tone="amber">当前不可录入 API Key；录入权限尚未确认或未授予，请联系访问管理员。</Alert>}
    <details className="model-config-help"><summary>查看独立权限要求</summary><p>读取：model_registry/read、model_credential/read。录入：需 model_registry/read、update 与 model_credential/read、provision、use 的共同授权。测试：model_registry/test_connection、model_credential/use。撤销：model_registry/update、model_credential/revoke。服务端逐次核验权限和凭据本人归属。</p></details>
    <section className="stack" aria-label="录入 API Key"><h3>1. 录入 API Key</h3>
    <Field label="API Key（仅写入）" required hint="仅在此密码字段填写；不要写入说明、模型配置或浏览器存储。">
      <input ref={secretInput} className="input" type="password" placeholder="由本人粘贴 API Key；保存后清空" autoComplete="new-password" autoCapitalize="none" autoCorrect="off" spellCheck={false} data-lpignore="true" data-1p-ignore="true" maxLength={4096} disabled={!writable||!secureEntry||busy||loading||mustRefresh} onChange={event=>setHasSecret(event.currentTarget.value.length>0)}/>
    </Field>
    {readable&&<Field label="操作说明" required hint="请勿填写密钥；审计仅记录固定操作描述。"><Textarea value={reason} maxLength={500} disabled={busy} onChange={event=>setReason(event.currentTarget.value)}/></Field>}
    {error&&<Alert tone="red">{error}</Alert>}
    {readable&&<CredentialControls row={row} state={state} busy={busy} loading={loading} readable={readable} writable={writable} registryUpdate={registryUpdate} revoke={revoke} secureEntry={secureEntry} hasSecret={hasSecret} reason={reason} mustRefresh={mustRefresh} onCommand={kind=>void command(kind)} onRead={()=>{clearSecret();void load();}}/>}
    </section>
    <section className="stack" aria-label="连接测试">
      <h3>2. 连接测试</h3>
      {state&&state.test_admission==='unconfigured'&&<ManualModelProbe key={state.generation} row={row} state={state} generation={generation} allowed={!!readable&&!!use&&!!testConnection}/>}
      {!testable&&<p className="muted">测试权限尚未确认或未授予，当前不可测试。</p>}
      <p className="muted">真实测试可能产生费用，需另行确认供应商、预算和发送内容。保存配置或密钥不会授权调用。</p>
      {state?.test_admission==='synthetic'?<Alert>当前仅允许合成传输测试，不联系供应商、不证明真实连接或模型能力。</Alert>:state?.test_admission==='provider'?<Alert>已配置本次 Provider 测试准入；点击后将执行一次获准的固定探针，可能产生费用，结果未知时不会重试。</Alert>:!state&&<p>测试准入状态尚未确认，当前不可测试。</p>}
      {state?.test_admission!=='unconfigured'&&<Button disabled={busy||loading||!testable||state?.status!=='available'||!['synthetic','provider'].includes(state.test_admission)||testRequested||mustRefresh} onClick={()=>void command('test')}>{state?.test_admission==='provider'?'执行一次已准入连接测试':state?.test_admission==='synthetic'?'执行一次合成连接测试':'连接测试（待确认）'}</Button>}
      {testRequested&&!test&&<Alert tone="amber">测试已提交或结果未知；不会自动重试。未取得测试 ID 时，请核对服务端记录。</Alert>}
      {test&&<><p role="status">{testLabels[test.status]} · 已计入尝试 {test.attempt_count} 次</p><p>证据：{test.evidence_kind==='real_provider'?'真实 Provider':test.evidence_kind==='synthetic_transport'?'合成传输':'尚无成功证据'}</p><p>测试 ID：{test.id} · 修订 {test.registry_revision}</p><Button variant="secondary" disabled={busy||loading||!readable||!testConnection} onClick={()=>void command('refresh')}>读取测试状态</Button></>}
      <p className="muted">测试结果仅属于当前修订和凭据版本；不代表能力已验证、策略生效或 Agent 可执行。</p>
    </section>
    <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={()=>{clearSecret();onReload();}}>重新读取模型修订</Button><Button variant="secondary" onClick={close}>取消并清空输入</Button></footer>
  </div>;
}

/** Presentational controls retain the target guard even when permission hints are optimistic. */
export function CredentialControls({row,state,busy,loading,readable,writable,registryUpdate,revoke,secureEntry,hasSecret,reason,mustRefresh,onCommand,onRead}:{row:CredentialTarget;state?:CredentialState;busy:boolean;loading:boolean;readable:boolean;writable:boolean;registryUpdate:boolean;revoke:boolean;secureEntry:boolean;hasSecret:boolean;reason:string;mustRefresh:boolean;onCommand:(kind:'provision'|'revoke')=>void;onRead:()=>void}){
  return <div className="actions">
    <Button busy={busy} disabled={!credentialTargetAllows(row,'provision')||!writable||!secureEntry||!hasSecret||!reason.trim()||loading||mustRefresh} onClick={()=>onCommand('provision')}>保存为临时凭据引用</Button>
    <Button variant="danger" disabled={!credentialTargetAllows(row,'revoke')||busy||loading||!readable||!registryUpdate||!revoke||!state?.generation||state.status==='revoked'||!reason.trim()||mustRefresh} onClick={()=>onCommand('revoke')}>撤销当前凭据</Button>
    <Button variant="secondary" disabled={!credentialTargetAllows(row,'read')||busy||loading||!readable} onClick={onRead}>读取凭据状态</Button>
  </div>;
}
