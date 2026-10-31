# CR: governed RAGFlow rc2 execution and publication

STATUS: A–E APPROVED FOR IMPLEMENTATION AND ISOLATED VALIDATION on 2026-10-31.
The Human explicitly approved the described rc2 contract, additive persistence and governed
implementation. Retained TEST SQL application and deployment require separate concrete
review. Dependency qualification, actual admission, account grants, PROD and LiteLLM are
not approved by this status. The Human separately approved D1 on 2026-10-31: exactly the independent TEST
knowledge_asset/retrieve and publish actions, with no automatic grants.
No existing registered migration, frozen snapshot or historical evidence may be rewritten.

Owner: [extended qualification task](WORKORDER-EXTENDED-QUALIFICATION-20261031.md).
Branch: `codex/workorder-publish-20261031`, qualification started at `c700a41`.

## Authority and current boundary

The Human requested full verification and completion of RAGFlow integration, K01 and
GATE-DEP-01. The current bounded delegation permits candidate rc2 client corrections,
offline tests, public source/security research and read-only inspection/scanning of
existing official images. The Human subsequently approved A–E for implementation and isolated verification.
The approval does not itself supply qualified engine/model/credential/budget/egress receipts.
Concrete retrieve/publish permission actions were separately approved in D1 below.

Sources, in priority order: AGENTS and baseline README; Dependency/Technology/Architecture/
Execution/V1 DoD baselines; ADR 0006; `knowledge-engine.v1`, `content-admission.v1`,
`content-processing.v1`, `content-processing-http.v1`, `content-lifecycle.v1`; migrations
0052–0055; selected rc2 manifest and selection task; current candidate code.

Existing constraints are substantive:

- `EngineDescriptor.adapter_profile` and legacy generations accept only
  `ragflow0272.pending_admission.v1`; the v0.27.2 codec is source-specific and offline.
- `QualificationEvidence.provenance` accepts only `contract_fixture`; the production
  qualification source is unavailable, and HTTP processing views always say execution
  is forbidden. Migration 0055 additionally enforces those fixture/false restrictions.
- The existing 0053 journal and 0055 target bridge already own attempts, fences, CAS,
  finite leases, unknown reconciliation, cancellation and immutable outbox history.
- The local `RagflowIndexService` uses startup-created `engine_binding`/`publication`
  tables outside the registered migrations. Bindings are mutable, parsing can be
  resent, and DONE plus nonzero chunk count is treated as ready. Those observations
  do not prove durable dispatch, exact completion, current authorization or admission.
- Model connection success does not prove exact embedding/reranker/credential/budget/
  egress approval. The current Tongyi configuration path hardcodes model names and a
  default instance; it cannot be promoted as the general governed model resolver.

## Proposed change, limited to rc2

### A. Independent fixed profile and public wire contract

Introduce a separate, explicitly versioned rc2 profile (proposed name
`ragflow100rc2.qualified.v1`) and dedicated typed public-wire adapter. Keep all legacy
v0.27.2 identifiers/codecs/captured records unchanged. A new profile is inert until its
exact platform artifact and qualification receipts pass the named gate. The adapter may
use public dataset/document/upload/parse/status/retrieval APIs; it may not consume
upstream Agents, chat, workflows, private tables or internal Go types.

The profile fixes source commit, platform manifest, selected subordinate artifacts,
parser/configuration, bounded formats and resource envelope, exact embedding model and
dimension, and optional separately qualified reranker. A single package/engine label or
mutable image tag is insufficient. Native rc2 response/status/error fields must be
qualified against fixed Go handlers and recorded actual responses; old Python examples
or `run` aliases are not automatically accepted.

Create an additive rc2 contract rather than relabel `knowledge-engine.v1`. Preserve the
existing platform-owned generation/source/authority boundary. Explicit bounded document
filters, no automatic compilation/KG/TOC/keyword/cross-language enrichment, strict JSON,
exact returned dataset/document/chunk identity, whole-response rejection and exact text
are mandatory. Default composition stays unavailable. The candidate local route keeps
its existing `{revision,hits:[{label,text,score}]}` shape and 4,000-character output bound;
oversize text is rejected, never truncated. A formal retrieval DTO should reuse existing
source/File/digest/generation and unverified extraction semantics, not promote these
local label/score results to citations.

### B. Trusted live qualification, without weakening fixture guards

