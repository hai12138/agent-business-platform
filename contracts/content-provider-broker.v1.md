# Content provider embedding broker v1

Authority: Human approved F1–F3 on 2026-10-31 in
`docs/tasks/CR-RAGFLOW-RC2-PROVIDER-BROKER-F-20261031.md`, with the owning Architecture/Domain
baseline notes. This contract covers default-unavailable code and owned isolated tests. It does
not activate the retained target, apply SQL, admit RAGFlow/LiteLLM or authorize supplier spend.

## Closed scope

`content-embedding-broker/1` has exactly `document_embedding` and `query_embedding` purposes.
No model selection/fallback, chat, tools, reranker, OCR/enrichment, remote fetching, external
provider discovery or general proxy is exposed. Original provider task pools/profiles/source
kinds and credential ownership remain unchanged. The ordinary API does not mount the broker.

An internal command first resolves current eligibility: exact model qualification, original
current credential and content BudgetPolicy references, classified egress and candidate engine
proofs. BudgetPolicy is not a reservation, invocation or measured completion. A trusted issuer
then admits a concrete original processing target/state revision/attempt/fence or an exact query
command, after that parent exists. Query command and admission commit in the same transaction;
processing admission follows the original claim. Missing trusted evidence denies.

The immutable Admission fixes the enabled Human owner, asset/source revision, generation and
configuration/source hashes, exact source File IDs/hashes, source transformation manifest,
classification, model/credential revisions and generation, upstream model and HTTPS endpoint,
pinned global DNS address set, dimension, qualified tariff, independent engine/provider egress,
engine artifact/instance, no-bypass network proof and a proven command-exclusive engine model
handle/binding. Neither the engine body nor a browser can create this authority. Shared engine
model-token swapping is forbidden; unsupported query handle isolation keeps composition unavailable.

The provider field retains the exact governed Model Registry provider name as a nonempty
string of at most 100 Unicode characters, matching the qualified binding. It is metadata,
not the engine wire model or a URL; spaces and Unicode are preserved without normalization.
The independently constrained wire model, HTTPS endpoint and current exact binding checks remain.
Engine and provider destinations may refer to the same complete immutable egress policy reference;
each destination still requires its own current allow decision. Only this identical pair may share
an ID. Different revisions/digests or collisions with any other evidence role remain invalid.

`CurrentAuthority.require` must re-read all these facts under the platform security latch on
admit, reserve, dispatch, result and cached read. Production composition additionally uses the
original ModelCredentialService owner/read/use checks. The original provider Key never enters
the engine, a receipt, query, log or Git. No fake probe receipt or fixture source is a live issuer.
No production current-evidence material builder is supplied by default.

## Transport and data envelope

Only `POST /v1/embeddings`, JSON, one Bearer opaque lease credential, authenticated engine identity
from a trusted deployment port. No caller ID header is an engine identity. Every other route is
absent, including model discovery and OpenAPI. Errors are closed platform codes and never upstream
body/error text. Responses are `no-store`. Lease secret is excluded from repr/serialization;
only its SHA-256 digest is stored. One lease per admission, at most 300 seconds and no later than
admission/policy expiry. A missing/expired/revoked lease cannot create or renew a budget.

JSON accepts exactly `model`, `input` and optional `dimensions`; duplicate keys, unknown keys,
nonfinite numbers and other types reject. Model is the exact workload handle; dimensions is the
admitted integer. Optional and explicitly equal dimensions normalize identically. Input must be a
nonempty ordered string array. Whitespace, Unicode, order and repeated strings are preserved;
there is no trimming, Unicode normalization, sorting, de-duplication or truncation. The canonical
request uses UTF-8, sorted object keys, no insignificant spaces and explicit admitted dimensions.
The envelope digest is the canonical ordered input array. Its independent trusted source manifest
must prove deterministic derivation from the exact source files/transforms; an arbitrary body hash
is insufficient. Query currently uses the exact accepted query without rewriting.

Limits: request 65,536 bytes; input aggregate 32,768 UTF-8 bytes; document 1–16 strings each at most
8,192 bytes; query exactly one string, 500 Unicode characters/2,000 UTF-8 bytes; response 4,194,304
bytes; dimensions 1–65,536; network at most 30 seconds; at most 100 distinct requests per admission.
Independent exact policies may only tighten limits. Positive finite per-request/total token, byte,
request and money bounds plus an exact currency and conservative tariff are mandatory. Qualified
source manifests supply conservative maximum tokens; no guessed tokenizer or free default exists.

Direct upstream transport uses the existing pinned address/SNI/certificate/deadline primitive,
without proxy, redirects, fallback or retry. It checks current authority before DNS and again
**after TLS immediately before any HTTP bytes**, and bounds the whole deadline by current lease
and admission expiry. Revocation versus an already-written socket is not globally atomic; late
response accounting survives, while current-rejected output is withheld.

