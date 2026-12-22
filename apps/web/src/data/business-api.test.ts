import { expect, it } from 'vitest';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
import { PlatformService } from './service';
import { BusinessWorkspaceService } from './business-workspace';
import { decodeBlueprint,realBlueprint } from './business-api';
import { workflowXml } from './business';
import { BusinessReadModel } from './business-read-model';

it('binds real Enterprise Capability references without consulting preview assets',async()=>{
 const requirementId='a1100000-0000-4000-8000-000000000006',capabilityId='a1100000-0000-4000-8000-000000000007';
 let binding:unknown;
 const body={...receipt,blueprint:{...blueprint,requirements:[{id:requirementId,kind:'enterprise_capability',description:'Query current record',source_node_id:'lookup',origin:'blueprint_analysis',mandatory:true,confirmed:true}]}};
 const http=new HttpRepository('/api',async(input,init)=>{
  if(String(input).includes('/resources/'))return Response.json({state:'candidate',resource:null,candidates:[{id:capabilityId,kind:'enterprise_capability',name:'Lookup',version:'3',usable:true,published:true,evidence_origin:'authoritative'}]});
  if(String(input).endsWith('/bindings')){binding=JSON.parse(String(init?.body));return Response.json({...body,revision:2});}
  return Response.json(body);
 });
 const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}),workspace=new BusinessWorkspaceService(platform);
 const before=await platform.mock.list('capabilities');
 expect((await workspace.bindCapability(await platform.get('businesses',id),'lookup',capabilityId)).revision).toBe(2);
 expect(binding).toEqual({expected_revision:1,requirement_id:requirementId,resource_id:capabilityId,version:'3'});
 expect(await platform.mock.list('capabilities')).toEqual(before);
});

it('keeps a real reminder as a typed pending proposal and leaves preview proposals untouched',async()=>{
 const modeled={...receipt,blueprint:{...blueprint,workflow:{id:'a1100000-0000-4000-8000-000000000009',revision:1,bpmn_xml:workflowXml(['Review'],['review']),nodes:[{id:'review',name:'Review',kind:'human_task',knowledge_needs:[],role_need:'Reviewer'}]}}};
 let submitted:unknown;
 const http=new HttpRepository('/api',async(input,init)=>{
  if(String(input).endsWith('/proposals')){const body=JSON.parse(String(init?.body));submitted=body.interview;return Response.json({id:'a1100000-0000-4000-8000-000000000005',business_id:id,base_revision:1,interview:body.interview,proposed:modeled.blueprint,diff:[],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'});}
  return Response.json(modeled);
 });
 const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}),workspace=new BusinessWorkspaceService(platform);
 const before=await platform.mock.list('proposals'),draft=await platform.get('businesses',id);
 const proposal=await workspace.proposeReminder(draft,'review',4,'Notify reviewer');
 expect(proposal.source).toBe('api');
 expect(proposal.status).toBe('Needs Confirmation');
 expect(submitted).toMatchObject({operations:[{kind:'set_configuration',value:{sla:[{node_id:'review',deadline_minutes:240,calendar:null}]}},{kind:'detect_need',value:{kind:'channel',description:'Notify reviewer',mandatory:true}}]});
 expect(draft.revision).toBe(1);
 expect(await platform.mock.list('proposals')).toEqual(before);
});

const id='a1100000-0000-4000-8000-000000000001';
const blueprint={schema_version:'1',metadata:{name:'Independent business',purpose:'A user description'},
  workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],
  configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[]};
const receipt={id,draft_id:'a1100000-0000-4000-8000-000000000002',owner_id:'a1100000-0000-4000-8000-000000000003',
  revision:1,blueprint,created_at:'2026-09-22T00:00:00Z',updated_at:'2026-09-22T00:00:00Z'};

