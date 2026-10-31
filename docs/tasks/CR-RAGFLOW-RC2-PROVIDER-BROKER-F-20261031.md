# CR-RAGFLOW-RC2 F — content-purpose provider broker

STATUS: APPROVED F1–F3 for implementation and owned isolated validation (Human, 2026-10-31).
This approval is not an issued budget, credential grant, target migration, live execution or
dependency admission. The bounded rollout separation below remains in force.
BRANCH: `codex/workorder-publish-20261031`.
OWNER: [extended qualification](WORKORDER-EXTENDED-QUALIFICATION-20261031.md).

## Purpose and approved work retained

Complete the model-evidence boundary needed by the already approved
[rc2 A–E and D1](CR-RAGFLOW-RC2-ADMISSION-20261031.md), for the same work-order knowledge
asset and Business/Agent path. A–E can retain exact references and durable engine operations;
they cannot manufacture an authoritative model qualification, budget or egress receipt.
F authorizes one bounded platform-owned embedding broker and independent content-purpose
accounting. It is not a general model gateway, new Agent feature, Analyst turn or K06 scope.

Keep the original provider profiles, credential ownership, existing publications, frozen
Business/Agent versions and successful test instances unchanged. Keep RAGFlow candidate status,
the old `ragflow0272.pending_admission.v1` profile and v0.27.2 codec unchanged. LiteLLM has its
[own proposed qualification](CR-LITELLM-QUALIFICATION-20261031.md); F neither depends on an
unadmitted LiteLLM installation nor passes aggregate GATE-DEP-01.

## CONFLICT REPORT: exact missing authority

Sources follow AGENTS and the baseline Source-of-Truth order. The material boundaries are:

| Current source | Current fact | Why A–E references alone cannot close it |
| --- | --- | --- |
| Architecture baseline, Models and data egress; `contracts/agent-runtime-test.v2.md`; `provider_execution/domain.py` and `migrations/platform/0073_agent_intent_real_provider.up.sql` | Provider admission and source guards have closed modeling/intent profiles and `connection_test`, `analyst_job`, `agent_intent` source kinds | A content generation is none of these sources. Reusing a UUID, widening an enum or inserting a synthetic source would bypass its source-specific authorization and budget proof |
| Access Control baseline; `contracts/model-credentials.v1.md`; `model_credentials/service.py::use_binding/resolve_for_use`; `model_credentials/authority.py` | A current enabled Human must be the credential owner and independently hold exact registry read and credential read/use authority | An engine principal, another reader or a stored generation owner is not authority to borrow that Human's credential |
| `provider_execution/transport.py::_probe_dashscope` | The bounded connection test sends `ping`, checks the returned vector shape, and returns probe accounting with fixed cost and fallback token count | A passed probe is not the actual content batch, vector-dimension receipt, measured usage or reserved knowledge budget |
| `contracts/content-admission.v1.md`; `capability/egress.py::decide_test` | Exact source/model/egress metadata resolves; a pure tightening decision requires actual classification and destination facts | Merely storing a policy ID does not authorize source text/query movement or constrain an engine's own outbound sockets |
| `contracts/content-live-processing.v1.md`; `content/live_domain.py::LiveModelBinding` | A–E expects independently trusted credential/qualification/budget/egress references; its default source is unavailable | Constructing these references or seeing engine DONE does not issue those receipts |

The exact current constraints are intentional, not defects to relax. Stop the real embedding
path until F is implemented, qualified and separately approved for concrete retained activation. Do not turn fixture evidence into live
receipts, alter the original provider ledger, or configure the remote provider Key in RAGFlow.

## Public rc2 source evidence and unproven compatibility

