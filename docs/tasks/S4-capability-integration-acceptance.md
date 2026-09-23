# S4 — Capability & Integration Runtime final acceptance

## TASK / STATUS / BRANCH

- TASK: Phase 4 / S4, complete Capability & Integration Runtime Epic; 2026-09-23.
- STATUS: PASS_WITH_LIMITATIONS — S4 TEST automation passed within the explicit limits below.
- BRANCH: `codex/phase4-s4-capability-integration-runtime`.
- Starting artifact: `c3004cec1b7095cf289a12a0259e4af25c8bfae0` (S3).
- Authority: approved CR-S4-001 A1+A2+A3+A4 and CR-S4-002 A1+A2. No unresolved CR.
- Public Service/Repository, HTTP, Provider/Workflow Port, migration up/down and browser-visible
  test boundaries were explicitly confirmed. Existing S1–S3 tests/expectations remain unchanged.
- This is TEST integration acceptance, not V1 completion, PROD readiness or owner blind acceptance.

## Sources / rules / execution protocol

Read root AGENTS, canonical baseline README and task-triggered Product/Domain/Architecture/Access
Control/UI/Frozen UI/Tech/Dependency/V1 DoD/Execution documents; CONTEXT, protected PROJECT_STATUS,
ADR index and accepted 0001–0007, S1–S3/Outbox task records, public contracts, manifests/locks,
frontend gap/mapping records and formal Figma file `P3nNWP4bZcvk4AezStR52E`.
Relevant live formal nodes include I02 `36:180`, I04 `52:246`, I05 `101:1023`, I06 `101:1325`,
I07 `109:540`, I08 `131:1687` and I09 `138:636`. No Figma write was performed.

P0 Frozen Baseline/accepted ADR/explicit approved exception > P1 Figma > P2 contracts > P3 code >
P4 fixtures > P5 assumptions. Approval remains limited to each CR. No new dependency, middleware,
ORM, private engine database access, DSH/Agent/RAG/Channel Runtime, PROD, push or PR.
Protected 32-file work remains unchanged and unstaged: PROJECT_STATUS, the two Phase 3 task
records and spikes. No `.local`, generated evidence, real secret or external checkout is committed.

## COMMITS / CHECKPOINTS

The full implementation ledger is [S4 task record](S4-capability-integration-runtime.md).

| Checkpoint | Local commits and invariant |
| --- | --- |
| Start / CP1 | `c3aea82`, `006e7cc`, `299fd2e`: approved scope, registry, independent authority, durable admission |
| CP2 | `2f5436f`, `f725aab`, `7442ca3`, `5bf2e39`: discovery, governed test/publish, candidate read-back, durable metadata jobs |
| CP3 | `8cd11f3`, `bc824d9`, `2d1ae96`: callback correlation, exact Workflow occurrences, actual Query/Action/Event continuation |
| CP4 | `18aa733`, `d159df1`, `67e9da6`: verification/reconciliation/compensation, authenticated APIs, explicit workers |
| CP5 | `2f5436f`, `3d93b12`: future-only S1 Outbox capture and bounded local consumer delivery |
| CP6 | `ef912f6`, `bb05630`, `9772d0c`: real catalog/mapping/tests, recorded UI decision, approved explicit configuration/discovery |
| CP7 | This acceptance document's introducing commit: post-Core three-business tests, terminology and final evidence reconciliation |

## Runtime capability matrix

