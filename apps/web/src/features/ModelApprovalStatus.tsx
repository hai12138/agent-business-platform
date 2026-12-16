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
  switch(approval.blocked_reason){
    case 'approval_address_unresolved':return '无法解析模型地址'+(approval.blocked_detail?' '+approval.blocked_detail:'')+'，请检查服务器 DNS 或模型地址；测试连接时会自动重试。';
    case 'approval_permission_missing':return '当前账号缺少模型批准权限，请联系管理员；保存或测试连接时会自动批准。';
    case 'approval_egress_conflict':return '平台级数据外发策略异常（多条或未启用），请联系管理员处理。';
    case 'approval_tenant_undetermined':return '平台没有可用的启用组织，无法记录批准，请联系管理员。';
    case 'endpoint_http_requires_private':return '公网 HTTP 地址会以明文传输 API 密钥和对话内容；请改用 HTTPS，或在模型配置里勾选“我了解风险，仍使用 HTTP”后保存。';
    case 'endpoint_mixed_addresses':return '该地址同时解析到公网和内网地址，无法判断部署位置。';
    case 'endpoint_unresolvable':return '无法解析模型地址'+(approval.blocked_detail?' '+approval.blocked_detail:'')+'，请检查服务器 DNS 或模型地址；测试连接时会自动重试。';
    case 'endpoint_not_allowed':return '该地址解析到不允许的地址（链路本地、保留地址或平台自己的容器网络）。';
    case 'approval_protocol_unsupported':return '该模型协议暂不支持自动批准。';
    case undefined:case null:return '该模型暂时没有使用批准；测试连接时会自动重试。';
    default:return '自动批准失败，请查看平台日志（automatic model approval）。';
  }
}

export function ModelApprovalStatus({registryId}:{registryId:string}){
  const read=useCallback(()=>client.get(registryId),[registryId]);
  const state=useRuntimeRead<ModelApproval>(read);
  const notice=approvalNotice(state.data);
  return notice?<Alert tone="amber">{notice}</Alert>:null;
}
