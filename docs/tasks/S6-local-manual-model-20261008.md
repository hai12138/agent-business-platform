# Local real-login and model manual-test preparation

Status: **PASS_WITH_LIMITATIONS — independent synthetic implementation checkpoint**, 2026-10-08.
Task branch: `codex/s6-local-manual-model-20261008`.
Verified clean starting commit: `2301123f2e60ad44303501b5fdf3c614dc3f717b`.

## Approved continuation

Preparation checkpoint `b9669bc7aca0bcb910cbfea0036d3227d878711c` was clean. The
coordinator then relayed the Human's explicit “批准” for the CR's three development
items: independent credential/test rights, ephemeral TEST Web secret handling, and
preservation-based four-Provider-file integration. Actual trust/identity initialization,
real key entry, provider/budget/egress and paid requests remain unapproved.

Owned implementation files: the independent `apps/api/agent_platform_api/model_credentials/`
package and scoped tests, new Web model-credentials client/tests and RealModelCredentials
component plus narrow RealModelRegistry integration, this record/CR and standalone
contract, and preparation/integration artifacts under tools/local_acceptance and
infra/local-acceptance. Public authorization catalog/middleware, main, formal migrations
and baseline/locks remain integrator-owned. Storage SQL is a review-only unnumbered
artifact, never registered/applied here. No main-source edit or main-index operation;
the isolated Web validation's shared temporary-cache side effect is recorded below.

Read-only preserved Provider source SHA-256 at continuation (main checkout):

| Path | SHA-256 |
| --- | --- |
| `apps/api/agent_platform_api/provider_boundary.py` | `eabd0e244bde66c445ca421a0fff0c3b61e2adf65e0cabf70089f4dfe21a65dd` |
| `apps/api/agent_platform_api/provider_http.py` | `3d11be95c689536bdffdea506d8ce19826b9a14ef7f614126a6c18b9ff777f43` |
| `apps/api/agent_platform_api/deepseek_protocol.py` | `44fafe0d53143de985505b4e0a4ad51a7353ed6054f75d929c48935e90b84c9d` |
| `apps/api/tests/test_deepseek_protocol.py` | `9f9854eb6ee3ad773d32eb389e78f6a5bb2066a9120db5cd53b3762e13b6aafa` |

No Provider source is copied/modified yet. After the integration owner's Channel
checkpoint `86f33a6499454c6ba77c57e13ee835367e6a7b60`, the coordinator supplied the
approved archive manifest. All four archived file hashes were independently verified
against the table above. Snapshot availability is no longer a blocker. The new
independent boundary uses explicit synthetic transport until shared integration is reviewed.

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

## Historical preparation-checkpoint acceptance (b9669bc)

Deliver a reviewable CR and a pure, read-only public-configuration preflight with safe
example configuration. It must neither contact services nor read secret files, launch
commands, install trust, grant rights, migrate, save keys or imply real readiness. Reject
unexpected/secret fields and unsafe/shared configuration; accepted shape remains explicitly
gated. Use only standard-library isolated tests. Do not implement dependent product work.

Files owned here are the two task documents, `tools/local_acceptance/preflight.py`,
`tools/local_acceptance/test_preflight.py` and `infra/local-acceptance/profile.example.json`.
Local checkpoint staging may name only these paths in the isolated worktree. No push/PR.

## Historical preparation-checkpoint validation (b9669bc)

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

Historical next ready: coordinator reviews the packet and obtains only its new authority/operator
decisions; integrator allocates shared changes and releases protected snapshots explicitly.
Independent preparation may continue within its assigned files. Stop at this checkpoint.

## Approved development checkpoint — implementation and evidence

Outcome: **PASS_WITH_LIMITATIONS** for the independent synthetic credential slice.
This section supersedes the historical preparation-only stop after explicit development
approval. It is not a claim that the user's real local manual-test goal is complete.

