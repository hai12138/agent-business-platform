# Backend Contract Gaps

These are frontend adapter gaps, not blanket authorization for backend changes. Mock/Hybrid
preview remains complete; API-only reports genuinely missing operations explicitly. The initial
Frontend task added no backend schema. S1 Access Control Closure now closes only the bounded
capabilities recorded below, under its separately approved task and A1+A2 rules.

| ID | Module | Missing capability | Current handling |
| --- | --- | --- | --- |
| GAP-001 | Platform User | Profile name, phone, profile updates | Mock profile contract |
| GAP-002 | Platform User | Search/pagination/profile detail | S1 adds protected stable-ID/lifecycle list/detail; richer query/profile remains Mock |
| GAP-003 | Identity Provider | List/detail/lifecycle | Mock query repository |
| GAP-004 | Identity Binding | List/search/detail | Mock query repository |
| GAP-005 | Organization | Organization list/detail; roots/unit list | Mock tree repository |
| GAP-006 | Membership | List by unit, end membership, change primary | Mock membership view; future commands |
| GAP-007 | Identity/Organization | Import/diff/batch and external-sync reads | Mock import workflows |
| GAP-008 | Role/Audit | Role metadata update/import; full Audit Center queries | S1 catalogs/assignments/lifecycle and bounded Platform policy editor use Real API in explicit module API mode; remaining operations stay Mock/unsupported |
| GAP-009 | Business/Agent | Drafts, revisions, proposals, publish, assembly | S2 closes Business create/read/edit, one Draft, typed proposals/confirmation/rejection, revisions, readiness and Frozen candidates through opt-in Real API. Agent assembly and publication remain Mock/unsupported in API-only mode |
| GAP-010 | Resources | Knowledge, retrieval, providers, events, plugins, lineage | S4 adds opt-in real source/capability catalogs, exact mapping revisions and durable TEST receipts; other resource projections remain Mock/unsupported. See S4 boundary below |
| GAP-011 | Operations | Tests, deployments, rollback, channels, instances, tasks, trace | S3 closes controlled TEST workflow deployment/start, real instances/tasks/commands and bounded timelines; release, channels, generic test execution and full Trace remain Mock/unsupported |
| GAP-012 | Model/System | Registry, validation, policies, entitlements | S6.1 closes real registry/policy metadata and independent grants under CR-S6-001; credential resolution, verification and effective execution remain unavailable |
| GAP-013 | End User | Conversation streaming, attachments, runtime actions | S3 adds opt-in real My Work/detail/Human actions using S1 PKCE/session; Conversation, attachments and authoritative Agent assembly remain Mock/unsupported |
| GAP-014 | Business publication | Atomic Business + explicitly declared Capability publication, immutable version/revision provenance | Frontend Repository.commit only; no guessed HTTP transaction endpoint |
| GAP-015 | Business analysis | Generated-only Knowledge Requirement detection, stable source-node deduplication | S2 real structured interview/Blueprint analysis generates requirements; explicit Human confirmation and exact-version binding. Real external Knowledge registry/verification remains unavailable; no manual requirement creation |
| GAP-016 | Knowledge lifecycle | Parse/index jobs, human retrieval verification evidence, scoped document retrieval | Synthetic job/index evidence through resource service; not real RAG evaluation |
| GAP-017 | Identity/session | Deployment-specific realm/client configuration and real external login acceptance | S1 real PKCE, memory-only bearer and verified current typed principal; default preview retains separate synthetic session |
| GAP-018 | Runtime authorization | Authoritative Business/Task runtime resource adapters | S3 closes current S1 checks against persisted instance/task relationships, exact versions and node configuration; every command rechecks, no implicit Platform grant |
| GAP-019 | User confirmation | Generic schema, revision-bound draft edit and atomic idempotent Action confirmation | S3 real Interaction projection, confirmed revision/key-bound Human commands and TEST start; unknown responses never replay or become Mock success |
| GAP-020 | Attachments | Context-bound upload, metadata, type/size/access validation and retry | Metadata-only mock, never uploads real file content or creates Knowledge Assets |
| GAP-021 | Release pipeline | Preflight, exact-version promotion, channel switch, rollback and effective policy drafts | Synthetic deployment snapshots and guarded local commands; no engine/provider integration |
| GAP-022 | Callback/trace | Trusted event verification, correlation, sequence, deduplication and reconciliation | Synthetic adapter evidence; never treats a browser flag as real signature proof |
| GAP-023 | Model registry | Capability detection jobs/evidence, effective policies, constrained deployment overrides | S6.1 stores immutable metadata revisions and non-effective constraint projections; no real detection, activation, deployment override or inference-provider call |
| GAP-024 | Import/source authority | Column mapping, source-qualified user/unit matching, field-level authority, preview revision and explicit external-removal reconciliation | Bounded CSV/XLSX frontend reader and Mock services; only authoritative fields change, external removal disables units without deleting membership/history |
| GAP-025 | Credential candidates | Independent reference lifecycle, provider/environment qualification and actor-scoped metadata access | Synthetic reference-only read model; selection rechecks enabled Human User and explicit fixture eligibility, never reads a secret or infers access from a model/role name |
| GAP-026 | Model admission | Runtime-pool admission, queue/budget outcome and model-not-started receipt | Independent synthetic fixture; rejected/unknown admission does not create messages, confirmations or Actions; no scheduler, quota engine or production policy decision |
| GAP-027 | Query consistency | Paginated filtered lists with stable sorting and cancellable/latest-response semantics | Shared frontend query contract; failures remain errors with prior rows preserved; unsupported server query is not silently guessed |
| GAP-028 | Dashboard aggregation | Business association counts and same-definition weekly Agent snapshots | Mock derives distinct role and Agent references from current Blueprint/capability records. Dataset references and prior-week snapshots are not currently recorded: neutral dash, never infer dataset count from fields or fabricate a trend. No new Backend aggregation endpoint |
| GAP-029 | Release confirmation | Independently authorized, revision-bound publication confirmation and atomic receipt/channel transition | P17's independent confirmation is represented by an explicit synthetic `release.publish` preview entitlement, never inferred from `role.manage`, administrator labels or Business Roles. Mock commit checks the captured read-set revisions atomically; no backend permission, approval workflow or production grant is introduced |
| GAP-030 | Runtime aggregates | Success-rate numerator/denominator/window and channel request-volume window | Unknown aggregates remain unrecorded. Existing instance state distributions may be projected; isolated or ignored callback traces never become successful transactions |
| GAP-031 | Agent priority | Scheduler priority configuration/enforcement | Formal A02's standard-priority example is explicit read-only fixture metadata. It is not added to AgentModelPolicy, dependency snapshots, publication gates or runtime scheduling; no invented priority enum or Backend scheduler contract |

