import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {TaskKnowledgeClient,type NodeKnowledgeEvidence,type NodeKnowledgeOffer} from '../data/task-knowledge';
import {Alert,Button,Modal} from '../ui/components';
import {resourceError} from './resource-display';
const storage=()=>{try{return window.sessionStorage;}catch{return undefined;}};
const clientDefault=new TaskKnowledgeClient(platform.http,accessToken,typeof window==='undefined'?undefined:storage());
const snapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
export function TaskKnowledgePanel({taskId,revision,client=clientDefault}:{taskId:string;revision:number;client?:TaskKnowledgeClient}){
 const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot),target=taskId+':'+revision+':'+session;
 const [state,setState]=useState<{target:string;offer:NodeKnowledgeOffer|null;evidence:NodeKnowledgeEvidence|null;busy:boolean;error:string;pending:boolean}>({target:'',offer:null,evidence:null,busy:false,error:'',pending:false}),[open,setOpen]=useState(false),[tick,setTick]=useState(0);
 const current=useRef(target),flight=useRef(false);current.current=target;const shown=state.target===target?state:null;
 const pending=()=>{try{return client.pending()!==null;}catch{return true;}};
 useEffect(()=>{let active=true;setOpen(false);setState({target,offer:null,evidence:null,busy:true,error:'',pending:pending()});
  Promise.all([client.configuration(taskId),client.restore(taskId)]).then(([offer,evidence])=>{if(active)setState({target,offer,evidence,busy:false,error:'',pending:pending()});}).catch(error=>{if(active)setState({target,offer:null,evidence:null,busy:false,error:resourceError(error instanceof Error?error.message:'节点知识读取失败'),pending:pending()});});return()=>{active=false;};
 },[taskId,target,client,tick]);
 const run=async(recover:boolean)=>{if(flight.current||!shown||shown.busy||!recover&&!shown.offer)return;flight.current=true;setState({...shown,busy:true,error:''});try{const evidence=recover?await client.recover():await client.read(shown.offer!);if(current.current===target){if(evidence&&evidence.configuration.task_id!==taskId)throw new Error('请返回原任务查看读取结果');setState({...shown,evidence,busy:false,error:'',pending:pending()});setOpen(!!evidence);}}catch(error){if(current.current===target){const denied=error instanceof DataError&&error.code==='permission'||error instanceof HttpResponseError&&[401,403].includes(error.status);setState({...shown,...(denied?{offer:null,evidence:null}:{}),busy:false,error:resourceError(error instanceof Error?error.message:'节点知识待核实'),pending:pending()});if(denied)setOpen(false);}}finally{flight.current=false;}};
 if(!shown||shown.busy&&!shown.offer&&!shown.pending)return null;
 return <section className="spaced stack" aria-label="节点知识">
  {shown.error&&<Alert tone="red">{shown.error}<Button variant="secondary" disabled={shown.busy} onClick={()=>setTick(v=>v+1)}>重新读取节点知识</Button></Alert>}
  {shown.pending&&<Alert tone="amber" title="节点知识读取待核实"><Button busy={shown.busy} onClick={()=>void run(true)}>核实原知识读取</Button></Alert>}
  {!!shown.offer?.configuration.bindings.length&&<><h3>节点知识</h3>{shown.offer.configuration.bindings.map(binding=><p key={binding.requirement_id}>{binding.description} · r{binding.reference.version}</p>)}<div className="actions"><Button variant="secondary" busy={shown.busy} disabled={shown.pending} onClick={()=>void run(false)}>读取节点知识原文</Button>{shown.evidence&&!shown.pending&&<Button variant="secondary" disabled={shown.busy} onClick={()=>setOpen(true)}>查看本次读取证据</Button>}</div></>}
  <Modal open={open&&!!shown.evidence&&!shown.pending} title="节点知识原文" scrollBody onClose={()=>setOpen(false)} footer={<Button onClick={()=>setOpen(false)}>关闭</Button>}>
   {shown.evidence&&<div className="stack record-details"><p>已读取 · {formatDateTime(shown.evidence.created_at)}</p>{shown.evidence.sources.map((source,index)=><div className="resource-note" key={index}><h3>{source.knowledge_name} · r{source.reference.version}</h3><p>{source.label}{source.file_name!==source.label?`（${source.file_name}）`:null}</p><p className="knowledge-execution-quote">{source.document.text}</p><small>{source.document.locations.filter(p=>p.kind!=='original').map(p=>p.kind==='page'?`第 ${p.number} 页`:`第 ${p.number} 段`).join(' · ')}{source.document.locations.some(p=>p.kind!=='original')?' · ':''}{source.document.original_bytes?'原文':'提取文字'}</small></div>)}<details><summary>读取记录</summary><p>回执 {shown.evidence.id}</p><p>固定业务版本 {shown.evidence.configuration.business_version_id}</p><p>节点 {shown.evidence.configuration.node_id}</p><p>来源摘要 {shown.evidence.source_digest}</p></details></div>}
  </Modal>
 </section>;
}
