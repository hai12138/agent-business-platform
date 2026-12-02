import { expect, it } from 'vitest';
import { decodeBlueprint, realBlueprint } from './business-api';
import { HttpRepository } from './http';

const businessId='b4100000-0000-4000-8000-000000000001';
const roleId='b4100000-0000-4000-8000-000000000004';
const reference={resource_id:roleId,version:'7'};

function receipt(version:'3'|'4') {
 return {
  id:businessId,draft_id:'b4100000-0000-4000-8000-000000000002',owner_id:'b4100000-0000-4000-8000-000000000003',
  revision:1,created_at:'2026-09-28T00:00:00Z',updated_at:'2026-09-28T00:00:00Z',
  blueprint:{
   schema_version:version,metadata:{name:'Independent modeling',purpose:'Retain declared constraints, not execution grants'},
   workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],
   configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],
   runtime_definition:{human_tasks:[],status_mappings:[]},
   capabilities:[{
    id:'b4100000-0000-4000-8000-000000000005',version:'1',name:'Read current facts',kind:'Query',
    input_fields:[],output_fields:[],semantics:'Read the explicitly selected business',side_effects:'None',
    intent:'sync',capability_requirement_ids:[],
    ...(version==='4'?{authorization_requirement:{resource_type:'business_capability',action:'query',any_of_roles:[reference],scope:'self_owned',resource_ids:[]}}:{authorization:reference}),
   }],
  },
 };
}

it.each(['3','4'] as const)('reads exact v%s snapshots through the public repository without upgrading them or granting readiness',async version=>{
 const wire=receipt(version);
 const repository=new HttpRepository('/api',async()=>Response.json(wire));
 const record=await repository.businesses.get(businessId);
 expect(realBlueprint(record)).toEqual(wire.blueprint);
 expect(record).toMatchObject({id:businessId,source:'api',status:'Draft',revision:1,fields:{tests_passed:false,production_approved:false}});
 expect(realBlueprint(record).permission_policies).toEqual([]);
});

it.each(['legacy requirement','two authorization declarations','unknown scope','mismatched action'])('rejects %s at the public repository boundary',async invalid=>{
 const wire=receipt('4');
 const capability=wire.blueprint.capabilities[0];
 if(!('authorization_requirement' in capability))throw new Error('Fixture requires an explicit v4 requirement');
 const requirement=capability.authorization_requirement;
 if(invalid==='legacy requirement')wire.blueprint.schema_version='3';
 if(invalid==='two authorization declarations')Object.assign(capability,{authorization:reference});
 if(invalid==='unknown scope')requirement.scope='new_implicit_scope';
 if(invalid==='mismatched action')requirement.action='action';
 const repository=new HttpRepository('/api',async()=>Response.json(wire));
 await expect(repository.businesses.get(businessId)).rejects.toMatchObject({code:'validation'});
});

it.each([
 'missing authorization','unknown declaration field','unknown requirement field','wrong resource type',
 'duplicate required role','invalid role reference','empty role version',
 'explicit scope without resources','implicit scope with resources','invalid resource ID',
 'Query workflow operation','Action without workflow operation','unknown workflow operation','duplicate capability identity',
])('rejects the closed v4 declaration violation: %s',async invalid=>{
 const wire=receipt('4'),capability=wire.blueprint.capabilities[0];
 if(!('authorization_requirement' in capability))throw new Error('Fixture requires an explicit v4 requirement');
 const requirement=capability.authorization_requirement;
 if(invalid==='missing authorization')Reflect.deleteProperty(capability,'authorization_requirement');
 if(invalid==='unknown declaration field')Object.assign(capability,{granted:true});
 if(invalid==='unknown requirement field')Object.assign(requirement,{effect:'allow'});
 if(invalid==='wrong resource type')requirement.resource_type='platform_role';
  if(invalid==='duplicate required role')requirement.any_of_roles=[reference,{...reference,version:'8'}];
 if(invalid==='invalid role reference')requirement.any_of_roles=[{resource_id:'external-role-name',version:'7'}];
 if(invalid==='empty role version')requirement.any_of_roles=[{resource_id:roleId,version:''}];
 if(invalid==='explicit scope without resources')requirement.scope='explicit_resources';
 if(invalid==='implicit scope with resources')Object.assign(requirement,{resource_ids:[businessId]});
 if(invalid==='invalid resource ID')Object.assign(requirement,{scope:'explicit_resources',resource_ids:['external-business']});
 if(invalid==='Query workflow operation')Object.assign(requirement,{workflow_operation:'start'});
 if(invalid==='Action without workflow operation'){capability.kind='Action';requirement.action='action';}
 if(invalid==='unknown workflow operation'){capability.kind='Action';Object.assign(requirement,{action:'action',workflow_operation:'escalate_and_grant'});}
 if(invalid==='duplicate capability identity')wire.blueprint.capabilities.push(structuredClone(capability));
 const repository=new HttpRepository('/api',async()=>Response.json(wire));
 await expect(repository.businesses.get(businessId)).rejects.toMatchObject({code:'validation'});
});