Add a separate live qualification evidence type and trusted deployment-owned issuer.
Caller bodies, arbitrary files/environment toggles, fixture UUIDs and `ready` booleans
must not issue evidence. Qualification binds exact source/configuration/generation,
profile/platform artifact, model registry revision/digest, model type/dimension, provider
and endpoint digest, current credential generation, budget/egress receipts, issue/expiry
and revocation. Use DB time, the current 24-hour maximum lifetime and current policy
checks at queue, claim, dispatch and accepted observation.

Do not widen 0055 fixture receipts to authorize execution. Proposed additive storage is
an immutable live qualification receipt plus revocation history and an immutable live
execution-admission receipt linked to an exact existing journal revision. Name and SQL
constraints must be reviewed in the migration proposal. `contract_fixture` receipts and
all prior `execution_allowed=false` records remain unchanged and cannot cross this seam.
The live factory can activate only the exact approved profile; no generic enable switch.

Resolve Embedding and optional Reranker independently through their authoritative exact
registry references, current enabled/environment/type/endpoint state and credential
service. No implicit provider/default account/model selection. The platform does not
return or persist credential values. Each network operation needs a current authorized
data-movement/budget decision; an egress-policy reference alone grants no source access.

### C. Durable external operations on the existing journal

Reuse `processing_target`, `PostgresProcessingRepository`, the existing state kernel,
CAS, finite lease, attempt/fence and outbox. Do not add a second state machine. Persist
claim and an exact operation intent before network I/O; release transactions for I/O and
recheck current authority and CAS before accepting observations. Stale correlated results
remain historical; foreign attempts/generations/fences fail closed.

Add immutable generation/source-to-engine mapping receipts and operation receipts with
unique generation/source/File/hash/profile/dataset/document correlation and request digest.
The engine IDs remain private. Do not mutate a mapping to repoint a frozen generation.
Upload/create/parse lost responses enter unknown; an absent result or HTTP failure is not
proof of no effect. Retry requires verified no-effect evidence. Read-only reconciliation
may consult exact established IDs or a proven idempotent engine correlation, never guess
by a mutable dataset name. If rc2 cannot supply that proof, retain pending verification
and require an explicit reconciliation operation rather than automatically resend.

Completion requires all exact source bytes/digests and mapped documents, qualified parser
and embedding configuration, correlated attempt/fence, current generation and validated
completion evidence. A DONE status or chunk count alone cannot complete the platform job.
Accepted completion and its immutable receipt/outbox commit atomically. Cancellation of
an in-flight operation preserves uncertainty and does not delete engine/platform history.

### D. Current authority and formal publication

Retain current Human identity and independent asset/File/model/policy permissions. Every
retrieval intersects authorized source IDs before dispatch, returns local empty without
engine I/O for an empty set, then rechecks exact generation and grants after the response,
even if no hits. The final authority check, durable retrieval receipt and response
projection share the existing security latch. No transaction spans network/model calls.

Do not invent bootstrap grants. Confirm the exact existing permission for retrieval and
for publication before implementing each route. If current actions are insufficient,
propose the smallest named action plus explicit policy cases and a separate approved
permission change; frontend capability flags never substitute for authorization.

Replace new use of the startup publication table with a registered, immutable formal
knowledge release: exact asset revision, source digest, configured generation, completion
receipt, validation/coverage evidence, current authorized publisher and trace/outbox.
Define idempotency, conflict and receipt recovery before UI wiring. Retrieval observations
remain unverified until format-specific fidelity/citation checks and required Human
acceptance pass; coverage text is not proof of requirement satisfaction.

Keep existing work-order knowledge revision 2, its local publication, frozen business
versions and completed instances intact. Legacy bridge rows remain labelled historical
TEST evidence, not backfilled as qualified live receipts. Do not silently retarget an
already published Agent/business reference to a new engine generation. Any future formal
release reference must be selected and published through a new revision of that same
existing Agent/business path; the prior original-source answer remains reproducible.

### E. Migration and rollout decision

No SQL is supplied or registered by this proposal. Prepare one reviewed additive migration
plan for live qualification/admission receipts, immutable engine operation/mapping receipts
and formal knowledge release/validation references, reusing existing identities/outbox and
immutable triggers. Preserve all 74 currently registered migration entries, including the approved 0078,
and the unchanged hashes of the original 73; allocate future numbers only after inventory/review. Explicitly document ownership and compatibility with
the two already-present non-migrated local tables. They must not be dropped, overwritten,
recreated or silently adopted as evidence by startup DDL.

