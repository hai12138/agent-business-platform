# Mac ARM development qualification — 2026-10-08

TASK: diagnose the failed real Runtime gate and qualify native ARM development services.
STATUS: PASS_WITH_LIMITATIONS for native development qualification; S6 remains incomplete.
BRANCH: `codex/mac-arm-dev-20261008`.
Start HEAD: `39ff609adbc0638abd6f4f4cb1784c6def793c2a`.

## Authority and boundaries

The user explicitly requested native development matching the current ARM device,
continued environment validation and product development, while retaining RAGFlow.
The coordinating task explicitly designated this execution thread the sole writer and
authorized an independent ARM development overlay/lock and fresh isolated resources.
The previous implementation thread is idle; the other audit remains read-only.

Apply AGENTS and P0 baseline/ADR > P1 Figma > P2 contracts > P3 code > P4 tests > P5
assumptions. Sources read: baseline README, CONTEXT, protected historical PROJECT_STATUS,
Product/Domain/Architecture/Tech Stack/Dependency/Execution/V1 DoD, ADR index and
0001/0005/0006, Mac resume/pause, GATE-WF-01, V1 reuse-first and S6 complete-delivery,
engine admission/adapter/scan records, existing manifests, locks and gate source.
The repository has no `.agents` or applicable repository skill.

Start verification: 41 protected paths, 42 dirty paths and 9 archived originals match;
five original locks/manifests and two historical backup hashes match. The staged area is
empty. Snapshot: ignored `.local/mac-arm-dev-20261008/start.json`.
No original dirty work, original AMD pin, frozen product/API/permission/schema/Figma,
DSH Core or candidate dependency status is owned by this task.

## Bounded development configuration decision

Use the official ARM64 children of the same versions already evaluated for AMD64.
`infra/images.arm64-dev.lock.json` is qualification-only, not production promotion;
`infra/compose.arm64-dev.yaml` overlays existing Compose explicitly. The original
`infra/images.lock` and Compose defaults remain byte-identical. No global Docker
platform setting or host security configuration changes.

The existing task's PostgreSQL remains on 55432, with its tmpfs and verified snapshots
preserved. The new standalone ARM test Compose uses 55433, a new project and named
volume. Test-only `S1_TEST_ARM64_DEV=1` selects exactly that second disposable target;
the default continues to accept only 55432. Neither mode admits another host, database,
user, URL query/fragment, libpq parameter or inherited PG override. Unknown modes deny.
This is an explicit environment adaptation under the user's authorization, not a
production permission or public contract change. Negative safety assertions remain.

The real Workflow gate has explicit `--arm64-dev`; the AMD default retains its
original immutable image. Both paths require exact images, real Java/PostgreSQL/REST,
restart, task/timer/controlled failures and complete Runtime results. Runtime timeout
stays 180 seconds. Redacted item progress and partial failure output are retained;
timeout never passes and terminates only the gate-owned subprocess group.

## Validation and stopping condition

Initial focused helper/database-safety run: 32 PASS in 0.70 seconds. Final evidence will
record original failures, static checks, ARM identities, owned resources, real gate
results and elapsed time. Tests run serially against the new disposable database.
No general full-suite replay is implied by a focused result.

Stop for a hard gate failure, protected overlap or new authority requirement. C5's
existing PROPOSED CR and calendar qualification remain independent blockers; no new
public contract/permission implementation follows merely from an environment pass.
RAGFlow stays candidate/unstarted; no paid model, external notification, push or PR.

## Completed qualification

The official same-version ARM children are pinned in the independent JSON lock. Actual
Linux image/process identities passed for PostgreSQL 16.15, Flowable REST 8.0.0 with
Java 21, Keycloak 26.7.4 and Node 24.13.0. No service source rebuild or dependency
upgrade was needed for this bounded environment qualification.

