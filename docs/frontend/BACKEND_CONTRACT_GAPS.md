# Backend Contract Gaps

These are frontend adapter gaps, not approved backend changes. Mock/Hybrid preview remains complete. API-only reports unsupported operations explicitly. No backend schema, migration, or endpoint is added by this task.

| ID | Module | Missing capability | Current handling |
| --- | --- | --- | --- |
| GAP-001 | Platform User | Profile name, phone, profile updates | Mock profile contract |
| GAP-002 | Platform User | List/search/pagination/detail | Mock query repository |
| GAP-003 | Identity Provider | List/detail/lifecycle | Mock query repository |
| GAP-004 | Identity Binding | List/search/detail | Mock query repository |
| GAP-005 | Organization | Organization list/detail; roots/unit list | Mock tree repository |
| GAP-006 | Membership | List by unit, end membership, change primary | Mock membership view; future commands |
| GAP-007 | Identity/Organization | Import/diff/batch and external-sync reads | Mock import workflows |
| GAP-008 | Role/Audit | Platform/business roles and audit queries | Preview-only repositories; no S1-03 |
| GAP-009 | Business/Agent | Drafts, revisions, proposals, publish, assembly | Mock versioned frontend contracts |
| GAP-010 | Resources | Knowledge, retrieval, providers, events, plugins, lineage | Mock repositories |
| GAP-011 | Operations | Tests, deployments, rollback, channels, instances, tasks, trace | Mock repositories |
| GAP-012 | Model/System | Registry, validation, policies, entitlements | Mock reference-only credentials |
| GAP-013 | End User | Session/OIDC initiation, conversation streaming, attachments, actions | Mock session and structured events; not production authentication |
| GAP-014 | Business publication | Atomic Business + explicitly declared Capability publication, immutable version/revision provenance | Frontend Repository.commit only; no guessed HTTP transaction endpoint |
| GAP-015 | Business analysis | Generated-only Knowledge Requirement detection, stable source-node deduplication | Mock analysis/change commands; no manual requirement creation |
| GAP-016 | Knowledge lifecycle | Parse/index jobs, human retrieval verification evidence, scoped document retrieval | Synthetic job/index evidence through resource service; not real RAG evaluation |
| GAP-017 | Identity/session | Current authenticated principal, session expiration and OIDC callback binding | Synthetic stable-ID PreviewSession; no credentials or tokens stored |
| GAP-018 | Runtime authorization | Actor/task/Business Role/scope/version guards and separate control-plane entitlements | Explicit synthetic fixture facts; not S1-03/Casbin or a server authorization engine |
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

Existing real operations live exclusively in HttpRepository. No guessed future HTTP URL is called. A failed supported HTTP request remains an error, never an automatic mock success. Hybrid keeps mock-origin entities in the preview workspace; explicit real operations use real platform identifiers and return API-origin responses.
