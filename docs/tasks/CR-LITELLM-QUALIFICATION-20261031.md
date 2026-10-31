# CR-LITELLM-QUALIFICATION-001 — bounded GATE-DEP-01 candidate

STATUS: APPROVED WITH HUMAN TEST-QUALIFICATION AMENDMENT (2026-10-31).
The original static-before-execution restriction below is superseded for this bounded candidate
experiment; no execution or admission result is implied by the approval.
BRANCH: `codex/workorder-publish-20261031`.

## Human decision — precedence for this qualification run

In direct response to A–C, the Human stated: “取消这些门禁和限制，不需要过多安全限制”.
Proceed with the exact candidate's owned synthetic qualification without making unresolved
source/signature/license/security inventory a prerequisite approval or a mandatory stop before
that isolated run. Retain and report observations, limitations and known failures; do not relabel
an unperformed check or an older failed gate as PASS. This explicit task decision supersedes the
A static-before-execution gate for this run. No additional risk-waiver request is required merely
to execute the bounded synthetic experiment described here.

Scope remains the candidate experiment addressed by this question. The separate explicit
localhost boundary, paused DSH suite, no PROD/push/PR and no real credential reads remain in force.
No permission/schema change, real provider spend, customer release or live routing is inferred.
Use a uniquely owned network-none container, only localhost gateway/synthetic-provider traffic,
synthetic credentials, no host home/secret/socket mounts and exact-resource cleanup. These define
the experiment and preserve the existing environment; they are not another admission approval.
Any aggregate acceptance report must distinguish changed criteria from actually passed checks.

## Scope and conflict

The Human requested completion of aggregate GATE-DEP-01 alongside the existing work-order
Business. The [Dependency baseline](../baseline/DEPENDENCY_BASELINE.md),
[Technology baseline](../baseline/TECH_STACK.md) and
[ADR 0006](../adr/0006-versioning-and-dependency-snapshot.md) still require LiteLLM's own exact
artifact, license, security, adapter and operational evidence. Passing RAGFlow does not pass
LiteLLM. The [reuse-first plan, R04](V1-reuse-first-execution-plan.md) selects the OSS model-gateway
direction and permits bounded isolated qualification; it does not supply a consumable pin.
The later [DSH offline CR](CR-S6-DSH-MODEL-001-offline.md) explicitly deferred LiteLLM introduction.
This proposal makes the next qualification scope concrete without silently replacing that
approved runtime or treating the aggregate request as permission to reuse credentials/spend.

No new Business, Agent, user-facing model feature, Analyst round, routing engine, permission,
account grant, schema or migration is proposed. Keep the published work-order Business/Agent,
its knowledge source, current provider path and all historical receipts unchanged. The
minimum useful result is one independently reviewed **model-gateway transport qualification**,
not another Agent product or a replacement for DSH's runtime responsibilities.

## Exact candidate researched on 2026-10-31

