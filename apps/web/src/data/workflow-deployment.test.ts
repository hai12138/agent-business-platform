import {expect,it,vi} from 'vitest';
import {MemoryAccessToken,type AccessDecision} from './access';
import {DataError,HttpResponseError} from './contracts';
import {HttpRepository} from './http';
import {WorkflowDeploymentController,WorkflowDeploymentStore,type WorkflowDeploymentTarget} from './workflow-deployment';
import {RuntimeRepository} from './workflow-runtime';
import type {RuntimeCommand} from './workflow-runtime-contract';

const id=(n:number)=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
const target:WorkflowDeploymentTarget={businessId:id(1),versionId:id(2),revision:3,integrityHash:'a'.repeat(64)};
const actor=id(3),key=id(4),commandId=id(5),deploymentId=id(6),now='2026-10-28T00:00:00Z';
const command:RuntimeCommand={id:commandId,target_id:deploymentId,business_id:target.businessId,version_id:target.versionId,actor_id:actor,kind:'deploy',key,request_hash:'b'.repeat(64),state:'pending',revision:1,error_code:null,trace_id:id(7),created_at:now,updated_at:now,failure:null};
const metadata={id:deploymentId,business_id:target.businessId,version_id:target.versionId,environment:'TEST',snapshot_hash:target.integrityHash,artifact_hash:'c'.repeat(64),engine_deployment_id:'synthetic-engine-deployment',definition_id:'synthetic-engine-definition'};
const check={business_id:target.businessId,revision:3,executable:true,problem:null};
const decision=(actorId=actor):AccessDecision=>({subject_id:actorId,subject_type:'human',policy_version:1,resource_type:'workflow_deployment',action:'deploy',resource_id:target.businessId,decision:'allow',decision_code:'allow',reason:'',trace_id:id(7),timestamp:now});
function deferred<T>(){let resolve!:(value:T)=>void;const promise=new Promise<T>(done=>{resolve=done;});return {promise,resolve};}
async function flush(){for(let i=0;i<20;i++)await Promise.resolve();}
function setup(){
 const values=new Map<string,string>();
 const storage={getItem:vi.fn((key:string)=>values.get(key)??null),setItem:vi.fn((key:string,value:string)=>{values.set(key,value);}),removeItem:vi.fn((key:string)=>{values.delete(key);})};
 const store=new WorkflowDeploymentStore(storage),token=new MemoryAccessToken();token.accept('synthetic',600);
 const grants={require:vi.fn(async()=>decision())};
 const reply={write:command as unknown,read:command as unknown,deployment:metadata as unknown,check:check as unknown};
 const request=vi.fn(async(path:string,method?:string,body?:unknown):Promise<unknown>=>{void body;if(method==='POST')return reply.write;if(path==='/runtime-commands/'+commandId)return reply.read;if(path==='/workflow-deployments/'+deploymentId)return reply.deployment;if(path==='/businesses/'+target.businessId+'/executable-check')return reply.check;throw new Error('Unexpected route '+path);});
 const repository=new RuntimeRepository({request});
 const create=(selected=target)=>new WorkflowDeploymentController(selected,repository,grants,store,token,()=>key);
 const posts=()=>request.mock.calls.filter(call=>call[1]==='POST');
 return {values,storage,store,token,grants,reply,request,repository,create,posts};
}

it('sends TEST and exact scope once, then reads command and deployment through the terminal state',async()=>{
 const h=setup(),controller=h.create();await controller.activate();
 expect(controller.snapshot().check).toEqual(check);
 await Promise.all([controller.submit(),controller.submit()]);
 expect(h.posts()).toEqual([['/workflow-deployments','POST',{business_id:target.businessId,version_id:target.versionId,environment:'TEST',idempotency_key:key}]]);
 expect(h.grants.require).toHaveBeenCalledWith({resource_type:'workflow_deployment',action:'deploy',resource_id:target.businessId});
 expect(controller.snapshot()).toMatchObject({phase:'pending',intent:{commandId,deploymentId},deployment:metadata});
 h.reply.read={...command,state:'succeeded',revision:3};await controller.refresh();await controller.submit();
 expect(controller.snapshot()).toMatchObject({phase:'succeeded',message:'测试环境已就绪'});expect(h.posts()).toHaveLength(1);
 const persisted=[...h.values.values()].join('');expect(persisted).not.toContain('succeeded');expect(persisted).not.toContain('synthetic-engine');expect(persisted).not.toContain('request_hash');
});

it('reopens a terminal intent by current-authority GETs and never creates another deployment',async()=>{
 const h=setup(),first=h.create();await first.activate();await first.submit();first.dispose();h.reply.read={...command,state:'succeeded'};
 const reopened=h.create();await reopened.activate();await reopened.submit();expect(reopened.snapshot().phase).toBe('succeeded');expect(h.posts()).toHaveLength(1);
 h.grants.require.mockRejectedValue(new DataError('permission','revoked'));await reopened.refresh();
 expect(reopened.snapshot()).toMatchObject({phase:'unknown',command:undefined,deployment:undefined,intent:{commandId}});expect(h.posts()).toHaveLength(1);
});

