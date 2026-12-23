/** Platform-owned S3 projections. Engine handles never identify UI objects. */
export type RuntimeValue=string|number|boolean|null;
export interface RuntimePage<T>{items:T[];next_cursor:string|null}
export type RuntimeActionName='claim'|'release'|'complete'|'submit'|'approve'|'reject'|'return'|'transfer'|'delegate'|'add_participant'|'withdraw'|'cancel';
export interface RuntimeFailure{code:string;category:'retryable'|'non_retryable'|'conflict'|'intervention_required'|'reconciliation_needed';recovery:'reread'|'correct_input'|'refresh_and_confirm'|'repair_required'|'reconcile';automatic_write_retry:false}
export interface SummaryItem{id:string;label:string;value:string}
export interface TaskSummary{applicant_name?:string|null;items:SummaryItem[];returned?:boolean}
/** Why a task is back: the step that rejected or returned the work. */
export interface ReturnInfo{node_id:string;node_name:string;action:'reject'|'return';outcome:string|null;items:{handler_name:string|null;comment:string;at:string}[]}
export interface RuntimeSummary{id:string;business_id:string;version_id:string;deployment_id:string;business_name:string;business_status_id:string;business_status_label:string;workflow_state:'starting'|'running'|'completed'|'cancelled'|'intervention_required';integration_status:'pending'|'succeeded'|'failed'|'outcome_unknown';applicant_id:string;applicant_name?:string|null;current_node_name?:string|null;revision:number;created_at?:string;updated_at:string;time_limit?:import('./time-limit').TimeLimitStatus;summary_items?:SummaryItem[]}
export interface RuntimeField{id:string;label:string;section:string;field_type:'text'|'integer'|'decimal'|'boolean'|'date'|'datetime'|'choice'|'file';required:boolean;readonly:boolean;validation:{minimum:number|null;maximum:number|null;min_length:number|null;max_length:number|null;choices:string[];reference?:{table_id:string;field:string}};value:RuntimeValue}
export interface RuntimeAction{action:RuntimeActionName;enabled:boolean;confirmation:true;requires_reason:boolean;requires_input:boolean;eligible_target_ids:string[];failure:RuntimeFailure|null}
export interface TaskInteraction{task:RuntimeTask;summary:RuntimeSummary;node_name:string;fields:RuntimeField[];actions:RuntimeAction[];returned?:ReturnInfo}
export interface RuntimeCommand{id:string;target_id:string;business_id:string;version_id:string;actor_id:string;kind:'deploy'|'start'|'task'|'terminate';key:string;request_hash:string;state:'pending'|'dispatching'|'succeeded'|'failed'|'outcome_unknown';revision:number;error_code:string|null;trace_id:string;created_at:string;updated_at:string;failure:RuntimeFailure|null}
export interface TaskInput{action:RuntimeActionName;confirmed:boolean;comment:string;fields:Record<string,RuntimeValue>;target_user_id?:string|null}
export interface TaskCommandInput extends TaskInput{confirmed:true;expected_revision:number;idempotency_key:string;target_user_id:string|null}
export interface RuntimeDetail{summary:RuntimeSummary;fields:RuntimeField[];workflow_nodes:{id:string;name:string;kind:string}[];tasks:RuntimeTask[];next_task_cursor:string|null}
export interface RuntimeEvent{id:string;aggregate_id:string;instance_id:string|null;business_id:string;version_id:string;actor_id:string|null;event_type:string;revision:number;command_id:string|null;trace_id:string;occurred_at:string;source:'human'|'engine'|'system';node_id:string|null;outcome:string|null;cause_event_id:string|null;engine_occurrence_id:string|null;from_status_id:string|null;to_status_id:string|null;error_code:string|null;comment?:string}
export interface RuntimeDiagnostic{id:string;instance_id:string;scope:'workflow_observation'|'task_observation'|'timer_execution';revision:number;failure:RuntimeFailure|null;event_id:string;created_at:string}
export interface RuntimeTimeline{instance_id:string;events:RuntimeEvent[];diagnostics:RuntimeDiagnostic[]}
export interface RuntimeDeployment{id:string;business_id:string;version_id:string;business_name:string;environment:'TEST';ready:boolean}
export interface RuntimeStart{deployment:RuntimeDeployment;fields:RuntimeField[];sources:('api'|'admin_test')[];confirmation:true}
export interface RuntimeTask {
 id:string;instance_id:string;engine_task_id:string;node_id:string;
 state:'unclaimed'|'assigned'|'in_progress'|'completed'|'cancelled'|'intervention_required';
 participants:{id:string;user_id:string;placement:'original'|'before'|'after'|'parallel';state:'active'|'waiting'|'delegated'|'awaiting_confirmation'|'completed'|'closed';delegate_id:string|null;delegated_outcome:string|null;outcome:string|null;order:number}[];
 candidate_ids:string[];pending_command_id:string|null;revision:number;error_code:string|null;created_at:string;updated_at:string;time_limit?:import('./time-limit').TimeLimitStatus;summary?:TaskSummary;
}
