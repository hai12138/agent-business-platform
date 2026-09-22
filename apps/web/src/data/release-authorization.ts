import { DataError,type RecordModel } from './contracts';
import { platform,type PlatformService } from './service';
/** P17 independent synthetic preview entitlement. Not a Backend permission contract. */
export function hasReleasePublicationGrant(actor:RecordModel|undefined):boolean{
  if(!actor||actor.source!=='mock'||actor.module!=='users'||actor.status!=='enabled'||actor.fields.principal_kind!=='human')return false;
  try{const grants:unknown=JSON.parse(String(actor.fields.control_plane_permissions??'[]'));return Array.isArray(grants)&&grants.every(grant=>typeof grant==='string')&&grants.includes('release.publish');}catch{return false;}
}
export async function requireReleasePublication(actorId:string,service:PlatformService=platform){
  if((['deployments','channels','audit'] as const).some(module=>service.modeFor(module)==='api'))throw new DataError('unsupported','发布 API 尚未提供；Mock grant 不用于生产授权');
  const actor=await service.get('users',actorId);
  if(!hasReleasePublicationGrant(actor))throw new DataError('permission','当前主体缺少独立的 release.publish 预览授权，或主体已停用');
  return actor;
}
