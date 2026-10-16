import { expect, it, vi } from 'vitest';
import { AnalystMockRepository } from './analyst-mock';
import { AnalystWorkspaceService,analystDraftDefinition,createAnalystWorkspace } from './analyst-workspace';
import { MockRepository, type StoragePort } from './mock';
import { PlatformService } from './service';
import { HttpRepository } from './http';
import { BusinessWorkspaceService } from './business-workspace';

const owner='a5100000-0000-4000-8000-000000000030';
const start={name:'Independent review',goal:'Clarify a process before changing its Draft',channel:'web' as const,idempotency_key:'mock-start'};
function storage():StoragePort{const values=new Map<string,string>();return {getItem:key=>values.get(key)??null,setItem:(key,value)=>{values.set(key,value);}};}

/** External Web Locks port: both tabs request the lock before either may commit. */
function concurrentBrowserLocks(){
 let release:()=>void=()=>undefined,requested=0;
 const ready=new Promise<void>(resolve=>{release=resolve;});let tail:Promise<unknown>=Promise.resolve();
 return {request:<T>(_name:string,work:()=>T|PromiseLike<T>):Promise<T>=>{
  if(++requested===2)release();
  const result=tail.then(async()=>{await ready;return work();});tail=result.catch(()=>undefined);return result;
 }};
}

it('retains one start when two browser workspaces both reach the persisted commit with the same owner and request key',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),second=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner));
 vi.stubGlobal('navigator',{locks:concurrentBrowserLocks()});
 try{
  const [a,b]=await Promise.all([first.start(start),second.start(start)]);
  expect(b).toEqual(a);
  expect(await records.list('businesses')).toHaveLength(1);
  expect(await first.get(a.id)).toEqual(a);expect(await second.get(b.id)).toEqual(a);
  const reloaded=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner));
  expect(await reloaded.start(start)).toEqual(a);
  await expect(reloaded.start({...start,goal:'Different input under the same request key'})).rejects.toMatchObject({code:'conflict'});
 }finally{vi.unstubAllGlobals();}
});

it('retains one accepted message when two browser workspaces both submit the same Conversation request',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),second=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner)),conversation=await first.start(start),before=await records.get('businesses',conversation.business_id);
 vi.stubGlobal('navigator',{locks:concurrentBrowserLocks()});
 try{
  const [a,b]=await Promise.all([first.send(conversation,1,'Keep this message once','concurrent-input'),second.send(conversation,1,'Keep this message once','concurrent-input')]);
  expect(b).toEqual(a);expect(a.status).toBe('accepted');
  expect(await first.messages(conversation)).toEqual([expect.objectContaining({id:a.message_id,turn_id:a.id,text:'Keep this message once',role:'user'})]);
  expect(await second.turn(conversation,b.id)).toEqual(a);
  expect(await records.get('businesses',conversation.business_id)).toEqual(before);
  const reloaded=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner));
  expect(await reloaded.send(conversation,1,'Keep this message once','concurrent-input')).toEqual(a);
  await expect(reloaded.send(conversation,1,'Changed same-key input','concurrent-input')).rejects.toMatchObject({code:'conflict'});
  expect(await reloaded.messages(conversation)).toHaveLength(1);
 }finally{vi.unstubAllGlobals();}
});

it('rejects the losing concurrent same-key start with changed input without creating an extra Draft',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),second=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner));
 vi.stubGlobal('navigator',{locks:concurrentBrowserLocks()});
 try{
  const results=await Promise.allSettled([first.start(start),second.start({...start,goal:'A different process under the same key'})]);
  expect(results.map(result=>result.status).sort()).toEqual(['fulfilled','rejected']);
  expect(results.find(result=>result.status==='rejected')).toMatchObject({reason:{code:'conflict'}});
  const winner=results.find(result=>result.status==='fulfilled');if(!winner)throw new Error('One start must succeed');
  const drafts=await records.list('businesses');expect(drafts).toHaveLength(1);
  expect(drafts[0]).toMatchObject({id:winner.value.business_id,description:winner.value.request.goal,revision:1});
  expect(await records.list('messages')).toHaveLength(1);
  expect(await second.get(winner.value.id)).toEqual(winner.value);
 }finally{vi.unstubAllGlobals();}
});

