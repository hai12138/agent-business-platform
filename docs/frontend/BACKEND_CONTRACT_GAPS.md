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
| GAP-009 | Business/Agent | Drafts, revisions, proposals, publish, assembly | Mock versioned frontend contracts |
| GAP-010 | Resources | Knowledge, retrieval, providers, events, plugins, lineage | Mock repositories |
| GAP-011 | Operations | Tests, deployments, rollback, channels, instances, tasks, trace | Mock repositories |
| GAP-012 | Model/System | Registry, validation, policies, entitlements | Mock reference-only credentials |
| GAP-013 | End User | Conversation streaming, attachments, runtime actions | S1 adds real PKCE/session for configured API access; End User runtime remains Mock |
| GAP-014 | Business publication | Atomic Business + explicitly declared Capability publication, immutable version/revision provenance | Frontend Repository.commit only; no guessed HTTP transaction endpoint |
| GAP-015 | Business analysis | Generated-only Knowledge Requirement detection, stable source-node deduplication | Mock analysis/change commands; no manual requirement creation |
| GAP-016 | Knowledge lifecycle | Parse/index jobs, human retrieval verification evidence, scoped document retrieval | Synthetic job/index evidence through resource service; not real RAG evaluation |
| GAP-017 | Identity/session | Deployment-specific realm/client configuration and real external login acceptance | S1 real PKCE, memory-only bearer and verified current typed principal; default preview retains separate synthetic session |
| GAP-018 | Runtime authorization | Authoritative future Business/Task runtime resource adapters | S1 real Casbin-backed current authorization/policies/data scope and Control Plane enforcement; Human Task is a typed permission primitive, not Flowable or a Business runtime |
| GAP-019 | User confirmation | Generic schema, revision-bound draft edit and atomic idempotent Action confirmation | Mock instance/task creation under one local commit; real command API absent |
| GAP-020 | Attachments | Context-bound upload, metadata, type/size/access validation and retry | Metadata-only mock, never uploads real file content or creates Knowledge Assets |
| GAP-021 | Release pipeline | Preflight, exact-version promotion, channel switch, rollback and effective policy drafts | Synthetic deployment snapshots and guarded local commands; no engine/provider integration |
| GAP-022 | Callback/trace | Trusted event verification, correlation, sequence, deduplication and reconciliation | Synthetic adapter evidence; never treats a browser flag as real signature proof |
| GAP-023 | Model registry | Capability detection jobs/evidence, effective policies, constrained deployment overrides | Mock detection and candidate revisions, no inference-provider calls |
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