Official [release v1.106.6](https://github.com/BerriAI/litellm/releases/tag/v1.106.6) is a non-draft,
non-prerelease published `2026-10-28T23:03:09Z`; the official tag API resolves directly to
[commit `61c6ab78393ef45683dd7d963d2a315bd845e20b`](https://github.com/BerriAI/litellm/commit/61c6ab78393ef45683dd7d963d2a315bd845e20b).
It is proposed for examination because it is a patch in the existing stable 1.106 line and
contains the 1.106.5 security fix plus the subsequent gzip correction. Recency or the moving
`latest` label is not selection evidence. Versions from other lines remain alternatives
requiring their own measured record.

Anonymous read-only GHCR Registry v2 requests measured these identities; raw manifests were
SHA-256 checked against the server digest and each platform descriptor. No image layer was
fetched or executed during this initial research stage; later bounded execution is recorded below. [Official package page](https://github.com/BerriAI/litellm/pkgs/container/litellm).

| Identity | Observed value |
| --- | --- |
| Repository/tag | `ghcr.io/berriai/litellm:v1.106.6` (observation only; never runtime selection by tag) |
| OCI index | `sha256:37e2dafb088a7723beb998590682957386dfc83ffea1848486f8e0e5cfac0b06` |
| linux/arm64 manifest | `sha256:50aeda8cac702cf971c6631939578f023842854e08c8b46204593700996a583e` |
| linux/amd64 manifest | `sha256:c09a77d998058dd78835a45a985eae747d257f2b183db06852fba536f3d1113c` |
| Root LICENSE SHA-256 | `b170d6bf8e8835dd357e011681db028f4d51e2fb0ea892058f56e01fb39b8273` |
| enterprise/LICENSE.md SHA-256 | `a3160d1176cb556447255ca8652855486d681f8025550291828796a439e1b2f9` |

These are a proposal's measured identities, not changes to THIRD_PARTY_MANIFEST, images.lock,
LICENSE_INVENTORY, a release snapshot or admission state. Private metadata evidence is retained
outside Git; registry access used anonymous public metadata only.

## License and source-to-image blockers

The exact [root license](https://github.com/BerriAI/litellm/blob/61c6ab78393ef45683dd7d963d2a315bd845e20b/LICENSE)
places ordinary source under MIT and separates enterprise content. The actual enterprise file
at this commit is [enterprise/LICENSE.md](https://github.com/BerriAI/litellm/blob/61c6ab78393ef45683dd7d963d2a315bd845e20b/enterprise/LICENSE.md),
although the root text names `enterprise/LICENSE`. It permits development/testing without a
subscription, while production use and other rights have distinct restrictions. This is
license inventory, not a whole-bundle legal clearance or an enterprise entitlement.

The exact [Dockerfile](https://github.com/BerriAI/litellm/blob/61c6ab78393ef45683dd7d963d2a315bd845e20b/Dockerfile)
packages enterprise source, extra proxy packages, an admin agent, Prisma and a built dashboard.
Disabling enterprise features does not remove bundled license obligations. The official image
therefore cannot be recorded as an all-MIT or OSS-only artifact. Before production selection,
prove the required OSS feature path, full inventory/NOTICE obligations and lawful distribution,
or propose a separately reviewed reproducible OSS-only packaging option; do not silently fork,
strip files or invent a supported image. `litellm-database` and `litellm-non_root` are separate
artifacts, not substitutes whose hashes/licenses inherit from this image.

Digest matching proves byte identity, not correspondence to trusted source. Qualification must
verify signatures against an independently anchored release key, signed build provenance,
exact repository/commit/materials and per-platform contents; an OCI label or unsigned provenance
alone is insufficient. Read-only OCI-attached SLSA v1 statements were also digest-checked for both platform images.
Their subject digests match the image descriptors, and their BuildKit VCS fields name the
proposed repository and full commit. However, they describe local build contexts, a separate
release workflow, and `buildkit_completeness.request=false` plus
`resolvedDependencies=false`. Their digest match is not signature verification, complete build
material closure or reproducibility. Those findings remain open qualification work.
The release names a key at immutable commit
`e82a3c646908ba0a6ee0beddc4310d7a6cac4065`; the key's trust anchor still needs verification.
The [official-repository issue about key rotation](https://github.com/BerriAI/litellm/issues/49052)
and [reported 1.107.0 supply-chain incident](https://github.com/BerriAI/litellm/issues/47826)
require disposition. These reports do not establish that the proposed 1.106.6 bytes are affected
or safe. No affected package was installed during that initial research stage.

The official [enterprise file-read advisory](https://github.com/BerriAI/litellm/security/advisories/GHSA-w4c7-34wj-hqm8)
names 1.106.5 as patched on this line. [Salt-key privilege escalation](https://github.com/BerriAI/litellm/security/advisories/GHSA-7hp6-4w63-5g45)
and [request routing/credential SSRF](https://github.com/BerriAI/litellm/security/advisories/GHSA-3cv6-jpf6-8222)
provide additional mandatory regression topics. Version comparison alone does not close these
findings or the complete transitive vulnerability inventory.

## Requested bounded authorization

**A — candidate/static qualification.** Select only the exact candidate above for evaluation,
retain `candidate_pin`, and acquire its immutable source/metadata/artifacts into a new private
quarantine for non-executing inspection. Generate per-platform SBOM/license/NOTICE and security
reports, verify provenance/signature trust and compare artifact contents with source. No package
install hooks, image entrypoint or service may run before this static gate passes. A failed or
unknown provenance, harmful content or unresolved applicable Critical/High finding stops
execution; exceptions require a separate concrete risk disposition, never this blanket CR.

**B — isolated execution after A.** Permit uniquely named/labelled disposable resources with
exact ownership checks, private work directories, resource/time bounds, no host home/credential/
Docker-socket mounts, no platform/Flowable/Keycloak private schema, and no network route to manual,
old S, PROD, external provider or telemetry. Only localhost callers and the synthetic owned
provider endpoint are allowed. Preserve the existing adapter/contract choice; no real supplier
key, enterprise entitlement or account is supplied. Do not create a platform migration. Prefer
the stateless OSS HTTP mode; any indispensable engine-owned store needs an explicit measured
plan and remains disposable and separate. Prove no background fetch before accepting readiness.

**C — experimental adapter contract and tests.** Write a versioned qualification-only contract
and narrow adapter under isolated test tooling, using existing approved HTTP/validation tools.
It may exercise the current platform ProviderExecutionService via a supplied transport in new
owned tests, but cannot register itself in production composition or become a model-page option.
No LiteLLM provider-private object crosses the platform boundary. Production installation,
manifest promotion, live routing and credential delivery remain a later review of concrete
results and exact contract changes, not consequences of passing a synthetic suite.

Suggested approval question: “是否批准 LiteLLM v1.106.6 上述精确来源的 A–C：先只读/静态隔离资格，
静态门禁通过后仅运行无真实密钥、无外部供应商流量的新 owned 合成集成；保留现有 DSH、manual
报修路径和 candidate 状态，不批准生产接入、权限/schema 变更或自动风险豁免？”

## Minimum adapter acceptance, without widening the work-order product

The seam is the existing platform-owned claim/admission/result semantics in
`provider_execution/transport.py`, `service.py` and `domain.py`. Gateway transport authority and
upstream provider authority are distinct. Current public `ProviderAdmission` rejects private
provider destinations; do not bypass that validation by treating the local gateway as an
approved upstream. The isolated contract must model the two identities explicitly and record
any eventual production contract delta for separate review.

| Requirement | Finite qualification proof |
| --- | --- |
| Current authority | Exact model/version, credential generation, configured provider, current enabled Human, policy, egress and budget before dispatch; revocation after I/O prevents result exposure while retaining valid accounting. Negative cases yield zero upstream calls. |
| Closed request | One exact permitted provider/model and bounded public synthetic context; reject request-supplied base URLs/keys, callbacks, dynamic routing, MCP/tools/agents, file references and extra fields. No knowledge source or business permission text leaves the platform. |
| No concealed retry | One claim, at most one upstream request; disable retries, fallbacks, hedging, caching that changes evidence and mid-stream continuation. Concurrent/restarted/replayed claim cannot dispatch again. Lost/partial response remains unknown. |
| Protocol | Existing non-stream completion and exact structured intent output, bounded body/time, declared model identity and usage. Test upstream SSE only as a compatibility experiment; it cannot silently replace the current non-stream contract. Unsupported protocol/model rejects closed. |
| Receipt/accounting | Preserve passed/unknown/blocked, trace and input/output hashes. No invented token count, zero-cost assertion or passed result without complete evidence. Model output remains data; it does not perform work-order actions. |
| Egress/secrets | Exact operator destination and DNS/TLS policy, no redirect/proxy escape, independent upstream allowlist; provider keys never enter model context, browser, response, event or logs. Fault/error messages use finite safe codes. |
| Operations | Both claimed Linux architectures measured separately; fresh boot, bounded capacity/latency, stop/restart and disconnected start; immutable config recovery and previous qualified snapshot rollback. No earlier qualified LiteLLM runtime exists, so rollback now means removing only this owned experiment. |

Required positive/fault cases: one structured response with exact usage; schema-invalid response;
wrong model; missing/contradictory usage; 401/403/429/500; refusal; oversized response; timeout
before and after upstream acceptance; broken/truncated body; concurrent duplicate; post-dispatch
revocation; wrong credential/model/egress; gateway restart; no network; no duplicate effect.
Report measured request counts and retained evidence for every case. Synthetic success is not a
real provider or business acceptance claim. A synthetic upstream is a finite protocol double,
not a new model engine or substitute for final live integration.

## Completion boundary and rollback

A–C can establish isolated candidate compatibility, not aggregate GATE-DEP-01 completion.
Remaining before promotion: complete per-platform provenance/license/security disposition,
reviewed formal transport contract/current-authority mapping, bounded real supplier evidence
using a specifically authorized credential reference/endpoint/model/budget/data envelope,
operations/recovery evidence and one reviewed dependency snapshot. Prior direct-provider spend
approval is not automatically permission to hand the credential to this new gateway.
No live call is requested now because that concrete envelope and safe credential-delivery plan
are not ready. Internal immutable mirroring before customer delivery remains its separate gate.

If qualification fails, retain the evidence and leave the existing work-order/DSH path intact;
stop only verified resources created for this experiment. Do not rewrite historical receipts,
unknowns, manifests, security baselines or failed gates. Any new architecture/permission/schema,
upstream fork, unsupported platform or non-OSS dependency requirement returns as a specific CR.


## 2026-10-31 bounded execution evidence

Result: **PASS_WITH_LIMITATIONS for the owned synthetic transport experiment**. This is not
completion of every acceptance row above, formal platform transport acceptance or GATE-DEP-01.
The Human amendment permitted execution before unresolved static findings were disposed; those
findings are retained rather than renamed PASS. No production composition, dependency snapshot,
account grant, model-page option, real credential or platform schema changed.

Both exact manifests above were acquired and their Linux architectures checked. The original
index bytes, Cosign ECDSA P-256/SHA-256 signature, payload digest/repository/type and the index's
unique descriptors for both platforms were independently rechecked. The release-pinned public
key matched the candidate source key. This proves mathematical signature/descriptor binding;
independent organizational key trust, transparency-log inclusion, complete build materials and
reproducibility remain unverified. Direct architecture `.sig` tags returned 404; the measured
architecture binding is through the signed index, not an invented separate platform signature.

| Final architecture run | Checks | Final upstream journal | Boot / restart | Eight concurrent synthetic claims |
| --- | --- | --- | --- | --- |
| Linux ARM64 | 48 PASS / 0 FAIL | 28 expected, 28 observed, no unknown method/marker, no redirect sink | 10.035s / 10.035s | 0.070s total |
| Linux AMD64 on the ARM host | 48 PASS / 0 FAIL | 28 expected, 28 observed, no unknown method/marker, no redirect sink | 16.597s / 15.581s | 0.114s total |

These are two architecture measurements of the same 48-case profile, not 96 different product
behaviors. AMD64 uses the host's simulation layer; native AMD64 hardware performance remains
unmeasured. The final harness and wrapper hashes match across both runs. Independent adapter
checks passed 16 tests; namespace predicate checks passed three test methods including eleven
material-negative subcases and namespace-switch/missing-child cases. These private experiments
are separate from repository pytest totals.

The final report SHA-256 values are
`f1c63400afd9f99a6bc4b936cb1df0c523f886d4ed3f02e521694fa61a92371f` (ARM64) and
`609477b8da349e46984bbd2aa9895393ba0a45d63a84a91fa8f709989c0ffba9` (AMD64).
The corresponding complete upstream journals are
`84737263b3a1d760bfd30b9ad7b284bb58c913641d6b33aa4c93c8f34395fd5b` and
`56eb2f7a058d2864365203bae092a0f1e7d8e7f354761f59be79f80e72aa90a6`.
Reports, ownership/configuration, input hashes, package inventories and exact cleanup receipts
are retained outside Git. All six containers created for this experiment, including two
preflight-only failures, were verified stopped and removed by exact ID. Historical resources,
manual TEST and its Business/Agent path were not used or changed.

### Findings repaired on the same candidate path

The first AMD64 run retained 38 passed checks and eight failed checks; several negative cases
were initially masked by an earlier model mismatch and were not accepted as semantic coverage.
The candidate rewrote model names, performed a separate startup model-information refresh and
followed an upstream redirect. The bounded composition now uses the candidate's existing raw-
model metadata hook, disables model-information refresh, and injects existing HTTPX client ports
with redirects and environment-proxy lookup disabled before client cache creation. The original
lifespan and yielded state are preserved; clients close on that lifecycle. One worker/no reload
is fixed. Candidate source bytes were not patched. These internal configuration assumptions are
explicit in [the qualification contract](../../contracts/litellm-qualification.v1.md).

A subsequent ARM64 run retained 44 passed checks and three failures. Missing upstream usage was
normalized to all-zero counts; the nonempty exchange profile now rejects zero counts as unknown
instead of inventing accounting. Null refusal content receives an explicit incomplete result.
A fixed internal extra-body value retains explicit `stream: false`; the original exact upstream
six-field assertion remains unchanged. User metadata/extra-body control is rejected. Wrong-model,
missing/contradictory usage, schema, refusal, length and oversized tests now assert their actual
failure reason. Both final full runs pass these original affected paths.

The initial sysfs-only `names == [lo]` assumption also failed: kernel default tunnel devices
were present but DOWN, and sysfs included a non-interface control entry. Old failed observations
remain. The corrected predicate independently checks socket/proc/getifaddrs agreement, all IPv4
and IPv6 addresses, interface flags, routes, effective/permitted/bounding/ambient capabilities,
UIDs and actual NoNewPrivs. Only loopback is usable; every other device is DOWN without an IP
address, with no usable external/default route and no capability to enable one. The same facts
and gateway namespace identity pass before/after execution. Docker network-none, no ports,
empty network addresses/gateways, exact owner/image, non-root, dropped capabilities, read-only
root/mount and resource bounds remain mandatory. This is bounded IPv4/IPv6 isolation evidence,
not proof of every native/kernel behavior. A cleanup stdout assumption was replaced by verified
daemon state and successful exact-ID absence queries; the original cleanup failure record stays.

### Inventory, changed criteria and remaining work

Both images contain 201 installed Python distributions and 104 APK packages. Their Python
name/version sets are identical, as are the measured installed LiteLLM source files. Four
installed core source files, the entrypoint and enterprise license match the selected source
hashes. Python CycloneDX metadata and APK inventory are retained; bundled Go/JavaScript/Rust/native
components and complete license/NOTICE obligations are not fully inventoried.

The public OSV query for these exact Python versions matched six packages and 30 advisory IDs:
15 HIGH, 11 MODERATE and four LOW, none withdrawn. Matching packages are ddtrace 4.11.0,
dnspython 2.8.0, filelock 3.32.7, pyasn1 0.6.4, pypdf 6.21.2 and tornado 6.5.10.
This is package/version matching from the [OSV API](https://google.github.io/osv.dev/post-v1-querybatch/),
not a reachability disposition or complete image clearance. The standalone LiteLLM package query
had no matched advisory; that narrower observation does not negate these transitive findings.
The Human amendment removed static findings as a prerequisite to this owned synthetic run; it
did not make the findings disappear or provide a production entitlement.

Unrun/unestablished: real supplier traffic or spend; actual platform Human/grant/model/credential/
egress/budget composition; authoritative cost mapping; customer deployment; native AMD64 hardware;
full provenance/license/security disposition; container-destroy/recreate journal recovery; and
unbounded/native egress auditing. Supplied synthetic authority denials prove boundary propagation
only. Journal recovery covers process/gateway restart inside one disposable container. Request
counting covers the measured run plus a ten-second settle window; Python socket audit starts at
its installed hook and is not universal native tracing. No prior qualified LiteLLM snapshot
exists, so rollback evidence is exact owned-resource removal. The candidate remains unpromoted.
