import { DataError,type RecordModel } from './contracts';
import { assignPreviewRoles } from './admin';
import { platform,type PlatformService } from './service';
import { requireRoleManagement } from './control-plane';
export interface UserProfileInput { name:string;username:string;phone:string;email:string;unitId:string;status:string;roleIds:string[] }
export async function saveUserProfile(input:UserProfileInput,existing?:RecordModel,service:PlatformService=platform,actorId='u1'){
  if(input.roleIds.length)await requireRoleManagement(actorId,service);
  if(service.modeFor('users')==='api')throw new DataError('unsupported','用户资料和查询 API 尚未提供');
  if(!input.name.trim()||!input.username.trim()||!/^\d{7,15}$/.test(input.phone)||!input.unitId)throw new DataError('validation','请填写姓名、用户名、有效手机号与所属部门');
  if(input.email&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(input.email))throw new DataError('validation','邮箱格式无效');
  const users=await service.list('users');if(users.some(user=>user.id!==existing?.id&&user.fields.username===input.username))throw new DataError('conflict','用户名已存在');
  const unit=await service.get('units',input.unitId);if(unit.status!=='enabled')throw new DataError('conflict','组织单元已停用');
  if(existing&&existing.fields.principal_kind!=='human')throw new DataError('permission','Service Identity 不能转换为 Human User');
  const fields={...existing?.fields,username:input.username,phone:input.phone,email:input.email,department:unit.name,principal_kind:'human'};
  const user=existing?await service.save({...existing,name:input.name,status:input.status,fields}):await service.create('users',{name:input.name,description:'平台稳定人类主体',status:'enabled',fields});
  const memberships=await service.list('memberships');if(!memberships.some(row=>row.fields.platform_user_id===user.id&&row.fields.organization_unit_id===unit.id))await service.create('memberships',{name:user.name,description:'用户资料所属部门',status:'active',fields:{platform_user_id:user.id,organization_unit_id:unit.id,membership_type:'employee',is_primary:false}});
  const assignments=input.roleIds.length&&user.status==='enabled'?await assignPreviewRoles(input.roleIds,[user.id],service,actorId):[];
  await service.create('audit',{name:existing?'user.profile.updated':'user.created',description:'平台用户资料变更；既有业务主体 ID 保持不变',status:'success',fields:{target:user.id},links:[user.id]});return {user,assignments};
}
