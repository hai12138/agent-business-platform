import {expect,it} from 'vitest';
import {executionRows,operationReceipt,reconcileIntent} from './capability-execution';
import {postgresOperation} from './integration-configuration';
const id='a4400000-0000-4000-8000-000000000011',other='a4400000-0000-4000-8000-000000000012';
const intent={actor:id,instance:id,invocation:id,revision:3,request:id};
const receipt={id,request_id:id,invocation_id:id,expected_revision:3,kind:'reconcile',actor:{id,kind:'human'},state:'completed',result_state:'verified'};
it('preserves an exact original operation receipt and rejects substituted identity or revision',()=>{
 expect(reconcileIntent(intent,id)).toEqual(intent);expect(operationReceipt(receipt,intent)).toEqual(receipt);
 for(const patch of [{request_id:other},{invocation_id:other},{expected_revision:4},{actor:{id:other,kind:'human'}},{kind:'compensate'},{state:'invented'}])expect(()=>operationReceipt({...receipt,...patch},intent)).toThrow();
 expect(()=>reconcileIntent(intent,other)).toThrow();
});
it('retains unknown and running receipts without turning them into completion',()=>{
 for(const state of ['queued','running','unknown'])expect(operationReceipt({...receipt,state,result_state:null},intent).state).toBe(state);
});
it('validates current execution output separately from continuation',()=>{
 const row={id,revision:3,node_id:'lookup',capability_id:id,capability_version:1,state:'verified',continuation:'unknown',output:{count:1},updated_at:'2026-11-05T00:00:00Z',can_reconcile:false};
 expect(executionRows([row])).toEqual([row]);
 expect(()=>executionRows([row,row])).toThrow();expect(()=>executionRows([{...row,state:'completed'}])).toThrow();
 expect(()=>executionRows([{...row,output:[]}])).toThrow();
});
it('creates a bounded insert mapping with independent platform idempotency and preserves it on edit',()=>{
 const fields={operation:'insert',writes:'[{"input_field":"title","column":"title"}]',idempotency_column:'request_key',row_limit:'1'};
 const binding=postgresOperation(fields);expect(binding).toEqual({operation:'insert',writes:[{input_field:'title',column:'title'}],filters:[],idempotency_column:'request_key',row_limit:1});
 expect(postgresOperation({},binding)).toEqual(binding);
});
it.each<Record<string,string>>([
 {operation:'insert',writes:'[]',idempotency_column:'request_key'},
 {operation:'insert',writes:'[{"input_field":"key","column":"request_key"}]',idempotency_column:'request_key'},
 {operation:'insert',writes:'[{"input_field":"title","column":"title"}]',idempotency_column:'request_key',filters:'[{"input_field":"title","column":"title"}]'},
 {operation:'select',writes:'[{"input_field":"title","column":"title"}]'},
 {operation:'select',filters:'[{"input_field":"title","column":"title;drop"}]'},
 {operation:'select',filters:'[{"input_field":"title","column":"title","sql":"free"}]'},
 {operation:'delete'}, {row_limit:'1001'},
])('rejects unsupported or contradictory database configuration %j',fields=>{
 expect(()=>postgresOperation(fields)).toThrow();
});
