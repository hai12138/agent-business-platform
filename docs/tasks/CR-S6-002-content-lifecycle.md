# CR-S6-002 — S6 content foundation with complete-delivery gates

**Current execution override, 2026-10-04:** following the user's 07:42–07:45 UTC
reuse-first directions, the local parser/chunk/index/retrieval implementation is
paused and retained unverified. Do not continue its engine-first sequence. Qualify
the mature RAGFlow adapter and record the revised content design under the delegated
ordinary technical authority in [the full V1 execution plan](V1-reuse-first-execution-plan.md).
That plan covers all remaining delivery stages and supersedes renewed per-technical-CR
approval requests. No dependency gate, protected path, paid-call or safety gate is waived.
The approval and proposal below are retained as decision history, not current permission
to expand the local engine. No paused SQL migration has been applied.

Status: **APPROVED A1+A2+A3 / C0**, 2026-10-04 07:27:23 UTC. The user replied
“批准” to the explicit revised implementation proposal (06:33:45 UTC), relayed by
the coordinating thread. Actual implementation/validation is recorded separately in
`S6-S7-implementation.md`. C1–C4 and other future frozen changes are not approved.

Revision 2, 2026-10-04: supersedes the incomplete approval summary in `b71aeb4`.
This document and [the complete S6 delivery plan](S6-complete-delivery-plan.md)
form one decision packet. The implementation authorization requested below is only
checkpoint C0; the complete product scope remains C1–C6 with explicit exit criteria.
Revision 2 is the approved decision packet; historical proposal wording below records
its scope, not a renewed approval gate for C0.

## Decision requested

Approve **A1+A2+A3** together for foundation checkpoint **C0**, and retain the
linked full-delivery plan as the required continuation, not an acceptance reduction:

- **A1:** platform-owned PostgreSQL File content and explicit Knowledge source
  ingestion, with immutable bytes, current access and durable processing jobs.
- **A2:** deterministic local UTF-8 text parsing/segmentation and literal-text
  retrieval with exact citations, draft validation evidence and existing Knowledge
  pages. No model, vector index or external fetch is needed or implied.
- **A3:** the exact administration permissions, additive schema, public HTTP,
  temporary test-capacity envelope, conditional draft UI, isolation, backup/restore,
  compatibility and validation boundaries below.

Recommendation: A1+A2+A3 together. This makes the existing upload/process/retrieve
flow real while provider/RAG gates remain closed. It does **not** complete S6 or
authorize Knowledge publication, Business requirement satisfaction, runtime retrieval,
Attachment use in Conversation/Instance, or Generic Plugin execution. Those have
different contextual permission/contract gates and must not be hidden in this CR.
They are required follow-on delivery rows with evidence, not optional future ideas.
Approval does not authorize choosing a dependency without its exact promotion packet,
or implementing the future public contracts that have not yet been specified.
Prepare one consolidated C1–C4 content completion/promotion packet while C0 proceeds;
do not request approval separately for each route, format or table. C5–C6 keep their
separate plugin/model boundaries. Existing execution permission does not override the
user's current design-only instruction; implementation starts only after approval.

Alternative B: postpone content implementation until RAGFlow dependency promotion
and admitted model testing. This avoids an intermediate text implementation but
requires a separate verified dependency/protocol/credential proposal first; this CR
does not invent a RAGFlow version or grant network/model access.

## Exact current sources and reason

P0 Product/Domain/Architecture baselines distinguish File, contextual Attachment and
Knowledge Asset. Ingestion needs parsing, segmentation/indexing, human retrieval
verification and publication evidence; retrieval hits do not satisfy requirements.
Tech Stack and Dependency baselines keep RAGFlow non-consumable until GATE-DEP-01.
EXECUTION_PROTOCOL requires approval before new public contracts, permissions and
schemas, even though S6/S7 phase work is authorized.

