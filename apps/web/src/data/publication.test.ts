import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { BusinessWorkspaceService } from './business-workspace';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
async function ready(s:PlatformService){
  const workspace=new BusinessWorkspaceService(s);const original=await s.get('businesses','biz1-draft');const blueprint=workspace.blueprint(original);
  blueprint.nodes.forEach(node=>{node.roleRef='br1';node.roleConfirmed=true;});blueprint.extraDependencies=[];blueprint.requiredKnowledge=[];
  return s.save({...original,fields:{...original.fields,blueprint:JSON.stringify(blueprint),tests_passed:true,production_approved:true,readiness:'Ready'}});
}
it('publishes only explicitly declared business contracts with exact immutable provenance',async()=>{
  const s=setup();const business=await ready(s);
  const contract=await s.create('capabilities',{name:'业务对外查询',description:'',status:'Draft',fields:{scope:'business',business:business.id,kind:'Query',code:'business.query',version:'1.1.0-draft',input:'requestId',output:'businessStatus',permission:'本人或授权范围',precondition:'实例属于当前业务',execution_binding:'cap-supplier',contract_confirmed:true},links:[business.id,'cap-supplier']});
  const before=(await s.list('capabilities')).length;const published=await s.publish(business);const exposed=await s.get('capabilities',contract.id);
  expect(published.status).toBe('Published');expect(exposed.status).toBe('Published');expect(exposed.fields.business_version).toBe(published.fields.version);expect(exposed.fields.source_revision).toBe(published.revision);
  expect((await s.list('capabilities')).length).toBe(before);expect((await s.get('capabilities','cap-supplier')).status).toBe('Published');
});
it('cannot forge readiness, bypass the business publication source or create already-published records',async()=>{
  const s=setup();const business=await s.get('businesses','biz1-draft');
  await expect(s.publish({...business,fields:{...business.fields,readiness:'Ready',tests_passed:true,production_approved:true}})).rejects.toThrow();
  const cap=await s.create('capabilities',{name:'未发布来源',description:'',status:'Draft',fields:{scope:'business',business:business.id,provider:'ds1',input:'id',output:'value'}});
  await expect(s.publish(cap)).rejects.toThrow('业务能力只能随所属业务明确发布');
  await expect(s.create('agents',{name:'绕过发布',description:'',status:'Published',fields:{}})).rejects.toThrow('发布');
  expect((await s.get('businesses',business.id)).status).toBe('Draft');expect((await s.get('capabilities',cap.id)).status).toBe('Draft');
});
it('blocks a ready business without an explicit contract, and revision drafts invalidate readiness evidence',async()=>{
  const s=setup();const business=await ready(s);
  for(const cap of (await s.list('capabilities')).filter(row=>row.fields.business===business.id))await s.mock.remove(cap);
  await expect(s.publish(business)).rejects.toThrow('契约');expect((await s.get('businesses',business.id)).status).toBe('Draft');
  const revision=await s.revise(await s.get('businesses','biz1'));
  expect(revision.fields.tests_passed).toBe(false);expect(revision.fields.production_approved).toBe(false);
});

it('explains unavailable publication without changing authority or invoking an API',async()=>{
 const {publishBusiness}=await import('./publication');const s=setup();const record=await s.get('businesses','biz1-draft');const api=new PlatformService(s.mock,s.http,'api');
 await expect(publishBusiness(record,api)).rejects.toMatchObject({code:'unsupported',message:'业务发布尚无 API 契约'});expect(await s.get('businesses',record.id)).toEqual(record);
});
