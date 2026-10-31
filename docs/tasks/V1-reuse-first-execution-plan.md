# Remaining V1 delivery — mature components and platform adapters

Status: **ACTIVE EXECUTION PLAN / V1 NOT ACCEPTED**, revision 1, 2026-10-04.
Latest executed checkpoint: [S6 KnowledgeEngine adapter](S6-knowledge-engine-adapter.md)
records fixed source/image observations, license/security/resource gaps and 121 passing
offline/pure regressions. RAGFlow remains unpromoted and no real model call occurred.
Next slice: [IndexGeneration and processing persistence](S6-index-generation-persistence.md)
now records the explicitly released nine-draft reuse and an actual uncomposed platform
persistence implementation, 16 PG/138 offline tests plus persistent restart/separate
restore. Main API/catalog/middleware/Outbox composition was rejected by automatic
approval review and reported with a concrete request; that dependent wiring is blocked.
No duplicate content module/schema bypasses either protection or the review rejection.
Current update: the human subsequently directly authorized the seven composition files,
existing-page wiring, isolated tests and local commit. Current evidence is recorded in
[S6 platform wiring](S6-content-platform-wiring.md). The historical rejection is preserved;
it is no longer the authority blocker for those files. Engine/model admission remains pending.
This plan covers every remaining obligation through the original V1 delivery end,
including unfinished earlier-stage acceptance, S6/S7, deployment and operations.
It adds no product features and authorizes no production deployment or external send.

## Authority and working rule

User directions, relayed verbatim by the coordinating thread:

- 2026-10-04 07:42:33 UTC: “包括后续所有的选型，最好制定到执行计划的文档中，我们不要花大量时间造轮子”.
- 07:43:35 UTC: “不只当前知识库阶段，也包括后续产品结束的所有未完成阶段”.
- 07:45:09 UTC: “这是核心，你帮我分析确认，并且将指定选型写入到执行计划中，然后就推进计划吧，不用再向我确认，并且你告诉我一下到什么时候可以完成可以交付的初版”.

The implementation owner may make and record ordinary technical selections, interface/data
designs, scoped implementation, additive isolated migration tests and local checkpoints
within this existing product scope. Earlier task wording requesting separate human approval
of each such technical CR is superseded for this work. Keep a reviewed change record with
sources, alternatives, exact contract/schema changes, compatibility, tests and rollback;
the absence of another approval question is not evidence that a dependency passed its gate.

Existing frozen component choices are verified and reused first, not casually replaced.
For an unmet capability: examine the current component, then a mature public integration,
then a narrow adapter. New general parsing, chunking, indexing, retrieval, scheduling,
identity, cryptography, messaging or observability engines are not the default answer.
“No new dependency” and “the mature component is not yet admitted” are insufficient reasons
to implement a substitute engine. A blocked component makes its dependent feature blocked.

An exceptional custom implementation needs evidence that mature alternatives cannot meet
the requirement, a bounded responsibility, maintenance/security cost, owner, acceptance
test and replacement strategy. Platform-specific authorization, version/confirmation,
domain state and integration mappings remain necessary platform code; they do not turn
the platform into a general engine. No such evidence currently justifies the C0 engine.

Retain hard stops for product/authority expansion, unresolved frozen-source conflicts,
41 protected paths, real credentials/persistent account access, spend/budget, system
security changes, destructive operations, PROD and real external sending. Real model
tests still follow model-page readiness plus explicit safe credential/budget/egress
admission. Do not promote manifests or consume candidates in production code/images
before required provenance/license/security/adapter gates actually pass. Isolated
qualification may evaluate an unpromoted exact artifact only with recorded ownership,
provenance and resource/safety boundaries; it cannot count as production consumption.

## Sources and actual starting point

The scope comes from [V1 DoD](../baseline/V1_DOD.md),
[Technology Stack](../baseline/TECH_STACK.md),
[Dependency Baseline](../baseline/DEPENDENCY_BASELINE.md),
[Architecture Baseline](../baseline/ARCHITECTURE_BASELINE.md), accepted ADRs 0001–0007,
`THIRD_PARTY_MANIFEST.yaml`, `LICENSE_INVENTORY.md`, `infra/images.lock`,
`infra/mirror-manifest.yaml`, the S5 closure/CP3/non-model records, and
[S6/S7 implementation](S6-S7-implementation.md). Old audit/matrix OPEN rows are historical
evidence, not new defect assertions. Protected `docs/PROJECT_STATUS.md` is historical;
it is not rewritten to make the worktree appear current.

Branch: `codex/s5-remediation-real-test-delivery`.
Route-review starting HEAD: `d5183604499436ebb1fe41637d9ed9b1de3e526e`.
S6.1 metadata was committed in `8bafc1d`; it has isolated PG/HTTP and browser-double
evidence, but no effective provider/model. S5 CP1–CP5 have scoped implementation and
regression evidence, not complete three-Business system acceptance. Gate A remains
NOT_PASSED and Gate B NOT_STARTED. No S6 content acceptance exists.

## Knowledge route correction and preserved C0 work

**Decision (superseded 2026-10-29):** the earlier qualification target was RAGFlow v0.27.2,
not `latest` and not the 1.0 release candidate.

**Decision:** the qualification target is now official **RAGFlow v1.0.0-rc2**, commit
`ac29b4b29928ca65d3efca19b6cfae3f86069b81`, tag index digest
`sha256:2fc19b4c8bbb589e6ea2debd641e1e83a92ad5f9b398c121d46c9f56f296ba6e`. The linux/arm64
child is `sha256:f76da80539ff47ec999b03a5f45e131c93d2c77dea875df6e6a277a48d7572f5`. This is
an owner selection for validation, not a promoted image. The existing v0.27.2 public codec
is not the rc2 adapter. See
[the selection record](RAGFLOW-V1-RC2-SELECTION-20261029.md). Reuse parsing/chunking/index/retrieval through supported public
interfaces once an exact snapshot passes GATE-DEP-01. Platform code owns File/Attachment/
Knowledge identities, current Human and Business permissions, exact version mappings,
publication, binding, receipts, audit and UI. Engine-private schemas/DTOs never become
platform contracts. RAGFlow's own agents/templates do not replace DSH or create Business
templates. Embedding and optional reranking remain separately admitted dependencies.

