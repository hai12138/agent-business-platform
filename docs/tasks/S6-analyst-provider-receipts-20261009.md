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