The initial response profile is a closed OpenAI-compatible embeddings subset: `object=list`, exact
upstream model, ordered `data` with contiguous zero-based indexes, `object=embedding`, exact number
of finite numeric vector values per input. The 2026-11-02 same-path compatibility repair accepts
closed usage containing either only `total_tokens`, or `prompt_tokens` plus `total_tokens` with
identical values, as documented for text-embedding-v4 by the
[official synchronous API](https://help.aliyun.com/zh/model-studio/text-embedding-synchronous-api).
For the required nonempty inputs, each count is a strict integer in 1–10^12. Internal input/total
accounting and the returned engine response normalize both shapes to equal prompt/total counts.
Missing, duplicate, contradictory, zero, non-integer or extra usage fields still reject; this
normalization does not relax model/vector/order checks, budget accounting or unknown no-replay.
Optional provider request ID is bounded. Unknown keys/usage details and unsupported vendor shapes
reject until separately qualified. Cost is integer ceiling of tokens times immutable tariff
numerator divided by denominator. Provider-reported usage is evidence, not a billing invoice.
Accepted returned JSON contains validated vectors, workload handle and usage only. The broker
rejects raw Key bytes in the provider response and decoded Key material in its optional request
ID before retaining usage/completion; invalid or unsafe responses remain unknown without resend.

## Durable child ledger

The separate unregistered `migrations/proposals/content_provider_broker_f.*` owns eight immutable
fact tables: policy, admission, lease, revocation, reservation, dispatch, completion, reconciliation.
It is not in the formal migration manifest and no startup code executes it. References to original
content generations, files, source revisions, original processing targets/attempts or D1 commands
remain exact; original journals, old provider sources and proposal 0079 are not rewritten.
Each mutation has an identity-only existing content Outbox event. No plaintext input or provider
Key is stored. Successful response snapshots contain only source-derived vectors and are protected
by the same current owner/source authority on every service read.

One exact policy is consumed by one admission. Its budget row serializes reserves. Unique workload,
engine handle, lease and canonical request/envelope keys prevent reuse across owners or commands.
Full conservative allocations remain held after success/unknown/rejection; verified pre-dispatch
cancellation may release money/tokens/bytes, never its distinct-request ordinal. Known measured
overrun is retained and blocks new reservations. This initial conservative accounting does not
refund a successful request's unused maximum.

Reserve and claim must commit before secret resolution or provider I/O. Only the fresh claimant
can send once. Commit failure performs no send, even when commit acknowledgement is uncertain.
Concurrent callers and restart read exact retained state. A successful identical replay rechecks
current authority then returns the saved response; pending/unknown/rejected/cancelled requests
never resend. Cancellation without a claim proves no dispatch and prevents any later claim.
Cancellation after a claim retains unknown; late measured response becomes separate reconciliation,
with no vectors exposed and no overwritten history. No reconciliation path can send or fabricate
usage. A missing/malformed/lost response is unknown, never zero cost.

Completion used by A–E must cover the exact admitted envelope set once each, with every reservation
successfully measured. A subset, duplicate batch, failed batch or zero requests is not completion.
Document admission expiry cannot exceed the exact original immutable claim state's non-null and
unexpired `lease_until`; current reserve, dispatch and accepted completion recheck that bound.
`completed` also requires an unexpired current admission, so it does not expose historical success
after expiry as current completion. Late accounting may still be retained as rejected or separate
reconciliation evidence; it cannot reopen dispatch.
This still proves only provider effects: processing fidelity, engine mapping, publication and
Human acceptance remain separate. Current checks also apply to zero-hit retrieval and cached D1
results. Rollback disables composition; empty-only down locks every ledger table and refuses any
retained fact. No deletion of evidence is an operational rollback procedure.

## Live activation remains unavailable

Before concrete retained activation: exact source/model/profile/destination/dimension/tariff,
current Human/credential generation, actual finite total budget/expiry, backup/restore and SQL
review, certificate/owned network map and engine-only-to-broker bypass denial must be proven and
separately approved. Pinned rc2 must demonstrate public per-command handle/lease provisioning,
source-to-request fidelity and no unexplained model calls. Unsupported facts fail closed. Host
URLs remain localhost; paused DSH suites and rejected address exceptions remain unchanged.

The production two-stage issuer is not implemented by the broker seams alone. Pre-claim eligibility
needs independently authoritative BudgetPolicy/source/model/network material; post-claim admission
needs the exact persisted parent. Reading an existing admission does not create that earlier
evidence. Until both stages have a trusted concrete issuer, live composition remains unavailable.
The command-exclusive wire model handle also requires proof that the engine's public dataset/model
reference resolves to that exact binding; equality is not inferred from a model name.

## Dedicated successful-document evidence read

The original `current`, `completed`, cached response, reserve and dispatch expiry requirements
above remain unchanged. A separate `/2` document-only evidence reader returns exact immutable
Completion references, never provider response bytes or vectors. It requires every admitted
source envelope exactly once, a durable dispatch claim and succeeded measured usage within its
original reservation and aggregate budget. Missing, unknown, cancelled, excess or mismatched
facts reject. This read cannot create reservations, issue leases, change budgets or send requests.
Its current authority phase may inspect successful evidence after the original admission, internal
lease and immutable dispatch-parent time windows elapsed; revocation and all current source,
Human, credential, model, egress and actual qualification checks still apply. Query workloads and
new or cached provider calls cannot use this phase. The original process qualification remains
exactly bound and revocable even after a fresh verification qualification has been issued.
