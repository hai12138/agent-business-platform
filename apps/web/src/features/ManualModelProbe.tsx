import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {credentialError,readConnectionTest,type ConnectionTest,type CredentialState} from '../data/model-credentials';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {Alert,Button} from '../ui/components';
import {ModelProbeReadiness} from './ModelProbeReadiness';
import { randomId } from '../data/webcrypto';

export function supportsManualProbe(config:ModelConfiguration){
  return config.environment==='TEST'&&config.type==='Chat'&&config.location==='cloud'
    &&config.provider==='DeepSeek'&&/^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$/.test(config.model_id)
    &&config.endpoint==='https://api.deepseek.com/chat/completions';
}
const bailianPaths=['/compatible-mode/v1','/compatible-mode/v1/chat/completions','/compatible-mode/v1/embeddings','/compatible-mode/v1/reranks'];
export function bailianConfigured(config:ModelConfiguration){
  if(config.environment!=='TEST'||config.location!=='cloud'||config.provider!=='阿里百炼')return false;
  if(!['Chat','Embedding','Vision','Reranker'].includes(config.type))return false;
  if(!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$/.test(config.model_id))return false;
  try{
    const url=new URL(config.endpoint);
    return url.protocol==='https:'&&url.hostname==='dashscope.aliyuncs.com'&&url.port===''&&url.username===''&&url.search===''&&url.hash===''&&bailianPaths.includes(url.pathname.replace(/\/$/,''));
  }catch{return false;}
}
export function bailianOperation(config:ModelConfiguration){
  const path=new URL(config.endpoint).pathname.replace(/\/$/,'');
  if(path!=='/compatible-mode/v1')return 'https://dashscope.aliyuncs.com'+path;
  const suffix=config.type==='Embedding'?'/embeddings':config.type==='Reranker'?'/reranks':'/chat/completions';
  return 'https://dashscope.aliyuncs.com/compatible-mode/v1'+suffix;
}
export function openaiCompatibleConfigured(config:ModelConfiguration){
  // The DeepSeek branch claims its exact endpoint first; non-Chat types stay unsupported.
  if(config.provider==='DeepSeek'&&config.endpoint==='https://api.deepseek.com/chat/completions')return false;
  if(config.environment!=='TEST'||!['Chat','Embedding','Reranker'].includes(config.type)||!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$/.test(config.model_id)||config.endpoint.split('').some(char=>char.charCodeAt(0)<=32))return false;
  try{
    const url=new URL(config.endpoint);
    if(url.username!==''||url.password!==''||url.search!==''||url.hash!=='')return false;
    if(url.port!==''&&(Number(url.port)<1||Number(url.port)>65535))return false;
    // url.hostname is normalized (127.1 becomes 127.0.0.1); judge the raw authority.
    const authority=config.endpoint.match(/^https?:\/\/([^/?#]+)/i)?.[1]??'';
    const host=authority.replace(/:\d+$/,'').toLowerCase();
    const loopback=host==='localhost'||host==='127.0.0.1'||host==='[::1]';
    if(url.protocol==='https:')return config.location==='cloud';
    return url.protocol==='http:'&&loopback&&config.location==='local';
  }catch{return false;}
}
export function openaiOperation(config:ModelConfiguration){
  const suffix=config.type==='Chat'?'/chat/completions':config.type==='Embedding'?'/embeddings':config.type==='Reranker'?'/rerank':'';
  return config.endpoint.replace(/\/+$/,'')+suffix;
}
export interface ProbeQuote {
  offer_hash:string;
  offer:{registry_id:string;registry_revision:number;credential_generation:string;policy_id:string;policy_revision:number;operator_policy_hash:string;protocol:'deepseek-chat/1'|'dashscope-compatible/1'|'openai-compatible/1';endpoint:string;model_id:string;currency:string;max_cost_minor_units:number;attempts:1;expires_at:string;probe:'Synthetic connection check'};
}
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const digest=/^[0-9a-f]{64}$/;
export function readProbeQuote(value:unknown,row:MetadataRecord<ModelConfiguration>,state:CredentialState):ProbeQuote{
  if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('invalid probe quote');
  const envelope=value as Record<string,unknown>;
  if(Object.keys(envelope).sort().join(',')!=='offer,offer_hash'||typeof envelope.offer_hash!=='string'||!digest.test(envelope.offer_hash)||!envelope.offer||typeof envelope.offer!=='object'||Array.isArray(envelope.offer))throw new Error('invalid probe quote');
  const o=envelope.offer as Record<string,unknown>;
  const keys=['registry_id','registry_revision','credential_generation','policy_id','policy_revision','operator_policy_hash','protocol','endpoint','model_id','currency','max_cost_minor_units','attempts','expires_at','probe'];
  const deepseek=o.protocol==='deepseek-chat/1'&&supportsManualProbe(row.configuration)&&o.endpoint===row.configuration.endpoint;
  const bailian=o.protocol==='dashscope-compatible/1'&&bailianConfigured(row.configuration)&&o.endpoint===bailianOperation(row.configuration);
  const openai=o.protocol==='openai-compatible/1'&&openaiCompatibleConfigured(row.configuration)&&o.endpoint===openaiOperation(row.configuration);
  if(Object.keys(o).length!==keys.length||keys.some(k=>!Object.hasOwn(o,k))||!(deepseek||bailian||openai)
    ||o.registry_id!==row.id||o.registry_revision!==row.revision||o.credential_generation!==state.generation
    ||typeof o.policy_id!=='string'||!uuid.test(o.policy_id)||!Number.isSafeInteger(o.policy_revision)||Number(o.policy_revision)<1
    ||typeof o.operator_policy_hash!=='string'||!digest.test(o.operator_policy_hash)
    ||o.model_id!==row.configuration.model_id||o.attempts!==1||o.probe!=='Synthetic connection check'
    ||typeof o.currency!=='string'||!/^[A-Z]{3}$/.test(o.currency)||!Number.isSafeInteger(o.max_cost_minor_units)||Number(o.max_cost_minor_units)<1||Number(o.max_cost_minor_units)>1000000
    ||typeof o.expires_at!=='string'||!Number.isFinite(Date.parse(o.expires_at))||Date.parse(o.expires_at)<=Date.now())throw new Error('invalid probe quote');
  return value as ProbeQuote;
}

export function ManualModelProbe({row,state,generation,allowed}:{row:MetadataRecord<ModelConfiguration>;state:CredentialState;generation:number;allowed:boolean}){
  const [readinessRefresh,setReadinessRefresh]=useState(0);
  const [quote,setQuote]=useState<ProbeQuote>(),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<ConnectionTest>(),[submitted,setSubmitted]=useState(false);
  const lock=useRef(false),active=useRef(true);
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  const current=()=>active.current&&accessToken.snapshot()===generation;
  const supported=supportsManualProbe(row.configuration)||bailianConfigured(row.configuration)||openaiCompatibleConfigured(row.configuration);
  const canStart=allowed&&supported&&!row.disabled&&state.status==='available'&&!!state.generation;
  const path='/model-registry/'+row.id+'/connection-tests';
  async function run(action:'quote'|'confirm'|'refresh'){
    if(lock.current||!allowed||!current())return;
    if(action!=='refresh'&&(!canStart||submitted))return;
    if(action==='confirm'&&(!quote||!confirmed||submitted||Date.parse(quote.offer.expires_at)<=Date.now()))return;
    if(action==='refresh'&&!result)return;
    lock.current=true;setBusy(true);setError('');
    try{
      if(action==='quote'){
        setQuote(undefined);setConfirmed(false);
        const next=readProbeQuote(await platform.http.request(path+'/offer'),row,state);
        if(current()){setQuote(next);setConfirmed(false);}
      }else if(action==='confirm'&&quote&&state.generation){
        setSubmitted(true);
        const value=await platform.http.request(path+'/confirm','POST',{expected_revision:row.revision,credential_generation:state.generation,idempotency_key:randomId(),offer_hash:quote.offer_hash,confirmed:true});
        const test=readConnectionTest(value,row.id,row.revision,state.generation);
        if(current())setResult(test);
      }else if(result){
        const test=readConnectionTest(await platform.http.request(path+'/'+result.id),row.id,result.registry_revision,result.credential_generation,result.id);
        if(current())setResult(test);
      }
    }catch(failure){if(current()){setReadinessRefresh(n=>n+1);setError(action==='quote'?'尚未生成测试确认，请查看上方就绪检查的具体缺项。未发起模型调用。':credentialError(failure).message);}}
    finally{lock.current=false;if(current())setBusy(false);}
  }
  if(!supported)return <Alert tone="amber">当前配置不支持真实连接测试，仅可保存。真实测试适配器支持 DeepSeek deepseek-chat/1、阿里百炼兼容模式与 OpenAI 兼容协议。</Alert>;
  return <div className="stack" aria-label="单次连接探针确认">
    <ModelProbeReadiness key={generation+':'+row.id+':'+row.revision} row={row} generation={generation} refreshKey={readinessRefresh}/>
    <p>读取确认内容不会调用模型。只有下方明确确认并点击，才提交一次固定探针；不会执行历史测试或业务分析助手任务。</p>
    <Button variant="secondary" disabled={!canStart||busy||submitted} onClick={()=>void run('quote')}>读取本次测试条件</Button>
    {quote&&<Alert><p>目标：{quote.offer.endpoint} · {quote.offer.model_id}</p><p>发送内容：{quote.offer.probe}（公开级别合成内容，附固定结构化响应要求）</p><p>费用上限：{quote.offer.max_cost_minor_units} 最小货币单位（{quote.offer.currency}）；最多 1 次，不自动重试。有效至 {formatDateTime(quote.offer.expires_at)}。</p><label><input type="checkbox" checked={confirmed} disabled={busy||submitted} onChange={e=>setConfirmed(e.target.checked)}/>我确认向上述目标发送固定探针，并接受本次费用上限。</label></Alert>}
    <Button disabled={!canStart||busy||submitted||!confirmed||!quote||Date.parse(quote.offer.expires_at)<=Date.now()} onClick={()=>void run('confirm')}>确认并执行一次连接测试</Button>
    {error&&<Alert tone="amber">{error}</Alert>}
    {submitted&&!result&&<Alert tone="amber">结果待核实，请读取原记录，勿重复提交。</Alert>}
    {result&&<><p role="status">{({accepted:'已受理，请读取结果；刷新不会重新发送',passed:'固定探针通过',failed:'探针失败',unknown:'结果未知；不自动重试，保留费用预留',blocked:'当前权限、配置或安全准入不允许完成本次探针'})[result.status]}</p><p>证据：{result.evidence_kind==='real_provider'?'供应商执行回执':result.evidence_kind==='synthetic_transport'?'合成测试，未连接真实供应商':'尚无成功证据'} · 测试 ID：{result.id}</p><Button variant="secondary" disabled={busy||!allowed} onClick={()=>void run('refresh')}>读取本次测试结果</Button></>}
  </div>;
}
