# Business Capability TEST publication — v1

Authority: S5 and approved CR-S5-001/002 A1+A2. This is additive platform-owned publication
state, not a change to Frozen Business payloads, legacy grants or the S7 PROD gate.
Current implementation supports executed `instances`, `instance` and `task` Query evidence.
Start/task candidate TEST Actions have durable intent/dispatch, receipt and explicit evidence APIs.
Only a stored succeeded S3 command can supply matching Action publication evidence; pending,
failed and unresolved commands fail closed. Recording evidence and publishing remain separate.

## Candidate and evidence

A candidate pins an exact platform Business ID, Frozen Business Version ID/hash, individual
capability ID/declaration and explicit runtime mapping. The SHA-256 digest covers mapping,
Business hash and declaration. Repeating the same preparation returns the same candidate.
Current authoritative dependency validation is required. Unresolved legacy permission references
cannot be interpreted as requirements or grants; the current implementation accepts explicit v4
requirements. The approved, not-yet-implemented policy branch is specified below.

Mappings are closed values: `instances`, `instance`, `task`, `start`, `task_action`. Only task
mappings carry an exact modeled Human node; task Actions additionally select one declared S3
action. Query/Action mismatch and undeclared task actions reject. Declaring an Action mapping is
not evidence that its executor is implemented or that it is available for publication.

Candidate Query testing invokes the existing S3 current-authority PostgreSQL query and filters
to the exact pinned Business Version. It first requires independent publication TEST authority
and current Business Capability authority/requirement intersection. Existing S3 read decisions
still determine returned rows. Missing scope facts deny; neither owner nor organization is
invented for a collection. An actual empty query is valid query evidence, not Action/engine proof.
The immutable execution result, matching test receipt and event are committed atomically.
Failed admission does not manufacture a passing receipt. No HTTP request accepts `passed`,
an execution receipt, actor ID, role list or authorization facts.

`QueryInput` accepts only optional platform `target_id` and opaque page `after_id`. Collection
queries forbid a target; exact instance/task queries require a target and forbid a cursor. The
owning service resolves the stored instance/task, exact Business/Version and task node before
authorization and delegates to the existing S3 detail/interaction Service. Actual instance
applicant or single current task owner supplies self-owned facts; an absent/ambiguous owner denies
that scope. Current Business Capability permission never replaces S3 read/task relationship checks.

Collection mappings return S3 summary metadata and do not accept declared Business input/output
fields. Exact instance/task projections return only declared output fields visible in the frozen
S3 UI schema. Unmapped inputs, collection field outputs or invisible/missing output fields reject
preparation/dispatch rather than being silently ignored. These bounded mappings are not arbitrary
SQL, inferred filters or prompt-defined semantics. Stored Query evidence retains the validated
target input and typed result; a newly constructed repository restores the same association.

The trusted `BusinessCapabilityQueries.query` seam requires an enabled TEST publication, verified
current Human and current capability/S3 checks under the shared transaction. It has no public HTTP
bypass of future Conversation/Agent entry checks. Candidate execution is a separate `test_candidate`
operation requiring the independently granted Platform TEST permission; publication never follows
automatically. No new Query, Task or My Work source of truth is introduced.

Explicit publication requires matching persisted passing execution evidence and revalidates
current authoritative dependencies. Test success does not publish automatically. Repeated
publication returns the same identity; it does not re-enable a disabled publication. At most
one immutable publication exists for an exact Business Version/capability pair.

## HTTP

### Runtime dependency and Action projection seams

Resolving an already-published exact Business Version uses current runtime dependency facts,
not the consumer's Control Plane catalog-management permissions or the publisher's identity.
The Frozen hash, exact role/service references, genuine matching S4 contract-test evidence and
current governed source/binding/permit are checked. Deprecated Enterprise Capability versions may
serve existing bindings; Disabled or missing trusted composition denies. This availability check
creates no grant and does not replace Human capability/S3 or machine/egress execution checks.
Authoring, new binding, candidate testing and publication retain their independent authoring gates.