it('rejects the losing concurrent same-key send with changed text without retaining its Message',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),second=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner)),conversation=await first.start(start),before=await records.get('businesses',conversation.business_id);
 vi.stubGlobal('navigator',{locks:concurrentBrowserLocks()});
 try{
  const results=await Promise.allSettled([first.send(conversation,1,'First distinct input','contested-input'),second.send(conversation,1,'Second distinct input','contested-input')]);
  expect(results.map(result=>result.status).sort()).toEqual(['fulfilled','rejected']);
  expect(results.find(result=>result.status==='rejected')).toMatchObject({reason:{code:'conflict'}});
  const winner=results.find(result=>result.status==='fulfilled');if(!winner)throw new Error('One send must succeed');
  expect(await first.messages(conversation)).toEqual([expect.objectContaining({id:winner.value.message_id,turn_id:winner.value.id,text:winner.value.request.text})]);
  expect(await records.list('messages')).toHaveLength(3);
  expect(await second.turn(conversation,winner.value.id)).toEqual(winner.value);
  expect(await records.get('businesses',conversation.business_id)).toEqual(before);
 }finally{vi.unstubAllGlobals();}
});

it('isolates retained request identities by owner, Conversation and record kind',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),other=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),'a5100000-0000-4000-8000-000000000099'));
 const a=await first.start(start),b=await other.start(start),c=await first.start({...start,idempotency_key:'another-conversation'});
 expect(new Set([a.id,b.id,c.id]).size).toBe(3);expect(await records.list('businesses')).toHaveLength(3);
 const one=await first.send(a,1,'Same text and key',start.idempotency_key),two=await other.send(b,1,'Same text and key',start.idempotency_key),three=await first.send(c,1,'Same text and key',start.idempotency_key);
 expect(new Set([a.id,b.id,c.id,one.id,two.id,three.id]).size).toBe(6);
 expect((await first.messages(a)).map(message=>message.turn_id)).toEqual([one.id]);
 expect((await other.messages(b)).map(message=>message.turn_id)).toEqual([two.id]);
 expect((await first.messages(c)).map(message=>message.turn_id)).toEqual([three.id]);
 await expect(first.get(b.id)).rejects.toMatchObject({code:'permission'});
});

it.each(['mock','hybrid'] as const)('composes %s Analyst preview with a separate scheduled worker while the caller receives an accepted turn',async mode=>{
 const records=new MockRepository(undefined,[]),work:(()=>Promise<void>)[]=[];
 const platform=new PlatformService(records,new HttpRepository('/api',async()=>{throw new Error('Preview must not call HTTP');}),mode);
 const service=createAnalystWorkspace(platform,{ownerId:owner,schedule:job=>{work.push(job);}}),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Please clarify the process','composed-input');
 expect(accepted.status).toBe('accepted');
 expect((await service.turn(conversation,accepted.id)).status).toBe('accepted');
 await work[0]();
 expect(await service.turn(conversation,accepted.id)).toMatchObject({status:'questions',questions:['请补充流程中的参与者、主要步骤与最终结果。']});
 expect(await records.get('businesses',conversation.business_id)).toMatchObject({revision:1,status:'Draft'});
});

