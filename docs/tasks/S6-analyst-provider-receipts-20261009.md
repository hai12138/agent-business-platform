# Analyst Provider receipt continuation

Status: **PASS_WITH_LIMITATIONS — bounded Analyst receipt slice; integration continues**.
Task branch `codex/s6-c5-runtime-20261008`; source checkpoint `e4ce47c`.
Authority: approved CR-S6-LOCAL-MODEL-001 A1+A2+A3 and CR-S5-RMD-001 A3.
Sources: AGENTS, baseline README and P0>P1>P2>P3>P4>P5 authority order,
CONTEXT, protected historical PROJECT_STATUS, architecture/access/execution/V1
baselines, V1/S6/S7 plans, active Provider/credential task records and contracts.
Calendar remains independently gated. No real Provider activation, model request,
Human password/API Key inspection, external notification, public execution endpoint,
automatic migration, permission grant, push or PR occurred.

## Delivered invariant

Separate strict Provider context/job/result/Turn variants retain actual evidence
kind and exact canonical context/output/result binding. Legacy Analyst payloads and
hashes are unchanged. An explicitly mapped accepted Turn becomes generating before
transport. The trusted worker uses the retained Human, current propose authority and
existing Provider ledger; completion rechecks current credentials, policy, egress,
Business state and Human authority in the consuming transaction. Questions and
pending S2 Interview proposals do not change the accepted Business Draft.

0063 adds admission/completion references, unique job identity, Provider-specific
source/claim guards and deferred per-revision journal/Outbox/assistant checks.
Down refuses retained Provider Turn or revision history. Existing 0035/0041/0062
migration files remain unchanged. Actual PG integration found a record variable `c`
and SQL alias `c` collision in 0062's first Analyst claim path. The additive
migration replaces that function with only the three alias references changed;
all admission, budget, egress and receipt assertions remain. Down restores the
exact prior function only when no Provider Analyst history exists.

The Web wire union preserves actual real_provider/synthetic_transport/null facts.
Canonical JSON equivalence in the browser is defensive decoding, not independent
hash or ledger proof. The backend enforces those bindings. Preview persistence
uses a narrowed legacy-only decoder and cannot restore Provider evidence. Public
POST bodies remain the original Human request whitelist; no result upload exists.

## Verification and review

- **26 new actual PostgreSQL tests PASS**, injected synthetic transport only:
  question and pending proposal, current-authority loss after send, cancel,
  admission revoke, credential rotation, unknown/no retry, concurrent workers,
  preparation/result forgery, missing revision/Outbox/assistant, multiple revisions
  in one transaction, admission filtering before LIMIT, and restrictive down/up.
- **66 regression/HTTP checks PASS**, including the new actual Provider Turn HTTP
  serialization check plus existing Analyst context/integrity/worker/lifecycle/HTTP
  and Provider accounting tests. The new HTTP test overlaps the 26-test file.
- **64 Web tests PASS**, including real/synthetic/pending/interview/cancel/failure
  decoding, mismatched receipts and Provider-forgery rejection on preview reload.
- Scoped Ruff, strict mypy on 14 source/test files, application TypeScript without
  incremental cache writes, scoped ESLint and Vite production build passed (existing
  large-chunk warnings remain). Browser/visual/real-model
  acceptance remains unrun; no browser was opened.
- Independent read-only review found and closed three backend P2s (required job
  UUID, post-receipt credential rejection classification, filter-before-LIMIT) and
  one Web P2 (preview source widening). Final review: no confirmed P0/P1/P2.
- Protected41 / original dirty42 / archived9 / locks5 / historical backups2 remain
  unchanged; unowned 0060 drafts and historical dirty files are not staged.

Migration SHA-256 (normalized UTF-8/LF):

- `0063_analyst_provider_receipts.up.sql`: `c66ebf47baa93e30d5f12272e7cc10bf327adddcc215de823aa8c093343bcfb5`
- `0063_analyst_provider_receipts.down.sql`: `6ccc11569e65154d840eff8e4a07e7976402a630d542196342c98df5d362398d`

0063 is **not** in the manual environment's approved 61-file snapshot. Updating that
snapshot and actual application require the separately recorded operator step.
This checkpoint used only the already authorized isolated ARM test PG at 55433.

## Remaining authorized engineering

Continue the connection-test receipt bridge and additive 0064, preserving old
synthetic payloads; reserve Provider budget before any credential resolution.
Compose an explicit bounded same-process worker with the API's existing memory
credential store, initially closed. Complete local introspection service-credential
configuration and actual environment checks after the Human inputs are ready.

Human password input, dedicated browser CA import, actual services/login and
manual model selection/tariff/budget/content approval remain separate gates.
No actual integration or full S6/V1 acceptance is claimed by this bounded slice.
No unresolved source conflict; do not automatically start an unrelated phase.