OpenAPI discovery under GAP-010 now accepts a deliberately bounded JSON/YAML subset and document-local references. Limits: 1 MiB, 40 nesting levels, 30,000 parsed nodes, 1,000 reference expansions / 50,000 expanded nodes, 200 operations. External/cyclic references, YAML aliases/tags/multiline scalars, duplicate keys and unsupported OpenAPI callbacks fail explicitly. This is not a general YAML/JSON Schema validator, provider caller or event receiver. Imported candidates remain unbound Drafts until explicit public commands; no dependencies were added.

Existing real operations live exclusively in HttpRepository. No guessed future HTTP URL is called. A failed supported HTTP request remains an error, never an automatic mock success. Hybrid keeps mock-origin entities in the preview workspace; explicit real operations use real platform identifiers and return API-origin responses.

## S2 real Business boundary

Set `VITE_MODE_BUSINESSES=api` with the existing configured S1 API/SSO to opt in. Default
Mock/Hybrid product preview is unchanged. `HttpRepository.businesses` reuses the same authorized
transport; `RealBusinessWorkspace` adapts structured definitions, never writes Mock proposals or
uses a Mock resource to satisfy a real readiness gate. Business-scoped roles, capabilities,
knowledge, requirements, revisions and versions read the S2 context even if the corresponding
standalone resource module remains preview.