it('reads v2 runtime declarations without reinterpreting v1 or discarding timer metadata',async()=>{
 const v2={...blueprint,schema_version:'2',runtime_definition:{human_tasks:[],status_mappings:[]},workflow:{id,revision:1,bpmn_xml:'<definitions/>',nodes:[{id:'wait',name:'Wait',kind:'timer',timer_duration_seconds:3}]}};
 expect(decodeBlueprint(v2)).toEqual(v2);expect(decodeBlueprint(blueprint)).toEqual(blueprint);
 expect(()=>decodeBlueprint({...v2,schema_version:'5'})).toThrow();
 expect(()=>decodeBlueprint({...v2,schema_version:2})).toThrow();
 expect(()=>decodeBlueprint({...v2,runtime_definition:null})).toThrow();
 expect(()=>decodeBlueprint({...blueprint,runtime_definition:{human_tasks:[],status_mappings:[]}})).toThrow('v1 不接受未声明的运行时扩展');
 const http=new HttpRepository('/api',async()=>Response.json({...receipt,blueprint:v2}));
 expect(realBlueprint(await http.get('businesses',id))).toEqual(v2);
});

it('creates and retrieves a real Business without writing the preview repository',async()=>{
  const calls:{url:string;method:string;body:unknown}[]=[];
  const transport:typeof fetch=async(input,init)=>{
    calls.push({url:String(input),method:init?.method??'GET',body:init?.body?JSON.parse(String(init.body)):undefined});
    return Response.json(String(input).endsWith('/businesses')&&init?.method==='GET'?[receipt]:receipt);
  };
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api',transport),'mock',{businesses:'api'});
  const before=await service.mock.list('businesses');
  const created=await service.create('businesses',{name:'Independent business',description:'A user description',fields:{}});
  expect(created).toMatchObject({id,source:'api',revision:1,status:'Draft',name:'Independent business'});
  expect(created.fields.version).toBe('Draft · r1');
  expect(realBlueprint(created)).toEqual(blueprint);
  expect(calls[0]).toEqual({url:'/api/v1/businesses',method:'POST',body:{blueprint:{metadata:blueprint.metadata}}});
  expect((await service.get('businesses',id)).id).toBe(id);
  expect((await service.list('businesses')).map(row=>row.id)).toEqual([id]);
  expect(await service.mock.list('businesses')).toEqual(before);
});

it('does not return preview businesses after a real API failure',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api',async()=>new Response(null,{status:403})),'mock',{businesses:'api'});
  await expect(service.list('businesses')).rejects.toMatchObject({code:'permission'});
});

it('pins expected revision for saves and keeps a frozen receipt separate from the active Draft',async()=>{
  const calls:{url:string;body:unknown}[]=[];
  const repository=new HttpRepository('/api',async(input,init)=>{
    const url=String(input);calls.push({url,body:init?.body?JSON.parse(String(init.body)):undefined});
    if(url.endsWith('/versions'))return Response.json({id:'a1100000-0000-4000-8000-000000000004',business_id:id,revision:2,status:'Frozen',blueprint,integrity_hash:'a'.repeat(64),dependencies:[],readiness:{design_ready:true,test_ready:true,production_ready:false,evidence_origin:'authoritative',facts:[]},frozen_at:'2026-09-22T00:00:00Z',actor_id:receipt.owner_id,trace_id:receipt.id});
    return Response.json({...receipt,revision:init?.method==='PUT'?2:1});
  });
  const record=await repository.get('businesses',id),saved=await repository.update(record);
  expect(saved.revision).toBe(2);
  expect(calls[1]).toEqual({url:'/api/v1/businesses/'+id+'/draft',body:{expected_revision:1,blueprint}});
  const frozen=await repository.businesses.freeze(saved);
  expect(frozen.status).toBe('Frozen');
  expect(frozen.readiness.production_ready).toBe(false);
  expect(saved.status).toBe('Draft');
  expect(calls[2].body).toEqual({expected_revision:2});
});

