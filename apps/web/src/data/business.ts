import type { RecordModel } from './contracts';
import { DataError } from './contracts';
import { platform } from './service';
export const readinessStates=['Confirmed','Needs Confirmation','Missing Dependency','Conflict','Not Applicable','Ready'] as const;
export async function interviewDraft(name:string,description:string) {
  if(!name.trim()||!description.trim())throw new DataError('validation','请填写业务名称和业务描述');
  return platform.create('businesses',{name,description,status:'Draft',fields:{version:'0.1.0',owner:'当前预览用户',readiness:'Needs Confirmation',workflow:'',role_state:'Needs Confirmation',capability_state:'Missing Dependency',knowledge_state:'Needs Confirmation',interview:description},links:[]});
}
export async function saveBusiness(record:RecordModel,changes:string) {
  const saved=await platform.save(record);
  await platform.create('revisions',{name:'Revision '+saved.revision,description:changes,status:'Confirmed',fields:{target:record.id,revision:saved.revision,version:String(record.fields.version??''),snapshot:JSON.stringify(saved)},links:[]});
  return saved;
}
export async function confirmDependencies(record:RecordModel,roleId:string,capId:string,knowledgeId:string) {
  const roles=await platform.list('business-roles');const caps=await platform.list('capabilities');const knowledge=await platform.list('knowledge');
  if(!roles.some(row=>row.id===roleId&&row.status==='enabled'))throw new DataError('validation','请选择启用的 Business Role');
  if(!caps.some(row=>row.id===capId&&row.status==='Published'&&row.fields.scope==='enterprise'))throw new DataError('validation','请选择已发布 Enterprise Capability');
  if(!String(record.fields.workflow??'').trim())throw new DataError('validation','请先定义业务流程');
  if(knowledgeId&&!knowledge.some(row=>row.id===knowledgeId&&row.status==='Published'))throw new DataError('validation','知识依赖必须绑定已发布版本');
  return saveBusiness({...record,fields:{...record.fields,role_ref:roleId,role_state:'Confirmed',capability_state:'Confirmed',knowledge_state:knowledgeId?'Confirmed':'Not Applicable',readiness:'Ready'},links:[capId,...(knowledgeId?[knowledgeId]:[])]},'人工确认角色、能力与知识依赖');
}
export async function proposeChange(record:RecordModel,description:string) {
  if(!description.trim())throw new DataError('validation','请填写变更说明');
  return platform.create('proposals',{name:'Change Proposal',description,status:'Needs Confirmation',fields:{target:record.id,base_revision:record.revision},links:[]});
}
export async function acceptProposal(record:RecordModel,proposal:RecordModel) {
  if(proposal.fields.base_revision!==record.revision)throw new DataError('conflict','提案基础修订已变化，请重新生成并确认');
  if(record.status==='Published')throw new DataError('conflict','请先创建修订草稿');
  const saved=await saveBusiness({...record,description:record.description+'\n'+proposal.description},proposal.description);
  await platform.save({...proposal,status:'Confirmed'});return saved;
}
const escapeXml=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
/** Diagram projection from draft steps, independent of any fixed business template. */
export function workflowXml(steps:string[]) {
  const tasks=steps.filter(Boolean);const ids=['start',...tasks.map((_,i)=>'task'+i),'end'];
  const nodes='<bpmn:startEvent id="start" name="开始"/>'+tasks.map((name,i)=>'<bpmn:userTask id="task'+i+'" name="'+escapeXml(name)+'"/>').join('')+'<bpmn:endEvent id="end" name="完成"/>';
  const flows=ids.slice(1).map((id,i)=>'<bpmn:sequenceFlow id="flow'+i+'" sourceRef="'+ids[i]+'" targetRef="'+id+'"/>').join('');
  // Explicit event-label geometry keeps text beside the event, away from its connector.
  const shapes=ids.map((id,i)=>'<bpmndi:BPMNShape id="shape'+i+'" bpmnElement="'+id+'"><dc:Bounds x="'+(id.startsWith('task')?180:232)+'" y="'+(30+i*100)+'" width="'+(id.startsWith('task')?140:36)+'" height="'+(id.startsWith('task')?60:36)+'"/>'+(id.startsWith('task')?'':'<bpmndi:BPMNLabel><dc:Bounds x="282" y="'+(38+i*100)+'" width="80" height="24"/></bpmndi:BPMNLabel>')+'</bpmndi:BPMNShape>').join('');
  const edges=ids.slice(1).map((_,i)=>'<bpmndi:BPMNEdge id="edge'+i+'" bpmnElement="flow'+i+'"><di:waypoint x="250" y="'+(30+i*100+(ids[i].startsWith('task')?60:36))+'"/><di:waypoint x="250" y="'+(30+(i+1)*100)+'"/></bpmndi:BPMNEdge>').join('');
  return '<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI" id="definitions" targetNamespace="https://example.test/platform"><bpmn:process id="process" isExecutable="false">'+nodes+flows+'</bpmn:process><bpmndi:BPMNDiagram id="diagram"><bpmndi:BPMNPlane id="plane" bpmnElement="process">'+shapes+edges+'</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>';
}
