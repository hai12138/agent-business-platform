# Knowledge live TEST commands v2

Approved G1–G3 adds this closed protocol alongside unchanged `content-live/1`. No actual
qualification, retained SQL, budget issuance or provider spend follows from this contract.
The current implementation defaults unavailable until explicitly composed with trusted facts.

## Routes and current authority

All routes remain under `/v1/knowledge-assets/{asset_id}/live-v2` to preserve the existing
transport root: GET `/capabilities`, GET `/publication-requirements?limit=50&offset=0`, POST
`/commands` (202), and GET `/command-receipts/{key}`. POST `/budget-offer` is read-only preparation.
Human, enabled TEST asset, asset/File read and the independent action apply. Publication
preparation and release require `knowledge_asset/publish`; requirements additionally require
current `business_definition/read`. Requirement options are current confirmed knowledge
requirements from readable Business drafts, never client descriptions or copied legacy coverage.
No new permission, automatic grant or knowledge/model proof is accepted from HTTP.

`publication-requirements` returns `{schema_version:"content-live/2",items,next_offset}`.
Each item contains `business_id`, `business_name`, `business_revision` and `requirements`
(`id`, `description`). Limit is 1–100, default 50; offset is nonnegative; duplicate/unknown
query keys are rejected. Pages may contain fewer readable rows; next_offset advances over
scanned existing Business rows and does not imply hidden Business contents.

## Prepare, inspect and explicitly confirm coverage

The exact prepare body is `operation:"prepare_publication"`, `generation_id`, positive
`expected_revision`, `business_id`, positive `business_revision`, 1–300 unique `requirement_ids`
and `idempotency_key`. It commits an owner-bound command before its explicit worker can run.
The server verifies a stored actual source-validation receipt, exact completion/fence/mappings,
current ledger completions, current originals and current Business requirements. No model infers
semantic coverage. The completed receipt has `result:{report:ValidationReport}`.

Public report fields are `id`, `digest`, `asset_id`, `generation_id`, `source_revision`,
`source_digest`, `business_id`, `business_name`, `business_revision`, `requirements`, `quotes`, `fidelity`,
`created_at` (aware ISO timestamp). Requirements have `id` and `description`; 1–400 quotes form
an exact original-source catalogue. Each quote has `id` (canonical SHA256), `source_id`, `file_id`,
`sha256`, `start_byte` (inclusive), `end_byte` (exclusive), `text` (1–16000 characters).
Ranges refer to UTF-8 source bytes, not character offsets. Text is never stripped or normalized.
The immutable internal report also binds measured readback, actual provider completion receipts,
configuration/mapping/Business digests, issuer and command; these details do not leak engine IDs.

H requires 1–20 unique per-source `fidelity` entries, exactly matching configured sources,
measurements and original quote source IDs. Each source ID has one File ID/hash and a complete
ordered original-byte quote partition. The strict discriminated variants are:

- `{source_id,kind:"exact_bytes"}` for the unchanged original byte comparator.
- `{source_id,kind:"mapped_markdown",policy:"rc2-md-heading-paragraph-map/1",mapping_digest,
  original_bytes,extracted_bytes}` for the explicitly qualified H mapping. Counts are strict
  integers, original 1–512, extracted 1–511, with exactly one or two omitted structural LF bytes.

Unknown fields/kinds/policies, missing/duplicate/foreign sources and inconsistent File identities
reject. The entire typed fidelity collection is included in the report digest. Mapped extraction
is never labelled exact. Its immutable internal proof retains the same per-source declaration
saved in the original producer's manifest before dispatch; source and current qualification are
rechecked, and public readback must match that declaration. A media type, observation or client
body cannot enable a mapping. Original quotes retain every source byte, including separately
accounted structural separators, and explicit Human coverage remains a separate decision.
Published `/1` remains unchanged. This revision of the undeployed `/2` proposal applies only to
owned isolated fixtures; it does not rewrite historical reports or establish engine qualification.

The exact publish body is `operation:"publish"`, `generation_id`, `expected_revision`,
`report_id`, `report_digest`, `confirmations` and `idempotency_key`. Each confirmation contains
one `requirement_id`, 1–20 unique `quote_ids` from that report and literal `confirmed:true`.
Every report requirement must occur exactly once. The UI displays actual requirement descriptions,
source quotations and report digest before an explicit Human decision; nothing is pre-confirmed.
Server-side source, report, Business revision/requirements, completion and current publisher
checks run again. Acceptance, immutable formal publication, command result and Outbox are atomic.
Coverage is projected only from the accepted report, never from a draft/receipt existence alone.