RAGFlow is a named architectural candidate, **not an already admitted consumable release**:
the manifest still has null version/commit/artifact and an unverified release-license
conclusion. No accepted knowledge-specific ADR pins it; ADR 0006 requires candidate
promotion. The earlier C1–C4 plan already recommended RAGFlow first and Tika only for a
demonstrated parser gap, but wrongly allowed an interim local engine to proceed first.
That sequencing is now corrected. No second standalone parser is selected now.

The pause arrived after an atomic patch completed. All nine executable/SQL draft files
below are retained unmodified and unstaged; none has been migrated, imported into the
application composition, installed, run or accepted in this C0 attempt:

| Preserved path | Actual written scope | Classification / disposition |
| --- | --- | --- |
| `apps/api/agent_platform_api/content/__init__.py` | Package marker | Inert draft. |
| `apps/api/agent_platform_api/content/domain.py` | Upload/settings/command and response DTOs, file-name/base64/UTF-8 guards; `segments()` normalizes NFC/newlines and makes fixed 2000-character chunks with 200 overlap; parser/method constants and local index/citation DTOs | File validation and governance DTOs are platform work. `segments()` is custom engine logic. Retrieval input/output types exist, but actual matching/retrieval execution does not. Freeze this mixed draft until adapter contract review; do not call it RAGFlow integration. |
| `apps/api/agent_platform_api/persistence/content_migrations.py` | Explicit 0050–0052 up/down runner | Unexecuted scaffold; no startup registration. |
| `migrations/platform/0050_content_files.{up,down}.sql` | File bytes/hash, capacity counter, immutable receipt/outbox draft | Platform governance/storage candidate; schema not applied or validated. |
| `migrations/platform/0051_knowledge_drafts.{up,down}.sql` | Asset/revision/exact source relationships and guards | Platform governance candidate; schema not applied or validated. |
| `migrations/platform/0052_knowledge_processing.{up,down}.sql` | Jobs/leases/attempts plus platform-local normalized text, chunk/index and retrieval/verification tables | Mixes platform job/evidence with local engine storage assumptions. Reconcile with public engine job/document/index identities before any application. |

There is no C0 repository/service, API router, authorization catalog edit, worker,
frontend connection or test implementation. No C0 tests, new containers/volumes or
migrations ran. Existing eight S5/S6.1 containers and Vite services were not stopped.
Two owned task documents had approval/status edits. Forty-one protected hashes matched
at pause. No reset/clean/stash/rollback/staging/commit was used to hide unfinished code.

Minimum correction: preserve this draft; qualify the mature engine first; record one
revised content design mapping each public operation to engine behavior and platform
authority. Retain only needed governance pieces after review. Replace the planned local
engine dependency with the adapter; do not layer mature RAG on top of a duplicate custom
engine. Schema edits remain additive and explicit. No data conversion is needed yet
because none of these migrations has run. This paragraph is a plan, not a claim that
the replacement has already been implemented.

## Selection register: identity, status and evidence

`Frozen` means repository-approved identity, not new end-to-end acceptance. `Direction`
means the owner has selected the route to qualify; exact consumable snapshot still
requires verification. `Research` is an option, not a dependency commitment. For every
row, full commits/hashes/transitive license closure remain in authoritative locks, never
reconstructed here. Official pages below were read on 2026-10-04 where stated; mutable
documentation does not prove behavior of a pinned release.

