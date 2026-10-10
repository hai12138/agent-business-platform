# Content processing HTTP v1

Recorded ordinary technical design under the existing V1 reuse-first authority.
Implementation/evidence: [2026-10-10 processing HTTP](../docs/tasks/S6-content-processing-http-20261010.md).
This composes the existing 0053 journal and Human service. No new permission, migration,
engine admission, queue, worker, provider call or Knowledge publication is introduced.

Let `B=/v1/knowledge-assets/{asset_id}/ingestions/{intent_id}/processing`.
All IDs and command keys are UUIDs. Bodies are closed, all query parameters are rejected,
including duplicates. Current authenticated Human and the exact asset's current and
historical source File permissions are checked under the existing security transaction.

| Method/path | Body | Result |
| --- | --- | --- |
| GET B | none | current ProcessingView; unregistered is 404 |
| POST B | `{idempotency_key}` | current ProcessingView; creates initial blocked journal only if absent |
| POST B/cancel | `{idempotency_key,expected_revision}` | accepted ProcessingView; expected_revision is a strict positive integer |
| GET B/command-receipts/{key} | none | actor-bound cancellation receipt plus accepted and current ProcessingView; absent/foreign actor is 404 |

Register/cancel and cancellation receipt reads additionally require current `knowledge_asset/ingest`.
GET B uses existing asset/File read authority. Disabled assets reject mutation and command
receipt recovery. No default grant changes. Register is ensure-present: repeat registration
returns current state without another event or receipt. If its response is lost, recover
with GET B, never assume it executed. Cancellation uses exact actor/intent/key and request
digest; identical retries return accepted historical state, differing revision/input conflicts.
Receipt reads do not repeat cancellation. An absent receipt cannot establish that an in-flight
request will never commit; clients retain uncertain state and do not automatically resend.

ProcessingView fields: asset_id, intent_id, generation_id, source_revision, state_revision,
state (`blocked|queued|dispatching|pending_verification|failed|complete|cancelled`), attempt,
cancel_requested, execution_allowed (always false in this legacy profile), evidence_origin
(`platform_journal`), source_matches_current (current asset revision and enabled state).
Attempt IDs, fence, lease, engine observations, credentials and source content are omitted.
Source matching is not permission or execution readiness.

CancellationReceipt fields: idempotency_key, action (`cancel`), event_id, created_at,
accepted (ProcessingView), current (ProcessingView). The exact actor is implicit in the
authenticated lookup and is not accepted in HTTP input. The receipt's accepted revision may
precede current; clients must not roll their view backwards to the accepted revision.
Both source_matches_current fields are projected at lookup time, not historical authority.

The original immutable capture remains blocked forever. The processing journal can be locally
cancelled without changing that capture. Dispatching/pending cancellation means cancellation
requested and outcome pending; it does not prove an engine stopped. No public reconcile,
queue, claim, retry, observe or arbitrary command endpoint exists. Standalone observation
keeps its existing transaction boundary; HTTP never performs engine I/O.

Known not-found and conflict errors have finite redacted codes. Unknown processing failures
return a generic internal error, never exception text. Existing auth/content error handling
remain. A separate exact processing-path no-store wrapper covers success and every
error (including final transaction failures); credential body limits are unchanged. Rollback removes HTTP composition while retaining every
journal row, Outbox event and original capture; no operational down or engine cleanup.
