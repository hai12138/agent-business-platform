import type { RecordModel } from './contracts';
import { DataError } from './contracts';
import { platform } from './service';
import type {Blueprint,BlueprintGraph} from './business-workspace';
import {withBpmnDiagram} from './bpmn-layout';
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
  return saveBusiness({...record,fields:{...record.fields,role_ref:roleId,role_state:'Confirmed',capability_state:'Confirmed',knowledge_state:knowledgeId?'Needs Confirmation':'Not Applicable',readiness:'Needs Confirmation',tests_passed:false,production_approved:false},links:[capId,...(knowledgeId?[knowledgeId]:[])]},'人工确认资源引用；知识覆盖、验证与发布审核仍须独立确认');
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
export function workflowXml(steps:string[],taskIds?:string[]) {
  const tasks=steps.filter(Boolean);const ids=['start',...tasks.map((_,i)=>taskIds?.[i]??'task'+i),'end'];
  const nodes='<bpmn:startEvent id="start" name="开始"/>'+tasks.map((name,i)=>'<bpmn:userTask id="'+escapeXml(ids[i+1])+'" name="'+escapeXml(name)+'"/>').join('')+'<bpmn:endEvent id="end" name="完成"/>';
  const flows=ids.slice(1).map((id,i)=>'<bpmn:sequenceFlow id="flow'+i+'" sourceRef="'+ids[i]+'" targetRef="'+id+'"/>').join('');
  // Explicit event-label geometry keeps text beside the event, away from its connector.
  const shapes=ids.map((id,i)=>'<bpmndi:BPMNShape id="shape'+i+'" bpmnElement="'+id+'"><dc:Bounds x="'+((i>0&&i<ids.length-1)?180:232)+'" y="'+(30+i*100)+'" width="'+((i>0&&i<ids.length-1)?140:36)+'" height="'+((i>0&&i<ids.length-1)?60:36)+'"/>'+((i>0&&i<ids.length-1)?'':'<bpmndi:BPMNLabel><dc:Bounds x="282" y="'+(38+i*100)+'" width="80" height="24"/></bpmndi:BPMNLabel>')+'</bpmndi:BPMNShape>').join('');
  const edges=ids.slice(1).map((_,i)=>'<bpmndi:BPMNEdge id="edge'+i+'" bpmnElement="flow'+i+'"><di:waypoint x="250" y="'+(30+i*100+((i>0&&i<ids.length-1)?60:36))+'"/><di:waypoint x="250" y="'+(30+(i+1)*100)+'"/></bpmndi:BPMNEdge>').join('');
  return '<?xml version="1.0" encoding="UTF-8"?><bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" xmlns:di="http://www.omg.org/spec/DD/20100524/DI" id="definitions" targetNamespace="https://example.test/platform"><bpmn:process id="process" isExecutable="false">'+nodes+flows+'</bpmn:process><bpmndi:BPMNDiagram id="diagram"><bpmndi:BPMNPlane id="plane" bpmnElement="process">'+shapes+edges+'</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>';
}

/** Non-interrupting reminder in the same saved graph; existing branches are retained verbatim. */
export function appendReminderXml(source:string,nodeId:string,id:string,name:string,hours:number){
  const xml=withBpmnDiagram(source);
  if(!xml.includes('</bpmn:process>')||!xml.includes('</bpmndi:BPMNPlane>'))throw new DataError('validation','当前 BPMN 图格式无法安全追加提醒，请在流程编辑器确认');
  const shape=[...xml.matchAll(/<bpmndi:BPMNShape\b[^>]*>[\s\S]*?<\/bpmndi:BPMNShape>/g)].find(match=>match[0].includes('bpmnElement="'+escapeXml(nodeId)+'"'))?.[0]??'';
  const bound=shape.match(/<dc:Bounds\b[^>]*>/)?.[0]??'',number=(key:string,fallback:number)=>Number(bound.match(new RegExp(key+'="([0-9.]+)"'))?.[1]??fallback);
  const x=number('x',180)+number('width',140)+50,y=number('y',100)-24,boundary=id+'-timer',flow=id+'-flow';
  const nodes='<bpmn:boundaryEvent id="'+boundary+'" attachedToRef="'+escapeXml(nodeId)+'" cancelActivity="false"><bpmn:timerEventDefinition><bpmn:timeDuration>PT'+hours+'H</bpmn:timeDuration></bpmn:timerEventDefinition></bpmn:boundaryEvent><bpmn:serviceTask id="'+id+'" name="'+escapeXml(name)+'"/><bpmn:sequenceFlow id="'+flow+'" sourceRef="'+boundary+'" targetRef="'+id+'"/>';
  const diagram='<bpmndi:BPMNShape id="shape-'+boundary+'" bpmnElement="'+boundary+'"><dc:Bounds x="'+(x-60)+'" y="'+(y+32)+'" width="24" height="24"/></bpmndi:BPMNShape><bpmndi:BPMNShape id="shape-'+id+'" bpmnElement="'+id+'"><dc:Bounds x="'+x+'" y="'+y+'" width="180" height="50"/></bpmndi:BPMNShape><bpmndi:BPMNEdge id="edge-'+flow+'" bpmnElement="'+flow+'"><di:waypoint x="'+(x-36)+'" y="'+(y+44)+'"/><di:waypoint x="'+x+'" y="'+(y+25)+'"/></bpmndi:BPMNEdge>';
  return xml.replace('</bpmn:process>',nodes+'</bpmn:process>').replace('</bpmndi:BPMNPlane>',diagram+'</bpmndi:BPMNPlane>');
}

