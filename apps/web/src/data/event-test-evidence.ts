import {accessToken,platformId,type MemoryAccessToken} from './access';
import {canonicalCapabilityValue} from './business-capability-authoring';
import {DataError,HttpResponseError,type RecordModel} from './contracts';
import type {CapabilityTestReceipt} from './integration-api';
import { subtleDigest } from './webcrypto';

interface Store{getItem(key:string):string|null;setItem(key:string,value:string):void}
interface Transport{sendEventSpecimen(run:string,body:string,timestamp:string,signature:string):Promise<unknown>}
export type SignedSpecimen={timestamp:string;signature:string;body:string};
export function eventSpecimen(text:string,record:RecordModel,run:CapabilityTestReceipt):SignedSpecimen{
 const value=JSON.parse(text) as SignedSpecimen;
 if(!value||Object.keys(value).sort().join(',')!=='body,signature,timestamp'||typeof value.body!=='string'||new TextEncoder().encode(value.body).length>1048576||!/^\d{10,12}$/.test(value.timestamp)||!/^[a-f0-9]{64}$/.test(value.signature))throw Error('签名样本格式无效');
 const body=JSON.parse(value.body),contract=JSON.parse(String(record.fields.contract));
 if(record.fields.kind!=='Event'||record.id!==run.capabilityId+'@'+run.version||body.purpose!=='contract_test'||body.test_run_id!==run.id||body.environment!=='TEST'||body.name!==contract.event?.name||body.capability?.capability_id!==run.capabilityId||body.capability?.version!==run.version||canonicalCapabilityValue(body.provider)!==canonicalCapabilityValue(contract.provider)||'invocation_id' in body)throw Error('样本与本次事件测试不匹配');
 platformId(body.event_id);return value;
}
type Pending={actor:string;run:string;capability:string;bodyHash:string};
export class EventEvidenceClient{
 private flight=false;
 constructor(private http:Transport,private session:()=>Promise<{subject_id:string;subject_type:string}>,private store:Store,private token:MemoryAccessToken=accessToken){}
 private key(run:string){return 'abp.event-specimen.v1:'+platformId(run);}
 pending(run:string):Pending|null{const raw=this.store.getItem(this.key(run));if(!raw)return null;const p=JSON.parse(raw) as Pending;platformId(p.actor);if(p.run!==run||typeof p.capability!=='string'||!/^[a-f0-9]{64}$/.test(p.bodyHash))throw Error('原样本记录无效');return p;}
 private save(run:string,value:Pending|null){const raw=value?JSON.stringify(value):'';this.store.setItem(this.key(run),raw);if(this.store.getItem(this.key(run))!==raw)throw Error('无法保留原样本请求');}
 async submit(record:RecordModel,run:CapabilityTestReceipt,text:string){
  if(this.flight||this.pending(run.id)||run.state!=='queued')throw Error('请读取原测试回执');const sample=eventSpecimen(text,record,run);this.flight=true;let pending:Pending|undefined;
  try{if(!this.token.checkAvailability())throw Error('请重新登录');const stamp=this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot(),actor=await this.session();
   if(actor.subject_type!=='human')throw Error('需要原测试人员');const bytes=await subtleDigest('SHA-256',new TextEncoder().encode(sample.body));
   pending={actor:platformId(actor.subject_id),run:run.id,capability:record.id,bodyHash:Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('')};
   if(stamp!==this.token.sessionSnapshot()+':'+this.token.availabilitySnapshot()||!this.token.checkAvailability())throw Error('会话已变化');this.save(run.id,pending);
   await this.http.sendEventSpecimen(run.id,sample.body,sample.timestamp,sample.signature);
   // Keep the marker even on success. The original test GET is the sole recovery path.
  }catch(e){if(pending&&e instanceof HttpResponseError&&[400,401,403,404,409,422].includes(e.status))this.save(run.id,null);throw e;}finally{this.flight=false;}
 }
 async requireReader(record:RecordModel,run:CapabilityTestReceipt){const p=this.pending(run.id);if(!p)return;const a=await this.session();if(a.subject_type!=='human'||a.subject_id!==p.actor||p.capability!==record.id)throw new DataError('permission','请由原人员读取测试回执');}
}
