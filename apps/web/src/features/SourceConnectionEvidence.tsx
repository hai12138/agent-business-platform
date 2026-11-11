import { formatDateTime } from '../ui/datetime';
import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import type {RecordModel} from '../data/contracts';
import {connectionEvidence,type ConnectionEvidence} from '../data/integration-evidence';
import {platform} from '../data/service';
import {Alert,Badge,Button} from '../ui/components';
import {Link} from '../ui/router';
import {resourceError} from './resource-display';

const sessionStamp=()=>accessToken.sessionSnapshot()+':'+accessToken.availabilitySnapshot();
export function SourceConnectionEvidence({source}:{source:RecordModel}){
 const [rows,setRows]=useState<ConnectionEvidence[]>([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[tick,setTick]=useState(0);
 const session=useSyncExternalStore(accessToken.subscribe,sessionStamp,sessionStamp);
 useEffect(()=>{
  let active=true;setLoading(true);setRows([]);setError('');
  void Promise.all([platform.get('data-sources',source.id),platform.http.integrations.bindings(source.id),platform.http.integrations.list('capabilities')]).then(([current,bindings,capabilities])=>{
   const result=connectionEvidence(current,bindings,capabilities);
   if(active&&sessionStamp()===session){setRows(result);setLoading(false);}
  }).catch(reason=>{if(active){setError(resourceError(reason instanceof Error?reason.message:'读取连接证据失败'));setLoading(false);}});
  return()=>{active=false;};
 },[source.id,source.revision,session,tick]);
 return <section className="stack" aria-label="连接与测试证据">
  <h3>连接与测试证据</h3>
  {loading?<p>正在读取…</p>:error?<Alert tone="red">{error}</Alert>:!rows.length?<p>尚未保存连接配置。</p>:rows.map(row=><div className="resource-note" key={row.id+'@'+row.revision}>
   <p><Badge tone={row.enabled?'blue':'muted'}>{row.enabled?'已配置':'已停用'}</Badge> 修订 {row.revision}{!row.latest&&' · 历史配置'}</p>
   <p style={{overflowWrap:'anywhere'}}>{row.endpoint}</p>
   {row.tests.length?row.tests.map(test=><div key={test.capabilityKey}>
    <Link href={'/resources/capabilities?selected='+test.capabilityKey}>{test.name}</Link>
    <p>{row.kind==='event'?'签名样本验证':'契约测试'}{test.passed?'通过':'未通过'} · {formatDateTime(test.testedAt)}</p>
    <small style={{overflowWrap:'anywhere'}}>{test.reference}</small>
   </div>):<p className="muted">此配置尚无已采用的测试证据。</p>}
  </div>)}
  {!loading&&<Button variant="secondary" onClick={()=>setTick(value=>value+1)}>刷新连接证据</Button>}
 </section>;
}
