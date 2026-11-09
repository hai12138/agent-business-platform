import {HttpResponseError} from '../data/contracts';

export const accountReasonCopy:Record<string,string>={
 account_username_exists:'该登录账号已存在。可换一个登录账号，或选择“关联已有登录账号”。',
 account_binding_unconfirmed:'登录账号已创建，但平台人员未确认创建。请改用“关联已有登录账号”，填写同一登录账号完成创建。',
 account_not_found:'找不到该登录账号。',
 identity_admin_unavailable:'账号服务暂不可用，请稍后重试或联系管理员。',
 last_administrator:'不能停用最后一位有效管理员。',
 account_role_unavailable:'未找到平台管理员角色，无法授予权限，请联系管理员。',
};
/** Bounded account-command outcomes only; anything else is an uncertain outcome. */
export function accountCommandError(reason:unknown):{copy:string}|{uncertain:true}{
 if(reason instanceof HttpResponseError){
  if(reason.reasonCode!==undefined&&Object.hasOwn(accountReasonCopy,reason.reasonCode))return {copy:accountReasonCopy[reason.reasonCode]};
  if(reason.status===422)return {copy:'请检查填写内容：登录账号仅限小写字母、数字及 . _ @ -；密码 8–128 位；手机号 7–15 位数字。'};
  if([400,401,403,404,409].includes(reason.status))return {copy:'操作被拒绝，请核对权限、管理员保护与当前状态。'};
 }
 return {uncertain:true};
}
export function accountCommandCatch(reason:unknown):{copy:string;retryable:true}|{uncertain:true}{
 const outcome=accountCommandError(reason);
 return 'copy' in outcome?{copy:outcome.copy,retryable:true as const}:{uncertain:true as const};
}
