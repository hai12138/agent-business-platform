# S6 real engine admission: read-only preflight and decision packet

Status: **PASS_WITH_LIMITATIONS for investigation/planning only; engine admission BLOCKED**.
Observed 2026-10-05 UTC. Start `990bb4065fbde36abaf5556025496be96f35b20d`, branch
`codex/s5-remediation-real-test-delivery`. No implementation or installation is authorized
by this record. The coordinating user explicitly requested read-only investigation and
an actionable plan, with local documentation commits allowed.

## Authority, scope and sources

AGENTS and P0 > P1 > P2 > P3 > P4 > P5 apply. Read baseline README, CONTEXT, historical
protected PROJECT_STATUS, Product/Domain/Architecture/UI/Frozen UI/Tech/Dependency/Execution/
V1 DoD, ADR 0005/0006, authoritative image/dependency/license records, current V1 plan,
S6 complete-delivery/engine/admission records, model-governance contract and actual code.
The latest source is current code/approved continuation, not stale mock-only audit rows.
The S6.1 addendum in FIGMA_IMPLEMENTATION_MAP records the existing real metadata branches.

This package changes only this document and an appended V1 plan pointer. Preserve 41
original dirty paths and nine archived originals byte-for-byte. No source, API, migration,
manifest promotion, dependency install, image layer pull, engine startup, model request,
secret read, new credential/network/resource configuration, database operation, service
stop, old-volume change, security/ACL/sysctl change, push or PR. Public registry manifests,
official text/source/license pages and local resource metadata were read only.
Evidence: `.local/s6-engine-preflight-20261005/`; earlier evidence remains intact.

## Decision in one place

**Official-image pull plus isolated startup is necessary but insufficient.** Separate:

1. **Artifact acquisition and static qualification:** the five exact images below,
   public registry access and one-off SBOM/CVE analysis using the installed scanner.
   This can precede resource expansion; no engine process or model runs. Scanner/public
   registry traffic is external artifact metadata traffic, not a zero-network operation.
2. **No-model isolated startup:** only after source/artifact/license/security review and
   a measured resource envelope. New private network, new owned volumes and engine-local
   credentials require explicit authorization. No provider credential, public port, old
   database/volume, optional Agent/sandbox/TEI service or model call. Startup proves health
   and negative egress only; it cannot prove PDF parsing, indexing or retrieval.
3. **Limited Embedding integration:** only after the existing model page supports safe
   configuration and exact dimension/provenance, the user securely configures credentials,
   and provider/region/data/spend are approved. Keep C2/C6 Real Integration Pending until
   actual results. Do not promote contract_fixture receipts into live qualification.

No date or percentage can be inferred from this preparation. GATE-DEP-01 remains blocked;
Gate A NOT_PASSED, Gate B NOT_STARTED. No original DoD requirement is reduced.

## Exact acquisition allowlist, not promoted dependency pins

All entries are **linux/amd64**. Fresh registry manifest reads match prior observations
for RAGFlow/MySQL/Silo/Valkey/Infinity; Elasticsearch is newly resolved. Registry/index
and runnable platform manifests are recorded separately in `current-artifacts.json`.
The source tag `v0.27.2` still resolves to
`a024bea0cd93f39e6652a42bf84dd20c55bc560b`. Matching names do not authenticate the binary.

