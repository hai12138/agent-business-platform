# Business Modeling v1 — S2

Authority: canonical baseline and approved CR-S2-001 A1+A2. OpenAPI 3.1 is generated from
typed FastAPI routes and closed models; no existing S1 DTO is changed. Every operation
requires the verified S1 bearer boundary and current policy evaluation.

Approved CR-S3-001 adds an opt-in [Blueprint v2 runtime definition](business-modeling.v2.md)
through the same typed modeling boundary. This v1 document still specifies schema version 1;
v1 omits and rejects runtime_definition, and its serialization/hash is preserved. No existing
Frozen snapshot is upgraded in place. A version change is not runtime deployment authority.

## Domain and mutation rules

- Business has a stable platform UUID and one stable active Draft UUID.
- Every accepted mutation appends a numbered Revision. Writes require a strict positive
  expected_revision; stale writes return 409 without overwriting.
  An identical save is a no-op (no revision/event); it still validates expected_revision.
  A workflow ID/revision cannot be reused with different artifact content within the Business.
- Blueprint schema version 1 is closed and structured: metadata, stable Data/UI fields,
  source authority, classification/egress references, BPMN artifacts, typed rules, independent
  Business Status/transitions, requirements/bindings, policies and capability declarations.
- Operating configuration describes plugins, triggers, SLA/calendar, notifications, metrics/views;
  it never executes scripts/integrations. Credentials are resource references, not inline secrets.
- Requirements originate in structured Business Interview or Blueprint analysis. Direct create/save
  cannot inject requirements or bindings. Proposals carry typed operations, base revision and diff;
  only explicit authorized Human confirmation mutates the Draft.
  Operations cover metadata, workflow, Data/UI schema, rules, status/transitions, operating
  configuration and detected resource needs. Rejection is a terminal audited outcome that
  leaves the Draft unchanged; closed proposals cannot be confirmed again.
- Resource resolution reads injected authoritative catalogs. Role/Service and separately approved
  Channel/Plugin/Capability adapters retain their own gates. Approved CR-BC-B04 first batch adds
  read-authorized current TEST Model and enabled platform/current-Business Egress metadata.
  Exact semantics and the bounded Designer chooser are in the approved CR below; implementation
  evidence is separate. Unsupported registries stay unavailable. Synthetic catalogs remain separate.
- Bindings pin an existing resource and exact version; a name match is not confirmation. Knowledge
  binding alone does not verify coverage, validity, access or publication.
- Readiness produces fact states and Design/Test/Production gates, never a percentage. S2 cannot
  assert Production Ready. Unresolved mandatory requirements block Test Ready and freezing.
- A Frozen Business Version captures the whole Blueprint, dependencies, readiness evidence, schema
  version, actor/trace/revision and SHA-256 integrity hash. Release evidence is separate from
  immutable content. Frozen neither publishes capabilities nor authorizes execution.
- Retrying freeze of the same current ready revision returns the same version. Editing afterward
  changes only the Draft; previous version identity/content remain immutable.

## HTTP surface

All paths have prefix /v1/businesses. Request schemas and field constraints are emitted in OpenAPI.

| Method/path | Request / result |
| --- | --- |
| POST collection | blueprint -> Business + Draft/revision receipt, 201 |
| GET collection | limit 1..100, offset >=0 -> currently authorized Business records |
| GET /{id} or /{id}/draft | Current Business and its one active Draft |
| PUT /{id}/draft | expected_revision + blueprint -> next Revision |
| GET /{id}/revisions | Retained typed revision snapshots |
| POST /{id}/proposals | expected_revision + interview -> pending proposal/diff, 201 |
| GET /{id}/proposals | Parent-scoped proposal history, including closed outcomes |
| GET /{id}/proposals/{proposal} | Parent-qualified proposal |
| POST /{id}/proposals/{proposal}/confirm | expected_revision -> confirmed next Revision |
| POST /{id}/proposals/{proposal}/reject | Audited rejection, no Draft mutation |
| POST /{id}/bindings | expected_revision + requirement_id + resource_id + version -> next Revision |
| GET /{id}/resources/{kind} | optional query (max 160) -> missing/candidate/ambiguous resolution |
| GET /{id}/dependencies | Exact typed dependency references |
| GET /{id}/readiness | Deterministic current facts and gates |
| POST /{id}/versions | expected_revision -> Frozen immutable snapshot, 201 |
| GET /{id}/versions | Immutable versions of this Business |
| GET /{id}/versions/{version} | Parent-qualified snapshot with integrity verification |

No publication, capability execution, manual Knowledge Requirement, global-resource creation,
Workflow execution, instance migration or S3 endpoint is introduced.

## Authorization and evidence

Control Plane resource type business_definition has explicit read/create/update/propose/confirm/
bind/freeze actions. These are additive known actions, not additions to S1 ADMIN_ACTIONS.
Initialization administrators receive no implicit future modeling grant. Ordinary policy/assignment
administration provides explicit access. Service Identity cannot perform Human confirmation.
Current disabled users fail closed through S1 before any modeling operation.

Read results are scoped server-side; child proposal/version IDs must belong to the authorized
Business. Client actor, roles, readiness, resource validity and owner claims are not trusted.
Audit/Outbox records share the Business/revision/version transaction. Migration 0005 owns only
platform_business, referencing stable platform identity. SQL values are bound parameters; only
fixed internal platform-owned statement fragments are composed. DB guards reject update/delete/
truncate of version, revision, release and audit evidence. Dependency edges are PostgreSQL
relations with reverse impact lookup at Repository/Service seams. Event dispatch is deferred.
Migration 0006 adds terminal rejected proposals (narrow rollback refuses existing rejected
facts). Migration 0007 prevents dependency-edge TRUNCATE. The full disposable down/up strategy
removes only the owned S2 schema, with RESTRICT protection against unknown future dependents.

## Compatibility and bounded limitations

Approved S3 continuation adds only optional v2 execution declarations: a `timer` Workflow Node
with positive literal `timer_duration_seconds`, and designated `applicant: true` selection with
no fixed `user_ids`. Absent optional fields are excluded from serialization, retaining prior
v1/v2 immutable payloads and hashes. V1 cannot carry a Timer declaration. Existing explicit
action outcomes/targets supply controlled branch/return routes; source expressions are not
execution authority. Details and readiness limits are owned by `workflow-runtime.v1.md`.
This changes neither S2 freezing/publication authority nor existing S1 policies.

The deterministic provider accepts structured interview facts; it does not claim natural-language
reasoning or DSH integration. Existing S1 behavior/contracts stay unchanged. Lists are bounded
offset pages filtered by current authorization; pages may be sparse and never expose hidden totals.
History reads are currently unpaginated; production capacity testing is not S2 acceptance.
Production rollback stops writes and retains history. Destructive down is for the guarded disposable
test database only and fails atomically on unknown future references.

## Approved K01 first batch — 2026-10-23

[CR-BC-B04](../docs/tasks/CR-BC-B04-modeling-resource-catalog-20261015.md) approves only Model/Egress
metadata resolution through existing routes and unchanged RegistryResource/Blueprint DTOs.
Search, explicit binding, current readiness and freeze require current target read authority and
canonical exact current revision. The trusted authorized Business/Conversation supplies Business scope;
missing context fails closed. Egress deployment/other-Business/PROD/disabled records are unavailable.
New references never silently move to a later revision. Historical Frozen content/hash stays unchanged;
current revocation still governs later operations. Catalog usability grants no model execution or egress.
No global-resource mutation, credential access, new permission action, schema migration or provider IO.
