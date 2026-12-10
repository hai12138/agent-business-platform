import {accessToken,platformId,type MemoryAccessToken} from './access';
import {ContentClient,type ContentCapabilities} from './content';
import {DataError,HttpResponseError} from './contracts';
import type {StoragePort} from './mock';
import { randomId } from './webcrypto';

interface Transport {request(path:string,method?:string,body?:unknown):Promise<unknown>;download?(path:string):Promise<Blob>}
interface AttachmentBase {id:string;file_id:string;file_sha256:string;purpose:string;revision:1|2;state:'attached'|'removed';created_at:string;removed_at:string|null;file_name?:string|null;media_type?:string|null;byte_length?:number|null}
export type Attachment = AttachmentBase & ({conversation_id:string;owner_id:string;agent_version_id:string;agent_hash:string}|{instance_id:string;creator_id:string;business_id:string;business_version_id:string;business_hash:string});
type Receipt = {idempotency_key:string;operation:'attach'|'remove';attachment_id:string;accepted_revision:1|2;event_id:string;created_at:string} & ({conversation_id:string}|{instance_id:string});
interface Pending {actor:string;context:string;revision:number;stage:'upload'|'ready'|'attach'|'remove';key:string;file:string|null;attachment:string|null}
const invalid=()=>new DataError('validation','附件响应或恢复标识无效');
function object(value:unknown):Record<string,unknown>{if(!value||typeof value!=='object'||Array.isArray(value))throw invalid();return value as Record<string,unknown>;}
const positive=(value:unknown)=>{if(typeof value!=='number'||!Number.isSafeInteger(value)||value<1)throw invalid();return value;};

