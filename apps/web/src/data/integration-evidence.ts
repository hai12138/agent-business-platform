import {platformId} from './access';
import {DataError,type RecordModel} from './contracts';

export interface ConnectionEvidence {
 id:string;revision:number;latest:boolean;enabled:boolean;kind:string;endpoint:string;
 tests:{capabilityKey:string;name:string;passed:boolean;testedAt:string;reference:string}[];
}

/** Saved configuration and retained test evidence are different facts; neither is a live probe. */
export function connectionEvidence(source:RecordModel,bindings:Record<string,unknown>[],capabilities:RecordModel[]):ConnectionEvidence[]{
 if(source.source!=='api'||source.module!=='data-sources')throw invalid();
 const latest=new Map<string,number>(),keys=new Set<string>();
 for(const binding of bindings){
  const id=platformId(binding.id),revision=binding.revision;
  if(binding.source_id!==source.id||binding.environment!=='TEST'||typeof revision!=='number'||!Number.isSafeInteger(revision)||revision<1||typeof binding.enabled!=='boolean'||keys.has(id+'@'+revision))throw invalid();
  keys.add(id+'@'+revision);latest.set(id,Math.max(latest.get(id)??0,revision));
 }
 const result=bindings.map(binding=>{
  const row:ConnectionEvidence={id:String(binding.id),revision:Number(binding.revision),latest:latest.get(String(binding.id))===binding.revision,enabled:binding.enabled===true,kind:text(binding.kind),endpoint:'',tests:[]};
  if(binding.kind==='rest')row.endpoint=text(binding.method)+' '+text(binding.origin)+text(binding.path);
  else if(binding.kind==='postgresql')row.endpoint=text(binding.host)+':'+binding.port+'/'+text(binding.database)+' · '+text(binding.schema_name)+'.'+text(binding.table_name);
  else if(binding.kind==='mysql')row.endpoint=text(binding.host)+':'+binding.port+'/'+text(binding.database)+' · '+text(binding.table_name);
  else if(binding.kind==='event')row.endpoint='事件来源 · '+text(binding.service_identity_id);
  else throw invalid();
  return row;
 });
 for(const capability of capabilities){
  if(capability.source!=='api'||capability.module!=='capabilities'||capability.fields.provider!==source.id)continue;
  const contract=JSON.parse(String(capability.fields.contract)),evidence=JSON.parse(String(capability.fields.test_evidence));
  if(!evidence)continue;
  if(!contract||contract.environment!=='TEST'||contract.provider?.source_id!==source.id||typeof evidence.passed!=='boolean'||evidence.contract_digest!==capability.fields.contract_digest||!evidence.contract_digest||typeof evidence.tested_at!=='string'||!Number.isFinite(Date.parse(evidence.tested_at)))throw invalid();
  const reference=text(evidence.evidence_ref);
  if(!reference.startsWith('capability-test:'))throw invalid();platformId(reference.slice('capability-test:'.length));
  const row=result.find(value=>value.id===contract.provider.binding_id&&value.revision===contract.provider.revision);
  if(!row)throw invalid();
  row.tests.push({capabilityKey:capability.id,name:capability.name,passed:evidence.passed,testedAt:evidence.tested_at,reference});
 }
 return result.filter(row=>row.latest||row.tests.length>0).sort((a,b)=>Number(b.latest)-Number(a.latest)||b.revision-a.revision);
}
function invalid(){return new DataError('validation','连接配置与测试证据不匹配');}
function text(value:unknown):string{if(typeof value!=='string'||!value)throw invalid();return value;}