it('fails closed after a manual legacy Designer edit so a stale structured Analyst definition cannot overwrite Human work',async()=>{
 const records=new MockRepository(undefined,[]),platform=new PlatformService(records,new HttpRepository('/api'),'mock'),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Receive → Review','designer-input'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'designer-confirm');
 const draft=await records.get('businesses',conversation.business_id),designer=new BusinessWorkspaceService(platform),manual=await designer.saveRules(draft,{...designer.blueprint(draft),rules:'Human-designed rule pending structured adaptation'});
 expect(manual.revision).toBe(3);
 await expect(service.send(conversation,manual.revision,'Do not overwrite my manual field','after-designer')).rejects.toMatchObject({code:'conflict'});
 await expect(service.readiness(conversation)).rejects.toMatchObject({code:'conflict'});
 expect(await records.get('businesses',manual.id)).toEqual(manual);
 expect((await service.messages(conversation)).map(message=>message.role)).toEqual(['user','assistant']);
});

it('reads the same persisted Analyst Draft definition from Mock or API projections and rejects unrelated or missing definitions',async()=>{
 const records=new MockRepository(undefined,[]),service=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),conversation=await service.start(start),draft=await records.get('businesses',conversation.business_id);
 expect(analystDraftDefinition(draft)).toMatchObject({schema_version:'4',metadata:{name:start.name,purpose:start.goal}});
 expect(analystDraftDefinition({...draft,source:'api'})).toEqual(analystDraftDefinition(draft));
 expect(()=>analystDraftDefinition({...draft,module:'messages'})).toThrow();
 expect(()=>analystDraftDefinition({...draft,fields:{}})).toThrow();
});

it('deduplicates simultaneous preview start and send requests across repositories sharing the same persisted store',async()=>{
 const port=storage(),records=new MockRepository(port,[]),first=new AnalystWorkspaceService(new AnalystMockRepository(records,owner)),second=new AnalystWorkspaceService(new AnalystMockRepository(new MockRepository(port,[]),owner));
 const [a,b]=await Promise.all([first.start(start),second.start(start)]);
 expect(b.id).toBe(a.id);expect(b.business_id).toBe(a.business_id);
 expect(await records.list('businesses')).toHaveLength(1);
 const [one,two]=await Promise.all([first.send(a,1,'A single retained request','shared-input'),second.send(b,1,'A single retained request','shared-input')]);
 expect(two.id).toBe(one.id);
 expect(await first.messages(a)).toHaveLength(1);
 await expect(second.send(b,1,'Conflicting reuse','shared-input')).rejects.toMatchObject({code:'conflict'});
});

it('keeps proposal confirmation atomic when preview storage rejects the write and allows the same explicit request after recovery',async()=>{
 let unavailable=false;const backing=storage(),port:StoragePort={getItem:backing.getItem,setItem:(key,value)=>{if(unavailable)throw new Error('synthetic storage unavailable');backing.setItem(key,value);}},records=new MockRepository(port,[]),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Receive → Review','atomic-input'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated),before=await records.get('businesses',conversation.business_id);
 unavailable=true;await expect(service.confirm(conversation,generated,proposal,1,'atomic-confirm')).rejects.toThrow('synthetic storage unavailable');unavailable=false;
 expect(await records.get('businesses',before.id)).toEqual(before);
 expect(await service.proposal(conversation,generated)).toMatchObject({id:proposal.id,status:'pending'});
 expect((await service.messages(conversation)).map(message=>message.role)).toEqual(['user','assistant']);
 expect(await service.confirm(conversation,generated,proposal,1,'atomic-confirm')).toMatchObject({business_revision:2});
});

it('keeps provider and failure-storage diagnostics out of the public preview worker error while retaining the original claim',async()=>{
 let unavailable=false;const backing=storage(),port:StoragePort={getItem:backing.getItem,setItem:(key,value)=>{if(unavailable)throw new Error('private storage diagnostic');backing.setItem(key,value);}},records=new MockRepository(port,[]),repository=new AnalystMockRepository(records,owner,{generate:async()=>{unavailable=true;throw new Error('private provider diagnostic');}}),service=new AnalystWorkspaceService(repository),conversation=await service.start(start),accepted=await service.send(conversation,1,'Retain my input','double-fault');
 await expect(repository.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'network',message:'业务分析生成失败（错误码：analyst_generation_failed）'});unavailable=false;
 expect(await service.turn(conversation,accepted.id)).toMatchObject({status:'generating',revision:2,proposal_id:null});
 expect((await service.messages(conversation)).map(message=>message.text)).toEqual(['Retain my input']);
 expect(await records.get('businesses',conversation.business_id)).toMatchObject({revision:1});
 await expect(repository.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'conflict'});
});

