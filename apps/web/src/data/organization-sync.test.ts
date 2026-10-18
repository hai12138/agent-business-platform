import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { previewOrganizationImport,commitOrganizationImport } from './organization-import';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository());
it('updates only source-authoritative fields after preview and refuses stale or platform-owned changes',async()=>{
 const service=setup();await commitOrganizationImport(await previewOrganizationImport('code,name,parent_code,external_id\nsync-root,原名称,,hr-root','org1','hr-demo',service),'org1','hr-demo',service);
 const unit=(await service.list('units')).find(row=>row.fields.source_system==='hr-demo')!;
 const csv='code,name,parent_code,external_id\nsync-root,新名称,,hr-root';const plan=await previewOrganizationImport(csv,'org1','hr-demo',service);
 expect(plan[0]).toMatchObject({action:'update',existingId:unit.id,error:''});
 const changed=await service.save({...unit,description:'并发修改应保留'});await commitOrganizationImport(plan,'org1','hr-demo',service);expect(await service.get('units',unit.id)).toEqual(changed);
 await commitOrganizationImport(await previewOrganizationImport(csv,'org1','hr-demo',service),'org1','hr-demo',service);const updated=await service.get('units',unit.id);expect(updated.name).toBe('新名称');
 await service.save({...updated,fields:{...updated.fields,authority_name:'platform'}});const blocked=await previewOrganizationImport(csv.replace('新名称','不允许覆盖'),'org1','hr-demo',service);expect(blocked[0].error).toContain('字段权威');expect(blocked[0].error).toBe('字段权威不属于当前来源：名称 → platform');expect(blocked[0].differences).toEqual([{field:'name',before:'新名称',after:'不允许覆盖',authority:'platform'}]);await commitOrganizationImport(blocked,'org1','hr-demo',service);expect((await service.get('units',unit.id)).name).toBe('新名称');
});
it('previews explicit external removal then disables the same unit without erasing membership or referenced history',async()=>{
 const service=setup();const unit=await service.create('units',{name:'来源节点',description:'Synthetic source-owned node',status:'enabled',fields:{organization_id:'org1',code:'source-child',parent_id:'unit1',source_system:'hr-demo',external_id:'external-child',authority_status:'hr-demo'}});
 const membership=await service.create('memberships',{name:'保留的历史归属',description:'Synthetic membership',status:'active',fields:{platform_user_id:'u1',organization_unit_id:unit.id,membership_type:'employee',is_primary:false}});
 const csv='code,name,parent_code,external_id,operation\nsource-child,来源节点,,external-child,deleted';
 const plan=await previewOrganizationImport(csv,'org1','hr-demo',service);expect(plan[0]).toMatchObject({existingId:unit.id,action:'disable',error:''});expect((await service.get('units',unit.id)).status).toBe('enabled');
 await commitOrganizationImport(plan,'org1','hr-demo',service);expect(await service.get('units',unit.id)).toMatchObject({id:unit.id,status:'disabled'});expect(await service.get('memberships',membership.id)).toEqual(membership);
});