First apply and test only in an owned disposable database, including migration inventory,
immutable guards, unknown dependents, concurrent CAS, restarts and upgrade from legacy
facts. Deployment to the retained TEST database requires a concrete reviewed migration
and backup/restore plan; this PROPOSED record does not authorize it. No PROD work, grant
SQL, volume rebuild or schema deletion is included.

Operational rollback disables new dispatch/publication composition and preserves every
receipt, mapping, version, journal and existing Agent/instance. Do not run a populated
down migration or delete history to regain the old schema. Existing frozen routes remain
readable under their original current-authority checks.

## Read-only qualification evidence observed on 2026-10-31

Official checkout HEAD is `ac29b4b29928ca65d3efca19b6cfae3f86069b81`. It is a partial
checkout; untouched source objects can require a public fetch. Existing local changes
in the environment file and compose base are protected; their contents were not read.
Source LICENSE SHA-256 is `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`.
This is source Apache-2.0 evidence only, not the whole image's license conclusion.

Read-only Docker inspection selected only image identities/platform/size and container
manifest descriptors. No container environment/configuration, credential, volume or
runtime file was read. All observed platform manifests are `linux/arm64`:

| Existing image | Repo/index digest | Actual running platform manifest |
| --- | --- | --- |
| infiniflow/ragflow:v1.0.0-rc2 | `sha256:2fc19b4c8bbb589e6ea2debd641e1e83a92ad5f9b398c121d46c9f56f296ba6e` | `sha256:f76da80539ff47ec999b03a5f45e131c93d2c77dea875df6e6a277a48d7572f5` |
| elasticsearch:8.11.3 | `sha256:58a3a280935d830215802322e9a0373faaacdfd646477aa7e718939c2f29292a` | `sha256:dfd29b525bbcab4db2a4331ceec6afad439b575876a33031d20d28066636ddc8` |
| mysql:8.0.40 | `sha256:d58ac93387f644e4e040c636b8f50494e78e5afc27ca0a87348b2f577da2b7ff` | `sha256:8f440d72abf5fe4b62b257bd2eeafcd44876502e6475b4b9561c35e10fe174f3` |
| pgsty/silo:RELEASE.2026-08-06T00-00-00Z | `sha256:29a498b24669cae1fed11c1a2fb2b3d73c68829a0a9c0b14e71b386671d38fac` | `sha256:2c00469c7b3b9537115727c059873869ec6d82b15fcabf8c75ff9961ae89161f` |
| nats:2.14.2 | `sha256:bbfbb6c4cdaeb8a2e3ca57d3de30463a66a6c5181f324f3b680bcf858833d377` | `sha256:cfd028112c875c7eda23860b3554e5e990356a1057bb17dd09a20a243372f064` |
| apache/kvrocks:2.16.0 | `sha256:9e632c317c83c80d92f1c9d22ac6aa9f64d149e1f04ff2af5f15a5768a01c4b7` | `sha256:009435d3375c9e666f4c8ef583286b4eda1949a4baf8b8a9cefab6ea678b8d45` |

