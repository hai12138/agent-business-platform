import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { deployAgent,promoteDeployment,runTest } from './operations';
import { publishRelease } from './release';
import type { RecordModel,RepositoryMutation } from './contracts';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));
async function ready(service:PlatformService){const candidate=await deployAgent('agent1',service);for(const test of await service.list('tests'))if(test.fields.agent==='agent1')await runTest(test,false,service);return candidate;}
const confirmation={actorId:'u1',reason:'明确确认同版本候选与渠道影响',confirmed:true};
it.each(['actor','candidate','test','model','role'] as const)('rejects a concurrent %s revision change after preflight was read without writing production facts',async(kind)=>{
 class ConcurrentRepository extends MockRepository{
  concurrentChange:(()=>Promise<unknown>)|undefined;
  override async commit(mutation:RepositoryMutation){const change=this.concurrentChange;this.concurrentChange=undefined;if(change)await change();return super.commit(mutation);}
 }
 const repository=new ConcurrentRepository(),service=new PlatformService(repository,new HttpRepository('/api')),candidate=await ready(service),channel=await service.get('channels','channel1');
 const target=kind==='actor'?await service.get('users','u1'):kind==='candidate'?candidate:kind==='test'?await service.get('tests','test1'):kind==='model'?await service.get('models','model1'):await service.get('business-roles','br1');
 repository.concurrentChange=()=>repository.update({...target,status:kind==='actor'?'disabled':target.status});
 const audit=await service.list('audit');
 await expect(publishRelease(candidate,channel,confirmation,service)).rejects.toMatchObject({code:'conflict'});
 expect(await service.get('channels',channel.id)).toEqual(channel);expect(await service.list('audit')).toEqual(audit);
 expect((await service.list('deployments')).some(row=>row.fields.promoted_from===candidate.id)).toBe(false);
});
it.each(['ungranted','disabled','service','stale-candidate','stale-channel','confirmation','reason','regression','opaque-snapshot','binding','health','model','roles','knowledge','provider','business','agent-version'] as const)('fails closed for %s and leaves the stable route and production facts unchanged',async(kind)=>{
 const service=setup();let candidate=await ready(service);const channel=await service.get('channels','channel1');let input={...confirmation};
 const change=async(module:RecordModel['module'],id:string,fields:RecordModel['fields']={},status?:string)=>{const row=await service.get(module,id);return service.mock.update({...row,status:status??row.status,fields:{...row.fields,...fields}});};
 if(kind==='ungranted')input={...input,actorId:'u2'};
 if(kind==='disabled')await change('users','u1',{},'disabled');
 if(kind==='service')await change('users','u1',{principal_kind:'service'});
 if(kind==='stale-candidate')await change('deployments',candidate.id,{},'已暂停');
 if(kind==='stale-channel')await change('channels',channel.id);
 if(kind==='confirmation')input={...input,confirmed:false};
 if(kind==='reason')input={...input,reason:' '};
 if(kind==='regression')await change('tests','test1',{},'失败');
 if(kind==='opaque-snapshot')candidate=await change('deployments',candidate.id,{snapshot:'legacy-opaque'});
 if(kind==='binding')candidate=await change('deployments',candidate.id,{runtime_binding:'unverified'});
 if(kind==='health')candidate=await change('deployments',candidate.id,{health:'unverified'});
 if(kind==='model')await change('models','model1',{health:'unhealthy'});
 if(kind==='roles')await change('business-roles','br1',{},'disabled');
 if(kind==='knowledge')await change('knowledge','knowledge1',{},'disabled');
 if(kind==='provider')await change('data-sources','ds1',{},'disabled');
 if(kind==='business')await change('businesses','biz1',{},'disabled');
 if(kind==='agent-version')await change('agents','agent1',{version:'1.0.1'});
 const before=await service.list('deployments'),audit=await service.list('audit'),latestChannel=await service.get('channels',channel.id);
 await expect(publishRelease(candidate,channel,input,service)).rejects.toBeInstanceOf(Error);
 expect(await service.list('deployments')).toEqual(before);expect(await service.list('audit')).toEqual(audit);expect(await service.get('channels',channel.id)).toEqual(latestChannel);
});
it('keeps deployment, channel and confirmation receipt unchanged when the single storage write fails',async()=>{
 let saved:string|null=null,fail=false;const storage={getItem:()=>saved,setItem:(_key:string,value:string)=>{if(fail)throw new Error('synthetic storage unavailable');saved=value;}};
 const service=new PlatformService(new MockRepository(storage),new HttpRepository('/api')),candidate=await ready(service),channel=await service.get('channels','channel1');
 const before=await service.list('deployments'),audit=await service.list('audit');fail=true;
 await expect(publishRelease(candidate,channel,confirmation,service)).rejects.toThrow('storage unavailable');
 expect(await service.list('deployments')).toEqual(before);expect(await service.list('audit')).toEqual(audit);expect(await service.get('channels',channel.id)).toEqual(channel);
});
it('does not expose an unconfirmed lower-level promotion bypass',async()=>{
 const service=setup(),candidate=await ready(service);
 await expect(promoteDeployment(candidate,service)).rejects.toMatchObject({code:'permission'});
});
it('requires an explicit independent release.publish grant even for an enabled Human with role management',async()=>{
 const service=setup(),candidate=await ready(service),channel=await service.get('channels','channel1');
 const actor=await service.get('users','u1');await service.save({...actor,fields:{...actor.fields,control_plane_permissions:'["role.manage"]'}});
 await expect(publishRelease(candidate,channel,confirmation,service)).rejects.toMatchObject({code:'permission'});
 expect(await service.get('channels',channel.id)).toEqual(channel);
 expect((await service.list('deployments')).some(row=>row.fields.promoted_from===candidate.id)).toBe(false);
});
it('publishes a new TEST candidate by explicit granted confirmation and atomically records its exact receipt without changing that candidate',async()=>{
  const service=setup(),candidate=await ready(service),channel=await service.get('channels','channel1'),before=await service.get('instances','instance1');
  const result=await publishRelease(candidate,channel,confirmation,service);
  expect(result.deployment.fields.snapshot).toBe(candidate.fields.snapshot);
  expect(result.deployment.fields.version).toBe(candidate.fields.version);
  expect(result.channel.fields.deployment).toBe(result.deployment.id);
  expect(await service.get('deployments',candidate.id)).toEqual(candidate);
  expect(await service.get('instances','instance1')).toEqual(before);
  const receipt=(await service.list('audit')).find(row=>row.name==='release.confirmed'&&row.fields.candidate===candidate.id);
  expect(receipt?.fields).toMatchObject({actor:'u1',candidate_revision:candidate.revision,channel:channel.id,version:'1.0.0',explicit_confirmation:true,evidence_kind:'synthetic-preview'});
  expect(receipt?.fields.snapshot).toBe(candidate.fields.snapshot);
});
