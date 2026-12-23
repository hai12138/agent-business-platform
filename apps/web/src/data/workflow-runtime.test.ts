import {expect,it} from 'vitest';
import {HttpRepository} from './http';
import {MemoryAccessToken} from './access';
import {RuntimeRepository,RuntimeService} from './workflow-runtime';

const id='a1100000-0000-4000-8000-000000000001';
const instance='a1100000-0000-4000-8000-000000000002';
const cursor='a1100000-0000-4000-8000-000000000003';
const now='2026-09-23T00:00:00Z';
const task={id,instance_id:instance,engine_task_id:'engine-private-handle',node_id:'review',state:'assigned',participants:[],candidate_ids:[],pending_command_id:null,revision:2,error_code:null,created_at:now,updated_at:now};

it('reads shared tasks through empty authorized pages without changing platform identity',async()=>{
 const requests:string[]=[];const token=new MemoryAccessToken();token.accept('synthetic-bearer',60);
 const repository=new RuntimeRepository(new HttpRepository('/api',async(input,init)=>{
  requests.push(String(input));expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer synthetic-bearer');
  return Response.json(String(input).includes('after_id=')?{items:[task],next_cursor:null}:{items:[],next_cursor:cursor});
 },token));
 const service=new RuntimeService(repository);
 expect(await service.tasks({businessId:instance})).toEqual([task]);
 expect(requests).toEqual(['/api/v1/human-tasks?business_id='+instance,'/api/v1/human-tasks?business_id='+instance+'&after_id='+cursor]);
});

it('rejects malformed task state and repeated cursors instead of returning partial success',async()=>{
 const bad=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[{...task,state:'approved'}],next_cursor:null}))));
 await expect(bad.tasks()).rejects.toThrow();
 const loop=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[],next_cursor:cursor}))));
 await expect(loop.tasks()).rejects.toThrow(/分页/);
});

const summary={id:instance,business_id:instance,version_id:cursor,deployment_id:cursor,business_name:'独立建模业务',business_status_id:id,business_status_label:'待核对',workflow_state:'running',integration_status:'succeeded',applicant_id:cursor,revision:3,updated_at:now};
const interaction={task,summary,node_name:'复核',fields:[],actions:[{action:'approve',enabled:true,confirmation:true,requires_reason:false,requires_input:false,eligible_target_ids:[],failure:null}]};
const receipt={id:cursor,target_id:id,business_id:instance,version_id:cursor,actor_id:cursor,kind:'task',key:'confirmed-intent',request_hash:'a'.repeat(64),state:'pending',revision:1,error_code:null,trace_id:id,created_at:now,updated_at:now,failure:null};

it('submits one confirmed immutable command and reads its receipt without replaying the write',async()=>{
 const writes:unknown[]=[];
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async(input,init)=>{
  if(init?.method==='POST'){writes.push(JSON.parse(String(init.body)));return Response.json(receipt);}
  return Response.json(String(input).endsWith('/interaction')?interaction:{...receipt,state:'succeeded'});
 })));
 const view=await service.interaction(id);
 const submission=service.prepareTask(view,{action:'approve',confirmed:true,comment:'已核对',fields:{}},'confirmed-intent');
 view.task.id=instance;
 view.summary.version_id=id;
 const [first,second]=await Promise.all([submission.submit(),submission.submit()]);
 expect(first).toEqual(second);expect(writes).toEqual([{action:'approve',expected_revision:2,idempotency_key:'confirmed-intent',confirmed:true,comment:'已核对',target_user_id:null,fields:{}}]);
 expect((await submission.refresh()).state).toBe('succeeded');expect(writes).toHaveLength(1);
});

it('keeps a lost write response uncertain and never changes it into a retry or mock success',async()=>{
 let writes=0;
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async(_input,init)=>{
  if(init?.method==='POST'){writes++;throw new Error('lost response');}return Response.json(interaction);
 })));
 const submission=service.prepareTask(await service.interaction(id),{action:'approve',confirmed:true,fields:{},comment:''},'same-intent');
 await expect(submission.submit()).rejects.toThrow();await expect(submission.submit()).rejects.toThrow();
 expect(writes).toBe(1);await expect(submission.refresh()).rejects.toThrow(/回执/);
});

it('does not submit disabled or unconfirmed actions or caller-invented editable fields',async()=>{
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json(interaction))));
 const view=await service.interaction(id);
 expect(()=>service.prepareTask(view,{action:'approve',confirmed:false,fields:{},comment:''})).toThrow();
 expect(()=>service.prepareTask(view,{action:'reject',confirmed:true,fields:{},comment:'reason'})).toThrow();
 expect(()=>service.prepareTask(view,{action:'approve',confirmed:true,fields:{[id]:'invented'},comment:''})).toThrow();
});

it('keeps exact pinned instance detail and separates business events from diagnostics',async()=>{
 const event={id,aggregate_id:instance,instance_id:instance,business_id:instance,version_id:cursor,actor_id:null,event_type:'workflow.completed',revision:4,command_id:null,trace_id:id,occurred_at:now,source:'engine',node_id:null,outcome:null,cause_event_id:null,engine_occurrence_id:null,from_status_id:null,to_status_id:null,error_code:null};
 const detail={summary,fields:[],workflow_nodes:[{id:'review',name:'复核',kind:'human_task'}],tasks:[task],next_task_cursor:null};
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async input=>Response.json(String(input).endsWith('/detail')?detail:String(input).endsWith('/timeline')?{instance_id:instance,events:[event],diagnostics:[]}:{items:[summary],next_cursor:null}))));
 expect(await service.instances()).toEqual([summary]);expect(await service.detail(instance)).toEqual(detail);
 expect(await service.timeline(instance)).toEqual({instance_id:instance,events:[event],diagnostics:[]});
});

