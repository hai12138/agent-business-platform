# W22-a — dual architecture / offline installation static checklist

Status: **PASS_WITH_LIMITATIONS** for the read-only inventory, checker and synthetic tests.
Entry `d746acf64b69fe664e414bd724ce3857e5b0f6a1`, branch
`codex/deepseek-connection-20261012`. **Fresh AMD64/ARM64 customer installation NOT_VERIFIED**;
no release archive or new installation is produced by this package.

## W19 read-only context check

The representative release page still displays the complete customer context:

> 发布与运行
>
> 当前能力状态
>
> 生产版本发布、回滚和完整渠道管理尚未开放。您可以查看测试环境中的业务实例和 Agent；本页暂无发布统计。
>
> 您可以前往下方相关页面继续查看。
>
> 入口：业务实例、Agent 中心。

The amber unavailable-state paragraph is retained. Only the separate delivery/acceptance
sentence was replaced by a related-page next step; missing functionality is not concealed.
No W19 correction or UI edit is needed in this task.

## Sources and boundaries

AGENTS, canonical README, CONTEXT, historical PROJECT_STATUS, Tech/Dependency/DoD/Execution
baselines, ADR index and 0005/0006, reuse-first plan, existing
[dual architecture plan](../deployment/dual-architecture-delivery.md), Mac ARM qualification,
base/ARM/test/local-acceptance Compose and public example profile, image/mirror locks,
DSH locks/build/launcher/install source, API/package locks and fresh-schema installer/manifest.
P0 > P1 > P2 > P3 > P4 > P5 applies. No dependency promotion or new platform requirement.