Read-only inspection used selected commit
[`ac29b4b29928ca65d3efca19b6cfae3f86069b81`](https://github.com/infiniflow/ragflow/tree/ac29b4b29928ca65d3efca19b6cfae3f86069b81).
Its [Go OpenAI driver](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/entity/models/openai.go)
`Embed` builds a POST from the configured endpoint, model, text array and optional dimensions,
and sends a Bearer value from its API configuration. It records response usage. The
[OpenAI-compatible driver](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/entity/models/openai_api_compatible.go)
uses the [VLLM implementation](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/entity/models/vllm.go)
and accepts a base-URL map. That driver permits empty API Keys and uses the scheme-safe HTTP
client; the broker must independently reject missing lease authentication and enforce the exact
network/destination boundary. These observations make a bounded broker protocol a candidate;
they do not prove its public provisioning route, workload identity,
SSRF allowlist, network isolation, request retry behavior or runtime compatibility.

Source readback SHA-256: `openai.go`
`9a8edac6935571d72c4d957aa2be39d94b067abd896ba4b02d6a5ad71a84f758`;
`openai_api_compatible.go`
`ab948b247999fa9bd17ad77d3354e2e8a5c31181dd64c73b4115f3af6334966b`; `vllm.go`
`45f901bbb8171e82077c81f28caa8692bed5b40e6ecd11b5bd4f688b40796d4e`.
No source was executed, image installed, model configuration read from a live engine or Key
read during this research. Deprecated Python paths were absent at this commit and were not
used as rc2 evidence.

Before real composition, prove with synthetic public-API tests that a dedicated engine model
handle can bind only the exact broker endpoint and finite workload lease. A tenant-wide default
provider, a returned model name, or a separate successful platform Key test cannot prove that
binding. Qualification must prove a distinct handle/lease for each ingest or retrieve command;
changing a token on one shared model handle is forbidden because concurrent jobs could borrow each other's
lease. If supported public configuration cannot isolate the handle and distinguish concurrent
index/query work, keep composition unavailable; do not patch upstream, use private tables,
reuse a shared secret or widen this CR by inference.

## F1 — bounded protocol and current authority

Add a separate closed content-provider contract, proposed profile
`content-embedding-broker/1`, with only two purposes: `document_embedding` and
`query_embedding`. Do not add these to the existing platform/Agent task pools or change the
three original provider source kinds. No reranker, chat, tools, completions, OCR, enrichment,
web fetching, provider discovery, automatic model selection or fallback is included.

The command owner is the authenticated Human whose current permission starts the exact ingest
or retrieve operation. That same Human must remain enabled and be the current credential owner,
with original registry/credential read/use checks. Ingest additionally intersects current asset
read/ingest authority and source File read authority. Query additionally intersects D1 retrieve, exact generation,
source/File access and the command owner's current model authority. A reader without their own
eligible credential cannot borrow the indexer's credential or cause a model call by replaying a
publication. Broader delegated/shared-credential use needs a separate CR.

Before any engine job can obtain a lease, a trusted platform command must commit an exact
content-purpose admission. It binds actor, asset/revision, generation/configuration/source hashes,
processing target/attempt/fence OR exact retrieve command, registry revision/model/dimensions,
credential generation, provider protocol/endpoint/destination, engine artifact/model handle,
network-policy proof, current policy references, tariff and finite budget. It grants no authority
by itself: every reserve, dispatch, completion exposure and cached-result read repeats current
checks under the existing security latch. This includes a zero-hit retrieval and every cached
query result: D1 retrieve, source/File, credential owner/use and current egress still apply.
No browser body, engine request, arbitrary file, environment flag or fixture issuer may create admission or increase its limits.

Keep the provider Key exclusively in the existing platform credential store. Only the trusted
broker execution service may call `ModelCredentialService.resolve_for_use`, after a committed
independent content-provider reservation and fresh owner/revision/generation/use checks. Do not
store the Key in engine settings, workload tokens, logs, trace payloads, command receipts or Git.
Existing encrypted-store/master-key separation stays intact; F does not create or replace keys.

The engine gets only a cryptographically random opaque broker lease credential. Store its digest
for verification, never plaintext in platform receipts/logs. Its scope is one immutable admission,
command/attempt/fence, purpose, exact engine instance/model handle, bounded lifetime and request
envelope. Possession is transport authentication, not a Human identity or permission grant.
A lease cannot mint another lease, select another destination/model, create an admission or add
budget. The platform, not engine input, supplies all authority fields.

Expose only the owned broker's embeddings endpoint. Accept strict bounded JSON with the exact
opaque model handle, a nonempty bounded array of strings and the admitted dimensions when the
pinned connector sends them. The following proposed hard ceilings close the initial isolated
profile; an exact provider qualification/admission may only tighten them. They are limits, not evidence of provider support.

| Envelope | Hard ceiling |
| --- | --- |
| Encoded request body / aggregate UTF-8 input | 65,536 / 32,768 bytes |
| Document input batch / one string | 16 strings / 8,192 UTF-8 bytes |
| Query input | One string; 500 Unicode characters and 2,000 UTF-8 bytes |
| Response body | 4,194,304 bytes |
| Dimensions | Exact admitted value, integer 1–65,536; never caller-selected |
| One network deadline / lease lifetime | 30 seconds / 300 seconds, also bounded by parent lease and admission expiry |
| Distinct requests per admission | 100 maximum, subject to a separately approved lower actual envelope |
| Money and token reservation | Required positive finite exact admission values; no default budget or fabricated tokenizer estimate |

Reject a combination whose bounded response or input cannot fit; do not truncate it. Token and
money bounds require a qualified provider-specific conservative estimator before real dispatch.
Missing limits deny. Any increase in these hard ceilings requires a reviewed contract change.
Reject duplicate/unknown keys, caller endpoints/Keys, unsupported encoding, nonfinite numbers,
foreign handles and all other routes. Any model-list/probe route needed by public configuration
must be separately specified as a bounded local synthetic metadata operation with zero upstream
calls; the broker is not an OpenAI API passthrough.

The broker resolves the handle to the admitted upstream model and exact TLS destination. Reuse
qualified pinned-TLS/DNS/deadline protection from provider execution; no redirects, ambient proxy,
credential forwarding or retries. Reuse does not turn the probe transport into a knowledge
transport: validate an actual embedding response, every index/count/dimension and finite vector,
provider request ID when available, exact usage and tariff-derived spend. Missing/contradictory
usage or dimensions cannot issue successful qualification or fabricated zero-cost evidence.

## F2 — source envelope, budget and immutable accounting

Introduce a content-owned policy/admission and accounting seam. Its authority is the explicit
reviewed content-purpose approval intersected with existing current permissions, not a new
implicit role, administration inheritance or engine-supplied policy. No grants are proposed.
Its policies must specify independently classified source/query data, exact destination/locality,
retention and the allowed processing purpose. The engine hop and provider hop need their own
movement decisions. Reuse the tightening-only egress evaluator over authoritative facts, with
mandatory platform constraints and any applicable Business/deployment constraints. No default
`Public` classification and no dropping a stricter applicable scope.

For document embedding, the lease's data envelope is only text deterministically derived from
the explicitly approved files at their verified hashes, including precisely declared parser/title
transformations. For query embedding it is the accepted exact query and declared transformation.
A body hash alone proves identity, not that its contents belong to those sources. Qualification
must demonstrate the source-to-request check or an equally enforceable exact manifest before
real egress. Reject unrelated documents, inserted instructions, unapproved enrichment and foreign
query text. If the pinned public API cannot supply enough facts for this check, retain the blocker;
do not approve arbitrary payloads merely because the request came from the engine network.

Proposed additive tables belong in a new, separately reviewed **unregistered schema proposal**;
do not allocate a formal migration number now or amend 0062/0073/0079:

| Fact | Minimum enforced correlation |
| --- | --- |
| Content provider policy/admission | Exact current references, owner/purpose, source envelope, tariff/currency, per-request and aggregate money/input/request limits, DB-time expiry and approval provenance |
| Lease and revocation | Admission, command/attempt/fence, exact engine/model handle, token digest, issued/expires, separately retained revocation |
| Request reservation | Lease, canonical request digest, exact source envelope proof, ordinal, maximum cost/input allocation and current policy hashes; unique `(lease, request_digest)` |
| Dispatch claim | One successful committed claim per reservation; only its fresh inserter may perform one upstream request |
| Usage/completion | Immutable response digest, measured usage/dimension/count, accepted or rejected output status, tariff-derived cost, current recheck and causal trace; no plaintext input/Key |
| Response snapshot/reconciliation | Bounded source-derived vector response protected by exact owner/source authority for same-request readback; separate immutable unknown/reconciled facts |

All cross-reference checks, source matching, budget locks and unique keys apply in PostgreSQL,
not just Python. Use the original processing journal as parent; do not create a second processing
state machine. The new ledger accounts for child model effects, not engine parsing/publication
state. A–E's separate `migrations/proposals/0079_content_live_rc2.*` remains solely its reviewed
live receipts/commands; no content budget is inferred from its placeholder references.

Lock the admission budget during reservation, bound both maximum money and attempts/bytes/tokens,
and count in-flight/unknown reservations against the ceiling. An acknowledged usage record may
settle a known request at the immutable tariff, but unknown usage cannot be refunded or recorded as
zero. If a qualified protocol cannot conservatively bound cost before send or account afterward,
no real dispatch is available. A usage response is provider-reported evidence, not a billing invoice;
store that distinction and reconcile any later invoice discrepancy without rewriting prior facts.

## F3 — replay, cancellation and restart semantics

These are proposed child-ledger outcomes; the original content journal states stay unchanged.

| Observable stage | Permitted next step | Budget/effect invariant |
| --- | --- | --- |
| No committed admission/reservation | Deny | No secret resolution or socket |
| Reserved, no dispatch claim | One current claimant may commit dispatch; cancellation may close as verified not dispatched | Release only when transactionally proven no claimant can dispatch afterward |
| Committed dispatch claim | Fresh successful inserter sends at most once | Every other process is read-only; process loss before/after send is unknown |
| Known valid response and current authority | Commit measured usage/completion and protected response, then return it | One settled effect; identical replay may return the saved response after current checks |
| Provider response received but authority revoked or evidence changed | Retain accounting and rejection; withhold output | Do not pretend revocation undid an in-flight send |
| Timeout, lost response, crash, malformed response, incomplete usage | Retain pending verification/unknown | No automatic retry or released reservation; errors are not proof of no effect |
| Cancel/lease expiry after dispatch claim | Revoke further use; retain unknown or exact known accounting | No resend or assumed refund; late output cannot silently complete cancelled work |
| Restart | Reconstruct exact facts and perform read-only reconciliation | Never scan/revive historical engine work or create replacement claims |

Engine libraries, task workers and clients may repeat HTTP requests. The broker's durable key
coalesces an identical canonical request within its exact lease and purpose, without a second
provider send. A different body requires a fresh independently bounded reservation in the same
approved envelope; changing input cannot evade the cap. A successful cached vector response is
returned only under current authority. An unknown request gets a finite unresolved response,
never a cached success or a new provider call. Canonicalization and duplicate-text semantics
must be fixed in the contract and concurrency-tested, not inferred from SDK retry behavior.

Keep the narrow race statement explicit: checking revocation and writing a remote socket cannot
be globally atomic. Recheck immediately before send, prevent later sends and forbid applying a
late response after revocation. Retain exact accounting even when output is no longer readable.

## Network enforcement and local boundaries

A model name or configured base URL does not prevent bypass. Before any real engine work, prove
that the exact engine process/container can reach only required owned engine peers and the exact
broker endpoint; it cannot reach providers, host services, other tenants, metadata services or
arbitrary DNS/IP/proxy paths. No host networking, privileged mode, Docker socket or host secret
mount. Disable remote parser/model-asset downloads, telemetry and optional enrichment in this
bounded profile. Prove direct-IP, IPv6, redirect, proxy and DNS rebinding attempts fail closed.
The broker alone has a narrowly qualified provider route and separate platform authority.

Keep all user-facing/host test URLs on localhost and preserve existing ownership checks. This
proposal does not revive the rejected DSH internal-address exception or change paused DSH suites.
Engine peer communication requires an exact owned internal network/service map; never assume a
container's localhost reaches the host. Document that map, certificate trust, ports and denial
rules before testing. If supported rc2 SSRF protections cannot permit the exact broker endpoint
without broadly disabling protection, stop for a concrete deployment design; do not switch off
SSRF/TLS validation or silently add an address exception.

## Requested approval, validation and rollout boundary

Human approved **F1–F3 together** on 2026-10-31, limited to the closed contract/owning baseline updates,
platform implementation behind default-unavailable composition, separate unregistered schema
proposal and strictly owned isolated qualification. New runtime routes are internal broker routes,
not generic public policy/budget administration. No new dependency, provider-profile rewrite,
account grant, actual Key provisioning, retained TEST schema application, engine configuration
change or real provider spend is included in this implementation approval.

Before retained TEST activation, present the actual implementation hashes; reviewed proposed SQL
and empty-only down; exact backup/restore plan; runtime/network map and certificate trust; exact
Human owner/model revision/credential generation; source/query classification and content envelope;
provider/destination/tariff; numerical total/per-request budget, request/input limits and expiry.
The Human must approve that concrete bounded live envelope. Do not read a secret to prepare it.
A missing external condition stays unavailable while independent qualification continues.

Required isolated tests, preserving all existing assertions:

1. Pure validation/current authority: default deny, wrong owner/disabled identity, registry/Key
   revision change/revocation, absent grants, foreign asset/File/query/fence, expired policy/lease,
   fixture issuer rejection, forged source proof and forbidden routes/payloads.
2. Real owned PostgreSQL: cross-source guards, immutable rows, budget/ordinal contention, one
   dispatch under concurrent identical input, rollback-before-send, commit failure, restart,
   unknown budget retained, cancellation races and empty-only down refusing every retained fact.
3. Synthetic HTTP fault server: known embedding bytes/usage, bad counts/indexes/dimensions/NaN,
   oversize/errors, missing usage, duplicate request, lost request/response, timeout, process loss
   at each boundary and current revocation after a response. Assert provider call counts exactly.
4. Exact candidate engine in a separately qualified owned environment: supported public model
   configuration, source-to-request trace, document/query separation, no fallback/enrichment,
   no direct egress, no credential leaks, every model call accounted for and no unexplained call.
   This step waits for the existing candidate security/operations gates; it is not permission
   to execute an image while applicable Critical/High findings remain unresolved.
5. Only after a separately approved live envelope: measured actual embedding usage/dimensions,
   correct Chinese source retrieval, source and model revocation, same-path formal publication
   and Agent binding through A–E/D1, then affected browser/Human verification. A successful
   embedding call alone is not knowledge publication or GATE-DEP-01 completion.

Rollback disables new broker/issuer composition and revokes its leases without resending work.
Keep all accounting, unknowns, publications and original provider/processing history. Proposal
down is empty-only and must refuse retained evidence atomically. No deletion to make down pass;
no target migration runner changes until the separately reviewed target operation is approved.

## Affected files and evidence to update after approval

Expected seams: new content-provider domain/contract/repository/transport modules; narrow trusted
composition in API entry; A–E live evidence source/completion validator; dedicated owned tests;
new SQL under `migrations/proposals/`; owning Architecture/Access/Domain records for the exact
new authority and child ledger. Keep ModelCredentialService semantics and original provider
profiles/SQL unchanged. Security-sensitive shared transport reuse requires its original regression
suite, not only new positive cases. No public UI or permission catalog change is requested.

Alternatives: continue platform-local published-source answers with no engine/provider use
(the current bounded release behavior), or stop at A–E's unavailable live ports. Directly placing
a provider Key in RAGFlow cannot provide the stated current authority, accounting and no-bypass
proof and is not recommended. If a supported broker path cannot meet the source/lease boundary,
return a further precise conflict instead of substituting the direct-Key path.

Pre-implementation document validation on 2026-10-31: `python3 tools/validate_baseline.py` and
`git diff --check` PASS. Independent review clarified per-command leases, current zero-hit/cache
authority and finite protocol bounds. At that point implementation, SQL, network, engine, provider,
browser and operational checks had not run. The isolated implementation results below supersede
that historical test status only; they do not establish retained or real-engine activation.

## Implementation start and protected state — 2026-10-31

Approval is also recorded in WORKORDER-EXTENDED-QUALIFICATION-20261031.md. Start gate read
AGENTS, baseline README/Architecture/Domain/Execution/Product/DoD, CONTEXT, Project Status,
active record and A–E/D1 contracts. Existing shared-tree modified and untracked files are
protected. This slice owns only new content_provider modules/tests, its unregistered SQL
proposal, this record/contract and the owning baseline notes. No registered migration, old
provider source/profile, live environment, secret, account permission or browser is changed.

A–E preliminary qualification references a current independent BudgetPolicy, never a reservation
or completed provider effect. Document admission follows the original processing claim and binds
its real target/attempt/fence; query admission binds its preallocated accepted command ID in the
same transaction. Each uses a separately proven command-specific engine handle/binding. No
shared-handle token swapping is permitted. Source/current ports and actual deployment stay
default-unavailable until their independent evidence exists.

## Selected rc2 public query incompatibility — confirmed, not waived

The selected public source at `ac29b4b29928ca65d3efca19b6cfae3f86069b81`
[`SearchDatasetsRequest`](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset_types.go)
(lines 41–68) has no per-query embedding handle, lease or supplied-vector field. Its
[`dataset/search.go`](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset/search.go)
(lines 278–283) resolves the model from the first dataset's fixed `EmbdID`. Therefore the current
public query path cannot meet F's command-exclusive handle/lease constraint without changing a
shared dataset/model binding. Shared token rotation remains forbidden. The concrete A–E broker
guard reports query unsupported; F's independent broker tests do not make rc2 query deployable.
No private table, undocumented endpoint, upstream patch, pin change or direct-Key fallback is used.
The public search source also logs the original query at Info; actual log minimization/retention
qualification remains outstanding before any non-synthetic input.

Read-only official-source hashes: `dataset_types.go`
`416324ec671d8f4149b0dbe37291f507d226ba4f32b1b16b30c498376632acaa`;
`dataset/search.go` `c8e43e4ac5579399450f67eb4869a6e81ba18da8cb77673e469f7d3140111b81`;
`handler/dataset.go` `6d76fddc2e8b7a167d1d838710b805969ae522af433ca7d40a334663e7884057`.
Evidence stays in ignored local files. A new concrete protocol/deployment choice requires its
own review; this finding is not permission to relax F or declare a dependency gate passed.


## Isolated implementation and verification — 2026-10-31

Outcome: **PASS_WITH_LIMITATIONS for F's independent implementation and isolated validation**.
This is not RAGFlow integration, live qualification, dependency admission or completion of the
overall work-order/knowledge acceptance. No target schema, running service, actual credential,
engine configuration, model spend or browser session was changed by this slice.

The closed [broker contract](../../contracts/content-provider-broker.v1.md) is implemented in
`apps/api/agent_platform_api/content_provider/`: strict domain/envelope codec, trusted ports,
current owner/credential authority, durable service/repository, bounded direct TLS transport and
an optional internal HTTP app. The ordinary API does not mount this app. Missing trusted ports
fail closed. `migrations/proposals/content_provider_broker_f.up.sql` and `.down.sql` remain
unnumbered and unregistered; the 74 formal migrations and original provider ledgers are unchanged.
The proposal owns eight immutable child-ledger tables, applies original source/command/claim
parents, and uses identity-only existing content Outbox events. It never stores the input text
or Key. Empty-only down refuses any retained fact.

Final guards include exact full-batch completion, no second dispatch after uncertain commit or
unknown response, cancellation with late measured reconciliation, finite concurrent budgets,
TLS-complete/current-authority checking before HTTP bytes, and response rejection if raw or
JSON-escaped provider Key material would enter usage/completion evidence. Document admission,
lease, reserve, dispatch and accepted completion are bounded by the exact original immutable
processing claim's non-null, unexpired `lease_until`. The original processing state machine is
not rewritten.

| Verification | Actual result and scope |
| --- | --- |
| Final offline suite | 101 PASS: 60 broker, 19 synthetic transport, 14 original provider-destination and 8 original provider-egress cases; no real provider I/O |
| Final complete owned PostgreSQL suite before secret-echo hardening | 20 PASS in a fresh disposable owned database, including original parent-lease negative cases, actual SQL guards, concurrent one-dispatch and empty-only down |
| Affected PostgreSQL paths after secret-echo hardening | 3 PASS: repeated original success/replay case plus raw and escaped Key-echo cases; combined with the prior 20 this is **22 different scenarios**, not 23 |
| Ruff | PASS for nine broker modules and three test files |
| Strict mypy | PASS for all 12 files using `--strict --follow-imports=silent` |
| Baseline validator and diff whitespace | PASS after the implementation and documentation update |
| Independent review | Full-envelope, TLS/current-check and original-parent-lease findings repaired; reviewed final source has no remaining findings in those seams |

The initial PostgreSQL attempts exposed a PL/pgSQL variable ambiguity and an application-level
negative test that had not reached its intended SQL guard. Both were corrected; the latter now
uses a direct SQL insertion and preserves the database assertion. Those earlier failures remain
in the ignored evidence; they are not relabeled as passes. Each passing integration run locked
its source hashes, used fresh owned resources and removed only those resources after completion.

Private generated evidence is excluded from Git. Relative evidence names under the task's ignored
`workorder-expanded-validation-20261031` directory are
`content-provider-offline-secret-final.{log,xml}`,
`s1-content-provider-f-parent-lease-integration.{log,xml}` and
`s1-content-provider-f-secret-echo-integration.{log,xml}`. Proposal SHA-256:

- Up: `58f2ff591e7fba22e541bdb00b4e608cc4ee1a9c8d3f3c4c7513ccac250c4e27`.
- Down: `dc5765a2120bf91e064325bb70e7dc62e7ddaa1e1f059aadf75fb2f68c8f2c2c`.

### Remaining activation limits

1. The public rc2 query protocol incompatibility above remains. A–E's concrete broker guard
   explicitly reports query unsupported. An existing dataset reference and the upstream wire
   model name are not automatically the same handle: actual engine binding evidence must prove
   public resolution to the command-exclusive model. No shared-model token substitution or
   zero-vector-weight workaround is permitted.
2. The production two-stage issuer is still absent. A–E preliminary qualification needs a
   current independent budget policy and source/model/network evidence before the processing
   claim; the broker's trusted `admit` seam persists policy/admission after an exact parent
   exists. The current A–E adapter only reads an already admitted context and compares exact
   references. It does not build the pre-qualification evidence, mint authority or configure an
   actual issuer. Explicit synthetic guards in isolated tests prove logic only.
3. `completed` rechecks the current unexpired admission. A historically successful effect is
   therefore not exposed as a current completion after that deadline; current A–E completion
   must fit the original claim window. A future read-only historical-accounting view requires
   separately defined semantics and cannot renew dispatch. Late measured accounting remains
   retainable as rejected/reconciliation evidence.
4. Public engine provisioning, per-command document binding, source-to-request derivation,
   engine-to-broker-only network enforcement, real certificate/DNS/SSRF configuration, query-log
   minimization, actual current policy/credential/egress issuer, qualified supplier tariff and
   real measured usage are **NOT RUN**. No real engine/provider fault or operational restart
   qualification, retained migration/rollback, browser test or Human live acceptance is claimed.
5. The response dialect is a strict OpenAI-compatible subset. Unsupported vendor payloads
   reject. Successful and unknown reservations retain their conservative full allocation;
   successful unused maxima are not refunded. These are explicit initial limits.

Local checkpoint staging/commit and any further activation belong to the parent task. This slice
has neither staged nor committed its files. The next ready work is a concrete protocol/issuer/
network decision addressing these limits, followed by separately approved retained activation;
there is no automatic next phase.