it.each(['network','invalid','foreign_actor','foreign_version','foreign_key','server_error'] as const)('retains a no-receipt %s intent across remounts without guessing or replay',async kind=>{
 const h=setup();
 if(kind==='network')h.repository.deploy=vi.fn(async()=>{throw new DataError('network','timeout');});
 else if(kind==='server_error')h.repository.deploy=vi.fn(async()=>{throw new HttpResponseError(503,'validation','unavailable');});
 else h.reply.write=kind==='invalid'?{id:commandId}:{...command,...(kind==='foreign_actor'?{actor_id:id(99)}:kind==='foreign_version'?{version_id:id(99)}:{key:id(99)})};
 const first=h.create();await first.activate();await first.submit();expect(first.snapshot()).toMatchObject({phase:'unknown',intent:{key}});first.dispose();
 const count=h.posts().length,deploy=vi.spyOn(h.repository,'deploy').mockClear(),reopened=h.create();await reopened.activate();await reopened.submit();await reopened.refresh();
 expect(reopened.snapshot().message).toContain('不能按请求标识自动核实');expect(deploy).not.toHaveBeenCalled();expect(h.posts()).toHaveLength(count);
 expect(h.request.mock.calls.some(call=>call[0].startsWith('/runtime-commands/'))).toBe(false);
});

it.each(['dispatching','outcome_unknown'] as const)('keeps %s locked until read-only reconciliation reaches succeeded',async state=>{
 const h=setup();h.reply.write={...command,state};h.reply.read={...command,state};const controller=h.create();await controller.activate();await controller.submit();await controller.submit();
 expect(controller.snapshot().phase).toBe(state==='outcome_unknown'?'unknown':'dispatching');expect(h.posts()).toHaveLength(1);
 h.reply.read={...command,state:'succeeded'};await controller.refresh();expect(controller.snapshot().phase).toBe('succeeded');expect(h.posts()).toHaveLength(1);
});

it.each(['actor','deployment','hash','not_ready'] as const)('does not accept mismatched %s readback as ready',async kind=>{
 const h=setup();h.reply.read={...command,state:'succeeded',...(kind==='actor'?{actor_id:id(99)}:{})};
 h.reply.deployment={...metadata,...(kind==='deployment'?{version_id:id(99)}:kind==='hash'?{snapshot_hash:'d'.repeat(64)}:kind==='not_ready'?{definition_id:null}:{})};
 const controller=h.create();await controller.activate();await controller.submit();expect(controller.snapshot()).toMatchObject({phase:'unknown',command:undefined,deployment:undefined});await controller.submit();expect(h.posts()).toHaveLength(1);
});

it.each([403,409,422])('permits only a new explicit decision after definite HTTP %s rejection',async status=>{
 const h=setup(),deploy=vi.spyOn(h.repository,'deploy').mockRejectedValueOnce(new HttpResponseError(status,status===403?'permission':'conflict','rejected'));
 const controller=h.create();await controller.activate();await controller.submit();expect(controller.snapshot()).toMatchObject({phase:'idle',intent:undefined});expect(h.values.size).toBe(0);expect(deploy).toHaveBeenCalledTimes(1);
 await controller.submit();expect(deploy).toHaveBeenCalledTimes(2);expect(controller.snapshot().phase).toBe('pending');
});

it('retains a failed terminal command and bounded failure details without permitting another write',async()=>{
 const h=setup();h.reply.read={...command,state:'failed',error_code:'engine_denied',failure:{code:'engine_denied',category:'non_retryable',recovery:'correct_input',automatic_write_retry:false}};
 const controller=h.create();await controller.activate();await controller.submit();await controller.submit();expect(controller.snapshot()).toMatchObject({phase:'failed',command:{error_code:'engine_denied'}});expect(h.posts()).toHaveLength(1);
});

it('blocks dispatch when storage cannot retain the lock and keeps corrupt/legacy records unresolved',async()=>{
 const h=setup(),controller=h.create();await controller.activate();h.storage.setItem.mockImplementation(()=>{throw Error('storage unavailable');});await controller.submit();expect(h.posts()).toHaveLength(0);expect(controller.snapshot().phase).toBe('blocked');
 const corrupt=setup();corrupt.storage.getItem.mockReturnValue('{');const blocked=corrupt.create();await blocked.activate();await blocked.submit();expect(corrupt.posts()).toHaveLength(0);
 const legacy=setup();legacy.values.set('abp.test-deploy.'+target.versionId,key);const restored=legacy.create();await restored.activate();await restored.submit();expect(restored.snapshot().phase).toBe('unknown');expect(legacy.posts()).toHaveLength(0);
});