Receipt common fields are `schema_version:"content-live/2"`, `id`, `asset_id`, `generation_id`,
`operation`, `idempotency_key`, `status`, `diagnostic_code`, `result`. Operations are
`prepare_publication`, `publish`, `retrieve`, `process`, `verify_process`. Status and finite diagnostics retain v1 semantics.
Publication result is `{publication:{id,asset_id,source_revision,generation_id,source_digest,
report_id,report_digest}}`; a completed v2 publish requires both report fields. Capability refresh
may display a historical v1 publication with both report fields null. One null alone is invalid.

Capabilities retain v1 fields with schema_version `/2` and add `prepare_publication_allowed`, `process_allowed` and `verify_process_allowed`.
The advisory `publish_allowed` never substitutes for a valid owned report. Additional blockers:
`live_business_requirements_unavailable`, `live_validation_unavailable`, `live_pending_command`.

## Query budget and recovery

POST `/budget-offer` accepts exactly `generation_id`, `query`, `limit`, `idempotency_key`.
It resolves a current operator ceiling and exact actor/generation/query request; it issues no
consent, admission, reservation or provider request. The result wraps the server `BudgetOffer`
as `{offer,offer_digest}`. See `content_provider/g_domain.py` for the closed G2 fields; the
visible offer names exact model, sources, destinations/classification, tariff, finite ceilings
and expiry, without credentials. A retrieve body adds `operation:"retrieve"` and `budget`,
which contains the exact offer_digest and explicitly confirmed tightening of max_requests,
max_input_bytes, max_tokens, max_cost_minor, request_max_tokens and expires_at. Confirmation
cannot increase the approved ceiling, switch owner/request/model or authorize another command.
The original query command and its separate consent/admission facts commit together.

All writes reuse actor/key recovery: no scan, inferred retry or automatic replay. A pending or
unknown write for the same actor/asset locks writes across v1 and v2. Lost POST or 404 remains
unknown; only a terminal receipt clears the browser lock. Local pending metadata contains only
actor/key/asset/generation/operation/protocol, never query, source text or credentials.

## Compatibility and limits

Existing v1 publications/commands and legacy source revision coverage remain unchanged. A legacy
release at the same asset revision still requires an explicit new source revision. G3 does not
retarget old Business or Agent versions or add live RAG to Agent original-source answers.
Unregistered G proposal SQL is owned-isolation-only; no startup DDL or inventory change.

## Explicit document processing and verification

This is approved G2 owner consent wired to the existing `knowledge_asset/ingest` operation,
not a new permission or processing state machine. POST `/process-budget-offer` is read-only
and accepts exactly `{generation_id,expected_revision,idempotency_key}`. It returns the same
`{offer,offer_digest}` wrapper, purpose `document_embedding`, and `query:null`. No engine,
credential, qualification, model proof or caller-selected provider endpoint is accepted.

The process command is `{operation:"process",generation_id,expected_revision,idempotency_key,
budget:OwnerBudgetConfirmation}`. The digest is the canonical hash of `{asset,body}` with
`budget` excluded. Confirmed consent and the exact command commit before a unique worker claim.
That worker registers, queues and claims the original 0053 processing journal, using its exact
attempt/fence. Only then can the trusted issuer admit the document workload. Dataset creation,
source upload and parse each preserve the existing one-send/unknown journal.

A successful parse acknowledgement is not indexing completion. Its exact receipt example is:

```json
{"schema_version":"content-live/2","id":"<command UUID>","asset_id":"<asset UUID>","generation_id":"<generation UUID>","operation":"process","idempotency_key":"<key UUID>","status":"completed","diagnostic_code":null,"result":{"processing":{"generation_id":"<generation UUID>","processing_state":"pending_verification","completion_id":null}}}
```

`completion_id` is always present: null while pending, a UUID only for verified completion.
A known parse acknowledgement closes only that command. Capability `processing_state` reads
the original journal and remains `pending_verification`. The UI then exposes an explicit
`{operation:"verify_process",generation_id,expected_revision,idempotency_key}` command, with
no new budget or embedding request. It performs public chunk readback and exact source/provider
completion verification. Success returns the same `processing` shape with `processing_state`
`complete` and non-null `completion_id`; capability refresh then reads `complete`.

