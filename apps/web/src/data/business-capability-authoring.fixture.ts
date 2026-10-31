import {adaptBusiness} from './business-api';
import type {BusinessBlueprint,DataField} from './business-modeling-contract';
import type {RecordModel} from './contracts';
import type {CapabilityDraftInput} from './business-capability-authoring';
export const id=(n:number)=>'b0310000-0000-4000-8000-'+String(n).padStart(12,'0');
export function fixture(){
 const field=(n:number):DataField=>({id:id(n),name:'字段 '+n,field_type:'text',required:true,classification:'Public',source:{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null},egress_policy:null,validation:{minimum:null,maximum:null,min_length:null,max_length:null,choices:[]}});
 const blueprint:BusinessBlueprint={schema_version:'4',metadata:{name:'动态业务',purpose:'合成测试'},requirements:[],bindings:[],fields:[field(4),field(5)],ui_fields:[{field_id:id(4),label:'开始字段',section:'main',order:0,visible:true,editable:true},{field_id:id(5),label:'处理字段',section:'main',order:1,visible:true,editable:true,node_ids:['handle']}],rules:[],statuses:[],transitions:[],workflow:{id:id(8),revision:1,bpmn_xml:'synthetic',nodes:[{id:'handle',name:'处理节点',kind:'human_task',role_requirement_id:null,capability_requirement_id:null,permission_policy:null,knowledge_needs:[],role_need:null,capability_need:null}]},configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[],runtime_definition:{human_tasks:[{node_id:'handle',assignment:{mode:'pool',user_ids:[],scope:{role_ids:[id(2)],organization_unit_ids:[]}},actions:[{action:'claim',actor:'candidate',outcome:null,target_node_id:null,confirmation:true},{action:'complete',actor:'assignee',outcome:'done',target_node_id:null,confirmation:true}],forbid_self_approval:false,editable_field_ids:[id(5)]}],status_mappings:[]}};
 const record=adaptBusiness({id:id(1),draft_id:id(9),owner_id:id(3),revision:7,blueprint,created_at:'2026-10-31T00:00:00Z',updated_at:'2026-10-31T00:00:00Z'});
 const roles:RecordModel[]=[{id:id(2),module:'business-roles',source:'api',name:'已有角色',status:'enabled',revision:1,description:'',updatedAt:'',links:[],fields:{version:'2',evidence_origin:'authoritative'}}];
 const input:CapabilityDraftInput={id:id(6),version:'1',name:'明确能力',semantics:'查询当前版本实例',sideEffects:'无业务写入',operation:'instances',nodeId:'',taskAction:'',inputFields:[],outputFields:[],roles:[{resource_id:id(2),version:'2'}],scope:'explicit_resources'};
 return {record,roles,input,blueprint};
}