it.each([401,403,503])('never falls back to preview when an explicit businesses API override responds %s',async status=>{
 const records=new MockRepository(undefined,[]),platform=new PlatformService(records,new HttpRepository('/api',async()=>Response.json({detail:'private provider diagnostic'},{status})),'hybrid',{businesses:'api'});
 const service=createAnalystWorkspace(platform,{schedule:()=>{throw new Error('API mode must not schedule a local generator');}});
 await expect(service.start(start)).rejects.toMatchObject({code:status===503?'validation':'permission'});
 expect(await records.list('businesses')).toEqual([]);
 expect(await records.list('messages')).toEqual([]);
});

it('denies a foreign preview owner and stale revisions without changing conversation input or Draft facts',async()=>{
 const records=new MockRepository(undefined,[]),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start),before=await records.get('businesses',conversation.business_id);
 const foreign=new AnalystWorkspaceService(new AnalystMockRepository(records,'a5100000-0000-4000-8000-000000000099'));
 await expect(foreign.get(conversation.id)).rejects.toMatchObject({code:'permission'});
 await expect(foreign.send(conversation,1,'Foreign message','foreign-input')).rejects.toMatchObject({code:'permission'});
 await expect(service.send({...conversation,revision:2},1,'Stale conversation','stale-conversation')).rejects.toMatchObject({code:'conflict'});
 await expect(service.send(conversation,2,'Stale Draft','stale-draft')).rejects.toMatchObject({code:'conflict'});
 expect(await service.messages(conversation)).toEqual([]);
 expect(await records.get('businesses',before.id)).toEqual(before);
});

it('rechecks current preview resource lifecycle even for a previously ready or frozen Draft',async()=>{
 const records=new MockRepository(undefined,[]),role=await records.create('business-roles',{name:'Reviewer',description:'Synthetic role',status:'enabled',fields:{version:'1'}}),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Receive → Review','resource-lifecycle'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'resource-confirm');
 const resource=(await service.resources(conversation,'business_role')).candidates[0];let revision=2;
 for(const requirement of proposal.proposed.requirements)revision=(await service.bind(conversation,revision,requirement.id,resource)).revision;
 const frozen=await service.freeze(conversation,revision),before=await records.get('businesses',conversation.business_id);
 await records.update({...role,status:'disabled'});
 expect(await service.resources(conversation,'business_role')).toMatchObject({state:'missing_dependency',candidates:[]});
 expect(await service.readiness(conversation)).toMatchObject({test_ready:false,production_ready:false});
 await expect(service.freeze(conversation,revision)).rejects.toMatchObject({code:'conflict'});
 await expect(service.bind(conversation,revision,proposal.proposed.requirements[0].id,resource)).rejects.toMatchObject({code:'conflict'});
 expect(await records.get('businesses',before.id)).toEqual(before);
 expect(await records.get('revisions',frozen.id)).toMatchObject({status:'Frozen'});
});

