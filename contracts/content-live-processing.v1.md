# Governed rc2 live processing and formal release v1

Status: A–E implementation and isolated validation approved. No actual dependency or model
admission, retained TEST migration, production composition or account grant is implied.
D1 independent TEST retrieve/publish actions are separately approved; no grants are created.

## Immutable generation and qualification

Reuse 0054 configured generations and 0055 processing_target. Captured fields remain
blocked/false historical facts; current control state belongs to the unchanged 0053
journal. Legacy v0.27.2/contract_fixture receipts and their SQL restrictions stay intact.

The new issuer accepts an exact stored generation and authenticated Human, not evidence
JSON. Under current platform transaction/security latch it rechecks Human, TEST asset,
File access, source revision, exact configuration and a deployment-owned evidence reader.
That reader must resolve independently reviewed engine/dependency snapshot, registry
model revision/provider/endpoint/dimension, current credential generation, budget, egress
and issuer authority. The default reader is unavailable; metadata/UUIDs/flags are not
proof. Fixture readers are explicit isolated tests and cannot be installed via HTTP/env.

A new live receipt stores source/configuration/profile/model/proof references, issuer,
actor/trace and an issue/expiry window of at most 24 hours. DB time is authoritative.
Revocation is a separate immutable fact. Every queue, claim, dispatch and accepted result
rereads current evidence and rejects expired, revoked or changed references. Existing
fixture evidence is never accepted as trusted_live_rc2. No credential values are stored.

## Existing journal and durable operations

Queue/claim/cancel/expire/reconcile retain the original kernel, CAS, finite lease,
attempt/fence, command digest and Outbox. New live admission receipts reference exact
journal revisions; they do not replace or mutate fixture receipts.

Each external create/upload/parse operation first commits a bounded operation intent
with target/generation/attempt/fence, current qualification, source if applicable and a
canonical wire-request digest. No transaction spans transport. Unique operation keys
prevent a second dispatch after restart or concurrent calls. An intent without an
accepted response is unknown, not absent. Explicit result readback never resends.

After one transport call, current source/grants/evidence and exact journal state/lease
are rechecked before accepting its response. Unknown/malformed/HTTP/lost results enter
pending verification; no retry is inferred. Create/upload acknowledgements may produce
exact immutable dataset/document mappings, with File/hash and exact source ownership.
A parse acknowledgement also remains pending. No provider default or dataset-wide
mapping is allowed. Revoked/stale acceptance leaves the committed operation intent as
unresolved evidence; it does not expose a newly accepted mapping or claim rollback.

No-effect proof is a separate prerequisite to retry. This initial live dispatcher does
not synthesize that proof from missing documents, statuses or errors. The underlying
kernel retains its verified-no-effect transition for a separately qualified resolver;
no public caller can invoke it with an arbitrary outcome.

Completion uses a trusted format-specific validator, exact mappings/source bytes,
parser/embedding/engine completion receipts and current attempt/fence/qualification.
The validator runs outside a transaction if external readback is needed. Current
qualification, mappings and state are checked again; the accepted completion, original
journal transition, immutable completion receipt and Outbox commit together. Raw DONE,
progress, count or source labels alone cannot satisfy this validator. Default validation
is unavailable. Isolated positive tests use explicitly named synthetic validators.

## Formal publication and current authority

Formal publication is an independent command over one exact asset revision and admitted
generation. A trusted validation receipt binds that completion to source-fidelity,
coverage and Human acceptance evidence. Publication authority is independently checked
before validation and in the final transaction. The current authority checks the separately granted D1 publish action. Ingest does not
imply publish. Public composition remains unavailable until exact live qualification exists.

The immutable release stores exact sources, completion/validation, the current publisher's
independent qualification receipt, publisher/trace,
actor-bound command key/digest and Outbox. Same actor/key/payload resolves its receipt;
changed payload conflicts. An asset revision has one formal release, never a mutable
latest-index alias. Legacy local publication/engine_binding rows are untouched and are
not adopted as qualified facts. Published Business/Agent references are not retargeted.
A new formal release must be explicitly selected through their existing version flow.

## Storage and rollback

0079 is an additive draft for owned disposable validation only. It stores immutable
qualification/revocation/admission, operation/result, mapping, completion and publication
receipts; it creates no new processing state machine. It does not alter 0053/0055, register
a target migration, issue SQL grants, create startup DDL or remove local legacy tables.
All 74 registered entries and original 73 hashes remain intact.

Up/down and malformed/cross-generation/fixture/expiry/revocation/fence/unknown/concurrency/
commit-failure cases require real owned PostgreSQL tests. Empty-only down rejects any
retained live evidence atomically. Operational rollback disables composition and keeps
all facts. Retained TEST SQL and deployment require their own reviewed plan.

