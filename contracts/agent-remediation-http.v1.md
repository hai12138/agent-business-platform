# S5 remediation additive HTTP surfaces — v1

Authority: approved CR-S5-RMD-001 A1 and CR-S5-RMD-002 A. Existing Agent, Business Publication,
Conversation, TEST evidence and availability DTOs/hashes retain their meanings. No migration,
permission/action, grant, dependency or automatic activation is added by these routes.

## Implemented transport surfaces (CP2)

| Method / path | Input / response | Admission |
| --- | --- | --- |
| GET /v1/agent-runtime-entries | channel=web or h5; limit 1..100; offset >=0; closed public entry items | Current enabled Human, current entry audience/access/channel, matching persisted availability, exact assembled publications and dependencies |
| GET /v1/business-capability-publications | limit 1..100; offset >=0; optional exact business_id/business_version_id; closed PublicationCatalogueItem array | Current enabled Human; existing business_publication/read on the stored exact Business Version and business_definition/read on its Business |
| GET /v1/agents/{agent_id}/versions/{version_id}/runtime-configuration | Existing AgentRuntimeConfiguration or null when not configured | Existing agent_test_runtime/read; exact Agent/version pair |
| POST /v1/agent-runtime-configurations/{identifier}/tests | Existing AgentRuntimeTestRequest; 202 existing AgentRuntimeTestClaim | Existing TEST request service and independent current test authority; does not run a worker |
| GET /v1/agent-runtime-tests/{identifier} | Closed AgentRuntimeTestReadback: retained claim/optional attempt/dispatch/result; derived state; source_matches_current_configuration | Existing agent_test_runtime/read and claim owner; current configuration read; current owner/entry Turn read; passing result also requires current Query receipt visibility and exact evidence correlation |
| GET /v1/agent-runtime-configurations/{identifier}/availability | Existing persisted AgentRuntimeAvailabilityState or null | Existing administration read authority; a historical enabled state is not current entry admission |
| POST /v1/agent-runtime-configurations/{identifier}/deploy | Existing AgentRuntimeDeployRequest and persisted state | Existing deployment service, matching trusted retained evidence, expected configuration/availability revisions and independent current authority |
| POST /v1/agent-runtime-configurations/{identifier}/disable | Existing AgentRuntimeDisableRequest and persisted state | Existing disable service and expected availability revision; retained records are not deleted |

Actor identity is obtained from verified HTTP authentication, never caller JSON. No GET invokes a
worker, model, Gateway or business Action. Normal existing authorization audit writes are retained.
Unconfigured composition returns 503; no test composition or preview fallback is installed.
Generated FastAPI OpenAPI is the owning machine-readable contract and uses closed Pydantic DTOs.

Discovery is bounded underlying-page ordering. Ineligible rows are omitted without inaccessible
totals. A short page is not proof that later underlying pages contain no visible entries. Ordinary
entry items disclose only configuration/version identifiers, hashes, names/descriptions and public
capability labels, not instructions, policy selectors, model context or grants. Discovery does not
grant Business execution permission; every subsequent request rechecks current authority.

Publication rows contain existing TestPublication/PublicationCandidate plus authorized frozen
Business name, purpose and revision. A disabled/unavailable administrative fact is not selectable.
An exact version's publication read admission targets that same version and its owning Business.
The Builder client separately hydrates each observed exact Business/version before whole-Business
selection, rejects source/hash/revision mismatch and refuses a set beyond the existing 100-item
Agent configuration bound rather than partially assembling it. Freeze/test/execute independently
revalidate dependencies. UI cancellation never changes the draft; applying is an explicit save.

## Owner Turn operations recovery (closure CP2)

GET `/v1/conversations/{conversation_id}/turns/{turn_id}/operations` accepts bounded
`limit=1..100` and `offset>=0`. Its closed response contains the exact Conversation/Turn,
authorized retained Action offers with optional confirmation/current command receipt, and Query
invocations with optional currently visible receipt. `next_offset` advances over the underlying
stable operation page, including omitted ineligible rows; there is no inaccessible total.
Current enabled owner and stored-mode entry are checked before listing. Each operation reuses
its current capability/target authorization; executed Actions validate the retained command's
original source and current authority without requiring a completed Task to be executable.
Denied operations are omitted; changed or unknown source associations fail closed. GET does not
prepare, confirm, enqueue, dispatch, call a model or grant authority. Existing authorization audit
writes remain. No migration or new permission is introduced.

