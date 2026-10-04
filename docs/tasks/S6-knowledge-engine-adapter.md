# S6 KnowledgeEngine adapter and candidate qualification

Status: **PASS_WITH_LIMITATIONS — offline boundary only; RAGFlow NOT ADMITTED**.
Start HEAD `858a66d9a456049b1f18c5f3e32c237953cae7cb`, branch
`codex/s5-remediation-real-test-delivery`. Authority: user directions at 2026-10-04
07:42–07:45 UTC and coordinator continuation: qualify the mature component, revise
content design and implement independently testable platform adapters. Ordinary
technical decisions are delegated; real credentials/model calls and safety gates remain.
Read with [the full delivery plan](V1-reuse-first-execution-plan.md) and
[the implemented offline contract](../../contracts/knowledge-engine.v1.md).

## Scope, protection and stop boundary

Only new offline platform port/codec/authorization orchestration and associated tests,
contract and task records are changed. No FastAPI route, dependency/manifest/lock,
permission, production composition, network client, parser, chunker, search algorithm,
worker or database migration is introduced. There is no HTTP/engine/model call in tests.
The nine paused C0 files and 41 original protected paths remain byte-identical and
unstaged. No file/container/volume deletion, reset, clean, stash, security-setting
change, provider-draft edit, actual parse/embedding request, push or PR occurred.

## Verified source and candidate artifact identity

All observations below were made 2026-10-04 against official public sources; raw
downloads and test evidence stay ignored under `.local/ragflow-0272-qualification/`.
The platform manifest deliberately remains `candidate_pin`; none of these observations
silently promotes it. No engine image layers were pulled or installed.