it('freezes an exact ready preview snapshot separately from the mutable Draft and never claims publication or production readiness',async()=>{
 const records=new MockRepository(undefined,[]);await records.create('business-roles',{name:'Reviewer',description:'Synthetic role',status:'enabled',fields:{version:'1'}});
 const repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start),accepted=await service.send(conversation,1,'Receive → Review','freeze-input'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'freeze-confirm');
 await expect(service.freeze(conversation,2)).rejects.toMatchObject({code:'conflict'});
 const resource=(await service.resources(conversation,'business_role')).candidates[0];let revision=2;
 for(const requirement of proposal.proposed.requirements)revision=(await service.bind(conversation,revision,requirement.id,resource)).revision;
 const before=await records.get('businesses',conversation.business_id),version=await service.freeze(conversation,revision);
 expect(version).toMatchObject({business_id:before.id,revision:4,status:'Frozen',readiness:{test_ready:true,production_ready:false,evidence_origin:'synthetic'},actor_id:owner});
 expect(version.integrity_hash).toMatch(/^[a-f0-9]{64}$/);
 expect(await records.get('revisions',version.id)).toMatchObject({status:'Frozen',source:'mock',fields:{target:before.id,revision:4,production_ready:false}});
 expect(await service.freeze(conversation,revision)).toEqual(version);
 expect(await records.get('businesses',before.id)).toEqual(before);
});

it('keeps preview role candidates separate from confirmed exact-version bindings and computes current readiness from shared facts',async()=>{
 const records=new MockRepository(undefined,[]),role=await records.create('business-roles',{name:'Process reviewer',description:'Synthetic existing role',status:'enabled',fields:{version:'1'}});
 const repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Receive → Review','bindings-input'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'bindings-confirm');
 const candidates=await service.resources(conversation,'business_role','reviewer');
 expect(candidates).toMatchObject({state:'candidate',resource:null,candidates:[{id:role.id,version:'1',evidence_origin:'synthetic'}]});
 const before=await service.readiness(conversation);
 expect(before).toMatchObject({design_ready:true,test_ready:false,production_ready:false,evidence_origin:'synthetic'});
 expect(before.facts.find(fact=>fact.key==='workflow')?.state).toBe('Confirmed');
 let revision=2;
 for(const requirement of proposal.proposed.requirements){const bound=await service.bind(conversation,revision,requirement.id,candidates.candidates[0]);revision=bound.revision;expect(bound.blueprint.requirements.find(need=>need.id===requirement.id)?.confirmed).toBe(true);}
 expect(await service.readiness(conversation)).toMatchObject({design_ready:true,test_ready:true,production_ready:false,evidence_origin:'synthetic'});
 expect(await records.get('business-roles',role.id)).toEqual(role);
 const draft=await records.get('businesses',conversation.business_id);
 expect(draft).toMatchObject({revision:4,status:'Draft',fields:{tests_passed:false,production_approved:false}});
 expect(JSON.parse(String(draft.fields.blueprint)).nodes.every((node:{roleRef:string;roleConfirmed:boolean})=>node.roleRef===role.id&&node.roleConfirmed)).toBe(true);
});

it('rejects a pending preview proposal without editing the Draft and retains it when a new turn requests a revision',async()=>{
 const records=new MockRepository(undefined,[]),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start),before=await records.get('businesses',conversation.business_id);
 const accepted=await service.send(conversation,1,'Receive → Review','first-proposal'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 expect(await service.reject(conversation,generated,proposal,1)).toMatchObject({id:proposal.id,status:'rejected'});
 expect(await records.get('businesses',before.id)).toEqual(before);
 const revisedInput=await service.send(conversation,1,'Receive → Review → Notify','revised-proposal'),revisedTurn=await repository.runPending(conversation,revisedInput.id),revised=await service.proposal(conversation,revisedTurn);
 expect(revised.id).not.toBe(proposal.id);
 expect(revised.status).toBe('pending');
 expect(revised.proposed.workflow?.nodes.filter(node=>node.kind==='human_task').map(node=>node.name)).toEqual(['Receive','Review','Notify']);
 expect(await service.proposal(conversation,generated)).toMatchObject({id:proposal.id,status:'rejected'});
 expect(await records.get('businesses',before.id)).toEqual(before);
});