| ID / remaining area | Selected reuse direction; version/status | Official source and license facts / outstanding check |
| --- | --- | --- |
| R01 Knowledge parsing/chunk/index/retrieval, C1/C2 | **Direction: RAGFlow v1.0.0-rc2 qualification target**, existing `candidate_pin`; commit and image digests recorded 2026-10-29; consumption pending. The v0.27.2 direction is superseded. Tika is fallback research only for a demonstrated parser gap. | Official tag `v1.0.0-rc2` commit `ac29b4b29928ca65d3efca19b6cfae3f86069b81`. Tag index `sha256:2fc19b4c8bbb589e6ea2debd641e1e83a92ad5f9b398c121d46c9f56f296ba6e`; linux/arm64 `sha256:f76da80539ff47ec999b03a5f45e131c93d2c77dea875df6e6a277a48d7572f5`. Source LICENSE at that commit is Apache-2.0; transitive closure unverified. |
| R02 Embedding/reranker/OCR/model artifacts | **Research: models supported by the selected RAGFlow snapshot and approved gateway/provider**, exact model/version/license pending. No invented BGE/DeepSeek compatibility. | R01 official model configuration is capability evidence only. Provider endpoint terms, model weight license, hashes, quality, CPU/GPU/RAM and outbound data need actual selection; no calls/downloads approved by this plan. |
| R03 File/Attachment, Knowledge publication/bindings, retention | **Direction: existing PostgreSQL/Psycopg platform storage plus R01 engine-owned derived storage**, PG 16.15-alpine3.24 / Psycopg 3.3.6 frozen. No new blob store selected. | [PG 16](https://www.postgresql.org/docs/16/) and repository image/driver locks; PostgreSQL / LGPL-3.0-only respectively per inventory. Larger file retention/streaming profile and engine storage ownership pending; do not assume PG is final unlimited blob storage. |
| R04 Model gateway/protocol/usage, C6 | **Direction: LiteLLM OSS gateway**, existing `candidate_pin`, consumable version/commit/image pending. Preserve paused provider drafts. | [Official docs](https://docs.litellm.ai/docs/) describe unified calls, routing and cost tracking. [License](https://github.com/BerriAI/litellm/blob/main/LICENSE) distinguishes MIT content from `enterprise/`; needed features and exact bundle must be checked. No blanket all-MIT claim. |
| R05 Analyst/Agent runtime and S5 recovery | **Frozen: DSH 0.1.6-alpha.2 + existing Gateway 1.1.0 Linux artifact**, exact source/hash in manifest. | [Official source](https://github.com/deepseek-ai/deepseek-harness), repository artifact/provenance; MIT closure recorded. Reuse frozen runtime, no DSH Core edit or replacement with RAGFlow agent templates. |
| R06 Workflow/designer/tasks | **Frozen: Flowable 8.0.0 + bpmn-js 18.28.0**, existing adapter. | [Flowable](https://www.flowable.com/open-source/docs/) / [bpmn-js](https://bpmn.io/toolkit/bpmn-js/); Apache-2.0 / bpmn.io per inventory. Keep attribution. Existing exact release contract evidence is authoritative. |
| R07 SLA/calendar/scheduled trigger, C5 | **Direction: evaluate existing Flowable timer/calendar facilities first**, same frozen engine; standard runtime timezone functions. Any holiday/calendar package is research only with no version selected. | [Timer/calendar documentation](https://www.flowable.com/open-source/docs/bpmn/ch07b-BPMN-Constructs/#timer-event-definitions) read; exact 8.0.0 public adapter accessibility, calendar correctness and pause/resume behavior still need tests. No engine-private Java customization or a homegrown generic scheduler by inference. |
| R08 Plugin manifest/config/dependency graph | **Direction: existing typed Business/Agent references, PG and validation stack**, exact current locks. No generic code-upload runtime or graph database. | Frozen Product/Domain/Architecture; versions/licenses inherited from R03/R06/R11. Business-specific version/governance mappings remain platform work; existing graph/query limits need measurement before considering another component. |
| R09 Notification/event-trigger/channel integration | **Direction: reuse existing durable platform Outbox/Inbox and official Feishu/WeCom public APIs or SDKs**; first real channel depends on an available authorized tenant, neither excluded. SDK versions/licenses pending. | [Feishu docs](https://open.feishu.cn/document/home/index) yielded no readable body; [WeCom docs](https://developer.work.weixin.qq.com/document/path/90664) fetch failed. Exact supported card/callback/verification/idempotency/SDK contracts remain research, not verified facts. |
| R10 Identity/permissions/egress/secret handling | **Frozen: Keycloak 26.7.4 + PyCasbin 1.43.0**; existing platform policy/egress facts. **Direction: deployment-provided secret references**, secure owner/backend pending; no new vault engine. | [Keycloak](https://www.keycloak.org/documentation) / [PyCasbin](https://github.com/casbin/pycasbin); both Apache-2.0 per inventory. Need real federation/logout/revoke and secret-resolution tests. Existing candidate metadata is not secret storage. |
| R11 Web/H5/Conversation/Interaction Schema | **Frozen: React 19.3.0, TypeScript 6.0.3, Vite 8.3.0, FastAPI 0.141.1**, existing UI/HTTP/streaming. | Official React/TypeScript/Vite/FastAPI projects linked in their locked packages; MIT / Apache-2.0 / MIT / MIT per inventory. No app generation, per-Business frontend or new UI framework; live API/SSO/Figma checks remain. |
| R12 External system query/action/callback | **Frozen: governed public HTTP and Psycopg adapter**, exact current contracts/3.3.6 driver; real target system pending owner. | R03 plus S4 integration/capability contracts. Vendor documentation, account scope and real reconciliation evidence depend on target; do not create arbitrary SQL/MCP executors or claim fixtures are the customer system. |
| R13 Release promotion/rollback and exact snapshots | **Direction: existing platform version/receipt/PG mechanisms plus standard container tooling**, deployment runtime row R14; no new release orchestrator. | ADR 0006/0007 and V1 DoD. Release current-route/confirmation semantics are platform-specific code; TEST availability is not PROD publication. Tool versions inherit locks; routing/rollback design and validation still required. |
| R14 Formal images/readiness/single-customer deployment | **Direction: retain current Docker Compose deployment route**, existing PG/Keycloak/Flowable image digests; complete Web/API/Workers/Gateway images. Exact Compose/runtime delivery version/license inventory pending. | [Docker Compose docs](https://docs.docker.com/compose/) read. Host Engine availability is not a qualified delivery artifact; `start-dev` Keycloak compose is not PROD-ready. No Kubernetes/orchestrator expansion. |
| R15 Persistence/backup/restore/upgrade | **Direction: pinned PostgreSQL backup tools and each promoted engine's supported backup/export**, PG 16.15-alpine3.24; third-party engine tool versions follow R01/R04. | [PG 16 backup docs](https://www.postgresql.org/docs/16/backup.html) read, PostgreSQL license. Backup encryption/storage backend/retention and owner credentials pending; do not implement custom backup format/crypto. |
| R16 Trace/metrics/audit/operations | **Direction: existing platform Timeline/Audit/technical trace**, assess customer telemetry sink first. **Research: OpenTelemetry** if an instrumentation/export gap remains; no collector/backend release selected. | [OpenTelemetry docs](https://opentelemetry.io/docs/) read; SDK/collector/transitive license/version pending exact bundle. Do not self-build a metrics store/dashboard backend or conflate technical trace with Business Facts. |
| R17 SBOM/licenses/vulnerabilities/artifact provenance | **Direction: standard scanning tools**; **research: Syft/Trivy**, qualify/reuse any already evidenced snapshot before selecting a new one. Versions/hashes pending. | [Syft](https://github.com/anchore/syft) and [Trivy](https://github.com/aquasecurity/trivy) read; both upstream pages label Apache-2.0, full tool/database closure pending. No handwritten package/vulnerability detector. |
| R18 Internal mirror/offline customer delivery | **Direction: organization-owned registry/package/source artifact storage**, existing mirror manifest; service/vendor/version/license pending owner facility. | `infra/mirror-manifest.yaml` still says `pending_organization_registry`. Select an existing organizational facility first; no Harbor/registry server or other startup service implicitly added. |
| R19 Integration/browser/security/performance/accessibility acceptance | **Direction: existing pytest/Vitest/browser harness and official browser automation**, frozen test locks; existing isolated Playwright source evidence must be qualified for delivery tooling. New load/a11y tools only on measured gap. | pytest 9.1.1 / Vitest 5.0.1 per inventory, MIT; browser/tool licenses and exact binary from retained harness evidence, not guessed. Reuse assertions/scenarios; transport doubles cannot satisfy real integration. |
| R20 Three-business/final human handoff | **Direction: existing dynamic platform and R19 test tools**, no new engine/component/version. | V1 DoD and frozen UI/Figma. Independent owner supplies the third unknown Business only after Core freeze; human visual/security/operations owners sign actual evidence. No invented blind-test template. |

R01 qualification update: the earlier v0.27.2 source commit and public image digest were
measured; see the executed checkpoint for those historical values. Upstream Compose at that
snapshot uses Valkey and PGSTY Silo under its `redis`/`minio` service names.
Dependency/license/source-image provenance/security/capacity gates remain open. The current
qualification target is v1.0.0-rc2, recorded above; that selection does not close these gates.

Upstream sources establish research facts, not approved manifests. RAGFlow's
[1.0.0-rc1 release notes](https://github.com/infiniflow/ragflow/releases/tag/v1.0.0-rc1)
describe an irreversible 0.27.2 data upgrade and missing Team/Me permission support.
The 2026-10-29 selection replaces that exclusion for **v1.0.0-rc2 only**. Its release notes
say rc1 data can be upgraded directly, Team/Me sharing is added, and an arm64 image exists.
Those notes do not prove public-API compatibility with the v0.27.2 codec. Do not mix the
two wires.
LiteLLM's latest-release API reports v1.104.0, but recency is not
selection evidence. Neither observed upstream release has been installed or promoted.
Sources: [RAGFlow releases](https://github.com/infiniflow/ragflow/releases),
[LiteLLM release metadata](https://api.github.com/repos/BerriAI/litellm/releases/latest).

The fixed-version [RAGFlow HTTP reference](https://raw.githubusercontent.com/infiniflow/ragflow/v0.27.2/docs/references/http_api_reference.md)
requires a narrow adapter review: parsing forwards embedding requests; `user_id` is
attribution, not platform authorization. No real parse/embedding invocation is allowed
while the model gate is closed. Verify empty `document_ids` broadening semantics and
default knowledge compilation before dispatch. The adapter must return locally for an
empty authorized set, never drop malformed/oversized filters, check each returned ID,
recheck current grants before exposure and serve citations through platform authority.
Explicitly disable compilation/KG/cross-language/enrichment in the bounded profile.
Create new index generations on rebuild; retain exact historical mappings. These are
platform requirements to test, not guarantees supplied by the engine. No RAGFlow chat,
Agent, workflow, user-account or code-executor product surface is adopted.

The coordinator identified Haystack + Docling + pgvector as a possible fallback only
if RAGFlow fails resource/security/citation qualification. This combination is **not
selected**: it requires more platform orchestration and separate snapshot/license
research. [Haystack releases](https://github.com/deepset-ai/haystack/releases),
[Docling converter](https://docs.haystack.deepset.ai/docs/doclingconverter),
[Docling source](https://github.com/docling-project/docling) are research leads, not
locally verified pins. Do not install a parallel knowledge platform speculatively.

Read-only capacity snapshot on 2026-10-04: host 24 logical CPUs, 31.79 GiB physical
RAM and 6.49 GiB currently free; Docker reports 24 CPUs and 15.51 GiB total VM memory,
shared with eight existing test containers. System/workspace drives have approximately
24.68/221.50 GiB free, but Docker data-disk placement/available capacity was not verified.
The [0.27.2 README](https://github.com/infiniflow/ragflow/blob/v0.27.2/README.md) states
4 cores, 16 GB RAM and 50 GB disk prerequisites for the engine, not the entire platform.
This does **not** establish full-stack headroom. The coordinator's reported engine
store/service closure (MySQL, Redis, object storage, ES or Infinity) still needs exact
pinned Compose/license/resource verification. Do not install until a safe isolated
resource plan is established; do not stop old services or change VM/sysctl settings.
The [security advisory index](https://github.com/infiniflow/ragflow/security/advisories)
also needs version-specific triage; version pinning alone is not security acceptance.

## Per-selection adaptation, cost and acceptance

The cost entries describe required work, not measured resource capacity. Every owner is
the implementation lead unless an external owner is named. Unknown resource/operational
cost blocks promotion; it is not silently estimated as zero.

| IDs | Reuse and minimum platform adaptation; explicit no-reimplementation boundary | Deployment/maintenance and architecture compatibility | Acceptance and upgrade/replacement strategy |
| --- | --- | --- | --- |
| R01–R02 | Engine owns parsing/chunking/search and model processing; platform maps exact File/source/job/index/citation identity and filters current authorized scope before exposing results. No local substitute parser/index/ranker. | Additional engine stores/services/models may be needed. Enumerate every image, weight and network dependency; measure CPU/RAM/disk/startup on Linux amd64. Isolate engine credentials/volumes/private DB; do not touch host sysctls without approval. | Exact release API spike: PDF/DOCX/text, provenance, denied document isolation, crash/retry/unknown resolution, immutable old index, upgrade/rebuild/restore. Disable unsupported query/agent/generation features. Keep old promoted snapshot and adapter conformance corpus for rollback. |
| R03 | PG stores platform-owned facts and approved original File content; engine storage remains behind adapter. Platform defines Attachment context, publication and binding confirmation. No independent blob-storage engine or invented engine chunk tables. | Measure original/derived/WAL/backup growth, larger formal PDF workload and transfer limits. Dual persistence needs correlation/reconciliation; no cross-DB atomicity claim. Retention/encryption owner required. | Byte/hash equality, exact-version citations, revocation, idempotency, retention and restore into new resources. Change storage by stable IDs and explicit migration with reversible routing; never delete historical evidence. |
| R04 | Mature gateway handles admitted provider protocol/routing/usage facilities; platform owns budget authorization, exact policies, confirmation, egress and credential references. No new multi-provider gateway. | Verify OSS feature coverage and provider/version compatibility; gate optional stores/services and total cost. Avoid duplicate retry layers and unintended fallback spend. Protected drafts stay unchanged pending an exact overlap disposition. | Official API contract fixtures first; later small admitted real calls, timeouts/unknown/usage accounting and no secret leaks. Pin gateway/provider snapshot; replay contract corpus before upgrade; rollback to retained image. |
| R05–R06 | Reuse runtime/workflow public seams and shared Task/Instance identity; complete missing product mappings and real end-to-end assembly. No workflow engine, DSH Core or per-channel task copy. | Existing engines require formal images/volumes/readiness, independent DB ownership and failure correlation. Artifact PASS alone does not prove assembled system. | Real two reference Businesses, H5/Web/conversation/My Work, cancellation/current revoke/restart. Engine/SDK contract suite per pin; preserve running-instance old version on upgrade/rollback. |
| R07 | Translate approved generic SLA/calendar/trigger configuration to supported engine scheduling. Platform owns Business values and dedup identity; do not rewrite a scheduler/timezone database. | Public API feasibility and holiday/calendar coverage are unresolved. No private engine table access or automatic custom Java deployment. If gap persists, compare mature bounded calendar library before implementation. | DST, holidays, pauses, repeated timers, restart, duplicate delivery and current permissions. Pin calendar data and engine semantics; old Business versions retain behavior. |
| R08 | Reuse typed schemas, existing catalogs and exact references for manifest/configuration/impact; no plugin sandbox, expression VM or graph engine. | Governance schema/permission work is necessary; existing PG relationship queries must meet measured scale. Nothing requires arbitrary uploaded code execution. | Configuration rejection, cycles/impact, exact versions and stale/revoked bindings. Version manifests and run compatibility checks without changing historic hashes. |
| R09 | Reuse installed durable delivery state and official channel protocol/crypto SDKs. Platform translates identity/Interaction Schema/confirmation/result and persists dedup/unknown receipts. | First real channel requires tenant owner, callback network/HTTPS, SDK license, quotas and safe credential references. No actual sends from this plan; no Kafka/broker by default. | Signed callback/replay/current permission, same Task/Instance, card confirmation and lost receipt. Test both adapter contracts, at least one real channel; other exclusion needs explicit scope acceptance. Pin API/SDK and retain protocol fixtures. |
| R10 | Keycloak authenticates, Casbin evaluates current platform facts, deployment facility resolves secrets. Platform owns durable identities/roles/egress. No custom IdP, policy engine or vault/crypto. | Real SSO and secure secret backend require operator ownership. Formal Keycloak configuration and network certificates are unresolved; no ACL/security relaxation. | Logout/revocation/cross-owner/service denial and tightening egress; secret redaction/rotation. Re-run OIDC/Casbin contracts on upgrade; preserve Platform User identity mappings. |
| R11 | Existing fixed UI, typed transport and shared interaction renderer; map real statuses rather than preview success. No generated business apps/framework switch. | Remaining API routes and Web/H5 behavior need integration; known bundle warnings require measured performance decisions, not automatic rewrite. | Real API browser paths, stale replies, duplicate/unknown writes, access clearing, Figma/a11y/human checks. Keep contract compatibility and existing component regression. |
| R12 | Reuse approved provider connectors, validation and callback boundaries; write only target-specific public-contract mappings. No universal ETL/SQL/integration engine. | External sandbox/account/network and target owner required; fixtures stay isolated. Vendor quota/maintenance depends on target. | Real read+idempotent action, unknown/reconcile, callback replay and rollback-routing with retained effect evidence. Pin target API schema and run contract tests before upgrade. |
| R13–R14 | Platform owns governed immutable promotion/routing receipts; Compose/build tools own process/image/network/volume mechanics. No self-built deployment orchestrator. | Produce full service images/readiness/secrets/volume plan, test on owned resources after Gate A. Existing development compose needs production hardening without executing PROD. | Same artifact TEST→PROD mechanism tested safely; authorization, concurrent promotion, rollback and old instances; readiness/persistent restart. Actual PROD remains separately authorized. Pin artifacts; retain prior route/snapshot. |
| R15 | Engine/PG tools perform exports/restores; platform runbook coordinates resource identities and consistency checkpoints. No custom backup codec/encryption. | New restore resources, backup encryption/access/retention, recovery owner and disk space must be explicit. RPO/RTO measured, not promised. | Full platform+engine references/bytes/permissions restored; upgrade failure and rollback drills. Check backup-tool compatibility with exact server versions; keep restorable prior snapshot. |
| R16 | Reuse actual audit/timeline facts; standard telemetry exporter/sink only if needed. Platform maps trace IDs and safe redaction. | Collector/sink operations and data retention/cost assessed before adding a service. No external telemetry leakage; blocked exporter cannot become a business authority. | Correlated action/event/technical failure, retry/dedup/worker health, no content/secrets in logs. Pin semantic conventions/exporter and check backward compatible views. |
| R17–R18 | Standard tools build SBOM/scan; organization registry retains immutable packages/images/source artifacts. Platform assembles evidence/triages exceptions. | Scan databases and offline mirrors need upkeep and owner-provided authenticated facilities. No assumption that a mutable upstream package is retained internally. | Verify signed/hash identity, transitive licenses/NOTICE and actionable CVE disposition; offline pull/build/rollback. Mirror gate precedes first private delivery; rerun scans for each promoted closure. |
| R19–R20 | Reuse existing acceptance tools and frozen generic scenarios; owner supplies independent third case. No test-double promotion, auto human approval or custom load-test engine. | Engineering capacity and external owners limit dates; retain exact source/artifact/evidence correlation. Scope visual/performance checks to actual artifact. | Full regression/security/egress/recovery/client/channel matrices, three-business gate, human visuals and operator handoff. Keep regression corpus for every future release. |

Do not add OPA, Apache Camel, SeaweedFS, OpenBao, Kafka, Neo4j or APISIX as V1 startup
dependencies; the frozen stack explicitly excludes them. Engine-bundled transitive
services must also be inventoried and assessed rather than hidden behind one image.

## Execution dependencies and immediate research

1. **Current correction (documentation-only checkpoint):** freeze the nine C0 drafts,
   record this selection register and revised authority, validate documentation and
   protected hashes. No engine code/tests/migration/installation in this checkpoint.
2. **Mature-engine qualification, before dependent implementation:** compare exact
   RAGFlow release snapshots; resolve full commit and Linux artifact digest, public
   API coverage, component closure/licenses, resource footprint, offline/model calls,
   immutable-index strategy, document filter isolation and recovery. Evaluate LiteLLM
   OSS feature/secret/provider compatibility alongside it. Read-only research is ready;
   isolated dependency work must remain inside existing ownership/security boundaries.
3. **Revised content change record:** map R01–R03 into File/Attachment/Knowledge public
   contracts, current permissions and exact version mappings; review the paused 0050–52
   assumptions before replacing any draft. Lead records ordinary technical decisions
   under current authorization; escalate only genuine safety/authority/product conflict.
4. **Implement and validate S6:** mature content adapter, publication/binding/Attachment,
   R07/R08 generic plugin behavior, model-page/protocol readiness. Group contract/design
   records by ownership, not one user question per endpoint. Preserve S6.1 and all S5 work.
5. **External model gate:** secure credentials, exact endpoint/model, budget and fictitious
   egress data supplied/approved; then real embedding/RAG/provider tests. Unmet gate stays
   Real Integration Pending; metadata/doubles do not complete it.
6. **S7 and Gate A completion:** R09/R12/R13, complete two reference Businesses, then
   freeze Core and request independent third input; full Web/H5/current authority/anomaly
   regression. Real SSO/channel/system owner actions remain separate. No Gate B before A.
7. **Gate B and original delivery end:** formal R14 images/readiness/persistent restarts,
   R15 restore/upgrade/rollback, R16 operations, R17 security/licenses, R18 mirror,
   R19/R20 visuals/runbooks/handoff. Validate PROD promotion mechanism in isolated scope;
   do not execute PROD without explicit authorization.

Specific research to resolve next: RAGFlow stable vs RC public API and immutable dataset
snapshot support; actual PDF/DOCX provenance and selected-document retrieval isolation;
no-network parsing and model auto-download behavior; full engine dependency resource/
license closure; LiteLLM OSS-only feature fit; Flowable 8.0.0 public timer/calendar seam;
readable official Feishu/WeCom SDK callback/card/signature contracts. Failed official
channel fetches above require an accessible official source or coordinator-assisted
research; no remembered protocol is substituted. Ordinary technical selection is owned
here and does not wait for a repeated user approval.

## Initial delivery definition and estimate

**Deliverable initial V1:** one customer's isolated installable platform, fixed Web/H5,
ordinary Conversation/Portal/global and Agent My Work over the same facts; real dynamic
procurement and work-order closures plus the independent third Business; governed
text/Markdown/PDF/DOCX Knowledge with exact citations/publication/bindings and contextual
attachments; real admitted model/RAG; generic SLA/calendar/notification/trigger behavior;
at least one actual WeCom or Feishu E2E channel and a real external read/action system;
versioned release/rollback, permissions/egress, audit/recovery, full artifacts/mirror and
operator handoff. This is the existing DoD, not a smaller mock demo relabeled delivery.

The other real channel is optional only with the explicit V1 exclusion accepted by
the user; its shared contract tests remain required. Arbitrary OCR/scanned formats,
legacy DOC, broad crawling, extra parser platforms, general plugin execution sandbox,
new orchestration/telemetry backends and HA expansion are not new commitments here.
Do not defer a required format or generic behavior merely to hit a date. A development
preview can precede acceptance, but it must be named as such.

Planning assumptions: one implementation owner, unchanged original scope, continued
access to this workstation and isolated resources, timely owner responses, no major
candidate incompatibility. Existing code reduces basic UI/runtime work; remaining
knowledge integration, model admission, plugin execution, release/channel assembly and
whole-system delivery are substantial. There is no measured full-system delivery
velocity yet; estimates are engineering planning ranges, not a guaranteed autonomous
wall-clock schedule. Re-estimate after the exact RAGFlow qualification spike and first
real upload→retrieve→cite path.
The offline adapter slice has now passed; this removes protocol/negative-test preparation
from the remaining implementation work, but does not shorten the date commitment.
Newly measured dependency closure and shared-host capacity remain unresolved and can
lengthen the real-engine path. Dates stay conditional, with no model/engine PASS inferred.

| Milestone / dependency | Engineering effort estimate | Done means |
| --- | --- | --- |
| M1 qualification + revised adapter contracts (R01–R04) | 2–4 working days | Exact feasible snapshot/closure and design reviewed; blocked external items named. |
| M2 content lifecycle + existing UI + real local integration (after M1) | 4–7 working days | Engine-backed ingestion/recovery/retrieval and platform governance; no synthetic evidence. |
| M3 plugins/model readiness/S7 release + channel adapter (after owning designs) | 5–8 working days | Required implementations and contract tests, ready for admitted model/channel runs. |
| M4 three-business Gate A + full assembly/recovery/negative matrices | 3–5 working days plus external waits | Genuine end-to-end evidence, independent third input and current authority. |
| M5 Gate B/mirror/security/backup/upgrade/operator and human acceptance | 2–5 working days plus external waits | Original deployable V1 DoD met; actual PROD launch separately authorized. |

As of **2026-10-04, UTC+08**, an optimistic development-ready build is about **11–15
working days**; a reasonable planning range is **15–25 working days**. Using a Monday–
Friday planning calendar starting October 5 (not a holiday/availability commitment),
that is approximately **October 19–23 optimistic, October 23–November 6 reasonable**.
Acceptance and private-delivery readiness need roughly **another 5–10 working days**
after required external inputs are ready: a reasonable conditional window is
**October 30–November 20**. These overlapping ranges are not summed as simultaneous
guarantees; individual work below does not gain assumed parallel staffing.

Unbounded external waits are excluded: safe model/embedding credentials and spend,
real SSO/channel/target-system owner access, permitted callbacks/network/certificates,
organization mirror account, sufficient engine resources, independent third Business,
human visual and operations acceptance. Any can move the acceptance date. If one is
missing, report a development checkpoint with that gate pending, not a deliverable PASS.

## Evidence and next ready

Route inspection used `git branch --show-current`, `git rev-parse HEAD`,
`git status --short`, scoped `git diff`, official documentation reads, read-only
`docker ps`, and protected-file SHA-256 comparison. Initial sandbox startup failed
with `helper_unknown_error: apply deny-read ACLs`; the authorized escalated read worked.
This was a tool-helper failure, not an automatic approval rejection.
No background C0 implementation/test command is running. Only existing S5/S6.1
containers were listed; no new C0 resources were created. Unverified executable work
is preserved and excluded from documentation commits. Current pause supersedes the
earlier C0 IN_PROGRESS entry without erasing its approval history.

Documentation validation: `python tools/validate_baseline.py` PASS; `git diff --check`
and staged whitespace check PASS. All 41 protected paths match their original hashes;
all nine paused C0 code/migration files match their pause-time SHA-256 values. Only
this plan and the three owned S6 task/CR/plan documents enter the documentation
checkpoint. Full staged names/diff reviewed. No C0 lint/typecheck/test/browser/PG
acceptance is claimed; those checks were deliberately not run after the pause.
Outcome: **PASS_WITH_LIMITATIONS** for route review/planning only. Candidate promotion,
full-stack capacity, external model/channel authority and original V1 gates remain open.

Next ready: R01 v0.27.2 exact-snapshot/public-adapter qualification and an offline,
explicitly labeled contract boundary under the delegated technical authority; real
parsing waits for engine resources and embedding admission. Follow with the revised
content record and its implementation. Real credentials,
fees, protected overlap and safety gates remain closed until their exact conditions hold.

## 2026-10-04 continuation: processing governance and qualification prerequisites

Latest completed platform closure is `d19e0b1`: capability authority and accepted
upload/association recovery; 1429 non-model backend, 99 overlapping focused PG/HTTP,
478 frontend / 80 files and eight browser groups passed. Sources and limitations:
[S6 closure](S6-content-wiring-closure.md). Do not repeat this wiring.
Current independent implementation: [S6 processing governance](S6-processing-governance.md).
G1 closed transition/read-only observation contract -> G2 additive PG journal/CAS/
Outbox/current-authority negatives -> real configured-generation and admitted engine
integration only after the gates below. Old unconfigured generations stay blocked.

Fixed candidate source: RAGFlow 0.27.2 at
`a024bea0cd93f39e6652a42bf84dd20c55bc560b`, not dependency promotion. The
[default task handler](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/rag/svr/task_executor_refactor/task_handler.py)
binds embedding before standard parsing, calls `encode(["ok"])`, then `embed_chunks`.
The [legacy worker](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/rag/svr/task_executor.py)
also integrates embedding. No stable public zero-model PDF+DOCX parse-only route was
established. Do not call parse/retrieval/provider or split out a custom parsing pipeline.
DeepSeek generation-model selection is not Embedding admission. Embedding endpoint,
model identity, credential reference, spend and allowed outbound data remain explicit
external prerequisites, with real format/provenance/quality evidence still required.

The fixed [base Compose](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/docker/docker-compose-base.yml)
uses PGSTY Silo under minio and Valkey under redis, plus MySQL 8.0.40 and selected ES
8.11.3; Infinity v0.7.3-x64-v3 is an alternative, not a parallel default. Existing
candidate manifest/config digests remain in the qualification record, unchanged.
Valkey :8 is mutable; service names are not provenance. [Silo release](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-08-06T00-00-00Z)
and retained exact LICENSE/NOTICE evidence require AGPLv3-or-later obligations;
RAGFlow source Apache-2.0 is not a whole-stack license conclusion. Each image/source,
transitive component, OCR/Tika/browser asset and model weight needs digest/provenance,
license/NOTICE, SBOM and version-specific vulnerability closure. No pin is guessed.

Future no-model preflight design uses official
[entrypoint flags](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/docker/entrypoint.sh)
`--disable-taskexecutor --disable-datasync`, `USE_DOCLING=false`; the latter prevents
dynamic Docling installation. Do not enable admin/MCP/sandbox/TEI/Go profiles, mount
Docker sockets/business directories or use privileged mode. DB initialization still
requires dedicated owned volumes. These flags are not a verified universal Agent-off
switch: require private networking, a necessary-API allowlist and no provider settings.
`include_knowledge_compilation=false` only controls retrieval inclusion; separately
prohibit compilation templates, RAPTOR, KG and enrichment execution. Empty authorized
document IDs return locally, and current grants are checked before and after I/O.
This paragraph is a plan, not authorization to install/pull/start the candidate stack.

Read-only environment recheck now confirms Docker's VHD backing files on drive D,
about 212.04 GiB free there and 35.48 GiB on C; host free RAM 13.33 GiB / 31.79 GiB,
Docker VM total 15.51 GiB shared. These are observations, not reservations or full-stack
capacity proof against the engine's 16 GB minimum plus the platform. Two existing
recheck containers were running; the sole named volume listed is the existing
s6generation-20261004-data, with original task ownership. No resource/limit/network/
credential/security change was made. Prior C-drive-location observations are historical.
Machine-specific backing paths remain only in ignored local evidence.

Remaining critical path, without invented percentages or refreshed date promises:
1. Finish independent platform attempt governance and exact version/permission gates.
2. Close candidate image/license/security and safe full-stack capacity qualification;
   settle Embedding admission separately from generation-model readiness.
3. Run real upload -> parse -> index -> retrieve -> cite, then publication/exact binding,
   contextual Attachment and required source formats with failure/recovery evidence.
4. Complete required plugin/model/channel/release implementation and real integrations.
5. Complete three-Business Gate A (third input independently supplied after Core freeze),
   then Gate B unified images/readiness/persistence/mirror/operator/human acceptance.
The earlier dated windows were low-confidence historical assumptions, not current
commitments; no measured integrated throughput supports a new date. Re-estimate after
steps 2-3 demonstrate an admitted, reproducible real chain. Continue independent work
while external gates remain explicit rather than relabeling a preview as delivery.


## Configured-generation continuation after G1/G2

G1/G2 checkpoint `487259e` passed 1458 applicable non-model backend cases, including
29 new cases; 128 focused cases overlap that total. Next independent package is
[S6 configured generation](S6-configured-generation.md): exact local references, new
immutable blocked capture/receipt via additive 0054 and actual server factory composition.
It neither promotes old unconfigured captures nor admits an engine. No protected file
change, new public route/permission, provider or worker activation is required. The
configured source identity must later be joined to existing processing governance only
after the real admission/persistence contract is settled; metadata is not that bridge.
The external critical path and Gate A NOT_PASSED / Gate B NOT_STARTED remain unchanged.


## Reference resolution and processing bridge continuation

`7b9363c` completed local configuration capture/server composition with 1489 applicable
non-model backend tests. [S6 admission/processing](S6-admission-processing.md) is the next
bounded package: actual current Model Registry/egress reads, exact descriptor/evidence
correlation and additive 0055 joining configured targets to the existing processing journal.
No old migration-file or protected work change, real issuer, worker or external call.
This is the last planned independent admission/bridge layer before real qualification
inputs; do not label its explicit synthetic positive seam as engine readiness.


## 2026-10-05 bounded engine admission preparation

`990bb40` completed exact reference resolution and the configured processing bridge;
1526 applicable non-model backend tests passed. Do not add another empty admission layer.
[S6 engine admission preflight](S6-engine-admission-preflight.md) now records a read-only
five-image linux/amd64 acquisition proposal, embedded-asset/provenance/license/CVE gaps,
installed Scout reuse, measured resource shortfall and a grouped model-page/Embedding
input packet. No candidate is promoted, image pulled, engine started or provider called.
The current action is coordinator/user review of that concrete packet. C6 safe configuration
and C4 contextual Attachment are independently useful next implementation candidates;
this planning package does not start them. GATE-DEP-01 remains BLOCKED, Gate A NOT_PASSED,
Gate B NOT_STARTED. Model tests retain the safe-page -> secure configuration/explicit
provider-budget-data approval -> limited actual call sequence.

## 2026-10-05 C6 safe configuration and bounded acquisition

[C6 configuration closure](S6-model-configuration-closure.md) implements useful existing
M01/M03/A02 forms: reviewed credential-reference replacement, optional declared Embedding
dimensions/local consistency checks, and exact monetary budget validation with honest
saved-revision projection feedback. It reuses metadata revisions/current grants and
requires no new migration, permission, dependency or provider implementation. Real
credential provisioning, verified dimensions and runtime spending enforcement remain open.
The task record owns commands/results and limitations; metadata completion is not C6
real-integration acceptance or Gate A/B acceptance.
Validation: 1536 applicable backend tests, 487 frontend tests and ten explicit
transport-double browser groups passed; see the task record for exclusions and commands.

The user separately approved five exact image downloads on 2026-10-05 at 00:42:58 UTC.
Four completed with matching digests/platform; RAGFlow hit the host-memory bound twice
and remains incomplete. Existing containers/volumes and partial layers were preserved.
Scout would transmit public-image package URLs/layer digests and remains unapproved.
Its automatic Docker Desktop background-analysis settings were not verified: automatic
approval review rejected the settings-file read as potentially sensitive. No engine
startup, resource/security change, scan invocation, secret or model call followed.
Independent C4 contextual Attachment remains next ready after this bounded checkpoint;
engine/model/resource approvals remain separate. Do not add another admission-only layer.


## 2026-10-05 C4A Conversation attachment continuation

Explicit coordinator continuation implements the private Conversation subset in
[S6-contextual-attachments.md](S6-contextual-attachments.md): current owner/entry/File
intersection, immutable File/context references, additive isolated 0056, Web/H5 upload,
explicit association/download/removal and scoped unknown-receipt recovery. It reuses
existing storage, security transactions and UI; it does not ingest Knowledge or send to
models. The task record owns commands, evidence and bounded acceptance.

The remaining Instance subset needs explicit `business_attachment/read,attach,detach`
authority and current instance data-scope intersection; its complete minimal packet is
in that record and has been reported to the coordinator. No catalog/grant/Instance schema
was installed. Four images remain acquired; RAGFlow resource margin and scan-metadata
permission remain unresolved. No more automatic pull, settings read, scan or startup.
Gate A remains NOT_PASSED and Gate B NOT_STARTED; stop at the authorized C4A checkpoint.


## 2026-10-05 C4B Instance attachment approval and implementation

User 02:08:18 UTC approved independent `business_attachment/read,attach,detach` with
stored Instance/TEST/exact-version and File intersection, creator-only detach and terminal
read-only. `S6-instance-attachments.md` owns its implementation and evidence; this supersedes
the pending Instance decision above without widening grants or introducing new roles.
The separate public-image Scout metadata approval produced the bounded offline report
`S6-public-image-scout-triage.md`; candidate promotion remains blocked. User 02:30:08 UTC
approved temporary WSL memory=8 GiB for one locked RAGFlow acquisition, swap unchanged,
after completed tests and verified owned-PG backup/recovery; restore original configuration
and task services afterward. No engine startup or model/provider authority is implied.


## 2026-10-05 C5 existing-page configuration/dependency evidence

`S6-plugin-page-evidence.md` completes the authorized B18/B12 minimal page package using
existing typed Business snapshots and read APIs: full operating-configuration differences,
exact dependency references, truthful source/conflict evidence and stale/identity/navigation
isolation. It adds no global registry/executor, permission, public contract, dependency or
migration. Validation: 512 frontend tests, 68 applicable real-PG/ASGI backend checks, nine
transport-double browser groups and 29 anti-drift checks plus negative self-test. This is
metadata/evidence display, not C5 runtime acceptance. The concrete remaining public-contract
gap is per-reference identity when readiness facts share a path; a minimal CR is proposed in
the task record but not implemented. Resource operations/model calls remain deferred.
