# Content provider workload /2 — approved G1–G2

Status: additive implementation under the approved `CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md`. This contract does not admit the selected engine or issue a real spending approval. The original `/1`, provider profiles, platform credential owner rules, and F accounting records remain in force.

## Authority and identity

A deployment operator imports a finite list of explicitly reviewed **exact fact digests** through `ReviewedOperatorImport`. There is no public route, environment discovery, implicit default, model probe conversion, or startup DDL. Qualification imports must also hash the exact supplied nonsecret artifact bytes. An empty review list rejects every import and provisioning operation. Actual measured evidence and operator review are external prerequisites: source-derived candidates and synthetic test receipts cannot be installed as actual qualification.

The retained `WorkloadIncarnation` has one opaque random 256-bit transport credential, a fixed engine identity, artifact, network and engine qualification references, and a bounded lifetime. Only its digest is stored. It identifies the engine, never a Human or budget. The provider secret remains in the original `ModelCredentialService` and is resolved by the platform only after a durable F dispatch claim. No supplier key is sent to the engine.

`QualifiedBinding` separates the provider instance, dataset tenant-model reference, fixed wire model, upstream provider model, original registry revision and credential generation. Current reviewed public readback and transform receipts are mandatory. Network qualification binds the exact engine incarnation and broker endpoint; transform qualification also binds the exact incarnation, processing configuration, wire and tenant-model mapping, model and dimensions.

## Finite setup

The public provisioning adapter allows only an explicit fresh instance with one embedding model and its selected public readback endpoints. It durably claims the exact incarnation/plan once before POST; uncertain outcomes can only be read back after that exact attempt, never repeated. Detail response credentials are compared only to the new workload token in memory and discarded. The detail body is never logged, stored, hashed, or returned. Tenant model lookup is `GET /api/v1/models?type=embedding`; selected upstream code can repair historical model metadata on this GET, so setup is restricted to the independently owned new incarnation.

`LocalWorkloadProvisioningTransport` is a concrete separate allowlist. It uses exact localhost HTTPS with ordinary hostname verification, no proxy, redirects, retries, or secret logging; finite deadlines and response sizes; and a current check after TLS immediately before send. Original rc2 transport routes are unchanged. A reviewed exact target/plan digest and the same current qualification are required.

## Budget and command consent

A retained operator ceiling is scoped to the acting Human, asset/generation, purpose, classification, binding, tariff, and finite request/byte/token/money/deadline bounds. The public offer displays the exact model name, registry/revision, credential generation, source names/hashes, query where applicable, classification, engine/provider destinations, currency and conservative rate, remaining upper bounds, and canonical offer digest.

An authenticated Human confirmation can only tighten this exact offer. Confirmation retains one immutable `OwnerConsent` and one stable original F `BudgetPolicy`; the policy approval refers to the independent operator ceiling, with no self-referential hash. The ceiling row serializes all consent allocations. Full allocated limits remain held; cancellation or unknown completion cannot reset or increase the ceiling. A repeated command key must preserve the request and exact confirmation. Creating a new policy UUID is not a budget reset.

Query consent binds the existing `live_command` actor, asset, generation, idempotency key, exact query and request digest. The command is saved before admission and must be claimed before dispatch. Document consent binds the committed, claimed `/2 process` command with its explicit key and request digest; the original processing journal then supplies the exact target, claim revision, attempt, fence and lease. No new workflow state machine or capture-key shortcut is introduced.

## Source envelopes and permanent ownership

Only the platform reads current authorized File bytes and derives envelopes. `rc2_manifest` supports an explicit bounded TXT/Markdown grammar derived from the selected source and retains the untouched original bytes alongside predicted transformations. Every candidate needs current measured transform and conservative token-bound receipts before admission. An observed engine request cannot create an envelope or qualification. Unknown grammar, changed/truncated inputs, cache omissions, undeclared title/body batches, dimensions, ordering, or limits fail closed.

Approved H adds one explicitly reviewed transform variant: the original four transform checks plus exactly
`policy:rc2-md-heading-paragraph-map/1`, `cl100k_asset_and_byte_bpe_verified`,
`general_512_zero_overlap_children_context_fixed`, and
`mapped_readback_and_embedding_envelopes_measured`. These checks require actual artifacts reviewed for
this exact incarnation, parser/model mapping and tokenizer state. Markdown media type and source-derived
predictions never activate the policy. The original transform receipt and exact comparator retain their
meaning.

Before dispatch, the trusted issuer derives each permitted mapping from current original File bytes,
compares its extraction and ordered model inputs with the qualified candidate, and retains it in the
immutable `SourceManifest` private `rc2-source-manifest/2` as `mapped_sources` entries containing
`source_id`, `file_id` and the complete `MarkdownSourceMapping`. The existing private exact `/1`
manifest serializes without that field and keeps its original hash shape. SQL checks the explicit H
receipt, original generation/File identity and bytes, complete permitted LF partition, extracted hash
and matching model envelope. `GQualifiedEvidence.fidelity` reads the exact original admission manifest
after all current producer checks; it never creates a declaration during readback or publication.
Revoked/stale/foreign transform refs, missing declarations and changed envelopes fail closed.

