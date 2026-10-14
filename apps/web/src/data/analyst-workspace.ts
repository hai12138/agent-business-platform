import type { AnalystConversation,AnalystProposal,AnalystRepository,AnalystResource,AnalystStart,AnalystTurn } from './analyst-contract';
import type { BusinessBlueprint,ResourceKind } from './business-modeling-contract';
import { DataError,type RecordModel } from './contracts';
import { decodeBlueprint } from './business-api';
import { AnalystHttpRepository } from './analyst-api';
import { AnalystMockRepository,type AnalystPreviewGenerator } from './analyst-mock';
import type { PlatformService } from './service';

/** Stored definition only; a proposed snapshot never silently replaces the current Draft. */
export function analystDraftDefinition(record:RecordModel):BusinessBlueprint{
 if(record.module!=='businesses'||typeof record.fields.s2_blueprint!=='string')throw new DataError('validation','需要已保存的业务分析草稿');
 try{return decodeBlueprint(JSON.parse(record.fields.s2_blueprint));}catch{throw new DataError('validation','业务分析草稿定义无效，请重新读取');}
}

/** Explicit repository composition: no automatic retry, model upload, or permission inference. */
export class AnalystWorkspaceService {
 constructor(readonly repository:AnalystRepository,private readonly accepted?:(conversation:AnalystConversation,turn:AnalystTurn)=>void){}
 start(request:AnalystStart){return this.repository.start(request);}
 get(id:string){return this.repository.get(id);}
 list(businessId:string){return this.repository.list(businessId);}
 async send(conversation:AnalystConversation,businessRevision:number,text:string,idempotencyKey:string){
  const turn=await this.repository.send(conversation,{expected_conversation_revision:conversation.revision,expected_business_revision:businessRevision,idempotency_key:idempotencyKey,text});
  if(turn.status==='accepted')this.accepted?.(conversation,turn);return turn;
 }
 turn(conversation:AnalystConversation,turnId:string){return this.repository.turn(conversation,turnId);}
 executionStatus(conversation:AnalystConversation,turn:AnalystTurn){return this.repository.executionStatus(conversation,turn);}
 messages(conversation:AnalystConversation){return this.repository.messages(conversation);}
 cancel(conversation:AnalystConversation,turn:AnalystTurn){return this.repository.cancel(conversation,turn.id,{expected_conversation_revision:conversation.revision,expected_turn_revision:turn.revision});}
 archive(conversation:AnalystConversation){return this.repository.archive(conversation,{expected_conversation_revision:conversation.revision});}
 async proposal(conversation:AnalystConversation,turn:AnalystTurn){const proposal=await this.repository.proposal(conversation,turn.id);if(proposal.id!==turn.proposal_id)throw new DataError('validation','提案不属于当前分析轮次');return proposal;}
 confirm(conversation:AnalystConversation,turn:AnalystTurn,proposal:AnalystProposal,businessRevision:number,key:string){
  if(proposal.id!==turn.proposal_id||proposal.business_id!==conversation.business_id||proposal.status!=='pending'||proposal.base_revision!==businessRevision)throw new DataError('conflict','请重新读取当前提案和业务修订后确认');
  return this.repository.confirm(conversation,turn.id,{proposal_id:proposal.id,expected_conversation_revision:conversation.revision,expected_business_revision:businessRevision,idempotency_key:key});
 }
 reject(conversation:AnalystConversation,turn:AnalystTurn,proposal:AnalystProposal,businessRevision:number){
  if(proposal.id!==turn.proposal_id||proposal.business_id!==conversation.business_id||proposal.status!=='pending')throw new DataError('conflict','请选择当前尚未确认的分析提案');
  return this.repository.reject(conversation,turn.id,{proposal_id:proposal.id,expected_conversation_revision:conversation.revision,expected_business_revision:businessRevision});
 }
 resources(conversation:AnalystConversation,kind:ResourceKind,query=''){return this.repository.resources(conversation,kind,query);}
 readiness(conversation:AnalystConversation){return this.repository.readiness(conversation);}
 bind(conversation:AnalystConversation,businessRevision:number,requirementId:string,resource:AnalystResource){return this.repository.bind(conversation,{expected_conversation_revision:conversation.revision,expected_business_revision:businessRevision,requirement_id:requirementId,resource_id:resource.id,resource_version:resource.version});}
 freeze(conversation:AnalystConversation,businessRevision:number){return this.repository.freeze(conversation,{expected_conversation_revision:conversation.revision,expected_business_revision:businessRevision});}
}

/** Synthetic identity and worker options apply only to Mock/Hybrid, never to API authority. */
export interface AnalystPreviewOptions {ownerId?:string;generator?:AnalystPreviewGenerator;schedule?:(work:()=>Promise<void>)=>void}
export function createAnalystWorkspace(data:PlatformService,preview:AnalystPreviewOptions={}):AnalystWorkspaceService{
 if(data.modeFor('businesses')==='api')return new AnalystWorkspaceService(new AnalystHttpRepository(data.http));
 const repository=new AnalystMockRepository(data.mock,preview.ownerId??'a5100000-0000-4000-8000-000000000030',preview.generator);
 const schedule=preview.schedule??(work=>{queueMicrotask(()=>{void work().catch(()=>undefined);});});
 return new AnalystWorkspaceService(repository,(conversation,turn)=>{schedule(async()=>{await repository.runPending(conversation,turn.id);});});
}
