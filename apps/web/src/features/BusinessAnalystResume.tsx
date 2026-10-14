import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import type {AnalystConversation} from '../data/analyst-contract';
import {createAnalystWorkspace} from '../data/analyst-workspace';
import {HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button} from '../ui/components';
import {Link} from '../ui/router';

const analyst=createAnalystWorkspace(platform);
/** Discovery reads only existing owner-visible conversations for this exact Business. */
export function BusinessAnalystResume({businessId}:{businessId:string}){
  const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
  const scope=businessId+':'+generation;
  const [version,setVersion]=useState(0);
  const [result,setResult]=useState<{scope:string;rows:AnalystConversation[];error:string}>();
  useEffect(()=>{
    let active=true;
    setResult(undefined);
    void analyst.list(businessId).then(rows=>{if(active&&accessToken.snapshot()===generation)setResult({scope,rows,error:''});})
      .catch(reason=>{if(active&&accessToken.snapshot()===generation)setResult({scope,rows:[],error:reason instanceof HttpResponseError?'无法读取业务分析会话（HTTP '+reason.status+'）'+(reason.status===401?'，请重新登录。':reason.status===403?'，请联系管理员核对权限。':'，请稍后重新读取。'):'无法读取业务分析会话，请重新读取；不会发起模型调用。'});});
    return()=>{active=false;};
  },[businessId,generation,scope,version]);
  if(!result||result.scope!==scope)return <p className="muted" role="status">正在读取业务分析会话…</p>;
  if(result.error)return <Alert tone="amber">{result.error}<Button variant="secondary" onClick={()=>setVersion(value=>value+1)}>重新读取会话</Button></Alert>;
  if(!result.rows.length)return <p className="muted">此业务暂无属于当前账号的分析会话。</p>;
  const latest=result.rows[0];
  const link=(row:AnalystConversation)=><Link href={'/businesses/new?analyst='+encodeURIComponent(row.id)}>{row.status==='active'?'继续业务分析':'查看业务分析记录'}</Link>;
  return <div className="stack">{link(latest)}{result.rows.length>1&&<details><summary>其他分析会话（{result.rows.length-1}）</summary>{result.rows.slice(1).map(row=><p key={row.id}>{link(row)} · {new Date(row.created_at).toLocaleString()}</p>)}</details>}</div>;
}