| Requested field | Implemented behavior and acceptance boundary |
| --- | --- |
| DATA SOURCE | Platform UUID, lifecycle and immutable exact environment/provider Binding revisions; REST, external PostgreSQL and signed Event. Source/Binding success does not imply reachability, network admission or publication. |
| CAPABILITY REGISTRY | Detected → Candidate → Review → Test → Published; Disabled/Deprecated preserve history. Exact immutable published contract and persisted matching passing test evidence are required. |
| CAPABILITY CONTRACT | Versioned closed input/output schemas, semantics/side-effect/risk/classification, independent authority, timeout/retry/idempotency, verification/event/compensation and exact provider/environment references. No secret/SQL/provider SDK types. |
| DISCOVERY | Local bounded OpenAPI parsing without remote reference fetching; real allowlisted PostgreSQL metadata discovery through durable jobs. Observation and Detected candidates persist atomically; no auto Contract/Review/Test/Publish. |
| PROVIDER / ADAPTER | Business → Capability Runtime → Provider Port → governed adapter; reviewed endpoint/address, independent operator permit, server-side credential resolution. |
| API CAPABILITY | Real HTTP Query/Action, bounded mapping/schema/response, correlation, pinned destinations, no redirects, normalized errors. Query-only controlled retries with fresh admission; Action never blind-retried. |
| DATABASE CAPABILITY | Existing approved Psycopg 3: allowlisted parameterized Query and explicitly declared idempotent Action/read-back. No arbitrary SQL/DDL/ORM, no Business connections, no platform/Keycloak/Flowable private database. |
| EVENT / CALLBACK | Exact source/provider/capability/invocation correlation, HMAC freshness/body checks, current bound machine identity, retained accepted/quarantined receipts. Candidate specimens cannot become runtime facts. |
| WORKFLOW INTEGRATION | Opt-in Blueprint v3 exact capability nodes compile to Flowable receive waits; occurrence ledger, durable resume intent and public REST history prevent duplicate/foreign continuation. No business-specific runtime. |
| IDEMPOTENCY | Stable scoped key plus complete request fingerprint, durable claim and observations; duplicate intent is reused, conflicting intent rejected. Unknown/late writes remain held, not resent. |
| RESULT VERIFICATION | Closed schema plus explicit typed predicate or independently authorized exact Published Query read-back with original invocation/run correlation. HTTP 200 is insufficient. |
| RECONCILIATION | Explicit independently authorized durable operation; current operator/machine/source/egress checked; read-back links proof without repeating original Action. Inconclusive proof leaves unknown held. |
| COMPENSATION | Explicit compensatable contract/reference, current independent target authority, one idempotent child counter-effect. Original effect/history retained; non-compensatable does not become undoable. |
| OUTBOX | Fact + immutable event same transaction, including future-only S1 Identity/Organization capture. Separate subscription/delivery/attempt/inbox, bounded retry/dead/recovery, explicit historical replay; installed local journal consumer worker. |
| SERVICE IDENTITY | Existing S1 machine principal, never Human impersonation. Human causation and real machine execution retained independently; machine cannot satisfy Human Tasks. |
| AUTHORIZATION / DATA EGRESS | Current S1 finite independent grants, no bootstrap expansion. Mandatory platform/Business/deployment egress intersection; deny/tightening wins before external I/O and before continuation. |
| ENVIRONMENT BINDING | Exact TEST source/credential/endpoint configuration; PROD execution denied. No copying Business Versions or release promotion. |
| FRONTEND INTEGRATION | Existing Figma S4 pages use real repositories/services for catalog/configuration/binding/discovery/mapping/test receipts. CR-S4-002 bounded fields only; detailed governance remains typed API where no formal editor exists. Default Mock/Hybrid and unrelated modules retained. |

## MIGRATIONS

All in `migrations/platform/`, paired up/down:

| ID | Owned data |
| --- | --- |
| 0014 | capability_registry |
| 0015 | integration_sources |
| 0016 | capability_invocations |
| 0017 | egress_policies |
| 0018 | capability_discovery |
| 0019 | identity_organization_outbox |
| 0020 | event_delivery |
| 0021 | event_journal |
| 0022 | capability_contract_tests |
| 0023 | capability_callbacks |
| 0024 | capability_workflow |
| 0025 | capability_operations |
| 0026 | discovery_jobs |

Public migration/repository tests exercise up/down, atomic failed-write rollback and restrictive
reference guards on isolated fixtures. Operational rollback pauses admission/workers and retains
source facts, immutable versions, unknown effects, delivery/receipt history. Fixture down is not a
production rollback procedure. No new migration or backend DTO was added for CR-S4-002.

## API / CONTRACTS

Executable OpenAPI is generated by the application and covered by public route/DTO tests.
Full method/action/auth matrix: [capability-management.v1](../../contracts/capability-management.v1.md).

- `/v1/data-sources`: source metadata, exact bindings, disable, discovery/history/job receipts.
- `/v1/enterprise-capabilities`: exact versions, contract governance, review/test/publish/disable/revise.
- `/v1/capability-tests/{id}`: test receipt, explicit evidence attachment, signed Event specimen.
- `/v1/capability-invocations/{id}`: stored evidence, signed callback, explicit reconcile/compensate,
  exact operation receipt.
- `/v1/data-egress-policies`: current read/CAS update; no implicit permission grant.
- Contracts: `enterprise-capability.v1`, `business-modeling.v3`, `platform-events.v1`, approved
  `workflow-runtime.v1` extension. Existing Blueprint v1/v2 serialized snapshots/hashes preserved.
- Opt-in workers: capability test, capability operation, integration discovery, existing Workflow
  worker, installed local event journal. No automatic migration, credentials, permits or grant setup.

## TEST RESULT

