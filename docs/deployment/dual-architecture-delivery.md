# AMD64 and ARM64 delivery qualification

This is the build/acceptance plan, not evidence of built release images. Existing
AMD64 production dependency pins remain authoritative. The independent ARM development
lock/overlay is a qualification profile owned by
`docs/tasks/V1-mac-arm-development-20261008.md`.

## Architecture matrix

| Component | AMD64 identity/evidence | ARM64 path | Release status |
| --- | --- | --- | --- |
| Platform PostgreSQL | Existing immutable `infra/images.lock`; isolated restore/test evidence | Official same-version child in `images.arm64-dev.lock.json`; new dedicated volume/port | Development qualification only; no customer migration |
| Flowable REST | Existing 8.0.0 immutable child and public adapter gates | Official 8.0.0 child, same engine version/public contracts and full gate | Both architecture results must be recorded separately |
| Keycloak | Existing 26.7.4 immutable index, explicitly AMD64 child | Official ARM64 child of the same index; independent PG and OIDC/JWKS/restart tests | Synthetic OIDC is not real SSO acceptance |
| Node | Approved 24.13.0 AMD64 test image | Official 24.13.0 ARM64 child; native process identity test | Node availability is not DSH artifact qualification |
| DSH Gateway | Frozen source, original Windows and approved Linux x64 artifact locks | Separate reproducible ARM target, startup guard, artifact hash and adapter qualification still needed | Existing Linux x64 payload must not be relabeled or its guard bypassed |
| Web/API/Workers | Source and package locks exist; unified formal release images incomplete | Build same source/locks per architecture after runtime artifact composition | NOT_BUILT / NOT_RELEASE_VALIDATED |
| RAGFlow | Retained v0.27.2 AMD64 candidate; GATE-DEP-01 blocked | Keep an independent AMD64 engine service behind public HTTP if later admitted; optional future ARM build qualification | Candidate stays unconsumed; no engine replacement or startup |

## Reproducible build and package sequence

1. Freeze one source commit, approved per-architecture dependency manifest, gateway
   artifact hashes and build-tool identities. Use approved immutable base images and
   frozen package locks; no release-time downloads with mutable tags.
2. Use native ARM and native AMD CI/build workers for their own runtime qualification.
   Buildx can orchestrate both; emulation may help build preparation but does not
   establish native performance or architecture acceptance. Mac's current desktop-linux
   builder advertises both platforms; this alone proves no application image build.
3. Produce separate OCI archives for `linux/amd64` and `linux/arm64`. Each package includes
   its exact Compose profile, image digests, source/build provenance, SPDX/CycloneDX SBOM,
   licenses/NOTICE, vulnerability disposition and SHA-256 checksums. A multi-platform
   registry index may point to both validated sets; it is not a substitute for archives.
4. Keep engine data volumes outside image archives. Prove populated backup/restore,
   schema compatibility and rollback into newly owned resources before any customer
   architecture migration. Never reuse a live volume under a changed image/platform.
5. Run static checks, adapter contracts, real exact-version Runtime/recovery/authorization
   matrices, readiness, worker restart/Outbox recovery and full Gate A/B requirements per
   architecture. Model/SSO/channel/human visual evidence remains separately named.
6. Mirror only promoted artifacts in organization-controlled storage before first
   private delivery. Push, PR, PROD and real external operations require their own
   authorization. Development success does not close security/mirror/customer gates.

## Development invocation and rollback

The opt-in gate command is:

```sh
python services/workflow-adapter/smoke.py --start-isolated-compose --platform-runtime --arm64-dev
```

It requires an already owned isolated ARM test PG from
`infra/compose.s1-test.arm64-dev.yaml`, `S1_TEST_ARM64_DEV=1` and the matching dedicated
synthetic test DSN on 55433. Keep the original 55432 resource intact. The normal command
without `--arm64-dev` retains the original AMD64 Workflow identity.

The only supported general ARM service entry point is:

```sh
python tools/arm64_dev.py --project armdev-<fresh-run-id> --env-file .local/<owned-run>/compose.env --service keycloak --action config
# After reviewing the safe project/volume summary, use the same arguments with --action up.
```

It validates the project prefix and owned fixture path before Docker, clears inherited
Compose/ARM overrides, checks effective project and explicit volume names, and refuses
existing projects/volumes on `up`. It never prints the interpolated environment. The
isolated Workflow smoke uses the same validated composition seam. Direct base+overlay
invocation without its required marker fails, including a wrong `-p`; even explicit
volume names stay in the `arm64-dev-` namespace rather than the original defaults.
Do not bypass this entry point by manually supplying markers/project overrides. The
marker is an invocation guard, not a security boundary against a deliberate Docker user.
Do not change global `DOCKER_DEFAULT_PLATFORM`. New projects own new volumes.
Rollback selects the original profile for fresh resources and retains existing evidence,
containers, volumes and backups. Do not use prune, volume deletion or image relabeling.
