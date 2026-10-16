# Backend closure audit and bounded repairs — 2026-10-15

Status: PASS_WITH_LIMITATIONS. Branch `codex/backend-closure-20261015`, created from
`3add19e528ae2b67459988b12071e4657ad0c091` without changing the working tree.
Report and matrix: `docs/reviews/backend-closure-3add19e-20261015/`.

## Authority and scope

The Human asked for a re-check of product requirements against backend end-to-end
capability, a written issue list, and repair implementation. This record limits repair
to ordinary implementation that needs no new product decision, contract, schema,
permission, dependency promotion or real operation, and touches no protected path.
Apply AGENTS and P0 > P1 > P2 > code > fixtures > assumptions. Sources: baseline README,
Product/Domain/Architecture/V1 DoD/Execution baselines, CONTEXT, protected PROJECT_STATUS,
the 2026-10-03 core-principles review, S6 delivery/runtime/model task records and the
conversation, conversation-action and business-analyst contracts.

All 66 pre-existing modified/untracked paths (`git status -uall`) are protected and
fingerprinted under ignored `.local/backend-closure-20261015/`. They include `main.py`,
the paused Key-reveal slice, the 0060/0068 drafts, plugin runtime drafts and
PROJECT_STATUS. No reset, clean, stash, push, PR, grant, database, service or
Provider operation is performed.

## Repairs

1. Fresh local installation manifest (B14). The fixed plan stopped at 0065 while the
   approved target later received 0069, 0070, 0071 and 0072 through separate approved
   steps. The manifest now pins those four committed up-migrations by checksum, and
   `source_commit` names `3add19e`. Unapproved 0060/0068 drafts and reserved 0066/0067
   stay excluded; a test rejects a 0068 substitution. Installation still needs its
   explicit operator record and refuses any existing platform schema.
2. Explicit Workflow engine configuration for the manual launcher (B01, partial). This
   is the remaining item recorded in `S6-workflow-live-lifecycle-20261010.md`.
   `--workflow-engine-file` requires `--local-state`. The parent forwards only the path.
   The isolated child validates an owner-private `local-workflow-engine/1` file outside
   the repository before reading service state. The file must be 0600 in a 0700 owner
   directory, single-link, size-bounded and closed-schema, with a 127.0.0.1 URL and
   explicit port. One `WorkflowEngineAdapter` serves all five engine ports. The existing
   `WorkflowRuntime` keeps TEST, store and engine-version admission. With the flag
   omitted, the launcher constructs no runtime. No environment variable, contract,
   permission or `main.py` change is made.

## Validation

- Local acceptance tools, `test_local_credential_server.py`, `test_workflow_lifecycle.py`
  and `test_workflow_adapter.py`: 321 passed plus 43 subtests, with no skips
  (`PYTHONPATH=apps/api/tests:services/workflow-adapter`). Baseline validator passes.
  The 26 new launcher/file tests include path, permission, link, schema and URL faults.
  A manual mutation check confirmed the URL guard is what rejects those faults.
- Scoped Ruff and format checks, plus strict mypy on the new module, pass.
- Not run: fresh PostgreSQL installation of all 68 migrations, because no local PostgreSQL
  is available and the sandbox denies Docker. Real Flowable launch and browser checks were
  also not run. Per-step target deployment records for 0069–0072 are indirect evidence only.

## Decisions required before further repair

See report section 5. Summary:

- B01: admit Flowable into the local acceptance topology.
- B02: real routing model, spend and egress; DSH Gateway topology; ownership of the 0068 drafts.
- B03: the user enters the Key under the approved CNY 20 bound.
- B04/B05/B06: catalog semantics, v5 plugin execution and knowledge engine CRs or gates,
  plus `main.py` access.
- B07/B08: launcher switches for capability runtime and event delivery.
- B13: worker fairness contract CR.
- B15/B16: protected work ownership.

## Continuation — authorized takeover

After the first handoff the Human authorized: taking over all protected work (validate and
commit the Key-reveal slice first, then the 0068/0060 drafts); explicit default-off launcher
switches for capability runtime and event delivery; preparing, not starting, Flowable in the
local acceptance topology; real Agent routing code that stops before any real call; CR
drafts for B04/B05/B13; a disposable PostgreSQL check; and the PROJECT_STATUS update.
The protected list is re-fingerprinted after every takeover commit. Real Keys, Provider
calls, the target database, running services and other task ports remain excluded.

- Disposable PostgreSQL 16.15 (pinned digest, `--pull never`, tmpfs, loopback port, owned
  label): all 68 fresh migrations apply; the C01 F1c timing matrix passes (12). Full API
  suite: 3022 passed, 33 skipped, 1 failed (B19, identical at the start HEAD). The
  subprocess restart tests need `apps/api` on `PYTHONPATH` in addition to pytest's own path.