Only public repository source/metadata is read. No `.env`, real secret/master/credential,
customer DB, Docker/VPN/security configuration or remote registry is inspected. No Docker
command, download, image build, service/container start/stop/cleanup, migration apply,
budget renewal, real Provider call, deploy, push or merge. The W04 31 paths retain fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89` and remain unstaged.

The command channel disconnected during one initial read batch; no commands/files from
that batch were applied. One delayed read-only HEAD probe recovered, then source reads
and tests ran normally. This is not Docker/DNS troubleshooting.

## Dependency / architecture matrix

“Recorded native” below means the existing source lock and dated qualification record,
not a new remote-manifest or running-process inspection. Declared platforms alone do not
prove physical native execution, complete offline bytes or production qualification.

| Dependency | AMD64 | ARM64 / Apple Silicon | Current delivery gap |
| --- | --- | --- | --- |
| Platform, Keycloak and Flowable PostgreSQL | `images.lock` declares linux/amd64, exact 16.15-alpine3.24 by digest; base Compose explicitly selects amd64 | Independent official same-version ARM child, three separate DB/volume paths; recorded native dev qualification | ARM lock is `qualification_only=true`, `production_consumption=false`; not a customer promotion/migration. |
| Keycloak 26.7.4 | Immutable original index/ref with explicit amd64 execution | Separate ARM child and recorded native OIDC/JWKS/restart qualification | No fresh installation/enterprise federation acceptance; base uses start-dev, local acceptance uses the bounded HTTPS start profile. |
| Flowable REST 8.0.0 / public Python adapter | Immutable amd64 ref/public adapter qualification | Separate ARM child and recorded native engine/Runtime qualification | Local-acceptance Compose omits Flowable; it is a limited API/identity profile, not a complete workflow install. |
| Node 24.13.0 | Linux/amd64 build ref pinned in DSH artifact lock | Official ARM child in dev lock; historical native Linux and host Darwin ARM records | ARM Node does not qualify an ARM DSH payload. No new process test performed. |
| DSH Gateway 1.1.0 / frozen Core 0.1.6-alpha.2 | Measured **linux-x64** artifact lock; both builder and launcher guard `process.arch === x64` | No ARM artifact/guard/qualification in this tree. Explicit amd64 container emulation or separate amd64 service would need its own review/testing; none selected/enabled here | Do not relabel x64, reuse its hash for ARM or bypass its guard. Packaging host win32 is distinct from the linux-x64 build/target. |
| Python 3.12.7 / FastAPI 0.141.1 / PyCasbin 1.43.0 | Exact app locks; FastAPI/Casbin pure Python wheel metadata | Host Darwin ARM qualification exists; pure Python does not prove a Linux ARM app image | Python/Web/API/Worker release images and approved base/container composition are not built here. |
| Psycopg binary 3.3.6 / PyCA cryptography 50.0.2 | Linux x86_64 wheel metadata in uv.lock | Linux aarch64 wheel metadata in uv.lock; existing Mac ARM qualification separately recorded | Availability/pins are not target Linux ABI/runtime/security or offline wheel-cache acceptance. No wheel download/installation. |
| React 19.3.0 / TypeScript 6.0.3 / Vite 8.3.0 / bpmn-js 18.28.0 | Same frozen source/package locks; Web output is static JS/assets | Same source path; pnpm lock includes Linux x64/ARM64 Rolldown/LightningCSS native build bindings | Installed Mac build tools are not both Linux build workers or complete offline native dependency caches. No new framework/version choice. |
| RAGFlow | Retain **v0.27.2 AMD64 qualification direction** from the existing plan | Keep independent AMD64 engine/public HTTP direction if later admitted; no established ARM support | `candidate_pin` remains unconsumed, manifest pin/license/security/adapter/resource gates pending. Not replaced and not added to startup. |
| LiteLLM | Candidate, no consumable pin | Unknown/unqualified | Not a startup dependency; no fabricated image/platform/version. |

Base Compose explicitly runs all five core service entries as amd64, so use on an ARM host
would be foreign-platform execution, not native. The validated ARM overlay changes those
entries to same-version ARM children and isolates projects/volumes. The Mac local-acceptance
profile hardcodes ARM64 with image variables resolved by its existing guarded launcher.
It is not an amd64 customer package. This task never invokes that launcher or reads its env.

## Concrete packaging / installation gaps

1. No Web/API/Worker production Dockerfiles or complete app release Compose/offline bundle
   manifest were found in this source tree. The base file is a core-dependency profile;
   do not impose imagined app-service names as new requirements on normal development.
2. No two target OCI archives, complete Python/npm/native caches, gateway/installer closure,
   checksums, SBOM/NOTICE/security dispositions or target-specific fresh-machine evidence
   were supplied. Actual archive presence/bytes are **unverified**, not inferred from locks.
3. `infra/mirror-manifest.yaml` has three null organization targets / pending promotion.
   The first-private-delivery mirror gate is not closed by public digest pins.
4. ARM DSH artifact missing. RAGFlow/LiteLLM admission remains separately blocked. Large
   engine images are not pulled, rebuilt or substituted to make this checklist pass.

### Migration source / installer coverage

Current tree has **68 .up.sql files**, highest present **0072**. The public local installer
manifest has **64 entries**: 0001–0059 and 0061–0065. All 64 text-normalized SHA-256 values
match; no duplicates or registered-file omissions. The installer explicitly rejects a
different count/order, so merely appending files would not update its approved contract.

Present but unregistered:

- `0069_model_registry_enable.up.sql`
- `0070_installation_admin.up.sql`
- `0071_model_configuration_binding.up.sql`
- `0072_encrypted_model_credentials.up.sql`

Numbers **0060, 0066, 0067, 0068 are absent**, not holes to auto-fill. S7 coordination reserves
0066/0067 in other work; old draft numbers are not authority to synthesize SQL or merge paths.
Current feature migrations have independent runners; encrypted storage separately requires
0072 and an explicitly supplied private installation master. Existing host activation evidence
is not a fresh install manifest. Review the intended fresh-install feature snapshot, owning
records, prerequisites and backup/restore before changing installer scope/order. No file or
checksum/order is changed, applied or automatically inferred here.

## Checker / tests

New `tools/offline_bundle_check.py` uses the standard library only:

```sh
python tools/offline_bundle_check.py --repository
python tools/offline_bundle_check.py --bundle tests/fixtures/offline_bundle/consistent-arm64.json
```

The bundle argument is **public, secret-free JSON projection**, not full interpolated Compose
output: schema_version=1, target_platform, services and artifacts. Services declare image,
actual platform, depends_on and optional explicit emulation/runtime_artifacts. Artifact rows
declare kind=image/gateway, reference, exact version, platform, relative file and archive SHA.
OCI manifest digest and archive SHA are different identities. The sample uses fictional
example.invalid identities and synthetic hashes; it is not a real deliverable manifest.

Checks: immutable image/digest and exact recorded version (a digest-pinned family tag is
allowed), archive metadata/hash/path, target/artifact platform consistency, explicit emulation,
declared Compose dependency presence, referenced offline artifact coverage/duplicates/unused
extras, unknown architecture, gateway ZIP not substituted for image, and manifest/SQL coverage
and hashes. Unknown remote metadata stays unknown; emulation never becomes native. Partial
development profiles are allowed; required dependencies come only from their declaration.

Exit 0 = static consistent **PASS_WITH_LIMITATIONS**, never install/runtime qualification;
1 = failed metadata/reference rule; 2 = unreadable/invalid/duplicate-key metadata. Diagnostics
contain stable codes and actionable hints, no invalid field values or environment content.
`.env` paths reject before file read. No archive body, Docker, remote registry, runtime command
or general YAML parser/interpolation is used. The finite Compose source scanner only observes
this repository's image/platform/alias/dependency lines and is explicitly not effective config.

**20 synthetic tests PASS**, zero skips. Ruff/format and strict mypy with existing namespace
package discovery (`--explicit-package-bases`) PASS. Initial mypy used two module names for
the namespace and was corrected in invocation; no new package/config/type suppression.
Repository/static fixture commands return PASS_WITH_LIMITATIONS, correct limits and the four
migration omissions; baseline, diff/link and protected-hash checks pass. Evidence stays ignored
under `.local/w22-static-20261012/`. No image build, real installation, runtime, DB or UI test
is claimed or repeated by this package.

## Minimum fresh-machine acceptance / separately authorized actions

Freeze/review exact source and per-target dependency/artifact/installer inventory first;
resolve missing app images, ARM DSH or explicit foreign-service plan, candidate and mirror
gates. Then on separately owned native amd64 and arm64 machines: verify archive bytes/digests,
load with no registry fallback, validate the exact effective Compose under owner-provided
private configuration, prove process architecture, apply only the reviewed fresh schema,
initialize identity/admin/master through existing explicit gates, and run health plus typed
authorization/runtime/restart/backup/restore/upgrade/rollback acceptance. A third-business,
real SSO/model/channel and Human visual evidence remain their existing gates.

Pull/build/mirror, new resources, private config/master/backup creation, real DB migration,
service start/load and any external call need their separate scope/resource/security approval;
supplier calls need a new finite window/budget. Do not use this checker as authorization.
Only checker, tests, synthetic metadata fixture and this record are committed. Stop after this
static small package; no full-product installation or architecture promotion follows.