The permanent match key covers incarnation, fixed wire model, dimensions and exact canonical ordered input digest. It belongs to one admission/consent/internal lease for the entire retained history. Zero matches, ambiguity, a different command, and any attempted rebinding fail. Successful, unknown, cancelled, revoked and expired ownership is retained forever. Same-text commands in one incarnation therefore conflict; waiting or draining cannot establish a new origin. Fixed `source.txt`/`source.md` title inputs similarly restrict later ingestion of the same media type. A new incarnation requires independent provisioning and proof that the previous engine cannot use its identity.

The original F admission stores a unique internal accounting alias `gslot-<admission UUID>` and an internal lease. Neither is an engine credential or dataset model. The `/2 matcher` changes only this model field at the internal F codec boundary, preserving exact inputs/dimensions. The upstream uses the approved actual model; the engine response uses its fixed wire model. The dataset uses the separately verified tenant-model reference. External `/1 tokens` cannot select `/2 admissions`.

## Current checks, effects and history

Before reserve, dispatch, after TLS and before accepting or returning a response, the concrete issuer re-reads current Human actions, File bytes, asset/source/configuration, registry and credential owner/generation, both egress policies, operator ceiling, consent, reviewed qualifications, incarnation/binding, manifest and immutable parent. Producer ownership concerns credentials and command budget, not asset creation ownership. Independent publication checks its own current read/publish/File permissions and also rechecks the retained producer's current execution authority without creating a new spend.

F remains the sole reservation, dispatch, usage, completion and reconciliation ledger. One child claim permits at most one possible send. Unknown is not retryable. Late usage is retained without exposing rejected text. Completion requires the exact expected envelope set, one successful completion each. Current revoked or expired facts block cached replies, including empty retrieval results. Stable qualification, admission and child-lease deadlines also take the minimum of all exact required engine/network/model/transform/readback/tariff/source receipt expiries; repeated reads cannot extend them. SQL rejects an admission beyond any of those references. The existing conservative F deadline restriction remains: expired admission/parent windows do not become new historical dispatch authority.

Qualification material is stable across reads: issuance time comes from immutable consent, not current time. `GQualifiedEvidence` requires an explicitly selected consent for first issue and exact retained material for later reads. `GExecutionGuard` returns only the verified tenant-model reference after matching actual F admission/current proof and, where required, complete usage facts.

## Persistence and validation

`content_provider_workload_g.up/down.sql` is an **unregistered** proposal following the original F and content-live proposals. It introduces ten G fact tables, immutable facts/tombstones, unique identities, exact side links, serialized ceiling allocations, and deferred admission coverage. It only extends the original F admission profile predicate to `/2`; all original parent/source/budget/lease/dispatch/usage guards remain. Down takes exclusive locks, refuses retained G facts, and restores the exact original F function; no historical deletion or registered migration change is authorized by this file.

Isolated tests must cover real SQL compilation and rollback, direct illegal writes, exact canonical hashes, cumulative allocations, repeated/conflicting keys, immutable ownership, one dispatch/restart/unknown behavior, current authority revocation, actual platform readers with synthetic provider transport, and the finite public setup transport. These tests do not establish selected-engine runtime qualification, network topology, source fidelity, live credentials, real spend, retained TEST deployment or Human acceptance.


## Explicit current TEST security acceptance and first measurement — 2026-11-02

Human approved the reviewed, concrete TEST qualification/issuer/schema scope after the earlier
automatic approval rejection. This keeps the current rc2 and the existing F/G/H chain; it does not
resolve vulnerability findings or promote the dependency. `TestSecurityWaiver` is a finite,
operator-reviewed fact embedded identically in engine and network receipts, bound to exact engine
instance/artifact, Human, asset/generation and source/configuration digests. It retains the decision
and scan artifact hashes, accepted-by identity, OPEN count and expiry. The current approved list
contains 68 OPEN findings; the generic value validates a strict positive count, not a fixed test value.
Import still checks the exact approved fact digest and supplied artifact bytes. No HTTP/ENV/default
waiver input exists. Only `no_unresolved_security_gate`, `engine_only_broker`,
`no_secret_or_input_logs`, and `incarnation_isolated` may be explicitly accepted. The relevant
receipt removes accepted checks from its passed set and includes `test_security_waiver`; it never
claims that an accepted condition was measured true. All other qualification, TLS/identity, platform
credential ownership, source, egress, budget and one-send/unknown rules remain. Current issuer and
provisioning rechecks reject mixed, expired or foreign acceptance. Material carries the same scope
for publication audit. No-acceptance serialization preserves the original canonical shape.

