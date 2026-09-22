import { DataError,type RecordModel } from './contracts';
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
export interface UserConversation {id:string;agentId:string;title:string;updatedAt:string;legacy:boolean;messages:RecordModel[];interactions:RecordModel[]}
/** Read-only grouping; legacy user-message anchors remain readable, never silently merged. */
export function conversationGroups(actor:RecordModel|undefined,messages:RecordModel[],interactions:RecordModel[],agentId?:string):UserConversation[]{
 if(!actor||actor.status!=='enabled'||actor.fields.principal_kind!=='human')return [];
 const groups=new Map<string,UserConversation>();const legacyAnchor=new Map<string,string>();
 for(const message of messages){
  if(message.fields.actor!==actor.id||(agentId&&message.fields.agent!==agentId))continue;
  const agent=String(message.fields.agent);const explicit=typeof message.fields.conversation==='string'&&message.fields.conversation!==''?message.fields.conversation:undefined;
  if(!explicit&&message.fields.role==='user')legacyAnchor.set(agent,'legacy:'+message.id);
  const id=explicit??legacyAnchor.get(agent)??'legacy:'+message.id;const key=agent+'\u0000'+id;
  const group=groups.get(key)??{id,agentId:agent,title:message.description,updatedAt:message.updatedAt,legacy:!explicit,messages:[],interactions:[]};
  group.messages.push(message);if(message.updatedAt>group.updatedAt)group.updatedAt=message.updatedAt;groups.set(key,group);
 }
 for(const group of groups.values())group.interactions=interactions.filter(record=>record.fields.actor===actor.id&&record.fields.agent===group.agentId&&(record.fields.conversation===group.id||(!record.fields.conversation&&group.messages.some(message=>message.id===record.fields.message))));
 return [...groups.values()].sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt));
}
export async function userConversationView(selector:string,agentId:string,actorId:string,service:PlatformService=platform){
 const workspace=await userWorkspace(actorId,service);const groups=conversationGroups(workspace.actor,workspace.messages,workspace.interactions,agentId);
 const conversation=groups.find(group=>group.id===selector||group.messages.some(message=>message.id===selector));
 if(!conversation)throw new DataError('permission','没有访问该会话的权限');return conversation;
}