| Validation | Result | Elapsed / evidence under ignored `.local/` |
| --- | --- | --- |
| Real Flowable six base groups and all 18 Platform Runtime integration cases | PASS; 0 failures/errors/skips; original 180-second limit retained | Pytest 87.80 s, Runtime process 88.15 s, whole command 120.82 s; `workflow-gate/wf-gate-5dd5893ab67c/result.json`, `platform-runtime.xml`, `platform-runtime.log` |
| Workflow adapter/helper, DB safety, PostgreSQL access/Runtime and model-governance HTTP regression | 73 PASS; 0 failures/errors/skips | Pytest 35.01 s, command 35.39 s; `mac-arm-dev-20261008/core-focused.xml` and log/result |
| Keycloak native public OIDC/JWKS, unauthenticated admin 401, exact running version/image and restart persistence | PASS; owned services stopped, named volume retained | 32.63 s; `mac-arm-dev-20261008/keycloak-arm-evidence-r2.json` |
| Native PostgreSQL named-volume restart and populated synthetic backup/restore into a new owned database | PASS; logical SHA-256 identical; original container unchanged | 2.11 s; `mac-arm-dev-20261008/postgres-arm-evidence.json`, `arm-pg-probe.dump` |
| Node network-isolated fixed-image process | `v24.13.0`, `linux`, `arm64` | 0.16 s; `mac-arm-dev-20261008/node-arm-runtime.log` |
| Ruff for all five changed Python files | PASS | 0.06 s; `mac-arm-dev-20261008/ruff-focused.log` |
| Existing project mypy command and strict changed-file mypy | 563 files PASS; five changed files strict PASS | 6.32 s / 2.23 s; `mac-arm-dev-20261008/mypy-project.log`, `mypy-focused-strict.log` |
| Workflow boundary source scan and negative/false-positive self-test | PASS | `mac-arm-dev-20261008/workflow-boundary-source.log`, `workflow-boundary.log` |
| Baseline validator and diff whitespace | PASS | `mac-arm-dev-20261008/baseline.log`; local Git diff checks |
| S0 validator | PASS_WITH_LIMITATIONS; existing organization mirror and unapproved candidate pins remain | `mac-arm-dev-20261008/s0.log` |
| Protected bytes, archived originals, original locks and historical backups | 41/41, 42/42, 9/9, 5/5, 2/2 PASS | `mac-arm-dev-20261008/protected-before-checkpoint.json`; repeat after local commit |

The ten native PG connect/SELECT samples averaged 0.00859 s, maximum 0.02011 s.
The historical AMD Runtime attempt timed out at 180 s; the new ARM run completed all
18 cases. These observations are not a controlled AMD-versus-ARM benchmark and do not
prove emulation was the sole cause of the earlier timeout.

The new standalone test PostgreSQL remains healthy on 55433 for subsequent authorized
development. Its named volume and synthetic recovery databases are retained. Both
Workflow runs and both Keycloak probes stopped only their own services; their containers,
volumes and evidence remain. The original tmpfs PostgreSQL on 55432 was never stopped,
restarted or repurposed.

## Failed/interrupted attempts preserved

- The first ARM Workflow gate was interrupted by host/tool transport disconnection.
  Five base groups had passed; no final Runtime result was available. Recovery checked
  that no owning Python gate process remained, saved container logs and stopped only
  that gate's two services. It is `INTERRUPTED`, not a Runtime pass. Evidence:
  `mac-arm-dev-20261008/flowable-interruption.json`, original gate
  `workflow-gate/wf-gate-f4b6e480b45e/`; successful rerun used a fresh project.
- The first Keycloak probe received `RemoteDisconnected` during public readiness,
  before any OIDC acceptance assertion. Its failure result and resources remain.
  The local probe added bounded transport-readiness retries, then ran unchanged
  acceptance assertions on another new project; the second run passed. This changed
  no product code or authorization requirement.
- Invoking the entire 563-file set with the API's explicit stricter config reported
  58 existing typing errors in the two attachment test files. They remain untouched;
  no whole-project strict pass is claimed. The existing project command and the five
  changed files under strict checking passed. Failed command/log: `mypy.result.json`
  and `mypy.log` under `mac-arm-dev-20261008/`.