P1 mappings: K01/K04/K06/K07/K08/K09/K10/K11/K14/K15/K16, existing routes
`/resources/knowledge`, `/resources/knowledge/:id`, `/resources/retrieval`.
`KnowledgeWorkspace.tsx`, `KnowledgeSources.tsx`, `resources.ts` and
`knowledge-sources.ts` currently use preview records/synthetic processing.
`PostgresModelingResourceCatalog` resolves roles/services only. `RegistryResource`
contains published/coverage/validity/access evidence, and readiness requires those;
returning an indexed resource as usable would incorrectly bypass this gap.

Existing `ResourceBinding` carries exact reference and human confirmation but no
Knowledge evidence receipt. This CR deliberately does not reinterpret that contract
or set its readiness flags from local retrieval. Blueprint v1–v4, Agent versions,
existing instance facts and frozen dependency hashes remain unchanged.

### Formal entry verification — direct Figma reads on 2026-10-04

Read high-fidelity context plus screenshots from the existing formal file; no
Figma edit. Raw text contexts: `.local/s6-content-plan-20261004/figma-read.json`;
returned screenshots were inspected in this session, not human-approved.

| Exact source | Observed design fact / resulting boundary |
| --- | --- |
| [H05, 192:11](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=192-11), text 194:10 | Explicitly says “知识库是共享资源，可以独立创建。知识需求来自业务分析或业务变更，不提供手工新增需求入口。” Also separates index, publication, exact binding and current retrieval access. |
| [K01, 9:5](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-5) | Existing header “新建知识库” opens K06; separate “上传文档” opens K04. No new entry is needed. |
| [K06, 109:436](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=109-436) | Creates enterprise shared Knowledge resource Draft, explicitly not a Knowledge Requirement; new resource satisfies no Business requirement. Vector model/access fields belong to full Knowledge configuration. |
| [K02, 9:14](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-14) | Generated requirement retains source Business/node; existing contextual actions upload, create library, bind existing Knowledge. No create-requirement action. |
| [K04, 52:249](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=52-249) and [K07, 110:477](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=110-477) | PDF upload example is 2.4 MB; document list includes PDF and DOCX plus FAQ. Therefore 2 MiB UTF-8 support cannot stand for full designed Knowledge delivery. Example sizes are not a global product limit. |
| [K15, 146:882](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=146-882) | Web/FAQ sources enter Draft and validation; external content gets no execution authority; web scope is bounded, not an unrestricted crawler. |
| [K16, 147:1024](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=147-1024) and [K03, 36:183](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=36-183) | Publish only the tested exact version; existing Agent bindings stay unchanged; later explicit binding checks coverage, validity and access. |

P0 `FROZEN_UI_RULES.md` / Formal action discipline explicitly preserves library,
document, FAQ and web-source creation where designed; its generated-only prohibition
applies to Knowledge Requirement. P0 and P1 agree: separately authorized Human asset
creation through existing K01/K06 is allowed. It is not arbitrary generic CRUD or an
AI global-resource creation power. Do not add a new route, sidebar or requirement CTA.
Contextual K02/K04 entry retains Business/requirement context for return/navigation;
it never manufactures a requirement or implies binding after upload.

No genuine entry-source conflict remains. The earlier read-only summary's uncertainty
about independent library creation is resolved by H05 and P0. Requiring every asset
to have a Business requirement would be a new product change, not this CR's default.
If explicitly requested later, present keep-existing vs restrict-to-context options
with UI/contract impact; do not silently remove K01 or invent a required business_id.

## A1: objects, ownership and content storage

Use the existing approved PostgreSQL/psycopg stack behind a platform File repository.
New `platform_content` schema owns File bytes and metadata; no arbitrary filesystem
path, shared host directory, object-store dependency, public URL or remote fetch.