it('isolates actor and exact version records and ignores old identity replies',async()=>{
 const h=setup(),late=deferred<RuntimeCommand>();vi.spyOn(h.repository,'deploy').mockReturnValueOnce(late.promise);
 const old=h.create();await old.activate();const sent=old.submit();await flush();h.token.clear();h.token.accept('other-human',600);h.grants.require.mockResolvedValue(decision(id(99)));
 late.resolve(command);await sent;expect([...h.values.values()].join('')).not.toContain(commandId);expect(old.snapshot().command).toBeUndefined();
 const other=h.create();await other.activate();expect(other.snapshot()).toMatchObject({phase:'idle',actorId:id(99),intent:undefined});
 const next=h.create({...target,versionId:id(88)});await next.activate();expect(next.snapshot()).toMatchObject({phase:'idle',intent:undefined});
});

it('retains a late same-Human command ID after dialog close and survives credential rotation',async()=>{
 const h=setup(),late=deferred<RuntimeCommand>();vi.spyOn(h.repository,'deploy').mockReturnValueOnce(late.promise);
 const old=h.create();await old.activate();const sent=old.submit();await flush();old.dispose();
 expect(h.token.rotate('renewed-same-human',600,h.token.credentialSnapshot())).toBe(true);
 late.resolve(command);await sent;expect([...h.values.values()].join('')).toContain(commandId);
 const reopened=h.create();await reopened.activate();expect(reopened.snapshot()).toMatchObject({phase:'pending',intent:{commandId}});
});

it('keeps no-receipt locks when session availability changes while a write is in flight',async()=>{
 const h=setup(),late=deferred<RuntimeCommand>();vi.spyOn(h.repository,'deploy').mockReturnValueOnce(late.promise);const old=h.create();await old.activate();const sent=old.submit();await flush();h.token.invalidate();late.resolve(command);await sent;old.dispose();
 h.token.accept('same-human-reauth',600);const reopened=h.create();await reopened.activate();await reopened.submit();expect(reopened.snapshot()).toMatchObject({phase:'unknown',intent:{key}});expect(reopened.snapshot().intent?.commandId).toBeUndefined();
});

it('distinguishes a real HTTP 401 rejection from a lost response despite session invalidation',async()=>{
 const h=setup(),http=new HttpRepository('/api',async(_url,init)=>init?.method==='POST'?new Response('',{status:401}):Response.json(check),h.token);
 const controller=new WorkflowDeploymentController(target,new RuntimeRepository(http),h.grants,h.store,h.token,()=>key);
 await controller.activate();await controller.submit();expect(h.token.isAvailable()).toBe(false);expect(h.values.size).toBe(0);controller.dispose();
 h.token.accept('reauthenticated',600);const reopened=h.create();await reopened.activate();expect(reopened.snapshot()).toMatchObject({phase:'idle',intent:undefined});expect(h.posts()).toHaveLength(0);
});

it('retains original IDs after a 404 receipt read and never treats absence as failed or idle',async()=>{
 const h=setup(),controller=h.create();await controller.activate();await controller.submit();vi.spyOn(h.repository,'receipt').mockRejectedValue(new HttpResponseError(404,'not_found','missing'));
 await controller.refresh();expect(controller.snapshot()).toMatchObject({phase:'unknown',intent:{key,commandId,deploymentId}});await controller.submit();expect(h.posts()).toHaveLength(1);
});

it('does not drop the durable lock if saving accepted IDs or clearing a denied intent fails',async()=>{
 const h=setup(),controller=h.create();await controller.activate();h.storage.setItem.mockImplementationOnce((key,value)=>{h.values.set(key,value);}).mockImplementation(()=>{throw Error('quota');});
 await controller.submit();controller.dispose();expect(h.values.size).toBe(1);const reopened=h.create();await reopened.activate();await reopened.submit();expect(reopened.snapshot().phase).toBe('unknown');expect(h.posts()).toHaveLength(1);
 const denied=setup(),other=denied.create();await other.activate();vi.spyOn(denied.repository,'deploy').mockRejectedValue(new HttpResponseError(403,'permission','denied'));denied.storage.removeItem.mockImplementation(()=>{throw Error('unavailable');});
 await other.submit();expect(other.snapshot()).toMatchObject({phase:'unknown',intent:{key}});expect(denied.values.size).toBe(1);
});

it('can reactivate during a pending initial read without accepting a disposed run',async()=>{
 const h=setup(),late=deferred<AccessDecision>();h.grants.require.mockReturnValueOnce(late.promise);const controller=h.create();const first=controller.activate();controller.dispose();await controller.activate();late.resolve(decision());await first;
 expect(controller.snapshot()).toMatchObject({loaded:true,busy:false,phase:'idle'});await controller.submit();expect(h.posts()).toHaveLength(1);
});
