# S6 DSH stream terminal and timeout investigation

Status: PASS_WITH_LIMITATIONS. Base `a0486f3`; branch `codex/deepseek-connection-20261012`.
Implementation checkpoint: `376d57e3a59e906cc8a254647ceeaa280f9202c8`.
Codex owns all implementation, contracts, review and the exact local release.

## Evidence and scope

The Human reports unknown again after explicitly continuing the saved new Business.
Finite read-only metadata establishes one new admission/claim/completion. The request
reached TLS at 3,132 ms, HTTP submission at 3,517 ms and HTTP 200 at 4,308 ms. A
current-state callback recorded TimeoutError at 30,001 ms and unknown was committed
at 30,021 ms. This is not the prior scope 403. No evidence establishes complete model
content, a supplier charge or the exact historical reason for consuming the deadline.
Old unknowns, claims, reservations, Turns and Drafts remain immutable in this task.

Source-of-Truth: AGENTS, canonical README, CONTEXT, current status and composer/core/
terminal-observation records; Product/Architecture/Execution/DoD baselines and existing
DSH host, offline integration, model configuration and Analyst contracts. The pinned
DSH parser ends at a complete SSE DONE event; the current host waits for HTTP EOF.
Cleanup can also replace the original finite execution cause. Both mechanisms were
reproduced below; neither is asserted as the complete historical cause.

Further read-only trace aggregation found 1,219 allow audit rows during the attempt:
244 Business propose, 244 credential read, 244 credential use and 487 registry read.
These establish repeated current-state work, not its exact duration or the received
content. The host repeats a post-read check immediately before the next read. Merging
that adjacent duplication is in scope, retaining entry/each-read-result checks and
all dispatch/application checks, with no timed authorization cache or new authority.

The authorized repair is limited to faithful DSH stream completion, accurate bounded
failure evidence and preserving the original timeout classification. No dependency,
model, timeout/price/quota/window, permission, migration, prompt, success criterion,
automatic retry or provider call changes. Current authority before dispatch and result
application remains mandatory. No real request is needed to validate these defects.

## Ownership and validation

One writer owns host SSE handling and its boundary/host integration tests. A separate
writer owns child cleanup/error preservation and its cleanup tests. Root owns finite
diagnostic projection and original callback-timeout classification (service and the
existing Analyst terminal-observation regression), task/status/contract clarification
and release. A real caught TimeoutError is preserved in the existing diagnostic enum;
permission, storage errors, callback behavior and completion states are unchanged.
Independent review examines every modified boundary and confirms no successful result
can be inferred from DONE, HTTP 200 or partial/invalid output alone. Protect the 31 W04
paths and 66 main-repository paths; stage only this task's explicit files.

Capture red/green cases for complete SSE with a retained HTTP tail, delimiter splits,
false/truncated terminal markers, current-state rejection, size/deadline bounds and
cleanup failure coexisting with timeout. Preserve one-send, Key-in-host, DSH validation,
usage accounting and Human confirmation. Run the existing OS-denied DSH/platform suite,
focused tests/static checks and exact candidate verification. No whole-tree deployment.

Existing Human local minimum deployment/restart authorization applies only to a fully
reviewed candidate. Rollback selects the previous API artifact and retains Web and all
data; no old unknown is retried or reclassified. Stop after the evidenced bounded fix;
real Business success, Proposal confirmation and Draft/restart closure stay unpassed.
Do not request another blind paid attempt merely because offline tests pass.

## Implementation and independent review

The four production files are `provider_execution/dsh_transport.py`, `dsh_offline.py`,
`observer.py` and `service.py` under `apps/api/agent_platform_api/`. The four test files
are `test_dsh_host_boundary.py`, `test_dsh_host_integration.py`,
`test_dsh_offline_cleanup.py` and `test_analyst_terminal_observation.py` under
`apps/api/tests/`. The other three checkpoint files are this record, PROJECT_STATUS
and `contracts/dsh-model-host.v1.md`. No frontend or frozen W04 file was changed.

