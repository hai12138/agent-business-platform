import { expect, it } from 'vitest';
import { adaptBusiness, decodeBlueprint, realBlueprint } from './business-api';
import { decodePluginRuntime } from './plugin-runtime-contract';
import parity from '../../../api/tests/fixtures/plugin_runtime_client_parity.json';

const id='a1100000-0000-4000-8000-000000000001';
const reference={resource_id:id,version:'2'};
const binding={id,manifest:reference,mechanism:'notification',service_identity:reference,parameters:[
 {name:'enabled',value:true},{name:'delay',value:60},{name:'message',value:'Local intent only'},
 {name:'destination',value:reference,resource_kind:'channel'},
]};
const legacy={schema_version:'4',metadata:{name:'Human authored',purpose:'Exact metadata only'},
 workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],
 configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[],
 runtime_definition:{human_tasks:[],status_mappings:[]}};
const v5={...legacy,schema_version:'5',plugin_runtime:{bindings:[binding]}};

it.each(parity)('matches the Python model for shared input $name',({accepted,input})=>{
 if(accepted)expect(decodePluginRuntime(input)).toEqual(input);
 else expect(()=>decodePluginRuntime(input)).toThrow();
});

it('retains opt-in v5 plugin metadata through the existing real business projection',()=>{
 expect(decodePluginRuntime(v5.plugin_runtime)).toEqual(v5.plugin_runtime);
 const dto={id,draft_id:id,owner_id:id,revision:2,blueprint:v5,created_at:'2026-10-08T00:00:00Z',updated_at:'2026-10-08T00:00:00Z'};
 expect(realBlueprint(adaptBusiness(dto))).toEqual(v5);
 expect(decodeBlueprint({...v5,plugin_runtime:{bindings:[]}}).schema_version).toBe('5');
});

it.each(['1','2','3','4'])('preserves legacy %s and rejects every injected plugin field',version=>{
 const prior={...legacy,schema_version:version};
 if(version==='1')Reflect.deleteProperty(prior,'runtime_definition');
 expect(JSON.stringify(decodeBlueprint(prior))).toBe(JSON.stringify(prior));
 for(const injected of [null,{bindings:[]},v5.plugin_runtime])expect(()=>decodeBlueprint({...prior,plugin_runtime:injected})).toThrow();
});

it.each([
 ['unknown field',{...binding,execute:true}],
 ['mutable manifest',{...binding,manifest:{...reference,version:'latest'}}],
 ['noncanonical revision',{...binding,manifest:{...reference,version:'02'}}],
 ['revision limit',{...binding,manifest:{...reference,version:'1000000001'}}],
 ['mutable service',{...binding,service_identity:{...reference,version:' current '}}],
 ['unknown mechanism',{...binding,mechanism:'execute'}],
 ['unknown reference field',{...binding,manifest:{...reference,url:'https://example.test'}}],
 ['parameter float',{...binding,parameters:[{name:'delay',value:1.5}]}],
 ['parameter bound',{...binding,parameters:[{name:'delay',value:31536001}]}],
 ['parameter null',{...binding,parameters:[{name:'delay',value:null}]}],
 ['parameter arbitrary object',{...binding,parameters:[{name:'delay',value:{code:'never'}}]}],
 ['parameter duplicate',{...binding,parameters:[binding.parameters[0],binding.parameters[0]]}],
 ['inline secret',{...binding,parameters:[{name:'api_key',value:'never'}]}],
 ['missing reference kind',{...binding,parameters:[{name:'destination',value:reference}]}],
 ['scalar reference kind',{...binding,parameters:[{name:'enabled',value:true,resource_kind:'channel'}]}],
 ['unknown reference kind',{...binding,parameters:[{name:'destination',value:reference,resource_kind:'unapproved'}]}],
 ['unknown parameter field',{...binding,parameters:[{name:'enabled',value:true,expression:'never'}]}],
 ['oversized text',{...binding,parameters:[{name:'message',value:'x'.repeat(2001)}]}],
])('rejects %s in the closed plugin response',(_name,invalid)=>{
 expect(()=>decodePluginRuntime({bindings:[invalid]})).toThrow();
});

it('rejects duplicate identities, oversized collections and a missing v5 opt-in declaration',()=>{
 expect(()=>decodePluginRuntime({bindings:[binding,{...binding,id:id.toUpperCase()}]})).toThrow();
 expect(()=>decodePluginRuntime({bindings:Array(51).fill(binding)})).toThrow();
 expect(()=>decodePluginRuntime({bindings:[{...binding,parameters:Array(51).fill(binding.parameters[0])}]})).toThrow();
 expect(()=>decodeBlueprint({...legacy,schema_version:'5'})).toThrow();
 expect(()=>decodeBlueprint({...v5,plugin_runtime:null})).toThrow();
});

it('requires an original node and a Human Task for SLA declarations',()=>{
 expect(()=>decodeBlueprint({...v5,plugin_runtime:{bindings:[{...binding,node_id:'absent'}]}})).toThrow();
 expect(()=>decodeBlueprint({...v5,plugin_runtime:{bindings:[{...binding,mechanism:'sla'}]}})).toThrow();
 expect(()=>decodeBlueprint({...v5,workflow:{id,revision:1,bpmn_xml:'<definitions/>',nodes:[{id:'start',kind:'start'}]},plugin_runtime:{bindings:[{...binding,mechanism:'sla',node_id:'start'}]}})).toThrow();
});

it('retains exact text and permits secret references while rejecting inline values',()=>{
 const config={bindings:[{...binding,parameters:[{name:'message',value:'  Human message  '},
  {name:'api_key',value:reference,resource_kind:'credential'},{name:'unicode',value:'🙂'.repeat(2000)}]}]};
 expect(decodePluginRuntime(config)).toEqual(config);
 expect(()=>decodePluginRuntime({bindings:[{...binding,parameters:[{name:'unicode',value:'🙂'.repeat(2001)}]}]})).toThrow();
});
