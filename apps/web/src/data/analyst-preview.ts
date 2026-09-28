import { workflowXml } from './business';
import type { DataField,WorkflowNode } from './business-modeling-contract';
import type { AnalystPreviewGenerator } from './analyst-mock';

/** Deterministic synthetic preview, not natural-language understanding or runtime evidence. */
export const analystPreviewGenerator:AnalystPreviewGenerator={generate:async job=>{
 const context=job.context,steps=context.message.text.split(/→|；|;|\n/).map(step=>step.trim()).filter(Boolean).slice(0,20);
 if(steps.length<2&&context.conversation_history.filter(message=>message.role==='user').length<2)return {kind:'questions',questions:['请补充流程中的参与者、主要步骤与最终结果。']};
 const previous=context.authoritative_draft.workflow,names=steps.map(step=>step.slice(0,160));
 const nodes:WorkflowNode[]=names.map(name=>{
  const matches=previous?.nodes.filter(node=>node.kind==='human_task'&&node.name===name)??[];
  if(matches.length===1&&names.filter(candidate=>candidate===name).length===1)return {...matches[0]};
  return {id:crypto.randomUUID(),name,kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:name+' · 待确认业务角色',capability_need:null};
 });
 const ids=nodes.map(node=>node.id);
 nodes.unshift({id:'start',name:'开始',kind:'start',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:null});
 nodes.push({id:'end',name:'完成',kind:'end',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:null});
 if(context.authoritative_draft.ui_fields.some(field=>(field.node_ids??[]).some(id=>!nodes.some(node=>node.id===id))))return {kind:'questions',questions:['流程调整会移除已被字段界面引用的节点。请先在字段配置中明确保留节点的关联，再重新提出流程调整。']};
 const field:DataField={id:crypto.randomUUID(),name:'业务说明',code:'description',field_type:'text',required:true,validation:{minimum:null,maximum:null,min_length:1,max_length:4000,choices:[]},classification:'Internal',source:{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null},egress_policy:null};
 return {kind:'proposal',interview:{statement:'已根据输入整理流程候选；附带的业务说明字段与待处理/已完成状态是透明的合成候选，请逐项核实后确认写入草稿。角色与资源仍需独立确认。',operations:[
  {kind:'set_workflow',value:{id:previous?.id??crypto.randomUUID(),revision:(previous?.revision??0)+1,bpmn_xml:workflowXml(names,ids),nodes}},
  {kind:'set_data_schema',fields:context.authoritative_draft.fields.length?context.authoritative_draft.fields:[field],ui_fields:context.authoritative_draft.fields.length?context.authoritative_draft.ui_fields:[{field_id:field.id,label:'业务说明',section:'基本信息',order:0,visible:true,editable:true,node_ids:ids}]},
  {kind:'set_status_model',statuses:context.authoritative_draft.statuses.length?context.authoritative_draft.statuses:[{id:crypto.randomUUID(),code:'pending',label:'待处理',initial:true,terminal:false,display_tone:'neutral'},{id:crypto.randomUUID(),code:'completed',label:'已完成',initial:false,terminal:true,display_tone:'success'}],transitions:context.authoritative_draft.transitions},
 ]}};
}};