## Coordinator-requested safe handoff — 2026-10-09

Reviewed Analyst slice committed as `596e882520201ea2e7ad96bd682179301dcccb2a`.
Human launcher helpers committed as `e4ce47ca37eebb6d736fe27f8f7287f0f9f421ea`.
The coordinator requested ending this turn at a safe checkpoint for independent
review and continuation. All test commands have completed; there is no active
implementation writer after handoff. Human has not reported password input or CA
import completion; no password file contents were inspected.

Three **owned, uncommitted and unqualified** connection-bridge drafts remain:

- `apps/api/agent_platform_api/model_credentials/domain.py`: optional successful
  Provider completion ID, excluded field-by-field when None to preserve legacy
  response keys; internal retained admission ID and explicit admission state.
- `apps/api/agent_platform_api/model_credentials/service.py`: explicit trusted
  Provider configuration using this service's existing store, exact admission
  selection/pinning, post-fence Provider branch, current-result check and truthful
  success/blocked/unknown receipts. Default composition remains unconfigured.
- `apps/api/agent_platform_api/model_credentials/repository.py`: nullable optional
  reads compatible with 0061, Provider-only column writes and bounded pending
  lookup. The referenced new columns **do not yet have an implemented migration**.

Do not overwrite or adopt these drafts as completed. They pass 265 existing offline
checks, four existing PG provision/restart/concurrency/source-guard checks, scoped
Ruff and strict mypy on the three files. This is old-path compatibility only: no
new Provider connection-test positive/negative suite or independent review has run.
The initial draft type error was fixed and the final type check passed. No remaining
executed check is failing; missing 0064 and its unrun new-path gates are explicit.

Next writer should complete additive 0064 without editing 0061/0062/0063:
internal immutable connection-test admission FK; nullable successful completion
FK in current/revision rows; extend only evidence/status CHECKs, test_guard and
test_revision_guard; preserve original command/Outbox/immutability/no-truncate
chains. Add a separate connection-claim binding trigger so the 0063 source-guard
repair is not overwritten. Restrictive down must refuse all Provider test history.
Read old CHECK names from pg_constraint rather than guessing anonymous names.

Then add real/synthetic/blocked/unknown receipt tests, before-resolution durable
reservation checks, cancellation/revoke/rotation races, restart/no retry, source
forgery, HTTP serialization and Web exact-key compatibility. Do not use global
exclude_none, which would remove legacy null fields. Complete Web admission/button
wording before claiming the bridge usable.

Same-process lifecycle composition is **not implemented**. The next composition
must reuse `application.state.model_credentials`, reject multiple workers/reload,
remain TEST-only/default-closed and execute outside HTTP/security transactions.
Registry/generation/Turn/context IDs arise after startup: changing an explicit
operator snapshot must not restart the API and lose its memory store. A fixed
private non-secret snapshot may carry admitted IDs and the two exact mappings;
its project/action/expiry approval must bind the specific snapshot content/hash.
No HTTP admission setter, DB-wide discovery, implicit environment activation or
automatic migration is permitted. Missing/expired/removed snapshots close new
dispatch; they cannot promise atomic cancellation of an in-flight network call.
Actual supplier/model/tariff/budget/content approval remains separate. Local profile
currently says synthetic; do not silently promote it. Introspection service-secret
configuration and actual manual setup also remain unfinished.

## Response-read authority rejection correction — 2026-10-09

The coordinator's independent review of `596e882` found one P2: HTTP response-read
cancellation correctly retained an unknown Provider completion, but execution folded
that cancellation into an ordinary error and the Analyst worker wrote model failure.
This continuation preserves the current-eligibility rejection independently of the
accounting outcome. Resolve/cancelled checks latch current-state loss; after retaining
the receipt the service also rechecks current authority/workload. Lost eligibility
raises `ProviderResultRejected`, preserving generating/cancelled state, no result or
proposal application and no retry. An ordinary timeout with current eligibility still
follows the existing generation-failure behavior; unknown monetary reservation remains.
The optional trusted selection predicate is checked before reserve, during credential
resolution/dispatch checks and after receipt, for the following connection/lifecycle
integration. No public activation or execution input is added.

All **32 Analyst Provider PostgreSQL tests PASS**, including six new tests through
`AdmittedHTTPStransport` and the actual HTTP response-read loop. Only DNS/TLS sockets
are injected offline: admission revoke, authority revoke and credential rotation at
first chunk or EOF each retain unknown accounting and full reservation, close one
request, keep the Turn generating, produce no assistant/proposal, and do not resend.
The separate connection/lifecycle work remains uncommitted at this correction checkpoint.
No new Human/operator approval, real call, secret input, service start or browser use.