| Gate | Final evidence |
| --- | --- |
| API / guardrail / PostgreSQL full suite | 822 PASS in 104 files, serial six groups with the real isolated PostgreSQL DSN; no skipped database gate. Includes all 676 existing S1–S3 tests plus 146 S4 cases. |
| Final fixture-change regression | 1 PASS / 2.62 s, public modeling/catalog test; only the S4 shared fixture and new dynamic-business test changed after the full API run. All pre-S4 test sources have zero diff. |
| Actual Flowable + Workflow adapter suite | 55 PASS / 173.83 s, complete final repeat including the three new businesses and unchanged S3 real regressions; no skips, all assertions and timeouts unchanged. |
| Frontend CI | 285 PASS / 62 files; lint, typecheck and production build PASS. Existing >500 kB bundle warning retained. |
| Real browser | 10 PASS; actual API/PostgreSQL/HTTP worker/external PostgreSQL metadata. Synthetic OIDC fixture only, not real Keycloak login. |
| F9 anti-drift | 29 PASS; negative guard self-test 1 PASS. |
| Python static | Ruff API/tests/tools + services PASS; root CI mypy 304 files PASS; REST-only Workflow boundary 575 files PASS. |
| Lock / dependency | 31-package uv lock consistent; Python/JS package manifests and locks unchanged from S3. Existing approved driver purpose/license change only. |
| Baseline | PASS; S0 validator PASS_WITH_LIMITATIONS for the pre-existing mirror/candidate/DSH artifact gates. |

Final local evidence is ignored and deliberately not committed:

- Browser: `.local/s4-browser/2026-09-23T10-02-26-673Z/result.json` and screenshots.
- F9: `.local/frontend-f9-antidrift/2026-09-23T10-09-39-359Z-72108/report.json`.
- Negative guard: `.local/frontend-f9-antidrift/2026-09-23T09-57-30-674Z-58320/report.json`.
- Flowable: `.local/s4-browser/workflow-final-confirm-20260923.xml`.

Browser covers saved source/binding identities, reload, explicit reauthorization, one TEST write
with read-only refresh, mapping preview without Provider I/O, local document import, Event refs,
one actual PG metadata job, inaccessible-human 403 without mock fallback, keyboard focus and no
horizontal modal overflow. Response-loss injection occurs after the real Binding write: partial
source receipt/input retained, no false success and no second submit. I02/I04/I05/I07 screenshots
were inspected by the agent; this is not human visual approval.

### Retained failed attempts

Historical checkpoint failures remain in the task ledger, including Windows connection pressure
and the corrected browser receipt-remount defect. Final Flowable attempts included (1) 54 PASS/1
configuration failure from missing owned-compose project name; (2) 54 PASS/1 existing history-read
`engine_timeout` at the unchanged five-second adapter bound. A narrow diagnostic invocation initially
used the wrong credential key names and failed before engine access; corrected configuration ran
the exact unchanged timer case: 1 PASS / 21.84 s. The complete final repeat is recorded above.
The sporadic history-read timeout root cause is not established; a later pass does not erase it.
No assertion, production timeout or S1–S3 test was weakened, and no container/volume was pruned.

## INTEGRATION ACCEPTANCE

- A / Database Query: actual separate PostgreSQL fixture and least-privileged external credential;
  metadata → reviewed contract → passing test → exact Published binding → real Flowable wait →
  Query/verified field result → continuation and retained occurrence/Timeline evidence.
- B / API Action: actual controlled HTTP system records external state; candidate test and actual
  Workflow invocation are distinct; idempotency and verification gate one continuation. Unknown,
  reconciliation, independent read-back and compensation have separate real HTTP safety tests.
- C / Event: actual Flowable wait and source-signed callback; invalid and duplicate observations
  cannot fabricate facts or repeat advancement. Current machine grant and exact correlation checked.
- Negative matrix includes timeout/unavailable provider or credential, duplicate/conflicting key,
  unknown/late effect, invalid/duplicate/foreign callback, disabled capability/binding, revoked
  grants, tightening egress, foreign/uncertain engine resume, atomic Outbox failure and restrictive down.

## DYNAMIC BUSINESS ACCEPTANCE

New `test_capability_dynamic_business_real.py` authors 采购 / 工单 / 剧场巡演道具交接 through
the same public modeling/registry/runtime seams after Core implementation. The third name and its
field were selected after the implementation and were not in product code. Query/Action/Event
use distinct real provider behavior, runtime instances, metadata and field schemas; actual Flowable
continuation checks are shared. No business-specific provider, table, template or integration logic.

