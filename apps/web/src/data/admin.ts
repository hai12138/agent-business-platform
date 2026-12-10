import { adminImportField } from './admin-display';
import { DataError, type RecordModel, type RepositoryMutation } from './contracts';
import { platform, type PlatformService } from './service';
import { requireRoleManagement } from './control-plane';
import { randomId } from './webcrypto';
export interface UserFieldDifference {field:'name'|'phone'|'department';before:string;after:string;authority:string}
export interface UserImportRow { line:number;name:string;phone:string;department:string;unitId:string;source?:string;externalId?:string;existingId?:string;expectedRevision?:number;operation?:string;differences?:UserFieldDifference[];error:string }
function userDifferences(user:RecordModel,row:Pick<UserImportRow,'name'|'phone'|'department'>):UserFieldDifference[]{
  return (['name','phone','department'] as const).flatMap(field=>{const before=String(field==='name'?user.name:user.fields[field]??'');return before===row[field]?[]:[{field,before,after:row[field],authority:String(user.fields['authority_'+field]??'platform')}];});
}
export function csvRowsWithLines(text:string):{cells:string[];line:number}[]{
  const rows:{cells:string[];line:number}[]=[];let row:string[]=[];let field='';let quoted=false;let line=1,rowLine=1;
  for(let i=0;i<text.length;i++){const char=text[i];if(char==='"'){if(quoted&&text[i+1]==='"'){field+='"';i++;}else quoted=!quoted;}else if(char===','&&!quoted){row.push(field);field='';}else if(char==='\n'&&!quoted){row.push(field.replace(/\r$/,''));rows.push({cells:row,line:rowLine});row=[];field='';rowLine=line+1;}else field+=char;if(char==='\n')line++;}
  if(quoted)throw new DataError('validation','CSV 引号未闭合');
  if(field||row.length){row.push(field);rows.push({cells:row,line:rowLine});}return rows;
}
export function csvRows(text:string):string[][]{return csvRowsWithLines(text).map(row=>row.cells);}
export async function previewUserImport(text:string,service:PlatformService=platform):Promise<UserImportRow[]>{
  const rows=csvRowsWithLines(text.replace(/^\uFEFF/,''));const header=rows.shift()?.cells.map(v=>v.trim());
  if(!header||!['name','phone','department'].every(key=>header.includes(key)))throw new DataError('validation','CSV 需包含 name,phone,department 列');
  if(rows.length>500)throw new DataError('validation','单次预览最多 500 行');
  const users=await service.list('users');const units=await service.list('units');const seen=new Set<string>();
  const unitPath=(unit:RecordModel)=>{const names:string[]=[];const visited=new Set<string>();let current:RecordModel|undefined=unit;while(current){if(visited.has(current.id))return '';visited.add(current.id);names.unshift(current.name);current=units.find(parent=>parent.id===current?.fields.parent_id);}return names.join('/');};
  return rows.map(({cells,line})=>{
    const value=(key:string)=>(cells[header.indexOf(key)]??'').trim();const name=value('name');const phone=value('phone');const department=value('department');
    const source=value('source_system');const externalId=value('external_id');const operation=value('operation')||'upsert';const stableMatches=source&&externalId?users.filter(user=>user.fields.source_system===source&&user.fields.external_id===externalId):[];
    const matches=units.filter(unit=>(unit.name===department||unitPath(unit)===department)&&unit.status==='enabled');const identityKey=source&&externalId?source+'::'+externalId:phone;
    if(operation==='deleted'){
      const current=stableMatches[0];const error=cells.length>header.length?'数据列超过表头':seen.has(identityKey)?'文件内主体重复':stableMatches.length!==1?'外部删除未匹配唯一已有主体':current.fields.principal_kind!=='human'?'服务身份不能导入为人员':current.fields.authority_status!==source?'来源没有主体生命周期字段权威':'';
      seen.add(identityKey);return {line,name:current?.name??name,phone:String(current?.fields.phone??phone),department:String(current?.fields.department??department),unitId:'',source,externalId,existingId:current?.id,expectedRevision:current?.revision,operation,differences:[],error};
    }
    const differences=stableMatches[0]?userDifferences(stableMatches[0],{name,phone,department}):[];
    const error=cells.length>header.length?'数据列超过表头':!name?'名称为空':!/^\d{7,15}$/.test(phone)?'手机号格式无效':seen.has(identityKey)?'文件内主体重复':matches.length!==1?'组织单元不存在或名称不唯一':stableMatches.length>1?'稳定外部标识冲突':!!source!==!!externalId?'来源与外部 ID 必须同时提供':users.some(user=>user.id!==stableMatches[0]?.id&&user.fields.phone===phone)?'联系方式冲突，需要稳定外部标识确认；不会自动合并':stableMatches[0]?.status==='disabled'?'已有主体已停用，不自动恢复':differences.some(item=>item.authority!==source)?'字段权威不属于当前来源：'+differences.filter(item=>item.authority!==source).map(item=>adminImportField(item.field,'user')+' → '+item.authority).join('、'):'';
    seen.add(identityKey);return {line,name,phone,department,unitId:matches[0]?.id??'',source,externalId,existingId:stableMatches[0]?.id,expectedRevision:stableMatches[0]?.revision,operation,differences,error:operation!=='upsert'?'不支持的来源操作':error};
  });
}
export async function commitUserImport(plan:UserImportRow[],service:PlatformService=platform){
  if(['users','memberships','units','organizations'].some(module=>service.modeFor(module as 'users'|'memberships'|'units'|'organizations')==='api'))throw new DataError('unsupported','用户批量导入与来源字段权威 API 尚未提供');
  const results:{line:number;status:string}[]=[];
  for(const row of plan.filter(item=>!item.error)){
    try{
      const input={name:row.name,description:'文件导入预览',status:'enabled',fields:{phone:row.phone,department:row.department,principal_kind:'human',source_system:row.source??'',external_id:row.externalId??''}};
      const previous=row.existingId?await service.get('users',row.existingId):null;
      if(previous&&(!row.source||!row.externalId||previous.fields.source_system!==row.source||previous.fields.external_id!==row.externalId))throw new DataError('conflict','来源与稳定外部标识不一致，不覆盖已有主体');
      if(row.operation==='deleted'){
        if(!previous||previous.revision!==row.expectedRevision||previous.fields.principal_kind!=='human'||previous.fields.authority_status!==row.source)throw new DataError('conflict','主体修订或生命周期字段权威已变化，请重新预览');
        if(previous.status!=='disabled')await service.mock.commit({updates:[{...previous,status:'disabled'}],creates:[]});results.push({line:row.line,status:'已停用，历史成员关系与身份事实保留'});continue;
      }
      if(row.operation&&row.operation!=='upsert')throw new DataError('validation','不支持的来源操作');
      if(!row.name||!/^\d{7,15}$/.test(row.phone))throw new DataError('validation','用户姓名或手机号无效，请重新预览');
      const unit=await service.get('units',row.unitId);const organization=await service.get('organizations',String(unit.fields.organization_id));if(unit.status!=='enabled'||organization.status!=='enabled')throw new DataError('conflict','组织或单元已停用，请重新预览');
      if(previous&&(previous.status!=='enabled'||previous.fields.principal_kind!=='human'||previous.revision!==row.expectedRevision))throw new DataError('conflict','主体状态或基础修订已变化，请重新预览');
      if(previous&&userDifferences(previous,row).some(item=>item.authority!==row.source))throw new DataError('conflict','字段权威不属于当前来源，禁止覆盖');
      const users=await service.list('users');if(users.some(user=>user.id!==previous?.id&&(user.fields.phone===row.phone||row.source&&row.externalId&&user.fields.source_system===row.source&&user.fields.external_id===row.externalId)))throw new DataError('conflict','联系方式或外部标识已被使用，请重新预览');
      const memberships=await service.list('memberships');
      const userId=previous?.id??randomId();const changed=previous&&userDifferences(previous,row).length>0;
      const creates:Array<RepositoryMutation['creates'][number]>=previous?[]:[{module:'users',id:userId,input:{...input,fields:{...input.fields,authority_name:row.source||'platform',authority_phone:row.source||'platform',authority_department:row.source||'platform',authority_status:row.source||'platform'}}}];
      if(!memberships.some(item=>item.fields.platform_user_id===userId&&item.fields.organization_unit_id===row.unitId))creates.push({module:'memberships',id:randomId(),input:{name:row.name,description:'CSV 导入成员关系',status:'active',fields:{platform_user_id:userId,organization_unit_id:row.unitId,membership_type:'employee',is_primary:false}}});
      const mutation:RepositoryMutation={
        updates:changed?[{...previous,name:row.name,fields:{...previous.fields,...input.fields}}]:[],
        creates,
        checks:[unit,organization,...(previous&&!changed?[previous]:[])],
      };
      if(mutation.updates.length||mutation.creates.length)await service.mock.commit(mutation);
      results.push({line:row.line,status:'已导入'});
    }catch(reason){results.push({line:row.line,status:String(reason)});}
  }
  return results;
}
/** Frontend-only preview configuration; never an authorization decision or S1-03 endpoint. */
export async function assignPreviewRole(role:RecordModel,userIds:string[],service:PlatformService=platform,actorId='u1'){
  await requireRoleManagement(actorId,service);
  if(role.module!=='business-roles'&&role.module!=='platform-roles')throw new DataError('validation','请选择角色');
  if(role.status!=='enabled')throw new DataError('conflict','角色已停用');
  const users=await service.list('users');const selected=users.filter(user=>userIds.includes(user.id)&&user.status==='enabled');
  if(selected.length!==new Set(userIds).size)throw new DataError('validation','包含无效或停用的用户');
  const current = await service.get(role.module,role.id);
  if (current.revision !== role.revision) throw new DataError('conflict','角色已修改，请刷新后复核');
  const existing: unknown = JSON.parse(String(current.fields.member_ids ?? '[]'));
  if (!Array.isArray(existing) || !existing.every(id => typeof id === 'string')) throw new DataError('validation','角色成员需要稳定平台 ID');
  if (!current.fields.member_ids && current.fields.members) throw new DataError('conflict','已有成员缺少稳定 ID，请重新载入可信成员记录');
  const allIds = [...new Set([...existing as string[], ...userIds])];
  if (allIds.length === existing.length) return current;
  return service.save({...current,fields:{...current.fields,member_ids:JSON.stringify(allIds),members:allIds.map(id=>users.find(user=>user.id===id)?.name??id).join('、')}});
}
export interface AuditExportScope { actorId:string;from:string;to:string;target:string;reason:string;fields:string[] }
export async function auditExport(service:PlatformService=platform,scope?:AuditExportScope){
  const actor=await service.get('users',scope?.actorId??'u1');
  if(actor.status!=='enabled'||actor.fields.principal_kind!=='human'||actor.fields.audit_export!==true)throw new DataError('permission','当前主体没有审计导出权限');
  if(!scope||!scope.reason.trim()||!scope.target||!Number.isFinite(Date.parse(scope.from))||!Number.isFinite(Date.parse(scope.to))||Date.parse(scope.to)<Date.parse(scope.from)||Date.parse(scope.to)-Date.parse(scope.from)>31*86400000)throw new DataError('validation','请指定范围、31 天内的时间区间与导出原因');
  if(!scope.fields.length||scope.fields.some(field=>!['id','event','actor','target','time'].includes(field)))throw new DataError('validation','导出字段不在脱敏白名单');
  const rows=(await service.list('audit')).filter(row=>(scope.target==='all'||row.fields.target===scope.target)&&Date.parse(row.updatedAt)>=Date.parse(scope.from)&&Date.parse(row.updatedAt)<=Date.parse(scope.to));
  await service.create('audit',{name:'audit.export.requested',description:scope.reason,status:'success',fields:{actor:actor.id,target:scope.target,from:scope.from,to:scope.to,columns:scope.fields.join(','),count:rows.length},links:[]});
  const escape=(value:string)=>'"'+(/^[=+\-@]/.test(value)?"'":'')+value.replaceAll('"','""')+'"';
  return [scope.fields.join(','),...rows.map(row=>scope.fields.map(field=>escape(String(({id:row.id,event:row.name,actor:row.fields.actor,target:row.fields.target,time:row.updatedAt} as Record<string,unknown>)[field]??''))).join(','))].join('\r\n');
}