/** Read the saved diagram geometry and sequence-flow edges, never infer Business conditions. */
export function projectBpmnXml(source:string,blueprint:Blueprint):BlueprintGraph{
  const xml=withBpmnDiagram(source);
  const decode=(value:string)=>value.replaceAll('&quot;','"').replaceAll('&lt;','<').replaceAll('&gt;','>').replaceAll('&amp;','&');
  const attributes=(value:string)=>Object.fromEntries([...value.matchAll(/([\w:.-]+)\s*=\s*(["'])(.*?)\2/g)].map(match=>[match[1],decode(match[3])]));
  const elements=new Map<string,Record<string,string>>([...xml.matchAll(/<(?:[\w.-]+:)?(startEvent|endEvent|boundaryEvent|exclusiveGateway|parallelGateway|userTask|serviceTask|task|sendTask|receiveTask|manualTask|businessRuleTask|scriptTask)\b([^>]*)>/g)].map(match=>{const attrs=attributes(match[2]);return [attrs.id,{...attrs,element:match[1]}];}));
  const shapes=[...xml.matchAll(/<(?:[\w.-]+:)?BPMNShape\b([^>]*)>([\s\S]*?)<\/(?:[\w.-]+:)?BPMNShape>/g)].map(match=>{const attrs=attributes(match[1]),bounds=attributes(match[2].match(/<(?:[\w.-]+:)?Bounds\b([^>]*)>/)?.[1]??'');return {id:attrs.bpmnElement,x:Number(bounds.x),y:Number(bounds.y),w:Number(bounds.width),h:Number(bounds.height)};}).filter(shape=>elements.has(shape.id)&&[shape.x,shape.y,shape.w,shape.h].every(Number.isFinite));
  const minX=Math.min(0,...shapes.map(shape=>shape.x))-20,minY=Math.min(0,...shapes.map(shape=>shape.y))-20,width=Math.max(600,...shapes.map(shape=>shape.x+shape.w+20))-minX,height=Math.max(600,...shapes.map(shape=>shape.y+shape.h+20))-minY;
  const point=(x:number,y:number):[number,number]=>[(x-minX)/width*100,(y-minY)/height*100];
  const nodes:BlueprintGraph['nodes']=shapes.map(shape=>{const item=elements.get(shape.id)!,task=blueprint.nodes.find(node=>node.id===shape.id),terminal=item.element.endsWith('Event'),condition=item.element.endsWith('Gateway'),[x,y]=point(shape.x,shape.y);return {id:shape.id,nodeId:task?.id,label:item.name??(condition?'条件判断':item.element==='startEvent'?'开始':item.element==='endEvent'?'完成':'定时器'),kind:terminal?'terminal':condition?'condition':'task',tone:condition?'amber':terminal?'green':task?.kind==='reminder'?'amber':'blue',x,y,w:shape.w/width*100,h:shape.h/height*100};});
  const flows=new Map([...xml.matchAll(/<(?:[\w.-]+:)?sequenceFlow\b([^>]*)>/g)].map(match=>{const attrs=attributes(match[1]);return [attrs.id,attrs];}));
  const edges:BlueprintGraph['edges']=[...xml.matchAll(/<(?:[\w.-]+:)?BPMNEdge\b([^>]*)>([\s\S]*?)<\/(?:[\w.-]+:)?BPMNEdge>/g)].map(match=>{const attrs=attributes(match[1]),flow=flows.get(attrs.bpmnElement),points=[...match[2].matchAll(/<(?:[\w.-]+:)?waypoint\b([^>]*)>/g)].map(item=>{const value=attributes(item[1]);return point(Number(value.x),Number(value.y));});return {id:attrs.bpmnElement,points,label:flow?.name,labelAt:flow?.name?points[Math.floor(points.length/2)]:undefined};}).filter(edge=>flows.has(edge.id)&&edge.points.length>1);
  return {nodes,edges};
}
