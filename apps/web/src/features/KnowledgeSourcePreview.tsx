import { formatDateTime } from '../ui/datetime';
import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import type {ContentClient,ContentSource,WebSourceOrigin} from '../data/content';
import {Button,ErrorState,Modal,Skeleton} from '../ui/components';
import {resourceError} from './resource-display';

const sessionSnapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();

export function KnowledgeSourcePreview({source,client,onClose}:{source:ContentSource;client:ContentClient;onClose:()=>void}){
  const session=useSyncExternalStore(accessToken.subscribe,sessionSnapshot,sessionSnapshot);
  const [state,setState]=useState<{session:string;text:string;bytes:number;error:string;derived?:boolean;origin?:WebSourceOrigin;locations?:{kind:string;number:number;start:number;end:number}[]}|null>(null);
  const [tick,setTick]=useState(0);
  useEffect(()=>{let active=true;client.sourceText(source).then(result=>{
    if(active)setState({session,text:result.text,bytes:result.file.byte_length,error:'',derived:result.derived,origin:result.origin,locations:result.locations});
  }).catch(reason=>{if(active)setState({session,text:'',bytes:0,error:reason instanceof Error?reason.message:'来源读取失败'});});return()=>{active=false;};},[source,client,session,tick]);
  const shown=state?.session===session?state:null;
  return <Modal open title={source.label} onClose={onClose}>
    {!shown?<Skeleton/>:shown.error?<ErrorState message={resourceError(shown.error)} onRetry={()=>{setState(null);setTick(value=>value+1);}}/>
      :<>{shown.origin&&<p><a href={shown.origin.url} target="_blank" rel="noreferrer">来源网页</a> · {formatDateTime(shown.origin.captured_at)}</p>}<p className="muted">{shown.derived?'提取文字 · 原文件':'原始文本'} · {shown.bytes} 字节</p>{shown.derived?<div className="knowledge-source-original">{shown.locations?.map((location,index)=><section key={index}><h4>{location.kind==='page'?'第 '+location.number+' 页':'正文段落 '+location.number}</h4><pre>{new TextDecoder().decode(new TextEncoder().encode(shown.text).slice(location.start,location.end))}</pre></section>)}</div>:<pre className="knowledge-source-original">{shown.text}</pre>}</>}
    <footer className="modal-footer"><Button variant="secondary" onClick={onClose}>关闭原文</Button></footer>
  </Modal>;
}