| Role | Exact candidate acquisition reference | License evidence boundary | Compressed layers / remaining issue |
| --- | --- | --- | --- |
| Required engine | `docker.io/infiniflow/ragflow:v0.27.2@sha256:e6b3f1a185c0a70abb3a72e1092415df8c5c6a4fae0089545554f2936c4b27ab` | Apache-2.0 source; image/transitive obligations unresolved | 3,799,637,237 bytes; No OCI source revision; source-to-binary provenance unresolved |
| Required default search | `docker.io/library/elasticsearch:8.11.3@sha256:0e47a784b266b7f30d8071a25f774b10a38f3bb9bb41e23a2767ba464aafcb21` | ELv2 distribution; source offers SSPLv1/ELv2 plus component terms | 673,285,089 bytes; Default upstream profile; exact installed license/NOTICE and CVEs not scanned |
| Required private metadata DB | `docker.io/library/mysql:8.0.40@sha256:ed04aca46b6fe0bdc192becc17d358b46eeb82762b81ee65b80feff3d0873e9d` | GPLv2 plus additional permissions/component terms | 170,967,197 bytes; Library packaging commit is not engine source provenance |
| Required object store | `docker.io/pgsty/silo:RELEASE.2026-08-06T00-00-00Z@sha256:da1284931914c3de5fc8e8ad0c43b88e4eb930d20064b36867daba4dfd546a00` | AGPL-3.0-or-later; retained LICENSE/NOTICE | 54,534,076 bytes; Service name minio does not mean approved MinIO; signature not verified |
| Required cache/queue | `docker.io/valkey/valkey:8@sha256:0f62bfecc0b713dc2111af3ee307d5cd53c6877b7a112c6143c4de20f1325e4c` | BSD-3-Clause core; bundled licenses pending | 43,449,746 bytes; Mutable :8 currently reports 8.1.10; execute only by digest |
| Alternative ONLY, not included | `docker.io/infiniflow/infinity:v0.7.3-x64-v3@sha256:6640409359e6d515287d6255657ee78a86fdce996196fbb4d371a2e39243309f` | Apache-2.0 source; bundled licenses pending | 322,516,119 bytes; Not selected; x86-64-v3 CPU and retrieval/recovery qualification still needed |

The default five-image set totals **4,741,873,345 compressed bytes (4.416 GiB)** before
layer sharing, unpacking, caches and volumes. This is not disk footprint. Retain default
Elasticsearch for the initial comparison; do not install Infinity as a second search
store or silently replace search because its source license appears simpler.

[Fixed upstream Compose](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/docker/docker-compose-base.yml)
selects these services; its normal host ports and optional profiles must not be launched
wholesale. Existing platform PG/Keycloak/Flowable pins remain unchanged in infra/images.lock;
none supplies the engine's private MySQL/object/search stores. No LiteLLM image is included:
R04 is separately unpinned and cannot be installed as an implicit dependency.

