import {expect,it} from 'vitest';
import {realBlueprint} from './business-api';
import {changedRuntimeRoles,emptyRuntimeRoleInput,runtimeRoleInterview,verifyRuntimeRoleInterview} from './runtime-role-authoring';
import {fixture,id} from './runtime-role-authoring.fixture';
it('starts every existing scope from its current definition so untouched legacy roles stay as they are',()=>{const f=fixture();expect(emptyRuntimeRoleInput(f.record,'handle')).toEqual({nodeId:'handle',scopes:[{key:'assignment',roleIds:[id(2)],subjects:[]},{key:'action:transfer',roleIds:[id(2)],subjects:[]}]});});
it('keeps an untouched legacy role scope even when that role is no longer selectable, while a person subject replaces it',()=>{
 const f=fixture(),input=emptyRuntimeRoleInput(f.record,'handle');input.scopes[0]={key:'assignment',roleIds:[],subjects:[{kind:'person',user_ids:[id(40)]}]};
 const value=changedRuntimeRoles(f.record,input,[]),task=value.human_tasks[0];
 expect(task.assignment.scope).toEqual({organization_unit_ids:[],subjects:[{kind:'person',user_ids:[id(40)]}]});
 expect(task.actions[2].target_scope!.role_ids).toEqual([id(2)]);
});
it('changes only target role_ids, retaining all other runtime fields and every other node',()=>{
 const f=fixture(),before=structuredClone(f.blueprint),value=changedRuntimeRoles(f.record,f.input,f.roles),expected=structuredClone(before.runtime_definition!);
 expected.human_tasks[0].assignment.scope!.role_ids=[id(16)];expected.human_tasks[0].actions[2].target_scope!.role_ids=[id(16)];expect(value).toEqual(expected);expect(f.blueprint).toEqual(before);expect(realBlueprint(f.record)).toEqual(before);
});
it('pairs the runtime change with only workflow artifact revision max(history)+1',()=>{const f=fixture(),interview=runtimeRoleInterview(f.record,f.input,f.roles,f.history);expect(interview.operations[1]).toEqual({kind:'set_workflow',value:{...f.blueprint.workflow,revision:11}});expect(interview.statement).toContain('不授予');});
it.each(['missing','duplicate','unknown','empty','disabled','mock','noop'])('rejects %s scope or role selections',kind=>{const f=fixture();if(kind==='missing')f.input.scopes.pop();if(kind==='duplicate')f.input.scopes[1]=f.input.scopes[0];if(kind==='unknown')f.input.scopes[1].key='action:delegate';if(kind==='empty')f.input.scopes[0].roleIds=[];if(kind==='disabled')f.roles[1].status='disabled';if(kind==='mock')f.roles[1].source='mock';if(kind==='noop')f.input.scopes.forEach(s=>s.roleIds=[id(2)]);expect(()=>changedRuntimeRoles(f.record,f.input,f.roles)).toThrow();});
it.each(['missing','duplicate','changed','foreign','overflow'])('rejects %s revision history',kind=>{const f=fixture();if(kind==='missing')f.history.shift();if(kind==='duplicate')f.history[0]=f.history[1];if(kind==='changed')f.history.at(-1)!.fields.s2_blueprint=JSON.stringify({...f.blueprint,metadata:{...f.blueprint.metadata,purpose:'changed'}});if(kind==='foreign')f.history[0].fields.target=id(100);if(kind==='overflow'){const b=structuredClone(f.blueprint);b.workflow!.revision=Number.MAX_SAFE_INTEGER;f.history[0].fields.s2_blueprint=JSON.stringify(b);}expect(()=>runtimeRoleInterview(f.record,f.input,f.roles,f.history)).toThrow();});
it.each(['metadata','organization','user','action','other-node','workflow','scope-added'])('rejects unexpected %s in a server proposal',kind=>{
 const f=fixture(),interview=runtimeRoleInterview(f.record,f.input,f.roles,f.history),[runtime,workflow]=interview.operations;if(runtime.kind!=='set_runtime_definition'||workflow.kind!=='set_workflow')throw Error();
 const proposed={...f.blueprint,runtime_definition:runtime.value,workflow:workflow.value};
 if(kind==='metadata')proposed.metadata={...proposed.metadata,purpose:'tampered'};
 if(kind==='organization')runtime.value.human_tasks[0].assignment.scope!.organization_unit_ids=[];
 if(kind==='user')runtime.value.human_tasks[0].assignment.user_ids=[id(100)];
 if(kind==='action')runtime.value.human_tasks[0].actions[0].actor='applicant';
 if(kind==='other-node')runtime.value.human_tasks[1].assignment.scope!.role_ids=[id(16)];
 if(kind==='workflow')workflow.value.bpmn_xml='tampered';
 if(kind==='scope-added')runtime.value.human_tasks[0].actions[0].target_scope={role_ids:[id(16)],organization_unit_ids:[]};
 expect(()=>verifyRuntimeRoleInterview(f.record,'handle',interview,proposed)).toThrow();
});
it('accepts complete bounded proposal content and rejects a missing existing scope',()=>{const f=fixture(),interview=runtimeRoleInterview(f.record,f.input,f.roles,f.history),[runtime,workflow]=interview.operations;if(runtime.kind!=='set_runtime_definition'||workflow.kind!=='set_workflow')throw Error();const proposed={...f.blueprint,runtime_definition:runtime.value,workflow:workflow.value};expect(()=>verifyRuntimeRoleInterview(f.record,'handle',interview,proposed)).not.toThrow();delete runtime.value.human_tasks[0].actions[2].target_scope;expect(()=>verifyRuntimeRoleInterview(f.record,'handle',interview,proposed)).toThrow();});

it('does not silently confirm unrelated pending requirements through the existing confirm API',()=>{const f=fixture();const blueprint=structuredClone(f.blueprint);blueprint.requirements.push({id:id(99),kind:'business_role',description:'unconfirmed need',source_node_id:'handle',origin:'business_interview',mandatory:true,confirmed:false});const record={...f.record,fields:{...f.record.fields,s2_blueprint:JSON.stringify(blueprint)}};expect(()=>changedRuntimeRoles(record,f.input,f.roles)).toThrow('先独立审阅');});
it('does not treat a Published projection as current active role eligibility',()=>{const f=fixture();f.roles[1].status='Published';expect(()=>changedRuntimeRoles(f.record,f.input,f.roles)).toThrow('指定人员');});
