# Local real-login and model manual-test preparation

Status: **PASS_WITH_LIMITATIONS — PREPARATION ONLY**, 2026-10-08.
Task branch: `codex/s6-local-manual-model-20261008`.
Verified clean starting commit: `2301123f2e60ad44303501b5fdf3c614dc3f717b`.

## Scope and authority

The coordinating user requested the shortest local manual-test path, with the Human
entering a real model API Key through Web, in parallel with Channel governance. Initial
authorization was read-only. The coordinator subsequently supplied a verified isolated
worktree and authorized the decision packet/CR and independent preparation files under
`tools/local_acceptance/` and `infra/local-acceptance/`. No service, browser, real
credential, paid model, supplier data, main-worktree write or global Git change follows.

The integration owner retains shared authorization catalogs, migration allocation, main
composition, protected Provider files and baseline/dependency locks. The starting isolated
worktree contains no dirty paths, copied runtime dependencies, `.local` state or protected
Provider drafts. The primary checkout's 42 observed modified/untracked files are protected;
they were inspected read-only and are not reproduced, staged or edited here.

Sources read: AGENTS; Baseline README and relevant Product/Domain/Architecture/Access
Control/UI/Frozen UI/Tech Stack/Dependency/Execution/DoD; CONTEXT and historical protected
PROJECT_STATUS; ADR identity/authorization/PostgreSQL boundaries; current C5/CR003 and Mac
ARM records; V1 reuse-first plan; CR-S5-RMD-001 A3; CR-S6-001; model configuration closure;
model governance, Business Analyst and access contracts; formal model-page mapping;
identity/OIDC/bootstrap, model metadata, Analyst/runtime and protected Provider source.
P0 > P1 > P2 > P3 > P4 > P5 was retained. No source authority was silently redefined.

## Concrete findings and proposed shortest path

- Existing Web OIDC Code+PKCE/state/issuer and backend introspection can be reused.
  Compose's HTTP Keycloak port cannot satisfy the production HTTPS issuer guard.
- A fresh owned platform DB and Keycloak DB/realm are required. The existing bootstrap
  expects an already enabled, exactly bound Human; safe explicit operator preparation
  is needed before the first ordinary authenticated request. No automatic first-login
  administrator or expansion of bootstrap grants is proposed.
- The real model page stores only `credential://` metadata. Existing secret/test UI
  examples are synthetic, and the approved S6 metadata boundary has no secret store.
- A3 already authorizes real-provider evidence/adapter development. The remaining
  implementation cannot label real output `test_adapter` or bypass SQL evidence guards.
- The smallest existing real question/answer is owner-only Business Analyst with
  synthetic input and no confirm/freeze/action. Full AgentRuntimeServices, publication
  and availability remain distinct; Calendar/Channel/all V1 gates are not prerequisites
  for this narrow Analyst/manual-test result.

Decision artifact: [CR-S6-LOCAL-MODEL-001](CR-S6-LOCAL-MODEL-001-web-secret-test.md).
It recommends a TEST process-memory secret store (restart requires user re-entry), exact
new independent rights/HTTP semantics, verified HTTPS/identity initialization, and precise
four-file protected release. It records supplier/tariff/budget/egress as still unapproved.

## Acceptance of this preparation checkpoint

Deliver a reviewable CR and a pure, read-only public-configuration preflight with safe
example configuration. It must neither contact services nor read secret files, launch
commands, install trust, grant rights, migrate, save keys or imply real readiness. Reject
unexpected/secret fields and unsafe/shared configuration; accepted shape remains explicitly
gated. Use only standard-library isolated tests. Do not implement dependent product work.

Files owned here are the two task documents, `tools/local_acceptance/preflight.py`,
`tools/local_acceptance/test_preflight.py` and `infra/local-acceptance/profile.example.json`.
Local checkpoint staging may name only these paths in the isolated worktree. No push/PR.

## Validation and handoff

- The implementation subagent ran the pure standard-library unit suite: **9 tests PASS**
  (0.012 seconds). It covers closed objects and secret-field rejection, TEST/synthetic-only
  transport, duplicate/nonstandard JSON, loopback/resource/port isolation and exact
  HTTPS/realm URI shape. No socket, subprocess, service or secret was used.
- Running the safe example through the CLI returned `PREPARED_WITH_GATES`, six explicit
  unresolved gates, `real_calls_allowed=false` and
  `NO_REAL_TLS_LOGIN_OR_PROVIDER_EVIDENCE`. It validates shape, not DNS, certificate
  trust, actual port availability or real resource ownership. The `.invalid` domains
  and example labels are intentionally not a ready deployment configuration.
- `PYTHONDONTWRITEBYTECODE=1 python3 tools/validate_baseline.py`: **PASS**. Host
  interpreter reports Python 3.9.6; this standard-library preparation check does not
  qualify or replace the approved application Python 3.12.7 runtime.
- No Ruff/mypy executable is available on the current PATH; those checks were not run
  or installed. Full API/frontend, PG, build and browser suites were not run because
  this checkpoint changes no application, contract implementation or deployment runtime.
- The isolated worktree contains only the five owned new paths. Shared catalog/main/
  migrations/Provider/baseline/locks were not edited. The primary checkout is concurrently
  changing under its integration owner; its status is not claimed unchanged by this task.

Reproduce the static checks from the task checkout (no secret-bearing file as input):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools/local_acceptance -p 'test_*.py'
PYTHONDONTWRITEBYTECODE=1 python3 tools/local_acceptance/preflight.py infra/local-acceptance/profile.example.json
PYTHONDONTWRITEBYTECODE=1 python3 tools/validate_baseline.py
```

No real TLS, login, DB migration/bootstrap, key provisioning, provider connection,
model quality, Agent runtime, browser/visual or V1 acceptance has run. The
source/protection boundary has no unresolved conflict; missing HTTPS/owner inputs and
CR/operator decisions are named prerequisites. Scoped staged names/full diff and
whitespace review precede the local checkpoint; no push/PR or main-index operation.

Next ready: coordinator reviews the packet and obtains only its new authority/operator
decisions; integrator allocates shared changes and releases protected snapshots explicitly.
Independent preparation may continue within its assigned files. Stop at this checkpoint.