An unknown write instead has `status:"pending_verification"` and `result:null`, retaining the
cross-protocol write lock. Verification cannot retry that write. A readback that is not yet
verifiable is a terminal blocked verification command; a later explicit read-only verification
may be requested, without replaying processing or embedding. There is no background engine completion polling. Bounded GET recovery of the original command receipt remains allowed and never triggers `verify_process` or replays a command.


### Proven process entry failure

A narrowly qualified read-only recovery applies only to an exact `/2` `process` command with
its unique claim and retained `pending_verification/live_dispatch_unknown/null` result.
That result is final evidence that its worker has ended; it is not an invitation to launch again.
The current authorized receipt reader and cross-protocol pending guard use the same proof:
validate the command/receipt identities and canonical digest, its exact confirmed document
consent, and absence of its deterministic register/queue/claim keys, qualification admission
and engine operation, and consent/policy-linked broker admission. All checks share the platform
security transaction. Missing schema, failed reads, mismatched facts or any partial committed
entry preserve the unknown lock. This does not infer no-effect from absent remote documents.

The process protocol commits its entire entry transaction before any external dispatch. These
command-specific immutable facts therefore prove an ended worker never reached dispatch, even
when a later explicit command has entered the same generation. The reader may project the
existing `blocked/live_execution_unavailable/null` response; the original stored result and
its history remain unchanged. GET performs no dispatch or write. Only a newly confirmed command
with a new key and fresh current authority/budget may proceed. Other operations, accepted workers,
external unknowns and legacy protocol commands cannot use this proof.


## Explicit TEST security acceptance display — 2026-11-02

The Human-approved TEST exception adds optional `security_acceptance` only to capabilities.
When absent, serialization omits the field entirely, preserving the legacy closed shape.
The closed summary contains `environment:"TEST"`, `disposition:"accepted_test_only"`,
`finding_status:"OPEN"`, strict integer `open_findings` in 1–10000, distinct lowercase SHA-256
`decision_digest` and `scan_digest`, and 1–4 unique `waived_checks` from
`no_unresolved_security_gate`, `engine_only_broker`, `no_secret_or_input_logs`,
`incarnation_isolated`, always including `no_unresolved_security_gate`.

The server derives it only after successful current completed-validation for publication
preparation, or from the exact qualification referenced by an already authorized visible
publication. The latter is an exact historical DTO/hash/reference read, so expiration or
revocation does not erase the published acceptance record; it is display history, never current
execution authority. Asset, source revision/digest and generation must match. Conflicting
validated/published summaries reject. An inaccessible publication cannot expose its history.
No caller-supplied evidence, new permission, report field, persisted receipt or report hash is added.
Execution and new publication continue to use the unchanged current qualification guard.

The existing review card and publication dialog display “TEST 安全豁免” and the number of OPEN
findings without a further approval prompt. A published record explicitly labels the acceptance
as historical. No display implies repaired vulnerabilities, PROD permission or full dependency
admission; unaccepted legacy content receives no invented acceptance label.

### Retained successful document verification

The existing `verify_process` command may continue after its already-consumed execution window,
using only exact succeeded document accounting references and current independent authority.
It issues/reuses a current verification qualification through the existing normal persistence
service, preserving the original process/parse qualification and all historical rows. Public
readback is still a bounded GET matched to the same dataset/document mappings; no parsing,
uploading or provider request is replayed. Actual H fidelity, completion, report and Human source
confirmation remain required. Capability reads introduce no qualification write. HTTP shapes,
permissions and schema are unchanged; query execution/cached response expiry rules remain strict.

## Explicit continuation of an original VerifyProcess — 2026-11-03

Approved retained-window CR C adds `继续原核验` in the existing pending-command area.
This is a client action using existing GET receipt and POST command endpoints; no HTTP DTO changes.
The browser retains `expected_revision` alongside actor/asset/generation/key/operation only for
VerifyProcess, enough to reconstruct that complete closed request without source text or secrets.
On explicit continuation it first reads the original key. Existing receipts are displayed; only a
structured HTTP 404 allows a current actor/source/generation/verify-authority check and the exact
original POST. The key and body cannot change. In-flight, permission/conflict/network errors retain
the lock. There is no automatic POST loop, no such recovery for process/retrieve/publish, and no
inference of missing request fields from a newly selected revision. Legacy incomplete pending
metadata remains readable but is not eligible for this continuation action.
