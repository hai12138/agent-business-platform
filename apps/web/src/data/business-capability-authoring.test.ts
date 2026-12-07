import {describe,expect,it} from 'vitest';
import {realBlueprint} from './business-api';
import {canonicalCapabilityValue,capabilityFields,capabilityInterview,type CapabilityDraftInput} from './business-capability-authoring';
import {fixture,id} from './business-capability-authoring.fixture';
it('creates only a typed capability proposal while preserving the existing Business and all other sections',()=>{
 const f=fixture(),before=structuredClone(f.record),interview=capabilityInterview(f.record,f.input,f.roles),op=interview.operations[0];
 expect(op.kind).toBe('set_capabilities');if(op.kind!=='set_capabilities')throw Error();
 expect(op.value[0]).toMatchObject({id:id(6),kind:'Query',input_fields:[],output_fields:[],intent:'sync',authorization_requirement:{action:'query',any_of_roles:f.input.roles,scope:'explicit_resources',resource_ids:[id(6)]}});
 expect(op.value[0].authorization_requirement).not.toHaveProperty('workflow_operation');expect(f.record).toEqual(before);expect(interview.statement).toContain('不授予执行权限');
});
it('restricts task action fields and operations to the selected existing node',()=>{
 const f=fixture();Object.assign(f.input,{operation:'task_action',nodeId:'handle',taskAction:'complete',inputFields:[id(5)],semantics:'完成处理',sideEffects:'完成已有任务'});
 const interview=capabilityInterview(f.record,f.input,f.roles),op=interview.operations[0];if(op.kind!=='set_capabilities')throw Error();
 expect(op.value[0]).toMatchObject({kind:'Action',intent:'async',input_fields:[id(5)],output_fields:[],authorization_requirement:{workflow_operation:'complete'}});
 expect(interview.statement).toContain('handle');expect(capabilityFields(f.blueprint,'task_action','handle','input').map(f=>f.id)).toEqual([id(5)]);
 for(const patch of [{nodeId:'missing'},{taskAction:'transfer'},{inputFields:[id(4)]},{outputFields:[id(5)]}])expect(()=>capabilityInterview(f.record,{...f.input,...patch} as CapabilityDraftInput,f.roles)).toThrow();
});
it.each(['inputFields','outputFields'] as const)('rejects collection %s instead of dropping a contract',key=>{const f=fixture();expect(()=>capabilityInterview(f.record,{...f.input,[key]:[id(4)]},f.roles)).toThrow('已有字段');});
it('keeps legacy role references only while they are exact and current, and requires explicit scope',()=>{
 const f=fixture();expect(()=>capabilityInterview(f.record,{...f.input,scope:''},f.roles)).toThrow('权限范围');
 for(const roles of [[],[{...f.roles[0],status:'disabled'}],[{...f.roles[0],fields:{version:'3',evidence_origin:'authoritative'}}],[{...f.roles[0],source:'mock' as const}]])expect(()=>capabilityInterview(f.record,f.input,roles)).toThrow('不可用');
 expect(()=>capabilityInterview(f.record,{...f.input,roles:[...f.input.roles,...f.input.roles]},f.roles)).toThrow('不可用');
});
it('authorizes people or departments without any role, or by default rules when both are empty',()=>{
 const f=fixture(),person={kind:'person' as const,user_ids:[id(40)]};
 const open=capabilityInterview(f.record,{...f.input,roles:[],subjects:[]},f.roles).operations[0];if(open.kind!=='set_capabilities')throw Error();
 expect((open.value[0] as {authorization_requirement:{any_of_roles:unknown[]}}).authorization_requirement.any_of_roles).toEqual([]);
 const op=capabilityInterview(f.record,{...f.input,roles:[],subjects:[person]},[]).operations[0];if(op.kind!=='set_capabilities')throw Error();
 const requirement=(op.value[0] as {authorization_requirement:{any_of_roles:unknown[];any_of_subjects?:unknown[]}}).authorization_requirement;
 expect(requirement.any_of_roles).toEqual([]);expect(requirement.any_of_subjects).toEqual([person]);
});
it('rejects silent legacy upgrade and retains existing unrelated declarations',()=>{
 const f=fixture(),op=capabilityInterview(f.record,f.input,f.roles).operations[0];if(op.kind!=='set_capabilities')throw Error();
 const bp=realBlueprint(f.record);bp.capabilities=op.value;const updated={...f.record,fields:{...f.record.fields,s2_blueprint:JSON.stringify(bp)}};
 expect(()=>capabilityInterview(updated,f.input,f.roles)).toThrow('新能力版本');
 const next=capabilityInterview(updated,{...f.input,id:id(7)},f.roles).operations[0];if(next.kind!=='set_capabilities')throw Error();expect(next.value[0]).toEqual(op.value[0]);expect(next.value).toHaveLength(2);
 const legacy={...f.record,fields:{...f.record.fields,s2_blueprint:JSON.stringify({...f.blueprint,schema_version:'3'})}};expect(()=>capabilityInterview(legacy,f.input,f.roles)).toThrow('v4/v5');
});

it('keeps readonly UI fields out of Action input while retaining them in visible Query output',()=>{
 const f=fixture();f.blueprint.ui_fields[0].editable=false;expect(capabilityFields(f.blueprint,'start','','input').map(field=>field.id)).not.toContain(id(4));expect(capabilityFields(f.blueprint,'instance','','output').map(field=>field.id)).toContain(id(4));
});

describe('canonical capability comparison', () => {
  it('treats empty role and subject lists as omitted, as the platform echoes them', () => {
    const sent = { authorization_requirement: { resource_type: 'business_capability', action: 'action', any_of_roles: [], scope: 'all', resource_ids: [] } };
    const echoed = { authorization_requirement: { resource_type: 'business_capability', action: 'action', scope: 'all', resource_ids: [] } };
    expect(canonicalCapabilityValue(sent)).toBe(canonicalCapabilityValue(echoed));
    const withRole = { authorization_requirement: { ...echoed.authorization_requirement, any_of_roles: [{ resource_id: 'r', version: '1' }] } };
    expect(canonicalCapabilityValue(withRole)).not.toBe(canonicalCapabilityValue(echoed));
  });
});