it('submits a typed proposal without changing Draft and confirms only with its base revision',async()=>{
  const calls:{url:string;method:string;body:unknown}[]=[];
  const proposalId='a1100000-0000-4000-8000-000000000005';
  const interview={statement:'Clarify purpose',operations:[{kind:'set_metadata' as const,value:{...blueprint.metadata,purpose:'Confirmed purpose'}}]};
  const proposal={id:proposalId,business_id:id,base_revision:1,interview,proposed:{...blueprint,metadata:interview.operations[0].value},diff:[{section:'metadata',before:'before',after:'after'}],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'};
  const repository=new HttpRepository('/api',async(input,init)=>{
    const url=String(input),method=init?.method??'GET';calls.push({url,method,body:init?.body?JSON.parse(String(init.body)):undefined});
    return Response.json(url.endsWith('/confirm')?{...receipt,revision:2,blueprint:proposal.proposed}:url.endsWith('/proposals')?(method==='GET'?[proposal]:proposal):receipt);
  });
  const draft=await repository.get('businesses',id),pending=await repository.businesses.propose(draft,interview);
  expect(draft.description).toBe('A user description');
  expect(pending.status).toBe('Needs Confirmation');
  expect((await repository.businesses.proposals(id))[0].id).toBe(proposalId);
  const confirmed=await repository.businesses.confirm(draft,pending);
  expect(confirmed.description).toBe('Confirmed purpose');
  expect(confirmed.revision).toBe(2);
  expect(calls.filter(call=>call.method!=='GET')).toEqual([
    {url:'/api/v1/businesses/'+id+'/proposals',method:'POST',body:{expected_revision:1,interview}},
    {url:'/api/v1/businesses/'+id+'/proposals/'+proposalId+'/confirm',method:'POST',body:{expected_revision:1}},
  ]);
});

it('uses server readiness and scoped resource candidates instead of preview approvals',async()=>{
  const paths:string[]=[];
  const http=new HttpRepository('/api',async(input)=>{
    const url=String(input);paths.push(url);
    if(url.includes('/resources/'))return Response.json({state:'missing_dependency',candidates:[],resource:null});
    if(url.endsWith('/readiness'))return Response.json({facts:[{key:'dependency',state:'Conflict',detail:'Version changed',mandatory:true,requirement_state:'bound'}],design_ready:true,test_ready:false,production_ready:false,evidence_origin:'authoritative'});
    return Response.json(receipt);
  });
  const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'});
  const workspace=new BusinessWorkspaceService(platform),draft=await platform.get('businesses',id);
  const readiness=await workspace.readiness(draft);
  expect(readiness).toMatchObject({design:true,test:false,production:false});
  expect(readiness.facts[0].state).toBe('Conflict');
  expect(readiness.facts[0]).toEqual({label:'dependency',state:'Conflict',detail:'Version changed'});
  expect(await http.businesses.resources(id,'business_role')).toEqual([]);
  expect(paths).toContain('/api/v1/businesses/'+id+'/resources/business_role?query=');
});

it('rejects a proposal without writing a preview proposal and binds an exact existing role version',async()=>{
  const proposalId='a1100000-0000-4000-8000-000000000005',requirementId='a1100000-0000-4000-8000-000000000006',roleId='a1100000-0000-4000-8000-000000000007';
  const calls:unknown[]=[];
  const body={...receipt,blueprint:{...blueprint,requirements:[{id:requirementId,kind:'business_role',description:'Reviewer',source_node_id:'review',origin:'blueprint_analysis',mandatory:true,confirmed:true}]}};
  const pending={id:proposalId,business_id:id,base_revision:1,interview:{statement:'Change',operations:[]},proposed:body.blueprint,diff:[],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'};
  const http=new HttpRepository('/api',async(input,init)=>{
    if(init?.body)calls.push(JSON.parse(String(init.body)));
    const url=String(input);
    if(url.endsWith('/proposals'))return Response.json([pending]);
    if(url.endsWith('/reject'))return Response.json({...pending,status:'rejected'});
    if(url.endsWith('/bindings'))return Response.json({...body,revision:2});
    return Response.json(body);
  });
  const draft=await http.get('businesses',id),proposal=(await http.businesses.proposals(id))[0];
  expect((await http.businesses.reject(draft,proposal)).status).toBe('Rejected');
  expect((await http.businesses.bind(draft,requirementId,roleId,'2026-09-22T00:00:00+00:00')).revision).toBe(2);
  expect(calls).toEqual([{expected_revision:1,requirement_id:requirementId,resource_id:roleId,version:'2026-09-22T00:00:00+00:00'}]);
});

it('opens one real Draft and leaves interview analysis as a pending proposal',async()=>{
  const requests:{path:string;body:unknown}[]=[];
  const http=new HttpRepository('/api',async(input,init)=>{
    const path=String(input),body=init?.body?JSON.parse(String(init.body)):undefined;requests.push({path,body});
    if(path.endsWith('/proposals'))return Response.json({id:'a1100000-0000-4000-8000-000000000005',business_id:id,base_revision:1,interview:body.interview,proposed:blueprint,diff:[{section:'workflow',before:'null',after:'proposed'}],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'});
    return Response.json(receipt);
  });
  const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'});
  const workspace=new BusinessWorkspaceService(platform);
  const draft=await workspace.start('Independent business','核对安全规程 → 回复');
  expect(draft.id).toBe(id);
  expect(workspace.blueprint(draft).nodes).toEqual([]);
  expect(requests.map(r=>r.path)).toEqual(['/api/v1/businesses','/api/v1/businesses/'+id+'/proposals']);
  expect(requests[1].body).toMatchObject({expected_revision:1,interview:{operations:[
    {kind:'set_workflow',value:{nodes:expect.arrayContaining([{id:'step-0',name:'核对安全规程',kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:['核对安全规程'],role_need:'核对安全规程 · 负责人',capability_need:null}])}},
    {kind:'set_status_model'},
  ]}});
});

it('persists typed fields through the real workspace without discarding source metadata',async()=>{
  const fieldId='a1100000-0000-4000-8000-000000000008';
  const http=new HttpRepository('/api',async(_input,init)=>{
    const body=init?.body?JSON.parse(String(init.body)):undefined;
    return Response.json(body?{...receipt,revision:2,blueprint:body.blueprint}:receipt);
  });
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}));
  const saved=await workspace.saveField(await http.get('businesses',id),{id:fieldId,name:'Quantity',code:'quantity',type:'integer',required:true,sensitive:false,nodes:[],validation:'{"minimum":1}'});
  expect(realBlueprint(saved).fields[0]).toMatchObject({id:fieldId,code:'quantity',field_type:'integer',validation:{minimum:1},classification:'Internal',source:{kind:'PlatformOwned'}});
  expect(realBlueprint(saved).ui_fields[0]).toMatchObject({field_id:fieldId,label:'Quantity',visible:true,editable:true});
});

it('saves an edited BPMN as a reviewable proposal instead of silently confirming analysis',async()=>{
  let submitted:unknown;
  const http=new HttpRepository('/api',async(input,init)=>{
    if(String(input).endsWith('/proposals')){const body=JSON.parse(String(init?.body));submitted=body;return Response.json({id:'a1100000-0000-4000-8000-000000000005',business_id:id,base_revision:1,interview:body.interview,proposed:blueprint,diff:[],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'});}
    return Response.json(receipt);
  });
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}));
  const draft=await http.get('businesses',id),xml=workflowXml(['Review'],['review']);
  const result=await workspace.saveWorkflow(draft,xml);
  expect(result.revision).toBe(1);
  expect(submitted).toMatchObject({expected_revision:1,interview:{operations:[{kind:'set_workflow',value:{bpmn_xml:xml,revision:1}}]}});
});

it('preserves explicit Timer configuration in a v2 BPMN editing proposal',async()=>{
  let submitted:unknown;
  const xml='<definitions><process id="custom"><startEvent id="start"/><intermediateCatchEvent id="wait"><timerEventDefinition><timeDuration>PT2S</timeDuration></timerEventDefinition></intermediateCatchEvent><endEvent id="end"/></process></definitions>';
  const timer={id:'wait',name:'等待核对',kind:'timer',timer_duration_seconds:2,role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:null};
  const body={...receipt,blueprint:{...blueprint,schema_version:'2',runtime_definition:{human_tasks:[],status_mappings:[]},workflow:{id,revision:1,bpmn_xml:xml,nodes:[timer]}}};
  const http=new HttpRepository('/api',async(input,init)=>{
    if(String(input).endsWith('/proposals')){const request=JSON.parse(String(init?.body));submitted=request;return Response.json({id:'a1100000-0000-4000-8000-000000000005',business_id:id,base_revision:1,interview:request.interview,proposed:body.blueprint,diff:[],actor_id:receipt.owner_id,created_at:receipt.created_at,trace_id:receipt.id,status:'pending',provider:'deterministic'});}
    return Response.json(body);
  });
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}));
  await workspace.saveWorkflow(await http.get('businesses',id),xml);
  expect(submitted).toMatchObject({interview:{operations:[{kind:'set_workflow',value:{revision:2,nodes:expect.arrayContaining([timer])}}]}});
});

