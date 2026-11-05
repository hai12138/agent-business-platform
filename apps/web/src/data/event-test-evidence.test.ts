import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import {EventEvidenceClient,eventSpecimen} from './event-test-evidence';
import {HttpRepository} from './http';
import type {RecordModel} from './contracts';
import type {CapabilityTestReceipt} from './integration-api';
const id=(n:number)=>'d6100000-0000-4000-8000-'+String(n).padStart(12,'0');
const provider={source_id:id(2),binding_id:id(3),revision:1};
const record:RecordModel={id:id(1)+'@1',source:'api',module:'capabilities',name:'Event',status:'Review',revision:3,description:'',updatedAt:'',links:[],fields:{kind:'Event',contract:JSON.stringify({provider,event:{name:'equipment.report_received'}})}};
const run:CapabilityTestReceipt={id:id(4),requestId:id(5),revision:1,capabilityId:id(1),version:1,state:'queued',output:{},updatedAt:''};
const body={schema_version:'1',purpose:'contract_test',test_run_id:run.id,event_id:id(6),capability:{capability_id:id(1),version:1},provider,environment:'TEST',name:'equipment.report_received',output:{received:true}};
const sample={timestamp:'1800000000',signature:'a'.repeat(64),body:JSON.stringify(body,null,2)+'\n'};
it('sends signed original bytes and fixed headers through the normal authenticated boundary',async()=>{
 const token=new MemoryAccessToken();token.accept('synthetic',60);const fetcher=vi.fn<typeof fetch>().mockResolvedValue(Response.json({state:'passed'}));
 await new HttpRepository('/api',fetcher,token).sendEventSpecimen(run.id,sample.body,sample.timestamp,sample.signature);
 const [path,init]=fetcher.mock.calls[0];expect(path).toBe('/api/v1/capability-tests/'+run.id+'/event');expect(init?.body).toBe(sample.body);expect(init?.headers).toMatchObject({'X-Event-Timestamp':sample.timestamp,'X-Event-Signature':sample.signature,Authorization:'Bearer synthetic'});expect(init?.redirect).toBe('error');
});
it.each([{test_run_id:id(9)},{invocation_id:id(9)},{purpose:'runtime'},{provider:{...provider,revision:2}},{environment:'PROD'},{capability:{capability_id:id(9),version:1}}])('rejects a substituted specimen before sending %#',change=>{
 expect(()=>eventSpecimen(JSON.stringify({...sample,body:JSON.stringify({...body,...change})}),record,run)).toThrow();
});
it('retains only request metadata after response loss and refuses a second evidence POST after reopening',async()=>{
 const values=new Map<string,string>(),store={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}},http={sendEventSpecimen:vi.fn().mockRejectedValue(Error('lost'))},actor={subject_id:id(7),subject_type:'human'};
 const make=()=>new EventEvidenceClient(http,async()=>actor,store,new MemoryAccessToken());
 await expect(make().submit(record,run,JSON.stringify(sample))).rejects.toThrow('lost');await expect(make().submit(record,run,JSON.stringify(sample))).rejects.toThrow('原测试回执');expect(http.sendEventSpecimen).toHaveBeenCalledTimes(1);
 const stored=[...values.values()].join('');expect(stored).not.toContain(sample.signature);expect(stored).not.toContain('received');expect(stored).toContain('bodyHash');await make().requireReader(record,run);actor.subject_id=id(9);await expect(make().requireReader(record,run)).rejects.toThrow('原人员');
});