it('starts only a confirmed ready exact deployment without external actor fields',async()=>{
 const deployment={id:cursor,business_id:instance,version_id:cursor,business_name:'第三类业务',environment:'TEST',ready:true};
 const start={deployment,fields:[],sources:['api','admin_test'],confirmation:true};const writes:unknown[]=[];
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async(input,init)=>{
  if(init?.method==='POST'){writes.push(JSON.parse(String(init.body)));return Response.json({...receipt,kind:'start',target_id:instance,key:'start-intent'});}
  return Response.json(String(input).endsWith('/start-interaction')?start:{items:[deployment],next_cursor:null});
 })));
 expect(await service.deployments()).toEqual([deployment]);const view=await service.startInteraction(cursor);
 expect(()=>service.prepareStart(view,{},false)).toThrow('请确认可执行的部署');
 expect(()=>service.prepareStart({...view,deployment:{...view.deployment,ready:false}},{},true)).toThrow('请确认可执行的部署');
 expect(writes).toHaveLength(0);
 expect((await service.prepareStart(view,{},true,'start-intent').submit()).target_id).toBe(instance);
 expect(writes).toEqual([{deployment_id:cursor,source:'admin_test',idempotency_key:'start-intent',fields:{}}]);
});

it('posts one TEST workflow deployment for the exact frozen version',async()=>{
 const writes:unknown[]=[];
 const repository=new RuntimeRepository(new HttpRepository('/api',async(_input,init)=>{
  writes.push(JSON.parse(String(init?.body)));
  return Response.json({...receipt,kind:'deploy',business_id:instance,version_id:cursor,key:'deploy-once'});
 }));
 expect((await repository.deploy(instance,cursor,'deploy-once')).state).toBe('pending');
 expect(writes).toEqual([{business_id:instance,version_id:cursor,environment:'TEST',idempotency_key:'deploy-once'}]);
});

it('decodes the application summary of a task row and strictly rejects a malformed one',async()=>{
 const withSummary={...task,summary:{applicant_name:'张三',items:[{id,label:'事项',value:'采购笔记本'},{id:cursor,label:'金额',value:'12000'}]}};
 const service=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[withSummary,{...task,id:cursor}],next_cursor:null}))));
 const rows=await service.tasks();
 expect(rows[0].summary).toEqual({applicant_name:'张三',items:[{id,label:'事项',value:'采购笔记本'},{id:cursor,label:'金额',value:'12000'}]});
 expect(rows[1].summary).toBeUndefined();
 const bad=new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[{...task,summary:{items:[{id,label:1,value:'x'}]}}],next_cursor:null}))));
 await expect(bad.tasks()).rejects.toThrow();
});

it('decodes the handling comment a timeline event carries and leaves events without one as they were',async()=>{
 const event={id,aggregate_id:instance,instance_id:instance,business_id:id,version_id:id,actor_id:null,event_type:'task.action_executed',revision:1,command_id:cursor,trace_id:id,occurred_at:now,source:'human',node_id:'review',outcome:'accepted',cause_event_id:null,engine_occurrence_id:null,from_status_id:null,to_status_id:null,error_code:null};
 const service=new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({instance_id:instance,events:[{...event,comment:'同意'},{...event,id:cursor}],diagnostics:[]})));
 const value=await service.timeline(instance);
 expect(value.events[0].comment).toBe('同意');
 expect('comment' in value.events[1]).toBe(false);
});

it('decodes why a task is back, leaves it absent for an older server and rejects a malformed one',async()=>{
 const returned={node_id:'approve',node_name:'审批',action:'reject',outcome:null,items:[{handler_name:null,comment:'利率太少',at:now}]};
 const summary={id:instance,business_id:id,version_id:id,deployment_id:id,business_name:'采购',business_status_id:id,business_status_label:'处理中',workflow_state:'running',integration_status:'pending',applicant_id:id,revision:1,updated_at:now};
 const view={task,summary,node_name:'返工',fields:[],actions:[]};
 const read=(body:unknown)=>new RuntimeRepository(new HttpRepository('/api',async()=>Response.json(body))).interaction(id);
 expect((await read({...view,returned})).returned).toEqual(returned);
 expect('returned' in await read(view)).toBe(false);
 for(const bad of [{...returned,action:'approve'},{...returned,items:[]},{...returned,items:[{comment:1,at:now}]}])await expect(read({...view,returned:bad})).rejects.toThrow();
 const rows=await new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[{...task,summary:{items:[],returned:true}}],next_cursor:null})))).tasks();
 expect(rows[0].summary?.returned).toBe(true);
 await expect(new RuntimeService(new RuntimeRepository(new HttpRepository('/api',async()=>Response.json({items:[{...task,summary:{items:[],returned:'yes'}}],next_cursor:null})))).tasks()).rejects.toThrow();
});