it('confirms the selected existing role through the real workspace using its exact version',async()=>{
  const requirementId='a1100000-0000-4000-8000-000000000006',roleId='a1100000-0000-4000-8000-000000000007';
  let binding:unknown;
  const body={...receipt,blueprint:{...blueprint,requirements:[{id:requirementId,kind:'business_role',description:'Reviewer',source_node_id:'review',origin:'blueprint_analysis',mandatory:true,confirmed:true}]}};
  const http=new HttpRepository('/api',async(input,init)=>{
    if(String(input).includes('/resources/'))return Response.json({state:'candidate',resource:null,candidates:[{id:roleId,kind:'business_role',name:'Reviewer',version:'7',usable:true,published:false,evidence_origin:'authoritative'}]});
    if(String(input).endsWith('/bindings')){binding=JSON.parse(String(init?.body));return Response.json({...body,revision:2});}
    return Response.json(body);
  });
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}));
  expect((await workspace.confirmRole(await http.get('businesses',id),'review',roleId)).revision).toBe(2);
  expect(binding).toEqual({expected_revision:1,requirement_id:requirementId,resource_id:roleId,version:'7'});
});

it('reads server revisions and immutable versions in their owning Business context',async()=>{
  const versionId='a1100000-0000-4000-8000-000000000009';
  const http=new HttpRepository('/api',async(input)=>{
    const url=String(input);
    if(url.endsWith('/revisions'))return Response.json([{business_id:id,number:1,blueprint,actor_id:receipt.owner_id,trace_id:receipt.id,created_at:receipt.created_at}]);
    if(url.endsWith('/versions'))return Response.json([{id:versionId,business_id:id,revision:1,blueprint,dependencies:[],readiness:{facts:[],design_ready:true,test_ready:true,production_ready:false,evidence_origin:'authoritative'},actor_id:receipt.owner_id,trace_id:receipt.id,frozen_at:receipt.created_at,integrity_hash:'a'.repeat(64),status:'Frozen'}]);
    return Response.json(receipt);
  });
  const history=(await http.businesses.history(id))[0];
  expect(history.fields.target).toBe(id);
  expect(history).toMatchObject({id:id+':1',name:'修订 1',status:'Confirmed',revision:1,fields:{target:id,revision:1}});
  expect(JSON.parse(String(history.fields.s2_blueprint))).toEqual(blueprint);
  const versions=await http.businesses.versions(id);
  expect(versions[0]).toMatchObject({id:versionId,business_id:id,status:'Frozen'});
  expect(versions[0].blueprint.metadata.name).toBe('Independent business');
});

