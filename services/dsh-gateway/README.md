# Reproducible DSH Gateway

This is the GATE-DSH-01 standalone direct ToolRuntime boundary, not S5 Agent Runtime. Frozen
DSH Core is untouched. Public contract: `contracts/dsh-gateway.v1.md`; evidence and exact artifact
digest: `docs/tasks/GATE-DSH-01-reproducible-gateway.md` and `artifact.lock.json`.

## Prerequisites and explicit inputs

Validated builder/runtime: Windows x64, Node **24.13.0**, Python **3.12.7**, Git. No global npm
packages, tsx, source tree or node_modules is needed at runtime. Platform tests additionally use
the existing `apps/api/uv.lock`, isolated platform test PostgreSQL and platform pnpm lock.

Acquire official `https://github.com/deepseek-ai/deepseek-harness.git`, tag
`dsh-v0.1.6-alpha.2`, commit `ddefc45fbc7f8e46dd73185e68295696d1297887`. The builder
checks origin, tag, HEAD and clean tracked/untracked status before and after construction.
Use `git -c core.autocrlf=false checkout --detach COMMIT` in a fresh checkout. The exact
upstream pnpm 11.7.0 lock is copied into the artifact. Only two upstream-locked build packages
are acquired; full workspace npm installation is not necessary for this artifact.

Commands below use operator-chosen fresh directories SOURCE, TOOLS, OUTPUT, INSTALL and STATE;
do not paste these placeholder names as if they were an existing configured deployment.

```powershell
python services/dsh-gateway/bootstrap_build_tools.py --download --output TOOLS
python services/dsh-gateway/build.py --source SOURCE --tools TOOLS --output OUTPUT
```

Bootstrap downloads only official registry esbuild 0.28.1 and @esbuild/win32-x64 0.28.1 archives,
verifies frozen SHA512 integrity, records actual SHA256, then extracts. Build re-verifies archives
and installed files. No install scripts run. For fully offline build transfer the clean Git source
(including tag/object provenance), Node/Python runtime distributions, this repository's Gate
scripts/source and those two validated archives:

```powershell
python services/dsh-gateway/bootstrap_build_tools.py --archives SAVED_ARCHIVES --output TOOLS
python services/dsh-gateway/build.py --source SOURCE --tools TOOLS --output OUTPUT
```

The build uses public DSH entrypoints and bundles their tracked source closure, disallowing
untracked/non-reviewed inputs and external non-Node imports. Archive entries are sorted, stored
uncompressed, fixed timestamp/mode. Build wall-clock time lives in a separate receipt, so two builds
have identical archive bytes. Provenance includes source timestamp, exact lock and script/input
hashes and the complete 13-package bundled closure. Source-private types are not exposed to Platform.

## Offline installation and run

Obtain expected SHA256 from the independently reviewed `artifact.lock.json`, not from the received
archive itself. Installer checks archive SHA, safe entries, content manifest and frozen provenance
before writing anything and refuses existing output directories.

```powershell
python services/dsh-gateway/install.py --artifact ARTIFACT.zip --sha256 EXPECTED_SHA256 --output INSTALL
node INSTALL/gateway.mjs 8765 services/dsh-gateway/bindings.example.json STATE
Invoke-RestMethod http://127.0.0.1:8765/health
```

Inject **DSH_GATEWAY_CONTEXT_KEY** via the deployment secret mechanism: exactly 64 lowercase hex
characters representing 32 random bytes, shared only with the trusted Platform Adapter. It is
mandatory, never defaulted, logged or committed. This is the sole Gateway secret environment input.
Bindings and state directory are explicit CLI arguments; no hidden developer environment is needed.
Run under a dedicated local OS account with private state/configuration; server listens on loopback
only. Do not expose the port remotely. Node's own runtime/license distribution is an explicit
delivery prerequisite, not bundled in the ZIP. Preserve its upstream notices when distributing it.

## Verification

```powershell
$env:DSH_GATE_SOURCE = 'SOURCE'
$env:DSH_GATE_TOOLS = 'TOOLS'
# S1_TEST_DATABASE_URL: existing isolated platform test database, not Keycloak/Flowable.
uv run --frozen --project apps/api pytest services/dsh-gateway -o 'pythonpath=apps/api apps/api/tests' -o addopts='' -q
```

Tests build/extract and launch the artifact without source/runtime npm dependencies; exercise
HTTP/SSE, platform Adapter and existing S4 Service/Repository contracts. S4 registration fixtures
use existing controlled contract-test authority; actual dispatch uses the real packaged DSH tool.
This does not promote a new production capability or change S4 admission semantics.

To repeat SDK regression separately in the frozen source with its already locked test dependency
installation: `node node_modules/vitest/vitest.mjs run packages/sdk/protocol/tests/transport.spec.ts
packages/sdk/client/tests/sdk-client.spec.ts packages/sdk/server/tests/server.spec.ts` (one command).
That source-only development dependency tree is not needed or distributed in the Gateway artifact.

## Deliberate limits

Only conformance Query/Action tools; no real business side effect, model provider, prompt session,
conversation, routing, Agent Builder, token streaming or PROD readiness. No Linux/macOS build claim,
multi-host secret transport, distributed execution registry, durable volume failover or load test.
These constraints do not weaken the bounded S5 prerequisite: reproducible artifact and tested wire.
Do not infer SDK hard cancellation, transaction rollback or exactly-once external effects.
