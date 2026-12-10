import {accessToken, platformId, type MemoryAccessToken} from './access';
import {DataError, HttpResponseError} from './contracts';
import { randomId } from './webcrypto';

export interface ProcessingTarget {asset:string;intent:string;generation:string;revision:number}
export interface ProcessingView {
  asset_id:string;intent_id:string;generation_id:string;source_revision:number;state_revision:number;
  state:'blocked'|'queued'|'dispatching'|'pending_verification'|'failed'|'complete'|'cancelled';
  attempt:number;cancel_requested:boolean;source_matches_current:boolean;
  execution_allowed:false;evidence_origin:'platform_journal';
}
export interface CancellationReceipt {
  idempotency_key:string;action:'cancel';event_id:string;created_at:string;
  accepted:ProcessingView;current:ProcessingView;
}
interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>}
interface RecoveryStorage {getItem(key:string):string|null;setItem(key:string,value:string):void;removeItem(key:string):void}
interface Pending {actor:string;asset:string;intent:string;key:string;action:'register'|'cancel'}
const KEY='abp.content.processing.v1';
const invalid=()=>new DataError('validation','处理状态响应无效，未更新页面');
const changed=()=>new DataError('permission','会话已变化，请重新读取处理状态');
const object=(value:unknown):Record<string,unknown>=>{
  if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();
  return value as Record<string,unknown>;
};
const exact=(value:Record<string,unknown>,keys:string[])=>{
  if(Object.keys(value).length!==keys.length||keys.some(key=>!(key in value)))throw invalid();
};
const integer=(value:unknown,min:number)=>{
  if(typeof value!=='number'||!Number.isSafeInteger(value)||value<min)throw invalid();
  return value;
};
function base(target:ProcessingTarget){
  platformId(target.generation);integer(target.revision,1);
  return '/knowledge-assets/'+platformId(target.asset)+'/ingestions/'+platformId(target.intent)+'/processing';
}
export function processingView(value:unknown,target:ProcessingTarget):ProcessingView {
  const row=object(value);
  exact(row,['asset_id','intent_id','generation_id','source_revision','state_revision','state','attempt','cancel_requested','source_matches_current','execution_allowed','evidence_origin']);
  if(row.asset_id!==target.asset||row.intent_id!==target.intent||row.generation_id!==target.generation||row.source_revision!==target.revision)throw invalid();
  integer(row.state_revision,1);const attempt=integer(row.attempt,0);
  if(!['blocked','queued','dispatching','pending_verification','failed','complete','cancelled'].includes(String(row.state))||typeof row.cancel_requested!=='boolean'||typeof row.source_matches_current!=='boolean'||row.execution_allowed!==false||row.evidence_origin!=='platform_journal')throw invalid();
  if(row.state==='blocked'&&(attempt!==0||row.cancel_requested)||row.state==='cancelled'&&!row.cancel_requested||['dispatching','pending_verification','failed','complete'].includes(String(row.state))&&attempt===0)throw invalid();
  return row as unknown as ProcessingView;
}
function receipt(value:unknown,target:ProcessingTarget,key:string):CancellationReceipt {
  const row=object(value);exact(row,['idempotency_key','action','event_id','created_at','accepted','current']);
  if(row.idempotency_key!==key||row.action!=='cancel'||typeof row.created_at!=='string'||!Number.isFinite(Date.parse(row.created_at)))throw invalid();
  platformId(row.event_id);
  const accepted=processingView(row.accepted,target),current=processingView(row.current,target);
  if(!accepted.cancel_requested||!current.cancel_requested||current.state_revision<accepted.state_revision)throw invalid();
  return {...row,accepted,current} as unknown as CancellationReceipt;
}

/** Recovery stores identifiers only. Unknown writes are read back, never automatically repeated. */
export class ContentProcessingClient {
  private pendingWrite:Pending|null=null;
  private changing=false;
  private storageFault=false;
  constructor(private transport:Transport,private token:MemoryAccessToken=accessToken,private storage?:RecoveryStorage){
    try{
      const raw=storage?.getItem(KEY);
      if(raw){const row=object(JSON.parse(raw));exact(row,['actor','asset','intent','key','action']);
        for(const key of ['actor','asset','intent','key'])platformId(row[key]);
        if(row.action!=='register'&&row.action!=='cancel')throw invalid();
        this.pendingWrite=row as unknown as Pending;
      }
    }catch{try{storage?.removeItem(KEY);}catch{this.storageFault=true;}}
  }
  pending(){return this.pendingWrite;}
  private remember(value:Pending|null){
    if(!this.storage||this.storageFault)throw new DataError('validation','无法保留核实标识，未发送新的处理命令');
    try{if(value)this.storage.setItem(KEY,JSON.stringify(value));else this.storage.removeItem(KEY);}
    catch{throw new DataError('validation','无法更新核实标识，请保留页面并核实原请求');}
    this.pendingWrite=value;
  }
  private async request(path:string,method='GET',body?:unknown){
    const session=this.token.snapshot();const value=await this.transport.request(path,method,body);
    if(session!==this.token.snapshot())throw changed();return value;
  }
  private async actor(){
    const row=object(await this.request('/access/session'));
    if(row.subject_type!=='human')throw new DataError('permission','处理操作需要当前人员');
    return platformId(row.subject_id);
  }
  async read(target:ProcessingTarget){return processingView(await this.request(base(target)),target);}
  register(target:ProcessingTarget){return this.change(target,'register');}
  cancel(target:ProcessingTarget,revision:number){integer(revision,1);return this.change(target,'cancel',revision);}
  private async change(target:ProcessingTarget,action:'register'|'cancel',revision?:number){
    const path=base(target),session=this.token.snapshot();
    if(this.changing||this.pendingWrite)throw new DataError('conflict','请先核实上一条处理命令');
    this.changing=true;
    try{
      const actor=await this.actor();if(session!==this.token.snapshot())throw changed();
      const pending:Pending={actor,asset:target.asset,intent:target.intent,key:randomId(),action};
      this.remember(pending);
      try{
        const raw=await this.request(path+(action==='cancel'?'/cancel':''),'POST',{
          idempotency_key:pending.key,...(action==='cancel'?{expected_revision:revision}:{}),
        });
        const value=processingView(raw,target);
        if(action==='cancel'&&!value.cancel_requested)throw invalid();
        this.remember(null);return value;
      }catch(error){
        if(this.pendingWrite===pending&&session===this.token.snapshot()&&error instanceof HttpResponseError&&error.status>=400&&error.status<500)this.remember(null);
        throw error;
      }
    }finally{this.changing=false;}
  }
  async recover(target:ProcessingTarget):Promise<ProcessingView>{
    const p=this.pendingWrite,session=this.token.snapshot();
    if(!p||p.asset!==target.asset||p.intent!==target.intent||this.changing)throw new DataError('conflict','没有此请求的待核实命令');
    this.changing=true;
    try{
      const actor=await this.actor();if(session!==this.token.snapshot()||this.pendingWrite!==p)throw changed();
      if(actor!==p.actor){this.remember(null);throw new DataError('permission','当前人员不是该命令的发起者');}
      const value=p.action==='register'?await this.read(target):receipt(await this.request(base(target)+'/command-receipts/'+p.key),target,p.key).current;
      if(session!==this.token.snapshot()||this.pendingWrite!==p)throw changed();
      this.remember(null);return value;
      // Including 404: absence is not proof an in-flight write cannot still commit.
    }finally{this.changing=false;}
  }
}