The trusted read-only BusinessActionProjection accepts an exact stored deployment or task target.
It checks the published mapping, current Human capability requirement/grants and current S3 start
or mapped task-action eligibility. Target Business/Version/node must match. Task self-owned facts
come only from its unique current original participant, never the Conversation owner or applicant.
It returns only declared input fields and the single enabled mapped task action; absent/invisible
fields, output contracts without a supported mapping and unavailable actions reject. A projection
is neither a confirmation nor an execution receipt and creates no command or Business fact.

Candidate Action testing uses a separate `ActionInput` discriminated by `kind`: `start` carries
the exact TEST deployment ID, fields, idempotency key and explicit `confirmed: true`;
`task_action` carries an exact platform task ID and the existing typed S3 request including
action/revision/confirmation and any required reason/target Human. Source, actor, roles and
evidence flags are not accepted. Only declared capability input fields may be submitted and
S3 still validates their types, task writeability, modeled actions and current relationships.
These bounded asynchronous mappings return command receipts; declarations requiring Business
output fields currently reject instead of silently discarding their contract.

The service requires independent current `business_publication/test`, current exact capability
requirements/grants and S3 start/task authority. It persists an immutable ActionIntent, the S3
command, the dispatch admission binding and Outbox event in one shared transaction. The stored
TEST start uses `admin_test`; this is not the future Conversation start command. Request hashing
pins candidate and input. Matching actor/key retries return the same intent only after current
checks; changed input rejects, unknown effects are never replayed. Current receipt reads are
owner-only and recheck the same independent authority. Workers must install the S5 admission Port;
the default worker denies a guarded command, and the installed Port reloads exact stored identity,
candidate/digest, dependency readiness, target and capability authority before each effect.
S3's independent checks remain mandatory. The trusted Port is not exposed over HTTP.

An ActionIntent or succeeded S3 receipt alone does not create a `PublicationTest`, publish a
capability or enable any Agent. Explicit evidence recording reloads the stored receipt under the
same current owner/TEST/Business/S3 checks, including after task completion and on retries. It
atomically stores immutable Action execution evidence, a matching passing test and Outbox event.
It never retries an external effect or accepts a caller-supplied receipt/success assertion.
Unknown commands must first reconcile through S3; recording evidence itself is observation only.

All routes require the existing verified Human HTTP boundary. Resource authority is the exact
stored Business Version and environment is always TEST. ADMIN/bootstrap has no implicit grant.
Request and response schemas are generated in OpenAPI from closed platform models.

Base: `/v1/business-capability-publications`.

| Method/path | Input | Independent Platform action |
| --- | --- | --- |
| POST `/candidates` | CapabilityMapping | `business_publication/test` |
| GET `/candidates/{id}` | None | `business_publication/read` |
| POST `/candidates/{id}/tests` | QueryInput; no evidence flags | `business_publication/test`, plus current Business/S3 authority |
| POST `/candidates/{id}/action-tests` | ActionInput; returns ActionIntent, 202 | `business_publication/test`, plus current Business/S3 authority |
| GET `/action-tests/{id}` | None; returns current S3 CommandReceipt | Owner plus current TEST/Business/S3 authority |
| POST `/action-tests/{id}/evidence` | Empty closed object; returns PublicationTest, 201 | Owner plus current TEST/Business/S3 authority |
| POST `/candidates/{id}/publish` | `confirmed: true` | `business_publication/publish` |
| GET `/{id}` | None | `business_publication/read` |
| POST `/{id}/disable` | `confirmed: true` | `business_publication/disable` |

Unauthenticated requests return 401, denied authority 403, missing publication objects 404,
invalid closed request bodies 422, and unavailable dependencies/missing evidence 409.
Unconfigured protected services fail closed. No public runtime-resolution bypass is exposed.
Read access to publication metadata does not confer capability execution or Agent entry.

## Persistence and rollback

Migration `0027_business_publication` owns only `platform_publication`: candidates,
query_executions, tests, publications, lifecycle and atomic outbox. Parameterized Psycopg 3
repositories reuse the shared platform transaction/security latch. No dependency, private
engine schema, automatic migration, grant or activation is added at application construction.

