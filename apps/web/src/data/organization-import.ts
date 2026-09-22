import { DataError,type RecordModel } from './contracts';
import { platform,type PlatformService } from './service';
import { csvRows } from './admin';
export interface OrganizationFieldDifference {field:'name'|'code'|'parent';before:string;after:string;authority:string}
export interface OrganizationImportRow {code:string;name:string;parentCode:string;externalId:string;existingId:string;expectedRevision?:number;action?:'create'|'retain'|'update'|'disable';differences?:OrganizationFieldDifference[];error:string}
function differences(unit:RecordModel,row:Pick<OrganizationImportRow,'name'|'code'|'parentCode'>,units:RecordModel[]):OrganizationFieldDifference[]{
 const values:{field:OrganizationFieldDifference['field'];before:string;after:string}[]=[{field:'name',before:unit.name,after:row.name},{field:'code',before:String(unit.fields.code),after:row.code},{field:'parent',before:String(units.find(item=>item.id===unit.fields.parent_id)?.fields.code??''),after:row.parentCode}];
 return values.filter(item=>item.before!==item.after).map(item=>({...item,authority:String(unit.fields['authority_'+item.field]??'platform')}));
}
export async function previewOrganizationImport(text:string,organizationId:string,source:string,service:PlatformService=platform){
 const organization=await service.get('organizations',organizationId);if(organization.status!=='enabled'||!source.trim())throw new DataError('validation','请选择启用企业组织和导入来源');
 const lines=csvRows(text.trim().replace(/^\uFEFF/,''));const headers=lines.shift()?.map(value=>value.trim());if(!headers||!['code','name','parent_code','external_id'].every(key=>headers.includes(key)))throw new DataError('validation','组织 CSV 需包含 code,name,parent_code,external_id');
 if(lines.length>500)throw new DataError('validation','单次导入最多 500 行');
 const units=(await service.list('units')).filter(unit=>unit.fields.organization_id===organizationId);const seenCodes=new Set<string>(),seenExternal=new Set<string>();
 const rows:OrganizationImportRow[]=lines.filter(cells=>cells.some(Boolean)).map(cells=>{
  const value=(key:string)=>(cells[headers.indexOf(key)]??'').trim();const code=value('code'),name=value('name'),parentCode=value('parent_code'),externalId=value('external_id'),operation=value('operation');
  const matched=units.filter(unit=>unit.fields.source_system===source&&unit.fields.external_id===externalId);const current=matched[0],removed=operation==='deleted';
  const changes=current&&!removed?differences(current,{name,code,parentCode},units):[];
  const error=operation&&!['upsert','deleted'].includes(operation)?'不支持的来源操作':removed&&(!current||current.fields.authority_status!==source)?'来源没有该节点的生命周期权威，待人工复核':!code||!name||!externalId?'编码、名称和外部 ID 必填':seenCodes.has(code)||seenExternal.has(externalId)?'导入文件内稳定标识冲突':matched.length>1?'外部来源映射不唯一':units.some(unit=>unit.fields.code===code&&unit.id!==current?.id)?'已有编码冲突，保留原记录':parentCode===code?'节点不能作为自身父级':changes.some(item=>item.authority!==source)?'字段权威不属于当前来源：'+changes.filter(item=>item.authority!==source).map(item=>item.field+' → '+item.authority).join('、'):'';
  seenCodes.add(code);seenExternal.add(externalId);return {code,name,parentCode,externalId,existingId:current?.id??'',expectedRevision:current?.revision,action:removed?'disable':current?changes.length?'update':'retain':'create',differences:changes,error};
 });
 for(const row of rows){if(row.action==='disable')continue;let parent=row.parentCode;const visited=new Set([row.code]);while(parent&&!row.error){if(visited.has(parent)){row.error='组织路径形成循环';break;}visited.add(parent);const planned=rows.find(item=>item.code===parent);if(planned){parent=planned.parentCode;continue;}const existing=units.find(unit=>unit.fields.code===parent);if(!existing){row.error='父级不在文件或平台组织中';break;}parent=String(units.find(unit=>unit.id===existing.fields.parent_id)?.fields.code??'');}}
 return rows;
}
export async function commitOrganizationImport(rows:OrganizationImportRow[],organizationId:string,source:string,service:PlatformService=platform){
 if(service.modeFor('units')==='api')throw new DataError('unsupported','组织批量导入 API 尚未提供');
 const organization=await service.get('organizations',organizationId);if(organization.status!=='enabled'||!source.trim())throw new DataError('conflict','组织或来源已不可用');
 const pending=rows.filter(row=>!row.error).map(row=>({...row}));const results:{code:string;status:string}[]=[];
 while(pending.length){let progress=false;for(let index=pending.length-1;index>=0;index--){
  const row=pending[index],units=(await service.list('units')).filter(unit=>unit.fields.organization_id===organizationId);const parent=units.find(unit=>unit.fields.code===row.parentCode);
  if(row.action!=='disable'&&row.parentCode&&!parent)continue;
  try{
   if(row.existingId){
    const current=await service.get('units',row.existingId);
    if(current.revision!==row.expectedRevision||current.fields.organization_id!==organizationId||current.fields.source_system!==source||current.fields.external_id!==row.externalId)throw new DataError('conflict','来源、稳定标识或基础修订已变化，请重新预览');
    if(row.action==='disable'){
     if(current.fields.authority_status!==source)throw new DataError('conflict','来源没有生命周期字段权威');
     await service.setStatus(current,'disabled');results.push({code:row.code,status:'已停用，历史成员关系与业务事实保留'});
    }else{
     const changes=differences(current,row,units);if(changes.some(item=>item.authority!==source))throw new DataError('conflict','字段权威不属于当前来源，禁止覆盖');
     if(units.some(unit=>unit.id!==current.id&&unit.fields.code===row.code))throw new DataError('conflict','组织编码已被使用');
     if(changes.length)await service.save({...current,name:row.name,fields:{...current.fields,code:row.code,parent_id:parent?.id??''}});
     results.push({code:row.code,status:changes.length?'已应用权威字段差异，平台 ID 保持不变':'无差异，保留已有记录'});
    }
   }else{
    if(row.action==='disable')throw new DataError('conflict','外部删除未匹配已有节点，不创建记录');
    if(units.some(unit=>unit.fields.code===row.code||unit.fields.source_system===source&&unit.fields.external_id===row.externalId))throw new DataError('conflict','编码或外部绑定已存在');
    await service.create('units',{name:row.name,description:'来源 '+source+' 的已确认组织导入',status:'enabled',fields:{organization_id:organizationId,parent_id:parent?.id??'',code:row.code,sort_order:0,source_system:source,external_id:row.externalId,authority_name:source,authority_parent:source,authority_code:source,authority_status:source}});
    results.push({code:row.code,status:'已导入，使用平台新 ID'});
   }
  }catch(reason){results.push({code:row.code,status:String(reason)});}
  pending.splice(index,1);progress=true;
 }if(!progress){results.push(...pending.map(row=>({code:row.code,status:'父级未导入，跳过'})));break;}}
 return results;
}
