# Content lifecycle v1 — platform content boundary

Status: **bounded HTTP/page composition implemented; engine processing blocked**.
Owner: [S6 IndexGeneration task](../docs/tasks/S6-index-generation-persistence.md).
The nine original C0 drafts were explicitly released for reviewed in-place reuse with
recoverable originals. The separate 41 protected paths remain untouched. This contract
does not admit an engine, processing configuration, model or published version.
The user directly authorized the seven composition files and existing-page wiring on
2026-10-04 after the historical approval-review blocker; that history is retained.

## Implemented ownership

`platform_content` belongs to the platform PostgreSQL database. File owns immutable
original bytes, server SHA-256, byte length, display name, owner/environment and creation
trace. Disable retains bytes and references. File names never become filesystem paths.
No external storage, parser, chunk store, search index, engine SDK or model is consumed.

The finite test profile accepts strict UTF-8 `text/plain` and `text/markdown`, preserves
their exact original bytes and limits one File to 2 MiB. Aggregate original-byte storage
is bounded at 64 MiB, including disabled Files. Service settings may lower tested limits;
they cannot raise them. Concurrent quota reservations serialize and roll back with the
write. This does not bound WAL/backup/derived storage or satisfy full PDF/DOCX scope.
The upload HTTP envelope is at most 3 MiB, configurable downward within ContentSettings.
Actual received bytes are counted before appending each chunk; Content-Length cannot
bypass it. Only POST /v1/files uses this envelope; all other protected requests retain
their existing 1 MiB bound. Settings cannot exceed the finite tested profile.

Knowledge Asset owns stable identity, environment/owner, current draft revision and a
separate disabled flag. Each revision contains name/description/reason/actor/trace and
an ordered, explicitly selected set of at most 20 File references with exact digests.
Each source has a platform UUID. Revision content and source rows are immutable.
The revision's immutable expected source count and deferred constraints prevent partial
source sets and later appends, including after cross-database restore; no transaction-ID
assumption is used. Disabling a File never changes historical source digests.

`IndexGeneration` in this checkpoint is an immutable **planned source capture**, not an
existing engine index. It contains UUID, asset/draft revision, exact ordered sources,
SHA-256 of their canonical JSON, candidate engine source/image identity and the adapter
profile `ragflow0272.pending_admission.v1`. Processing/model configuration is explicitly
`unconfigured`. The input digest covers source facts; the separately stored immutable
profile/artifact fields complete the capture. It is not a published Knowledge Version.

`ProcessingIntent` references exactly one generation, the Human actor and trace. Its
only currently persisted state is `blocked`, state revision 1, attempt 0, with explicit
engine/model/processing-configuration blockers. SQL rejects attempts to claim queued,
dispatching or completed state. There is no worker, lease, engine mapping or dispatch
activation in this slice. A later admitted generation must pin real configuration and
evidence; an old unconfigured capture is never silently rewritten or promoted.

Editing an asset creates a new immutable revision. Older captures remain readable under
current authority and report `current=false` when their draft revision no longer matches
or the asset is disabled. The `current` field describes draft identity only, not access,
index readiness, publication or runtime availability. The service checks File disable
and current source read authority independently before returning an asset or capture.

## Transactions and interfaces

`PostgresContentRepository` uses the existing platform_connection transaction/security
latch. Trusted callers wrap mutations, events and command receipts in one transaction.
Its low-level methods are persistence operations, not public authorization entry points.
The `ContentService` wraps them and requires current Human, environment and
independent File/asset authority; no owner/admin/AI default grants exist. Disabled-file
source checks remain strict. Catalog membership grants nothing; all content commands
deny without explicit independent grants, including the bootstrap administrator.

Closed input DTOs: Upload, CreateAsset, UpdateAsset, StartIngestion, DisableFile and
DisableAsset. Callers cannot supply accepted IDs/digests/state/actors/grants. Updates bind
expected revision and an idempotency UUID. Capturing a processing request requires sources
and independent asset ingest plus File read. Upload does not imply source selection.

Receipts are scoped by actor + finite operation + owning resource + idempotency UUID;
create uses the installation scope. A different request digest conflicts. Receipts retain
accepted resource/target/revision/event/time. Receipt lookup remains actor-specific and
rechecks the current operation authority. Events contain identities and operation/trace,
not original bytes, queries, provider errors or credentials. Outbox is append-only;
the content stream uses a fixed platform-owned query. ContentConsumer is an explicitly
installed local journal only, never an engine/network dispatch. Subscription registration
defaults to future_only and does not automatically replay historical events. Existing
delivery receipts, deduplication and retry semantics are reused unchanged.

Future external processing must persist dispatch before I/O, fence stale completions,
and reconcile uncertain results before retrying writes. Lease expiry cannot establish
that an engine write did not occur. This is a future contract requirement, not a claimed
implemented or tested worker lifecycle in this checkpoint.

## Activation, evidence and rollback

0050 owns Files/quota/receipts/Outbox; 0051 owns asset revisions/sealed sources;
0052 owns generation and blocked intent. The explicit runner applies them only to a
selected owned test database. No startup migration, automatic grant or production operation
is introduced. Main composes the service only with configured platform PostgreSQL and
authenticated AccessApplication; unconfigured production access remains fail closed.