Remaining API-mode limits: authoritative catalogs currently resolve platform-global Business
Roles and Service Identities only; other registries fail closed. Business derivation, legacy
free-text rule editing, publication, published-capability version creation and runtime actions
are not silently mapped to a guessed contract. Typed rule/status/configuration/capability
definitions are available in S2 Blueprint APIs; the existing UI is not redesigned into a full
structured editor for every definition. Real Agent usage and unsupported integration aggregates
remain unknown (`—`), not synthetic zero/success. Lists load the first bounded server page;
enterprise-scale server-side filtering/pagination remains GAP-027.

## S3 real Runtime boundary

Explicit `VITE_MODE_WORK=api` or `VITE_MODE_INSTANCES=api` activates the shared real Runtime
surface on existing My Work, approvals, instance detail, H5 and TEST Playground routes. Configure
the existing S1 API/SSO; default Mock/Hybrid remains the complete preview. Typed RuntimeRepository
and RuntimeService use HttpRepository's authenticated transport, read all authorized keyset pages,
validate associations and separate read errors from empty results. No real request falls back to Mock.

Start uses the exact ready TEST deployment and `admin_test` source. Fields and available actions
come from current server projections; confirmation captures the task revision and one idempotency
key. Duplicate clicks share one write; receipt refresh is GET only. Explicit validation failures
preserve input for correction. Unknown write outcomes require verification, never blind replay.
Existing v1 Blueprints remain readable; v2 runtime definitions and existing Timer metadata survive
editing proposals. Creating/configuring runtime declarations remains through the public typed
Modeling API, not a new fixed template or an inferred UI rule.

Agent-context My Work accepts an explicit `business_id` filter and uses the same real task IDs as
Global My Work. This is a shared projection, **not** proof of Agent assembly or an Agent-derived
grant. Absent authoritative assembly context shows a bounded API-mode state; S5 is not implemented.
Profile names, broader identity/org queries (GAP-001–007), attachments, full Technical Trace/Audit,
Conversation/Event/Schedule adapters and PROD release are still gaps. Stable user IDs and unknown
aggregates are shown honestly; task completion is never presented as Business success.

## S4 incremental real Integration boundary

Opt-in `VITE_MODE_DATA_SOURCES=api` and `VITE_MODE_CAPABILITIES=api` reuse the existing S1
authenticated transport. Catalogs retain exact platform capability ID/version, lifecycle and
separate test evidence. The `id@version` frontend view key is not a new platform identifier.
Mapping reads the pinned Provider Binding revision; explicit save creates a new immutable binding
revision then revision-checked contract update, never changing classification, credentials or
historical Published payloads. A concurrent/newer binding blocks editing an older configuration.
If the second command fails, the first binding receipt remains; no automatic rollback or replay.

I08 TEST confirmation queues once, retains an uncertain request ID and refreshes by reads only.
Only verified passed output is presented as a test result. No automatic Review, evidence attachment,
Publish or Business Binding. I06/I09 sample checks stay local: no sample upload, Provider dispatch
or persisted real Test evidence. This bounded mapping editor supports explicit object-field paths;
array-index/unrepresentable paths remain preserved and explicitly unsupported for editing.

CR-S4-002 A1+A2 now authorizes bounded inputs inside existing I02/I04/I07. Real source creation,
immutable TEST bindings, local OpenAPI discovery and explicit callback machine/signing references
are connected through IntegrationConfigurationService/Repository. Each intent submits once and
retains partial receipts; closing a completed/partial receipt refreshes the catalog without resetting
the submit lock. Unknown outcomes are not replayed. No secret values or operator permits are created.
Import-only rejects unused binding fields and operations that real discovery would omit.

I05 reads exact latest-binding metadata history and queues one durable PostgreSQL discovery job;
receipt refresh is GET only. Disabled/newer bindings cannot be revived from an old selection. The
existing confirmation/test actions require actual complete Candidate/Review contracts; Detected
does not fabricate semantics, classification, result verification or authorization. Detailed contract
authoring and evidence attachment/publication remain through existing typed APIs under CR-S4-002 A2.
No new editor, navigation, schema/migration, permission action or backend endpoint was added.

Cross-resource dependency/Agent aggregates are not authoritative here;
API-mode deletion fails closed, never presenting Mock dependency counts as real authority.
Default Mock/Hybrid preview remains unchanged; no secret value is accepted or saved in the UI.
