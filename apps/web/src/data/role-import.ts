import { DataError } from './contracts';
import { csvRows } from './admin';
import { createPreviewRole } from './security-config';
import { platform,type PlatformService } from './service';
import { requireRoleManagement } from './control-plane';
export interface RoleImportRow { name:string;code:string;description:string;status?:string;error:string }
export async function previewRoleImport(text:string,service:PlatformService=platform){
  const rows=csvRows(text);const headers=rows.shift()?.map(value=>value.trim());if(!headers||!['name','code','description'].every(key=>headers.includes(key)))throw new DataError('validation','角色 CSV 需包含 name,code,description');
  if(rows.length>500)throw new DataError('validation','单次最多 500 行');const roles=await service.list('business-roles');const seen=new Set<string>();
  return rows.filter(cells=>cells.some(Boolean)).map(cells=>{const value=(key:string)=>(cells[headers.indexOf(key)]??'').trim();const name=value('name');const code=value('code');const description=value('description');const status=value('status')||'enabled';const error=!name||!description?'名称与职责说明必填':!/^[a-z][a-z0-9_]{2,63}$/.test(code)?'编码格式无效':!['enabled','disabled'].includes(status)?'状态必须为启用（enabled）或停用（disabled）':seen.has(code)?'文件内编码重复':roles.some(role=>role.fields.code===code)?'编码已存在，保留原职责定义':'';seen.add(code);return {name,code,description,status,error};});
}
export async function commitRoleImport(rows:RoleImportRow[],service:PlatformService=platform,actorId='u1'){
  await requireRoleManagement(actorId,service);
  const results:{code:string;status:string}[]=[];for(const row of rows.filter(item=>!item.error)){try{await createPreviewRole(true,row.name,row.code,row.description,service,actorId,row.status??'enabled');results.push({code:row.code,status:'已创建，未分配成员'});}catch(reason){results.push({code:row.code,status:String(reason)});}}return results;
}