Delivered files: nine modules under `apps/api/agent_platform_api/model_credentials/`,
four scoped API test files, Web `model-credentials.ts`/tests and `RealModelCredentials.tsx`
with narrow `RealModelRegistry.tsx` integration, `contracts/model-credentials.v1.md`,
and the integration README/unnumbered SQL/restrictive rollback note. No installed
dependency, formal migration, shared catalog/main, existing provider source, baseline,
Figma board or permissions were changed. No services, browser, DB or supplier ran.

Implemented behavior:

- Password entry is TEST/HTTPS-only, cleared on completion/cancel/denial/session change,
  has no local/session storage, and creates a revision/generation/owner-bound reference.
- Process memory holds at most 10 entries with a validity TTL of at most 30 minutes;
  restart/expiry requires re-entry. Expired bytes are pruned on later store operations,
  so an idle process has no 30-minute memory-retention guarantee. Current owner and
  independent policies are checked on every operation.
- Durable metadata/receipt/outbox contains no key, key-derived hash, raw reason or
  upstream content. Request reason is discarded; fixed audit descriptions are enforced
  by service, repository and candidate SQL. Error/result codes are finite and redacted.
- An independent committed-binding read is required before staged material activates;
  nested HTTP transaction success alone cannot activate a key. Revoke removes local
  resolution even if a subsequent database outcome is uncertain.
- A worker first commits an unknown single-attempt fence, then checks current rights
  and material before synthetic transport. A consumed slot never decreases on later
  denial/expiry; repeated workers and GET refresh cannot dispatch again. Normal assembly
  injects no transport, so it remains unconfigured and cannot call a supplier.

Validation used the existing approved Python 3.12.7/Node toolchain read-only, with
Python bytecode and caches disabled and all later Web caches/build outputs isolated.
No install, dependency update, real secret lookup or network test was performed.
The final test counts and local commit are recorded in the handoff. Supporting runs:

- Existing model governance domain and authorization regression: **98 PASS**.
- Web full suite before the final decoder/text tightening: **85 files, 630 PASS**;
  final focused suite: **95 PASS**. Full TypeScript and scoped ESLint passed after
  that tightening. Production build passed before the final text/decoder-only change,
  with the existing chunk-size warning; no later build was claimed.
- Final combined credential checks: **207 PASS** (37 core, 84 API, 10 authority,
  76 repository). All are synthetic/unit or socketless ASGI checks, not actual PG or full
  AccessMiddleware integration. Independent reviews and root cross-layer review found
  and repaired reason leakage, cross-generation replay, transaction-fake rollback,
  consumed-attempt regression and nullable SQL CHECK semantics.
- Preparation's **9 tests PASS** and `tools/validate_baseline.py` **PASS** remain valid.
  Scoped Ruff and format checks passed for all 13 Python files; strict mypy passed for
  the same 13 files. Final whitespace/staged reviews precede the local commit.

