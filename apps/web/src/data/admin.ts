import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
export interface UserImportRow { line:number;name:string;phone:string;department:string;unitId:string;existingId?:string;error:string }
function csvRows(text:string):string[][]{
  const rows:string[][]=[];let row:string[]=[];let field='';let quoted=false;
  for(let i=0;i<text.length;i++){const char=text[i];if(char==='"'){if(quoted&&text[i+1]==='"'){field+='"';i++;}else quoted=!quoted;}else if(char===','&&!quoted){row.push(field);field='';}else if(char==='\n'&&!quoted){row.push(field.replace(/\r$/,''));rows.push(row);row=[];field='';}else field+=char;}
  if(quoted)throw new DataError('validation','CSV 引号未闭合');
  if(field||row.length){row.push(field);rows.push(row);}return rows;
}
export async function previewUserImport(text:string,service:PlatformService=platform):Promise<UserImportRow[]>{
  const rows=csvRows(text.replace(/^\uFEFF/,''));const header=rows.shift()?.map(v=>v.trim());
  if(!header||!['name','phone','department'].every(key=>header.includes(key)))throw new DataError('validation','CSV 需包含 name,phone,department 列');
  if(rows.length>500)throw new DataError('validation','单次预览最多 500 行');
  const users=await service.list('users');const units=await service.list('units');const seen=new Set<string>();
  return rows.filter(row=>row.some(Boolean)).map((cells,index)=>{const value=(key:string)=>(cells[header.indexOf(key)]??'').trim();const name=value('name');const phone=value('phone');const department=value('department');const matches=units.filter(unit=>unit.name===department&&unit.status==='enabled');const error=!name?'名称为空':!/^\d{7,15}$/.test(phone)?'手机号格式无效':seen.has(phone)?'文件内手机号重复':matches.length!==1?'组织单元不存在或名称不唯一':'';seen.add(phone);return {line:index+2,name,phone,department,unitId:matches[0]?.id??'',existingId:users.find(user=>user.fields.phone===phone)?.id,error};});
}
export async function commitUserImport(plan:UserImportRow[],service:PlatformService=platform){
  const results:{line:number;status:string}[]=[];
  for(const row of plan.filter(item=>!item.error)){
    try{
      const input={name:row.name,description:'CSV 导入预览',status:'enabled',fields:{phone:row.phone,department:row.department,principal_kind:'human'}};
      const user=row.existingId?await service.save({...await service.get('users',row.existingId),name:row.name,fields:input.fields}):await service.create('users',input);
      const memberships=await service.list('memberships');
      if(!memberships.some(item=>item.fields.platform_user_id===user.id&&item.fields.organization_unit_id===row.unitId))await service.create('memberships',{name:user.name,description:'CSV 导入成员关系',status:'active',fields:{platform_user_id:user.id,organization_unit_id:row.unitId,membership_type:'employee',is_primary:false}});
      results.push({line:row.line,status:'已导入'});
    }catch(reason){results.push({line:row.line,status:String(reason)});}
  }
  return results;
}
/** Frontend-only preview configuration; never an authorization decision or S1-03 endpoint. */
export async function assignPreviewRole(role:RecordModel,userIds:string[],service:PlatformService=platform){
  if(role.module!=='business-roles'&&role.module!=='platform-roles')throw new DataError('validation','请选择角色');
  if(role.status!=='enabled')throw new DataError('conflict','角色已停用');
  const users=await service.list('users');const selected=users.filter(user=>userIds.includes(user.id)&&user.status==='enabled');
  if(selected.length!==new Set(userIds).size)throw new DataError('validation','包含无效或停用的用户');
  return service.save({...role,fields:{...role.fields,member_ids:JSON.stringify(userIds),members:selected.map(user=>user.name).join('、')}});
}
export async function auditExport(service:PlatformService=platform){
  const rows=await service.list('audit');const escape=(value:string)=>'"'+(/^[=+\-@]/.test(value)?"'":'')+value.replaceAll('"','""')+'"';
  return ['id,event,actor,target,time',...rows.map(row=>[row.id,row.name,String(row.fields.actor),String(row.fields.target),row.updatedAt].map(escape).join(','))].join('\r\n');
}