License sources: [RAGFlow](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/LICENSE),
[Elasticsearch 8.11.3](https://raw.githubusercontent.com/elastic/elasticsearch/v8.11.3/LICENSE.txt) and
[distribution license FAQ](https://www.elastic.co/pricing/faq/licensing),
[MySQL 8.0.40](https://github.com/mysql/mysql-server/blob/mysql-8.0.40/LICENSE),
[Silo release](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-08-06T00-00-00Z),
[Valkey 8.1.10](https://github.com/valkey-io/valkey/blob/8.1.10/COPYING),
[Infinity 0.7.3](https://github.com/infiniflow/infinity/blob/v0.7.3/LICENSE).
These establish research inputs, not a legal approval of redistribution or whole images.
Silo is not a PostgreSQL replacement despite the publisher name. Preserve its AGPL source/
NOTICE obligations for review. Elasticsearch licensing must be checked for the intended
internal test and eventual customer distribution separately.

## Provenance, embedded models and vulnerability gaps

The [fixed Dockerfile](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/Dockerfile)
still copies assets from `infiniflow/ragflow_deps:latest`. Its
[download script](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/ragflow_deps/download_deps.py)
uses model snapshots without a revision. The observed RAGFlow image config has no source
revision label. A source tag and a content-addressed image are two known identities; the
provenance linking them is not established. Request/verify publisher build attestations,
source mapping and packaged file hashes. A local rebuild is not a fallback until all
mutable build inputs are pinned; this package does not authorize rebuilding or a fork.

| Asset surface found in fixed source | What is known | Missing before processing admission |
| --- | --- | --- |
| InfiniFlow/deepdoc and text_concat_xgb_v1.0 | Copied into deepdoc resources; both current publisher model cards label Apache-2.0 | Exact model commits, per-file SHA-256, training/base-model/license obligations, correspondence to actual image, ONNX/XGBoost parser safety and required CPU assets |
| Tika server standard 3.3.0 JAR and Java | Dockerfile sets a file URL to avoid default online JAR resolution | Actual JAR SHA/signature and embedded/transitive licenses/CVEs; MD5 sidecar is insufficient provenance |
| NLTK data and cl100k_base tokenizer data | Copied from deps image | Exact corpus/tokenizer versions/hashes and per-data licenses; no first-run download allowed |
| Chrome/driver 121.0.6167.85, Stagehand v3.7.2, ONNX native libraries | Build/download source identifies these extra binaries | Actual installed versions, NOTICE/SBOM/CVEs and dormant-feature exposure; exclusion from chosen workflow does not remove bundled vulnerabilities |
| Embedding/reranker/vision/local TEI weights | Not required for no-model startup; v0.22+ image comment says embedding models excluded | Do not download any; cloud Embedding is a later explicit selection. Figma BGE names do not authorize weights. OCR artifacts above are a separate asset inventory |

Model-card sources: [deepdoc](https://huggingface.co/InfiniFlow/deepdoc),
[text concatenation](https://huggingface.co/InfiniFlow/text_concat_xgb_v1.0).
Their current cards do not identify the versions inside the candidate image.
`HF_ENDPOINT` defaults to a mirror in the image source; merely using an official top-level
image therefore does not prove every nested source was official or runtime traffic absent.
Keep model/download execution blocked and stop on a missing bundled asset rather than
allowing an automatic public download.

Fresh [official repository advisories](https://api.github.com/repos/infiniflow/ragflow/security-advisories?per_page=100)
still return seven GHSA records, with affected ranges naming older releases and mostly
missing fixed-version data. This is advisory research, **not an image scan or proof that
0.27.2 is safe**. Exact package reachability, fix ancestry, auth/SSRF/upload/deserialization,
route exposure and hostile-document tests remain open. The prior Node security report
contains Critical/High findings and targets a different image; it contributes no RAGFlow
security PASS. No scan of any of the six candidate images was run in this package.

Installed Docker Scout is **v1.18.3**, commit
`aa68fc25c596bea659d54867443238fd30218d23`; local binary hash is in evidence.
Version/help were checked. Its existing CLI supports SPDX/CycloneDX SBOM and CVE reports,
so **no additional scanner installation is needed for the first pass**. Use exact local
image references with `local://` after approved acquisition; do not let a missing local
image implicitly cause a pull. Retain scanner identity, image digest, scan time, advisory
DB/service revision where exposed, report/errors and triage for every image. Missing
coverage is a gap, not a zero-vulnerability result.

[Scout documentation](https://docs.docker.com/scout/explore/analysis/) distinguishes one-off
CLI analysis from enabling repository monitoring. Do not enable monitoring, push an image,
create a subscription or log into a new account. Only public-image package/advisory metadata
may leave in an approved scan; no workspace/secret/customer content. If that service flow
cannot satisfy the approved data boundary, stop and propose a pinned offline scanner/DB
packet. Trivy/Syft/Grype/cosign were not found on PATH; this is not a whole-disk assertion.
Cosign or another signature verifier may be needed for the publisher's actual attestation
format, but no version/install is selected until that need is demonstrated. Scanner output
does not replace license review or signature/provenance verification.

## Current resources and minimum proposed trial envelope

Read-only measurements (not capacity reservations): host **24 logical CPUs, 31.79 GiB RAM,
13.84 GiB free**; Docker **24 CPUs, 15.51 GiB shared RAM**, Engine 28.5.1 linux/x86-64.
Actual Docker settings and two existing VHD files confirm **drive D**; machine paths stay
only in ignored evidence. D has **212.00 GiB free**, C **35.47 GiB**. The Docker data VHD
file is about 4.58 GiB; its virtual filesystem capacity is not physical free space.

Only `contentclose-20261004-recheck-pg` and `contentclose-20261004-recheck-runner` are
running. Labels are owner=content-wiring-closure/task=contentclose-20261004; the runner
shares the PG namespace and mounts source read-only. Sampled usage is approximately
1002 MiB plus 5.453 MiB; configured ceilings are 3 GiB plus 1.5 GiB. The runner has only
sleep, not pytest. PG uses a 2 GiB tmpfs and no named volume. A future authorized normal
stop of exactly these two may release about **0.98 GiB observed usage**, not 4.5 GiB of
reserved RAM. WSL need not immediately return all cache to Windows. **Stopping PG loses
its disposable in-memory test DB**; preserve logs first and reinitialize only an owned
fixture later. No stop is performed or newly authorized by this document.

Seventeen older containers are stopped/created and already consume no running-container
RAM; do not count them as further releasable RAM, delete them or their layers. The existing
`s6generation-20261004-data` volume is retained. Docker's reclaimable-disk estimate is not
a deletion authorization. No host listener was returned for 40840/43320 in this sample;
this task neither stopped nor started those Vites. Existing unrelated workloads are not
reclaimable task resources. The running WSL process used about 2.12 GiB. Guest MemAvailable
was approximately 13.61 GiB. Current max_map_count=262144; no sysctl change is proposed.

[Upstream prerequisites](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/README.md)
state at least four cores, 16 GB RAM and 50 GB disk. Do not equate the Docker ceiling with
that amount available concurrently for the engine and the platform. Even stopping the
two task containers does not establish the required margin.

Proposed staged budgets, to be confirmed rather than silently applied:

- **Pull/static scan only:** no Docker RAM increase; sequential images/scans, reserve
  30 GiB on D for acquisition/unpack/evidence initially, stop if expansion exceeds it or
  host free RAM falls below 6 GiB. No parallel backend regression. These are abort bounds,
  not a measured scanner peak or a promise every artifact fits.
- **No-model five-service trial:** prefer an already owned isolated Linux amd64 host/
  environment with **8 vCPU, 20 GiB allocatable RAM and 80 GiB free dedicated disk**.
  Initial test envelope: RAGFlow 8 GiB, Elasticsearch 6 GiB, MySQL 2 GiB, Silo 1 GiB,
  Valkey 0.5 GiB, harness 0.5 GiB, remaining 2 GiB guest margin. Disk budget: 30 GiB
  artifacts/cache + 30 GiB owned volumes + 20 GiB evidence/headroom. This is a conservative
  trial proposal, not a benchmark or production sizing; OOM/pressure stops the trial.
- **Current host alternative:** target guest capacity 20 GiB would increase the current
  15.51 GiB ceiling by about **4.49 GiB** and may require disruptive WSL/Docker settings
  changes. Host arithmetic is also insufficient: with 2.12 GiB WSL resident, allowing it
  to reach 20 GiB while retaining 4 GiB host margin requires about 21.88 GiB current free
  host RAM, versus 13.84 GiB observed (roughly 8.04 GiB short). Stopping task tmpfs memory
  does not create the capacity needed for the later peak; it reduces guest usage and may
  return a similar amount to the host. Do not change Docker memory or stop other work.
  Select an adequate existing host or separately approve a concrete capacity plan.

No paid host is selected. A lower-memory boot-only experiment must be labeled resource-
constrained and cannot be used to waive real processing capacity. Full V1 co-resident
PG/Keycloak/Flowable/API/Workers/Gateway/Web capacity needs separate later measurement.

## No-model isolation plan and stop conditions

After approved acquisition/security review and resource selection, create a unique project
with five new owned volumes for MySQL, Elasticsearch, Silo, Valkey and RAGFlow logs,
a private **internal-only** network, exact digests and bounded resources.
No host port publishing, host networking, Docker socket, privileged mode, business directory,
old database/volume or existing network reuse. An inspection harness may share only that
private network; no second Internet-enabled network. Local engine service/admin credentials
must be fresh and isolated, supplied through a reviewed temporary deployment mechanism;
never reuse default public passwords, platform credentials or add a new vault service.
This local-credential creation is an explicit future permission distinct from provider keys.

Use the fixed entrypoint `--disable-taskexecutor --disable-datasync`, `USE_DOCLING=false`,
no MCP/admin/Go/sandbox/TEI/telemetry/search-alternative profiles and no provider configuration.
These switches alone do not disable every model-related API. Restrict calls to necessary
health/version/init checks; verify no external connection succeeds and record attempts.
Document fresh private schema initialization, bounded startup/RAM/disk, process readiness
and shutdown without touching old resources. If startup needs an online dependency, lacks
an authenticated required route, cannot honor egress/resource bounds or has unresolved
reachable security findings, stop. Do not temporarily enable downloads, sysctls or privilege.

Only this proves no-model boot feasibility. It does not test upload/parse/retrieve because
the fixed worker binds Embedding and performs an initial encode before normal parsing.
Do not split out a substitute local parser to bypass this dependency. Later real processing
requires independent typed engine mapping, trusted qualification and current authorization.

## Model page readiness and actual implementation gaps

The latest sequence in S6-complete-delivery-plan lines 191-207 and the V1 authority section
is: independent S6 development/non-model validation -> model page ready for safe configuration
-> user's secure configuration and explicit call approval -> limited real tests -> remaining
acceptance. S6.1 metadata completed only the first part. DeepSeek generation-model intent
is not an Embedding selection, a verified model ID or a spending authorization.

| Existing implementation | Actual ability | Required continuation before a real call |
| --- | --- | --- |
| RealModelRegistry.tsx and model-governance API | Persist provider/model ID/endpoint, Embedding type, TEST environment and opaque credential:// reference; current permissions/revisions/disable | No secret entry/store/resolution or live connection test. Do not repurpose preview credential UI/localStorage |
| ModelConfiguration closed DTO and TS decoder | Same exact eight fields; credential references remain unresolved | No requested/verified dimensions field. Add bounded versioned capability/dimension evidence to the existing model surface/contract, retaining old drafts and hashes |
| ProcessingDescriptor.dimensions | Deployment-owned expected dimension only | Not user-configured Model Registry capability or a measured vector dimension; compare real returned dimension and exact model/provider/endpoint before admission |
| Platform/Agent policy drafts | Unit-qualified limits/money and tightening projection | No actual budget reservation, usage reconciliation, effective gateway policy or live eligibility; do not claim a saved amount is an enforced cap |
| integrations/credentials.py | Existing operator-owned UUID/environment-to-variable CredentialPort for S4; secret fields repr=False | Reuse the pattern only after model-specific owner/ref/rotation/revocation/redaction design. The new opaque model reference is not wired to this resolver; do not read environment values now |
| Protected provider_boundary/provider_http/deepseek drafts | Paused prior work, not current authorized implementation | Explicit path-level disposition before any overlapping change; no competing provider engine to avoid protection |

The fixed engine's [TenantLLM source](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/api/db/db_models.py)
has an `api_key` TextField. That alone proves neither encryption nor safe credential
lifecycle. Do not copy a long-lived provider key into engine configuration/database by
inference from the platform's opaque reference. Review the supported credential path;
prefer scoped gateway credentials only once that gateway and its enforcement are admitted.
No claim of encrypted engine-secret storage was established by this static read.

Deliver one bounded C6 configuration-to-real-test slice, not another isolated ready flag:
secure deployment-supplied reference ownership, exact model/dimension verification, current
revocation, real admission evidence, constrained gateway routing, reservation/usage/unknown
billing handling, and existing page feedback. Qualify/reuse the R04 mature gateway before
consumption; do not invent a multi-provider router. The source's internal retry behavior
must be included in the total request/token/spend cap. Neither candidate below has live
compatibility or quality evidence. Model aliases may change upstream; retain observed
identity/date/fingerprint where exposed and invalidate dimension drift rather than assume
an immutable provider model version.

## Embedding candidates and bounded approval proposal

**Priority candidate for consideration:** Alibaba Cloud Model Studio `text-embedding-v4`,
Beijing workspace/native API, **default 1024 dimensions**. It is explicitly listed in the
fixed RAGFlow Tongyi-Qianwen factory and current official documentation; use the existing
native adapter with a reviewed exact `/api/v1` root. **Alternative:** OpenAI official
`text-embedding-3-small`, default **1536 dimensions**, official `/v1` endpoint, where the
account owner's region/service eligibility and egress rules permit. Do not use an
unverified relay, choose both automatically or fall back across providers.

[Alibaba Embedding](https://help.aliyun.com/zh/model-studio/embedding) lists v4 dimensions
and request limits. [Current pricing](https://help.aliyun.com/zh/model-studio/model-pricing)
lists Beijing RMB 0.5 per million input tokens; do not assume free credits. Current
[region documentation](https://help.aliyun.com/zh/model-studio/regions) separates storage
region from inference deployment range, recommends workspace-specific domains and limits
keys/model lists by region. Use the owner's actual API Host, e.g. the documented placeholder
`https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/api/v1`; no real account identifier is
required in this repository. Confirm the allowed processing/storage geography and exact
retention/training terms with the account owner: those tenant terms were **not verified**
here, so no zero-retention or no-training assurance is claimed for this candidate.

Important fixed-source issue: Tongyi's adapter returns an explicit `/api/v1` root unchanged,
but maps only older DashScope hosts when given a compatible-mode URL; an unrecognized
workspace-compatible host falls back to SDK default. The admission layer must reject that
ambiguity. Native document calls use batches of four, truncate to 2048 tokens and make up
to five attempts; query truncation differs. The initial corpus must fit the tighter adapter
bounds and validate query/document behavior. No custom-dimension argument is passed; use
and verify default 1024, not an invented smaller dimension.

[OpenAI model/pricing](https://developers.openai.com/api/docs/models/text-embedding-3-small)
lists USD 0.02 per million input tokens; [Embedding guidance](https://developers.openai.com/api/docs/guides/embeddings)
identifies default 1536 dimensions. [Data controls](https://developers.openai.com/api/docs/guides/your-data)
list no training use/application-state retention for the embeddings endpoint and default
30-day abuse-monitoring retention; zero-retention requires separate eligibility/approval.
Geographic/account availability and data-residency enrollment still need owner confirmation.
This is not a reason to bypass an incompatible customer's locality requirement.

One consolidated future input packet, **proposal only, not approved spend**:

- Choose exactly one provider/model, account workspace/region and copied official API Host;
  accept its processing/storage/retention boundary. Provide a non-secret credential reference
  and owner/expiry/rotation policy; configure its value only through the approved secure path.
- TEST only; Embedding only; concurrency 1; at most 100 total network attempts and 100,000
  total input tokens including retries/probes/queries. Proposed hard ceiling **RMB 1 total**
  for the Beijing candidate, or **USD 0.10 total** for the alternative, with no currency
  conversion, top-up, fallback or auto-resume. At the observed list rates 100k tokens is
  RMB 0.05 / USD 0.002 respectively; those estimates exclude unrelated services and are not
  a guarantee or authorization. Enforce a conservative reservation before each attempt;
  unknown billing retains the reservation until reconciled. If enforcement is unavailable,
  do not call merely because the proposed spend is small.
- Outbound data limited to a retained, hash-listed fictitious corpus: up to 20 documents
  and 40 queries, Chinese/English invented paragraphs/tables, no people/customer/workspace
  content, no real contracts/IDs or uploaded user data. Each embedded chunk/query <=1800
  input tokens; queries additionally <=1800 characters to fit native query truncation.
  The total token/attempt ceiling wins. Source
  files stay in isolated storage; only extracted synthetic text/query strings and required
  request metadata go to the chosen Embedding API. No image, OCR cloud service, reranker,
  generative model, web URL fetch, compilation, RAPTOR, KG or enrichment calls.
- Record real dimensions, exact provider/model/endpoint, input hashes, usage/cost, denied
  destinations/revocation, timeouts/unknown, retry accounting and drift. Only actual matching
  evidence can admit the later real upload/parse/index/retrieve/cite test; then validate
  >2 MiB PDF, DOCX, location fidelity and failure/recovery under the existing C1/C2 scope.

## Useful non-model work while these gates wait

Do not rebuild File upload/asset drafts, 0054 capture, 0055 journal/qualification contracts,
current authorization, Outbox, Casbin or a parser/indexer: those already exist or belong to
mature dependencies. The following are actual V1 gaps, not new UI modules:

| V1 row | Next bounded non-model deliverable | Reuse / remaining gate |
| --- | --- | --- |
| R04/R10, C6 (highest priority) | Complete the existing configuration page's safe credential-reference ownership and requested/verified dimension flow, negative/revocation/budget contracts, and exact gateway qualification packet | Existing Model Registry/Policy/UI and CredentialPort pattern; protected provider overlap and real secret/call gates explicit. This directly removes the blocker to approved small tests |
| R03, C4 | Contextual Attachment identity/authorization with existing File references in Conversation/Instance/Web/H5, reload and revoked-download tests | Existing File API and shared Interaction Schema; currently no typed Attachment lifecycle endpoint was found. No parsing/retrieval or automatic Knowledge conversion |
| R08/R07, C5 | Typed plugin manifest/configuration/exact dependency/impact behavior on existing contextual surfaces; separately establish frozen Flowable public calendar/SLA feasibility | Existing PG/typed refs/Outbox and duration-timer implementation. Duration timers are not holiday/calendar/SLA acceptance. No new scheduler, global plugin sidebar or code-upload runtime |
| R13/R15 | Concrete release-routing and backup/restore/upgrade acceptance design against existing immutable snapshots and supported engine tools | Preserve facts and versions; no actual Gate B deployment, backup destination, paid storage or production operation before its authorization |

Select a bounded implementation package after this planning handoff. Contextual Attachment
can produce a real user-visible non-model outcome while engine admission waits; plugin
metadata must not be mislabeled plugin execution. C3 publication can be designed/tested
negatively, but a successful Knowledge publication requires actual C1/C2 evidence.
Keep third independent Business input, real SSO/channel/customer-system integration and
human visual acceptance separate; do not invent their acceptance evidence.

## Coordinator-ready confirmation text

Please confirm the following independently; approval of one does not enable the others:

1. Permit acquisition of exactly the **five default digests** above (not Infinity/TEI or
   ragflow_deps:latest), and one-off Scout static scans of those public images. Allow only
   necessary official registry/CDN/scanner public-artifact traffic. No new scanner install,
   account/subscription, runtime, provider call or manifest promotion. Stop for unclosed
   provenance/license/security findings before startup; report them rather than bypass them.
2. Name the owned isolated host with **8 vCPU / 20 GiB RAM / 80 GiB free disk** for the proposed
   trial, or separately settle the current-host capacity shortfall. No automatic Docker/WSL
   change. Optional stop approval names only the two recheck containers and acknowledges
   disposable tmpfs DB loss. After the artifact/resource gates pass, separately allow the
   five-service internal-only project, fresh engine-local credentials and owned volumes;
   no public ports, provider settings, old volumes or other DBs.
3. After safe model-page readiness, select the candidate or alternative and exact region/
   endpoint/credential reference; approve the specified one-off spend/token/attempt/fictitious-
   data bounds or provide replacements. No secret in chat. Current approval remains absent.
4. Prioritize C6 configuration readiness and C4 contextual Attachment while external gates
   wait; scope each actual implementation to existing V1 surfaces/contracts and protect the
   paused provider work. This document itself authorizes only investigation/planning.

## Validation and handoff limits

Read-only identity/resource/API-source observations are evidence, not runtime tests. Registry
metadata calls succeeded; initial guessed dependency/config paths returned 404 and were
corrected from the fixed Git tree. An optional model-settings route lookup also returned
404; only the verified TenantLLM field is asserted, not its full credential write path. Broad web search yielded irrelevant results; conclusions
use direct official pages. Some guessed provider privacy URLs were unavailable; tenant
retention/training terms remain an explicit gap. No secret, model, engine, SSO, integration,
container restart or vulnerability scan was performed. Existing 1526 tests from 990bb40
are historical implementation evidence, not rerun or counted as this plan's validation.

Baseline validation PASS; six candidate digest references match the fresh registry evidence;
13 local plan links resolve; 41 protected and nine archived hashes match. No runtime suite
is necessary for these documentation-only edits. Review the exact staged names/full diff
and recheck hashes after the local documentation commit.
Final handoff records the documentation commit and post-commit 41+9 hash verification.
No material source conflict was resolved by changing a frozen rule; unknown binary/model
provenance stays blocked. Stop after this plan. No install/start/test follows automatically.
