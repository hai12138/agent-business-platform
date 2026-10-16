import { expect,it } from 'vitest';
import { AnalystMockRepository } from './analyst-mock';
import { analystPreviewGenerator } from './analyst-preview';
import { analystDraftDefinition,AnalystWorkspaceService } from './analyst-workspace';
import type { DataField } from './business-modeling-contract';
import { BusinessWorkspaceService } from './business-workspace';
import { HttpRepository } from './http';
import { MockRepository,type StoragePort } from './mock';
import { PlatformService } from './service';

const owner='a5100000-0000-4000-8000-000000000030';
const original:DataField={id:'a5200000-0000-4000-8000-000000000001',name:'External reference',code:'reference',field_type:'text',required:true,validation:{minimum:null,maximum:null,min_length:1,max_length:100,choices:[]},classification:'Restricted',source:{kind:'ExternalReference',source:{resource_id:'a5200000-0000-4000-8000-000000000002',version:'3'},external_key:'external.reference',sync_direction:null},egress_policy:{resource_id:'a5200000-0000-4000-8000-000000000003',version:'7'}};
const newField=()=>({id:crypto.randomUUID(),name:'Human field',code:'human_field',type:'string',required:false,sensitive:false,nodes:[],validation:''});
function storage():StoragePort{const values=new Map<string,string>();return {getItem:key=>values.get(key)??null,setItem:(key,value)=>{values.set(key,value);}};}
async function draftSetup(records:MockRepository){const platform=new PlatformService(records,new HttpRepository('/api'),'mock'),analyst=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),conversation=await analyst.start({name:'Field integrity',goal:'Retain one shared Draft',channel:'web',idempotency_key:'field-integrity'});return {platform,analyst,conversation,designer:new BusinessWorkspaceService(platform),draft:await records.get('businesses',conversation.business_id)};}
async function nodeSetup(records:MockRepository){const repository=new AnalystMockRepository(records,owner),analyst=new AnalystWorkspaceService(repository),designer=new BusinessWorkspaceService(new PlatformService(records,new HttpRepository('/api'),'mock')),conversation=await analyst.start({name:'Node integrity',goal:'Preserve exact modeled node facts',channel:'web',idempotency_key:'node-integrity'}),accepted=await analyst.send(conversation,1,'Receive → Review','node-initial'),completed=await repository.runPending(conversation,accepted.id),proposal=await analyst.proposal(conversation,completed);await analyst.confirm(conversation,completed,proposal,1,'node-confirm');const draft=await records.get('businesses',conversation.business_id);return {analyst,conversation,designer,draft,node:designer.blueprint(draft).nodes[0]};}

it('rejects changing an existing role reference through the bounded Designer node-edit command without changing any Draft fact',async()=>{
 const records=new MockRepository(undefined,[]),setup=await nodeSetup(records);
 await expect(setup.designer.saveNode(setup.draft,{...setup.node,roleRef:crypto.randomUUID()})).rejects.toMatchObject({code:'unsupported'});
 expect(await records.get('businesses',setup.draft.id)).toEqual(setup.draft);
});

it('rejects an unknown rule with localized guidance while retaining both structured Draft representations',async()=>{
 const records=new MockRepository(undefined,[]),setup=await nodeSetup(records),before=structuredClone(setup.draft);
 await expect(setup.designer.saveNode(setup.draft,{...setup.node,precondition:'missing-rule'})).rejects.toMatchObject({code:'validation',message:'前置条件必须引用当前业务蓝图中已定义的业务规则 ID'});
 expect(await records.get('businesses',setup.draft.id)).toEqual(before);
 expect(setup.draft).toEqual(before);
 expect(analystDraftDefinition(await records.get('businesses',setup.draft.id))).toEqual(analystDraftDefinition(before));
});