- B15: Key reveal committed as `cc3a854` (see its task record).
- B16: PROJECT_STATUS rewritten from current code and this report.
- Recorded without change: B18 (four web tests failing at the start HEAD) and B19.
- B07 (launcher part): `local-acceptance-api --capability-runtime-file <file>` requires
  `--local-state`; the parent forwards only the path. The isolated child validates an
  owner-private `local-capability-runtime/1` file (same reader as the workflow engine file,
  64 KiB bound) before service state, then sets `PLATFORM_CAPABILITY_RUNTIME=enabled` and the
  canonical `PLATFORM_INTEGRATION_SETTINGS` for composition. Ambient values are still
  stripped. Credential references are refused because the closed environment carries no
  credential values; authenticated external sources need a separate secret-passing design.
  Empty settings compose the runtime with every external destination denied. The separate
  capability test/operation/discovery worker CLIs are not launched.
- B08 (launcher part): new `local-acceptance-event-worker` entry runs the contract worker
  (`agent_platform_api.events.worker`) for 1–32 distinct named subscriptions and limit
  1–100, under a `start_local_event_delivery` operator record. Inherited database/enable/
  libpq/key-log settings fail before any process. The isolated child reads only the local
  platform DSN and sets `PLATFORM_EVENT_DELIVERY=enabled`. Subscription setup and dead
  recovery stay the existing Service operations.
- B01 (prepared, not started): `local-acceptance-workflow` plans by default without Docker.
  `--action up` needs a `start_local_workflow_engine` record for the owner project, an
  ARM Mac and a new `--engine-file` outside the repository in a 0700 owner directory. It
  creates a separate compose project `<project>_workflow` from
  `infra/local-acceptance/workflow-compose.yaml`: locked ARM PostgreSQL and Flowable REST
  8.0.0 images (the same qualification-only lock already used by the local services),
  `--pull never`, database without a host port, REST only on `127.0.0.1:19446`, a new
  named volume, generated database/admin passwords in a 0600 `workflow.env` under owned
  state. Fresh labels/names/port are required, the effective config is validated, then the
  `local-workflow-engine/1` file is written and re-read before `up`. The existing services,
  profile and running environment are untouched. The real `docker compose config` output
  for this file was rendered with synthetic values and accepted by the validator. The
  locked image is present locally; port 19446 was free. The Human must approve the start.
- Test hardening: launcher child tests now record calls before checking, because the
  entries redact exceptions and an assertion inside a double would look like a guard
  rejection. Mutation checks (credential refusal, duplicate subscription, closed child
  environment, unvalidated capability file, workflow file mode) are each caught.

- B02 (0068 takeover). The draft's guards were isolated one clause at a time on the
  disposable database: a disposable superuser marks the fixture head `runtime` and births a
  copy of a retained source in the registering transaction, so each test fails only on its
  own clause. Two real draft defects were found and fixed. `atomic_guard` read `NEW.status`
  on intents/attempts, so every registration failed at commit (`fdaeec6`). The Action branch
  read `trace_id`/`created_at` columns that `action_confirmations` does not have; it now
  reads them from the integrity-hashed payload (`8245064`). A default-off Query registration
  hook on `PostgresAgentInvocationRepository` registers only runtime Conversations, inside the
  source transaction, so a guard rejection rolls the source back (`7686832`). Tests: 25 new,
  with 9 migration and 4 hook mutations each caught. 0068 stays out of the local acceptance
  manifest. Remaining: Action registration (needs a runtime-mode confirmation fixture),
  attempt/observation worker, restart unknown handling, production composition, a real
  routing model and the Linux same-namespace Gateway topology required by the S6 record.
  No real call was made; Agent routing is outside the approved CNY 20 bound.
- B05 (0060 takeover, `c261920`). Every guard resolves its columns (unknown-source probes
  reach their own message), both migration orders apply and empty down/up round-trips. Down
  relied on RESTRICT only, which drops populated tables; it now locks and refuses retained
  history, like 0068. Tests: 9 new, 3 mutations caught. Remaining under the approved
  CR-S6-C5-001: activation, `task.completed` consumer, occurrence/intent writes, projections,
  HTTP/contracts and the real Flowable pair; Calendar stays blocked by CR-S6-C5-002.
- The disposable database's 1 GiB tmpfs filled during mutation runs and the container exited.
  It was recreated with the same image digest, label and loopback port and a 3 GiB tmpfs.

This task stops after the scoped checkpoint and handoff.