File: UUID, immutable owner Human ID/environment, original display name, media type,
byte length, SHA-256 digest computed by server, immutable bytes, created time/trace;
current disabled flag is separate from content. Names never become storage paths.
No global deduplication API or cross-owner existence oracle. No physical delete/GC
endpoint in this batch; disable retains referenced content/history for later retention
policy. This storage choice is bounded engineering scope, not a production capacity,
backup or regulatory-retention acceptance claim.

**C0 test-envelope defaults, not permanent product limits:** one File at most
**2 MiB decoded**, a request at most
**3 MiB**, file name 1–160 characters without path/control characters, strict UTF-8
`text/plain` or `text/markdown` only. Reject unsupported types/invalid encoding and
NUL/control payloads (except tab, LF and CR) before accepting source processing.
There is no PDF/Office/HTML,
archive, OCR, script rendering, URL ingestion or external content conversion.
Enforce request streaming byte bounds before authentication middleware materializes
the body, not only after Base64 decoding. Return generic validation errors without
echoing content. Download uses attachment disposition and nosniff; never execute or
render uploaded Markdown/HTML. Small textual FAQ can be prepared as explicit text;
the existing specialized FAQ/URL import actions remain unavailable in this batch.

Rationale: C0 needs bounded request/decode/DB/worker fault tests before a promoted
document parser or production capacity profile exists. A 2 MiB decoded File becomes
about 2.67 MiB after Base64 encoding, leaving bounded JSON overhead inside 3 MiB; this is an engineering
test envelope, not a measured customer requirement. UTF-8 allows real deterministic
processing without adding unapproved parsers. H05 delegates supported type/size to
upload-service capability; it does not justify reducing the full PDF/DOCX scope.

Expose server deployment settings `CONTENT_FILE_MAX_BYTES` and
`CONTENT_REQUEST_MAX_BYTES` with the above defaults; C0 supports lowering them and
rejects values above this tested envelope at startup. Do not hard-code a permanent
2 MiB rule in domain schemas or UI. UI obtains/display current capabilities through
the read-only capability endpoint below, so later promoted profiles can increase
limits without changing File identity or copying a constant into each client.
Capability settings are deployment-owned, never caller-supplied permission to bypass
limits. C1 must select a larger measured format-specific profile, including the
formal 2.4 MB PDF example, before PDF/DOCX UI acceptance. No guessed final maximum.

### C0 capacity, retention and backup support

- Only fictitious TEST content is validated; no customer/PROD storage acceptance.
  Add `CONTENT_STORED_BYTES_LIMIT`, default 64 MiB for immutable original File bytes
  in the isolated installation, lowerable only inside C0. This is another provisional
  test envelope. Atomic aggregate byte accounting rejects concurrent over-quota
  uploads; lowering below retained usage blocks new writes, never deletes content.
  Disabled Files still count. Derived chunks, receipts, WAL and backups need additional
  disk capacity; do not claim this quota bounds total PG disk use.
- At most 20 source Files and 2000 chunks per captured index; worker has bounded
  lease/attempt/input/output and one processing job at a time in the C0 test profile.
  Measure peak memory, database growth and recovery time, and test capacity/full-disk
  failure without partial accepted writes. C1 sizes concurrency and indexes from
  measured PDF/DOCX workloads; raising limits is a reviewed capacity-profile promotion.
- Retain all accepted original bytes, revisions, indexes and audit/receipt history;
  no physical delete, auto-expiry, purge or GC. Disabling blocks new use without
  reclaiming quota. This deliberately limited retention is suitable for the finite
  test dataset only. Production retention/deletion, access to backups, encryption,
  capacity alarms and RPO/RTO require the consolidated completion/operations packet.
- Use existing pinned PG backup tools for an isolated whole-platform-test-DB logical
  export and restore into another newly owned test DB. Restore File IDs/digests,
  source/index references, receipt history and access facts together; verify denied
  reads remain denied. Never restore over the source/shared DB. Backup files and
  generated evidence stay ignored/local; no host paths or contents in commits.
