import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {credentialError,ModelCredentialsClient,readConnectionTest,type ConnectionTest,type CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {Alert,Button} from '../ui/components';
import {readProbeQuote,type ProbeQuote} from './ManualModelProbe';

const credentials=new ModelCredentialsClient(platform.http);
export function ModelFormConnection({row,generation,dirty}:{row:MetadataRecord<ModelConfiguration>;generation:number;dirty:boolean}){
  const [state,setState]=useState<CredentialState>(),[quote,setQuote]=useState<ProbeQuote>(),[result,setResult]=useState<ConnectionTest>(),[eligible,setEligible]=useState(false),[diagnostic,setDiagnostic]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[submitted,setSubmitted]=useState(false);
  const active=useRef(true),lock=useRef(false);
  const current=()=>active.current&&accessToken.snapshot()===generation;
  const path='/model-registry/'+row.id+'/connection-tests';
  async function refresh(){
    setEligible(false);setQuote(undefined);setResult(undefined);setDiagnostic('');setError('');
    const value=await credentials.state(row);
    if(!current())return;
    setState(value);
    const qualification=await platform.http.request(path+'/qualification') as Record<string,unknown>;
    if(!current())return;
    if(qualification.registry_id!==row.id||qualification.registry_revision!==row.revision||typeof qualification.runtime_eligible!=='boolean'||Object.keys(qualification).some(k=>!['registry_id','registry_revision','credential','test','runtime_eligible','evidence_kind','diagnostic_code'].includes(k)))throw new Error('invalid qualification');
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
      catch{if(current())setError('此型号的服务器运行配置尚未就绪。需要管理员确认型号、费用和外发范围后加载；保存配置不受影响。');}
    }
  }
  useEffect(()=>{active.current=true;void refresh().catch(()=>{if(current())setError('无法读取当前凭据和测试状态，请重新打开配置。');});return()=>{active.current=false;};},[row.id,row.revision,generation]);
  async function test(){
    if(lock.current||!current()||!state?.generation||!quote||dirty||submitted||row.disabled||Date.parse(quote.offer.expires_at)<=Date.now())return;
    lock.current=true;setBusy(true);setSubmitted(true);setError('');
    try{
      const value=await platform.http.request(path+'/confirm','POST',{expected_revision:row.revision,credential_generation:state.generation,idempotency_key:crypto.randomUUID(),offer_hash:quote.offer_hash,confirmed:true});
      const test=readConnectionTest(value,row.id,row.revision,state.generation);
      if(current())setResult(test);
    }catch(failure){if(current())setError(credentialError(failure).message);}
    finally{lock.current=false;if(current())setBusy(false);}
  }
  return <div className="stack" aria-label="模型连接测试">
    <p className="muted">{state?.status==='available'?`已保存临时 API Key，有效至 ${state.expires_at}。留空保留原 Key。`:'API Key 尚未可用；可保存配置后再补充。'} Key 仅保存在当前服务进程，最长 30 分钟；重启后须重新输入。</p>
    {quote&&<p>测试向 {quote.offer.model_id} 发送一条固定 Public 测试内容，最多 1 次，费用上限 {quote.offer.max_cost_minor_units} 最小货币单位（{quote.offer.currency}）。点击即确认本次调用。</p>}
    <Button variant="secondary" disabled={busy||dirty||submitted||!quote||state?.status!=='available'||row.disabled} onClick={()=>void test()}>测试连接</Button>
    {dirty&&<p className="muted">请先保存当前配置和 API Key，再测试此版本。</p>}
    {result&&<p role="status">{result.status==='passed'?(eligible?'测试通过，此精确配置可用于已授权的 LLM 调用。':'测试通过；运行配置或调用额度尚未满足，当前不可调用。'):result.status==='accepted'?'测试已受理，请读取结果。':result.status==='blocked'?'测试被当前权限或安全条件阻止。':result.status==='failed'?'测试失败，请核对配置和 API Key。':'结果未知；不会自动重试。'} {result.evidence_kind==='synthetic_transport'?'当前为模拟证据，不证明供应商连通。':''}</p>}
    {diagnostic&&<Alert tone="amber">{diagnostic}</Alert>}
    {error&&<Alert tone="amber">{error}</Alert>}
    {submitted&&<Button variant="secondary" disabled={busy} onClick={()=>void refresh().catch(()=>setError('状态读取失败；不会重新发送测试。'))}>读取测试结果</Button>}
  </div>;
}