it.each(['model timeout secret','provider credential secret'])('retains a terminal preview failure without exposing %s or automatically retrying',async diagnostic=>{
 const records=new MockRepository(undefined,[]),repository=new AnalystMockRepository(records,owner,{generate:async()=>{throw new Error(diagnostic);}}),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const before=await records.get('businesses',conversation.business_id),accepted=await service.send(conversation,1,'Generate safely','failure-input');
 await expect(repository.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'network',message:'业务分析生成失败（错误码：analyst_generation_failed）'});
 const failed=await service.turn(conversation,accepted.id);
 expect(failed).toMatchObject({status:'failed',revision:3,proposal_id:null,result_hash:null});
 expect(failed.job?.context.message.text).toBe('Generate safely');
 expect(JSON.stringify(failed)).not.toContain(diagnostic);
 expect((await service.messages(conversation)).map(message=>message.text)).toEqual(['Generate safely']);
 expect(await records.get('businesses',before.id)).toEqual(before);
 await expect(repository.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'conflict'});
});

it('archives a preview Analyst conversation without reversing its confirmed shared Draft or retained proposal and messages',async()=>{
 const records=new MockRepository(undefined,[]),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'Receive → Review','archive-input'),generated=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'archive-confirm');
 const before=await records.get('businesses',conversation.business_id),history=await service.messages(conversation);
 const archived=await service.archive(conversation);
 expect(archived).toMatchObject({id:conversation.id,status:'archived',revision:2,request:conversation.request});
 expect(await service.get(conversation.id)).toEqual(archived);
 expect(await service.messages(archived)).toEqual(history);
 expect(await service.proposal(archived,generated)).toMatchObject({status:'confirmed'});
 expect(await records.get('businesses',before.id)).toEqual(before);
 await expect(service.send(archived,before.revision,'New input','after-archive')).rejects.toMatchObject({code:'conflict'});
});

it('lets explicit preview cancellation win over a late generator without erasing the accepted input or changing the Draft',async()=>{
 const records=new MockRepository(undefined,[]);let entered:()=>void=()=>undefined,release:()=>void=()=>undefined;
 const started=new Promise<void>(resolve=>{entered=resolve;});
 const repository=new AnalystMockRepository(records,owner,{generate:async()=>{entered();return new Promise(resolve=>{release=()=>resolve({kind:'questions',questions:['A late question']});});}});
 const service=new AnalystWorkspaceService(repository),conversation=await service.start(start),before=await records.get('businesses',conversation.business_id);
 const accepted=await service.send(conversation,1,'Cancel this pending generation','cancel-input'),running=repository.runPending(conversation,accepted.id);await started;
 const generating=await service.turn(conversation,accepted.id);
 expect(generating.status).toBe('generating');
 const cancelled=await service.cancel(conversation,generating);
 expect(cancelled).toMatchObject({status:'cancelled',revision:3,job:generating.job});
 release();await expect(running).rejects.toMatchObject({code:'conflict'});
 expect(await service.turn(conversation,accepted.id)).toEqual(cancelled);
 expect((await service.messages(conversation)).map(message=>message.role)).toEqual(['user']);
 expect(await records.get('businesses',before.id)).toEqual(before);
});

it('turns explicit preview process steps into an unconfirmed workflow proposal and projects them into the shared Draft only after acceptance',async()=>{
 const records=new MockRepository(undefined,[]),work:(()=>Promise<void>)[]=[];
 const platform=new PlatformService(records,new HttpRepository('/api'),'hybrid');
 const service=createAnalystWorkspace(platform,{ownerId:owner,schedule:job=>{work.push(job);}}),conversation=await service.start(start);
 const accepted=await service.send(conversation,1,'登记 → 复核 → 完成','workflow-input');await work[0]();
 const generated=await service.turn(conversation,accepted.id),proposal=await service.proposal(conversation,generated);
 expect(proposal.status).toBe('pending');
 expect(proposal.proposed.workflow?.nodes.filter(node=>node.kind==='human_task').map(node=>node.name)).toEqual(['登记','复核','完成']);
 expect(proposal.proposed.requirements).toHaveLength(3);
 expect(proposal.proposed.bindings).toEqual([]);
 expect(await records.get('businesses',conversation.business_id)).toMatchObject({revision:1,fields:{workflow:''}});
 await service.confirm(conversation,generated,proposal,1,'workflow-confirm');
 const confirmed=await records.get('businesses',conversation.business_id);
 expect(confirmed).toMatchObject({revision:2,status:'Draft',fields:{workflow:'登记 → 复核 → 完成',tests_passed:false,production_approved:false}});
 expect(JSON.parse(String(confirmed.fields.blueprint))).toMatchObject({nodes:[{name:'登记',roleConfirmed:false},{name:'复核',roleConfirmed:false},{name:'完成',roleConfirmed:false}]});
});