The original local configuration has no reranker reference. This initial live service
therefore rejects non-null reranker evidence rather than silently using an unbound model.
Credential generation references use the existing UUID identity, never a synthetic counter.

The unregistered 0079 SQL is held under `migrations/proposals/`, excluded from the
formal platform migration inventory and normal runners. Only the strictly owned
qualification fixture loads it explicitly. Registration and retained TEST application
remain separate Human decisions.

## Approved F ledger intersection

`BrokerExecutionGuard` reads the separate committed content-provider admission under its
current authority and matches exact generation/source/configuration, Human, model revision,
endpoint digest, credential generation, model qualification, independent budget policy,
both egress references and engine artifact. It does not issue any of them. Dataset creation
uses the admission's per-command model handle, never the qualification metadata's display
handle. Document dispatch rechecks this intersection before and after engine I/O; completion
and cached completion additionally require all exact F source envelopes to have successful
measured completions. The original dispatch operation retains the claim revision/attempt/fence
used for this lookup after the journal moves to pending verification.

The default provider guard is unavailable. Existing synthetic isolated tests inject an
explicitly named synthetic guard; those tests are not a real F admission or actual usage.
A deployment issuer, qualified network/source manifest and actual engine binding remain required.

The selected upstream commit exposes no per-query embedding handle in
[`SearchDatasetsRequest`](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset_types.go).
Its [search service](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset/search.go)
constructs the embedding model from the stored dataset `EmbdID`. Therefore the concrete
rc2/F bridge declares query execution unsupported, disables its live retrieval capability
and rejects a nonempty-source retrieve command before recording it. It cannot borrow the
document owner's lease, rotate a shared handle's token or treat a synthetic binding receipt
as proof of an unsupported protocol. Any future solution needs an explicitly reviewed
binding protocol and same-transaction query admission issuer; this contract does not grant it.
A local empty authorized-source result still performs no engine/model I/O.

That upstream search service also logs the question at Info level. A qualified deployment
must explicitly verify its logging/retention controls; no no-log claim follows from this code.

The public engine's dataset model reference is also distinct from the model name sent to
an embedding provider: its model factory first resolves a tenant-model ID or a composite
`model@instance@provider` reference, then uses that resolved model's `ModelName` on the wire.
A future trusted engine-binding reader must prove that correspondence; merely copying the
F wire handle into dataset configuration is not a qualified provisioning path. The default
unavailable issuer/guard preserves this boundary. Setting vector similarity weight to zero
is not a no-model workaround: upstream retrieval still embeds whenever a model is present.

The formal publication projection currently exposes no semantic requirement coverage because
its validation stores an exact coverage reference without a qualified coverage reader. The
existing Business readiness rule still requires an exact declared requirement in resource
coverage; the new release therefore cannot satisfy that binding rule merely by existing.
Original-source Agent reads and catalog visibility do not prove Business readiness. Existing
legacy knowledge revision references and their recorded coverage remain unchanged.

## Additive G implementation boundary

Approved G1–G3 retains the v1 behavior above and adds `content-live/2` report preparation and
explicit source-quote confirmation. `LiveExactTextValidator` now measures bounded public rc2
readback against the original authorized bytes, reads actual content-provider completion facts,
and persists immutable measured receipts. It cannot issue semantic coverage or satisfy the old
v1 publication confirmation by itself. The versioned G3 service binds current readable Business
requirements to a durable report and atomically persists exact Human acceptance and publication.
Only those accepted reports project nonempty formal coverage; v1 releases without them retain
empty coverage. See `content-live-http.v2.md`. The new unregistered `content_publication_g`
proposal is isolated validation only. No default live composition or dependency promotion exists.


## Explicit TEST acceptance and initial measurement — 2026-11-02

The same trusted-live provenance may carry `material.security_waiver` from the exact reviewed
G engine/network scope. It means a real trusted processing chain with explicit TEST security
acceptance, never closed vulnerabilities or full dependency admission. Unaccepted historical
material omits the new field and keeps its original hash. The current producer, generation,
source/configuration, artifact and expiry must match; publication projections expose the accepted
OPEN status. See `content-provider-workload.v2.md` for the closed accepted-check set.

An explicit first-execution model/transform declaration is distinguished by
`operator_reviewed_pre_dispatch`. Actual finite vectors/dimensions/usage and every source envelope
are validated by F before provider completion; the unchanged actual H readback comparator precedes
LiveCompletion, coverage preparation and publication. No declaration or security acceptance can
substitute for these measured completion and publication facts.
