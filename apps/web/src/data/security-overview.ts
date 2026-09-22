import type { RecordModel } from './contracts';
import { stringList } from './runtime';
import { platform,type PlatformService } from './service';

export const securityOverviewModules=['users','organizations','units','memberships','platform-roles','business-roles','providers','bindings','audit'] as const;
export interface SecurityUserRow {user:RecordModel;phone:string;departments:string[];platformRoles:string[];businessRoles:string[];source:string}
const unique=<T,>(values:T[])=>[...new Set(values)];
const maskPhone=(value:unknown)=>{const text=String(value??'');return /^\d{7,15}$/.test(text)?text.slice(0,3)+'****'+text.slice(-4):text.includes('*')?text:'—';};
const currentMembership=(row:RecordModel)=>row.status==='active';
const sortUnits=(a:RecordModel,b:RecordModel)=>Number(a.fields.sort_order??0)-Number(b.fields.sort_order??0)||a.name.localeCompare(b.name,'zh-CN')||a.id.localeCompare(b.id);

/** Read-only projection. Names, departments and role labels never create membership or authority. */
export function projectSecurityOverview(facts:readonly RecordModel[]) {
 const rows=(module:RecordModel['module'])=>facts.filter(row=>row.module===module);
 const human=rows('users').filter(row=>row.fields.principal_kind==='human');const organizations=rows('organizations');const units=rows('units').sort(sortUnits);
 const memberships=rows('memberships').filter(row=>currentMembership(row)&&human.some(user=>user.id===row.fields.platform_user_id)&&units.some(unit=>unit.id===row.fields.organization_unit_id));
 const platformRoles=rows('platform-roles'),businessRoles=rows('business-roles'),bindings=rows('bindings'),providers=rows('providers');
 const audit=rows('audit').sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt)||a.id.localeCompare(b.id));
 const users:SecurityUserRow[]=human.map(user=>({user,phone:maskPhone(user.fields.phone),departments:unique(memberships.filter(row=>row.fields.platform_user_id===user.id).flatMap(row=>units.filter(unit=>unit.id===row.fields.organization_unit_id).map(unit=>unit.name))),platformRoles:platformRoles.filter(role=>stringList(role.fields.member_ids).includes(user.id)).map(role=>role.name),businessRoles:businessRoles.filter(role=>stringList(role.fields.member_ids).includes(user.id)).map(role=>role.name),source:String(user.fields.source_system||'平台维护')}));
 const identityCounts=providers.map(provider=>({id:provider.id,name:provider.name,count:unique(bindings.filter(binding=>binding.status==='active'&&binding.fields.identity_provider_id===provider.id&&human.some(user=>user.id===binding.fields.platform_user_id)).map(binding=>String(binding.fields.platform_user_id))).length}));
 const imports=audit.filter(row=>/^(organization|user|membership)[._:-].*import|^import[._:-].*(organization|user|membership)/i.test(String(row.fields.event??'')));
 const pendingChanges=imports.filter(row=>['pending','待确认'].includes(row.status));
 const metrics={users:human.length,platformRoles:platformRoles.length,businessRoles:businessRoles.length,
  pendingMappings:bindings.filter(row=>row.fields.principal_kind!=='service'&&['pending','unmapped','conflict','待匹配','待确认'].includes(row.status)).length,
  highRiskAudit:audit.some(row=>row.fields.risk||row.fields.severity)?audit.filter(row=>['high','critical','高风险'].includes(String(row.fields.risk??row.fields.severity))).length:null,
  organizationMembers:unique(memberships.map(row=>String(row.fields.platform_user_id))).length,departments:units.filter(row=>row.fields.parent_id).length,
  pendingChanges:pendingChanges.some(row=>typeof row.fields.pending_count==='number')?pendingChanges.reduce((count,row)=>count+(typeof row.fields.pending_count==='number'&&Number.isSafeInteger(row.fields.pending_count)&&row.fields.pending_count>0?row.fields.pending_count:0),0):null,
 };
 const defaultUnitId=units.find(unit=>memberships.some(row=>row.fields.organization_unit_id===unit.id))?.id??units[0]?.id??'';
 const phoneVerified=human.some(row=>typeof row.fields.phone_verified==='boolean')?human.filter(row=>row.fields.phone_verified===true).length:null;
 return {users,organizations,units,memberships,platformRoles,businessRoles,identityCounts,phoneVerified,audit,imports,pendingChanges,metrics,defaultUnitId};
}
export type SecurityOverview=ReturnType<typeof projectSecurityOverview>;
export async function securityOverview(service:PlatformService=platform):Promise<SecurityOverview>{return projectSecurityOverview((await Promise.all(securityOverviewModules.map(module=>service.list(module)))).flat());}

