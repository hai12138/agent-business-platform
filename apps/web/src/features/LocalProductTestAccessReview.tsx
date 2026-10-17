import { useEffect,useRef,useState } from 'react';
import { createRoot } from 'react-dom/client';
import { accessToken } from '../data/access';
import { adminAction,adminResource } from '../data/admin-display';
import { localProductTestOperation,productTestPolicies,type ProductTestGrantOperation } from '../data/local-product-grants';
import { Alert,Button,Modal,Table } from '../ui/components';

type Result=Awaited<ReturnType<ProductTestGrantOperation['apply']>>;
/** Explicit local operator review, separate from the formal product permission matrix. */
export function LocalProductTestAccessReview({expectedActorId,operation,onClose}:{expectedActorId:string;operation:ProductTestGrantOperation;onClose:()=>void}){
  const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<Result>();
  const alive=useRef(true),submitted=useRef(false);
  const [generation]=useState(()=>accessToken.sessionSnapshot());
  const current=()=>alive.current&&generation===accessToken.sessionSnapshot();
  useEffect(()=>{
    alive.current=true;
    const unsubscribe=accessToken.subscribe(()=>{if(generation!==accessToken.sessionSnapshot()){setReady(false);setBusy(false);setResult(undefined);setError('登录身份已改变，请关闭此窗口后重新登录。');}});
    void Promise.resolve().then(()=>operation.inspect(expectedActorId)).then(()=>{if(current())setReady(true);},()=>{if(current())setError('无法核对授权目标或已有同名角色，请保留现状并复核。');});
    return()=>{alive.current=false;unsubscribe();};
  },[expectedActorId,operation,generation]);
  async function submit(){
    if(!ready||submitted.current||!current())return;
    submitted.current=true;setBusy(true);setReady(false);setError('');
    try{const saved=await operation.apply(expectedActorId);if(current())setResult(saved);}
    catch{if(current())setError('操作结果尚未确认，可能已有部分记录。请勿重复提交；保留角色、策略与成员记录供复核。');}
    finally{if(current())setBusy(false);}
  }
  const rows=result?.policies??productTestPolicies();
  return <Modal open title="本地测试环境产品权限提交" onClose={()=>{if(!busy)onClose();}}><div className="stack">
    <p>批准目标：local-access-admin</p><p>稳定平台 ID：<strong>{expectedActorId}</strong></p>
    <Alert>独立产品角色 · 平台权限允许 · 测试环境 · 共 25 项。业务已有资源操作仅限本人所有；明确拒绝仍优先。不修改原管理角色，不分配给测试员，不含发布、生产环境、API 密钥使用或模型调用。</Alert>
    <Table rows={rows} rowKey={row=>row.resource_type+'/'+row.action} columns={[{key:'resource',title:'资源',render:row=>adminResource(row.resource_type)},{key:'action',title:'动作',render:row=>adminAction(row.action)},{key:'scope',title:'范围',render:row=>row.scope==='self_owned'?'本人所有':'测试环境内全部'}]}/>
    {error&&<Alert tone="red">{error}</Alert>}
    {result?<><Alert>已重读确认：独立角色 {result.roleId}；成员记录 {result.assignmentId}；策略版本 {result.policyVersion}；25 项策略与唯一目标成员一致。</Alert><Table rows={result.advisories} rowKey={row=>row.resource_type+'/'+row.action} columns={[{key:'resource',title:'查询目标',render:row=>adminResource(row.resource_type)},{key:'action',title:'动作',render:row=>adminAction(row.action)},{key:'decision',title:'当前服务端判定',render:row=>row.decision==='allow'?'允许':'拒绝'}]}/><small>以上为当前无具体资源的判定。本人所有范围及业务操作仍需真实目标、当前权限和业务条件；不是功能验收。</small><Button onClick={onClose}>完成</Button></>:<Button disabled={!ready||submitted.current} busy={busy} onClick={()=>void submit()}>提交已批准的 25 项测试环境权限</Button>}
  </div></Modal>;
}
export function openProductTestAccessReview(expectedActorId:string){
  const operation=localProductTestOperation();
  const host=document.createElement('div');document.body.append(host);const root=createRoot(host);
  let closed=false;const close=()=>{if(closed)return;closed=true;queueMicrotask(()=>{root.unmount();host.remove();});};
  root.render(<LocalProductTestAccessReview expectedActorId={expectedActorId} operation={operation} onClose={close}/>);
  return close;
}
