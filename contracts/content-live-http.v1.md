# Knowledge live TEST commands v1

Approved scope: CR-RAGFLOW-RC2 A–E and D1. Composition remains unavailable until actual
qualification. This contract does not change old ContentCapabilities, ContentIntent or
legacy index/retrieval endpoints. No default grants, implicit version selection or promotion.

## Closed routes

- `GET /v1/knowledge-assets/{asset_id}/live-capabilities`
- `POST /v1/knowledge-assets/{asset_id}/live-commands` (202)
- `GET /v1/knowledge-assets/{asset_id}/live-command-receipts/{idempotency_key}`

All are authenticated, Human-only, TEST-only and no-store. Extra body keys, duplicate/extra
query keys and unsupported methods fail closed. No endpoint accepts qualification, engine
IDs, source authorization assertions or publication/validation evidence from the caller.

The retrieve body has exactly `operation:"retrieve"`, `generation_id`, `query` (1–500
characters, not blank), `limit` (integer 1–20) and `idempotency_key`. The publish body has
exactly `operation:"publish"`, `generation_id`, `expected_revision` (positive integer),
`confirmed:true` (literal boolean) and `idempotency_key`.

The POST commits the immutable actor/key request before returning 202. An explicitly
selected worker reads that committed request in an independent context and claims it once
before external work. A rollback or absent command cannot dispatch. Reconstructed workers
never resend a claimed command. The final result and current authorization share the
existing security latch; no DB transaction spans engine or validator I/O. The worker does
not scan or revive historical work. Request creation/claim/result reuse immutable facts,
not a replacement for the processing journal or a second processing state machine.

## Capability DTO

`schema_version` is the literal `content-live/1`. The response fields are `asset_id`,
`environment:"TEST"`, `generation_id` (UUID or null), `source_revision`, `processing_state`
(original processing status or null), `retrieve_allowed`, `publish_allowed`, `blockers`,
and `current_publication` (summary below or null). The generation is present only when the
current exact generation can be resolved without choosing between competing candidates.
No latest-generation fallback. Capability reads issue no qualification, call no external
engine/model and create no publication. Current permission/qualification always recheck
on command execution, irrespective of these advisory flags.

Finite blocker codes:
`live_unconfigured`, `live_permission_denied`, `live_qualification_unavailable`,
`live_completion_unavailable`, `live_source_unavailable`, `live_generation_selection_required`,
`live_generation_stale`, `live_publication_unavailable`, `live_legacy_revision_conflict`.

`current_publication` is read from immutable formal storage on every permitted refresh,
not reconstructed from local UI memory or processing status. Its exact fields are `id`,
`asset_id`, `source_revision`, `generation_id`, `source_digest`. Current source/File access
applies. A legacy publication for the same asset/revision forbids creating a new formal
release at that revision: explicitly save a new revision of the same knowledge asset and
capture its configured generation. Existing frozen revision references remain unchanged.

## Actor-bound command receipt DTO

The response has exactly `schema_version:"content-live/1"`, `id`, `asset_id`, `generation_id`,
`operation:"retrieve"|"publish"`, `idempotency_key`, `status`, `diagnostic_code`, `result`.
Status is one of `accepted`, `pending_verification`, `completed`, `blocked`. A durable claim
without an accepted result is `pending_verification`, never proof that nothing happened.
Only completed commands contain result, and a result contains exactly one of:

- `{"retrieval": RetrievalObservation}` using the unchanged model in
  `apps/api/agent_platform_api/knowledge_engine/domain.py`.
- `{"publication": {"id":UUID,"asset_id":UUID,"source_revision":integer,
  "generation_id":UUID,"source_digest":SHA256}}`.

A retrieval observation has `generation_id`, `passages`, `published:false`, and
`runtime_eligible:false`. Each passage contains `reference` (opaque SHA256), `source_id`,
`file_id`, `sha256`, exact `text`, and `provenance:"engine_extracted_unverified"`.
No relevance score, fabricated citation location or model-answer claim is added.
Example (synthetic identifiers and hashes; not a publication):

```json
{"schema_version":"content-live/1","id":"00000000-0000-0000-0000-000000000001","asset_id":"00000000-0000-0000-0000-000000000002","generation_id":"00000000-0000-0000-0000-000000000003","operation":"retrieve","idempotency_key":"00000000-0000-0000-0000-000000000004","status":"completed","diagnostic_code":null,"result":{"retrieval":{"generation_id":"00000000-0000-0000-0000-000000000003","passages":[{"reference":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","source_id":"00000000-0000-0000-0000-000000000005","file_id":"00000000-0000-0000-0000-000000000006","sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","text":"报修单提交后由调度人员处理。","provenance":"engine_extracted_unverified"}],"published":false,"runtime_eligible":false}}}
```

`diagnostic_code` is null except a retained finite blocked/unknown outcome:
`live_execution_unavailable`, `live_authority_changed`, `live_evidence_changed`,
`live_response_unverified`, `live_publication_conflict`, `live_dispatch_unknown`.
It never contains provider errors, query text, credentials or foreign/engine IDs.
GET always checks command ownership plus current target/source/action authority. A
receipt is immutable evidence, never a transferable permission grant.

## Unknown result and browser recovery

The client stores only actor/key/asset/generation/operation pending metadata, never query
or credentials. A 202 triggers read-only GET polling. Lost POST response or 404 receipt
keeps the same actor/key unknown lock; neither permits automatic replay or a new command.
Only an observed terminal receipt resolves the lock. Changed payload with the same key
conflicts. Identity switch never reveals or dispatches another actor's command.

The concrete rc2/F adapter currently cannot isolate a query lease on an existing dataset.
For nonempty authorized sources this is a server-side unavailable condition: retrieval is
not offered by live capabilities, and POST rejects before persisting a command. HTTP bodies
cannot opt into a synthetic provider guard or supply an admission/model handle. This preserves
the approved per-command isolation constraint; it is not proof of completed RAGFlow integration.
