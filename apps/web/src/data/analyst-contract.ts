import type { BusinessBlueprint,BusinessDto,BusinessVersion,ModelingOperation,Proposal,Readiness,RegistryResource,Resolution,ResourceKind,RuntimeDefinition } from './business-modeling-contract';

/** Platform Analyst wire facts; neither a browser-nominated actor nor a model-result command. */
export interface AnalystStart {name:string;goal:string;channel:'web'|'h5';idempotency_key:string}
export interface AnalystMessageRequest {expected_conversation_revision:number;expected_business_revision:number;idempotency_key:string;text:string}
export interface AnalystCancellationRequest {expected_conversation_revision:number;expected_turn_revision:number}
export interface AnalystArchiveRequest {expected_conversation_revision:number}
export interface AnalystRevisionRequest {expected_conversation_revision:number;expected_business_revision:number}
export interface AnalystConfirmationRequest extends AnalystRevisionRequest {proposal_id:string;idempotency_key:string}
export interface AnalystRejectionRequest extends AnalystRevisionRequest {proposal_id:string}
export interface AnalystBindingRequest extends AnalystRevisionRequest {requirement_id:string;resource_id:string;resource_version:string}
export interface AnalystResource extends RegistryResource {contract_digest?:string}
export interface AnalystResolution extends Omit<Resolution,'candidates'|'resource'> {candidates:AnalystResource[];resource:AnalystResource|null}
export interface AnalystConfirmation {id:string;conversation_id:string;turn_id:string;business_id:string;proposal_id:string;actor_id:string;request:AnalystConfirmationRequest;request_hash:string;business_revision:number;trace_id:string;created_at:string}
export type AnalystOperation=ModelingOperation|{kind:'set_capabilities';value:BusinessBlueprint['capabilities']}|{kind:'set_runtime_definition';value:RuntimeDefinition};
export interface AnalystProposal extends Omit<Proposal,'interview'> {interview:{statement:string;operations:AnalystOperation[]}}
export interface AnalystConversation {id:string;owner_id:string;business_id:string;request:AnalystStart;request_hash:string;revision:number;status:'active'|'archived';trace_id:string;created_at:string;updated_at:string}
export interface AnalystMessage {id:string;conversation_id:string;turn_id:string;owner_id:string;role:'user'|'assistant';text:string;created_at:string}
export interface AnalystGenerationContext {pool_kind:'platform_ai';task:'business_modeling';model_policy_ref:'s5-platform-modeling-test@1';evidence_kind:'test_adapter';business_id:string;business_revision:number;authoritative_draft:BusinessBlueprint;message:AnalystMessage;conversation_history:AnalystMessage[]}
export interface AnalystGenerationJob {id:string;turn_id:string;context_hash:string;context:AnalystGenerationContext}
export interface LegacyAnalystTurn {execution_kind?:never;id:string;conversation_id:string;owner_id:string;business_id:string;request:AnalystMessageRequest;input_hash:string;message_id:string;revision:number;status:'accepted'|'generating'|'questions'|'proposal'|'cancelled'|'failed';evidence_kind:'test_adapter';job:AnalystGenerationJob|null;questions:string[];proposal_id:string|null;result_hash:string|null;trace_id:string;created_at:string;updated_at:string}

export interface AnalystPendingProposal {id:string;business_id:string;base_revision:number;status:'pending';interview:AnalystProposal['interview']}
export type ProviderAnalystContext=Omit<AnalystGenerationContext,'model_policy_ref'|'evidence_kind'>&{schema_version:'provider-analyst-context/1';pending_proposal?:AnalystPendingProposal|null};
export interface ProviderAnalystJob {id:string;turn_id:string;context_hash:string;context:ProviderAnalystContext;provider_admission_id:string;context_canonical:string}
export type ProviderEvidenceKind='real_provider'|'synthetic_transport';
export interface AnalystQuestionOption {id:string;label:string;description?:string}
export interface AnalystQuestionItem {id:string;question:string;options:AnalystQuestionOption[]}
export interface AnalystQuestionSet {schema_version:'analyst-question-set/1';items:AnalystQuestionItem[]}
export interface ProviderAnalystResult {job_id:string;turn_id:string;context_hash:string;response:{kind:'questions';questions:string[];question_set?:AnalystQuestionSet}|{kind:'interview';interview:AnalystProposal['interview']};receipt:{claim_id:string;evidence_kind:ProviderEvidenceKind};output_canonical:string;reply?:true}
export interface ProviderAnalystTurn extends Omit<LegacyAnalystTurn,'execution_kind'|'status'|'evidence_kind'|'job'> {execution_kind:'provider_execution';status:Exclude<LegacyAnalystTurn['status'],'accepted'>;evidence_kind:ProviderEvidenceKind|null;job:ProviderAnalystJob;provider_result:ProviderAnalystResult|null;provider_result_canonical:string|null;failure?:{code:string}}
export type AnalystTurn=LegacyAnalystTurn|ProviderAnalystTurn;
/** Read-only execution evidence. This does not change the retained Turn or authorize a retry. */
export interface AnalystExecutionStatus {conversation_id:string;turn_id:string;turn_revision:number;execution_state:'not_started'|'pending'|'unknown'|'blocked'|'result_pending'|'completed';diagnostic_code:null|'invalid_key'|'timeout'|'provider_rejected'|'unknown';completed_at:string|null;failure_code?:string;failure_detail?:string;phase?:'routing'}

export interface AnalystRepository {
 start(request:AnalystStart):Promise<AnalystConversation>;
 get(id:string):Promise<AnalystConversation>;
 list(businessId:string):Promise<AnalystConversation[]>;
 send(conversation:AnalystConversation,request:AnalystMessageRequest):Promise<AnalystTurn>;
 turn(conversation:AnalystConversation,turnId:string):Promise<AnalystTurn>;
 executionStatus(conversation:AnalystConversation,turn:AnalystTurn):Promise<AnalystExecutionStatus>;
 messages(conversation:AnalystConversation):Promise<AnalystMessage[]>;
 cancel(conversation:AnalystConversation,turnId:string,request:AnalystCancellationRequest):Promise<AnalystTurn>;
 archive(conversation:AnalystConversation,request:AnalystArchiveRequest):Promise<AnalystConversation>;
 proposal(conversation:AnalystConversation,turnId:string):Promise<AnalystProposal>;
 confirm(conversation:AnalystConversation,turnId:string,request:AnalystConfirmationRequest):Promise<AnalystConfirmation>;
 reject(conversation:AnalystConversation,turnId:string,request:AnalystRejectionRequest):Promise<AnalystProposal>;
 resources(conversation:AnalystConversation,kind:ResourceKind,query?:string):Promise<AnalystResolution>;
 readiness(conversation:AnalystConversation):Promise<Readiness>;
 bind(conversation:AnalystConversation,request:AnalystBindingRequest):Promise<BusinessDto>;
 freeze(conversation:AnalystConversation,request:AnalystRevisionRequest):Promise<BusinessVersion>;
}