A first model/transform execution may use explicit `operator_reviewed_pre_dispatch` receipts only
under this same scoped TEST acceptance. They are immutable declarations, not measurements. Model
checks retain exact credential/finite response requirements, declare expected dimensions and require
a source-verified conservative token bound. Transform checks declare the exact source-derived
batches, require untrimmed complete envelopes and actual fixed parser configuration. H retains
verified tokenizer/configuration prerequisites and declares its exact mapping as required rather
than already measured. Missing token-bound proof cannot be replaced by a low fixture usage.
Old `operator_reviewed_measurement` check sets retain their meaning unchanged.

Zero-model public provisioning/readback precedes these declarations. The same command-bound F/G
ledger commits the complete expected inputs and reservations before any send. Actual F decoding
checks model/dimensions/finite vectors/order/usage; success requires every exact envelope once.
Actual public chunk readback must then pass original H comparison before SourceValidation and
LiveCompletion exist. Publication still requires those real facts, current independent authority
and per-requirement original-source confirmation. A pre-dispatch receipt alone never completes or
publishes; it stays a declaration after actual measurement is recorded separately. The current
explicit workload remains two document requests plus one query, total at most three CNY minor units,
with the original conservative ceilings and no automatic replay or replenishment.

`content_test_security_waiver.up/down.sql` is one unregistered incremental transaction after the
four installed proposals. It adds no tables/grants and edits no installed migration. It permits the
closed optional acceptance field, validates scope at qualification/incarnation/ceiling/live receipt
insert, and adds closed first-measurement provenance guards. Its replacement of `g_guard_fact`
changes only provenance acceptance and the explicit H declaration predicate; all other original
guards remain. Down refuses any acceptance or pre-dispatch history, preserving facts; operational
rollback disables entry instead. Retained installation and actual execution evidence are separate.

## Successful document verification after execution deadlines

This extension distinguishes retained document evidence from current provider execution/replay.
Only a complete succeeded document envelope set may enter `document_evidence`. It rechecks the
original consent, immutable process/claim revision/attempt/fence, original unrevoked processing
qualification, permanent ownership and current pending/complete state. Revocation, cancellation,
changed source/configuration/model/credential/egress, or expired engine/network/model/transform/
readback/tariff/source qualifications still deny. Original budget, admission and lease rows are
neither extended nor replaced. Their elapsed execution deadlines cannot authorize another send.

The existing explicit VerifyProcess command may issue a new normal LiveQualification for that
read-only evidence scope. It retains the original consent and expired budget reference verbatim;
its deterministic expiry is the minimum of current binding, incarnation and exact required
qualification deadlines, including the existing TEST acceptance deadline. The old qualification
is preserved and checked for revocation. Repeated verification reuses the exact unrevoked current
material; an explicitly revoked equivalent qualification cannot be silently reissued. New query
or document execution continues to require its original unexpired independent consent and budget.

## Explicit retained-workload revalidation — approved 2026-11-03

[CR A–D](../docs/tasks/CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103.md) permits an append-only
`WorkloadRevalidation` for an already successful document workload in the same TEST generation.
It names the original incarnation, binding, document Admission and complete successful completion
set, exact actor/asset/source/configuration, seven old-to-new qualification references and finite
aggregate request/cost limits. Every new proof preserves original subject, check meaning, token
bounds and measured versus pre-dispatch provenance. The operator supplies approved digests and
artifact bytes through the existing internal import; no HTTP, ENV or automatic signer is added.
A window is at most 24 hours, cannot outlive any fresh proof, and cannot overlap another unrevoked
window for the same original incarnation. Reads validate the stored exact reference, never extend it.

Original engine identity/token, wire model, dataset/document, model/credential and all historical
facts retain their original canonical bytes. Optional exact `revalidation` on a query ceiling,
Admission and LiveQualification is omitted when absent, preserving old hashes. Without it the
original expiry rules remain. Successful-document metadata may select the one explicitly retained
current window, after rechecking the original processing parent and all completions. Once issued,
LiveQualification consumption uses its exact window reference. Original document sends and cached
execution responses remain expired; no document ceiling/admission may use this extension.

Query admission serializes on the original incarnation and examines every admission for the same
generation across all windows. Any prior additional admission, including unknown or expired, holds
its allocation. Actual successful document spend plus the new query policy must fit the original
aggregate cap; the new query ceiling allows one request. The current approved workload remains two
succeeded documents and at most one query, total CNY 0.03. No reset, reparse or fresh identity is a
budget workaround. Existing current authority, source, revocation and SQL side-fact guards remain.

`content_workload_revalidation.up/down.sql` is one unregistered increment adding only
`g_revalidation` and its related constraints/functions. SQL independently checks exact references,
seven proof semantics, complete document evidence, original processing state, immutable history,
overlap and aggregate query allocation. Down refuses retained window/reference facts. Operational
rollback disables the new entry while retaining its evidence. The scoped TEST security acceptance
remains explicit and OPEN; this extension does not pass the original dependency gate.
