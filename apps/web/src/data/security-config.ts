import { DataError, type RecordModel } from './contracts';
import { platform, type PlatformService } from './service';
import { requireRoleManagement } from './control-plane';
export interface PermissionMenuNode { id:string;label:string;publish?:boolean;children?:PermissionMenuNode[] }
export const permissionMenu:PermissionMenuNode[]=[{id:'businesses',label:'业务中心',children:[{id:'businesses.designer',label:'业务设计器',children:[{id:'businesses.designer.nodes',label:'节点配置'},{id:'businesses.designer.roles',label:'角色映射'}]},{id:'businesses.versions',label:'业务版本',publish:true}]},{id:'integrations',label:'数据与集成'},{id:'knowledge',label:'知识中心'},{id:'security',label:'组织与安全'},{id:'settings',label:'系统设置'}];
export function previewPermissions(role:RecordModel):Record<string,boolean>{
  try{const parsed:unknown=JSON.parse(String(role.fields.menu_permissions??'{}'));if(!parsed||typeof parsed!=='object')return {};return Object.fromEntries(Object.entries(parsed).filter((entry):entry is [string,boolean]=>typeof entry[1]==='boolean'));}catch{return {};}
}
export async function saveRoleConfiguration(role:RecordModel,permissions:Record<string,boolean>,reason:string,service:PlatformService=platform,publishConfirmed=false,actorId='u1'){
  const actor=await requireRoleManagement(actorId,service);
  if(role.module!=='platform-roles')throw new DataError('validation','只能编辑平台菜单配置');
  if(service.modeFor('platform-roles')==='api')throw new DataError('unsupported','平台角色预览配置 API 尚未提供');
  if(!reason.trim())throw new DataError('validation','请填写权限变更说明');
  const current=await service.get('platform-roles',role.id);if(current.revision!==role.revision)throw new DataError('conflict','角色已变更，请重新查看差异');
  if(current.fields.last_administrator===true&&(!permissions['security.view']||!permissions['security.edit']))throw new DataError('conflict','不能移除最后一个管理员的管理入口');
  const previous=previewPermissions(current);
  function keys(nodes:PermissionMenuNode[]):string[]{return nodes.flatMap(node=>[node.id+'.view',node.id+'.edit',...(node.publish?[node.id+'.publish']:[]),...keys(node.children??[])]);}
  const allowed=new Set(keys(permissionMenu));if(Object.keys(permissions).some(key=>!allowed.has(key)))throw new DataError('validation','包含未定义的菜单或动作');
  for(const [key,enabled] of Object.entries(permissions))if(enabled&&/\.(edit|publish)$/.test(key)&&!permissions[key.replace(/\.(edit|publish)$/,'.view')])throw new DataError('validation','编辑或发布需要对应页面可见');
  if(Object.entries(permissions).some(([key,enabled])=>key.endsWith('.publish')&&enabled&&!previous[key])&&!publishConfirmed)throw new DataError('validation','新增高风险发布权限需要单独确认影响范围');
  const updated=await service.save({...current,status:current.status==='Draft'?'enabled':current.status,fields:{...current.fields,menu_permissions:JSON.stringify(permissions)}});
  await service.create('audit',{name:'platform-role.preview.updated',description:reason,status:'success',fields:{actor:actor.id,target:role.id,configuration_only:true,previous:JSON.stringify(previewPermissions(current)),next:JSON.stringify(permissions)},links:[role.id]});return updated;
}
export async function createPreviewRole(business:boolean,name:string,code:string,description:string,service:PlatformService=platform,actorId='u1',initialStatus='enabled'){
  await requireRoleManagement(actorId,service);
  const module=business?'business-roles':'platform-roles';if(!/^[a-z][a-z0-9_]{2,63}$/.test(code))throw new DataError('validation','角色编码需为 3–64 位小写字母、数字或下划线');
  if((await service.list(module)).some(role=>role.fields.code===code))throw new DataError('conflict','角色编码已存在');
  if(!description.trim())throw new DataError('validation','请填写职责说明');
  if(!['enabled','disabled'].includes(initialStatus))throw new DataError('validation','角色导入状态必须为启用（enabled）或停用（disabled）');
  return service.create(module,{name,description,status:business?initialStatus:'Draft',fields:{code,member_ids:'[]',members:'',scope:business?'enterprise':'platform',menu_permissions:'{}'}});
}
export async function saveRoleDetails(role:RecordModel,name:string,description:string,status:string,service:PlatformService=platform,actorId='u1'){
  await requireRoleManagement(actorId,service);
  if(!description.trim())throw new DataError('validation','请填写职责说明');
  const current=await service.get(role.module,role.id);if(current.revision!==role.revision)throw new DataError('conflict','角色已变更，请刷新');
  if(status==='disabled'&&(await service.list('work')).some(task=>task.fields.role_ref===role.id&&['待处理','待补录'].includes(task.status)))throw new DataError('conflict','角色仍被待处理任务引用，不能停用');
  if(status==='disabled'&&current.fields.last_administrator===true)throw new DataError('conflict','不能停用最后一个平台管理员');
  return service.save({...current,name,description,status});
}
