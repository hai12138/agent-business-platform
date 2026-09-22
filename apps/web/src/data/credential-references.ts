import { DataError } from './contracts';
import { platform,type PlatformService } from './service';
import { stringList } from './runtime';
export interface CredentialScope {provider:string;environment:string;actorId:string}
export interface CredentialReferenceCandidate {id:string;name:string;reference:string;provider:string;environment:string;status:string;available:boolean;reason:string}
/** Synthetic metadata projection only, not a Secret Store or production permission evaluator. */
export async function listPreviewCredentialReferences(scope:CredentialScope,service:PlatformService=platform):Promise<CredentialReferenceCandidate[]>{
 if(service.modeFor('models')==='api'||service.modeFor('revisions')==='api')throw new DataError('unsupported','凭据候选与使用资格 API 尚未提供');
 const actor=await service.get('users',scope.actorId);if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','需要启用的 Human User');
 return (await service.list('revisions')).filter(row=>row.fields.kind==='credential-reference'&&row.fields.provider===scope.provider).map(row=>{
  const environment=String(row.fields.environment??''),reference=String(row.fields.credential_ref??'');
  const reason=row.status==='revoked'?'凭据已撤销':row.status!=='available'?'凭据当前不可用':environment!==scope.environment?'环境不匹配':!stringList(row.fields.allowed_user_ids).includes(actor.id)?'没有该凭据的访问资格':row.fields.synthetic!==true||!reference.startsWith('credential://')?'缺少可信的合成引用元数据':'';
  return {id:row.id,name:row.name,reference,provider:String(row.fields.provider),environment,status:row.status,available:!reason,reason};
 });
}
export async function selectPreviewCredentialReference(id:string,scope:CredentialScope,service:PlatformService=platform){
 const rows=await listPreviewCredentialReferences(scope,service);const current=rows.find(row=>row.id===id);if(!current)throw new DataError('not_found','该供应方没有对应凭据引用');
 if(!current.available)throw new DataError('permission',current.reason);
 if(rows.filter(row=>row.reference===current.reference).length!==1)throw new DataError('conflict','凭据引用不唯一，请重新加载');
 return current.reference;
}
export async function requirePreviewCredentialReference(reference:string,scope:CredentialScope,service:PlatformService=platform){
 const rows=await listPreviewCredentialReferences(scope,service),matches=rows.filter(row=>row.reference===reference);
 if(!matches.length)throw new DataError('not_found','没有匹配供应方的受控凭据引用');
 if(matches.length!==1)throw new DataError('conflict','凭据引用不唯一，请重新加载');
 if(!matches[0].available)throw new DataError('permission',matches[0].reason);
 return matches[0].reference;
}
