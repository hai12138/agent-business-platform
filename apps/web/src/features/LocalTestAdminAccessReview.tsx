import {useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {accessToken} from '../data/access';
import {DataError} from '../data/contracts';
import {localTestAdminOperation,testAdminGroups,type TestAdminGrantOperation} from '../data/local-test-admin-grants';
import {Alert,Button,Modal,Table} from '../ui/components';

type Result=Awaited<ReturnType<TestAdminGrantOperation['apply']>>;
export function LocalTestAdminAccessReview({operation,onClose}:{operation:TestAdminGrantOperation;onClose:()=>void}){
  const [ready,setReady]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<Result>();
  const alive=useRef(true),submitted=useRef(false),writing=useRef(false);
  const [generation]=useState(()=>accessToken.sessionSnapshot());
  const current=()=>alive.current&&generation===accessToken.sessionSnapshot();
  useEffect(()=>{
    alive.current=true;
    const unsubscribe=accessToken.subscribe(()=>{if(generation!==accessToken.sessionSnapshot()){setReady(false);setResult(undefined);setError('登录身份已改变，请关闭窗口后重新登录。');}});
    void Promise.resolve().then(()=>operation.inspect()).then(()=>{if(current())setReady(true);},error=>{if(current())setError(error instanceof DataError&&error.code==='conflict'?'已有同名 TEST 管理员角色，请核对其策略与成员；本次不覆盖。':'未能核对批准的 Human、当前动作目录或角色目录；本次未写入授权。');});
    return()=>{alive.current=false;unsubscribe();operation.cancel();};
  },[operation,generation]);
  async function submit(){
    if(!ready||submitted.current||!current())return;
    submitted.current=true;writing.current=true;setBusy(true);setError('');
    try{const saved=await operation.apply();if(current())setResult(saved);}
    catch{if(current())setError('结果尚未确认，可能已有部分角色、策略或成员记录。请勿重复提交或删除记录，请先复核。');}
    finally{writing.current=false;if(alive.current)setBusy(false);}
  }
  const close=()=>{if(!writing.current)onClose();};
  return <Modal open title="本地 TEST 管理员权限" onClose={close} dismissible={!busy}><div className="stack">
    <p>唯一授权账号：local-access-admin · <strong>{operation.subjectId}</strong></p>
    <Alert>独立新角色，共 30 类资源、111 项明确的 Platform / ALLOW / all / TEST 策略。仅分配给上述管理员；已有角色及 tester 保持不变，明确 DENY 仍优先。</Alert>
    <p>覆盖这些资源类型的现有及后续 TEST 资源，包括新模型。未来新增动作、资源类型、Business 权限和 PROD 不会自动获得授权。</p>
    <Alert tone="amber" title="权限范围包含 TEST 测试、发布和部署">业务 TEST 测试与发布、Agent 测试与部署、工作流部署、能力测试与发布、数据源发现，以及模型连接测试均在下列清单中。文件权限包括原文件访问，凭据权限仍限当前 Human 所有者。它们不只是普通资料编辑。</Alert>
    <p>本次仅写角色、策略和成员，不读取或保存 API Key，不运行测试、部署、数据发现、模型调用或通知。价格、预算、测试内容、网络许可、执行准入及业务权限继续独立检查；本次不批准实际费用。</p>
    <Table rows={testAdminGroups()} rowKey={row=>row.resource_type} columns={[{key:'resource',title:'资源',render:row=>row.resource_type},{key:'actions',title:'明确动作',render:row=>row.actions.join(' · ')},{key:'scope',title:'范围',render:()=> 'all · TEST · ALLOW'}]}/>
    <small>当前目录没有审计导出权限。Channel/Manifest 发布只保存 TEST 元数据，不外发或激活；已停用模型保持停用。完整细粒度角色编辑仍未接入当前简化矩阵。</small>
    {error&&<Alert tone="red">{error}</Alert>}
    {result?<><Alert>已重读确认：{result.policyCount} 项策略、唯一管理员成员和启用角色一致。角色 {result.roleId}；成员 {result.assignmentId}；策略版本 {result.policyVersion}。</Alert><p>请返回新模型页面录入 Key。此回执不代表所有实际操作获准，也不代表模型调用已就绪。</p><Button onClick={close}>完成并返回</Button></>:<Button disabled={!ready||submitted.current} busy={busy} onClick={()=>void submit()}>提交已批准的 111 项 TEST 权限</Button>}
  </div></Modal>;
}
export function openTestAdminAccessReview(subjectId:string){
  const operation=localTestAdminOperation(subjectId),host=document.createElement('div');document.body.append(host);const root=createRoot(host);
  let closed=false;const close=()=>{if(closed)return;closed=true;queueMicrotask(()=>{root.unmount();host.remove();});};
  root.render(<LocalTestAdminAccessReview operation={operation} onClose={close}/>);return close;
}
