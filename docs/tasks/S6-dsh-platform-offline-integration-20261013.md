# S6 DSH platform offline integration

Status: PASS_WITH_LIMITATIONS. Base: `44cd0b8203e6d05f9426373f71907eed5918ccff`.
Branch: `codex/deepseek-connection-20261012`.

## Approved scope

The Human explicitly asked Codex to own frontend/backend work, finish the minimum
DSH contract against existing permission, credential and ledger services, and prove
connection and business generation offline. The subsequent instruction temporarily
defers platform page/function RBAC allocation until the platform works end to end.
These approvals supersede the old Cursor writer assignment and the isolated-only
stage boundary, within the offline scope below. Codex is the sole coordinating writer;
subtasks have disjoint file ownership. No Cursor work has been dispatched.

Implement the existing Provider service transport seam with the pinned DSH runtime;
keep its public HTTP routes, durable claim/completion schema, credentials, user
confirmation, Proposal/Draft lifecycle and production composition. Separate probe
text validation from typed Analyst validation. Explicit local development composition
may suspend Platform RBAC/menu allocation, with identity and non-permission execution
constraints retained. This is a temporary, reversible code change, not a real grant.

## Sources and protection

Read AGENTS, baseline README/source order, Product/Domain/Architecture/Tech Stack/
Dependency/UI/Frozen UI/Execution/V1 DoD, ADR index and DSH ADR, CONTEXT,
PROJECT_STATUS, previous offline repair task, model-configuration.v2, credential,
provider ledger, Analyst and DSH contracts. The locked DSH commit is
`ddefc45fbc7f8e46dd73185e68295696d1297887` (`dsh-v0.1.6-alpha.2`).
Latest Human approval is the explicit bounded exception to earlier P0 restrictions;
lower-priority test fixtures cannot redefine product truth.

The main checkout's 66 protected files and the development tree's 31 W04 candidate
files were hash-checked unchanged before editing, with no staged paths. W04 files
(including access/menu UI and baseline drafts) remain protected and unstaged. No
reset, clean, aggregate staging, push or release-tree copying is permitted.

## Contract delta and boundaries

See `contracts/dsh-platform-integration.offline.v1.md` and
`contracts/platform-development-access.v1.md`. These are approved offline deltas,
not a new production provider/gateway protocol. In particular the internal DSH stream
does not change the saved non-streaming model configuration or prove live parity.

No deployment, process restart, database access/migration, quota/account mutation,
real credential read, provider network, or automatic retry is authorized. Tests use
explicit fabricated credentials, in-memory repositories and synthetic HTTP/SSE under
the existing OS deny-network boundary. Production runtime factories are not started.

## Acceptance and stop

1. A claim-bound probe completes through real DSH code as text, without Analyst schema.
2. A business job uses the same DSH code but requires the existing AnalystResponse;
   it creates a Proposal and only explicit confirmation changes the Draft.
3. Existing permission/credential checks, unique reservation, usage/cost mapping and
   post-result checks execute against in-memory repository doubles. Missing usage,
   duplicates and revocation cannot create success or a second send.
4. Development permission mode and strict mode are each tested, including every
   existing primary menu, identity and owner checks. No protected frontend edit.
5. Record exact tests, limitations, hashes and explicit scoped checkpoint. Do not
   infer PostgreSQL durability, actual reload/restart, Linux, live supplier success
   or customer readiness from offline evidence. Stop after this handoff.

Rollback: keep strict authorization/default production composition; remove/revert
only this task's explicitly listed code/docs checkpoint. No database or quota rollback.

## Implementation and exact scope

25 files form this checkpoint; no frontend file, public HTTP shape, old migration,
stored quota, real credential, account or production DSH selector changed.

- Platform mode: `authorization/development.py`, `authorization/service.py`,
  `authorization/configuration.py`, API `main.py`, `local_credential_server.py`,
  `capability/composition.py`, `capability/worker.py`,
  `integrations/discovery_worker.py`, `tools/local_acceptance/api.py`.
- DSH seam: `provider_http.py`, `provider_execution/transport.py`,
  `provider_execution/service.py`, `provider_execution/dsh_offline.py` (API paths).
- Offline host: `services/dsh-gateway/model-validation/integration-runner.mjs`
  and `platform-integration.py`.
- Tests: `apps/api/tests/dsh_integration_support.py`,
  `test_dsh_model_integration.py`, `test_dsh_offline_cleanup.py`,
  `test_platform_development_access.py`.
- Documentation: the two contracts above, Product Baseline,
  Temporary Platform Access baseline, PROJECT_STATUS current pointer and this record.

The temporary mode shares the same evaluator across API and capability services.
The discovery and candidate-test workers accept the same explicit flag; their default
remains strict. Business operation worker rules are unchanged. Existing frontend
decision decoding accepts the explicit development decision code; W04 UI is untouched.

The DSH adapter receives the existing claim and calls the existing credential/current
callbacks. Fees use the existing rate formula. Both the service and business consumer
recheck state before applying an output. Internal fixture receipts never confer real
supplier qualification. Unknown completion retains the existing reservation.

## Reproduction, review and correction

The previous service required AnalystResponse for probes. A claim-bound text probe now
has its own explicit content kind; Analyst jobs cannot consume that kind.

