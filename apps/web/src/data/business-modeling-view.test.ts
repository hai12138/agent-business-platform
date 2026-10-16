import {expect,it} from 'vitest';
import {adaptBusiness,decodeBlueprint} from './business-api';
import type {BusinessBlueprint,BusinessVersion} from './business-modeling-contract';
import {describeDefinition,reviewDefinitionDiff,versionRecord} from './business-modeling-view';

const id=(n:number)=>'a2d00000-0000-4000-8000-'+String(n).padStart(12,'0');
const ref={resource_id:id(2),version:'original-v1'};
const blueprint:Extract<BusinessBlueprint,{schema_version:'5'}>={
 schema_version:'5',metadata:{name:'投影业务（虚构）',purpose:'保留原始定义（虚构）'},workflow:null,
 fields:[{id:id(3),name:'金额（虚构）',code:'original_code',field_type:'decimal',required:false,validation:{minimum:0,maximum:null,min_length:null,max_length:null,choices:[]},classification:'Sensitive',source:{kind:'PlatformOwned',source:null,external_key:null,sync_direction:null},egress_policy:null}],
 ui_fields:[],rules:[{id:id(4),name:'规则（虚构）',group:'original_group',revision:1,match:'all',conditions:[],decision:'notification'}],statuses:[],transitions:[],
 requirements:[{id:id(5),kind:'enterprise_capability',description:'资源需求（虚构）',source_node_id:null,origin:'business_interview',mandatory:true,confirmed:false}],bindings:[],
 configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],
 capabilities:[{id:id(6),version:'capability-v1',name:'查询（虚构）',kind:'Query',input_fields:[],output_fields:[],semantics:'查询说明（虚构）',side_effects:'无（虚构）',intent:'sync',capability_requirement_ids:[],authorization_requirement:{resource_type:'business_capability',action:'query',any_of_roles:[ref],scope:'all',resource_ids:[]}}],
 runtime_definition:{human_tasks:[],status_mappings:[]},
 plugin_runtime:{bindings:[{id:id(7),manifest:{resource_id:id(8),version:'1'},mechanism:'notification',service_identity:ref,calendar:ref,channel:ref,parameters:[{name:'enabled',value:false},{name:'limit',value:0},{name:'message',value:'  原始消息（虚构）\n🙂  '},{name:'destination',value:ref,resource_kind:'channel'}]}]},
};

it('localizes definition labels without rewriting raw identities, JSON, rule decisions or schemas',()=>{
 const original=structuredClone(blueprint),serialized=JSON.stringify(blueprint),shown=describeDefinition(blueprint);
 expect(shown.fields).toBe('金额（虚构） / 小数 / 敏感');
 expect(shown.requirements).toBe('资源需求（虚构） / 企业能力');
 expect(shown.capabilities).toBe('查询（虚构） / 查询 / capability-v1');
 expect(shown.rules).toBe('规则（虚构） → notification');
 expect(shown.configuration).toContain('服务时限 / 日历：无');
 for(const text of ['机制：通知','清单：'+id(8)+' @ "1"','服务身份：'+ref.resource_id+' @ "original-v1"','日历：'+ref.resource_id+' @ "original-v1"','enabled / 布尔值 = false','limit / 数字 = 0','destination / 渠道 = '+JSON.stringify(ref),'message / 文本 = "  原始消息（虚构）\\n🙂  "'])expect(shown.plugin_runtime).toContain(text);
 expect(shown.runtime_definition).toBe(JSON.stringify(blueprint.runtime_definition,null,2));
 expect(Object.keys(shown)).toEqual(['schema_version','plugin_runtime','runtime_definition','metadata','workflow','fields','ui_fields','rules','statuses','transitions','requirements','bindings','configuration','capabilities','permission_policies']);
 expect(blueprint).toEqual(original);expect(JSON.stringify(blueprint)).toBe(serialized);expect(decodeBlueprint(blueprint)).toEqual(original);
});

it('retains raw changed sections even when translated projections have identical display text',()=>{
 const before=structuredClone(blueprint),after=structuredClone(blueprint);after.fields[0].code='replacement_code';
 const original=structuredClone(after),review=reviewDefinitionDiff(before,after,[]);
 expect(review.reviewable).toBe(true);expect(review.sections).toEqual(['fields']);
 expect(review.previous.fields).toBe('金额（虚构） / 小数 / 敏感');expect(review.next.fields).toBe(review.previous.fields);
 expect(after.fields[0].code).toBe('replacement_code');expect(after).toEqual(original);expect(before).toEqual(blueprint);
 expect(reviewDefinitionDiff(before,after,['future_policy']).reviewable).toBe(false);
});

it.each(['toString','__proto__','constructor','future_type'])('preserves unknown and prototype values %s in every projected definition category',unknown=>{
 const value=structuredClone(blueprint);
 Object.assign(value.fields[0],{field_type:unknown,classification:unknown});
 Object.assign(value.requirements[0],{kind:unknown});Object.assign(value.capabilities[0],{kind:unknown});
 Object.assign(value.plugin_runtime.bindings[0],{mechanism:unknown});
 Object.assign(value.plugin_runtime.bindings[0].parameters[3],{resource_kind:unknown});
 const original=structuredClone(value),shown=describeDefinition(value);
 expect(shown.fields).toBe('金额（虚构） / '+unknown+' / '+unknown);
 expect(shown.requirements).toBe('资源需求（虚构） / '+unknown);expect(shown.capabilities).toBe('查询（虚构） / '+unknown+' / capability-v1');
 expect(shown.plugin_runtime).toContain('机制：'+unknown);expect(shown.plugin_runtime).toContain('destination / '+unknown+' = '+JSON.stringify(ref));
 expect(value).toEqual(original);
});

it('retains original version labels, frozen identity and serialized definition in the record projection',()=>{
 const current=adaptBusiness({id:id(1),draft_id:id(9),owner_id:id(10),revision:3,blueprint,created_at:'2026-10-17T00:00:00Z',updated_at:'2026-10-17T00:00:00Z'});
 const version:BusinessVersion={id:id(11),business_id:current.id,revision:2,blueprint,dependencies:[],readiness:{facts:[],design_ready:true,test_ready:true,production_ready:false,evidence_origin:'authoritative'},actor_id:id(10),trace_id:id(12),frozen_at:'2026-10-17T00:00:00Z',integrity_hash:'a'.repeat(64),status:'Frozen'};
 const original=structuredClone({current,version}),projection=versionRecord(current,version);
 expect(current.fields.version).toBe('Draft · r3');expect(projection.fields.version).toBe('Frozen · r2');
 expect(projection.status).toBe('Frozen');expect(projection.id).toBe(version.id);expect(projection.fields.business_id).toBe(current.id);expect(projection.fields.integrity_hash).toBe(version.integrity_hash);
 expect(projection.fields.s2_blueprint).toBe(JSON.stringify(blueprint));expect({current,version}).toEqual(original);
});