it('retains a preview Analyst input and shared Business Draft across reload without implicitly confirming a proposal',async()=>{
 const persisted=storage(),records=new MockRepository(persisted,[]);
 const service=new AnalystWorkspaceService(new AnalystMockRepository(records,owner));
 const conversation=await service.start(start);
 const draft=await records.get('businesses',conversation.business_id);
 expect(draft).toMatchObject({name:'Independent review',description:start.goal,status:'Draft',revision:1,source:'mock',fields:{tests_passed:false,production_approved:false}});
 const accepted=await service.send(conversation,draft.revision,'Which facts are still missing?','input-one');
 expect(accepted).toMatchObject({status:'accepted',revision:1,job:null,proposal_id:null,result_hash:null,owner_id:owner,business_id:draft.id});
 expect(await records.get('businesses',draft.id)).toEqual(draft);
 const reloadedRecords=new MockRepository(persisted,[]);
 const reloaded=new AnalystWorkspaceService(new AnalystMockRepository(reloadedRecords,owner));
 expect(await reloaded.get(conversation.id)).toEqual(conversation);
 expect(await reloaded.turn(conversation,accepted.id)).toEqual(accepted);
 expect(await reloaded.messages(conversation)).toEqual([expect.objectContaining({role:'user',text:'Which facts are still missing?',turn_id:accepted.id,owner_id:owner})]);
 expect(await reloadedRecords.get('businesses',draft.id)).toEqual(draft);
});

it('keeps a generated proposal pending until explicit confirmation atomically revises the shared Business Draft',async()=>{
 const records=new MockRepository(undefined,[]);
 const repository=new AnalystMockRepository(records,owner,{generate:async()=>({kind:'proposal',interview:{statement:'Please review this clarified purpose',operations:[{kind:'set_metadata',value:{name:start.name,purpose:'A purpose explicitly accepted by the Human'}}]}})});
 const service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const before=await records.get('businesses',conversation.business_id),accepted=await service.send(conversation,before.revision,'Clarify the purpose','proposal-input');
 const completed=await repository.runPending(conversation,accepted.id),proposal=await service.proposal(conversation,completed);
 expect(proposal).toMatchObject({status:'pending',base_revision:1,proposed:{metadata:{purpose:'A purpose explicitly accepted by the Human'}}});
 expect(await records.get('businesses',before.id)).toEqual(before);
 const confirmation=await service.confirm(conversation,completed,proposal,before.revision,'confirm-one');
 expect(confirmation).toMatchObject({proposal_id:proposal.id,business_revision:2,actor_id:owner});
 const confirmed=await records.get('businesses',before.id);
 expect(confirmed).toMatchObject({id:before.id,status:'Draft',revision:2,source:'mock',description:'A purpose explicitly accepted by the Human',fields:{tests_passed:false,production_approved:false}});
 expect(await service.proposal(conversation,completed)).toMatchObject({id:proposal.id,status:'confirmed'});
 expect((await service.messages(conversation)).map(message=>message.role)).toEqual(['user','assistant']);
});

