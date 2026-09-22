import { DataError } from './contracts';
import { platform,type PlatformService } from './service';
import { frozenRuntimeSteps,taskAccess } from './runtime';
/** Actor-scoped read projection over shared preview facts; not a new task store. */
export async function userWorkspace(actorId:string,service:PlatformService=platform){
 if(!actorId)throw new DataError('permission','会话不可用，请重新登录');
 const actor=await service.get('users',actorId);
 if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','会话不可用，请重新登录');
 const [allInstances,allTasks,roles,agents,audit,traces,messages,interactions]=await Promise.all((['instances','work','business-roles','agents','audit','traces','messages','interactions'] as const).map(module=>service.list(module)));
 const instances=allInstances.filter(row=>row.fields.applicant===actorId||allTasks.some(task=>task.fields.instance===row.id&&task.fields.assignee===actorId));
 const ids=new Set(instances.map(row=>row.id));const tasks=allTasks.filter(row=>ids.has(String(row.fields.instance)));
 return {actor,instances,tasks,roles,agents:agents.filter(row=>row.status==='Published'),audit:audit.filter(row=>ids.has(String(row.fields.instance))||ids.has(String(row.fields.target))||tasks.some(task=>task.id===row.fields.target)),traces:traces.filter(row=>ids.has(String(row.fields.instance))),messages:messages.filter(row=>row.fields.actor===actorId),interactions:interactions.filter(row=>row.fields.actor===actorId||(row.status==='已提交'&&ids.has(String(row.fields.instance))))};
}
export async function userInstanceView(id:string,actorId:string,service:PlatformService=platform){
 const workspace=await userWorkspace(actorId,service);const instance=workspace.instances.find(row=>row.id===id);
 if(!instance)throw new DataError('permission','没有访问该业务实例的权限');
 return {...workspace,instance,steps:frozenRuntimeSteps(instance),tasks:workspace.tasks.filter(row=>row.fields.instance===id).map(task=>({task,access:taskAccess(task,instance,workspace.actor,workspace.roles)}))};
}