it.each(['v2 runtime extension','non-list capability nodes','undeclared capability node','orphan declaration'])('rejects %s without accepting a different runtime graph',async invalid=>{
 const wire=receipt('3');
 if(invalid==='v2 runtime extension')Object.assign(wire.blueprint,{schema_version:'2',runtime_definition:{human_tasks:[],status_mappings:[],capability_nodes:[]}});
 if(invalid==='non-list capability nodes')Object.assign(wire.blueprint.runtime_definition,{capability_nodes:{}});
 if(invalid==='undeclared capability node')Object.assign(wire.blueprint,{workflow:{id:businessId,revision:1,bpmn_xml:'<definitions/>',nodes:[{id:'lookup',name:'Read',kind:'capability'}]}});
 if(invalid==='orphan declaration')Object.assign(wire.blueprint.runtime_definition,{capability_nodes:[{node_id:'lookup'}]});
 const repository=new HttpRepository('/api',async()=>Response.json(wire));
 await expect(repository.businesses.get(businessId)).rejects.toMatchObject({code:'validation'});
});

it.each(['legacy reference','explicit resources','Action start'])('preserves the valid v4 %s declaration as an ungranted definition',async shape=>{
 const wire=receipt('4'),capability=wire.blueprint.capabilities[0];
 if(!('authorization_requirement' in capability))throw new Error('Fixture requires an explicit v4 requirement');
 const requirement=capability.authorization_requirement;
 if(shape==='legacy reference'){Reflect.deleteProperty(capability,'authorization_requirement');Object.assign(capability,{authorization:reference});}
 if(shape==='explicit resources')Object.assign(requirement,{scope:'explicit_resources',resource_ids:[businessId]});
 if(shape==='Action start'){capability.kind='Action';Object.assign(requirement,{action:'action',workflow_operation:'start'});}
 const repository=new HttpRepository('/api',async()=>Response.json(wire));
 const record=await repository.businesses.get(businessId);
 expect(realBlueprint(record)).toEqual(wire.blueprint);
 expect(record.fields.production_approved).toBe(false);
});
it('accepts a v4 requirement without roles or subjects as default rules',()=>{
 const wire=receipt('4'),capability=wire.blueprint.capabilities[0];
 if(!('authorization_requirement' in capability))throw new Error('Fixture requires an explicit v4 requirement');
 capability.authorization_requirement.any_of_roles=[];
 expect(()=>decodeBlueprint(wire.blueprint)).not.toThrow();
});
it('accepts a default-rules requirement as the server serializes it, without the empty role list',()=>{
 const wire=receipt('4'),capability=wire.blueprint.capabilities[0];
 if(!('authorization_requirement' in capability))throw new Error('Fixture requires an explicit v4 requirement');
 const requirement=capability.authorization_requirement as unknown as Record<string,unknown>;
 delete requirement.any_of_roles;delete requirement.any_of_subjects;
 expect(()=>decodeBlueprint(wire.blueprint)).not.toThrow();
});