| Item | Observed identity / implication |
| --- | --- |
| Source tag | `git ls-remote https://github.com/infiniflow/ragflow.git refs/tags/v0.27.2 'refs/tags/v0.27.2^{}'` returned full commit `a024bea0cd93f39e6652a42bf84dd20c55bc560b`. Subsequent source reads use that commit, not a moving default branch. |
| Public image manifest | `docker buildx imagetools inspect infiniflow/ragflow:v0.27.2`: `sha256:e6b3f1a185c0a70abb3a72e1092415df8c5c6a4fae0089545554f2936c4b27ab`; Docker v2 manifest, 38 layers, approximately 3.54 GiB compressed layer sum. |
| Image config | `sha256:e0e1d9ec4af666710a35f3f7e1e3fe6b450b6a2cfe52851f107fc5f5967bbe8f`, linux/amd64; created 2026-09-10. OCI source-revision label absent. Tag/source-to-binary provenance is therefore **not proven** by the matching name. |
| README SHA-256 | `e321e3b65b92b34121e96d147fe9145e1e428ec1453e3cbbf4426fab09d701ad` |
| Source LICENSE SHA-256 | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`; Apache-2.0 for RAGFlow source, not an all-dependencies license conclusion. |
| Public HTTP reference SHA-256 | `272c80e4bed7c88b811ba157036adfa691e476d7d269cb96d90d86a282ef558a` |
| Public retrieval handler SHA-256 | `baae73486b9b807984554a162961ab8e344a6efcde3da42017596fd3a7057e26`; `api/apps/restful_apis/chunk_api.py`. Read-only source verification; no imports or private-schema integration. |
| Python dependency records | `pyproject.toml` SHA `7a89e7e6ce3b7091d27f162c72c35d64c5a8b444943738c1a4d722112903efdc`; 144 direct declarations, Python `>=3.13,<3.14`. `uv.lock` SHA `07f68c869fb69595707f43efe998100681bac7555f924ca5c609851a846101ec`, 697 package records including conditional variants. These counts are not a resolved installed SBOM. |
| Compose SHA-256 | `docker/docker-compose.yml`: `33e23cea41f95e8854b10e128d89630043fdf253aa168ea667f49ecee08d89bc`; base: `097dbf316c754c2a8b14492e93b5296439f3add08e1a416335c1123f65ac0033`. |

Official fixed sources: [README](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/README.md),
[public HTTP reference](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/docs/references/http_api_reference.md),
[retrieval handler](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/api/apps/restful_apis/chunk_api.py),
[base Compose](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/docker/docker-compose-base.yml).

## Dependency, license and security assessment

Actual pinned Compose differs from the earlier generic MySQL/Redis/MinIO description:
the service named `redis` uses Valkey, and `minio` uses PGSTY Silo. Image names below
are **upstream observations, not newly approved platform pins**. Only the RAGFlow
manifest was resolved; subordinate digests and full distribution obligations remain open.

| Component/profile | Observed upstream image / source-license research | Decision |
| --- | --- | --- |
| Default search | `elasticsearch:8.11.3`; [fixed license](https://raw.githubusercontent.com/elastic/elasticsearch/v8.11.3/LICENSE.txt) distinguishes SSPLv1/Elastic License 2.0 and component-specific terms | No blanket Apache claim. Assess distribution/use obligations or qualify the supported Infinity profile. No automatic search backend replacement. |
| Alternative search | `infiniflow/infinity:v0.7.3-x64-v3`; [0.7.3 source license](https://github.com/infiniflow/infinity/blob/v0.7.3/LICENSE) Apache-2.0 | Candidate only; image provenance, CPU compatibility, footprint and actual retrieval/restore behavior unverified. |
| Engine metadata | `mysql:8.0.40`; [source license](https://github.com/mysql/mysql-server/blob/mysql-8.0.40/LICENSE) GPLv2 with additional permissions and component terms | Engine-private DB only; never replaces platform PG ownership. Artifact/NOTICE/backup inventory pending. |
| Object storage | `pgsty/silo:RELEASE.2026-08-06T00-00-00Z`; [official project](https://github.com/pgsty/silo) declares AGPL-3.0-or-later | Separate redistribution/NOTICE/source-obligation review; exact image/SBOM/provenance pending. Do not treat this as an already frozen MinIO dependency. |
| Cache | `valkey/valkey:8`; [8.0 COPYING](https://github.com/valkey-io/valkey/blob/8.0/COPYING) BSD-3-Clause | Mutable major tag needs exact artifact resolution; same API family is not security/license closure. |
| Optional model/telemetry/storage profiles | TEI CPU/GPU 1.8-family images, Jaeger, NATS, ClickHouse and other search stores appear in Compose | Excluded from this bounded profile unless a necessary selected path demonstrably requires them. Model weights/automatic downloads are separate gates. |
| Optional sandbox | Privileged executor-manager and `latest` fallback images are present | Exclude the feature and service entirely. Do not run default Compose wholesale or change host security settings. |

Official [GitHub security-advisories API](https://api.github.com/repos/infiniflow/ragflow/security-advisories?per_page=100)
returned seven advisories. Retained `advisories.json` records:
`GHSA-wpg4-h5g2-jxm6`, `GHSA-vvwj-fvwh-4whx`, `GHSA-v7cf-w7gj-pgf4`,
`GHSA-8xw3-v6c2-j84j`, `GHSA-9j5g-g4xm-57w7`, `GHSA-3gqj-66qm-25jq`,
`GHSA-wc5v-g79p-7hch`. The reported affected ranges name older releases (at most
0.24.0 in these records); most lack explicit patched-version data. This neither
asserts 0.27.2 is affected nor proves it safe. Fix provenance, installed image/package
SBOM/CVE scans, hostile input tests and route exposure review remain incomplete.

GATE-DEP-01 assessment: source identity and top-level license **verified**; candidate
image identity **observed**; source-to-binary provenance, complete license/SBOM/security,
operational integration and recovery **pending**. **No consumption promotion.** The
platform-only offline codec has no imported candidate code/dependency and can be tested
independently. No benchmark, security PASS or full-engine functionality is fabricated.

## Resource evidence and safe execution path

Host snapshot: 24 logical CPUs, 31.79 GiB total RAM, about 6.49 GiB free. Docker VM
reports 24 CPUs/15.51 GiB shared RAM; existing eight test containers account for about
3 GiB at the sampled instant. System/workspace drives had 24.68/221.50 GiB free.
The engine README's 4-core/16-GB/50-GB prerequisites do not size the complete platform.
Existing-container `df` reports ample *virtual* Linux space, not physical backing-file
headroom; no Docker VHD move or disk expansion was attempted. Current read-only
`/proc/sys/vm/max_map_count` is 262144; no sysctl/ACL/Docker memory change was needed or made.

Safe path now: continue offline adapter/governance work, retain old services, and plan
an independently owned engine resource envelope before pulling a multi-GiB image.
For a future installation, confirm physical backing storage and measured concurrent
RAM/CPU/disk for engine plus platform; use private networks, dedicated volumes and
only required supported API routes, no privileged/admin/chat/sandbox exposure. Separate
engine Python 3.13 from platform Python 3.12 behind public HTTP, not in-process imports.
An existing separately authorized host is an option only when its owner/access/resources
are established. No remote host, paid capacity or Docker settings change is presumed.

## Revised content design and paused-file disposition

This is the owner's ordinary technical change record; it changes no accepted Business
facts, permission semantics or historical release hash. The mature engine performs
transformation/index/retrieval; platform governance remains authoritative.

| Paused files (nine total) | Confirmed disposition in this checkpoint | Future reviewed replacement boundary |
| --- | --- | --- |
| `content/__init__.py`, `content/domain.py` | Retain unchanged, uncommitted, not imported. `segments()`/local parser and method are not the formal engine. | Review independent File validation and governance DTO reuse after storage/public API design. Do not reuse fixed chunks/local search assumptions as a mature adapter. |
| `persistence/content_migrations.py` | Retain unchanged/unrun; no application registration | Replace runner ownership only with the reviewed additive migration plan, no startup DDL. |
| `0050_content_files.{up,down}.sql` | Retain unchanged/unrun | Platform original bytes/identity/receipts/quota may be reused after real validation and storage envelope decision. |
| `0051_knowledge_drafts.{up,down}.sql` | Retain unchanged/unrun | Platform exact draft/source revision relationships remain needed; align with independent engine generation mappings. |
| `0052_knowledge_processing.{up,down}.sql` | Retain unchanged/unrun | Needs redesign: durable platform intent/attempt/engine mapping and source/extraction evidence; no duplicate local engine normalized-source/chunk/index store as the retrieval engine. |

No deletion is authorized or needed. Later modifications require an explicit path-level
reuse/replacement record preserving this unverified draft; protected originals remain
separate. Current implementation uses a new `knowledge_engine/` package instead.

The eventual generation manifest pins asset version, original File hashes, parser/
engine/model snapshots and private dataset/document mappings. Rebuild creates a new
generation; never mutate an index referenced by an existing published version. Exact
current binding/permissions apply before dispatch and before returning citations.
An engine-returned passage is untrusted extraction, not proven source text. PDF/DOCX
location fidelity, persisted citation identity and original-source readback remain
format-specific acceptance work. No artificial character offsets or confidence scores.

The fixed retrieval source confirms an empty document list can become unrestricted;
the adapter therefore never issues it. Compilation defaults on upstream, and optional
keyword/cross-language/KG/TOC features can involve extra models: all are explicitly
disabled. Even ordinary retrieval constructs an embedding model; no real retrieval
or parse call is authorized while the model gate is closed. Child-chunk expansion is
present in the handler and needs actual document/provenance isolation testing before
production acceptance. Every returned document is checked again by the offline codec.

## Read-only qualification follow-up after f24444d

Public registry metadata was read without pulling image layers, starting services or
reading local credentials. `docker buildx imagetools inspect --raw` and
`--format '{{json .Image}}'` resolved the following linux/amd64 artifacts. These are
candidate evidence, not changes to `infra/images.lock` or dependency admission.

| Upstream image | linux/amd64 manifest digest | Compressed bytes / finding |
| --- | --- | --- |
| `infiniflow/infinity:v0.7.3-x64-v3` | `sha256:6640409359e6d515287d6255657ee78a86fdce996196fbb4d371a2e39243309f` | 322516119; 4 layers. No source/revision label. The image version label is `22.04` and must not be mistaken for the Infinity engine version. |
| `mysql:8.0.40` | `sha256:ed04aca46b6fe0bdc192becc17d358b46eeb82762b81ee65b80feff3d0873e9d` | 170967197; 11 layers. Index annotation identifies Docker-library packaging revision `090eb25ac69bca920fc5320484bc35aac92a8143`, not the MySQL engine source commit. |
| `pgsty/silo:RELEASE.2026-08-06T00-00-00Z` | `sha256:da1284931914c3de5fc8e8ad0c43b88e4eb930d20064b36867daba4dfd546a00` | 54534076; 10 layers. Config source/revision label matches `pgsty/silo` commit `3be10fcc1a44f6620ded0bd303461f9d688cca23`, independently resolved from the release tag. A matching label is not signature verification. |
| `valkey/valkey:8` at observation time | `sha256:0f62bfecc0b713dc2111af3ee307d5cd53c6877b7a112c6143c4de20f1325e4c` | 43449746; 7 layers. Public image configuration declares `VALKEY_VERSION=8.1.10`; no source revision label. This observation does not freeze the mutable major tag. |

Index digests (not executable platform manifests): MySQL
`sha256:d58ac93387f644e4e040c636b8f50494e78e5afc27ca0a87348b2f577da2b7ff`,
Silo `sha256:29a498b24669cae1fed11c1a2fb2b3d73c68829a0a9c0b14e71b386671d38fac`,
Valkey `sha256:640c5e62cea04b6d6f2084232651d0cc70362d31f4f805e7be94dbed6855e8f2`.
Raw manifests/configs and `subordinate-artifacts.json` retain separate config digests
and platform metadata. No optional profile was installed or selected by this lookup.

The [Silo release](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-08-06T00-00-00Z)
documents SBOM/provenance/signature materials. Their existence is a verification lead;
no artifact attestation or embedded SBOM was verified here. At the exact source commit,
LICENSE SHA-256 is `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`,
NOTICE SHA-256 `16026398077eccabc3ca66db98af0a295d42ba3fdb8c0c2ad1339f4bdd33099e`.
They confirm AGPLv3 terms and additional component notice responsibilities. Full linked
and image component obligations remain open.

One RAGFlow advisory now has narrower source evidence. A public issue supplied a lead
to [fix commit 6fdca2d](https://github.com/infiniflow/ragflow/commit/6fdca2d2125edcf9bc91eeb26975314483e9e892).
Independent official GitHub compare metadata against pinned `a024bea0...` reports
that fix as the merge base, 3432 commits ahead and zero behind. The fixed snapshot's
[`rag/prompts/generator.py`](https://github.com/infiniflow/ragflow/blob/a024bea0cd93f39e6652a42bf84dd20c55bc560b/rag/prompts/generator.py)
uses `SandboxedEnvironment` at line 213 for `citation_prompt`; SHA-256
`1511b2c0a291191d6f7a01a486135b59b4888e3b4e5502cd78fb27543f23b7f4`.
This confirms the specific source fix is present, not runtime exploit resistance,
image-to-source equivalence or closure of the other six advisories. No downloaded
engine source was imported or executed. Evidence: `prompt-fix-ancestry.json` and the
fixed source text in the ignored evidence directory.

Physical capacity is now less ambiguous: read-only file metadata locates the Docker
data VHD on the system volume, with approximately 24.65 GiB available on that volume
and a 3.42 GiB current VHD length. The workspace volume's larger free space is not
Docker backing storage. Host available RAM is approximately 6.37 GiB; Docker still
shares 15.51 GiB. The engine's 50 GB storage / 16 GB RAM prerequisites are not established
for this shared host. Safe next action remains independent development/qualification,
not a pull or automatic disk/memory relocation. Any relocation, capacity adjustment or
separate host needs its applicable owner/safety authority and a reviewed resource plan.
No existing container, volume, Vite service, security setting or Docker limit changed.

The dependent platform persistence slice is recorded in
[IndexGeneration and processing governance](S6-index-generation-persistence.md).
Its exact paused-path overlap was reported for disposition; all nine original drafts
remain unchanged and unexecuted. No duplicate schema bypasses that boundary.

## Implemented checkpoint and validation

- New platform types/ports and default-unavailable engine; no endpoint/credential/env
  lookup. New `KnowledgeRetrievalBoundary` rejects non-Human use, invalid current source
  facts, generation drift and post-return grant changes; empty scope never calls the port.
- New pure `Ragflow0272Codec` builds the finite public wire request, validates exact
  private source mapping, bounds/decodes untrusted response and returns platform IDs
  with unverified extraction observations. Raw queries/content are omitted from repr
  and provider errors are not echoed. It does not normalize/chunk/rank content.
- Existing production composition is untouched. Current catalog/authority in tests
  are explicit doubles, not PostgreSQL permission evidence. Final latch/receipt wiring,
  persistence, live engine transport and UI remain pending.

Evidence commands run from `apps/api` using its existing environment:

```text
python -m ruff check agent_platform_api/knowledge_engine tests/test_knowledge_engine_contract.py
python -m mypy --follow-imports=silent --no-incremental agent_platform_api/knowledge_engine tests/test_knowledge_engine_contract.py
python -m pytest -o addopts= -q -p no:cacheprovider tests/test_knowledge_engine_contract.py tests/test_authorization_decision.py tests/test_capability_egress.py --junitxml=<ignored-evidence>/offline-regression.xml
```

Ruff **PASS**, strict mypy **PASS (5 files)**, tests **121 passed in 0.35s**:
49 new offline contract cases + 72 existing pure authorization/egress cases. New tests
reject socket connections, cover current revoke/empty scope/foreign IDs/late generation,
bad JSON/duplicate keys/nonfinite/oversize payloads/unknown fields/control text,
exact quotation whitespace, no retries and default-unavailable behavior. JUnit/raw logs
are retained. The initial new test run produced setup errors with automatically generated
huge parameter IDs; explicit short case names corrected the test harness, with no removed
case or weakened assertion. Scoped formatter corrected initial line-length findings.

Baseline and whitespace checks **PASS**; REST-only Workflow boundary **PASS (943 code
files)**. Python is 3.12.7. All 41 protected hashes and all nine paused-file hashes
match their preserved values. Full staged names/diff are reviewed before checkpoint. No full
PG/browser/engine/model regression is claimed: no production composition/UI/SQL changed,
and engine/model gates are closed. No new dependency was installed or manifest promoted.

## Critical path and next ready

The pure adapter/protocol and negative-case preparation are complete for this slice,
reducing work that would otherwise wait for an engine host. This does not justify
moving the prior low-confidence delivery dates earlier: source-to-image provenance,
697-record dependency/license closure, safe engine capacity and embedding admission
are now explicit critical-path risks. Actual format/citation/quality/recovery tests
remain and can expose incompatibilities. Keep the full-plan date window conditional;
re-estimate after the first real admitted upload→parse→retrieve→cite path.

Next independent work: complete the platform governance/generation/intent design and
its permission/persistence interfaces without importing paused code; continue exact
image/dependency evidence qualification and resolve resource ownership. Real processing
requires safe capacity and model/egress admission. If RAGFlow fails a demonstrated gate,
compare the recorded mature fallback using measured evidence rather than implementing
a local replacement engine. Gate A remains NOT_PASSED; Gate B NOT_STARTED; S6/V1 incomplete.
