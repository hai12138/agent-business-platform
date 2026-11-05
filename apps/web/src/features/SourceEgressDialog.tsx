import {useEffect,useState} from 'react';
import {access,accessToken,platformId} from '../data/access';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Field,Modal,Select} from '../ui/components';
import {matchesContract} from './CapabilityContractDialog';
import {resourceError} from './resource-display';

type Policy={id:string;revision:number;scope:'platform';environment:'TEST';effect:'allow';enabled:true;destinations:string[];classifications:string[];business_id:null;deployment_id:null};
type Intent={actor:string;source:string;before:Policy;after:Policy};
const storageKey=(id:string)=>'abp.integration-egress.v1:'+id;
function policy(value:unknown):Policy{
 if(!value||typeof value!=='object'||Array.isArray(value))throw Error('连接策略格式无效');
 const row=value as Policy;platformId(row.id);
 if(row.scope!=='platform'||row.environment!=='TEST'||row.effect!=='allow'||row.enabled!==true||row.business_id!==null||row.deployment_id!==null||!Number.isSafeInteger(row.revision)||row.revision<1||!Array.isArray(row.destinations)||!Array.isArray(row.classifications))throw Error('请选择已启用的 TEST 平台策略');
 row.destinations.forEach(platformId);return row;
}
export function extendTestSourcePolicy(value:unknown,sourceId:string):Policy{
 const before=policy(value);platformId(sourceId);
 if(before.destinations.includes(sourceId))throw Error('所选策略已包含此来源');
 return {...before,revision:before.revision+1,destinations:[...before.destinations,sourceId]};
}
function pending(source:string):Intent|null{const raw=sessionStorage.getItem(storageKey(source));if(!raw)return null;const item=JSON.parse(raw) as Intent;if(item.source!==source)throw Error('原连接策略记录不匹配');platformId(item.actor);policy(item.before);policy(item.after);return item;}
export function SourceEgressDialog({source,onClose}:{source:RecordModel;onClose:()=>void}){
 const [rows,setRows]=useState<Policy[]>([]),[selected,setSelected]=useState(''),[intent,setIntent]=useState(()=>pending(source.id)),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false);
 useEffect(()=>{let active=true;void(async()=>{
  const values:unknown[]=[];
  for(let offset=0;offset<10000;offset+=100){const page=await platform.http.request('/data-egress-policies?limit=100&offset='+offset);if(!Array.isArray(page))throw Error('连接策略列表无效');values.push(...page);if(page.length<100)break;if(offset===9900)throw Error('连接策略超出读取范围');}
  const policies=values.filter(value=>value&&typeof value==='object'&&!Array.isArray(value)&&Reflect.get(value,'scope')==='platform'&&Reflect.get(value,'environment')==='TEST'&&Reflect.get(value,'effect')==='allow'&&Reflect.get(value,'enabled')===true).map(policy);
  if(active){setRows(policies);setSelected(policies.length===1?policies[0].id:'');setLoading(false);}
 })().catch(reason=>{if(active){setError(resourceError(reason instanceof Error?reason.message:'读取失败'));setLoading(false);}});return()=>{active=false;};},[]);
 const current=rows.find(row=>row.id===selected),included=current?.destinations.includes(source.id);
 async function execute(){
  if(busy||done)return;setBusy(true);setError('');
  try{
   const stamp=accessToken.sessionSnapshot(),actor=await access.session();if(stamp!==accessToken.sessionSnapshot()||actor.subject_type!=='human')throw Error('会话已变化');
   if(intent){
    if(intent.actor!==actor.subject_id)throw Error('请由原操作者核实');
    const actual=policy(await platform.http.request('/data-egress-policies/'+intent.after.id));
    if(!matchesContract(actual,intent.after)||!matchesContract(intent.after,actual))throw Error('原策略更新尚未匹配，请保留记录');
   }else{
    if(!current||included)throw Error('请选择尚未包含该来源的策略');
    const actual=policy(await platform.http.request('/data-egress-policies/'+current.id));if(!matchesContract(actual,current)||!matchesContract(current,actual))throw Error('策略已变化，请重新读取');
    if(stamp!==accessToken.sessionSnapshot())throw Error('会话已变化');
    const after=extendTestSourcePolicy(current,source.id),saved={actor:actor.subject_id,source:source.id,before:current,after};
    const raw=JSON.stringify(saved);sessionStorage.setItem(storageKey(source.id),raw);if(sessionStorage.getItem(storageKey(source.id))!==raw)throw Error('无法保存原更新记录');setIntent(saved);
    let result:Policy;
    try{result=policy(await platform.http.request('/data-egress-policies/'+current.id,'PUT',{expected_revision:current.revision,policy:after}));}
    catch(reason){if(reason instanceof HttpResponseError&&[401,403,404,409,422].includes(reason.status)){sessionStorage.removeItem(storageKey(source.id));setIntent(null);}throw reason;}
    if(!matchesContract(result,after)||!matchesContract(after,result))throw Error('策略更新回执未匹配');
   }
   if(stamp!==accessToken.sessionSnapshot())throw Error('会话已变化，请核实原更新');
   sessionStorage.removeItem(storageKey(source.id));setDone(true);
  }catch(reason){setError(resourceError(reason instanceof Error?reason.message:'连接范围保存失败'));}finally{setBusy(false);}
 }
 return <Modal open scrollBody footer={<> <Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button>{!done&&<Button busy={busy} disabled={!intent&&(!current||included)} onClick={()=>void execute()}>{intent?'核实原连接范围':'加入 TEST 连接范围'}</Button>} </>} title="TEST 连接范围" onClose={onClose} dismissible={!busy}>
  <div className="stack spaced"><p>{source.name}</p>
   {intent?<p>原策略 {intent.after.id} · 修订 {intent.before.revision} → {intent.after.revision}</p>:<>
    <Field label="平台策略"><Select aria-label="平台策略" disabled={loading||busy} value={selected} onChange={event=>setSelected(event.target.value)}><option value="">选择 TEST 平台策略</option>{rows.map(row=><option key={row.id} value={row.id}>{row.id} · 修订 {row.revision}</option>)}</Select></Field>
    {current&&<p>数据范围：{current.classifications.join('、')} · 已含 {current.destinations.length} 个目标</p>}
    {included&&<Alert>所选策略已包含此来源。</Alert>}
   </>}
   {!done&&!included&&<p>将此来源加入所选策略，保留已有目标和数据范围。实际连通性由契约测试确认。</p>}
   {done&&<Alert>连接范围已核实，可继续契约测试。</Alert>}{error&&<Alert tone="red">{error}</Alert>}

  </div>
 </Modal>;
}
