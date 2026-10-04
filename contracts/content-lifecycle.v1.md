# Content lifecycle v1 — uncomposed persistence boundary

Status: **repository/domain implementation only; HTTP and page composition blocked**.
Owner: [S6 IndexGeneration task](../docs/tasks/S6-index-generation-persistence.md).
The nine original C0 drafts were explicitly released for reviewed in-place reuse with
recoverable originals. The separate 41 protected paths remain untouched. This contract
does not assert that the proposed public routes or action catalog are installed.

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
No HTTP body limit is claimed until the rejected HTTP composition is resolved.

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
The uncomposed `ContentService` wraps them and requires current Human, environment and
independent File/asset authority; no owner/admin/AI default grants exist. Disabled-file
source checks remain strict. Missing action catalog entries currently deny all content
commands, including the existing bootstrap administrator.

Closed input DTOs: Upload, CreateAsset, UpdateAsset, StartIngestion, DisableFile and
DisableAsset. Callers cannot supply accepted IDs/digests/state/actors/grants. Updates bind
expected revision and an idempotency UUID. Capturing a processing request requires sources
and independent asset ingest plus File read. Upload does not imply source selection.

Receipts are scoped by actor + finite operation + owning resource + idempotency UUID;
create uses the installation scope. A different request digest conflicts. Receipts retain
accepted resource/target/revision/event/time. Receipt lookup remains actor-specific and
rechecks the current operation authority. Events contain identities and operation/trace,
not original bytes, queries, provider errors or credentials. Outbox is append-only;
dispatcher registration remains blocked with the rejected composition, not simulated.

Future external processing must persist dispatch before I/O, fence stale completions,
and reconcile uncertain results before retrying writes. Lease expiry cannot establish
that an engine write did not occur. This is a future contract requirement, not a claimed
implemented or tested worker lifecycle in this checkpoint.

## Activation, evidence and rollback

0050 owns Files/quota/receipts/Outbox; 0051 owns asset revisions/sealed sources;
0052 owns generation and blocked intent. The explicit runner applies them only to a
selected owned test database. No startup migration, main API registration, permission
catalog expansion, middleware change, page wiring or production operation was applied.

Real isolated PG tests cover byte/hash equality, sealed/immutable facts, foreign actor
receipt isolation, quota race, atomic rollback, original-byte retention, exact historical
capture and down rejection on unknown dependents. Offline tests cover input safety and
preservation. Persistent restart and restore evidence is retained in the owning task.
These are not content HTTP/browser/SSO/current-positive-grant or engine acceptance.

Rollback leaves the new module uncomposed and retains evidence. Schema down is tested
only on newly owned disposable fixtures; it fails on unknown dependents. No operational
down, original snapshot deletion, old container/volume reset or protected-path edit.