/** Context-bound association only. No Knowledge, provider or automatic resend path. */
export class AttachmentClient {
  private saved:Pending|null=null;
  private storageKey:string;
  private busy=false;
  private generation:number;
  constructor(private transport:Transport,readonly context:string,readonly actor:string,private storage:StoragePort,private token:MemoryAccessToken=accessToken,readonly kind:'conversation'|'instance'='conversation'){
    this.generation=token.snapshot();platformId(context);platformId(actor);this.storageKey=(kind==='instance'?'abp.instance-attachment.v1.':'abp.attachment.v1.')+actor+'.'+context;
    const stored=storage.getItem(this.storageKey);
    if(stored){const row=object(JSON.parse(stored));if(Object.keys(row).length!==7||row.actor!==actor||row.context!==context||!['upload','ready','attach','remove'].includes(String(row.stage)))throw invalid();platformId(row.key);positive(row.revision);if(row.file!==null)platformId(row.file);if(row.attachment!==null)platformId(row.attachment);if((row.stage==='ready'||row.stage==='attach')&&row.file===null||row.stage==='remove'&&row.attachment===null)throw invalid();this.saved=row as unknown as Pending;}
  }
  pending(){return this.saved?.stage??null;}
  private save(value:Pending|null){this.storage.setItem(this.storageKey,value?JSON.stringify(value):'');this.saved=value;}
  private async read(path:string,method='GET',body?:unknown){if(this.generation!==this.token.snapshot())throw new DataError('permission','身份已变化，请重新读取');const result=await this.transport.request(path,method,body);if(this.generation!==this.token.snapshot())throw new DataError('permission','身份已变化，请重新读取');return result;}
  private async authorize(){const row=object(await this.read('/access/session'));if(row.subject_type!=='human'||row.subject_id!==this.actor)throw new DataError('permission','当前身份不是附件操作发起人');}
  private path(){return (this.kind==='instance'?'/business-instances/':'/conversations/')+this.context;}
  canRemove(row:Attachment){return 'creator_id' in row?row.creator_id===this.actor:row.owner_id===this.actor;}
  private revision(value:unknown){const row=object(value);if(row.id!==this.context)throw invalid();if(this.kind==='instance'){platformId(row.business_id);platformId(row.version_id);platformId(row.applicant_id);if(!['starting','running','intervention_required','completed','cancelled'].includes(String(row.workflow_state)))throw invalid();return ['completed','cancelled'].includes(String(row.workflow_state))?null:positive(row.revision);}if(row.owner_id!==this.actor||!['active','archived'].includes(String(row.status)))throw invalid();return row.status==='active'?positive(row.revision):null;}
  private record(value:unknown){const row=object(value);for(const key of ['id','file_id',...(this.kind==='instance'?['instance_id','creator_id','business_id','business_version_id']:['conversation_id','owner_id','agent_version_id'])])platformId(row[key]);const matches=this.kind==='instance'?row.instance_id===this.context&&(/^[a-f0-9]{64}$/).test(String(row.business_hash)):row.conversation_id===this.context&&row.owner_id===this.actor&&(/^[a-f0-9]{64}$/).test(String(row.agent_hash));if(!matches||!(/^[a-f0-9]{64}$/).test(String(row.file_sha256))||typeof row.purpose!=='string'||typeof row.created_at!=='string'||!((row.state==='attached'&&row.revision===1&&row.removed_at===null)||(row.state==='removed'&&row.revision===2&&typeof row.removed_at==='string')))throw invalid();return row as unknown as Attachment;}
  private receipt(value:unknown,p:Pending){const row=object(value);platformId(row.attachment_id);platformId(row.event_id);if(row.idempotency_key!==p.key||row[this.kind==='instance'?'instance_id':'conversation_id']!==this.context||row.operation!==p.stage||row.accepted_revision!==(p.stage==='attach'?1:2)||p.attachment&&row.attachment_id!==p.attachment||typeof row.created_at!=='string')throw invalid();return row as unknown as Receipt;}
  async currentRevision(){await this.authorize();return this.revision(await this.read(this.path()));}
  async page(){await this.authorize();const row=object(await this.read(this.path()+'/attachments?limit=100&offset=0'));if(!Array.isArray(row.items)||row.items.length>100||row.next_offset!==null)throw invalid();return row.items.map(value=>this.record(value));}
  async download(row:Attachment){await this.authorize();this.record(row);if(!this.transport.download||row.state!=='attached')throw invalid();const result=await this.transport.download(this.path()+'/attachments/'+row.id+'/content');if(this.generation!==this.token.snapshot())throw new DataError('permission','身份已变化，下载已丢弃');return result;}
  async upload(file:File,caps:ContentCapabilities,revision:number){
    if(this.saved||this.busy)throw new DataError('conflict','请先完成已有附件核实');this.busy=true;
    try{await this.authorize();const context=object(await this.read(this.path()));if(this.revision(context)!==revision)throw new DataError('conflict','原上下文状态或修订已变化，文件未上传');const p:Pending={actor:this.actor,context:this.context,revision:positive(revision),stage:'upload',key:randomId(),file:null,attachment:null};this.save(p);
      const client=new ContentClient({request:(path,method,body)=>this.read(path,method,body)},this.token);let accepted=false;
      try{const result=await client.upload(file,caps,'TEST',p.key,'attachment');accepted=true;this.save({...p,stage:'ready',file:result.resource_id});}
      catch(error){if(!accepted&&!client.pending())this.save(null);throw error;}
    }finally{this.busy=false;}
  }
  async readyFile(){await this.authorize();await this.read(this.path());const p=this.saved;if(!p?.file||p.stage!=='ready')throw invalid();const file=await new ContentClient({request:(path,method,body)=>this.read(path,method,body)},this.token).file(p.file);if(file.disabled||file.environment!=='TEST')throw new DataError('permission','文件当前不可用');return file;}
  async attach(purpose:string){const p=this.saved;if(p?.stage!=='ready'||!p.file||!purpose.trim()||purpose.length>500)throw invalid();await this.write({...p,stage:'attach',key:randomId()},{file_id:p.file,purpose});}
  async remove(row:Attachment,revision:number){if(this.saved)throw new DataError('conflict','请先核实已有操作');this.record(row);if(row.state!=='attached'||!this.canRemove(row))throw invalid();await this.write({actor:this.actor,context:this.context,revision:positive(revision),stage:'remove',key:randomId(),file:row.file_id,attachment:row.id},{expected_revision:row.revision});}
  private async write(p:Pending,body:object){if(this.busy)throw new DataError('conflict','操作正在核实');this.busy=true;try{await this.authorize();this.save(p);try{this.receipt(await this.read(this.path()+'/attachments'+(p.stage==='remove'?'/'+p.attachment+'/remove':''),'POST',{...body,[this.kind==='instance'?'expected_instance_revision':'expected_conversation_revision']:p.revision,idempotency_key:p.key}),p);this.save(null);}catch(error){if(error instanceof HttpResponseError&&error.status<500)this.save(p.stage==='attach'?{...p,stage:'ready'}:null);throw error;}}finally{this.busy=false;}}
  async recover(){if(this.busy)throw new DataError('conflict','操作正在核实');const p=this.saved;if(!p||p.stage==='ready')return;this.busy=true;try{await this.authorize();await this.read(this.path());try{if(p.stage==='upload'){const row=object(await this.read('/content-command-receipts/'+p.key+'?operation=file.create&scope_id=00000000-0000-0000-0000-000000000000'));if(row.operation!=='file.create'||row.idempotency_key!==p.key||row.resource_id!==row.target_id||row.accepted_revision!==null)throw invalid();platformId(row.resource_id);this.save({...p,stage:'ready',file:row.resource_id as string});}else{this.receipt(await this.read(this.path()+'/attachment-receipts/'+p.key+'?operation='+p.stage),p);this.save(null);}}catch(error){if(error instanceof HttpResponseError&&error.status===404)this.save(p.stage==='attach'?{...p,stage:'ready'}:null);throw error;}}finally{this.busy=false;}}
  cancel(){if(this.busy||this.saved&&this.saved.stage!=='ready')throw new DataError('conflict','结果未知，请先查回执');this.save(null);}
}
