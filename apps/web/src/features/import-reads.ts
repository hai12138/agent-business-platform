import type {RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {directoryOffsetLimit,securityDirectory,type Organization,type OrganizationUnit} from '../data/security-directory';

/** Enabled organizations across all authorized directory windows. */
export async function loadEnabledOrganizations():Promise<Organization[]>{
 const items:Organization[]=[];let offset=0;
 for(;;){
  const page=await securityDirectory.organizations({limit:100,offset});
  items.push(...page.items.filter(row=>row.status==='enabled'));
  if(page.next_offset===null||!page.items.length||page.next_offset>directoryOffsetLimit)break;
  offset=page.next_offset;
 }
 return items;
}
/** Enabled business roles from the real role directory. */
export async function loadEnabledBusinessRoles():Promise<RecordModel[]>{
 if(platform.modeFor('business-roles')!=='api')return [];
 return (await platform.list('business-roles')).filter(row=>row.status==='enabled');
}
/** Every unit of one organization: paged roots plus each root's descendants. */
export async function loadOrganizationUnits(organizationId:string):Promise<OrganizationUnit[]>{
 const roots:OrganizationUnit[]=[];let offset=0;
 for(;;){
  const page=await securityDirectory.roots(organizationId,{limit:100,offset});
  roots.push(...page.items);
  if(page.next_offset===null||!page.items.length||page.next_offset>directoryOffsetLimit)break;
  offset=page.next_offset;
 }
 const units:OrganizationUnit[]=[];
 for(const root of roots)units.push(root,...await securityDirectory.descendants(organizationId,root.id));
 return units;
}
