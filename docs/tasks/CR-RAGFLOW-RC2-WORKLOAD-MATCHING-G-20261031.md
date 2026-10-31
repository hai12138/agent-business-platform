# CR-RAGFLOW-RC2 G — workload matching and real publication evidence

STATUS: APPROVED G1–G3 on 2026-11-01: “批准 G1–G3，先实现和隔离验证”.
Code/contracts, unregistered proposal SQL and owned isolated validation are authorized.
Retained TEST SQL, issued budgets, real provider spend and dependency admission remain separate.
BRANCH: `codex/workorder-publish-20261031`.
OWNER: [extended qualification](WORKORDER-EXTENDED-QUALIFICATION-20261031.md).
SCOPE: only the following extension to [F1–F3](CR-RAGFLOW-RC2-PROVIDER-BROKER-F-20261031.md)
and [A–E/D1](CR-RAGFLOW-RC2-ADMISSION-20261031.md). Keep rc2 source
`ac29b4b29928ca65d3efca19b6cfae3f86069b81`, image pins and candidate status unchanged.

## Approved decision — G1–G3 implementation and owned isolated validation

**Conflict.** F requires a separate model handle/lease per query. rc2 retrieval instead resolves
its embedding model from the dataset and has no public per-query handle. The concrete adapter
therefore correctly keeps query execution unavailable. Also, live publications currently expose
empty coverage, so successful engine execution alone cannot satisfy the existing Business
knowledge requirements. Empty issuer/validator ports cannot close these gaps. The isolation,
approval/evidence facts and confirmation DTO changes below need approval; compatible source is
not authority to change a frozen contract.

**G1 — workload identity and permanent request ownership.** Add the independent
`content-embedding-broker/2` profile; retain `/1` and its historical semantics. A random opaque
workload credential authenticates one qualified engine incarnation and fixed broker endpoint,
never a Human or a budget. Provider Keys stay in the platform credential store. Record the
**dataset tenant-model reference**, provider instance and **wire model name** separately in an
immutable qualified binding. Before engine dispatch, commit the exact claimed Human command,
F admission and complete source-derived ordered embedding envelopes. Match authenticated
incarnation + fixed wire model + admitted dimensions + exact ordered UTF-8 input against these
durable envelopes: zero or multiple matches deny; never choose between Humans or identical
concurrent text. Keep F's strict POST `/v1/embeddings` shape, ceilings, current credential owner,
source/File, classification, egress, budget, parent lease, reservation and completion rules.

Each match key permanently belongs to one command in that incarnation, including after success,
unknown, cancellation and expiry. A new command cannot reuse it: a delayed old successful request
is indistinguishable from a new request. Same-command cached reads require current original
authority; unknown requests are never resent. The initial scope therefore rejects new commands
with an already-owned envelope. A future new incarnation must prove the old engine cannot obtain
its identity; waiting, drain observation or changing a token on a shared handle is insufficient.
G does not require that rotation mechanism. Reading the original command receipt remains possible.

**G2 — concrete trusted evidence, with no invented authority.** Implement the finite public
provisioning/readback adapter, workload verifier, deterministic source manifest and stable policy
reader/issuer. Use one reviewed BudgetPolicy both before qualification and after claim. Its
immutable approval has two parts: an explicitly approved finite operator ceiling, then the
current owner Human's confirmation for one exact command within that ceiling, only tightening
it. Bind actor/key/trace, model/credential generation, purpose, classification/destinations,
tariff, money/token/request bounds and expiry. This proposes that narrow command-spend consent
under existing ingest/retrieve + File/model/credential owner/read/use + egress checks; no global
budget creation, increase, delegation or automatic grant. G approval issues no actual budget.
Reuse current ContentService/File, configured generation, ModelGovernance, ModelCredentialService
and classified Egress decisions plus F accounting. Probe success is connectivity only, not actual
content usage/dimensions/cost; Analyst eligibility is unrelated. Qualify initial bounded
TXT/Markdown transforms and batch boundaries before engine/provider I/O; derive query input from
the committed exact query. Unknown transforms, extra requests or missing facts deny with zero
provider dispatch. Never observe an engine body and retroactively authorize it.

**G3 — real validation and explicit coverage confirmation.** Persist a report based on exact
source bytes, generation/attempt/fence, public chunk readback, existing `validate_exact_text`,
actual F completions and immutable engine mapping. Resolve selected requirements from the current
readable Business revision; never hardcode or copy the legacy coverage descriptions. Display
requirement IDs/descriptions with exact source quotes, source hashes and byte ranges. Automation
proves fidelity; the Human explicitly confirms each requirement's coverage against that source.
A versioned prepare command persists the report. Publish must name its ID/digest and exact
requirement/quote confirmations. Recheck current source, generation, Business requirements,
validation and D1 publish authority, then atomically persist Human acceptance and publication.
Project coverage only from this immutable accepted report; the browser cannot issue validation.

**Same path.** Save a new revision of the same knowledge asset (revision 2 already has a legacy
release), then update only the relevant binding in the same Business draft → freeze → TEST
publication → new version of the same Agent. Preserve prior releases, completed work orders and
passed checks. Separately prove real D1 engine retrieval and the Agent's original-source answer
from the new formal publication. The current Agent knowledge-answer path reads local source
and calls neither RAGFlow nor an answer model: G does not add live Agent RAG or conflate those executions. No PROD,
upstream patch, private engine-table write, pin change, real Key spend or retained SQL activation.

## Selected-commit evidence and what remains unproven

