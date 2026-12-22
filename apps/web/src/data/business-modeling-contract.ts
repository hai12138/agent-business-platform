/** Additive S2 wire contract. Human facts stay separate from view projections and Mock records. */
import type { PluginRuntimeConfiguration } from './plugin-runtime-contract';
export type ResourceKind = 'business_role'|'data_source'|'enterprise_capability'|'model'|'credential'|'service_identity'|'knowledge_asset'|'plugin'|'channel'|'business_permission_policy'|'data_egress_policy';
export interface ResourceReference {resource_id:string;version:string}
export interface Requirement {id:string;kind:ResourceKind;description:string;source_node_id:string|null;origin:'blueprint_analysis'|'business_interview';mandatory:boolean;confirmed:boolean}
export interface ResourceBinding {requirement_id:string;reference:ResourceReference;confirmed_by:string;confirmed_at:string}
export interface Metadata {name:string;purpose:string}
export interface DataField {id:string;name:string;code?:string|null;field_type:'text'|'integer'|'decimal'|'boolean'|'date'|'datetime'|'choice'|'file';required:boolean;validation:{minimum:number|null;maximum:number|null;min_length:number|null;max_length:number|null;choices:string[]};classification:'Public'|'Internal'|'Sensitive'|'Restricted';source:{kind:'PlatformOwned'|'ExternalReference'|'Snapshot'|'ControlledSync';source:ResourceReference|null;external_key:string|null;sync_direction:'inbound'|'outbound'|null};egress_policy:ResourceReference|null}
export interface UiField {field_id:string;label:string;section:string;order:number;visible:boolean;editable:boolean;node_ids?:string[];restricted?:boolean}
export interface Condition {field_id:string;operator:'eq'|'ne'|'gt'|'gte'|'lt'|'lte'|'in'|'present';value:string|number|boolean|string[]|null}
export interface Rule {id:string;name:string;group:string;revision:number;match:'all'|'any';conditions:Condition[];decision:string}
export interface BusinessStatus {id:string;code:string;label:string;initial:boolean;terminal:boolean;display_tone:'neutral'|'info'|'success'|'warning'|'danger'}
export interface Transition {from_id:string;to_id:string;workflow_node_id:string|null;rule_id:string|null}
export interface WorkflowNode {id:string;name:string;kind:'start'|'end'|'human_task'|'capability'|'gateway'|'timer';role_requirement_id:string|null;capability_requirement_id:string|null;permission_policy:ResourceReference|null;knowledge_needs:string[];role_need:string|null;capability_need:string|null;execution_mode?:'internal'|'external'|'hybrid';precondition_rule_id?:string|null;timer_duration_seconds?:number}
export interface Workflow {id:string;revision:number;bpmn_xml:string;nodes:WorkflowNode[]}
export interface Configuration {
 plugins:{plugin:ResourceReference;settings:{name:string;value:string|number|boolean}[];credential:ResourceReference|null}[];
 triggers:{kind:'manual'|'event'|'schedule';name:string;event_name:string|null;schedule:string|null;timezone:string}[];
 sla:{node_id:string;deadline_minutes:number;calendar:ResourceReference|null}[];
 notifications:{event_name:string;channel:ResourceReference;message:string}[];
 metrics:{id:string;name:string;aggregate:'count'|'sum'|'average'|'minimum'|'maximum';field_id:string|null}[];
 views:{id:string;name:string;field_ids:string[];status_ids:string[]}[];
}
interface CapabilityDeclarationFields {id:string;version:string;name:string;kind:'Query'|'Action';input_fields:string[];output_fields:string[];semantics:string;side_effects:string;intent:'sync'|'async';capability_requirement_ids:string[]}
export interface CapabilityDeclaration extends CapabilityDeclarationFields {authorization:ResourceReference;authorization_requirement?:never}
/** Immutable definition requirements do not confer an S1 execution grant. */
export interface CapabilityAuthorizationRequirement {resource_type:'business_capability';action:'query'|'action';any_of_roles?:ResourceReference[];any_of_subjects?:import('./subjects').SubjectModel[];scope:import('./access').DataScope;resource_ids:string[];workflow_operation?:'start'|import('./workflow-runtime-contract').RuntimeActionName}
export interface CapabilityDeclarationV4 extends CapabilityDeclarationFields {authorization?:never;authorization_requirement:CapabilityAuthorizationRequirement}
export interface CapabilityReference {capability_id:string;version:number}
export interface ProviderReference {source_id:string;binding_id:string;revision:number}
export interface MappingDefinition {fields:{source:(string|number)[];target:string;transform:'identity'|'trim'|'mask_phone';required:boolean}[]}
export interface CapabilityValueSchema {type:'object'|'array'|'string'|'integer'|'number'|'boolean'|'null';properties:Record<string,CapabilityValueSchema>;required:string[];items:CapabilityValueSchema|null;additionalProperties:false;maxLength:number;maxItems:number}
export interface CapabilityContract {
 schema_version:'1';kind:'Query'|'Action'|'Event';semantics:string;side_effect:'none'|'external_write'|'external_event';risk:'low'|'medium'|'high';classification:'Public'|'Internal'|'Sensitive'|'Restricted';authorization_action:'query'|'action'|'subscribe';provider:ProviderReference;environment:'TEST';input_schema:CapabilityValueSchema;output_schema:CapabilityValueSchema;intent:'sync'|'async';idempotency:'none'|'provider_key'|'verify_before_retry';timeout_seconds:number;max_query_retries:number;
 verification:{field_path:string[];expected:string|number|boolean;query:CapabilityReference|null;query_input?:MappingDefinition;query_output?:MappingDefinition;query_correlation_path?:string[]}|null;
 event:{name:string;signature_required:true;freshness_seconds:number;correlation:'invocation_id';callback_provider?:ProviderReference}|null;
 compensatable:boolean;compensation:CapabilityReference|null;compensation_input?:MappingDefinition;
}
export interface CapabilityNodeDefinition {node_id:string;capability:CapabilityReference;contract:CapabilityContract;service_identity_id:string;input_mapping:MappingDefinition|null;result_mapping:MappingDefinition|null}
export interface CapabilityQueryRows {source:(string|number)[];item_mapping:MappingDefinition;max_rows:number}
export interface CapabilityQueryBinding {declaration_id:string;capability:CapabilityReference;contract:CapabilityContract;service_identity_id:string;input_mapping:MappingDefinition|null;result_mapping?:MappingDefinition;rows?:CapabilityQueryRows}
export interface CapabilityActionBinding {declaration_id:string;capability:CapabilityReference;contract:CapabilityContract;service_identity_id:string;input_mapping:MappingDefinition|null}
export interface HumanScope {role_ids?:string[];organization_unit_ids:string[];subjects?:import('./subjects').SubjectModel[]}
export type TaskActor='assignee'|'applicant'|'candidate'|'delegate'|'participant';
export interface RuntimeDefinition {
 human_tasks:{node_id:string;assignment:{mode:'designated'|'rule_based'|'pool'|'multi_person'|'any_one';user_ids:string[];applicant?:true;scope?:HumanScope;selections?:{rule_id:string;user_id:string}[]};actions:{action:import('./workflow-runtime-contract').RuntimeActionName;actor:TaskActor;outcome:string|null;target_node_id:string|null;confirmation:true;additional_actors?:TaskActor[];target_scope?:HumanScope;placement?:'before'|'after'|'parallel';rule_id?:string}[];forbid_self_approval:boolean;editable_field_ids:string[];time_limit?:import('./time-limit').TimeLimit}[];
 status_mappings:(Transition&{event:'instance.started'|'task.created'|'task.assigned'|'task.claimed'|'task.action_executed'|'task.completed'|'timer.fired'|'instance.completed'|'instance.failed'|'intervention.required';outcome:string|null})[];
 capability_nodes?:CapabilityNodeDefinition[]|null;
 capability_queries?:CapabilityQueryBinding[]|null;
 capability_actions?:CapabilityActionBinding[]|null;
 process_time_limit?:import('./time-limit').TimeLimit;
}
interface BlueprintFields {metadata:Metadata;requirements:Requirement[];bindings:ResourceBinding[];fields:DataField[];ui_fields:UiField[];workflow:Workflow|null;rules:Rule[];statuses:BusinessStatus[];transitions:Transition[];configuration:Configuration;permission_policies:ResourceReference[];summary_field_ids?:string[]}
export type BusinessBlueprint = BlueprintFields & (
 | {schema_version:'1';capabilities:CapabilityDeclaration[];runtime_definition?:never;plugin_runtime?:never}
 | {schema_version:'2';capabilities:CapabilityDeclaration[];runtime_definition:Omit<RuntimeDefinition,'capability_nodes'> & {capability_nodes?:never};plugin_runtime?:never}
 | {schema_version:'3';capabilities:CapabilityDeclaration[];runtime_definition:RuntimeDefinition;plugin_runtime?:never}
 | {schema_version:'4';capabilities:(CapabilityDeclaration|CapabilityDeclarationV4)[];runtime_definition:RuntimeDefinition;plugin_runtime?:never}
 | {schema_version:'5';capabilities:(CapabilityDeclaration|CapabilityDeclarationV4)[];runtime_definition:RuntimeDefinition;plugin_runtime:PluginRuntimeConfiguration}
);
export interface BusinessDto {id:string;draft_id:string;owner_id:string;revision:number;blueprint:BusinessBlueprint;created_at:string;updated_at:string}
export type ModelingOperation =
 | {kind:'set_capabilities';value:(CapabilityDeclaration|CapabilityDeclarationV4)[]}
 | {kind:'set_metadata';value:Metadata}
 | {kind:'set_workflow';value:Workflow}
 | {kind:'set_runtime_definition';value:RuntimeDefinition}
 | {kind:'set_data_schema';fields:DataField[];ui_fields:UiField[]}
 | {kind:'set_status_model';statuses:BusinessStatus[];transitions:Transition[]}
 | {kind:'set_rules';value:Rule[]}
 | {kind:'set_configuration';value:Configuration}
 | {kind:'set_plugin_runtime';value:PluginRuntimeConfiguration}
 | {kind:'detect_need';value:{kind:ResourceKind;description:string;mandatory:boolean}};
