import {expect,it} from 'vitest';
import type {RecordModel} from './contracts';
import {connectionEvidence} from './integration-evidence';

const sourceId='b4400000-0000-4000-8000-000000000021',bindingId='b4400000-0000-4000-8000-000000000022',runId='b4400000-0000-4000-8000-000000000023';
const source:RecordModel={id:sourceId,module:'data-sources',source:'api',revision:1,status:'enabled',name:'Local source',description:'',updatedAt:'',links:[],fields:{}};
const binding={id:bindingId,source_id:sourceId,environment:'TEST',revision:1,enabled:true,kind:'rest',method:'GET',origin:'https://local.example.test',path:'/lookup'};
const contract={environment:'TEST',provider:{source_id:sourceId,binding_id:bindingId,revision:1}};
const evidence={passed:true,contract_digest:'digest',evidence_ref:'capability-test:'+runId,tested_at:'2026-11-05T10:00:00Z'};
const capability:RecordModel={...source,module:'capabilities',id:runId+'@1',name:'lookup',fields:{provider:sourceId,contract:JSON.stringify(contract),contract_digest:'digest',test_evidence:JSON.stringify(evidence)}};
it('does not label a saved connection as tested',()=>{
 expect(connectionEvidence(source,[binding],[])).toMatchObject([{enabled:true,latest:true,endpoint:'GET https://local.example.test/lookup',tests:[]}]);
});
it('keeps an old successful test pinned to its original binding, distinct from a new disabled revision',()=>{
 const rows=connectionEvidence(source,[binding,{...binding,revision:2,enabled:false}],[capability]);
 expect(rows).toMatchObject([{revision:2,latest:true,enabled:false,tests:[]},{revision:1,latest:false,tests:[{passed:true,reference:'capability-test:'+runId}]}]);
});
it.each([
 {...capability,fields:{...capability.fields,contract_digest:'changed'}},
 {...capability,fields:{...capability.fields,contract:JSON.stringify({...contract,provider:{...contract.provider,revision:99}})}},
 {...capability,fields:{...capability.fields,test_evidence:JSON.stringify({...evidence,evidence_ref:'preview:ok'})}},
 {...capability,fields:{...capability.fields,test_evidence:JSON.stringify({...evidence,tested_at:'invalid'})}},
])('rejects inconsistent evidence rather than showing a passed connection %#',value=>{
 expect(()=>connectionEvidence(source,[binding],[value])).toThrow('连接配置与测试证据不匹配');
});
it('excludes another source and preserves a failed retained test',()=>{
 const other={...capability,fields:{...capability.fields,provider:runId}};
 const failed={...capability,fields:{...capability.fields,test_evidence:JSON.stringify({...evidence,passed:false})}};
 expect(connectionEvidence(source,[binding],[other,failed])[0].tests).toMatchObject([{passed:false}]);
});