The rc2 platform digest exactly matches the selected candidate. These observations do not
lock dependencies or qualify AMD64. Official fixed [compose source](https://raw.githubusercontent.com/infiniflow/ragflow/ac29b4b29928ca65d3efca19b6cfae3f86069b81/docker/docker-compose-base.yml)
includes Kvrocks and NATS; old v0.27.2/Valkey qualification cannot stand in for this profile.
The fixed [Dockerfile](https://raw.githubusercontent.com/infiniflow/ragflow/ac29b4b29928ca65d3efca19b6cfae3f86069b81/Dockerfile)
still references mutable runner/dependency bases and native/model assets, so reproducible
source-to-artifact provenance and bundled resource inventory remain open.

Installed Docker Scout is v1.25.0, commit `dac313a945b1fc7abe573ed1c5236c478d03ac63`.
Standalone syft/trivy/grype/cosign/skopeo were not found on PATH; `docker sbom` is absent.
Scout generated the rc2 SPDX report from `local://` and explicit arm64, without registry
fallback or runtime volume scanning. It reported 432 indexed packages; SPDX has 706 package
records, all `licenseConcluded=NOASSERTION`, 468 `licenseDeclared=NOASSERTION`. These
counts are different representations, not a complete legal closure. Full raw evidence is
local-only under the task's qualification evidence directory, not staged or committed.

Scout CVE lookup for that SPDX was attempted once and exited 1 because Docker authentication
is required. No login or credential read was attempted, and no vulnerability report was
produced. This is unrun security coverage, not zero vulnerabilities. All six component SBOMs completed successfully; the follow-up below records their hashes
and a separate public OSV query. The Scout-authenticated CVE channel remains unavailable.

## Candidate repair and checks already completed

Only `knowledge_engine/ragflow_rc2.py`, `content/ragflow_index.py` and the new
`tests/test_ragflow_rc2_candidate.py` were changed for candidate verification. The client
uses rc2 `general`, explicitly disables optional enrichment/compilation, keeps bounded
filters, rejects ambiguous/non-finite JSON and foreign/duplicate hits, and validates the
exact platform source mapping. Projection preserves original text and rejects oversize
instead of truncating or substituting a generic asset label. No frozen DTO, old codec,
profile/admission marker, dependency manifest or runtime API was changed/deployed.

The new candidate tests plus existing knowledge-engine and document-status tests pass
**156 tests**. Targeted Ruff, `git diff --check` and mypy with `--follow-imports=silent`
pass on the three files. Normal transitive mypy still reports pre-existing errors in
business resources, content service, policy resolution/authoring and Agent publication;
it is not reported as a full-project pass. Tests forbid sockets and use no DB, engine,
credential or model. Real adapter acceptance, browser retest and admission remain pending.

## Required validation before any admission claim

1. Fixed selected platform/source artifacts; complete subordinate/native/model asset SBOM,
   actual license/NOTICE obligations, provenance/signatures, timestamped CVEs and reviewed
   remediation/disposition. Do not infer safety from source license or an empty failed scan.
2. Independent rc2 wire qualification for dataset/provider/model config, upload/parse,
   exact document status, retrieval/errors/limits. Verify served API implementation and
   actual response fields; do not widen aliases until reviewed. Relevant primary sources:
   [HTTP reference](https://raw.githubusercontent.com/infiniflow/ragflow/ac29b4b29928ca65d3efca19b6cfae3f86069b81/docs/references/http_api_reference.md),
   [document handler](https://raw.githubusercontent.com/infiniflow/ragflow/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/handler/document.go),
   [parse handler](https://raw.githubusercontent.com/infiniflow/ragflow/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/handler/chunk.go).
3. Offline plus disposable PG tests for exact live receipt provenance, expiry/revocation,
   role/File/model/egress checks, no empty-scope dispatch, state CAS/fences/outbox/idempotency,
   lost response/no-effect reconciliation, old-generation compatibility and migration guards.
4. Isolated, budgeted real model tests: TXT/Markdown parsing and exact Chinese/multilingual
   retrieval; no-match, hostile/foreign/duplicate/oversized responses, source revocation or
   disabled File during execution. PDF/DOCX/Web/FAQ require their own format fidelity and
   baseline acceptance; passing this bounded profile does not close those V1 requirements.
5. Restart, loss of network, timeout/cancellation, in-flight recovery, backup/restore,
   upgrade/rollback, resource/architecture/egress boundaries and artifact retention. Existing
   retained environment facts must survive; do not reuse destructive suite defaults there.
6. Formal publication and exact-release Agent binding through the existing business path,
   followed by affected browser retests. Do not rerun successful historical work orders.
7. Only after the evidence is reviewed may exact dependency/license/notices/baseline status
   be promoted. RAGFlow component admission is separate from any still-pending LiteLLM
   aggregate GATE-DEP-01 condition and from K01/BPP acceptance. Human Visual Approval remains
   a Human decision, not an automation result.

## Completed SBOM and public security follow-up

The six scans used existing images by exact RepoDigest and explicit `linux/arm64` with
`local://`; no registry fallback, image replacement or runtime mutation occurred. SPDX
package records and distinct package URLs differ because source/binary records can repeat.
All package records have `licenseConcluded=NOASSERTION`; generating an SBOM is not a license
approval. Raw evidence remains untracked and local-only.

| Image | SPDX records / distinct PURLs | Declared-license NOASSERTION | SPDX SHA-256 |
| --- | --- | --- | --- |
| elasticsearch-8.11.3-arm64 | 616 / 616 | 319 | `bc46ec2e4a3e556f0a499ae6e3f8b4a6c03cfbc142bb239a412903471571c063` |
| kvrocks-2.16.0-arm64 | 163 / 131 | 22 | `95099c9c374441bfec9a2390a4c6b6a0578044afb697844236fa24cfdade6601` |
| mysql-8.0.40-arm64 | 189 / 188 | 129 | `5ba74a89d772441575d7ef081ac8fcf5f0216004359eab8b342a3fed9331e5cd` |
| nats-2.14.2-arm64 | 22 / 12 | 22 | `1fde4ef88a267101b1a21a6d3b2b1b3016bcd9bf5215cca8363b953acaafc276` |
| ragflow-rc2-arm64 | 706 / 433 | 468 | `079d119862e49cd2ca4c1dde1c003c7b37975512dbd9b9fe4dc222fe6cc4500e` |
| silo-20260806-arm64 | 765 / 309 | 756 | `1cb2ce671d073b40ac939ade0f8bc6e2270f7b3ed7884ac48de46fadb7ac49dc` |

Public versioned Go/Maven/PyPI package URLs from these official images were queried via
the [OSV batch API](https://google.github.io/osv.dev/post-v1-querybatch/), with complete
pagination handling and no private source/configuration uploads. There were 953 unique
queries, 301 distinct advisory IDs and no batch errors. Advisory IDs include aliases for
the same CVE; this is not a count of unique CVEs or proven exploitable paths. Details were
retrieved for 298 IDs; three detail requests failed and remain unknown.

| Image | Language PURLs queried | PURLs with matches | Distinct advisory IDs |
| --- | --- | --- | --- |
| elasticsearch-8.11.3-arm64 | 440 | 32 | 89 |
| kvrocks-2.16.0-arm64 | 0 | 0 | 0 |
| mysql-8.0.40-arm64 | 37 | 11 | 157 |
| nats-2.14.2-arm64 | 11 | 3 | 33 |
| ragflow-rc2-arm64 | 231 | 6 | 22 |
| silo-20260806-arm64 | 280 | 13 | 72 |

Kvrocks had no Go/Maven/PyPI PURLs, so its zero is **no coverage**, not zero vulnerabilities.
OS/native/Oracle RPM/Debian records, embedded assets, unresolved versions, reachability and
vendor-specific advisories are outside this first pass. The following separate Ubuntu pass only uses corroborated source-name/version mappings;
no vulnerability conclusion is inferred from an unmatched binary package name.

Examples requiring triage before promotion: rc2 contains go-jose/v4 v4.1.4 and gomarkdown
at `v0.0.0-20260614204949-e08cff860f76`. OSV returns HIGH advisories
[GHSA-mgcc-cww5-fp2q](https://api.osv.dev/v1/vulns/GHSA-mgcc-cww5-fp2q) and
[GHSA-cv23-7vc5-jfh7](https://api.osv.dev/v1/vulns/GHSA-cv23-7vc5-jfh7), respectively.
Its goldmark, x/crypto, x/net and Go stdlib versions also match advisories. The ES image
has three CRITICAL-classified advisory IDs in this pass, the MySQL image one, and Silo
three. Severity labels are returned by OSV/GHSA; absence of that field is unknown severity.
No upgraded artifact or fork is selected here, and no mitigation or unreachability is
claimed. Resolve the exact findings and compatibility consequences before requalification.

Public source-tag/LICENSE correlation was collected through official GitHub tag objects
and fixed-commit raw files. This does not prove the scanned image was built from that tag
or cover its transitive/native/model assets.

| Component | Fixed source commit | Source LICENSE SHA-256 | Source-level license evidence |
| --- | --- | --- | --- |
| kvrocks | `28440b5cba12a791b058713cbbae4ef86fbf37a2` | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` | [Apache-2.0](https://raw.githubusercontent.com/apache/kvrocks/28440b5cba12a791b058713cbbae4ef86fbf37a2/LICENSE) |
| nats | `1d065926bb99ed14ebe9cf6a21529d28310fc8d3` | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` | [Apache-2.0](https://raw.githubusercontent.com/nats-io/nats-server/1d065926bb99ed14ebe9cf6a21529d28310fc8d3/LICENSE) |
| elasticsearch | `64cf052f3b56b1fd4449f5454cb88aca7e739d9a` | `a69a05eb391034e81caeef8f827be634ecade61d1a41f806985b8b883bd8143f` | [SSPLv1 / ELv2 / component terms; default binary distribution ELv2](https://raw.githubusercontent.com/elastic/elasticsearch/64cf052f3b56b1fd4449f5454cb88aca7e739d9a/LICENSE.txt) |
| mysql | `89e1c722476deebc3ddc8675e779869f6da654c0` | `55e89d151b1668967389ae82dcdfe4385365538048c2911fd3c47ffdce3f8466` | [GPLv2 plus stated linking/FOSS exceptions and bundled terms](https://raw.githubusercontent.com/mysql/mysql-server/89e1c722476deebc3ddc8675e779869f6da654c0/LICENSE) |
| silo | `3be10fcc1a44f6620ded0bd303461f9d688cca23` | `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0` | [AGPL-3.0-or-later](https://raw.githubusercontent.com/pgsty/silo/3be10fcc1a44f6620ded0bd303461f9d688cca23/LICENSE) |

The [Elastic distribution FAQ](https://www.elastic.co/pricing/faq/licensing) distinguishes
distribution from source terms; the [Silo license record](https://silo.pgsty.com/about/license/)
also identifies separately licensed console/client/shared packages. Actual distributed
NOTICE/source obligations and usage review remain required; no new license conclusion is
added to the authoritative inventory by this proposal.

Retained public evidence summaries (SHA-256):
- `osv-language-summary.json`: `07fff6e9facae2e4427d4fec5a586ce625a33e6f6c51e5648dfc5c9d54cb280c`.
- `osv-language-advisories.json`: `c6b58992be6528fa0441ca041fd20164cd3f217b75a1e40ad39922786b60985b`.
- `component-source-licenses.json`: `71d7696a839a429a765ebdf3825d9c265f16ce3e408dc39ba19a8e4fb5cefbe0`.

GATE-DEP-01 remains not passed. Source/artifact correspondence, complete license and
vulnerability dispositions, trusted live admission, durable integration and operations
acceptance remain open even after this evidence collection.

## Ubuntu and upstream advisory follow-up

Used the official [experimental Ubuntu binary-to-source mapping API](https://google.github.io/osv.dev/post-v1-ubuntu-binary-to-source/).
Only a mapped source name also present with a version in the same image SPDX was queried
against its exact Ubuntu release. No binary version was guessed to be a source version.
The 99 source/version queries completed without API errors; results are screening matches
and include multiple advisory/notice IDs for the same vulnerability. Full distro coverage,
source provenance, severity/reachability and remediation review are not established.

| Image | Corroborated / uncorroborated binary names | Source versions queried / matched | Advisory IDs |
| --- | --- | --- | --- |
| elasticsearch-8.11.3-arm64 | 108 / 66 | 51 / 40 | 353 |
| ragflow-rc2-arm64 | 92 / 109 | 48 / 25 | 88 |

The [official RAGFlow advisory list](https://github.com/infiniflow/ragflow/security/advisories)
returned eight published advisories with no next page, including the 2026-10-05
[private-agent authorization advisory](https://github.com/infiniflow/ragflow/security/advisories/GHSA-c6q8-23rp-32cv).
That advisory declares 0.25.2–0.27.2 affected and reports no patched version. The rc2 Go
implementation must be assessed independently; neither an older affected-version range
nor the platform decision not to use upstream Agents proves the installed service safe.
No exploit or live security test was run.

Additional retained evidence hashes:
- `osv-ubuntu-summary.json`: `7d1833cdfd6db8d3a1725acf9664f19a69fef73531b2af6abdaa45dfe6756c07`.
- `ragflow-public-advisories.json`: `2fc0457f62dd1879210ecad8b172e5041f821526192ff3a1bc034c9e50f2c6d2`.

No dependency lock, admission status, running service, credential, grant or historical
business/knowledge/Agent fact was changed by this qualification work.

## Aggregate GATE-DEP-01: separate LiteLLM closure requirement

**Later bounded decision:** the Human waived the proposed static-before-execution gate
for the exact isolated synthetic LiteLLM qualification. That run is now complete on ARM64
and emulated AMD64 (48/48 each); see the [candidate CR and final evidence](CR-LITELLM-QUALIFICATION-20261031.md).
The table below is the original gap inventory, not the latest run status. The exception
permits that experiment; it does not relabel historical failures, imply candidate promotion
or erase the explicitly recorded remaining live-provider/operations and security limits.

The frozen [Technology baseline](../baseline/TECH_STACK.md#gate-dep-01--before-litellm-or-ragflow-consumption)
and [Dependency baseline](../baseline/DEPENDENCY_BASELINE.md#candidate-dependencies) require
exact version/commit/artifact, license/dependency inventory, adapter contract, security,
operations and integration evidence for the candidates. Completing RAGFlow component
qualification is not sufficient to claim the Human's requested aggregate GATE-DEP-01 is
complete while LiteLLM remains unqualified. Proposed A–E above **do not approve LiteLLM**,
select its pin, create its runtime, or widen model/provider contracts.

| LiteLLM required evidence | Repository observation on 2026-10-31 | Necessary next artifact |
| --- | --- | --- |
| Official exact candidate and supported platform artifacts | Manifest has version/commit/artifact null and evidence none; candidate_pin remains | Separate concrete candidate-selection CR with official stable tag, full commit, linux/arm64 and linux/amd64 manifests and source/image provenance |
| OSS feature and full license closure | R04 selects an OSS gateway direction; no whole-bundle license conclusion | Exact root/enterprise/transitive license and NOTICE inventory; no blanket MIT assertion |
| Platform adapter and current authority | No LiteLLM implementation/contract in current API, services or contracts; earlier bounded DSH offline approval excluded installing it | Separate platform-owned adapter contract and credential/model/provider/budget/egress/usage/error/unknown mapping; preserve existing DSH and Python behavior |
| Security and supply-chain qualification | No admitted artifact/SBOM/CVE disposition | Per-platform SBOM, official advisories and transitive vulnerability closure, immutable build/signature evidence and reviewed disposition |
| Integration and compatibility | No real LiteLLM platform integration result | Isolated allowed/denied/revoked provider paths, structured output/streaming/usage, timeout/unknown/single-dispatch/secret-redaction tests; explicitly bounded real provider evidence |
| Operations and recovery | No qualified LiteLLM runtime or rollback target | Independent resource ownership, health/capacity, restart, backup/restore, upgrade/rollback and offline behavior; no platform/private-engine schema mixing |
| Promotion | No reviewed consumable snapshot | Only after all rows pass, review and update the authoritative snapshot under approved change control; internal mirror gate remains separate |

Current read-only candidate research is preparatory, not installation or admission. The
2026-10-04 document's latest-release observation is not a selected pin. New official
metadata must be measured and recorded in the separate proposal. The security findings
for the existing rc2 stack are itemized in the
[security triage annex](RAGFLOW-RC2-SECURITY-TRIAGE-20261031.md).


## D1 permission supplement — APPROVED on 2026-10-31

The existing catalog has no `knowledge_asset/retrieve` or `knowledge_asset/publish`.
Neither `read` nor `ingest` is repurposed as one of these powers. The Human approved
exactly two independent Platform-domain actions on the existing Knowledge Asset resource:

| Action | Subject and target | Required current intersection | Meaning |
| --- | --- | --- | --- |
| `retrieve` | Enabled, complete Human; one exact Knowledge Asset; TEST only | Independent asset/read AND retrieve; independent read of every returned File/source; exact immutable qualified generation; current model, credential, budget and egress permits before/after I/O; contextual published Agent/business authority where present | Invoke bounded retrieval from only the authorized source intersection; empty set returns locally without engine/model I/O. It grants no source edit, processing, publication, execution or broader asset visibility. |
| `publish` | Enabled, complete Human; one exact Knowledge Asset/revision; TEST only | Independent asset/read AND publish; current read of all exact source Files; immutable admitted generation, accepted completion, validation/coverage evidence, current source revision and explicit confirmation | Create one immutable formal release receipt with actor/trace/outbox and exact references. It grants no ingest/retry, model/egress authority, Business/Agent publication or retargeting of existing references. |

The actions support the existing exact resource scope conventions; platform/domain and
TEST environment must match. No automatic admin, menu, create, update, read, ingest,
Business Role, ownership or bootstrap inheritance. Existing grants remain unchanged; no
account receives either action from the migration, feature flag, UI or this proposal.
A Service Identity cannot satisfy either Human command. The backend authorizes under the
current platform security latch; UI capability visibility reflects the same current
authority and never substitutes for backend checks. Revocation is rechecked after external
I/O and before durable result/publication projection, including empty retrieval results.

Required positive/negative policy cases: exact authorized target; foreign asset/environment;
missing read versus missing new action; denied/disabled/missing File; incomplete/disabled
Human and Service Identity; revoked model/credential/egress/qualification; source revision
or generation drift; concurrent revocation before final commit; repeat confirmation with
same actor/key versus changed payload; no engine I/O for empty authorized sources or any
denial. No fallback to another knowledge version or broader document set is permitted.

Compatibility: old local publication rows, the published work-order knowledge revision2,
existing frozen Agent/business snapshots and original-source answers remain historical
facts. They are not backfilled as qualified live releases and are not silently rebound.
New formal publication references are selected through a new revision of the same existing
business/Agent path. Historical reads retain their existing permission contract; attempting
new live retrieval/publication requires these new actions.

Implementation of these actions/catalog/policy checks and isolated synthetic-grant tests
is approved. Actual target grants, retained TEST SQL, runtime enablement and deployment stay
separate. Until the approved implementation and actual qualification are complete, live HTTP
retrieve/publish composition remains unavailable; internal isolated receipt/kernel verification may proceed under approved A–E.

## Implementation start evidence

Before adding any SQL, the existing register contains74 entries; every current file SHA-256
matches its register. All73 entries from `8282895` are byte/hash-preserved, with approved
0078 as the sole additional registered entry. The highest existing migration is0078.
A new0079 draft may be tested only in an owned disposable database; it is not registered
for retained TEST application by this approval. Default factories, old fixture guards and
old profile identifiers remain unchanged.

The unregistered 0079 SQL is held under `migrations/proposals/`, excluded from the
formal platform migration inventory and normal runners. Only the strictly owned
qualification fixture loads it explicitly. Registration and retained TEST application
remain separate Human decisions.

## Isolated implementation checkpoint and remaining authority

The implementation now has an independent rc2 public codec, bounded TLS transport, exact
TXT/Markdown source-readback comparison, current D1 routes, immutable formal publication
reads and the F ledger intersection described in `contracts/content-live-processing.v1.md`.
None is installed into the retained TEST runtime. The main application only registers the
closed route definitions; it does not construct a live issuer/worker or admit an engine.

The formal publication reader joins exact immutable release revisions into the original
Business resource catalog and Agent original-source reader without startup DDL. Legacy
publication facts remain untouched. A legacy/formal collision at the same asset revision is
unavailable rather than silently selecting an origin; new formal releases do not invent
semantic requirement coverage. Two fresh owned PostgreSQL tests covered original Agent
source readback, current File revocation, absence of legacy-table creation and collision
rejection. These passed separately from the earlier 40 core + 32 D1 tests; all used synthetic
external proof ports and no real engine/provider.

The provider bridge uses the real F broker read interfaces and requires exact shared
identities and complete successful batch accounting. It performs no lease issuance, secret
resolution, reservation or provider call. Its default implementation is unavailable.
The new isolated 21-case bridge tests exercise exact mismatch rejection, missing/unknown
usage, current-authority revocation and source/model borrowing prevention. After this guard change, the full affected core/D1 PostgreSQL group passed in a fresh
owned database: 78 cases (42 core + 36 D1), 197.94 seconds, with all 20 locked input hashes
unchanged before/after and exact resource cleanup. It covers missing provider evidence before
any engine operation, provider revocation during completion, query capability/command denial
and post-I/O model-evidence checks even for zero hits. These results supersede earlier
core/D1 source snapshots; all external proof and transport inputs remain explicitly synthetic.

Remaining live qualification is concrete and unpassed:

| Required authority or integration | Current boundary |
| --- | --- |
| Qualified dependency/engine promotion reader | rc2 image and its dependencies still have unresolved security/license closure; no trusted promotion receipt is issued |
| Source and model evidence issuer | F offers a checked ledger admission operation but no qualified deployment material builder. Existing probe receipts are not actual knowledge batch dimensions/usage/spend |
| Source-to-request manifest and engine model binding | Exact public provisioning, deterministic parser/title transformations, per-command handle, network no-bypass and log retention remain unqualified. A local text comparison is a measurement, not a trusted completion/Human acceptance receipt |
| Retrieval workload isolation | The selected rc2 request schema has no per-query model handle; search reads the stored dataset model. Concrete live retrieval stays unavailable before command persistence; no shared-token rotation or index-owner credential borrowing is implemented |
| Completion and publication proof readers | Source/parser/completion/fidelity/coverage/Human acceptance receipts still require independently trusted issuers. Synthetic validators do not close this boundary |
| Retained activation | 0079 and F schemas remain unregistered proposals; no retained SQL, grants, provider credential use or running API/Web candidate change follows from isolated tests |

Pinned official source evidence for the query blocker:
`internal/service/dataset_types.go` SHA-256
`416324ec671d8f4149b0dbe37291f507d226ba4f32b1b16b30c498376632acaa`;
`internal/service/dataset/search.go` SHA-256
`c8e43e4ac5579399450f67eb4869a6e81ba18da8cb77673e469f7d3140111b81`;
`internal/handler/dataset.go` SHA-256
`6d76fddc2e8b7a167d1d838710b805969ae522af433ca7d40a334663e7884057`.
The search service also logs the question at Info level; deployment logging/retention must
be qualified explicitly. Read-only source research neither changes the pin nor runs it.
