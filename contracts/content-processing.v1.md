# Content processing governance v1

Status: journal governance with bounded HTTP read/register/cancel composition; no engine dispatch or admission.
Owner: [S6 processing governance](../docs/tasks/S6-processing-governance.md), under the
existing V1 delegated technical-design authority. This adds no permission/default grant
or processing capability to the current [content HTTP contract](content-lifecycle.v1.md).

Current additive continuation: [content-admission.v1](content-admission.v1.md) defines
0055 target-FK compatibility and configured-generation server composition using this same
journal/kernel. The legacy service below now has bounded [HTTP control operations](content-processing-http.v1.md);
live engine admission and transport remain unavailable. Synthetic positive evidence is stored as contract_fixture
and execution_allowed=false, never promoted into genuine processing evidence.

## Captured facts versus control history

0052 generation/intent remains immutable, unconfigured and blocked. New explicit 0053
owns only an append-only processing_journal referencing that intent. Rows contain exact
platform intent/generation/asset/source revision, monotonically increasing state revision,
attempt number/UUID, fence UUID, finite lease timestamp, cancellation request, finite
observation, actor/trace, command key/digest and existing content Outbox event identity.
No File bytes, queries, extraction, raw provider errors or external IDs are stored here.

The trusted transition kernel and low-level repository are not authorization or engine
admission entry points. Queue/claim exists only at those internal test seams; no public
service method, worker registration, startup migration or deployment flag activates them.
Tests that enqueue existing blocked fixtures represent synthetic future-admission inputs,
not permissible production promotion of an unconfigured generation. Production integration
must introduce a newly configured immutable generation and verify exact promoted engine,
model/configuration, credential/budget/egress and current authority before queue/dispatch.
Never modify old captured configuration or infer admission from this journal.

## Commands and observations

| Input/state | Governing effect |
| --- | --- |
| register | Under current Human, asset read/ingest and File read, create initial blocked journal if absent; repeated registration is a no-op returning its current state. |
| internal queue from blocked | Future admitted, exact configured generation only; currently no production caller. |
| internal queue from failed | Requires independently authorized retry after correlated verified no-effect; never a timeout-based retry. |
| internal claim from queued | One CAS winner, fresh attempt/fence, DB-clock finite lease of 1-300 seconds in this bounded test profile. Persist before future external send. |
| expire dispatch lease | pending_verification, same attempt; expiry is not proof of absence. |
| cancel blocked/queued/verified-no-effect | Local cancellation final; no engine dispatch claimed. |
| cancel dispatching/pending | Persist cancellation request, retain pending_verification; no claim the engine stopped or rolled back. |
| current worker observation before expiry | Only exact generation/known attempt/fence can apply; unknown/running stays pending, complete is exact-generation processing evidence, no_effect permits guarded retry. |
| read-only reconcile pending | Same correlation/outcomes; cancellation plus no_effect becomes locally cancelled; completion after cancellation remains a completion fact with cancellation_requested retained. |
| expired/late known worker or previous attempt | Append bounded stale observation and next journal revision, preserve current attempt/result. Foreign generation or unknown attempt/fence rejects. |

No transition publishes Knowledge, satisfies a requirement, changes the asset revision,
promotes the latest generation, rewrites source facts or grants runtime eligibility.
After source revision changes, an old completion stays old; current authority continues
to govern access to both current and historical source facts. No current-generation alias.

State mutations, bounded observation, actor-scoped command key/request digest and Outbox
append share platform_connection/security latch and one transaction. Current revision
CAS rejects concurrent conflict. Repeated identical transition command keys return the
stored accepted state; different action/input/revision conflicts. This internal journal
record is internal; the HTTP continuation exposes only actor-bound cancellation receipts.

## Current authority and read-only reconciliation

ContentProcessingService reuses ContentService for asset, historical
source and current Human checks; mutations require the existing independent ingest grant.
Read requires existing read/source authority. It exposes register/read/cancel/reconcile,
not queue/claim. No service identity impersonates a Human. Existing grants/catalog and
permission meanings remain unchanged; the HTTP continuation adds exact authenticated routes.

Reconciliation requires a standalone transaction boundary. Read and authorize the exact
pending state under the existing latch, release the transaction, call only the injected
ProcessingObserver.observe port, then reread current permissions and CAS before accepting
the observation. A permission or version change rejects the result. The default observer
is unavailable and has no network/credential/provider implementation. Port failures or
invalid output become a finite redacted error; pending state remains unchanged. The port
must never synthesize no_effect from an absent search match or unsupported correlation.

No external cancel/retry/upload/write method exists. Worker dispatch and trustworthy engine
correlation remain separate integration prerequisites. Tests use explicit observer doubles
only; they do not prove real RAGFlow status/absence semantics or model admission.

## Migration, compatibility and rollback

ProcessingMigrationRunner explicitly applies 0053 only after the existing content schema
in a verified owned disposable test DB. The old ContentMigrationRunner and 0050-0052 bytes
are unchanged. The HTTP continuation composes bounded governance operations without
queue/claim/reconcile endpoints. Down is a disposable-fixture test,
fails on unknown dependents and never becomes an operational rollback action.
Engine rollout remains disabled; operational rollback removes HTTP composition and retains
all historical records. No engine cleanup, data deletion or old resource reset.
