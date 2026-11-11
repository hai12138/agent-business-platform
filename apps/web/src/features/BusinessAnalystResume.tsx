import { formatDateTime } from '../ui/datetime';
import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import type {AccountLabel} from '../data/account-labels';
import type {AnalystConversation} from '../data/analyst-contract';
import {createAnalystWorkspace} from '../data/analyst-workspace';
import {HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {useCurrentSubjectId} from '../data/use-current-subject';
import {useAccountLabels} from '../ui/use-account-labels';
import {Alert,Button} from '../ui/components';
import {Link} from '../ui/router';

const analyst=createAnalystWorkspace(platform);
const apiMode=()=>platform.modeFor('businesses')==='api';
/** Discovery reads every retained conversation of this exact Business; writes stay owner-only. */
export function BusinessAnalystResume({businessId}:{businessId:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const scope=businessId+':'+generation;
  const [version,setVersion]=useState(0);
  const [result,setResult]=useState<{scope:string;rows:AnalystConversation[];error:string}>();
  const api=apiMode(),subjectId=useCurrentSubjectId(api);
  const labels=useAccountLabels(result?.rows.map(row=>row.owner_id)??[],api&&!!result&&!result.error);
  useEffect(()=>{
    let active=true;
    setResult(undefined);
    void analyst.list(businessId).then(rows=>{if(active&&accessToken.snapshot()===generation)setResult({scope,rows,error:''});})
      .catch(reason=>{if(active&&accessToken.snapshot()===generation)setResult({scope,rows:[],error:reason instanceof HttpResponseError?'无法读取业务分析会话（状态码：'+reason.status+'）'+(reason.status===401?'，请重新登录。':reason.status===403?'，请联系管理员核对权限。':'，请稍后重新读取。'):'无法读取业务分析会话，请重新读取；不会发起模型调用。'});});
    return()=>{active=false;};
  },[businessId,generation,scope,version]);
  if(!result||result.scope!==scope)return <p className="muted" role="status">正在读取业务分析会话…</p>;
  if(result.error)return <Alert tone="amber">{result.error}<Button variant="secondary" onClick={()=>setVersion(value=>value+1)}>重新读取会话</Button></Alert>;
  if(!result.rows.length)return <p className="muted">此业务暂无分析会话。</p>;
  const creator=(ownerId:string)=>{
    if(ownerId===subjectId)return '你';
    const label:AccountLabel|undefined=labels.get(ownerId);
    return label?.status==='available'?label.username:'其他人员';
  };
  const latest=result.rows[0];
  const link=(row:AnalystConversation)=>{
    const own=!api||row.owner_id===subjectId;
    return <Link href={'/businesses/new?analyst='+encodeURIComponent(row.id)}>{own&&row.status==='active'?'继续业务分析':'查看业务分析记录'}</Link>;
  };
  const by=(row:AnalystConversation)=>api?' · 创建人：'+creator(row.owner_id):'';
  return <div className="stack">{link(latest)}{by(latest)}{result.rows.length>1&&<details><summary>其他分析会话（{result.rows.length-1}）</summary>{result.rows.slice(1).map(row=><p key={row.id}>{link(row)}{by(row)} · {formatDateTime(row.created_at)}</p>)}</details>}</div>;
}
