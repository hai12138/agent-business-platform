import { DataError, type ConversationScenario, type InteractionSchema, type RecordModel, type Scalar } from './contracts';
import { platform, type PlatformService } from './service';
import { frozenRuntimeSteps } from './runtime';
import { requirePreviewModelAdmission } from './model-admission';
export const previewInteraction:InteractionSchema={title:'业务申请确认',fields:[{key:'applicant',label:'申请人',type:'text',readonly:true,value:'当前预览用户'},{key:'subject',label:'申请事项',type:'text',required:true},{key:'quantity',label:'数量',type:'number',required:true,integer:true,min:1,value:1},{key:'category',label:'类别',type:'select',required:true,options:['业务办理','信息查询','协作请求']},{key:'date',label:'期望日期',type:'date',required:true}],columns:['校验项','状态'],rows:[['字段完整性','提交前检查']],actionLabel:'确认提交申请'};
async function actorFor(service:PlatformService,actorId:string){
  if((['users','messages','interactions','instances','work'] as const).some(module=>service.modeFor(module)==='api'))throw new DataError('unsupported','用户交互尚无 API Contract');
  const actor=await service.get('users',actorId);if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','当前主体没有办理权限');return actor;
}
function schemaFor(record:RecordModel):InteractionSchema{try{const schema=JSON.parse(String(record.fields.schema)) as InteractionSchema;if(!Array.isArray(schema.fields)||!schema.title)throw new Error();return schema;}catch{throw new DataError('validation','交互 Schema 不可用');}}
export function validateInteraction(schema:InteractionSchema,input:Record<string,Scalar>){
  const values:Record<string,Scalar>={};const errors:Record<string,string>={};
  for(const field of schema.fields){
    if(field.compute)continue;
    const value=field.readonly?field.value:input[field.key];values[field.key]=value??'';
    if(field.required&&(value===undefined||String(value).trim()==='')){errors[field.key]='请填写'+field.label;continue;}
    if(value===undefined||String(value).trim()==='')continue;
    if(field.type==='number'){
      const number=Number(value);if(!Number.isFinite(number)||(field.min!==undefined&&number<field.min)||(field.max!==undefined&&number>field.max))errors[field.key]=field.label+'超出允许范围';
      else if(field.integer&&!Number.isInteger(number))errors[field.key]=field.label+'必须为正整数';
      else if(field.precision!==undefined&&!new RegExp('^\\d+(?:\\.\\d{1,'+field.precision+'})?$').test(String(value)))errors[field.key]=field.label+'最多保留'+field.precision+'位小数';
      else values[field.key]=number;
    }
    if(field.type==='select'&&!field.options?.includes(String(value)))errors[field.key]='请选择有效的'+field.label;
    if(field.pattern&&!new RegExp(field.pattern).test(String(value)))errors[field.key]=field.label+'格式不正确，请核对后重试';
  }
  for(const field of schema.fields.filter(item=>item.compute)){
    const keys=field.compute!.fields;const valid=keys.every(key=>!errors[key]&&String(values[key]??'').trim()!==''&&Number.isFinite(Number(values[key])));
    values[field.key]=valid?Math.round(keys.reduce((total,key)=>total*Number(values[key]),1)*100)/100:'';
  }
  return {values,errors};
}
export function interactionValues(record:RecordModel):Record<string,Scalar>{
  const schema=schemaFor(record);let saved:Record<string,Scalar>={};try{saved=JSON.parse(String(record.fields.values??'{}'));}catch{/* Keep schema defaults for an unreadable local draft. */}
  return validateInteraction(schema,{...Object.fromEntries(schema.fields.filter(field=>field.value!==undefined).map(field=>[field.key,field.value!])),...saved}).values;
}
async function checkedInteraction(record:RecordModel,service:PlatformService,actorId:string){
  await actorFor(service,actorId);const current=await service.get('interactions',record.id);
  if(current.fields.actor!==actorId)throw new DataError('permission','当前主体没有修改该申请的权限');
  if(current.status!=='待确认'||current.revision!==record.revision)throw new DataError('conflict','该确认已处理或修订已变化，请勿重复提交');
  return current;
}
export async function saveInteractionDraft(record:RecordModel,values:Record<string,Scalar>,service:PlatformService=platform,actorId='u1'){
  const current=await checkedInteraction(record,service,actorId);const checked=validateInteraction(schemaFor(current),values);
  if(Object.keys(checked.errors).length)throw new DataError('validation',Object.values(checked.errors).join('；'));
  return service.save({...current,fields:{...current.fields,values:JSON.stringify(checked.values)}});
}
export async function sendUserMessage(agentId:string,text:string,attachment:string,service:PlatformService=platform,actorId='u1',conversationId?:string){
  const agent=await service.get('agents',agentId);const capability=agent.fields.preview_default_capability?await service.get('capabilities',String(agent.fields.preview_default_capability)):undefined;
  let intents:string[]=[];try{intents=JSON.parse(String(capability?.fields.preview_intents??'[]'));}catch{/* No action unless the synthetic adapter has an explicit route. */}
  const scenario=intents.some(intent=>text.includes(intent))?'action':'normal';return sendConversation(agentId,text,scenario,attachment,service,actorId,conversationId);
}
export async function sendConversation(agentId:string,text:string,scenario:ConversationScenario,attachment:string,service:PlatformService=platform,actorId='u1',conversationId?:string){
  if(!text.trim())throw new DataError('validation','请输入消息');const actor=await actorFor(service,actorId);const agent=await service.get('agents',agentId);
  if(conversationId!==undefined){const history=(await service.list('messages')).filter(row=>row.fields.conversation===conversationId);if(!conversationId||!history.length||history.some(row=>row.fields.actor!==actorId||row.fields.agent!==agentId))throw new DataError('permission','没有继续该会话的权限');}
  const conversation=conversationId??crypto.randomUUID();
  if(agent.status!=='Published')throw new DataError('conflict','Agent 尚未发布');
  await requirePreviewModelAdmission(agent,service);
  if(scenario==='action'&&!agent.fields.preview_default_capability)throw new DataError('unsupported','当前预览 Agent 未配置可执行动作映射，请先确认已发布能力');
  const capability=scenario==='action'?await service.get('capabilities',String(agent.fields.preview_default_capability)):undefined;
  if(capability&&(!agent.links.includes(capability.id)||capability.status!=='Published'||capability.fields.scope!=='business'))throw new DataError('permission','当前 Agent 没有该已发布业务能力');
  await service.create('messages',{name:actor.name,description:text,status:'complete',fields:{agent:agentId,actor:actorId,conversation,role:'user',attachment},links:[agentId]});
  const description=scenario==='normal'?'已收到你的问题。可以描述要办理的事项，或在我的工作中查询已提交申请的进度。':scenario==='action'?'已整理申请信息，请核对下方摘要。需要调整时先修改申请信息，只有明确确认后才会提交。':scenario==='approval'?'请在我的待办核对当前任务与办理权限后操作。':'执行遇到异常，你的输入已保留，可以重试。';
  const response=await service.create('messages',{name:agent.name,description,status:scenario==='error'?'failed':'streaming',fields:{agent:agentId,actor:actorId,conversation,role:'assistant',scenario,tool:scenario==='normal'?'Knowledge Retrieval':'Capability Router',tool_status:scenario==='error'?'failed':'success'},links:[agentId]});
  if(capability){
    const schema=capability.fields.interaction_schema?JSON.parse(String(capability.fields.interaction_schema)) as InteractionSchema:previewInteraction;
    await service.create('interactions',{name:schema.title,description:'业务 Action 提交前确认',status:'待确认',fields:{agent:agentId,actor:actorId,conversation,capability:capability.id,business:capability.fields.business,agent_version:agent.fields.version,business_version:capability.fields.business_version,message:response.id,schema:JSON.stringify(schema),attachments:'[]'},links:[agentId,response.id,capability.id]});
  }
  return response;
}
async function checkedMessage(message:RecordModel,service:PlatformService,actorId:string){
  await actorFor(service,actorId);const current=await service.get('messages',message.id);
  if(current.fields.actor!==actorId||current.fields.role!=='assistant'||current.fields.agent!==message.fields.agent||current.fields.conversation!==message.fields.conversation)throw new DataError('permission','当前主体没有更新该会话消息的权限');
  const agent=await service.get('agents',String(current.fields.agent));if(agent.status!=='Published')throw new DataError('permission','Agent 已不可用，没有继续会话的权限');
  if(current.revision!==message.revision)throw new DataError('conflict','消息修订已变化，请重新加载');return current;
}
export async function completeMessage(message:RecordModel,service:PlatformService=platform,actorId='u1'){const current=await checkedMessage(message,service,actorId);if(current.status!=='streaming')throw new DataError('conflict','只有生成中的消息可完成');return service.save({...current,status:'complete'});}
export async function retryMessage(message:RecordModel,service:PlatformService=platform,actorId='u1'){const current=await checkedMessage(message,service,actorId);if(current.status!=='failed')throw new DataError('conflict','只有失败消息可重试');return service.save({...current,status:'streaming',description:'重试已完成，可以继续补充业务信息。',fields:{...current.fields,tool_status:'success',scenario:'normal'}});}
export interface InteractionAttachment{id:string;name:string;size:number;type:string;purpose:string;status:'failed'|'attached';access:'申请人与有权审批人'}
export function interactionAttachments(record:RecordModel):InteractionAttachment[]{try{return JSON.parse(String(record.fields.attachments??'[]')) as InteractionAttachment[];}catch{return [];}}
export async function saveInteractionAttachment(record:RecordModel,input:{name:string;size:number;type:string;purpose:string},service:PlatformService=platform,actorId='u1',fail=false){
  const current=await checkedInteraction(record,service,actorId);
  if(!/\.(pdf|png|jpe?g|docx|xlsx)$/i.test(input.name)||input.size<=0||input.size>5*1024*1024||!input.purpose.trim())throw new DataError('validation','请使用不超过 5 MB 的 PDF、图片或 Office 文档，并填写用途');
  const attachment:InteractionAttachment={...input,id:crypto.randomUUID(),status:fail?'failed':'attached',access:'申请人与有权审批人'};
  return service.save({...current,fields:{...current.fields,attachments:JSON.stringify([...interactionAttachments(current),attachment])}});
}
export async function retryInteractionAttachment(record:RecordModel,id:string,service:PlatformService=platform,actorId='u1'){
  const current=await checkedInteraction(record,service,actorId);const attachments=interactionAttachments(current);const attachment=attachments.find(row=>row.id===id);
  if(!attachment||attachment.status!=='failed')throw new DataError('conflict','仅失败附件可重试');attachment.status='attached';return service.save({...current,fields:{...current.fields,attachments:JSON.stringify(attachments)}});
}
export async function submitInteraction(record:RecordModel,values:Record<string,Scalar>,service:PlatformService=platform,actorId='u1'){
  const current=await checkedInteraction(record,service,actorId);const checked=validateInteraction(schemaFor(current),values);
  if(Object.keys(checked.errors).length)throw new DataError('validation',Object.values(checked.errors).join('；'));
  if(interactionAttachments(current).some(row=>row.status!=='attached'))throw new DataError('conflict','请先处理失败附件');
  const cap=await service.get('capabilities',String(current.fields.capability));const business=await service.get('businesses',String(current.fields.business));const agent=await service.get('agents',String(current.fields.agent));
  if(business.status!=='Published'||cap.status!=='Published'||cap.fields.scope!=='business'||cap.fields.source_revision!==business.revision||cap.fields.business_version!==business.fields.version||agent.status!=='Published'||!agent.links.includes(cap.id)||agent.fields.version!==current.fields.agent_version)throw new DataError('conflict','固定业务或 Agent 版本已不可执行，请重新确认');
  const assignee=await service.get('users',String(cap.fields.approval_assignee));const role=await service.get('business-roles',String(cap.fields.approval_role));
  if(assignee.status!=='enabled'||role.status!=='enabled')throw new DataError('conflict','后续办理依赖尚未确认');
  const instanceId=crypto.randomUUID();const taskId=crypto.randomUUID();const reference='DEMO-'+instanceId.slice(0,8);const fields={...checked.values,applicant:actorId,applicant_name:(await service.get('users',actorId)).name,agent:agent.id,agent_version:agent.fields.version,business:business.id,version:business.fields.version,reference,request_id:current.id,workflow_state:'WAITING_HUMAN',integration_status:'NOT_STARTED',callback_source:String(cap.fields.provider??''),external_request_id:'DEMO-EXT-'+current.id,external_sequence:0,attachments:String(current.fields.attachments??'[]')};
  const previousSteps=frozenRuntimeSteps(business);const workflow=previousSteps.length?previousSteps:[{id:'submitted',name:'申请已提交',state:'completed'},{id:'approval',name:'等待办理',state:'active'},{id:'execution',name:'企业能力执行',state:'pending'},{id:'complete',name:'完成通知',state:'pending'}];
  const result=await service.mock.commit({updates:[{...current,status:'已提交',fields:{...current.fields,values:JSON.stringify(checked.values),instance:instanceId,request_id:current.id}}],creates:[{module:'instances',id:instanceId,input:{name:String(checked.values.subject??current.name),description:'通过结构化确认创建的本地预览业务事实',status:'等待审批',fields:{...fields,workflow_snapshot:JSON.stringify(workflow)},links:[current.id,business.id]}},{module:'work',id:taskId,input:{name:'审批 '+String(checked.values.subject??current.name),description:'请核对申请信息与业务前置条件',status:'待处理',fields:{agent:agent.id,instance:instanceId,assignee:assignee.id,role_ref:role.id,action_scope:business.id,task_version:business.fields.version,task_type:'approval',due:String(checked.values.date??'')},links:[instanceId]}}]});
  return result.updated[0];
}
