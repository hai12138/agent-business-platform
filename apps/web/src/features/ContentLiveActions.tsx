import {useEffect, useRef, useState, useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {ContentLiveClient, type LiveCapabilities, type LiveReceipt, type LiveBlocker, type LiveDiagnostic} from '../data/content-live';
import {DataError} from '../data/contracts';
import {platform} from '../data/service';
import {Alert, Button, Card, Field, Input, Modal} from '../ui/components';

function browserStorage(){try{return typeof window==='undefined'?undefined:window.sessionStorage;}catch{return undefined;}}
const client=new ContentLiveClient(platform.http,accessToken,browserStorage());
const snapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
const messages:Record<LiveBlocker|LiveDiagnostic,string>={
  live_unconfigured:'检索与发布服务尚未配置',live_permission_denied:'当前人员缺少独立操作权限',
  live_qualification_unavailable:'引擎或模型准入证据尚未齐备',live_completion_unavailable:'当前处理尚未完成并核实',
  live_source_unavailable:'当前来源文件不可用',live_generation_selection_required:'需要明确选择唯一的处理版本',
  live_generation_stale:'处理版本与当前知识修订不一致',live_publication_unavailable:'发布证据尚未齐备',
  live_legacy_revision_conflict:'已有发布版本保持不变，请先明确保存新知识修订',
  live_execution_unavailable:'执行条件未满足',live_authority_changed:'操作权限已变化',
  live_evidence_changed:'版本或来源证据已变化',live_response_unverified:'执行结果尚未核实',
  live_publication_conflict:'发布版本存在冲突',live_dispatch_unknown:'命令已提交，执行结果待核实',
};
interface State {target:string;caps:LiveCapabilities|null;receipt:LiveReceipt|null;pending:boolean;error:string;busy:boolean;confirm:boolean}
const initial=(target:string):State=>({target,caps:null,receipt:null,pending:false,error:'',busy:false,confirm:false});

/** The existing knowledge surface; server-owned TEST capabilities and actor-bound receipts only. */
export function ContentLiveActions({assetId,revision,disabled=false,historical=false,service=client}:{assetId:string;revision:number;disabled?:boolean;historical?:boolean;service?:ContentLiveClient}) {
  const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot),target=assetId+':'+revision+':'+session;
  const draftTarget=assetId+':'+revision+':'+accessToken.sessionSnapshot();
  const [state,setState]=useState<State>(()=>initial(target)),[question,setQuestion]=useState({target:draftTarget,value:''});
  const current=useRef(target),flight=useRef(false),sequence=useRef(0),polls=useRef(0);
  current.current=target;
  const shown=state.target===target?state:initial(target);
  const query=question.target===draftTarget?question.value:'';
  const pending=()=>{try{return service.pending()!==null;}catch{return true;}};
  const run=async(action:()=>Promise<LiveReceipt|null>,readCaps=true)=>{
    if(flight.current||current.current!==target||snapshot()!==session)return;
    flight.current=true;const sequenceId=++sequence.current,requestTarget=target;
    const active=()=>current.current===requestTarget&&sequence.current===sequenceId&&snapshot()===session;
    setState(value=>({...value,target,confirm:false,busy:true,error:'',receipt:null}));
    try{
      const receipt=await action();
      const caps=readCaps?await service.capabilities(assetId):shown.caps;
      if(active())setState({target,caps,receipt:receipt?.asset_id===assetId?receipt:null,pending:pending(),error:'',busy:false,confirm:false});
    }catch(reason){if(active())setState({target,caps:null,receipt:null,pending:pending(),error:reason instanceof DataError?reason.message:'操作结果尚未核实，请查询原命令回执',busy:false,confirm:false});}
    finally{if(active())flight.current=false;}
  };
  useEffect(()=>{
    let active=true;flight.current=false;sequence.current++;polls.current=0;setState({...initial(target),busy:true});
    service.capabilities(assetId).then(caps=>{if(active&&snapshot()===session)setState({...initial(target),caps,pending:pending()});})
      .catch(reason=>{if(active&&snapshot()===session)setState({...initial(target),pending:pending(),error:reason instanceof DataError?reason.message:'暂时无法读取检索与发布条件'});});
    return()=>{active=false;sequence.current++;};
    // A service instance and exact revision/session define the read boundary.
  },[assetId,target,session,service]);
  useEffect(()=>{
    if(!shown.receipt||!['accepted','pending_verification'].includes(shown.receipt.status)||polls.current>=5||shown.busy)return;
    const timer=setTimeout(()=>{polls.current++;void run(()=>service.recover());},1500);
    return()=>clearTimeout(timer);
    // Polling performs only the actor-bound GET; it cannot replay a command.
  },[shown.receipt,shown.busy,target,service]);
  const caps=shown.caps,locked=!accessToken.isAvailable()||disabled||historical||shown.busy||shown.pending||!caps||caps.source_revision!==revision||!caps.generation_id;
  const observation=shown.receipt?.status==='completed'&&shown.receipt.result&&'retrieval' in shown.receipt.result?shown.receipt.result.retrieval:null;
  const publish=()=>{if(locked||!caps?.publish_allowed||!caps.generation_id)return;polls.current=0;void run(()=>service.submit(assetId,caps.generation_id!,{operation:'publish',expected_revision:revision,confirmed:true}));};
  return <Card title="检索与发布" description="仅测试环境；每次操作重新核验版本、来源与独立权限。">
    <div className="stack">
      {caps?.current_publication&&<Alert title="已有正式发布记录">知识修订 {caps.current_publication.source_revision} 已发布。记录来自平台；当前草稿不自动替换该版本。</Alert>}
      {historical&&<Alert tone="amber">正在查看历史修订，仅可读取状态。</Alert>}
      {caps&&caps.source_revision!==revision&&<Alert tone="amber">知识修订已变化，请重新读取知识库。</Alert>}
      {!!caps?.blockers.length&&<Alert tone="amber" title="尚未满足的条件"><ul>{caps.blockers.map(code=><li key={code}>{messages[code]}</li>)}</ul></Alert>}
      {shown.error&&<Alert tone="red">{shown.error}</Alert>}
      {shown.pending&&<Alert tone="amber" title="命令待核实">请先查询原命令结果；页面不会重复提交。<Button variant="secondary" disabled={shown.busy} onClick={()=>{polls.current=0;void run(()=>service.recover());}}>核实检索或发布命令</Button></Alert>}
      {shown.receipt?.status==='blocked'&&<Alert tone="amber">本次命令未通过核验：{shown.receipt.diagnostic_code?messages[shown.receipt.diagnostic_code]:'请刷新当前条件'}</Alert>}
      {shown.receipt?.status==='completed'&&shown.receipt.operation==='publish'&&<Alert>知识版本发布完成；业务和智能体仍需明确装配该版本。</Alert>}
      <form className="stack" onSubmit={event=>{event.preventDefault();if(locked||!caps?.retrieve_allowed||!caps.generation_id||!query.trim())return;polls.current=0;void run(()=>service.submit(assetId,caps.generation_id!,{operation:'retrieve',query,limit:5}));}}>
        <Field label="验证问题" required><Input required maxLength={500} value={query} disabled={disabled||historical||shown.busy||shown.pending} onChange={event=>setQuestion({target:draftTarget,value:event.target.value})} placeholder="输入要验证的知识问题"/></Field>
        <Button type="submit" disabled={locked||!caps?.retrieve_allowed||!query.trim()}>运行检索</Button>
      </form>
      {observation&&<div className="stack"><h3>召回片段 · {observation.passages.length} 条</h3><p className="muted">以下为引擎摘录，尚未逐条核对原文；检索结果不代表知识版本已经发布。</p>{observation.passages.length?observation.passages.map(passage=><div className="resource-note" key={passage.reference}><p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{passage.text}</p><details><summary>来源证据</summary><p style={{overflowWrap:'anywhere'}}>文件 {passage.file_id}<br/>摘要 {passage.sha256}</p></details></div>):<p>没有召回片段，请核对问题和已处理来源。</p>}</div>}
      <div className="actions"><Button variant="secondary" disabled={shown.busy} onClick={()=>void run(async()=>null)}>刷新检索与发布条件</Button><Button disabled={locked||!caps?.publish_allowed} onClick={()=>setState(value=>({...value,confirm:true}))}>发布知识版本</Button></div>
    </div>
    <Modal open={shown.confirm&&!locked} title="发布知识版本" onClose={()=>setState(value=>({...value,confirm:false}))}>
      <p>确认将当前知识修订 {revision} 发布到测试环境。发布时将重新核验来源、处理结果与权限；已有版本保持不变。</p>
      <footer className="modal-footer"><Button variant="secondary" onClick={()=>setState(value=>({...value,confirm:false}))}>返回</Button><Button onClick={publish} disabled={locked||!caps?.publish_allowed}>确认发布到测试环境</Button></footer>
    </Modal>
  </Card>;
}