Initial integration exposed a separate deterministic code path with a timing-sensitive
failure: after the DSH result, `_exchange` unconditionally signalled its child process
group. A safe diagnostic identified `PermissionError` in the cleanup path. After two
matching failures, repeated speculative changes stopped; exception type and code
location were collected without exception text, Key or request body. The fix waits
within the original deadline for normal exit first. An actual signal rejection is
retained, with no alternate signal or permission bypass. Abnormal/unproven cleanup
does not become success. Seven pure process/pipe tests cover this boundary and a lost
dispatch notification after credential handoff, which remains conservatively unknown.
This does **not** establish the cause of any previous real-provider unknown result.

Final independent review also identified immediate Node exit after writing a terminal
frame. A legal 64 KiB probe result with a slow pipe reader reproduced EOF without a
complete receipt (exit 1, one synthetic dispatch, no observed receipt). Terminal writes
now await their stdout callback before exit; the full output hash is asserted. No
content limit was raised. The boundary case and both full final suites pass after the
fix. This is separate from the process-signal failure above.

One subsequent combined-run failure was the standalone test driver's missing repository
root import path for `tools.local_acceptance`; the path was corrected. It was not a
provider or permission failure. All final runs below include that correction.

## Final verification

All final commands used existing pinned runtimes/dependencies, with no installation.
DSH/platform runs inherited the existing exact OS deny-network profile, checked its
policy before import, and explicitly blocked psycopg connection entry points. The
test driver receives artifact paths/hash explicitly and reads no environment secrets.

| Evidence | Result |
| --- | --- |
| Existing DSH offline regression, rebuilt from the pin | Exit 0; 97 output rows, no failed row |
| Platform/DSH/permission/regression suite | Exit 0; 372 passed, 0 failed, 0 skipped |
| Clean base + 24 scoped files before status-pointer update, excluding dirty W04 | Exit 0; same 372 passed |
| Frontend menu guards and existing model connection flows | 6 test files, 44 passed |
| Ruff on all 18 scoped Python files | Passed |
| Mypy, API/tests 16 files plus local CLI/driver 2 files | Passed |
| Node syntax for stdio runner | Passed |
| Baseline validator and diff whitespace | Passed |

The six Pydantic warnings in the Python suite come from existing deliberately malformed
configuration fixtures. They are recorded, not suppressed. A separate agent-side HTTP
mount suite skipped its database-required case; it is not included in the 372 claim.

Eight actual integration scenarios (nine cases including the large pipe boundary) assert:

1. Explicit credential test acceptance causes no send; its worker runs a plain-text
   DSH probe once, records 5 input/2 output tokens and a synthetic completion. Read,
   same-key repeat and worker repeat do not send again.
2. Actual enforced permission revocation is rejected before claim/DSH dispatch.
3. Missing usage becomes unknown with null accounting proof; repeat does not resend.
4. Missing egress authority is rejected before claim/DSH dispatch.
5. Revocation after DSH return preserves accounting but prevents passing the user test.
6. An accepted Analyst turn invokes DSH, produces only a pending Proposal, and leaves
   Draft revision 1 unchanged. Stale confirmation fails; explicit confirmation creates
   revision 2 once. Reconstructed service/repository objects read the same retained
   fixture state and confirmation, without another model call.
7. An admission whose amount is fully reserved, while its attempt count remains below
   the limit, cannot reserve or send again. Only synthetic test state is used.
8. An Analyst claim mislabeled as connection_probe is rejected; no Proposal or Draft
   change is produced, even though DSH itself completed.

Ignored evidence directory: `.local/dsh-model-codex-repair-20261013/`.

- `platform-integration-final.txt` SHA-256:
  `6a4edc1cb6da59e3007c253c26c840f7889b36dbed08be6ba28096afb1155782`.
- `platform-clean-integration.txt` SHA-256:
  `cdd4873abc23c469f6e75f0a3d9b9e2674416335cef4fda5cf63a1a9339b50b6`.
- `platform-large-before.txt` (expected failure) SHA-256:
  `de19ba1b1c64d42ef120a3ede188ed82449619c9407f6846ae496dde4646e521`.
- `integration-base-regression.jsonl` SHA-256:
  `cfcd692b52f638dea2d00d767fb73e05e736f8b4d05a9ed4119675d60cbc0062`.
- DSH bundle SHA-256 remains
  `1baf31186a400ebf12742331bf74c20dcc64bb0ec853c22892ae2cbe7453a9fb`.

## Limits and next ready

This proves the service/worker composition against transaction-memory doubles, using
real authorization/credential/business services and real pinned DSH code. It does not
prove PostgreSQL triggers, durable crash recovery, HTTP confirm/qualification SQL,
browser reload, actual server restart or provider billing. Reconstructing objects over
the same fixture state is not a persistence claim.

The adapter remains explicitly synthetic-only. Real transport selection, production
stream compatibility and isolated PostgreSQL persistence integration remain next work.
The synchronous host credential/current callbacks require bounded database operations
before any production hard-deadline guarantee; this test does not qualify unbounded
callbacks. Linux ARM/AMD evidence remains absent. Existing MALFORMED_RESPONSE mapping
still falls back to internal_error; no hidden successful classification was introduced.

Development complete: this bounded code/contract task. Offline tests: passed. Deployed:
not executed. Real core chain: not executed/not passed. Customer deliverable: not passed.
No request window was renewed or quota adjusted. No real request was attempted. The
running services and business entry were not loaded or opened. Stop after checkpoint;
the next persistence/real-transport phase is separate from deployment or paid testing.
