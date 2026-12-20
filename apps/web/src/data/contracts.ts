/** Frontend v1 contracts. View models are adapted separately from S1 HTTP DTOs. */
export type Module = 'users' | 'providers' | 'bindings' | 'organizations' | 'units' | 'memberships' | 'platform-roles' | 'business-roles' | 'audit' | 'businesses' | 'agents' | 'knowledge' | 'requirements' | 'data-sources' | 'capabilities' | 'events' | 'plugins' | 'assets' | 'tests' | 'deployments' | 'channels' | 'instances' | 'work' | 'traces' | 'models' | 'policies' | 'revisions' | 'proposals' | 'documents' | 'messages' | 'interactions';
export type DataMode = 'mock' | 'hybrid' | 'api';
export type ConversationScenario = 'normal' | 'action' | 'approval' | 'error';
export interface InteractionField { key: string; label: string; type: 'text'|'number'|'select'|'date'|'file'; required?: boolean; readonly?: boolean; options?: string[]; value?: Scalar; min?:number; max?:number; integer?:boolean; precision?:number; pattern?:string; compute?:{operation:'multiply';fields:string[]} }
export interface InteractionSchema { title: string; fields: InteractionField[]; summaryFields?:string[]; columns: string[]; rows: Scalar[][]; actionLabel: string }
export type Scalar = string | number | boolean;
export interface RecordModel {
  id: string; module: Module; name: string; status: string; description: string;
  revision: number; updatedAt: string; source: 'mock' | 'api';
  fields: Record<string, Scalar>; links: string[];
}
export type RecordInput = Pick<RecordModel, 'name' | 'description' | 'fields'> & { status?: string; links?: string[] };
export interface RepositoryMutation { updates: readonly RecordModel[]; creates: readonly {module:Module;id:string;input:RecordInput}[]; checks?: readonly Pick<RecordModel,'module'|'id'|'revision'>[] }
export interface MutationResult {updated:RecordModel[];created:RecordModel[]}
export interface Repository {
  list(module: Module): Promise<RecordModel[]>;
  get(module: Module, id: string): Promise<RecordModel>;
  create(module: Module, input: RecordInput): Promise<RecordModel>;
  update(record: RecordModel): Promise<RecordModel>;
  updateMany(records: readonly RecordModel[]): Promise<RecordModel[]>;
  commit(mutation:RepositoryMutation):Promise<MutationResult>;
  remove(record: RecordModel): Promise<void>;
}
export class DataError extends Error {
  constructor(public readonly code: 'unsupported' | 'not_found' | 'conflict' | 'validation' | 'permission' | 'network', message: string) { super(message); this.name = 'DataError'; }
}
/** Only bounded status/reason metadata; never propagate raw server/engine response bodies. */
export const releaseConflictCodes = ['release_channel_not_declared', 'release_channel_unverified', 'release_audience_widening', 'release_preflight_blocked', 'release_revision_conflict', 'release_source_revision_conflict', 'release_channel_target_mismatch', 'release_channel_exists', 'release_channel_unbound', 'release_rollback_target_not_in_history'] as const;
export type ReleaseConflictCode = typeof releaseConflictCodes[number];
export const accountReasonCodes = ['account_username_exists','account_binding_unconfirmed','account_not_found','identity_admin_unavailable','last_administrator','account_role_unavailable','super_admin_required','administrator_required','super_admin_protected','cannot_operate_on_self'] as const;
export type AccountReasonCode = typeof accountReasonCodes[number];
export type MembershipReasonCode = 'membership_not_active'|'primary_membership_changed'|'cannot_delete_self'|'last_installation_admin'|'person_has_open_tasks'|'person_already_deleted'|'unit_has_children'|'unit_has_active_members'|'organization_has_units';
export const runtimeReasonCodes=['required_business_field','file_field_requires_instance','attachment_not_on_instance','attachment_referenced_by_field','instance_already_ended','instance_not_terminable','instance_not_test_environment','instance_command_pending','instance_revision_conflict','invalid_field_type','field_too_long','field_too_short','invalid_choice','reference_value_unknown','reference_check_unavailable','action_target_mismatch','invalid_action_request','reason_required','invalid_comment_encoding','target_human_not_eligible','task_action_not_available','nested_delegation_prohibited','participant_placement_required','task_not_releasable'] as const;
export type RuntimeReasonCode=typeof runtimeReasonCodes[number];
export const inProgressCodes=['routing_evaluation_in_progress','routing_case_generation_in_progress','instruction_repair_in_progress','routing_evaluation_run_incomplete','routing_evaluation_chat_pending','routing_evaluation_case_has_no_conversation'] as const;
export type KnowledgeSetupCode='model_not_found'|'model_not_embedding'|'model_no_dimensions'|'model_no_credential'|'model_credential_changed'|'model_address_invalid'|'knowledge_engine_unready'|'knowledge_already_enabled'|'knowledge_setup_unavailable'|'knowledge_setup_busy'|'knowledge_setup_failed';
export const knowledgeSetupCodes:readonly KnowledgeSetupCode[]=['model_not_found','model_not_embedding','model_no_dimensions','model_no_credential','model_credential_changed','model_address_invalid','knowledge_engine_unready','knowledge_already_enabled','knowledge_setup_unavailable','knowledge_setup_busy','knowledge_setup_failed'];
export type ModelDeleteCode='model_delete_in_use_agent'|'model_delete_knowledge_embedding'|'model_delete_purpose_default';
export const modelDeleteCodes:readonly ModelDeleteCode[]=['model_delete_in_use_agent','model_delete_knowledge_embedding','model_delete_purpose_default'];
export type HttpReasonCode=RuntimeReasonCode|'data_access_requires_frozen_version'|typeof inProgressCodes[number]|'authoritative_dependencies_required'|'analyst_scope_denied'|'access_denied'|'provider_egress_denied'|'identity_provider_unavailable'|'connection_test_busy'|'tenant_not_allowed'|'tenant_selection_required'|'cross_tenant_reference'|ReleaseConflictCode|AccountReasonCode|MembershipReasonCode|KnowledgeSetupCode|ModelDeleteCode;
export class HttpResponseError extends DataError {
  constructor(public readonly status:number,code:DataError['code'],message:string,public readonly reasonCode?:HttpReasonCode,public readonly openTasks?:number){super(code,message);this.name='HttpResponseError';}
}
export interface PlatformUserDto { id: string; status: 'enabled' | 'disabled'; principal_kind: 'human'; created_at: string; updated_at: string }
export interface ProviderDto { id: string; name: string; issuer: string; status: string; created_at: string; updated_at: string }
export interface BindingDto { id: string; platform_user_id: string; identity_provider_id: string; subject: string; status: string; created_at: string; unbound_at: string | null }
export interface OrganizationDto { id: string; name: string; code: string; status: string; created_at: string; updated_at: string }
export interface UnitDto extends OrganizationDto { organization_id: string; parent_id: string | null; sort_order: number }
export interface MembershipDto { id: string; platform_user_id: string; organization_unit_id: string; membership_type: string; status: string; is_primary: boolean; effective_from: string; effective_to: string | null; created_at: string; updated_at: string }
