import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {readinessLabels,readinessMessages,readProbeReadiness,readProbeSetupPreview,type ProbeReadiness,type ProbeSetupPreview} from '../data/probe-readiness';
import {platform} from '../data/service';
import {useAccessGrant} from '../ui/access';
import {Alert,Button,Field,Input,Select} from '../ui/components';

// A10: the cumulative test cap is no longer enforced; send the contract's maximum bounds.
const UNCAPPED_TOTAL=1_000_000_000,UNCAPPED_ATTEMPTS=100;
export function ModelProbeReadiness({row,generation,refreshKey=0}:{row:MetadataRecord<ModelConfiguration>;generation:number;refreshKey?:number}){
  const [value,setValue]=useState<ProbeReadiness>(),[error,setError]=useState(''),[refresh,setRefresh]=useState(0),[setup,setSetup]=useState(false),[preview,setPreview]=useState<ProbeSetupPreview>(),[busy,setBusy]=useState(false);
  const [currency,setCurrency]=useState(''),[perCall,setPerCall]=useState(''),[expiry,setExpiry]=useState('');
  const active=useRef(false),locked=useRef(false);const admin=useAccessGrant({resource_type:'installation_admin',action:'access'});
  const path='/model-registry/'+row.id+'/connection-tests';
  const current=()=>active.current&&generation===accessToken.snapshot();
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  useEffect(()=>{let live=true;setError('');setValue(undefined);void platform.http.request(path+'/readiness').then(raw=>{const next=readProbeReadiness(raw,row.id,row.revision);if(live&&current())setValue(next);}).catch(()=>{if(live&&current())setError('暂时无法读取测试就绪状态。未发起模型调用；请刷新检查。');});return()=>{live=false;};},[path,row.id,row.revision,generation,refresh,refreshKey]);
  async function prepare(){if(locked.current||!admin||!current())return;setPreview(undefined);setError('');const date=new Date(expiry);const numbers=[Number(perCall),UNCAPPED_TOTAL,UNCAPPED_ATTEMPTS];if(!currency||!Number.isSafeInteger(numbers[0])||numbers[0]<1||numbers[0]>UNCAPPED_TOTAL||!Number.isFinite(date.getTime())||date.getTime()<=Date.now()){setError('请填写币种、正整数单次费用上限和未来有效期。');return;}locked.current=true;setBusy(true);const command={expected_revision:row.revision,currency,per_call_minor_units:numbers[0],total_minor_units:numbers[1],attempt_limit:numbers[2],expires_at:date.toISOString()};try{const next=readProbeSetupPreview(await platform.http.request(path+'/setup-preview','POST',command),row.id,command,row.configuration);if(current())setPreview(next);}catch{if(current())setError('配置草稿未生成；请核对当前模型版本、管理员权限和输入范围。未修改准入或调用模型。');}finally{locked.current=false;if(current())setBusy(false);}}
  return <section className="stack" aria-label="测试就绪检查"><h4>测试就绪检查</h4>{error&&<Alert tone="amber">{error}</Alert>}{value?<><ul>{value.checks.map(check=><li key={check.key}>{readinessLabels[check.key]}：{readinessMessages[check.code]}{check.status==='unknown'?'（待核验）':''}</li>)}</ul>{value.credential_expires_at&&<p>当前密钥到期时间：{formatDateTime(value.credential_expires_at)}。配置缺项无需通过反复录入密钥解决。</p>}</>:!error&&<p>正在读取当前模型的测试条件…</p>}
    <div className="actions"><Button variant="secondary" disabled={busy} onClick={()=>setRefresh(n=>n+1)}>刷新就绪检查</Button>{admin&&<Button variant="secondary" onClick={()=>setSetup(!setup)}>准备测试配置</Button>}</div>
    {setup&&admin&&<div className="stack"><Alert>保存草稿不产生模型费用。</Alert><Field label="币种"><Select value={currency} onChange={e=>{setCurrency(e.target.value);setPreview(undefined);}}><option value="">请选择</option><option value="CNY">人民币 CNY</option><option value="USD">美元 USD</option></Select></Field><Field label="单次费用上限（分）"><Input type="number" min={1} step={1} value={perCall} onChange={e=>{setPerCall(e.target.value);setPreview(undefined);}}/></Field><Field label="有效截止时间"><Input type="datetime-local" value={expiry} onChange={e=>{setExpiry(e.target.value);setPreview(undefined);}}/></Field><Button busy={busy} onClick={()=>void prepare()}>生成配置草稿</Button>{preview&&<Alert>草稿已生成，尚未生效。目标为当前模型修订 {preview.registry_revision}；币种 {preview.proposed.currency}，单次上限 {preview.proposed.per_call_minor_units} 分，不限测试次数。仍需核实供应商价格、批准外发范围并加载测试服务。</Alert>}</div>}
  </section>;
}