Reproduce application checks using the existing approved environment from this checkout:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=apps/api:apps/api/tests python -B -m pytest -o addopts= -q -p no:cacheprovider apps/api/tests/test_model_credentials.py apps/api/tests/test_model_credentials_api.py apps/api/tests/test_model_credentials_authority.py apps/api/tests/test_model_credentials_repository.py
ruff check --no-cache apps/api/agent_platform_api/model_credentials apps/api/tests/test_model_credentials*.py
ruff format --check --no-cache apps/api/agent_platform_api/model_credentials apps/api/tests/test_model_credentials*.py
mypy --strict --follow-imports=silent --no-incremental --cache-dir=/dev/null apps/api/agent_platform_api/model_credentials apps/api/tests/test_model_credentials*.py
```

Workspace limitation: the first Web Vitest run used a whole-directory dependency link
and may have created/removed transient Vite config files in the shared ignored
`apps/web/node_modules/.vite-temp` directory. It was then changed to local dependency
directories/per-package links and `--configLoader runner`; subsequent output stayed
isolated. No main source or tracked file was changed. The empty shared cache directory
was not deleted because the integration owner controls shared state. This is reported
as a cache side effect, not hidden behind a claim of zero main filesystem writes.

Remaining integration is concrete: new catalog actions plus authoritative registry and
credential facts for `/v1/access/decisions`, closed outer HTTP admission/body/redaction
handling, allocated and actually tested PG migration, and opt-in single-process main
assembly. Missing facts currently keep Web controls closed; adding names alone is
insufficient. The review-only SQL has not executed, so its runtime behavior is unproven.
These changes belong to the serial shared integrator.

Remaining real/manual work: owned HTTPS/identity/DB launch and explicit Human binding/
TEST grants; verified operator provider/model/price/currency/budget/egress record; real
attempt reservations/destination guards; derivation from the verified Provider snapshots;
and additive Analyst real-provider evidence. The initial Business Analyst path avoids
Calendar, Channel and full AgentRuntimeServices prerequisites. User API key entry,
paid calls, real login and browser/visual acceptance have not happened and are not
authorized by a development test passing.

Conflicts: no unresolved source-of-truth conflict. Snapshot access no longer blocks.
Next ready: integration owner reviews the explicit shared-change checklist and this
local checkpoint, then continues the same manual-test slice without treating synthetic
evidence as real connectivity. No automatic next phase, push, PR or production action.

## Targeted independent-review corrections after 8d6b5d1

The coordinator requested fixes for one P1, two P2 findings and an inaccurate retention
claim. The isolated checkout was clean on `8d6b5d10438294eec5d661a8c80d0d4c4b246227`.
The shared integration owner paused secret admission and did not concurrently edit this
slice. AGENTS/start-gate records, existing model governance authorization, Access Control
Baseline SELF ownership, the approved CR and the new contract were checked again.
This is a correction within the approved development scope; no new grants, public
route, dependency, main composition or formal migration is introduced.

- P1: parent Registry authorization now retains the existing model governance resource's
  ownerless facts. Only `model_credential` receives the immutable credential owner. A
  proposed provisioning owner cannot satisfy parent Registry SELF authority. Regression
  checks cover read/update SELF denial and actual provision/revoke denial despite owned
  child grants, with no metadata/binding/receipt mutation.
- P2: changing or clearing the registry reference no longer traps the legitimate owner.
  Revoke preserves the complete current registry configuration and disabled flag;
  explicit reprovision requires current grants/CAS and creates a fresh generation/ref.
  The review SQL distinguishes exact provision reference binding from configuration-
  preserving revoke. Owner, history, generation and stale-revision defenses remain.
- P2: disabled TEST registries allow authorized credential read/revoke from the existing
  page. Provision and new tests remain disabled. Historical/PROD write restrictions
  remain; no history-results UI was added.
- Retention correction: 30 minutes is an enforced validity limit, not a physical memory
  deletion deadline. Pruning is lazy on subsequent store operations; an idle process
  may retain expired bytes until a later operation or exit. UI, contract, store comments
  and task/CR/integration text now state this accurately. No scheduled cleanup or
  managed-memory zeroization is claimed.

Validation is limited to relevant credential/authority/repository/UI cases and scoped
static checks: **178 backend tests PASS** (63 core, 14 authority, 101 repository),
**113 focused Web tests PASS**, full TypeScript and scoped ESLint PASS, scoped Ruff/
format/strict mypy **6 Python files PASS**. The added UI cases use server-rendered
markup and command doubles, not browser lifecycle evidence. No unrelated full suite,
production build or real integration was rerun. Commit SHA is in the handoff. All tests use synthetic
material and transport/DB doubles; no provider, real secret, browser, PostgreSQL or
service startup is authorized or performed. The prior shared-cache limitation remains
historical; this correction uses the already isolated Web test runner. No source conflict
or additional authority blocker was found. Shared PG/middleware/body-limit/no-store/
error-redaction/single-process and real manual-test requirements remain unverified.

Next ready: the integration owner applies this correction together with the original
checkpoint and reviews the source-of-truth-safe authorization and recovery changes before
enabling any credential endpoint. Stop after the local corrective checkpoint.

## Shared integration continuation

The three isolated commits were cherry-picked as a054797/6337d91/7597183 on the main
task branch. `S6-model-shared-integration-20261008.md` is the current implementation
record for catalog/middleware/PG/launcher integration and its limitations. The historical
isolation-only statements above describe that earlier checkpoint, not current readiness.
