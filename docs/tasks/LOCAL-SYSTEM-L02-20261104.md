# Current-local L02: operations, audit and live statistics

**PASS_WITH_LIMITATIONS** for this current-local slice. The ordered system plan continues with L03;
this is not completion of L03–L11 or a change to historical dependency gates.
Branch: `codex/local-system-plan-20261104`; parent checkpoint `23edacc`.

## Result and sources

The existing `/security/audit` and `/runtime/traces` routes now read the current platform database.
They expose bounded source/result/time/ID filters, literal search, cursor pagination, read-only
correlation detail, exception filtering and export of the displayed page. Runtime sources include
current instances/tasks/commands, immutable workflow events and recorded Agent invocations.
Business, Agent, instance, task, command and Trace correlations use retained IDs and actual execution
links. Homepage cards now show real current-environment activity, deployments, command exceptions,
intervention instances, bound channels and Agents with active deployments.

Authority is the approved [ordered plan L02](LOCAL-SYSTEM-COMPLETION-PLAN-20261104.md), the existing
Access/Runtime/release contracts, Architecture/UI baselines and
[operations observation v1](../../contracts/operations-observation.v1.md). Four finite read/export
catalog actions were added without changing ADMIN_ACTIONS or saved grants. Existing administrator
and explicit-deny behavior remains; linked object details keep their own authority checks.

This projection uses existing tables. No DDL, new grants, model call, workflow transition or release
change. Audit is installation metadata, not a raw log viewer: no prompts, field contents, credentials
or profile contact data. Counts distinguish current state from immutable historical events and do
not claim overall health. Global reads require their own platform permission.

## Implementation and fixes

- API `operations/{models,repository,api}.py`, ordinary app assembly and finite middleware routes:
  metadata projection, query validation, keyset pagination, no-store responses and CSV export.
- `operations-observation.ts`, `RealOperations.tsx` and bounded table/modal styling: strict response
  parsing, filters, details, paging, refresh, error/empty distinction and exact-page export.
- Existing routes, homepage and role audit link now use those real services. Permission labels and
  route/dashboard assertions were updated to reflect the implemented capability.
- Release Outbox lacks a timestamp; it is joined to its immutable receipt's recorded_at instead of
  disappearing from the projection. All 24 retained release events are visible.
- Agent action correlation requires action_executions → action_confirmations → exact Agent Version;
  a trace-only invocation join missed these records. Current test Agent resolves 80 associated rows.
- Task command events with no direct instance_id now resolve the actual task's instance. Command
  resource IDs refer to the command itself, with task IDs retained separately.
- Previous-page navigation retains the original upper time bound. Export rereads and checks the
  displayed page digest, rejecting 409 if rows/counts have changed instead of exporting a different page.
- Tables scroll within 58vh; 390px detail dialogs scroll independently and retain wrapped IDs/actions.

## Current service and browser evidence

Seven API and nine Web product files were loaded through the existing candidate/Web copies and
controlled API/Gateway restart. Follow-up loads included only the changed files. Credential-server
policy flag forwarding and original launcher/configuration pins were preserved; all three local
health probes passed. Runtime/source hashes match the final checked files. No new environment/port.

Actual current data: 21 instances, 57 tasks, 117 commands, 667 workflow events and eight recorded
Agent invocations. Four active tasks, two active release deployments, two bound channels and one
Agent with an active release. No command currently has failed/unknown state; no exception facts were
invented to populate the list. Audit totals increase as authorized reads append audit entries.

Browser checks in the existing local service:

- Query completed command `82c61e03-f3b4-4c5c-aeec-0236008baee7`: seven associated records, actual task
  `9a06ab24-55f5-4139-ba42-429bac153a21`, instance `816f112f-fd04-4cea-b568-dddaae5743ba`, and Trace.
  The original completed work order and cross-person outcome remain untouched.
- Export returned real HTTP 200/no-store CSV; the downloaded seven rows matched that command/page.
- Audit denial filter, next/back same rows, 24 release events, no-match/exception empty state and
  Agent correlation filter passed. Error and empty states remain distinct.
- Changing only the export digest in a browser test request produced an actual server 409; UI kept
  a refresh instruction. A one-request transport fault dropped a successful read response; no zero
  success appeared and an explicit reload recovered the same source filter. These faults are labeled
  synthetic transport/request mutation; their server/readback results are real.
- Existing unprivileged account C logged in normally. Audit, runtime observations and summary returned
  actual 403; tables, global totals and export were absent. Administrator session was restored afterward.
- Current service desktop/390px pages were inspected. Human explicitly approved homepage, audit filters
  and correlated command detail visuals on 2026-11-04. Separate browser window avoids unrelated tabs.

Private evidence is retained under the existing local system-completion evidence directory: exact
load plans/backups/receipts, current SQL read projection checks, CSV download, browser JSON/PNGs and
retained-state hashes. No private artifacts or machine-specific paths are committed.

## Validation and limitations

- Full Web: **235 files / 4,112 tests pass**; typecheck, ESLint and production build pass. Existing
  >500kB bundle warning remains. Two old route-placeholder assertions initially failed and were
  replaced with assertions that the real typed observation components mount; no coverage was deleted.
- API: 50 selected operations/access contract/configuration/production tests pass. Focused strict
  mypy and Ruff pass. Fourteen new operation tests reran after the final metadata correction.
- Current database: read-only repository SQL verifies every source, summary environment scoping,
  pagination, stable repeated digest, literal/empty query, CSV rows and Business/Agent/command joins.
- All 20 protected files and 130 existing Business/runtime/Agent/content/release-family table
  fingerprints remain unchanged. Only normal access auditing/login/session activity was expected.
- An attempted broader API run had 50 passes and **18 setup errors** because its destructive owned-PG
  fixtures had no DSN. Those checks were not pointed at manual and are not recorded as passed. Full
  backend/independent suites, concurrent live export/state-change races and backup restore were not
  run in L02. Paused DSH and historical S remain paused; no dependency gate was relabeled.
- Current-state rows can change while paging; as_of is an observation upper bound, not an MVCC history
  snapshot. Export digest mismatch is explicit. Missing old actor/correlation metadata stays absent.
  Actual failed/unknown command rows are absent in the current database, so their rendering is covered
  by unit/contract data rather than a newly failed real workflow command.

Next: L03 effective model policies and local gateway integration; preserve current published Agent
versions and existing provider ledger/history. No merge to release/v1, push or PR.