it('keeps Business-scoped resource reads on real APIs while unrelated modules remain preview',async()=>{
  const paths:string[]=[];
  const http=new HttpRepository('/api',async(input)=>{const path=String(input);paths.push(path);return Response.json(path.includes('/resources/')?{state:'missing_dependency',candidates:[],resource:null}:receipt);});
  const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}),workspace=new BusinessWorkspaceService(platform);
  expect(await workspace.related('business-roles',id)).toEqual([]);
  expect(paths).toEqual(['/api/v1/businesses/'+id+'/resources/business_role?query=']);
  expect((await platform.list('business-roles')).length).toBeGreaterThan(0);
  expect(await workspace.related('business-roles')).toEqual([]);
});

it('does not invent Agent usage counts for real Business definitions from preview data',async()=>{
  const http=new HttpRepository('/api',async()=>Response.json(receipt));
  const platform=new PlatformService(new MockRepository(),http,'mock',{businesses:'api'});
  expect(await new BusinessReadModel(platform).summary(await platform.get('businesses',id))).toEqual({capabilityCount:0,knowledgeCount:0,integrationCount:0,agentCount:null});
});

it('stores a node execution intent as typed definition without attempting an external call',async()=>{
  const source={...receipt,blueprint:{...blueprint,workflow:{id:'a1100000-0000-4000-8000-000000000010',revision:1,bpmn_xml:workflowXml(['Review'],['review']),nodes:[
    {id:'review',name:'Review',kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:'Reviewer',capability_need:null},
  ]}}};
  const paths:string[]=[];
  const http=new HttpRepository('/api',async(input,init)=>{paths.push(String(input));return Response.json(init?.body?{...source,revision:2,blueprint:JSON.parse(String(init.body)).blueprint}:source);});
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'})),draft=await http.get('businesses',id);
  const node=workspace.blueprint(draft).nodes[0];
  const invalidRule=workspace.saveNode(draft,{...node,precondition:'missing-rule'});
  await expect(invalidRule).rejects.toMatchObject({code:'validation',message:'前置条件必须引用当前业务蓝图中已定义的业务规则 ID'});
  expect(paths).toEqual(['/api/v1/businesses/'+id]);
  const saved=await workspace.saveNode(draft,{...node,mode:'external'});
  expect(workspace.blueprint(saved).nodes[0].mode).toBe('external');
  expect(realBlueprint(saved).workflow?.revision).toBe(2);
  expect(paths.every(p=>p.startsWith('/api/v1/businesses/'))).toBe(true);
});

