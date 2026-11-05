import {expect,it,vi} from 'vitest';
import type {RecordModel} from './contracts';
import {IntegrationRepository} from './integration-api';
import {matchesContract} from '../features/CapabilityContractDialog';

const id='b4400000-0000-4000-8000-000000000011',source='b4400000-0000-4000-8000-000000000012';
const record:RecordModel={id:id+'@1',module:'capabilities',source:'api',name:'lookup',revision:1,status:'Detected',description:'',updatedAt:'',links:[],fields:{provider:source,kind:'Query'}};
const contract={semantics:'lookup',kind:'Query',environment:'TEST',provider:{source_id:source,binding_id:source,revision:1},input_schema:{type:'object'},output_schema:{type:'object'}};
const response={id,version:1,source_id:source,name:'lookup',kind:'Query',state:'Candidate',revision:2,contract,contract_digest:'digest',test_evidence:null,updated_at:'now'};
it('configures only the exact unpublished target with compare-and-swap',async()=>{
 const request=vi.fn().mockResolvedValue(response),api=new IntegrationRepository({request});
 expect((await api.configureContract(record,contract)).status).toBe('Candidate');
 expect(request).toHaveBeenCalledExactlyOnceWith('/enterprise-capabilities/'+id+'/versions/1/contract','PUT',{expected_revision:1,contract});
 for(const changed of [{...record,status:'Published'},{...record,source:'mock' as const}])await expect(api.configureContract(changed,contract)).rejects.toThrow();
 await expect(api.configureContract(record,{...contract,environment:'PROD'})).rejects.toThrow();expect(request).toHaveBeenCalledOnce();
});
it.each([{...response,id:source},{...response,revision:4},{...response,state:'Published'}])('rejects foreign or inconsistent save receipts',async value=>{
 await expect(new IntegrationRepository({request:vi.fn().mockResolvedValue(value)}).configureContract(record,contract)).rejects.toThrow();
});
it('only accepts an attach receipt for the expected exact version',async()=>{
 const request=vi.fn().mockResolvedValue({...response,state:'Test'}),api=new IntegrationRepository({request});
 expect((await api.attachTest(source,record.id)).status).toBe('Test');
 request.mockResolvedValue({...response,state:'Published'});await expect(api.attachTest(source,record.id)).rejects.toThrow();
});
it('recovery compares supplied values and complete arrays while permitting server schema defaults',()=>{
 expect(matchesContract({...contract,timeout_seconds:10},contract)).toBe(true);
 expect(matchesContract({...contract,provider:{...contract.provider,revision:2}},contract)).toBe(false);
 expect(matchesContract({expected:true},{expected:1})).toBe(false);
 expect(matchesContract({required:['a','b']},{required:['a']})).toBe(false);
 expect(matchesContract({properties:{a:{type:'integer',maxLength:100}}},{properties:{a:{type:'integer'}}})).toBe(true);
});