it('runs synthetic generation separately from accepted input and retains clarification history without changing the shared Draft',async()=>{
 const records=new MockRepository(undefined,[]);
 const repository=new AnalystMockRepository(records,owner,{generate:async job=>{
  expect(job.context.message.text).toBe('Please clarify the next step');
  expect(job.context.authoritative_draft.metadata.purpose).toBe(start.goal);
  return {kind:'questions',questions:['Who confirms the final outcome?']};
 }});
 const service=new AnalystWorkspaceService(repository),conversation=await service.start(start);
 const before=await records.get('businesses',conversation.business_id);
 const accepted=await service.send(conversation,before.revision,'Please clarify the next step','clarify-one');
 expect(accepted.status).toBe('accepted');
 const completed=await repository.runPending(conversation,accepted.id);
 expect(completed).toMatchObject({status:'questions',revision:3,proposal_id:null,questions:['Who confirms the final outcome?']});
 expect(completed.job?.context.conversation_history).toEqual([expect.objectContaining({role:'user',text:'Please clarify the next step'})]);
 expect((await service.messages(conversation)).map(message=>({role:message.role,text:message.text}))).toEqual([{role:'user',text:'Please clarify the next step'},{role:'assistant',text:'Who confirms the final outcome?'}]);
 expect(await records.get('businesses',conversation.business_id)).toEqual(before);
 await expect(repository.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'conflict'});
});

it('rejects even structurally valid Provider receipts restored through preview persistence',async()=>{
 const persisted=storage(),records=new MockRepository(persisted,[]),repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),conversation=await service.start(start),accepted=await service.send(conversation,1,'Synthetic source isolation','source-isolation');
 const message=(await service.messages(conversation))[0],business=await records.get('businesses',conversation.business_id);
 const context={schema_version:'provider-analyst-context/1',pool_kind:'platform_ai',task:'business_modeling',business_id:conversation.business_id,business_revision:1,authoritative_draft:JSON.parse(String(business.fields.s2_blueprint)),message,conversation_history:[message]};
 const job={id:crypto.randomUUID(),turn_id:accepted.id,context_hash:'c'.repeat(64),provider_admission_id:crypto.randomUUID(),context,context_canonical:JSON.stringify(context)};
 const response={kind:'questions',questions:['Forged preview receipt?']},result={job_id:job.id,turn_id:accepted.id,context_hash:job.context_hash,response,receipt:{claim_id:job.id,evidence_kind:'real_provider'},output_canonical:JSON.stringify({output:response})};
 const forged={...accepted,status:'questions',revision:3,execution_kind:'provider_execution',job,evidence_kind:'real_provider',questions:response.questions,result_hash:'d'.repeat(64),provider_result:result,provider_result_canonical:JSON.stringify(result)};
 const {decodeAnalystTurn}=await import('./analyst-api');
 expect(decodeAnalystTurn(forged,conversation).evidence_kind).toBe('real_provider');
 const stored=await records.get('messages',accepted.id);
 await records.update({...stored,fields:{...stored.fields,analyst_payload:JSON.stringify(forged)}});
 const reloaded=new AnalystMockRepository(new MockRepository(persisted,[]),owner);
 await expect(reloaded.turn(conversation,accepted.id)).rejects.toMatchObject({code:'validation'});
 await expect(reloaded.runPending(conversation,accepted.id)).rejects.toMatchObject({code:'validation'});
 expect(await records.get('businesses',conversation.business_id)).toEqual(business);
});

it('discovers retained conversations only for the exact Business and preview owner without starting a new draft',async()=>{
 const port=storage(),records=new MockRepository(port,[]),repository=new AnalystMockRepository(records,owner);
 const first=await repository.start(start),other=await repository.start({...start,idempotency_key:'another-business'});
 expect(await repository.list(first.business_id)).toEqual([first]);
 const restored=new AnalystMockRepository(new MockRepository(port,[]),owner);
 expect(await restored.list(other.business_id)).toEqual([other]);
 const foreign=new AnalystMockRepository(records,'a5100000-0000-4000-8000-000000000031');
 await expect(foreign.list(first.business_id)).rejects.toThrow();
 expect(await records.list('businesses')).toHaveLength(2);
});
