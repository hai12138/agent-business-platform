import {useCallback} from 'react';
import {ModelApprovalsClient,type ModelApproval} from '../data/model-approvals';
import {platform} from '../data/service';
import {Alert} from '../ui/components';
import {useRuntimeRead} from './RuntimeInteraction';

const client=new ModelApprovalsClient(platform.http);

/** Saving a model approves it; the only thing worth saying is when that could not happen. */
export function approvalNotice(approval:ModelApproval|undefined):string|null{
  if(!approval||approval.status==='active')return null;
  if(approval.status==='revoked')return '该模型已停用批准；启用或重新保存模型后会自动批准。';
  return '该模型暂时没有使用批准：地址暂时无法解析，或当前账号没有批准权限；测试连接时会自动重试。';
}

export function ModelApprovalStatus({registryId}:{registryId:string}){
  const read=useCallback(()=>client.get(registryId),[registryId]);
  const state=useRuntimeRead<ModelApproval>(read);
  const notice=approvalNotice(state.data);
  return notice?<Alert tone="amber">{notice}</Alert>:null;
}
