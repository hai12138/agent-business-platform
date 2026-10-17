import {expect,it} from 'vitest';
import {AgentMyWorkRepository,AgentMyWorkService} from './agent-my-work';
import {HttpRepository} from './http';
import type {RuntimeAgentEntry} from './conversation-runtime';

const id='a1100000-0000-4000-8000-000000000001',other='a1100000-0000-4000-8000-000000000002';
const entry:RuntimeAgentEntry={configurationId:id,configurationRevision:2,agentId:id,versionId:other,hash:'a'.repeat(64),name:'Exact Agent',description:'',capabilities:[]};
const task={id,instance_id:other,engine_task_id:'opaque',node_id:'review',state:'completed',participants:[],candidate_ids:[],pending_command_id:null,revision:2,error_code:null,created_at:'2026-10-04T00:00:00Z',updated_at:'2026-10-04T00:00:00Z'};
const response={configuration_id:id,configuration_revision:2,agent_id:id,agent_version_id:other,agent_hash:entry.hash,kind:'tasks',page:{items:[task],next_cursor:null}};

it('reads exact ordinary Agent scope through sparse pages with shared task IDs and GET only',async()=>{
 const paths:string[]=[];
 const service=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async(input,init)=>{
  expect(init?.method??'GET').toBe('GET');expect(init?.body).toBeUndefined();paths.push(String(input));
  return Response.json(paths.length===1?{...response,page:{items:[],next_cursor:other}}:response);
 })));
 expect(await service.tasks(entry,'h5')).toEqual([task]);
 expect(paths).toEqual(['/api/v1/agent-runtime-configurations/'+id+'/my-work?channel=h5&kind=tasks','/api/v1/agent-runtime-configurations/'+id+'/my-work?channel=h5&kind=tasks&after_id='+other]);
});

it.each(['configuration_id','configuration_revision','agent_id','agent_version_id','agent_hash','kind'])('rejects mismatched %s rather than showing another entry',async field=>{
 const changed={...response,[field]:field==='configuration_revision'?3:field==='agent_hash'?'b'.repeat(64):field==='kind'?'instances':field==='agent_version_id'?id:other};
 const service=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async()=>Response.json(changed))));
 await expect(service.tasks(entry,'web')).rejects.toMatchObject({code:'validation',message:'智能体待办来源已变更或响应无效，请重新选择当前版本'});
});

it('rejects the page limit without returning partial rows or changing the exact source',async()=>{
 const calls:{path:string;method:string;body:unknown}[]=[],before=structuredClone(entry),cursor=(index:number)=>'a1100000-0000-4000-8000-'+String(index).padStart(12,'0');
 const service=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async(input,init)=>{
  calls.push({path:String(input),method:init?.method??'GET',body:init?.body});
  return Response.json({...response,page:{items:[task],next_cursor:cursor(calls.length)}});
 })));
 await expect(service.tasks(entry,'web')).rejects.toMatchObject({code:'validation',message:'智能体待办分页超过安全上限，不呈现不完整结果'});
 expect(calls).toHaveLength(1000);
 expect(calls).toEqual(Array.from({length:1000},(_,index)=>({path:'/api/v1/agent-runtime-configurations/'+id+'/my-work?channel=web&kind=tasks'+(index?'&after_id='+cursor(index):''),method:'GET',body:undefined})));
 expect(entry).toEqual(before);
});

it('fails closed on repeated cursor, unknown fields and invalid shared state, without partial success',async()=>{
 for(const value of [{...response,page:{items:[],next_cursor:other}},{...response,total:300},{...response,page:{items:[{...task,state:'approved'}],next_cursor:null}}]){
  const service=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async()=>Response.json(value))));
  await expect(service.tasks(entry,'web')).rejects.toThrow();
 }
});

it('reads exact instances using the unchanged summary contract and rejects configuration drift mid-page',async()=>{
 const summary={id:other,business_id:id,version_id:id,deployment_id:id,business_name:'Shared fact',business_status_id:id,business_status_label:'Open',workflow_state:'running',integration_status:'succeeded',applicant_id:id,revision:1,updated_at:'2026-10-04T00:00:00Z'};
 const repository=new AgentMyWorkRepository(new HttpRepository('/api',async()=>Response.json({...response,kind:'instances',page:{items:[summary],next_cursor:null}})));
 expect(await new AgentMyWorkService(repository).instances(entry,'web')).toEqual([summary]);
 let calls=0;
 const drift=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async()=>Response.json(++calls===1?{...response,page:{items:[task],next_cursor:other}}:{...response,configuration_revision:3}))));
 await expect(drift.tasks(entry,'web')).rejects.toThrow();
});

it('accepts an empty exact assembly projection without a global fallback or inferred total',async()=>{
 const requests:string[]=[];
 const service=new AgentMyWorkService(new AgentMyWorkRepository(new HttpRepository('/api',async input=>{
  requests.push(String(input));return Response.json({...response,kind:String(input).includes('kind=instances')?'instances':'tasks',page:{items:[],next_cursor:null}});
 })));
 expect(await service.tasks(entry,'web')).toEqual([]);expect(await service.instances(entry,'h5')).toEqual([]);
 expect(requests.every(path=>path.includes('/agent-runtime-configurations/'+id+'/my-work'))).toBe(true);
});