it('preserves an explicit Designer node edit, existing bindings and UI references through the next Analyst confirmation',async()=>{
 const records=new MockRepository(undefined,[]);await records.create('business-roles',{name:'Reviewer',description:'Synthetic role',status:'enabled',fields:{version:'1'}});
 const repository=new AnalystMockRepository(records,owner),analyst=new AnalystWorkspaceService(repository),designer=new BusinessWorkspaceService(new PlatformService(records,new HttpRepository('/api'),'mock'));
 const conversation=await analyst.start({name:'Node round-trip',goal:'Retain Human node edits',channel:'web',idempotency_key:'node-round-trip'}),first=await analyst.send(conversation,1,'Receive → Review','node-input'),generated=await repository.runPending(conversation,first.id),proposal=await analyst.proposal(conversation,generated);
 await analyst.confirm(conversation,generated,proposal,1,'node-initial-confirm');
 const resource=(await analyst.resources(conversation,'business_role')).candidates[0];let revision=2;
 for(const need of proposal.proposed.requirements)revision=(await analyst.bind(conversation,revision,need.id,resource)).revision;
 const before=await records.get('businesses',conversation.business_id),definition=analystDraftDefinition(before),node=designer.blueprint(before).nodes.find(item=>item.name==='Review');if(!node)throw new Error('The initial Review node must exist');
 const saved=await designer.saveNode(before,{...node,name:'Review & verify',mode:'external'}),edited=analystDraftDefinition(saved);
 expect(edited.workflow?.nodes.find(item=>item.id===node.id)).toMatchObject({name:'Review & verify',execution_mode:'external',precondition_rule_id:null});
 expect(edited.workflow).toMatchObject({id:definition.workflow?.id,revision:2});
 expect(edited.workflow?.bpmn_xml).toContain('name="Review &amp; verify"');
 expect(edited.bindings).toEqual(definition.bindings);expect(edited.requirements).toEqual(definition.requirements);expect(edited.ui_fields).toEqual(definition.ui_fields);
 expect(designer.blueprint(saved).nodes.find(item=>item.id===node.id)).toEqual({...node,name:'Review & verify',mode:'external'});
 const next=await analyst.send(conversation,saved.revision,'Receive → Review & verify → Notify','node-next'),completed=await repository.runPending(conversation,next.id),extended=await analyst.proposal(conversation,completed);
 expect(extended.proposed.workflow?.nodes.find(item=>item.id===node.id)).toEqual(edited.workflow?.nodes.find(item=>item.id===node.id));
 expect(extended.proposed.bindings).toEqual(definition.bindings);expect(extended.proposed.ui_fields).toEqual(definition.ui_fields);
 await analyst.confirm(conversation,completed,extended,saved.revision,'node-next-confirm');
 const retained=analystDraftDefinition(await records.get('businesses',before.id));
 expect(retained.workflow?.nodes.find(item=>item.id===node.id)).toEqual(edited.workflow?.nodes.find(item=>item.id===node.id));
 expect(retained.bindings).toEqual(definition.bindings);expect(retained.ui_fields).toEqual(definition.ui_fields);
});

it('rejects a stale Designer save from another workspace without replacing the winning field or accepting an obsolete Analyst revision',async()=>{
 const port=storage(),records=new MockRepository(port,[]),setup=await draftSetup(records),otherRecords=new MockRepository(port,[]),other=new BusinessWorkspaceService(new PlatformService(otherRecords,new HttpRepository('/api'),'mock'));
 const stale=await otherRecords.get('businesses',setup.draft.id),field=newField(),saved=await setup.designer.saveField(setup.draft,field);
 await expect(other.saveField(stale,{...field,name:'Losing stale field'})).rejects.toMatchObject({code:'conflict'});
 await expect(setup.analyst.send(setup.conversation,stale.revision,'Obsolete modeling revision','obsolete-input')).rejects.toMatchObject({code:'conflict'});
 expect(await records.get('businesses',saved.id)).toEqual(saved);
 expect(analystDraftDefinition(saved).fields).toEqual([expect.objectContaining({id:field.id,name:'Human field'})]);
 expect(await setup.analyst.send(setup.conversation,saved.revision,'Use the current field','current-input')).toMatchObject({status:'accepted',request:{expected_business_revision:2}});
});

it('atomically preserves both Draft representations when storage fails and applies the explicit field edit after recovery',async()=>{
 let fail=false;const persisted=storage(),port:StoragePort={getItem:persisted.getItem,setItem:(key,value)=>{if(fail)throw new Error('Synthetic unavailable storage');persisted.setItem(key,value);}},records=new MockRepository(port,[]),setup=await draftSetup(records),field=newField();
 fail=true;await expect(setup.designer.saveField(setup.draft,field)).rejects.toThrow('Synthetic unavailable storage');fail=false;
 expect(await records.get('businesses',setup.draft.id)).toEqual(setup.draft);
 expect(analystDraftDefinition(await records.get('businesses',setup.draft.id)).fields).toEqual([]);
 const saved=await setup.designer.saveField(setup.draft,field);
 expect(saved.revision).toBe(2);
 expect(analystDraftDefinition(saved).fields).toEqual([expect.objectContaining({id:field.id,name:field.name,source:{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null}})]);
 expect(setup.designer.blueprint(saved).fields).toEqual([field]);
 expect(await setup.analyst.send(setup.conversation,2,'Read the recovered field','recovered-input')).toMatchObject({status:'accepted'});
});