export interface Interview {statement:string;operations:ModelingOperation[]}
export interface Proposal {id:string;business_id:string;base_revision:number;interview:Interview;proposed:BusinessBlueprint;diff:{section:string;before:string;after:string}[];actor_id:string;created_at:string;trace_id:string;status:'pending'|'confirmed'|'rejected';provider:'deterministic'}
export interface RegistryResource {id:string;kind:ResourceKind;name:string;version:string;usable:boolean;published:boolean;coverage:string[];validity_verified:boolean;access_verified:boolean;evidence_origin:'authoritative'|'synthetic'}
export interface Resolution {state:'existing_resource'|'candidate'|'binding_proposal'|'missing_dependency'|'ambiguous_candidate'|'confirmed_binding';candidates:RegistryResource[];resource:RegistryResource|null}
export interface Readiness {facts:{key:string;state:'Confirmed'|'NeedsConfirmation'|'MissingDependency'|'Conflict'|'NotApplicable'|'Ready';detail:string;mandatory:boolean;requirement_state:string|null}[];design_ready:boolean;test_ready:boolean;production_ready:false;evidence_origin:'authoritative'|'synthetic'}
export interface Dependency {kind:string;resource_id:string;version:string;path:string}
export interface BusinessVersion {id:string;business_id:string;revision:number;blueprint:BusinessBlueprint;dependencies:Dependency[];readiness:Readiness;actor_id:string;trace_id:string;frozen_at:string;integrity_hash:string;status:'Frozen'}
export interface Revision {business_id:string;number:number;blueprint:BusinessBlueprint;actor_id:string;trace_id:string;created_at:string}