/** Atomic read snapshot retains its last successful projection during refresh/error. */
export class SecurityOverviewQuery {
 private version=0;private state:{view:SecurityOverview|null;loading:boolean;error:string}={view:null,loading:true,error:''};private listeners=new Set<()=>void>();
 constructor(private readonly service:PlatformService=platform){}
 snapshot=()=>this.state;
 subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
 cancel=()=>{this.version++;};
 private update(value:typeof this.state){this.state=value;this.listeners.forEach(listener=>listener());}
 refresh=async()=>{const version=++this.version;this.update({...this.state,loading:true,error:''});try{const view=await securityOverview(this.service);if(this.version===version)this.update({view,loading:false,error:''});}catch(error){if(this.version===version)this.update({...this.state,loading:false,error:error instanceof Error?error.message:'概览读取失败'});}};
}

export function securityUsers(view:SecurityOverview,query:string,status:string) {
 const keyword=query.trim().toLocaleLowerCase();return view.users.filter(row=>(!status||row.user.status===status)&&(!keyword||[row.user.name,row.user.fields.username,row.user.fields.phone,...row.departments,...row.businessRoles,...row.platformRoles].join(' ').toLocaleLowerCase().includes(keyword)));
}
function subtree(view:SecurityOverview,id:string) {
 const unit=view.units.find(row=>row.id===id);const ids=new Set<string>();if(!unit)return ids;
 const queue=[id];for(let i=0;i<queue.length;i++){const current=queue[i];if(ids.has(current))continue;ids.add(current);view.units.filter(row=>row.fields.organization_id===unit.fields.organization_id&&row.fields.parent_id===current&&!ids.has(row.id)).forEach(row=>queue.push(row.id));}return ids;
}
export function organizationMembers(view:SecurityOverview,id:string,query:string) {
 const ids=subtree(view,id);const members=unique(view.memberships.filter(row=>ids.has(String(row.fields.organization_unit_id))).map(row=>String(row.fields.platform_user_id)));
 const all=view.users.filter(row=>members.includes(row.user.id));const matching=securityUsers(view,query,'');
 const rows=all.filter(row=>matching.includes(row)).map(row=>{const sources=unique(view.memberships.filter(member=>member.fields.platform_user_id===row.user.id&&ids.has(String(member.fields.organization_unit_id))&&member.fields.source_system).map(member=>String(member.fields.source_system)));return {...row,source:sources.join('、')||row.source};});
 return {rows,total:all.length,enabled:all.filter(row=>row.user.status==='enabled').length,disabled:all.filter(row=>row.user.status==='disabled').length,includesDescendants:ids.size>1};
}
export function organizationTree(view:SecurityOverview,query:string) {
 const keyword=query.trim().toLocaleLowerCase();const visible=new Set<string>();
 for(const unit of view.units.filter(row=>!keyword||[row.name,row.fields.code].join(' ').toLocaleLowerCase().includes(keyword))){let current:RecordModel|undefined=unit;const seen=new Set<string>();while(current&&!seen.has(current.id)){visible.add(current.id);seen.add(current.id);current=view.units.find(parent=>parent.id===current?.fields.parent_id&&parent.fields.organization_id===unit.fields.organization_id);}}
 const result:{unit:RecordModel;depth:number;memberCount:number}[]=[];const visited=new Set<string>();
 function visit(unit:RecordModel,depth:number){if(visited.has(unit.id)||!visible.has(unit.id))return;visited.add(unit.id);result.push({unit,depth,memberCount:organizationMembers(view,unit.id,'').total});view.units.filter(row=>row.fields.parent_id===unit.id&&row.fields.organization_id===unit.fields.organization_id).forEach(child=>visit(child,depth+1));}
 view.units.filter(unit=>!unit.fields.parent_id||!view.units.some(row=>row.id===unit.fields.parent_id)).forEach(unit=>visit(unit,0));
 // Malformed historical trees remain inspectable without recursive loops or inferred repairs.
 view.units.filter(unit=>!visited.has(unit.id)).forEach(unit=>visit(unit,0));return result;
}