it.each([{type:'array',validation:''},{type:'string',validation:'Unstructured phone rule'},{type:'string',validation:'{"minimum":10,"maximum":1}'},{type:'string',validation:'{"implicit_grant":true}'}])('rejects a field outside the existing closed S2 semantics without changing the Draft: $type $validation',async values=>{
 const records=new MockRepository(undefined,[]),setup=await draftSetup(records);
 await expect(setup.designer.saveField(setup.draft,{...newField(),...values})).rejects.toThrow();
 expect(await records.get('businesses',setup.draft.id)).toEqual(setup.draft);
});

it('does not write a cached Analyst Mock Draft when the Business workspace is explicitly API-only',async()=>{
 const records=new MockRepository(undefined,[]),analyst=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),conversation=await analyst.start({name:'Mode boundary',goal:'Do not fall back',channel:'web',idempotency_key:'mode-boundary'}),draft=await records.get('businesses',conversation.business_id);
 const api=new PlatformService(records,new HttpRepository('/api',async()=>Response.json({detail:'Unavailable authority'},{status:403})),'hybrid',{businesses:'api'}),designer=new BusinessWorkspaceService(api);
 await expect(designer.saveField(draft,{id:crypto.randomUUID(),name:'No local write',code:'no_local_write',type:'string',required:false,sensitive:false,nodes:[],validation:''})).rejects.toMatchObject({code:'permission'});
 expect(await records.get('businesses',draft.id)).toEqual(draft);
});

it('preserves a Human Designer field edit through the next Analyst proposal and confirmation on the same shared Draft',async()=>{
 const records=new MockRepository(undefined,[]),platform=new PlatformService(records,new HttpRepository('/api'),'mock'),designer=new BusinessWorkspaceService(platform);
 const repository=new AnalystMockRepository(records,owner,{generate:async job=>{
  if(job.context.business_revision!==1){
   expect(job.context.authoritative_draft.fields).toEqual([{...original,name:'Human-edited reference',code:'reference_code'}]);
   return {kind:'proposal',interview:{statement:'Keep the Human field while clarifying the purpose',operations:[{kind:'set_metadata',value:{...job.context.authoritative_draft.metadata,purpose:'An explicitly clarified purpose'}}]}};
  }
  const reply=await analystPreviewGenerator.generate(job);if(reply.kind!=='proposal')throw new Error('The explicit fixture steps require a proposal');
  const workflow=reply.interview.operations.find(operation=>operation.kind==='set_workflow');if(workflow?.kind!=='set_workflow')throw new Error('The fixture requires a typed workflow');
  return {kind:'proposal',interview:{...reply.interview,operations:[...reply.interview.operations.filter(operation=>operation.kind!=='set_data_schema'),{kind:'set_data_schema',fields:[original],ui_fields:[{field_id:original.id,label:original.name,section:'Reference details',order:4,visible:false,editable:false,node_ids:[workflow.value.nodes.find(node=>node.kind==='human_task')!.id]}]}]}};
 }});
 const analyst=new AnalystWorkspaceService(repository),conversation=await analyst.start({name:'Field round-trip',goal:'Retain manual modeling facts',channel:'web',idempotency_key:'field-start'});
 const initial=await analyst.send(conversation,1,'Receive → Review','field-initial'),generated=await repository.runPending(conversation,initial.id),proposal=await analyst.proposal(conversation,generated);
 await analyst.confirm(conversation,generated,proposal,1,'field-confirm');
 const before=await records.get('businesses',conversation.business_id),field=designer.blueprint(before).fields.find(field=>field.id===original.id);if(!field)throw new Error('The confirmed field must be visible to Designer');
 const saved=await designer.saveField(before,{...field,name:'Human-edited reference',code:'reference_code'}),definition=analystDraftDefinition(saved);
 expect(saved).toMatchObject({id:before.id,revision:3,source:'mock',status:'Draft'});
 expect(definition.fields).toEqual([{...original,name:'Human-edited reference',code:'reference_code'}]);
 expect(definition.ui_fields).toEqual(analystDraftDefinition(before).ui_fields.map(ui=>({...ui,label:'Human-edited reference'})));
 expect(designer.blueprint(saved).fields).toEqual([{...field,name:'Human-edited reference',code:'reference_code'}]);
 const followup=await analyst.send(conversation,saved.revision,'Keep my manual field','field-next'),completed=await repository.runPending(conversation,followup.id),next=await analyst.proposal(conversation,completed);
 await analyst.confirm(conversation,completed,next,saved.revision,'field-next-confirm');
 const retained=await records.get('businesses',before.id);
 expect(retained.revision).toBe(4);
 expect(analystDraftDefinition(retained).fields).toEqual(definition.fields);
 expect(analystDraftDefinition(retained).ui_fields).toEqual(definition.ui_fields);
 expect(analystDraftDefinition(retained).metadata.purpose).toBe('An explicitly clarified purpose');
});