export async function assignPreviewRoles(roleIds:string[],userIds:string[],service:PlatformService=platform,actorId='u1'){
  await requireRoleManagement(actorId,service);
  if(service.modeFor('business-roles')==='api'||service.modeFor('platform-roles')==='api')throw new DataError('unsupported','角色配置 API 尚未提供');
  if(!roleIds.length||!userIds.length)throw new DataError('validation','请选择至少一个用户和角色');
  const roles=[...await service.list('business-roles'),...await service.list('platform-roles')];const results:{roleId:string;userId:string;status:string}[]=[];
  for(const roleId of [...new Set(roleIds)])for(const userId of [...new Set(userIds)]){
    try {const initial=roles.find(role=>role.id===roleId);if(!initial)throw new DataError('not_found','角色不存在');const role=await service.get(initial.module,roleId);const ids:unknown=JSON.parse(String(role.fields.member_ids??'[]'));const exists=Array.isArray(ids)&&ids.includes(userId);await assignPreviewRole(role,[userId],service,actorId);results.push({roleId,userId,status:exists?'已存在，跳过':'已追加'});}catch(reason){results.push({roleId,userId,status:String(reason)});}
  }
  return results;
}

export async function bindVerifiedIdentity(binding:RecordModel,platformUserId:string,service:PlatformService=platform){
  if(service.modeFor('bindings')==='api')throw new DataError('unsupported','可信身份映射复核 API 尚未提供');
  const current=await service.get('bindings',binding.id);const user=await service.get('users',platformUserId);const provider=await service.get('providers',String(current.fields.identity_provider_id));
  if(current.revision!==binding.revision)throw new DataError('conflict','映射已变更，请重新复核');
  const candidates:unknown=JSON.parse(String(current.fields.candidate_ids??'[]'));
  if(current.fields.verification!=='verified'||current.fields.enterprise_verified!==true||current.fields.identity_verified!==true||!Array.isArray(candidates)||candidates.length!==1||candidates[0]!==platformUserId)throw new DataError('permission','可信企业、外部身份验证和唯一候选证据不完整');
  if(user.status!=='enabled'||user.fields.principal_kind!=='human'||current.fields.principal_kind!=='human'||provider.status!=='enabled')throw new DataError('permission','只能映射启用的人员平台用户');
  const bindings=await service.list('bindings');if(bindings.some(row=>row.id!==current.id&&row.status==='active'&&row.fields.identity_provider_id===current.fields.identity_provider_id&&row.fields.subject===current.fields.subject))throw new DataError('conflict','相同来源与外部身份已绑定');
  return service.save({...current,status:'active',fields:{...current.fields,platform_user_id:platformUserId,mapped_at:new Date().toISOString()}});
}

export async function disablePreviewRole(role:RecordModel,service:PlatformService=platform,actorId='u1'){
  await requireRoleManagement(actorId,service);
  const tasks=await service.list('work');if(tasks.some(task=>task.fields.role_ref===role.id&&['待处理','待补录'].includes(task.status)))throw new DataError('conflict','角色仍有待处理业务任务，不能停用');
  const businesses=await service.list('businesses');if(businesses.some(business=>business.status!=='disabled'&&(Object.values(business.fields).includes(role.id)||business.links.includes(role.id))))throw new DataError('conflict','角色仍有业务引用，先复核依赖与替代职责');
  if(role.fields.last_administrator===true)throw new DataError('conflict','不能停用最后一个有效平台管理员');
  return service.setStatus(role,'disabled');
}
