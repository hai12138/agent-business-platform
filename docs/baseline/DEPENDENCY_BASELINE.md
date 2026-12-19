# Dependency Baseline

## Authoritative records

CR-S6-MODEL-PERSISTENT-KEY-003 approves the bounded PyCA cryptography credential-store
dependency recorded in the manifest/lock. Mac ARM isolated tests, synthetic recovery,
installed license/SBOM and public vulnerability-query evidence are recorded in its task.
Linux wheels are pinned and verified; Linux runtime/release acceptance is not implied.

STAGE-C2-DESIGN-20261201 section 11 (user decision 2026-12-01) approves the bounded
process-analytics dependencies metricflow 0.213.0, sqlglot 30.31.0 and Apache ECharts 6.1.0 with
their locked transitive closures. Lock entries, the transitive CycloneDX inventory, license copies
and the public OSV query are recorded in `docs/tasks/CR-C2A-DEPENDENCIES-20261201.md` and
`third_party/evidence/c2a/`.

STAGE-D-DESIGN-20261202 section 10 (user decision 2026-12-02) approves `playwright==1.65.2` (with locked
greenlet 3.5.6) and the official image `mcr.microsoft.com/playwright:v1.65.2-noble` pinned by digest for the
agent browser sandbox. The image lacks the playwright npm package, so `infra/browser-sandbox/Dockerfile` derives
from the pinned digest and installs exactly playwright 1.65.2 and playwright-core 1.65.2 with `npm ci` from a
committed lockfile with integrity hashes. Evidence is recorded in
`docs/tasks/CR-D1-DEPENDENCIES-20261202.md` and `third_party/evidence/d1/`.

`THIRD_PARTY_MANIFEST.yaml` is the hand-maintained direct architecture-dependency register.
`pnpm-lock.yaml`, `apps/api/uv.lock` and immutable container/image records are authoritative for
resolved artifacts. `LICENSE_INVENTORY.md` and `THIRD_PARTY_NOTICES.md` define current licensing and
release obligations. Do not copy a version into this file unless it is already verified there.

## Frozen architecture dependencies

| Component | Frozen identity | Status and boundary |
| --- | --- | --- |
| Flowable OSS Engine | 8.0.0, commit `0779d68e5a3385b74d8acb8bc37901ff54513249`, immutable REST image digest in manifest | Hard frozen; adapter/public interface only |
| bpmn-js | 18.28.0, commit `e27d06520d01ded523da484393f1180388c588e7`, recorded npm integrity | Hard frozen; keep watermark/link visible |
| DeepSeek Harness | 0.1.6-alpha.2, commit `ddefc45fbc7f8e46dd73185e68295696d1297887` | Hard frozen source; production gateway artifact SHA still gated |
| Keycloak | 26.7.4, commit `aa9fe3fba0c6cd5770f19a49378c55f4378cf544`, immutable image digest in manifest | Hard frozen; supported interfaces only |
| PyCasbin | 1.43.0, commit `f5bee266a597f02369de176f29540252aec993a9`, wheel SHA-256 in manifest | Hard frozen behind platform authorization interface |
| Psycopg 3 | 3.3.6, exact wheel hashes in manifest/lock | Platform PostgreSQL repository/test driver and governed external PostgreSQL Provider Adapter (CR-S4-001 A3) |
| PyMySQL | 1.2.4 (MIT, pure Python), exact wheel/sdist hashes in `apps/api/uv.lock` | Governed external MySQL Provider Adapter, CR-DATA-SOURCES-MYSQL |

PostgreSQL, React, TypeScript, Vite, FastAPI and engineering-tool versions remain authoritative in
`infra/images.lock`, package manifests and lockfiles. This baseline intentionally does not restate
their full resolved dependency trees.

## Candidate dependencies

LiteLLM is adopted: `litellm==1.112.2` (MIT), exact pin and wheel/sdist hashes in `apps/api/uv.lock`
(wheel `sha256:8e5ec5f4e5904551bcd1406b8f1ca81c5693b8a3e19411389708aa2535469e57`, sdist
`sha256:7b2d7f68e0b4f3f64b0b4a9e8a4b4b022dffec385e6aaa83930fdde1a1b260fe`). It runs only as an
in-process library and is used offline. Its new transitive packages were each published on or before
2026-12-07 (seven-day cutoff; `exclude-newer-package` in `apps/api/pyproject.toml` pins the younger
ones to older releases); the list with versions, licenses and upload dates is in
`docs/tasks/CR-MODEL-GATEWAY-LITELLM-20261214.md`. RAGFlow remains `candidate_pin`. Its selected qualification target is official `v1.0.0-rc2`,
commit `ac29b4b29928ca65d3efca19b6cfae3f86069b81`, tag index digest
`sha256:2fc19b4c8bbb589e6ea2debd641e1e83a92ad5f9b398c121d46c9f56f296ba6e`, recorded in
`THIRD_PARTY_MANIFEST.yaml`. The source LICENSE file at that commit is Apache-2.0. Transitive
license, security, adapter and operations evidence are not closed. Production code, release images
and formal integration work cannot consume RAGFlow until `GATE-DEP-01` passes for it.

## Promotion gates

- `GATE-WF-01`: pinned Flowable REST Compose smoke before S3 integration.
- `GATE-DSH-01`: reproducible DSH Gateway artifact SHA before S5 integration.
- `GATE-DEP-01`: RAGFlow exact pin and integration validation before consumption (passed for LiteLLM 1.112.2 by CR-MODEL-GATEWAY-LITELLM).
- Internal mirror gate: immutable organization-controlled artifact retention before first private
  delivery.

Passing one gate never fabricates or waives another.

## Change and release policy

1. Propose an exact candidate with official provenance, full commit where applicable, artifact hash
   or image digest, license/NOTICE and supported platform.
2. Build only from lockfiles, immutable digests or reproducible source-build inputs.
3. Run the owning adapter/Spike contract plus security, compatibility, migration/recovery,
   performance and operations checks appropriate to the component.
4. Generate a transitive SBOM and license/vulnerability evidence.
5. Review and promote one dependency snapshot. Roll back by a previously promoted snapshot, never
   by reconstructing versions from memory.

Upstream code is not modified for V1. Any unavoidable fork needs separate approval, repository,
owner, patch queue, upstream-diff evidence and retirement plan.


## Bounded rc2 qualification execution exception — 2026-11-01

Human approved [F4](../tasks/CR-RAGFLOW-RC2-G2-ISOLATED-EXECUTION-F4-20261101.md) and necessary
same-path repairs/revalidation for one synthetic public-API workload using the already fixed
six candidate images. This permits the exact isolated qualification experiment despite the
68 still-OPEN High/Critical findings; it does not resolve them, promote a dependency, authorize
retained activation or real model fees, or close GATE-DEP-01. Preserve fixed pins, no external
network/host data/old-service changes, finite resources, source/request assertions and unknown
write/no-retry rules. Changed resource/test preparations retain prior failures and are reviewed
before fresh owned execution; no successful or uncertain old write is replayed.