- Test both API/worker restart and dedicated persistent-test-PG restart/restore.
  Existing tmpfs-only evidence does not meet this C0 criterion. Use newly owned isolated
  resources under the approved test boundary after implementation approval; no older
  container/volume reset. This scoped storage test is not unified-image Gate B.

Knowledge asset: stable UUID/name/description/environment and positive draft revision.
A revision owns ordered exact File IDs/digests and source labels; no implicit File-to-
Knowledge conversion. Adding a source requires independently authorized explicit
Knowledge update and current File read. Sources are immutable for a captured job;
new upload/source selection makes a new draft revision. File disable prevents new
processing/retrieval and invalidates current availability without altering history.

No context-bound Attachment table or endpoint is introduced here. Existing
Conversation/Instance attachment UI must continue to report unavailable real upload,
not route directly to a global File or silently ingest a Knowledge Asset.

## A2: processing, retrieval, verification and UI

Each ingestion job pins `(asset_id, draft_revision, ordered source digests,
parser_version, index_revision)` and has queued/running/succeeded/failed states,
bounded attempts, lease expiry, last safe error code and immutable attempt records.
Parsing and segmentation are real deterministic local operations; no random chunks,
synthetic success or model-generated content. Fixed implementation version identifies
UTF-8 NFC/newline normalization and stable character-offset chunks (max 2000 Unicode
characters, 200-character overlap, max 2000 chunks across at most 20 source Files).
Offsets/citation text refer to normalized text and retain original byte digest.
Exceeding the chunk/source limit fails explicitly; content is never silently truncated.

Worker claims a bounded lease in PG, performs local transformation outside its claim
transaction, then atomically commits immutable normalized sources/chunks/index digest,
terminal receipt and Outbox event only if the lease is current and its captured
source revision/digests still match the immutable input.
Crash/expired lease can retry under a new attempt; old completion cannot overwrite a
new attempt. Duplicate job request with same idempotency key returns the same job;
different captured inputs with that key conflicts. Draft edits while a job runs
retain its historical result but never promote it to current index evidence.

Retrieval is explicitly **literal text**, not embedding/vector/semantic/RAG quality.
Query 1–500 characters; NFC-normalized case-insensitive substring matching against
authorized chunks only, ordered deterministically by source order and chunk offset;
top_k 1–20. Response declares method `literal_text.v1`, no fabricated confidence
score or generated answer. Each hit includes asset/revision/index/source/File digest,
chunk ID, start/end offsets and exact quoted text (maximum 2000 characters per hit).
Authorization and current source availability precede matching and citation reads;
pagination/counts must not expose inaccessible source existence. No prompt or content
is sent to model/provider. Redact raw query/content from routine technical logs.

A retrieval receipt records actor/time, exact captured revision/index/query digest
and returned chunk IDs; raw queries are not retained. Authorized human verification
references that receipt and explicitly records coverage/validity/access acknowledgments
and a reason. This is a **draft test observation**, not publication, an access grant,
Business binding confirmation or requirement satisfaction. Changed draft/index or
current revoked access makes the old receipt ineligible for new verification.

Reuse existing Knowledge layouts, upload/failure/retry/retrieval forms and routes.
API mode displays `本地文本检索 · 草稿验证` and disables vector-model/reranker selectors,
answer generation, unsupported source types and publication with explicit unavailable
reasons. This conditional field availability is the proposed bounded UI exception:
the formal preview's required embedding selection applies to its vector-index mode,
not a claim that this local index uses an embedding model. No Figma-file edit,
new navigation or manual Knowledge Requirement creation. Preview remains separate.
Do not hide the designed vector/access fields permanently: C0 visibly marks the
unavailable runtime configuration as pending, and C2/C3 restore the full formally
designed behavior with authoritative contracts. C0's Platform management scope must
not be displayed as configured Business retrieval access. This conditional C0 UI
exception is included in the approval request; no present baseline/Figma edit occurs.