| Official source | Verified feasibility; qualification still required |
| --- | --- |
| [Search DTO](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset_types.go), [dataset search](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/dataset/search.go), [retrieval](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/nlp/retrieval.go) | `SearchDatasetsRequest` has no per-query model/credential; the dataset `EmbdID` selects its embedding model. Vector weight zero does not prove no model call. |
| [Model factory](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/model_factory.go) | `resolveModel`/`resolveTenantModel` distinguish tenant model ID from model name, instance API Key and endpoint. A returned name/ID alone is not binding proof. |
| [Router](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/router/router.go), [provider handler](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/handler/providers.go), [model service](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/service/model_service.go) | Authenticated public provider-instance creation accepts `instance_name`, `api_key`, `base_url`, explicit `model_info`; instance/model readback exists. Qualify one explicit model through this finite operator path, without discovery/private writes. Source availability does not prove absent setup probes or successful runtime binding. |
| [OpenAI-compatible](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/entity/models/openai_api_compatible.go), [VLLM Embed](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/entity/models/vllm.go) | Inherited embedding sends configured model, ordered input, optional dimensions and configured Bearer to its endpoint. It permits empty Keys; the broker must reject missing authentication. No per-command nonce is supplied. |
| [HTTP transport](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/common/http.go), dataset search above | Provider logging/environment proxy behavior needs qualification; search logs the query at Info. Verify effective logging/retention and network policy. A debug flag or configured URL alone proves neither no retention nor no bypass. |

The provisioner is an operator-controlled allowlist separate from ordinary content HTTP. Only
the workload credential enters the engine. Actual qualification must prove engine/provider
network separation, allowed broker reachability, denial of alternate destinations, current
incarnation isolation, effective config/readback and logs without secrets or prohibited payloads.
If setup requires an additional metadata endpoint, specify a bounded local zero-provider-call
operation before use; no generic OpenAI proxy or automatic discovery is authorized. These are
implementation/qualification deliverables, not passed checks or new placeholder ports.

## Precise contract differences after approval

| Surface | Additive scope |
| --- | --- |
| `content-provider-broker.v1.md`; `content_provider/*` | New `/2` types for incarnation, tenant-ref/wire-model binding, predeclared envelope ownership/tombstones, stable operator ceiling and owner command consent. Reuse F accounting/unknown behavior; preserve `/1` and original provider source enums. |
| `knowledge-engine.rc2.v1.md`; `knowledge_engine/rc2_*` | Separate finite public provisioning/readback adapter; qualified binding supplies the dataset tenant-model ref. Existing runtime operation allowlist remains closed; no v0.27.2 codec, reranker or chat. |
| `content-live-processing.v1.md`; `content/live_*` | Concrete issuer/validation readers backed by persisted current facts, deterministic TXT/Markdown manifests, actual completions and accepted coverage. Enable queries only with qualified `/2` composition; missing evidence stays unavailable. |
| `content-live-http.v1.md`; live HTTP/DTO/UI | Explicit `content-live/2` routes/DTO alongside `/1`. `prepare_publication` selects generation/revision, Business revision and requirement IDs; actor-bound receipt returns the durable report. `publish` requires report ID/digest and exact per-requirement source-quote confirmations. Owner budget consent displays exact preapproved ceiling and requested tightening, no credentials. Retain committed command → 202 → GET recovery and unknown locks. Extend existing knowledge panel/confirmation, no navigation redesign. |
| `content_publication_reads.py`; `content_repository.py`; readiness consumers | Project accepted immutable requirement descriptions as existing coverage, after origin/source validation. Do not edit old coverage or bypass readiness. |
| New unregistered `migrations/proposals/` draft | Immutable incarnation/binding, approval, envelope ownership and report/acceptance facts, exact-context foreign keys, unique match ownership, payload-column guards and parent/fence checks. Reuse 0053/F/D1 journals, not a new processing state machine. Formal 74-entry inventory unchanged pending separate registration/TEST SQL review. |

This approval authorizes the described additive contract/schema proposals and baseline facts. Update listed contracts
and relevant Architecture/Domain facts together. Protected unrelated changes stay untouched.
Keeping F unavailable is safe but cannot meet the engine path; patching upstream or rotating a
shared query credential exceeds scope. G is a candidate minimal option subject to the stated
public-API qualification and same-envelope limitation.

## Validation, activation and rollback

- Owned tests: zero/multiple matches, wrong workload/model/reference, identical concurrent text,
  delayed retry after prior success, unknown/restart/cancel/expiry, immutable ownership and exact
  accounting. Recheck D1/File/model/credential/egress before send, after I/O and on cached reads.
- Public API synthetic qualification: explicit provisioning/readback, reference-to-wire mapping,
  precomputed source/query envelopes, rejection of all extra traffic, complete source readback,
  usage/completion accounting, network denial, log/secret controls and exact owned cleanup.
- Publication: missing completion/source, stale hashes/generation/Business revision, unconfirmed
  coverage, forged/stale report, revoked publisher and legacy revision conflict all deny. The
  accepted report survives refresh and satisfies the same Business requirements. Preserve and
  test legacy reads; synthetic evidence never becomes actual qualification.
- Then present exact retained SQL, finite budget/model/source/egress envelope, config, outstanding
  security/dependency limits and rollback for separate Human activation review. Browser tests
  follow the same asset/Business/Agent; rerun only affected paths. Source feasibility or isolated
  PASS does not close GATE-DEP-01 or issue admission.
- Rollback disables the new composition/workload transport; retain commands, accounting,
  ownership tombstones, reports and publications. Never remove unknown facts or reuse keys.
  A proposed down script must atomically refuse nonempty durable facts.

Approved scope: G1–G3 code/contracts and owned isolated validation only. Actual TEST SQL,
issued finite budgets, live provider spend and newly discovered unsupported transforms or
network/authority changes remain separate concrete decisions. Approval is not implementation or acceptance evidence.
