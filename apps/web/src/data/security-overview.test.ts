import { expect,it } from 'vitest';
import type { Module,RecordModel,Scalar } from './contracts';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { securityOverview,organizationMembers,securityUsers,organizationTree,SecurityOverviewQuery } from './security-overview';

const fact=(module:Module,id:string,name:string,status:string,fields:Record<string,Scalar>={}):RecordModel=>({module,id,name,status,fields,description:'Synthetic projection fixture',revision:1,updatedAt:'2026-09-22T00:00:00Z',source:'mock',links:[]});
const facts=[
 fact('users','a','Same name','enabled',{principal_kind:'human',phone:'13800001111',department:'Misleading label'}),
 fact('users','b','Same name','disabled',{principal_kind:'human',phone:'13900002222'}),
 fact('users','s','Service','enabled',{principal_kind:'service'}),
 fact('organizations','org','Company','enabled'),
 fact('units','root','Company','enabled',{organization_id:'org',parent_id:'',code:'ROOT'}),
 fact('units','leaf','Actual department','enabled',{organization_id:'org',parent_id:'root',code:'ACTUAL'}),
 fact('memberships','m1','Member A','active',{platform_user_id:'a',organization_unit_id:'leaf',is_primary:true}),
 fact('memberships','m2','Member B','active',{platform_user_id:'b',organization_unit_id:'leaf',source_system:'directory'}),
 fact('memberships','m3','Old A','inactive',{platform_user_id:'a',organization_unit_id:'root'}),
 fact('memberships','m4','Service history','active',{platform_user_id:'s',organization_unit_id:'leaf'}),
 fact('business-roles','br','Worker','enabled',{member_ids:'["b"]'}),
 fact('platform-roles','pr','Manager','enabled',{member_ids:'["a"]'}),
 fact('providers','provider','Directory','enabled'),
 fact('bindings','binding','A login','active',{platform_user_id:'a',identity_provider_id:'provider',principal_kind:'human'}),
 fact('bindings','duplicate','A second login','active',{platform_user_id:'a',identity_provider_id:'provider',principal_kind:'human'}),
 fact('bindings','pending','Pending login','pending',{identity_provider_id:'provider',principal_kind:'human'}),
 fact('audit','risk','Recorded high risk','success',{risk:'high',event:'identity.bound'}),
 fact('audit','failure','Ordinary failure','failed',{event:'read.failed'}),
];
it('projects stable membership, separate roles and explicit security facts without inferring privileges or writing data',async()=>{
 const service=new PlatformService(new MockRepository(undefined,facts),new HttpRepository());
 const before=await service.list('audit');const view=await securityOverview(service);
 expect(view.metrics).toEqual({users:2,platformRoles:1,businessRoles:1,pendingMappings:1,highRiskAudit:1,organizationMembers:2,departments:1,pendingChanges:null});
 expect(view.identityCounts).toEqual([{id:'provider',name:'Directory',count:1}]);
 expect(view.users.find(row=>row.user.id==='a')).toMatchObject({phone:'138****1111',departments:['Actual department'],platformRoles:['Manager'],businessRoles:[]});
 expect(view.users.find(row=>row.user.id==='b')).toMatchObject({phone:'139****2222',platformRoles:[],businessRoles:['Worker']});
 expect(securityUsers(view,'Actual department','').map(row=>row.user.id)).toEqual(['a','b']);
 expect(await service.list('audit')).toEqual(before);
 expect(await service.list('memberships')).toEqual(facts.filter(row=>row.module==='memberships'));
});

it('projects root descendants with explicit scope and counts unique Human Users while keeping disabled facts visible',async()=>{
 const service=new PlatformService(new MockRepository(undefined,facts),new HttpRepository());const view=await securityOverview(service);
 expect(view.defaultUnitId).toBe('leaf');
 expect(organizationMembers(view,'root','')).toMatchObject({includesDescendants:true,enabled:1,disabled:1,rows:[{user:{id:'a'}},{user:{id:'b'}}]});
 expect(organizationMembers(view,'leaf','Worker').rows.map(row=>row.user.id)).toEqual(['b']);
 expect(organizationTree(view,'ACTUAL').map(row=>[row.unit.id,row.depth,row.memberCount])).toEqual([['root',0,2],['leaf',1,2]]);
 expect(organizationMembers(view,'missing','').rows).toEqual([]);
});

it('does not invent unknown audit, phone verification or pending-change totals, or relabel unrelated imports',async()=>{
 const service=new PlatformService(new MockRepository(undefined,[...facts.filter(row=>row.module!=='audit'),fact('audit','knowledge-import','Knowledge import','pending',{event:'knowledge.import',pending_count:12})]),new HttpRepository());
 const view=await securityOverview(service);
 expect(view.metrics.highRiskAudit).toBeNull();expect(view.metrics.pendingChanges).toBeNull();expect(view.phoneVerified).toBeNull();expect(view.imports).toEqual([]);
 expect(organizationMembers(view,'leaf','').rows.find(row=>row.user.id==='b')?.source).toBe('directory');
});

it('exposes API-only missing contracts as an error without falling back to mock counts',async()=>{
 const service=new PlatformService(new MockRepository(undefined,facts),new HttpRepository(),'api');const query=new SecurityOverviewQuery(service);
 await query.refresh();expect(query.snapshot()).toMatchObject({view:null,loading:false});expect(query.snapshot().error).toContain('API Contract');
});
