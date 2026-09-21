import { DataError, type ConversationScenario, type InteractionSchema, type RecordModel, type Scalar } from './contracts';
import { platform, type PlatformService } from './service';
export const previewInteraction: InteractionSchema = {
  title:'业务申请确认',
  fields:[
    {key:'applicant',label:'申请人',type:'text',readonly:true,value:'当前预览用户'},
    {key:'subject',label:'申请事项',type:'text',required:true},
    {key:'quantity',label:'数量',type:'number',required:true,value:1},
    {key:'category',label:'类别',type:'select',required:true,options:['业务办理','信息查询','协作请求']},
    {key:'date',label:'期望日期',type:'date',required:true},
    {key:'attachment',label:'附件',type:'file'},
  ],columns:['校验项','状态'],rows:[['字段完整性','提交前检查'],['业务执行','等待明确确认']],actionLabel:'确认提交申请',
};
export async function sendConversation(agentId:string,text:string,scenario:ConversationScenario,attachment:string,service:PlatformService=platform) {
  if(!text.trim()) throw new DataError('validation','请输入消息');
  const agent=await service.get('agents',agentId);
  if(agent.status!=='Published') throw new DataError('conflict','Agent 尚未发布');
  await service.create('messages',{name:'你',description:text,status:'complete',fields:{agent:agentId,role:'user',attachment},links:[agentId]});
  const description=scenario==='normal'?'已收到你的问题。你可以查询已装配业务的状态，或补充事项、数量与期望日期后发起办理。此回复来自本地预览适配器。':scenario==='action'?'已整理办理信息。请检查下方业务表单，只有明确确认后才会提交；会话本身不会自动执行业务 Action。':scenario==='approval'?'已找到待处理任务，请在审批卡片中核对申请信息，并填写处理意见。':'预览执行遇到异常。你的输入已保留，可以重试。';
  const response=await service.create('messages',{name:agent.name,description,status:scenario==='error'?'failed':'streaming',fields:{agent:agentId,role:'assistant',scenario,tool:scenario==='normal'?'Knowledge Retrieval':'Capability Router',tool_status:scenario==='error'?'failed':'success'},links:[agentId]});
  if(scenario==='action')await service.create('interactions',{name:previewInteraction.title,description:'业务 Action 提交前确认',status:'待确认',fields:{agent:agentId,message:response.id,schema:JSON.stringify(previewInteraction)},links:[agentId,response.id]});
  return response;
}
export async function completeMessage(message:RecordModel,service:PlatformService=platform){return service.save({...message,status:'complete'});}
export async function retryMessage(message:RecordModel,service:PlatformService=platform){
  if(message.status!=='failed')throw new DataError('conflict','只有失败消息可重试');
  return service.save({...message,status:'streaming',description:'重试已完成。预览适配器已恢复，可以继续补充业务信息。',fields:{...message.fields,tool_status:'success',scenario:'normal'}});
}
export async function submitInteraction(record:RecordModel,values:Record<string,Scalar>,service:PlatformService=platform){
  const current=await service.get('interactions',record.id);
  if(current.status!=='待确认'||current.revision!==record.revision)throw new DataError('conflict','该确认已处理，请勿重复提交');
  const schema:InteractionSchema=JSON.parse(String(current.fields.schema));
  for(const field of schema.fields){
    const value=field.readonly?field.value:values[field.key];
    if(field.required&&(value===undefined||String(value).trim()===''))throw new DataError('validation','请填写'+field.label);
    if(field.type==='number'&&(!Number.isFinite(Number(value))||Number(value)<=0))throw new DataError('validation','数量必须大于零');
    if(field.type==='select'&&!field.options?.includes(String(value)))throw new DataError('validation','请选择有效选项');
    if(field.readonly)values={...values,[field.key]:field.value??''};
  }
  // Reserve the confirmation using optimistic revision before creating preview effects.
  const reserved=await service.save({...current,status:'已提交',fields:{...current.fields,values:JSON.stringify(values)}});
  const instance=await service.create('instances',{name:String(values.subject),description:'通过动态交互确认创建的预览业务事实',status:'等待审批',fields:{agent:record.fields.agent,version:'preview',reference:'PREVIEW-'+record.id.slice(0,8),...values},links:[record.id]});
  await service.create('work',{name:'审批 '+String(values.subject),description:'请核对业务申请',status:'待处理',fields:{agent:record.fields.agent,instance:instance.id,assignee:'preview',task_type:'approval',due:String(values.date)},links:[instance.id]});
  return service.save({...reserved,fields:{...reserved.fields,instance:instance.id}});
}
