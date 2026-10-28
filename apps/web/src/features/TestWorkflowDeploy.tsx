import {useEffect,useMemo,useSyncExternalStore} from 'react';
import {access,accessToken} from '../data/access';
import {platform} from '../data/service';
import {RuntimeRepository} from '../data/workflow-runtime';
import {WorkflowDeploymentController,WorkflowDeploymentStore,type WorkflowDeploymentState,type WorkflowDeploymentTarget} from '../data/workflow-deployment';
import {useAccessGrant} from '../ui/access';
import {Alert,Button} from '../ui/components';

const runtime=new RuntimeRepository(platform.http);
const labels:Record<WorkflowDeploymentState['phase'],string>={idle:'尚未部署',submitting:'正在提交',pending:'等待执行',dispatching:'执行中，待核对',unknown:'待核对',succeeded:'测试环境已就绪',failed:'部署失败',blocked:'暂不可部署'};

/** Isolate standalone renders as well as the owning Business page's identity key. */
export function TestWorkflowDeploy(target:WorkflowDeploymentTarget){
 const identity=useSyncExternalStore(accessToken.subscribe,accessToken.sessionSnapshot,accessToken.sessionSnapshot);
 return <WorkflowDeploySession key={target.businessId+':'+target.versionId+':'+identity} {...target}/>;
}
export function WorkflowDeploySession(target:WorkflowDeploymentTarget){
 const allowed=useAccessGrant({resource_type:'workflow_deployment',action:'deploy',resource_id:target.businessId});
 const controller=useMemo(()=>{
  let store:WorkflowDeploymentStore|undefined;
  try{if(typeof window!=='undefined')store=new WorkflowDeploymentStore(window.sessionStorage);}catch{/* Storage failure blocks writes. */}
  return new WorkflowDeploymentController(target,runtime,access,store);
 },[target.businessId,target.versionId,target.revision,target.integrityHash]);
 const state=useSyncExternalStore(controller.subscribe,controller.snapshot,controller.snapshot);
 useEffect(()=>{if(allowed)void controller.activate();return()=>controller.dispose();},[controller,allowed]);
 if(!allowed)return null;
 const check=state.check,matching=check?.revision===target.revision;
 const blocked=state.busy||!state.loaded||state.phase!=='idle'||!!state.intent;
 return <section className="stack spaced" aria-label="冻结版本测试部署">
  {check?<Alert tone={matching&&!check.executable?'amber':'blue'}>{matching?(check.executable?'当前修订可部署；实际部署仍需通过服务端编译与当前授权。':'当前修订不可部署：'+(check.problem??'可执行性未通过。')):'当前草稿与该冻结版本修订不同；以冻结版本部署时编译结果为准。'}</Alert>:state.checkError?<Alert tone="amber">{state.checkError}</Alert>:<p role="status">正在读取当前修订可执行性…</p>}
  <p>固定版本：<span className="formal-code">{target.versionId}</span> · 修订 {target.revision} · TEST</p>
  <div className="actions"><Button variant="secondary" busy={state.busy&&state.phase==='submitting'} disabled={blocked} onClick={()=>void controller.submit()}>部署到测试环境</Button>
   {state.intent&&<Button variant="secondary" busy={state.busy&&state.phase!=='submitting'} disabled={state.busy} onClick={()=>void controller.refresh()}>读取部署结果</Button>}
   {state.phase==='blocked'&&!state.intent&&<Button variant="secondary" disabled={state.busy} onClick={()=>void controller.open()}>重新核验部署条件</Button>}
  </div>
  {state.loaded&&<p role="status">部署状态：{labels[state.phase]}</p>}
  {state.intent&&<p className="formal-code">原请求标识：{state.intent.key}{state.intent.commandId&&<><br/>命令 ID：{state.intent.commandId}</>}{state.intent.deploymentId&&<><br/>部署 ID：{state.intent.deploymentId}</>}</p>}
  {state.message&&<Alert tone={state.phase==='succeeded'?'green':state.phase==='failed'?'red':'amber'}>{state.message}</Alert>}
  {state.command?.failure&&<p>服务端错误码：{state.command.failure.code} · 不会自动重试。</p>}
  <p className="muted">部署到测试环境不代表业务发布、智能体发布或生产环境就绪。</p>
 </section>;
}
