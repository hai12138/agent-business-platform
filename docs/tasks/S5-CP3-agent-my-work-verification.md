# S5 closure CP3 — exact Agent shared My Work verification

Authority: direct human approval of CR-S5-CLOSURE-001 A on 2026-10-04, limited to
CP3 implementation, authentication routing, relevant tests and a local checkpoint.
Branch: `codex/s5-remediation-real-test-delivery`.
Verified start HEAD: `53b70c2f5236996e80f9d6bb1956c30200958902`; no rollback/reset.
Status: PASS_WITH_LIMITATIONS for CP3 only. Overall S5 remains FAIL;
Gate A NOT_PASSED, Gate B NOT_STARTED. No automatic next phase.

## Start gate and preservation

AGENTS startup, current closure/CR, task-triggered frozen baselines, ADRs, contracts,
frontend mapping and formal Figma U03 `50:244` were read. Repository Source-of-Truth
order was preserved. The earlier closure writer was idle and explicitly ceased
writes/tests; existing Vite and previous test resources were not changed.

Ignored evidence root: `.local/s5-cp3-20261004/`. `protected-start.json` records
the original 37 protected files plus four paused model files below, SHA-256s,
actual branch/HEAD and capture time. All 41 were rechecked unchanged and excluded
from staging. Historical audit/matrix/raw evidence and PROJECT_STATUS remain intact.

- `apps/api/agent_platform_api/provider_boundary.py` — pre-existing modified.
- `apps/api/agent_platform_api/provider_http.py` — pre-existing modified.
- `apps/api/agent_platform_api/deepseek_protocol.py` — pre-existing untracked.
- `apps/api/tests/test_deepseek_protocol.py` — pre-existing untracked.

Model adaptation and its four dedicated test modules were not continued. No real
secret, personal environment, credential store or external model was accessed.

## Implemented boundary

- One additive GET `/v1/agent-runtime-configurations/{configuration_id}/my-work`:
  required `channel`, required discriminated `kind`, optional UUID `after_id`;
  no caller Business/actor/environment/page-size authority. Fixed shared page size 100.
- `AgentMyWorkService` admits ordinary current Human entry, re-resolves exact
  publications/dependencies against immutable Agent references, derives exact
  Business/version pairs and intersects shared current Runtime per-row permission.
  One existing platform transaction/security latch covers those checks.
- Original Task/Instance IDs, completed states, history, receipts and underlying
  cursors are retained. Sparse pages preserve the shared cursor; no inaccessible
  totals or alternative Agent Task state/store exists. Assembly grants no privilege.
- Authentication special-cases only this exact GET; administrative routes and
  Task Action current authorization are unchanged. No model/dispatch/business write
  is reachable from this reader; existing authorization auditing remains.
- Typed Web Repository/Service validates closed source metadata on every page,
  snapshots selected entry facts, follows empty pages, rejects repeated cursor,
  metadata drift or incomplete over-ceiling reads rather than return partial success.
- Existing API-mode Agent My Work selects exact ordinary discovery entries, reuses
  shared Runtime UI/detail/timeline/actions and clears reads on Agent/version/identity
  changes. Portal carries exact selection context; H5 uses existing routes. Global
  My Work remains global. No JSX hardcoded product data or preview fallback was added.

No migrations, schemas, permissions/actions/grants, dependencies/locks, DSH Core,
Figma nodes/assets/tokens or approved business state semantics changed.
Generated FastAPI OpenAPI and `contracts/agent-remediation-http.v1.md` own the contract.

## Isolation and provenance

Dedicated labelled run `s5-cp3-20261004` created only its own resources:

| Resource | Verified target |
| --- | --- |
| PostgreSQL | `s5cp3-20261004-pg`, ID `dd338cba5e01e85d0eb3f5cddabb0f0935e28a54cefe532a4b0039dc3eb28f0d` |
| Linux runner | `s5cp3-20261004-runner`, ID `5f19d9e55e4c0d74713f8ba3db4b19a564b3d874ebe87cfa7388bf0f1abc8170` |
| PG image | Existing approved digest `sha256:1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551` |
| Runner image | Existing approved digest `sha256:1c44018d7eb40488f29e7c6ad4991d3200507e14dca71b94fe61011815e98155` |

PG has `network=none`, no published host port, tmpfs database data, and no shared
data volume. Runner joins that exact PG network namespace and mounts source readonly.
TCP database/user are both `s1_identity_test`, actual address `127.0.0.1:55432`;
PostgreSQL 16.15 / Linux x86_64 and Python 3.12.7 were read back. The existing hard
DSN guard was unchanged. Fixture up/down affects only this disposable database.
Existing four closure containers/databases and host Vite processes were untouched.
The two isolated CP3 containers are left intact; no container or volume was deleted.

Existing frozen dependencies were copied offline from the previous labelled runner's
installed package directory, not from its database/configuration. No download,
install/upgrade/new image build or pull occurred. `pip check` passed. Exact uv 0.11.7
`uv lock --check --offline --project apps/api --python 3.12.7` passed with downloads
disabled; locks/manifests are unchanged. Dependency policy preserves existing pins.

HTTP tests use an owned ephemeral loopback TCP socket inside the isolated namespace.
The browser starts a dedicated free host port, env loading disabled, denies remote
requests and terminates only its own temporary Vite process. Fixture identity/rows
are explicitly synthetic and never imported by product/default delivery code.

## Acceptance evidence

