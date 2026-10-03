# Approved Linux x64 forwarding target

Authority: CR-S5-RMD-001 A2. Gateway wire/version remains 1.1.0. The Linux artifact
has its own exact payload identity and startup platform guard; original Windows
1.0.0/1.1.0 builders, archives and locks are unchanged. Frozen DSH Core is unchanged.

The host performs Git verification and deterministic ZIP packaging with Python
3.12.7; the recorded packaging host is Windows. Actual esbuild runs in the approved
Node 24.13.0 Linux/amd64 image with no network, read-only source/tools, and only a
fresh output mount. This is an explicit cross-target build, not a claim that the
host Python or Git ran inside Linux. Source origin/tag/HEAD/clean tree, package
manager, build-tool hashes, tracked input closure and builtin-only Node imports
are checked. Provenance retains source blob IDs, script hashes and license closure.

Place the approved esbuild and linux-x64 0.28.1 archives in an offline directory.
`prepare_tools.py` checks the approved SHA-512 values before writing a fresh tool
directory. No npm install, download, version selection or runtime dependency is
performed by the build scripts.

```powershell
python services/dsh-gateway/forwarding/linux/prepare_tools.py --archives ARCHIVES --output TOOLS
python services/dsh-gateway/forwarding/linux/build.py --source CLEAN_SOURCE --tools TOOLS --output FRESH_A
python services/dsh-gateway/forwarding/linux/build.py --source CLEAN_SOURCE --tools TOOLS --output FRESH_B
python services/dsh-gateway/install.py --artifact ARTIFACT --sha256 REVIEWED_HASH --output INSTALL
```

The source checkout must be under this repository's ignored local workspace so the
container receives a read-only workspace mount. Reuse only the pinned image already
acquired with A2 approval. Generated archives, tools and raw evidence remain ignored.
The target's lock contains measured hashes from two byte-identical builds, not the
Windows payload identity. `test_build.py` verifies both pins, installation and
Windows refusal of this Linux launcher.

Trusted Python dispatchers/workers accept explicit
`DshGatewayProfile.PLATFORM_FORWARDING_LINUX`; the original Windows profile remains
their default. This is operator composition, never an HTTP field or caller-supplied
hash. Tool/mode/input/receipt/current-authority checks remain unchanged. Both profiles
use exact loopback forwarding, distinct keys and the same durable unknown semantics.

Existing integration fixtures accept explicit `S5_GATEWAY_TARGET=linux-x64` and a
verified `S5_FORWARDING_INSTALL`; absent selection retains the original Windows pin.
The actual Node executable is resolved before constructing the restricted test
environment. This fixes Linux test process discovery without adding inherited keys
or weakening the production worker environment.

Evidence: 31 existing Node public boundary cases passed in the pinned Linux image,
including HTTP/SSE/HMAC, cancellation, unknown, replay and process restart. Three
existing real Linux Gateway/Platform/PG cases passed, including Query and candidate/
ordinary Flowable Start/Task chains. Model and external OIDC remain test substitutes;
this is not full three-business Web/H5, real model, SSO or Gate A/B acceptance.

The Node image security report records 131 scanner findings, including 3 critical
and 56 high. These are scanner findings, not an exploitability conclusion. Findings
must be triaged for formal delivery; no silent image upgrade or acceptance waiver is
authorized. Exact image inventory/report and red/green logs live in the active S5
task's ignored evidence directory. This target is a bounded TEST validation result,
not a normal deployment image or PROD release.
