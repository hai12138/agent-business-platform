import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {credentialError,ModelCredentialsClient,readConnectionTest,type ConnectionTest,type CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readProbeReadiness,readinessLabels,readinessMessages} from '../data/probe-readiness';
import {platform} from '../data/service';
import {readModelQualification} from '../data/model-execution';
import {Alert,Button} from '../ui/components';
import {readProbeQuote,type ProbeQuote} from './ManualModelProbe';

const credentials=new ModelCredentialsClient(platform.http);
export function ModelFormConnection({row,generation,dirty,saving=false,onSaveForTest,onRevoked}:{row:MetadataRecord<ModelConfiguration>;generation:number;dirty:boolean;saving?:boolean;onSaveForTest?:()=>Promise<void>;onRevoked?:()=>Promise<void>}){
  const [state,setState]=useState<CredentialState>(),[quote,setQuote]=useState<ProbeQuote>(),[result,setResult]=useState<ConnectionTest>(),[eligible,setEligible]=useState(false),[diagnostic,setDiagnostic]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[submitted,setSubmitted]=useState(false);
  const active=useRef(true),lock=useRef(false);
  const target=row.id+':'+row.revision+':'+generation,targetRef=useRef(target);targetRef.current=target;
  const [revokeConfirm,setRevokeConfirm]=useState(false);
  const current=()=>active.current&&accessToken.snapshot()===generation&&targetRef.current===target;
  const path='/model-registry/'+row.id+'/connection-tests';
  async function refresh(){
    setEligible(false);setQuote(undefined);setResult(undefined);setDiagnostic('');setError('');
    const qualification=readModelQualification(await platform.http.request(path+'/qualification'),row);
    if(!current())return;
    const value=qualification.credential;setState(value);
    if(qualification.test&&value.generation){
      const test=readConnectionTest(qualification.test,row.id,row.revision,value.generation);
      setResult(test);
      setSubmitted(true);
      setEligible(qualification.runtime_eligible===true&&test.status==='passed'&&!!test.provider_completion_id);
      const code=qualification.diagnostic_code;
      setDiagnostic(code==='invalid_key'?'供应商拒绝了 API Key，请在此更换。':code==='timeout'?'请求超时，结果未知；不会自动重试。':code==='unknown'?'结果未知；保留费用预留，不自动重试。':'');
    }
    if(value.status==='available'&&!row.disabled){
      try{const next=readProbeQuote(await platform.http.request(path+'/offer'),row,value);if(current())setQuote(next);}
      catch{await blockers();}
    }else if(!row.disabled){await blockers();}
  }
  async function blockers(){
    try{
      const status=readProbeReadiness(await platform.http.request(path+'/readiness'),row.id,row.revision);
      if(current())setError(status.checks.filter(c=>c.status!=='ready').map(c=>readinessLabels[c.key]+'：'+readinessMessages[c.code]).join('；')+'。保存配置不受影响，尚未发送测试。');
    }catch{if(current())setError('未取得可确认的测试条件。请先保存 API Key；服务器的型号、价格、调用额度与数据外发设置需由部署管理员配置。保存配置不受影响。');}
  }
  useEffect(()=>{active.current=true;void refresh().catch(()=>{if(current())setError('无法读取当前凭据和测试状态，请重新打开配置。');});return()=>{active.current=false;};},[row.id,row.revision,generation]);
  async function test(){
    if(lock.current||!current()||saving||row.disabled)return;
    if(dirty&&onSaveForTest){await onSaveForTest();return;}
    if(submitted)return;
    if(!state?.generation||state.status!=='available'||!quote||Date.parse(quote.offer.expires_at)<=Date.now()){
      lock.current=true;setBusy(true);try{await refresh();}catch{if(current())setError('预检读取失败，尚未发送测试；请稍后重试预检。');}finally{lock.current=false;if(current())setBusy(false);}return;
    }
    lock.current=true;setBusy(true);setSubmitted(true);setError('');
    try{
      const value=await platform.http.request(path+'/confirm','POST',{expected_revision:row.revision,credential_generation:state.generation,idempotency_key:crypto.randomUUID(),offer_hash:quote.offer_hash,confirmed:true});
      const test=readConnectionTest(value,row.id,row.revision,state.generation);
      if(current()){
        setResult(test);setEligible(false);
        const qualification=readModelQualification(await platform.http.request(path+'/qualification'),row);
        if(current()){setState(qualification.credential);setEligible(qualification.runtime_eligible);}
      }
    }catch(failure){if(current())setError(credentialError(failure).message);}
    finally{lock.current=false;if(current())setBusy(false);}
  }
  async function revoke(){
    if(lock.current||!current()||!state?.generation||!revokeConfirm||saving||dirty)return;
    lock.current=true;setBusy(true);setError('');
    try{await credentials.revoke(row,state,'Explicit credential removal',crypto.randomUUID());if(current()){setEligible(false);setResult(undefined);setQuote(undefined);setSubmitted(true);setState({...state,status:'revoked'});setRevokeConfirm(false);setError('API Key 已撤销并删除存储材料。');await onRevoked?.();}}
    catch(failure){if(current())setError(credentialError(failure).message);}
    finally{lock.current=false;if(current())setBusy(false);}
  }
  return <div className="stack" aria-label="模型连接测试">
    <p className="muted">{state?.storage==='encrypted_postgres'?(state.status==='available'?'API Key 已加密持久保存，重启后可恢复；没有默认过期时间，留空保留。':'当前采用加密持久存储；Key 尚未可用，请保存或核对存储状态。'):(state?.status==='available'?`当前为临时存储，有效至 ${state.expires_at}；重启须重新输入。`:'API Key 尚未可用；旧临时记录不会自动迁移，请重新输入。')} {state?.storage==='process_memory'&&'本服务尚未启用持久化，临时 Key 最长 30 分钟。'}</p>
    {quote&&<p>测试向 {quote.offer.model_id} 发送一条固定测试内容，最多 1 次，费用上限 {testFee(quote)}。点击即确认本次调用。</p>}
    <Button variant="secondary" disabled={busy||saving||submitted&&!dirty||row.disabled} onClick={()=>void test()}>测试连接</Button>
    {dirty&&<p className="muted">点击将保存当前配置和 API Key 并检查测试条件；核对目标和费用后再确认发送。</p>}
    {row.disabled&&<p className="muted">模型已停用，请先完成独立启用操作。</p>}
    {result&&<p role="status">{result.status==='passed'?(eligible?(result.evidence_kind==='real_provider'?'测试通过，此配置可用于业务分析。':'模拟测试通过，此配置仅用于模拟业务验证。'):'测试通过；运行配置或调用额度尚未满足，当前不可调用。'):result.status==='accepted'?'测试已受理，请读取结果。':result.status==='blocked'?'测试被当前权限或安全条件阻止。':result.status==='failed'?'测试失败，请核对配置和 API Key。':'结果未知；不会自动重试。'} {result.evidence_kind==='synthetic_transport'?'当前为模拟证据，不证明供应商连通。':''}</p>}
    {diagnostic&&<Alert tone="amber">{diagnostic}</Alert>}
    {error&&<Alert tone="amber">{error}</Alert>}
    {submitted&&<Button variant="secondary" disabled={busy} onClick={()=>void refresh().catch(()=>setError('状态读取失败；不会重新发送测试。'))}>读取测试结果</Button>}
    {state?.generation&&state.status!=='revoked'&&<details><summary>撤销并删除 API Key</summary><p>停止使用当前 Key 并删除服务端存储材料，历史元信息保留；不会撤销供应商账户中的原始 Key。数据库历史备份仍可能保留密文。</p><label><input type="checkbox" checked={revokeConfirm} onChange={e=>setRevokeConfirm(e.target.checked)}/>确认撤销当前 Key</label><Button variant="secondary" disabled={busy||saving||dirty||!revokeConfirm} onClick={()=>void revoke()}>确认撤销并删除</Button></details>}
  </div>;
}

function testFee(quote:ProbeQuote){
  const formatter=new Intl.NumberFormat('zh-CN',{style:'currency',currency:quote.offer.currency});
  const digits=formatter.resolvedOptions().maximumFractionDigits??2;
  return formatter.format(quote.offer.max_cost_minor_units/10**digits);
}
