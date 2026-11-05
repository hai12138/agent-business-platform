import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {readBpmnProcess} from './bpmn-layout';
import {realBlueprint,proposalDefinition} from './business-api';
import type {BusinessBlueprint,Interview,Proposal,Requirement} from './business-modeling-contract';
import {capabilityNodeInterview,capabilityNodeProposal,insertCapabilityXml,nodeMapping,nodeCapabilityMatches} from './capability-node-authoring';
import type {RecordModel} from './contracts';
import {NotificationAuthoring} from './notification-authoring';
import {fixture,id} from './runtime-role-authoring.fixture';

const xml='<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"><bpmn:process id="process"><bpmn:startEvent id="start"/><bpmn:userTask id="handle"/><bpmn:endEvent id="end"/><bpmn:sequenceFlow id="entry" sourceRef="start" targetRef="handle"/><bpmn:sequenceFlow id="exit" sourceRef="handle" targetRef="end"/></bpmn:process></bpmn:definitions>';
const node='cap_'+'a'.repeat(32);
function setup(){
 const f=fixture();f.blueprint.workflow!.bpmn_xml=xml;
 const record=f.business(f.blueprint,f.record.revision),history=f.history.map(r=>r.revision===record.revision?f.revision(record):r);
 const contract={schema_version:'1',kind:'Query',semantics:'lookup',environment:'TEST',provider:{source_id:id(41),binding_id:id(42),revision:1},classification:'Public'};
 const cap:RecordModel={...record,id:id(40)+'@1',module:'capabilities',status:'Published',name:'lookup',fields:{capability_id:id(40),version:1,contract:JSON.stringify(contract)}};
 const input={flowId:'exit',name:'Read status',serviceId:id(43),input:null,result:null};
 function proposal(interview:Interview):RecordModel{
  const [w,r]=interview.operations;if(w.kind!=='set_workflow'||r.kind!=='set_runtime_definition')throw Error();
  const added=w.value.nodes.at(-1)!,need:Requirement={id:added.capability_requirement_id!,kind:'enterprise_capability',description:added.capability_need!,source_node_id:added.id,origin:'blueprint_analysis',mandatory:true,confirmed:false};
  const proposed={...f.blueprint,workflow:w.value,runtime_definition:r.value,requirements:[...f.blueprint.requirements,need]} as BusinessBlueprint;
  const d:Proposal={id:id(44),business_id:record.id,base_revision:record.revision,actor_id:id(3),created_at:'2026-11-05T00:00:00Z',trace_id:id(45),status:'pending',provider:'deterministic',interview,proposed,diff:['workflow','runtime_definition','requirements'].map(section=>({section,before:JSON.stringify(Reflect.get(f.blueprint,section)),after:JSON.stringify(Reflect.get(proposed,section))}))};
  return {...record,id:d.id,module:'proposals',status:'Needs Confirmation',fields:{target:record.id,s2_proposal:JSON.stringify(d)}};
 }
 return {...f,record,history,cap,input,proposal};
}
it('splits only the selected edge and regenerates presentation geometry',()=>{
 const changed=insertCapabilityXml(xml,'exit',node,'Read & verify'),graph=readBpmnProcess(changed)!;
 expect(graph.flows).toEqual([{id:'entry',source:'start',target:'handle'},{id:'exit',source:'handle',target:node},{id:node+'_next',source:node,target:'end'}]);
 expect(graph.nodes.find(n=>n.id===node)?.name).toBe('Read & verify');expect(changed).toContain('BPMNShape');
 expect(()=>insertCapabilityXml(xml,'missing',node,'Read')).toThrow();
 expect(()=>insertCapabilityXml(changed,'entry',node,'Read')).toThrow();
});
it('binds only the current usable authoritative catalog version matching the declaration, without fixture provider fields',async()=>{
 const f=setup(),i=await capabilityNodeInterview(f.record,f.input,f.cap,f.history),p=capabilityNodeProposal(f.record,i,f.proposal(i),id(3)),current=f.business(p,f.record.revision+1),nodeId=p.workflow!.nodes.at(-1)!.id;
 const resource={...f.cap,id:id(40),fields:{version:'1',usable:true,evidence_origin:'authoritative'}};
 expect(nodeCapabilityMatches(current,nodeId,resource)).toBe(true);
 for(const fields of [{version:'2'},{usable:false},{evidence_origin:'fixture'}])expect(nodeCapabilityMatches(current,nodeId,{...resource,fields:{...resource.fields,...fields}})).toBe(false);
 expect(nodeCapabilityMatches(current,'handle',resource)).toBe(false);
 expect(nodeCapabilityMatches(current,nodeId,{...resource,status:'disabled'})).toBe(false);
});
it('pins the published contract, a machine identity and a new artifact revision while retaining old definitions',async()=>{
 const random=vi.spyOn(crypto,'randomUUID').mockReturnValue(id(46) as ReturnType<typeof crypto.randomUUID>);
 const f=setup(),interview=await capabilityNodeInterview(f.record,f.input,f.cap,f.history);random.mockRestore();const p=f.proposal(interview),proposed=capabilityNodeProposal(f.record,interview,p,id(3));
 expect(proposed.runtime_definition!.human_tasks).toEqual(f.blueprint.runtime_definition!.human_tasks);
 expect(proposed.workflow!.revision).toBe(11);expect(proposed.bindings).toEqual(f.blueprint.bindings);
 const added=proposed.workflow!.nodes.at(-1)!;
 expect(added.capability_requirement_id).toBe('07d75597-a20c-5acd-917d-49798b66de58');
 expect(proposed.runtime_definition!.capability_nodes!.at(-1)).toMatchObject({service_identity_id:id(43),capability:{capability_id:id(40),version:1},input_mapping:null,result_mapping:null});
});
it.each(['unpublished','history','service','mapping'])('rejects an incomplete %s before any command',async kind=>{
 const f=setup();if(kind==='unpublished')f.cap.status='Candidate';if(kind==='history')f.history.pop();if(kind==='service')f.input.serviceId='human-label';if(kind==='mapping')Object.assign(f.input,{input:{fields:[{source:['secret'],target:'x',transform:'identity',required:true}]}});
 await expect(capabilityNodeInterview(f.record,f.input,f.cap,f.history)).rejects.toThrow();
});
it('rejects unrelated data changes in a returned proposal',async()=>{const f=setup(),i=await capabilityNodeInterview(f.record,f.input,f.cap,f.history),p=f.proposal(i),d=proposalDefinition(p);d.proposed.metadata.purpose='unexpected';expect(()=>capabilityNodeProposal(f.record,i,{...p,fields:{...p.fields,s2_proposal:JSON.stringify(d)}},id(3))).toThrow();});
it('requires explicit existing business sources and platform-owned output targets',()=>{const f=setup(),b=f.blueprint,m={fields:[{source:['fields',b.fields[0].id],target:'title',transform:'identity',required:true}]};expect(nodeMapping(m,b,'input')).toEqual(m);expect(()=>nodeMapping(m,b,'result')).toThrow();expect(nodeMapping(null,b,'result')).toBeNull();});
it('recovers lost confirmation with the server-confirmed new requirement and never posts twice',async()=>{
 const f=setup(),i=await capabilityNodeInterview(f.record,f.input,f.cap,f.history),p=f.proposal(i),d=proposalDefinition(p),confirmed={...d.proposed,requirements:d.proposed.requirements.map(r=>({...r,confirmed:true}))},current=f.business(confirmed,f.record.revision+1);
 const values=new Map<string,string>(),store={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}};
 const model={get:vi.fn().mockResolvedValue(f.record),history:vi.fn().mockResolvedValue([...f.history,f.revision(current)]),resources:vi.fn(),proposals:vi.fn().mockResolvedValue([{...p,status:'Confirmed'}]),propose:vi.fn().mockResolvedValue(p),confirm:vi.fn().mockRejectedValue(Error('reply lost'))};
 const make=()=>new NotificationAuthoring(model,async()=>({subject_id:id(3),subject_type:'human'}),store,new MemoryAccessToken(),{key:'capability-node',validate:capabilityNodeProposal});
 const client=make();await client.propose(f.record,i);await expect(client.confirm(f.record,p)).rejects.toThrow('reply lost');
 model.get.mockResolvedValue(current);const reopened=make();expect((await reopened.recover(f.record.id))?.confirmed).toBe(true);expect(reopened.pending(f.record.id)).toBeNull();expect(model.confirm).toHaveBeenCalledTimes(1);
 expect(realBlueprint(current).requirements.at(-1)?.confirmed).toBe(true);
});
