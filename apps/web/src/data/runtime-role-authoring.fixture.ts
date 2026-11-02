import {fixture as capabilityFixture,id} from './business-capability-authoring.fixture';
import {adaptBusiness,realBlueprint} from './business-api';
import type {RecordModel} from './contracts';
import type {BusinessBlueprint} from './business-modeling-contract';
import type {RuntimeRoleInput} from './runtime-role-authoring';
export {id};
export function fixture(){
 const original=capabilityFixture(),blueprint=structuredClone(original.blueprint);
 blueprint.runtime_definition.human_tasks[0].assignment.scope!.organization_unit_ids=[id(17)];
 blueprint.runtime_definition.human_tasks[0].actions.push({action:'transfer',actor:'assignee',outcome:null,target_node_id:null,confirmation:true,target_scope:{role_ids:[id(2)],organization_unit_ids:[id(18)]}});
 const other=structuredClone(blueprint.runtime_definition.human_tasks[0]);other.node_id='other';blueprint.runtime_definition.human_tasks.push(other);blueprint.workflow!.nodes.push({...blueprint.workflow!.nodes[0],id:'other',name:'另一节点'});
 const record:RecordModel={...original.record,fields:{...original.record.fields,s2_blueprint:JSON.stringify(blueprint)}};
 const roles=[...original.roles,{...original.roles[0],id:id(16),name:'新的已有角色'}];
 const input:RuntimeRoleInput={nodeId:'handle',scopes:[{key:'assignment',roleIds:[id(16)]},{key:'action:transfer',roleIds:[id(16)]}]};
 const history:RecordModel[]=Array.from({length:record.revision},(_,i)=>({id:record.id+':'+(i+1),module:'revisions',source:'api',name:'修订',description:'',status:'Confirmed',revision:i+1,updatedAt:'',links:[record.id],fields:{target:record.id,s2_blueprint:JSON.stringify({...blueprint,workflow:{...blueprint.workflow!,revision:i===3?10:1}})}}));
 const revision=(value:RecordModel):RecordModel=>({...history[0],id:value.id+':'+value.revision,revision:value.revision,fields:{target:value.id,s2_blueprint:JSON.stringify(realBlueprint(value))}});
 const business=(value:BusinessBlueprint,n:number)=>adaptBusiness({id:record.id,draft_id:id(9),owner_id:id(3),revision:n,blueprint:value,created_at:'2026-11-02T00:00:00Z',updated_at:'2026-11-02T00:00:01Z'});
 return {record,blueprint,roles,input,history,revision,business};
}