The ordinary client reads persisted messages and the latest original Turn/operations after
remount. Older Turns are read explicitly. Retained unconfirmed offers require a fresh explicit
Human confirmation; confirmed/unknown operations are only read, never automatically replayed.
Reads are bounded, correlate owner/Conversation/Turn/offer/invocation and reject partial recovery
at the page ceiling. Browser state and authentication changes isolate late results.

## TEST status evidence boundary

Safe Agent TEST status readback is implemented at CP3, but positive PostgreSQL/HTTP verification
remains NOT_RUN. Its states are projections of existing records, not a new durable state machine.
`routing_completed` is not proof of Query/Gateway completion; a dispatch without trusted result is
`outcome_unproven`. `passed` describes the exact retained selected-Query result, never all assembled
Actions, real-model success or current enabled availability. A separate boolean reports exact
current configuration correlation; changed configuration cannot silently inherit the old pass.
No GET invokes a worker or fabricates a result. There is no worker HTTP endpoint or caller-submitted
TEST success/result. Recovery and formal TEST administration cannot yet be signed off.

## Verification and rollback boundary

CP2 HTTP tests verify actual route registration, closed requests, safe discovery shape and 503
without composition. They do not prove positive authorization, PostgreSQL integrity, revocation,
pagination behavior, TEST processing or deploy/disable effects. Those tests require the task-owned
isolated PostgreSQL/engine resources; shared host services are prohibited. The scoped frontend
transport-double and static checks are recorded in the remediation task ledger, not Gate A/B.
Rollback removes additive routes/reads and retains all existing facts, IDs and hashes.

## Exact Agent shared My Work (closure CP3)

Authority: direct user approval of CR-S5-CLOSURE-001 A on 2026-10-04.

GET `/v1/agent-runtime-configurations/{configuration_id}/my-work` accepts only
required `channel=web|h5`, required `kind=tasks|instances`, and optional UUID
`after_id`. The underlying shared page size is fixed at 100. Caller Business scope,
actor, environment and page-size overrides are rejected. Authentication routes this
exact GET to the service's ordinary Human entry admission, not administration/TEST
permission. Other routes retain their original admission.

The closed response contains `configuration_id`, `configuration_revision`,
`agent_id`, `agent_version_id`, `agent_hash`, `kind` and `page`. `kind` discriminates
the unchanged shared `TaskPage` / `InstancePage`; original IDs, states and cursors
are retained. No inaccessible total is returned. A sparse or empty page may have
a non-null cursor; continue that cursor rather than infer exhaustion.

The service requires current ordinary entry/audience/channel/availability, resolves
each exact publication and dependency against the immutable Agent assembly, derives
exact `(business_id, business_version_id)` pairs, and intersects shared current
per-row Runtime read authorization with those pairs in the platform transaction.
It never borrows the creator's authority, candidate TEST qualification, or extra
permission from the assembly. Unavailable/mismatched sources fail closed. Completed
tasks remain visible when shared authority permits. An empty admitted scope selects
no facts; existing guards still prohibit freezing/activating an empty Agent draft.

GET does not invoke models, enqueue/dispatch commands, mutate tasks/instances or
alter availability. Existing authorization audit writes are not business writes.
Missing composition is 503; denial/source/query errors use existing HTTP mapping.
Task actions remain their original independently authorized command interfaces.

The API-mode user route selects a current exact configuration from ordinary discovery.
Agent/version/identity changes discard prior reads; late results cannot populate a
new selection. Every page's source metadata must match that selection. Portal links
carry selection context only; global My Work remains global. Shared Runtime detail,
timeline and action components are reused on Web/H5. No stored state, migration,
permission, dependency, alternative Task system or Figma change is introduced.

CP3 evidence and its explicit identity/availability/engine/transport-double boundaries
are recorded in `docs/tasks/S5-CP3-agent-my-work-verification.md`. This addition is not
a claim that earlier remediation TEST surfaces or Gate A/B have passed. Rollback is
the removal of this additive route/service/client connection, with all facts retained.