it('rejects role, capability and node-kind changes from ordinary node editing',async()=>{
  const source={...receipt,blueprint:{...blueprint,workflow:{id:'a1100000-0000-4000-8000-000000000010',revision:1,bpmn_xml:workflowXml(['Review'],['review']),nodes:[
    {id:'review',name:'Review',kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:'Reviewer',capability_need:null},
  ]}}};
  const paths:string[]=[];
  const http=new HttpRepository('/api',async input=>{paths.push(String(input));return Response.json(source);});
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'})),draft=await http.get('businesses',id);
  const node=workspace.blueprint(draft).nodes[0],before=paths.length;
  await expect(workspace.saveNode(draft,{...node,roleRef:'a1100000-0000-4000-8000-000000000099'})).rejects.toMatchObject({code:'unsupported'});
  await expect(workspace.saveNode(draft,{...node,capabilityRef:'a1100000-0000-4000-8000-000000000098'})).rejects.toMatchObject({code:'unsupported'});
  await expect(workspace.saveNode(draft,{...node,kind:'action'})).rejects.toMatchObject({code:'unsupported'});
  expect(paths).toHaveLength(before);
});

it('saves a restricted field and up to three summary fields, and clears them again',async()=>{
  const fieldId='a1100000-0000-4000-8000-000000000008';
  const http=new HttpRepository('/api',async(_input,init)=>{
    const body=init?.body?JSON.parse(String(init.body)):undefined;
    return Response.json(body?{...receipt,revision:2,blueprint:body.blueprint}:receipt);
  });
  const workspace=new BusinessWorkspaceService(new PlatformService(new MockRepository(),http,'mock',{businesses:'api'}));
  const base={id:fieldId,name:'Quantity',code:'quantity',type:'integer',required:true,sensitive:false,validation:''};
  const draft=await http.get('businesses',id);
  const confined=realBlueprint(await workspace.saveField(draft,{...base,nodes:['review'],restricted:true,summary:true}));
  expect(confined.ui_fields[0]).toMatchObject({field_id:fieldId,node_ids:['review'],restricted:true});
  expect(confined.summary_field_ids).toEqual([fieldId]);
  const open=realBlueprint(await workspace.saveField(draft,{...base,nodes:[],restricted:true}));
  expect('restricted' in open.ui_fields[0]).toBe(false); // a restriction needs nodes; nothing is stored without them
  expect('summary_field_ids' in open).toBe(false);
  const plain=realBlueprint(await workspace.saveField(draft,{...base,nodes:['review']}));
  expect('restricted' in plain.ui_fields[0]).toBe(false);
});