Real isolated PG tests cover byte/hash equality, sealed/immutable facts, foreign actor
receipt isolation, quota race, atomic rollback, original-byte retention, exact historical
capture and down rejection on unknown dependents. Offline tests cover input safety and
preservation. Persistent restart and restore evidence is retained in the owning task.
Current HTTP/browser evidence is recorded in the owning task. Synthetic external IdP
evidence is not real SSO or engine acceptance.

Operational rollback disables new composition/consumers and retains evidence. Schema down is tested
only on newly owned disposable fixtures; it fails on unknown dependents. No operational
down, original snapshot deletion, old container/volume reset or protected-path edit.

## Installed closed HTTP surfaces

Verified current platform identity and Human-only service checks apply to every content
route. Independent file read/create/disable and knowledge_asset read/create/update/ingest/
disable actions are catalogued, never added to ADMIN_ACTIONS or automatically granted.
Create checks installation-wide authority for the chosen environment. Resource operations
check exact resource/environment and selected File authority inside the security latch.
Capabilities expose only the finite profile to an enabled Human with current installation-wide
file/create OR knowledge_asset/create authority in TEST or PROD (CR-S6-002 A3). No later
approval relaxed this gate; f31dc5f's Human-only statement was a deviation corrected by the
content-wiring closure. Read-only/explicit-resource/disabled/denied create grants do not
qualify. One permitted independent create alternative suffices; the profile grants nothing.
Lists omit inaccessible records/counts and may return sparse cursors. Download rejects
disabled Files and serves exact bytes as attachment/octet-stream, nosniff and no-store.

| Method | Route | Boundary |
| --- | --- | --- |
| GET | /v1/content-capabilities | Current Human plus independent installation create authority above; finite limits and blocked operations, no usage counts. |
| POST | /v1/files | Closed Upload, independent file/create; atomic original bytes/event/receipt, 201. |
| GET | /v1/files/{id} | Current file/read; metadata only. |
| GET | /v1/files/{id}/content | Same read plus enabled File; exact original bytes. |
| POST | /v1/files/{id}/disable | Closed DisableFile; independent disable; history/bytes retained. |
| GET / POST | /v1/knowledge-assets | Authorized paged drafts / closed CreateAsset with independent create, 201. |
| GET / PUT | /v1/knowledge-assets/{id} | Current asset/source reads / closed expected-revision UpdateAsset; immutable new revision. |
| GET | /v1/knowledge-assets/{id}/revisions/{revision} | Exact historical sources under current asset/File grants; no disabled-source exception. |
| GET / POST | /v1/knowledge-assets/{id}/ingestions | At most 100 newest authorized intents / closed expected-revision StartIngestion; blocked capture only. |
| GET | /v1/knowledge-assets/{id}/ingestions/{intent_id} | Exact intent/captured revision under current authority. |
| POST | /v1/knowledge-assets/{id}/disable | Closed DisableAsset; independent disable, expected revision. |
| GET | /v1/content-command-receipts/{key}?operation=...&scope_id=... | Original actor plus current operation grant; create scope=UUID zero, others exact resource. |

Commands return CommandReceipt, never speculative completion. Missing receipt is 404;
digest/revision/disabled-source conflict is 409; redacted invalid input is 422; capacity/
body bound is 413; unknown infrastructure failure is 503. Queries and duplicates are
closed. Existing secured OpenAPI includes PlatformBearer on these routes. No engine
retry/reconcile, retrieval, verification or publication route is installed.

API knowledge pages use a typed ContentClient, never Mock fallback. K01/K04/K06/K07
retain shared components and two-column/dialog compositions. Missing model/access
configuration is read-only, never a grant. 409 preserves input; 401/403 clears protected
editor/read state. Route and token generations reject stale responses. Blocked processing
displays exact source captures, not progress percentages or synthetic success. Full PDF/
DOCX/Web/FAQ processing, retrieval/verification/publication remain visibly unavailable.
Pending write recovery stores only actor/key/operation/scope in per-tab sessionStorage,
not bytes, input text or bearers. Upload-to-source recovery additionally retains actor,
exact target asset, captured draft revision, accepted File ID when known and association
command key when sent. These are correlation metadata, never grants or content. Reload
requires explicit actor-bound receipt lookup; no automatic resend. A recovered upload
retains the same File and requires an explicit continuation to associate with its original
target/revision, not a second upload. A recovered accepted association clears its pending
state without repeating the update. Unknown/503/denied receipt lookup retains the pending
identities; proven 404 clears that command (and preserves an already accepted File for
explicit association). Current actor/permissions/source disable and revision are checked
again; drift rejects instead of silently rebasing. Late replies cannot erase a newer
session's pending state. Losing/corrupting per-tab local metadata is not a server-side
cross-device upload recovery guarantee. No file deletion or automatic compensation.
Read-only users may still see independently authorized drafts even when the capabilities
query returns 403; no preview fallback or inferred upload limit is substituted.