## A3: exact public contract and independent authority

Create `contracts/content-lifecycle.v1.md` only after approval. Closed DTOs reject
unknown fields/caller actor, digest, state, evidence or permission claims. Existing
verified Human session, current platform principal and security latch apply. Add only
these independently granted Platform actions, never ADMIN_ACTIONS/bootstrap grants:

| Resource | Actions | Target |
| --- | --- | --- |
| file | create, read, disable | Stored File ID/environment; create installation-wide matching environment |
| knowledge_asset | create, read, update, ingest, retrieve, verify, disable | Stored asset ID/environment; create installation-wide matching environment |

Use existing `all`/`explicit` scopes; no inferred organizational scope. Knowledge
administration is distinct from Business runtime access. Service/AI principals cannot
create global content or administer assets. Every source/citation read requires both
asset read/retrieve and independent File read; a parent grant does not grant child
content. Worker operates only an authorized captured job and rechecks initiator's
current ingest/File-read grants before commit; revocation yields a retained denied
attempt. Management writes do not create role assignments or new global roles.

| Method/path | Closed input / result |
| --- | --- |
| GET `/v1/content-capabilities` | Current allowed types and configured request/file/quota/chunk limits plus `literal_text.v1` and unavailable operations; current Human with file/create or knowledge_asset/create authority; no usage counts or new permission |
| POST `/v1/files` | name, media_type, environment, content_base64, idempotency_key; immutable metadata, 201 |
| GET `/v1/files/{id}` | Metadata only, current read |
| GET `/v1/files/{id}/content` | Authorized raw attachment bytes; current disable blocks |
| POST `/v1/files/{id}/disable` | reason, idempotency_key; retained current disabled receipt |
| GET/POST `/v1/knowledge-assets` | GET limit/offset/environment; POST name, description, environment, reason, idempotency_key |
| GET `/v1/knowledge-assets/{id}` | Current draft, source metadata, current processing summary; no source text |
| PUT `/v1/knowledge-assets/{id}` | expected_revision, name, description, ordered sources `{file_id,label}`, reason |
| GET `/v1/knowledge-assets/{id}/revisions` | limit/offset, immutable draft revisions |
| GET `/v1/knowledge-assets/{id}/revisions/{revision}` | Exact historical draft, current availability distinct |
| POST `/v1/knowledge-assets/{id}/ingestions` | expected_revision, idempotency_key; 202 durable exact job |
| GET `/v1/knowledge-assets/{id}/ingestions/{job_id}` | Job/attempt status, no secret/content logs |
| POST `/v1/knowledge-assets/{id}/ingestions/{job_id}/retry` | expected_attempt, idempotency_key, reason; failed/expired job only |
| POST `/v1/knowledge-assets/{id}/retrievals` | exact revision/index_revision, query, top_k; receipt and exact authorized hits |
| GET `/v1/knowledge-assets/{id}/citations/{chunk_id}` | Exact citation after current access/source checks |
| POST `/v1/knowledge-assets/{id}/verifications` | exact revision/index_revision/retrieval_id, three true acknowledgments, reason, idempotency_key |
| POST `/v1/knowledge-assets/{id}/disable` | expected_revision, reason, idempotency_key; retain all history |
| GET `/v1/content-command-receipts/{idempotency_key}` | Closed operation name and optional owning resource_id query; only the same actor with current operation authority can read accepted target/receipt identity |

List/history pages use limit 1–100, stable ID/revision order and sparse continuation;
no unauthorized global total. 401/403/404/409/413/415/422/503 keep their ordinary
meaning. Uncertain writes use receipt lookup/current reads, never blind replay.
Idempotency is scoped to authenticated actor + operation + owning resource; digest
mismatch conflicts. No activate/publish/delete/role-grant endpoint.

Proposed additive migrations after rechecking current numbering:

- `0050_content_files`: new schema, immutable File content/metadata, disable state,
  atomic original-byte quota accounting, command receipts and shared append-only
  content Outbox. Deployment limits themselves remain operator settings, not grants.
- `0051_knowledge_drafts`: asset/revision/exact source edges with RESTRICT File FKs;
  ownership/environment/revision guards, no published/active pointer.
- `0052_knowledge_processing`: ingestion job/lease/attempt, normalized source/chunk,
  immutable index, retrieval/verification receipts; exact composite FKs and bounded
  structural checks. Chunks/indexes only commit with their job terminal receipt.

Each accepted write commits state, immutable event and receipt in one transaction.
Outbox payloads contain IDs/revisions/digests/status/actor/trace, never bytes/query/
citation content. Reuse delivery/inbox/attempt infrastructure with explicit internal
consumer registration and future-only default; no automatic historical replay.
No boot-time migration/grant, dependency promotion or shared-resource reset.

## Compatibility, rollout, rollback and acceptance

Use the dedicated S6 isolated PG/runner pattern with verified cached artifact IDs,
task labels, private DB/network and separate browser port. No provider calls, host
security changes, old volume cleanup, Vite interruption or protected-path overlap.
The earlier four paused provider drafts remain protected. Mock content is never
imported into real PG. TEST/PROD metadata scope does not grant PROD execution;
validation uses fictitious TEST content only.

Apply 0050 → 0051 → 0052 explicitly; down reverse order in newly owned disposable
fixtures only, RESTRICT on unknown dependents. Operational rollback disables new
entry/worker consumption and retains bytes/history/receipts. Future storage migration
must retain File IDs/digests and exact source references; backup/capacity/retention
production policy remains separately gated.

Required validation: real upload/download byte and digest equality; size/type/control
rejections; independently denied source/citation access; create-vs-admin separation;
duplicate/uncertain/conflicting writes; immutable source/revision retention; crash
between lease and commit plus stale completion/retry/dedup; current revoke/disable
during ingestion and retrieval; exact citation offsets/text; changed index invalidates
verification; API/worker restart with PG retention; real isolated migration up/down
and atomic rollback; original-byte quota races, capability/config consistency,
dedicated persistent PG restart and export/restore byte/reference/access equality;
API-only browser upload/process/failure/retry/retrieval without
Mock fallback; existing frontend/backend regressions and bounded performance case.
Browser transport doubles, actual browser-to-API, SSO and human visual checks must
be reported separately. No local-test report claims Gate A/B or full S6 completion.

After approval update Product/Architecture/Access/UI boundary notes, this contract,
frontend mapping/gaps and the S6 task record, with actual evidence and checkpoint.
No ADR is silently superseded. Required follow-up CRs remain: governed publication
and contextual Business/Agent binding/runtime knowledge access; Attachment lifecycle;
Generic Plugin manifest/configuration and execution semantics; admitted model/RAG
integration; S7 release/channels. This request authorizes only the concrete draft
content lifecycle described above.

## Concentrated decision and non-waiver

Only one user decision is required now: **approve revised A1+A2+A3 for C0 with the
linked complete-delivery plan, or defer C0 until the consolidated completion packet**.
Independent asset creation is already designed; do not ask to approve a new entry.
The 2 MiB/64 MiB values are explicit test-profile protections, not permanent product
scope. No approval request here covers secrets, model budget, real embedding calls,
new parser/RAG consumption or future unspecified permission/contract changes.

The following completion packet groups C1–C4 contracts, format/size profiles,
dependency choice/pins and publication/binding/Attachment/retention changes for one
review. It must show exact changes before implementation, not use agreement with a
roadmap as blanket authority. Full S6 cannot pass while any required C1–C6 row or
model/RAG gate remains missing. See `S6-complete-delivery-plan.md` for the exit matrix,
dependency alternatives and the sequencing issue around paused real models.