The host recognizes only a complete dispatched SSE `[DONE]` event, with the pinned
parser's LF/CR/CRLF, BOM and multiline-data rules. Original received bytes still go
to DSH. DONE does not prove a valid finish, reported usage or Analyst content. Body
entry and each read result retain current-state checks; only the adjacent duplicate
is removed. Three finite stages distinguish body start, terminal framing and EOF,
without content, URLs or credentials. Proven callback/child timeouts retain the
existing timeout diagnostic; cleanup failure still blocks a result and unknown is
never made retryable. Independent read-only review of the exact frozen production,
test and contract diffs found no P1/P2 blocker.

## Validation and limits

- Red host tests: three failures, including actual pinned DSH receiving a complete
  synthetic SSE response while the HTTP tail remains open. The old host timed out.
  A separate red check measured ten current checks where eight are required.
- Red cleanup tests: eight failures / nine passes before the repair; green seventeen
  passes. Successful terminal data remains rejected when cleanup cannot be proved.
- Red callback tests: four failures / twenty passes; green twenty-four passes. Only
  an actually caught TimeoutError projects timeout; permission/storage faults keep
  their existing classifications and no second invocation occurs.
- Exact candidate DSH/platform suite: **495 passed**, six existing synthetic fixture
  serialization warnings, exit 0. OS network denial was verified and database entry
  points blocked. This uses the actual pinned DSH bundle plus synthetic HTTP/SSE.
- Exact candidate API/status/qualification/Analyst suite: **306 passed**, exit 0,
  under OS network denial. Switch/rollback failure tests: **11 passed**.
- Eight changed Python files: Ruff check, format check and strict mypy passed.
  Baseline validation and diff whitespace checks passed. An initial candidate-format
  command used the wrong relative directory and exited 2 without checking code;
  corrected command and subsequent strict mypy both exited 0.
- Negative cases retain revocation after DONE/EOF, absolute deadline, wire size,
  missing usage, truncated finish, invalid schema, false/incomplete terminal markers,
  unknown idempotency and one send. A synthetic valid Analyst response still requires
  a Proposal and Human confirmation before Draft changes.

No frontend/browser or Linux ARM/AMD suite was rerun for this backend-only change.
Darwin offline success does not establish those platforms or real provider/business
success. No secrets or raw request/response bodies were inspected.

## Exact local load and handoff

Loaded at **2026-10-14 12:59:48 Beijing**, using the verified previous release plus
four production overlays and four test overlays. All 1,711 candidate file hashes were
verified. API PID changed from 85202 to **88437**; Web PID **23072** and all five served
modules were retained and verified, with zero Web writes. API and Web-proxied health
returned 200; an unauthenticated protected route returned 401. Preflight retained the
passed real connection qualification and existing runtime eligibility, without a
provider call or worker start. The existing window still expires at **13:49:46 Beijing**
on October 14; there was no renewal, quota/policy change, migration or account grant.

Before/after finite reconciliation is identical apart from observation time: eight
admissions, eight claims and eight completions; three business attempts, no Proposals
or confirmations, both retained Drafts at revision 1. The old unknown/generating state
is preserved. Main repository 66 protected paths and isolated W04 31 protected paths
remain unchanged; all W04 paths remain unstaged. Actual requests by this task: **0**.
Ignored local evidence retains the release manifest, negative/positive test reports,
preflight/startup, switch result and before/after finite verification.

Rollback selects the verified previous `081fd8d` API artifact through the prepared
rollback launcher, with new dispatch closed, and retains Web and all data. No database,
quota or historical receipt rollback is needed. Automatic rollback was not used.

Five states: **development complete; offline tests passed; locally deployed;
real business chain not passed; customer delivery not passed**. The exact historical
reason for the full deadline consumption remains unproven; HTTP 200 and the 1,219
allow records cannot establish full content arrival or time spent in the database.
The next genuine business result must be supported by finite new stage evidence and
valid DSH/ledger output. No automatic retry or blind paid retest is part of this task.
Stop after this handoff.
