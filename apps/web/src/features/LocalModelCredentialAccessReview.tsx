import {useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../data/access';
import {modelDisplay} from '../data/model-display';
import {localModelCredentialOperation,modelCredentialPolicies,modelGrantInspectionMessage,type ModelCredentialGrantOperation} from '../data/local-model-credential-grants';
import {Alert,Button,Modal,Table} from '../ui/components';

type Inspection=Awaited<ReturnType<ModelCredentialGrantOperation['inspect']>>;
type Result=Awaited<ReturnType<ModelCredentialGrantOperation['apply']>>;
export function LocalModelCredentialAccessReview({operation,onClose}:{operation:ModelCredentialGrantOperation;onClose:()=>void}){
  const [inspection,setInspection]=useState<Inspection>(),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<Result>();
  const alive=useRef(true),submitted=useRef(false),writing=useRef(false);
  const [generation]=useState(()=>accessToken.sessionSnapshot());
  const current=()=>alive.current&&generation===accessToken.sessionSnapshot();
  useEffect(()=>{
    alive.current=true;
    const unsubscribe=accessToken.subscribe(()=>{if(generation!==accessToken.sessionSnapshot()){setInspection(undefined);setResult(undefined);setError('登录身份已改变，请关闭此窗口后重新登录。');}});
    void Promise.resolve().then(()=>operation.inspect()).then(value=>{if(current())setInspection(value);},error=>{if(current())setError(modelGrantInspectionMessage(error));});
    return()=>{alive.current=false;unsubscribe();operation.cancel();};
  },[operation,generation]);
  async function submit(){
    if(!inspection||submitted.current||!current())return;
    submitted.current=true;writing.current=true;setBusy(true);setError('');
    try{const saved=await operation.apply();if(current())setResult(saved);}
    catch{if(current())setError('操作结果尚未确认，可能已有部分记录。请勿重复提交；保留角色、策略与成员记录供复核。');}
    finally{writing.current=false;if(alive.current)setBusy(false);}
  }
  const close=()=>{if(!writing.current)onClose();};
  return <Modal open title="本模型的测试环境凭据权限" onClose={close} dismissible={!busy}><div className="stack">
    <p>唯一授权账号：local-access-admin · <strong>{operation.subjectId}</strong></p>
    <p>唯一模型 ID：<strong>{operation.registryId}</strong></p>
    {inspection&&<p>{inspection.model.configuration.name} · {inspection.model.configuration.provider} / {inspection.model.configuration.model_id} · 当前修订 {inspection.model.revision} · 测试环境</p>}
    <Alert>新建独立角色，仅授权此管理员和此模型；不修改已有共享角色，不分配给 tester。共 5 项平台允许策略，范围仅为测试环境中的指定资源，明确拒绝仍优先。</Alert>
    <small>授权绑定上述模型 ID，包含其后续修订；每次凭据操作仍检查当前修订、凭据代次和所有者。</small>
    <Table rows={result?.policies??modelCredentialPolicies(operation.registryId)} rowKey={row=>row.resource_type+'/'+row.action} columns={[{key:'resource',title:'资源',render:row=>modelDisplay(row.resource_type)},{key:'action',title:'动作',render:row=>modelDisplay(row.action)},{key:'scope',title:'范围',render:()=> '仅上述模型 ID · 测试环境'}]}/>
    <p>授权不保存或读取 API 密钥，也不执行连接测试。完成后请返回模型页面，由您本人录入密钥；费用上限、测试内容及运行准入仍需另行确认。</p>
    {error&&<Alert tone="red">{error}</Alert>}
    {result?<><Alert>已重读确认：5 项精确策略与唯一管理员成员一致。独立角色 {result.roleId}；成员记录 {result.assignmentId}；策略版本 {result.policyVersion}。</Alert><Table rows={result.advisories} rowKey={row=>row.resource_type+'/'+row.action} columns={[{key:'resource',title:'资源',render:row=>modelDisplay(row.resource_type)},{key:'action',title:'动作',render:row=>modelDisplay(row.action)},{key:'decision',title:'当前服务端判定',render:row=>row.decision==='allow'?'允许':'拒绝'}]}/><small>尚未录入密钥时，使用、撤销及测试判定可能仍为拒绝；首次录入会独立检查读取、录入、使用权限。授权完成不代表测试准入或模型调用成功。</small><Button onClick={close}>完成并返回</Button></>:<Button disabled={!inspection||submitted.current} busy={busy} onClick={()=>void submit()}>提交已批准的 5 项模型权限</Button>}
  </div></Modal>;
}
export function openModelCredentialAccessReview(subjectId:string,registryId:string){
  const operation=localModelCredentialOperation(subjectId,registryId);
  const host=document.createElement('div');document.body.append(host);const root=createRoot(host);
  let closed=false;const close=()=>{if(closed)return;closed=true;queueMicrotask(()=>{root.unmount();host.remove();});};
  root.render(<LocalModelCredentialAccessReview operation={operation} onClose={close}/>);
  return close;
}