| Requirement | Evidence / conclusion |
| --- | --- |
| Cross Business / exact version / multi-Business assembly | PostgreSQL + real TCP HTTP excludes foreign Business and same-Business other version; exact union retains original shared IDs. PASS |
| Ordinary authority, not administration/TEST privilege | Admin configuration GET denied while scoped GET allowed; unrelated audience denied; absent/disabled identity denied; Service subject rejected. PASS |
| Current revocation | Availability/channel/audience/publication/dependency/user revocation fails closed; Task read removal omits rows without changing facts; Instance read remains independently checked. PASS |
| Independent action permission | Readable task remains visible after complete grant removal; interaction disables complete and original POST returns 403 with no command/outbox effect. PASS |
| Source/hash integrity | Repository rejects forged source-hash revision without persisting it; unknown configuration denied; publication/dependency revocation checked; client rejects wrong metadata and mid-page revision drift. PASS within these seams |
| Empty assembly / no global fallback | Existing PG freeze rejects empty draft; unknown empty draft is not a configuration; empty typed projection stays empty and calls no global reader. PASS, with unreachable admitted-empty boundary below |
| Original completed history / receipts | Public Task service + controlled external engine port completes original Task; scoped/global pages retain completed Task ID; shared HTTP timeline/receipt before/after scoped read match and engine writes stay one. PASS |
| Pagination / no side effects | 101 foreign facts exercise two sparse pages with original cursor; union pages equal shared pages; commands/outbox/instances/tasks/config history/Agent events unchanged by GET. PASS |
| OpenAPI / errors | Required three identifiers/query selectors, optional cursor, discriminator and seven-field closed DTOs verified; caller scope rejected 422; missing composition 503. PASS |
| UI isolation / Web-H5 / refresh | Eight browser groups: explicit selection, sparse pages, late version response, Agent change, original instance detail, stale hash/error clear, identity reset/global compatibility, Portal/refresh/H5 GET-only navigation. PASS as transport-double evidence |

Raw red/green attempts are retained in the ignored evidence root, not overwritten
as original audit evidence. Early fixture failures were corrected to use legitimate
policy revisions, Human proposal confirmation, explicit resource bindings and a
recovery administrator. No product guard or assertion was weakened. The completed
Task fixture uses the actual frozen `complete` action, not an assumed `approve` action.

Validation records:

- `pg-http-verified-final.txt`: final CP3 PostgreSQL/TCP HTTP + OpenAPI suite,
  **16 passed in 30.02 seconds** at final test source.
- `api-regression.txt` / `api-regression-collection.txt`: existing S1-S5 non-model
  regression set, explicitly excluding `test_provider_boundary.py`,
  `test_provider_http.py`, `test_deepseek_protocol.py`, `test_agent_model_policy.py`;
  **1300 passed**, exit 0 with 1300 PASS markers, same set collected as 1300.
  Two CP3 test files received stronger assertions during the longer run; their final
  source was subsequently rerun as the 16-test suite above. Existing product/source
  inputs of the 1300-test set did not change during the run. No combined model-suite
  count or model-adapter acceptance is claimed.
- `web-test.txt`: 78 test files / 456 tests PASS; `web-lint.txt`,
  `web-typecheck.txt`, `web-build.txt`: PASS, existing large-bundle warning retained.
- `api-lint-final.txt`: Ruff PASS; `api-typecheck-final.txt`: strict mypy PASS
  on 501 direct non-model targets; final CP3 test additions also pass scoped mypy.
- `baseline.txt`: canonical baseline PASS; `workflow-boundary-final.txt` and
  self-test: 910 code files / REST-only Workflow boundary PASS.
- `root-guardrails.txt`: one original guardrail test PASS; `dependency-policy.txt`:
  PASS_WITH_LIMITATIONS for unchanged mirror/candidate limitations.
- `uv-lock-check.txt`, `pip-check.txt`, `db-identity.txt`, `isolation.json`:
  exact runtime/dependency/target identity evidence.
- `browser-20261004004607306-92303740/result.json`: eight groups PASS, exact
  dirty source hashes/platform/browser boundary and three scoped screenshots.

## Limitations and retained gates

The PostgreSQL/HTTP suite has real repositories, migrations, permissions and TCP
API, but explicitly synthetic IdP verifier, controlled trusted availability Port
and external Workflow observation/action Port. It does not execute Agent model
tests, persisted TEST-to-availability processing, real Keycloak or Flowable.
The browser uses actual App/API-mode components with public HTTP transport doubles,
not a real browser-to-API system. No substitute is called real integration.

The current frozen assembly guard forbids freezing an empty draft; no valid available
empty Agent can be produced through public services. Positive persisted admitted-empty
HTTP is therefore NOT_RUN rather than weakening that guard. The reader's empty
scope selects no facts and client empty projections never fall back to global data.

Screenshots were agent-inspected against the scoped formal reference; full Figma
conformance and human visual approval are NOT_RUN. Real model, real SSO, actual
Flowable/Gateway end-to-end CP3, unified-image readiness/restart and PROD are NOT_RUN.
The earlier immutable audit/matrix are not rewritten. Independent third Business,
final S5 three-business/anomaly acceptance and other closure/model/delivery work
remain outside this CP3 checkpoint. Gate A NOT_PASSED; Gate B NOT_STARTED.

No unresolved new CP3 contract/permission/architecture expansion was implemented.
Rollback removes the additive reader and UI connection, retaining all existing facts.
Stop after this bounded local checkpoint; further scope needs a separate instruction.
