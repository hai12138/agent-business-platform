# Business Capability TEST publication — v1

Authority: S5 and approved CR-S5-001/002 A1+A2. This is additive platform-owned publication
state, not a change to Frozen Business payloads, legacy grants or the S7 PROD gate.
Current implementation checkpoint supports executed `instances` Query evidence. Instance/task
queries and start/task Actions remain subsequent S5 slices; unsupported testing fails closed.

## Candidate and evidence

A candidate pins an exact platform Business ID, Frozen Business Version ID/hash, individual
capability ID/declaration and explicit runtime mapping. The SHA-256 digest covers mapping,
Business hash and declaration. Repeating the same preparation returns the same candidate.
Current authoritative dependency validation is required. Unresolved legacy permission references
cannot be interpreted as requirements or grants; this slice accepts explicit v4 requirements.

Mappings are closed values: `instances`, `instance`, `task`, `start`, `task_action`. Only task
mappings carry an exact modeled Human node; task Actions additionally select one declared S3
action. Query/Action mismatch and undeclared task actions reject. This catalog is not evidence
that every mapping has an implemented executor.

Candidate Query testing invokes the existing S3 current-authority PostgreSQL query and filters
to the exact pinned Business Version. It first requires independent publication TEST authority
and current Business Capability authority/requirement intersection. Existing S3 read decisions
still determine returned rows. Missing scope facts deny; neither owner nor organization is
invented for a collection. An actual empty query is valid query evidence, not Action/engine proof.
The immutable execution result, matching test receipt and event are committed atomically.
Failed admission does not manufacture a passing receipt. No HTTP request accepts `passed`,
an execution receipt, actor ID, role list or authorization facts.

Explicit publication requires matching persisted passing execution evidence and revalidates
current authoritative dependencies. Test success does not publish automatically. Repeated
publication returns the same identity; it does not re-enable a disabled publication. At most
one immutable publication exists for an exact Business Version/capability pair.

## HTTP

All routes require the existing verified Human HTTP boundary. Resource authority is the exact
stored Business Version and environment is always TEST. ADMIN/bootstrap has no implicit grant.
Request and response schemas are generated in OpenAPI from closed platform models.

Base: `/v1/business-capability-publications`.

| Method/path | Input | Independent Platform action |
| --- | --- | --- |
| POST `/candidates` | CapabilityMapping | `business_publication/test` |
| GET `/candidates/{id}` | None | `business_publication/read` |
| POST `/candidates/{id}/tests` | Empty object; no evidence flags | `business_publication/test`, plus current Business/S3 authority |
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

## Evidence limits at this checkpoint

No Agent/Conversation/DSH dispatch, real Flowable Action execution, UI integration or production
readiness is claimed. Current Query result evidence is actual platform PostgreSQL execution,
not a synthetic resource catalog. Later slices must supply their own exact runtime evidence and
recheck publication, identity, grants, dependencies and target facts immediately before dispatch.