- An initial local preservation probe incorrectly compared nine archived-original
  hashes with current source paths. The documented archive path was then applied;
  all nine archived bytes and all other protected groups match. The initial probe
  result remains in `protected-before-docs.json` for traceability.

## Files, frozen rules and handoff

Owned implementation: `infra/images.arm64-dev.lock.json`, `infra/compose.arm64-dev.yaml`,
`infra/compose.s1-test.arm64-dev.yaml`, the two access DB test files,
`services/workflow-adapter/{smoke.py,gate_support.py,test_gate_support.py}`.
Owned documentation: this record and `docs/deployment/dual-architecture-delivery.md`.
No baseline/ADR/public contract/schema/migration/Figma/permission or original AMD pin
was changed. Existing protected DeepSeek/phase-spike/review/status work remains unstaged.
Local generated evidence, synthetic environment secrets and backups are excluded from Git.
The local qualification manifest records the exact owned source hashes, including the
new diagnostic helper, alongside gate XML/log/result references.

No unresolved Source-of-Truth conflict was selected or implemented. The requested
native development adaptation passed. The full backend suite, paused provider/model
paths, frontend/browser/visual suite, human approval, actual enterprise SSO, paid model
and customer/production integration were not repeated by this environment-only task.
The historical whole-backend result remains separate; 73 focused cases do not replace it.

The two-architecture document is a reproducible build/acceptance plan, not release
archives or image-build evidence. Web/API/Workers release images and an independently
pinned/guarded ARM DSH artifact remain NOT_BUILT / NOT_RELEASE_VALIDATED. RAGFlow remains
the retained AMD64 candidate, unstarted and blocked at GATE-DEP-01; this work did not
replace it, relax its resource/license/security gates or consume its adapter.

CR-S6-C5-001 A1+A2+A3 remains PROPOSED pending explicit scoped approval. Its complete
calendar qualification remains blocked independently of the now-passed ARM environment.
Frozen contract/permission/migration implementation cannot begin before the required
approval and calendar evidence. Overall S6 incomplete, S7 NOT_STARTED, Gate A NOT_PASSED,
Gate B NOT_STARTED and candidate admission gates remain unchanged.

Checkpoint: this record's enclosing local commit; subsequent completion handoff reports
the exact hash and post-commit protection verification. Next ready: use the qualified
55433 ARM test profile for already approved work; resolve C5's scoped CR/calendar gate
and the separate ARM DSH artifact qualification before those implementations. Stop at
this bounded handoff; no push, PR or next phase is started automatically.

## Independent review correction — explicit Compose isolation

Independent review of `f17b985` found one P2: direct base+ARM overlay configuration
retained the default project and could select its original default volumes. The prior
73/18 cases explicitly used new projects and remain valid; no old resource was modified.
User/coordinator authorized this environment safety correction during C5 continuation.

The overlay now requires an invocation marker, gives direct configuration a distinct
`arm64-dev-` name, and explicitly names all three volumes in that namespace. The only
supported general entry is `tools/arm64_dev.py`; it rejects original/invalid projects
and non-owned fixture paths before Docker, clears ambient Compose/ARM overrides,
validates the effective project/volume map and refuses existing project/volume adoption.
The real Workflow smoke uses the same validated seam without changing its project guard,
Runtime list, image identity or 180-second limit. Manual marker/`-p` bypass is unsupported;
the guard does not claim to constrain a deliberate user with direct Docker access.

Validation is non-destructive Compose config plus helper regressions: unmarked default
and wrong `-p` calls fail; supported config names only new volumes; the launcher rejects
the original project and prints no fixture secrets. No engine/container start/stop,
permissions/data deletion or long Runtime rerun is needed for these configuration checks.
Final command/log/XML and static/protection evidence are under
`.local/mac-arm-dev-20261008/arm-isolation-*`. The correction's enclosing local commit is
reported for independent re-review, separate from uncommitted approved C5 work.