This proves the bounded S4 capability-runtime reuse claim, not the materially different complete
procurement/work-order products or acceptance-owner-supplied blind third business required by V1
DoD. These three tests deliberately share a minimal workflow shape and do not claim Agent/Release,
SLA/Channel/knowledge or customer end-to-end acceptance.

## SECURITY FINDINGS / ARCHITECTURE DECISIONS

No unresolved security/architecture acceptance failure is known from these tests; this is not an
independent penetration audit. Retained invariants: denied-by-default machine execution/egress;
no automatic publication; actual exact test evidence; no arbitrary destination/SQL; no credential
material in browser/Blueprint/contracts; no external write in a platform fact transaction;
unknown outcome never grants retry/resume; compensation preserves history; callback verification
and Workflow authority are separate. Independent action grants are never silently bootstrapped.

CR-S4-001 records the accepted Blueprint v3, finite authority/egress, existing-driver external use
and old-S1 future-only Outbox changes. CR-S4-002 records the sole bounded existing-dialog exception.
No new hard-to-reverse product decision or ADR is invented at handoff. API/Domain/Persistence and
adapter seams remain separate; Flowable is public REST only; platform owns authoritative facts.

## FILES

- Domain/application: `apps/api/agent_platform_api/{capability,integrations,events}/`, approved
  authorization/business/runtime composition and `main.py`.
- Persistence: `apps/api/agent_platform_api/persistence/` S4 repositories/runners; migrations above.
- Runtime adapter: `services/workflow-adapter/` exact wait/resume/history, opt-in worker and tests.
- Frontend: `apps/web/src/data/integration-*`, HTTP/service/resource projections; existing Integration
  workspace, configuration dialogs, capability test dialog and real schema discovery.
- Evidence code: S4 `apps/api/tests/test_capability_*`, integration/event/Outbox fixtures/tests,
  new dynamic-business test and `tools/capability-runtime-browser.mjs`.
- Docs: public contracts, scoped baseline exceptions, frontend mapping/gaps, CONTEXT, driver
  manifest/license purpose, Outbox/task/CR records and this report.
- Exact committed file list: `git diff --name-only c3004cec1b7095cf289a12a0259e4af25c8bfae0..HEAD`.
  Do not include working-tree protected files in that comparison or a future checkpoint.

## LIMITATIONS / DEFERRED ITEMS

1. Human Visual Approval Pending; owner blind third-business acceptance and complete V1 journeys
   are not substituted by the automated minimal S4 three-business tests.
2. Real PostgreSQL/HTTP/Flowable TEST fixtures passed; customer systems, real new IdP login, PROD
   promotion, release routing, backup/restore and capacity/HA acceptance were not exercised here.
3. Detailed contract authoring/review/attachment/publication uses existing typed APIs where formal
   UI lacks an editor (approved A2). Missing non-S4 aggregate/dependency/trace administration APIs
   remain in the frontend gap register; missing delete-impact evidence fails closed.
4. Earlier ledger entries called source-authoritative field ingestion pending. It was not added:
   explicit PlatformOwned result mapping is supported, while ExternalReference/Snapshot/ControlledSync
   writes fail closed. General source sync/ingestion requires its own semantics and authorized task;
   no relabeling external truth or claiming complete external-SoT support. This is not a named S4
   requirement being silently counted as implemented.
5. Metadata/document discovery does not establish business semantics, classification, permission
   or readiness. Supported schema/mapping/DB operations are bounded; no general SQL/editor/MCP/DSH.
6. Collection scans, bounded worker pages and current authority serialization are not throughput
   claims; no load/performance target is accepted. The historical Flowable read timeout is retained.
7. Existing dependency mirror, unapproved model/RAG pins and DSH artifact gates remain; no new
   package or gate waiver. The frontend bundle-size warning also remains.
8. Fixture-only temporary resources are cleaned by their existing test lifecycles. Browser-owned
   databases/roles, local evidence and shared TEST containers are retained; no destructive cleanup
   of user data or infrastructure. Secrets/evidence remain outside Git.

## S4 FINAL ACCEPTANCE / NEXT READY

PASS_WITH_LIMITATIONS. The final complete Workflow repeat and affected fixture regression passed;
all 32 protected file SHA-256 values still match the start snapshot. S4 TEST Query/Action/Event,
governance, recovery, Outbox and bounded frontend acceptance are complete. This does not waive the
explicit human, customer-system, release, performance or V1 limitations above.
S5/DSH/Agent Runtime is not authorized by S4 completion. Stop after the local CP7 handoff; next
stage requires the owner's explicit task. Protected PROJECT_STATUS is intentionally not updated.
