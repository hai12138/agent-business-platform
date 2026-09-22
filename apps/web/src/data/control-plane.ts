import { DataError,type RecordModel } from './contracts';
import { platform,type PlatformService } from './service';

/** Explicit synthetic preview entitlement only. Never infer this from a Business Role. */
export function hasRoleManagementGrant(actor:RecordModel|undefined):boolean {
  if(!actor||actor.source!=='mock'||actor.module!=='users'||actor.status!=='enabled'||actor.fields.principal_kind!=='human')return false;
  try {const grants:unknown=JSON.parse(String(actor.fields.control_plane_permissions??'[]'));return Array.isArray(grants)&&grants.every(grant=>typeof grant==='string')&&grants.includes('role.manage');}catch{return false;}
}

export async function requireRoleManagement(actorId='u1',service:PlatformService=platform){
  if(service.modeFor('platform-roles')==='api'||service.modeFor('business-roles')==='api')throw new DataError('unsupported','角色管理 API 尚未提供；Mock grant 不用于生产授权');
  const actor=await service.get('users',actorId);
  if(!hasRoleManagementGrant(actor))throw new DataError('permission','当前主体缺少独立的 role.manage 预览授权，或主体已停用');
  return actor;
}
