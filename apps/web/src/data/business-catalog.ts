import {platformId} from './access';
import type {RegistryResource, ResourceKind} from './business-modeling-contract';
import {DataError} from './contracts';

export type CatalogKind = 'model'|'data_egress_policy';
export const isCatalogKind = (kind:ResourceKind):kind is CatalogKind => kind==='model'||kind==='data_egress_policy';
export const catalogRevision = (value:unknown):value is string => typeof value==='string'&&value.trim()===value&&/^[1-9][0-9]{0,199}$/.test(value);
/** Only the approved metadata projection crosses into the Business picker. */
export function decodeCatalogCandidates(value:Record<string,unknown>, kind:CatalogKind):RegistryResource[]{
 const fail=()=>{throw new DataError('validation','资源目录响应无效，请重新读取');};
 if(Object.keys(value).some(key=>!['state','candidates','resource'].includes(key))||value.resource!==null||!Array.isArray(value.candidates))return fail();
 const candidates=value.candidates as unknown[],expected=candidates.length===0?'missing_dependency':candidates.length===1?'candidate':'ambiguous_candidate';
 if(value.state!==expected)return fail();
 const ids=new Set<string>();
 return candidates.map(value=>{
  if(!value||typeof value!=='object'||Array.isArray(value))return fail();
  const row=value as Record<string,unknown>;
  if(Object.keys(row).some(key=>!['id','kind','name','version','usable','published','coverage','validity_verified','access_verified','evidence_origin'].includes(key))||row.kind!==kind||typeof row.name!=='string'||!row.name.trim()||!catalogRevision(row.version)||row.usable!==true||row.published!==false||row.validity_verified!==false||row.access_verified!==false||row.evidence_origin!=='authoritative'||!Array.isArray(row.coverage)||row.coverage.length)return fail();
  const id=platformId(row.id).toLowerCase();
  if(ids.has(id))return fail();ids.add(id);
  return {id,kind,name:row.name,version:row.version,usable:true,published:false,coverage:[],validity_verified:false,access_verified:false,evidence_origin:'authoritative'};
 });
}