Foreign keys preserve source versions, actors and evidence. Source guards verify the candidate's
parent Business, Frozen hash and exact declaration. Composite constraints bind execution to the
candidate digest and publication to the exact passing receipt. Publication content/evidence and
events reject mutation/truncation; mutable availability is kept in a separate lifecycle row.
Disabling advances that row once and writes its event in the same transaction. It preserves
existing Business/Task facts and does not cancel a workflow or revoke independent My Work access.

Operational rollback stops admission/dispatch and preserves data. Destructive down is only for
the guarded disposable PostgreSQL test fixture: up/down/up retains prior S1-S3 facts, and unknown
downstream references block down atomically (no CASCADE). Subsequent S5 tables must retain the
same restrictive-reference discipline.

`0028_dispatch_admission` supplies the independent last-chance dispatch gate (see
`runtime-dispatch-admission.v1.md`). `0029_capability_action_intents` adds immutable owned intent
records linked to the exact command/admission, candidate digest and Human. Source guards verify
S3 command kind, actor, Business/Version, TEST start fields/deployment or exact task request/node.
No copy of authoritative task/instance state is introduced. Down is fixture-only and restrictive;
operational rollback pauses workers and retains every command, binding and intent.

`0030_capability_action_evidence` adds immutable Action execution receipts and a normalized
Query/Action evidence index. Composite foreign keys bind tests to their exact candidate/digest;
source guards compare every stored Action receipt field to its succeeded S3 command and bind the
evidence/test actor. Existing Query payloads, tests and publication identities are unchanged;
index backfill and subsequent Query registration preserve their original public contracts.
Down is allowed only before any Action evidence exists, restoring the prior Query-only reference.
Once Action evidence exists it refuses, even without publication; operational rollback pauses
admission/dispatch and retains evidence. Unknown downstream references also block down atomically.

## Evidence limits at this checkpoint

No Agent/Conversation/DSH dispatch, real Flowable Action execution, UI integration or production
readiness is claimed. Current Query result evidence is actual platform PostgreSQL execution,
not a synthetic resource catalog. Exact-task integration fixtures use explicitly controlled
external Workflow Port observations; they do not claim real Flowable execution. Later slices
must supply their own exact runtime evidence and
recheck publication, identity, grants, dependencies and target facts immediately before dispatch.

## Approved independent policy consumption — K01-BPP P3

[CR-K01-BPP-001 A–F](../docs/tasks/CR-K01-BPP-001-business-permission-policy-20261023.md)
authorizes an additional exact policy-reference branch; it is not implemented by this document.
The branch uses [v4 modeling](business-modeling.v4.md) and [policy v1](business-permission-policy.v1.md),
without changing the existing inline branch, candidate/evidence DTOs or old stored integrity hashes.

Draft selection/readiness/freeze require current eligible definitions and authoring read authority.
Once frozen, candidate preparation, TEST execution, evidence recording, publication and published
runtime resolution use that exact frozen policy version and transitive Role dependencies; a newer
head version alone neither migrates nor invalidates the old definition. Current enabled head and
current eligible dependencies still apply. Original independent authoring/publication permissions
remain required; runtime consumers do not acquire or require policy-management read. A trusted
owning service resolves policy dependencies; absent compatible composition denies the new branch.
The capability declaration and existing dependency snapshot feed Business hash/candidate digest;
mutable head etag, enabled state and live permission versions never rewrite those retained hashes.

Require same-Business ownership, exact action and workflow operation/node mapping. Scope is evaluated
by the existing central evaluator with capability UUID as the permission resource, and stored target
facts: instance applicant or unique current original task participant for self_owned. Collection
queries cannot invent ownership/organization facts. Missing/ambiguous facts and current DENY reject.
Policy constraints intersect exact Business/Version live grants and original S3/S4 checks. Binding,
freezing or policy management is not execution authorization, passing evidence or publication.

The first TEST path still needs actual candidate Query/Action execution, matching persisted receipts,
explicit evidence recording and independently authorized publication before Agent consumption.
Pending/failed/unknown effects cannot supply passing evidence. Receipt/evidence reads after task
completion use retained original before-state plus current authority, not a requirement that the
completed task remain actionable. Disable or revoked authority denies subsequent checks; retained
facts are not rewritten. Unsupported top-level/node consumers and v5 qualification remain blocked.
No automatic enable, new engine mapping, model/supplier call or PROD acceptance is implied.
