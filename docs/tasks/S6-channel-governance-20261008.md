# S6 Channel governance — 2026-10-08

Task: implement approved CR-S6-C5-003 as a bounded persisted governance and catalog slice.
Status: PASS_WITH_LIMITATIONS — bounded governance implemented and validated; full C5 remains open.
Branch: `codex/s6-c5-runtime-20261008`; entry `2301123f2e60ad44303501b5fdf3c614dc3f717b`.

## Authority, protection and implementation

The Human explicitly replied “这部分也是批准的” to the exact CR003 proposal: TEST
local notification-intent Channel metadata, independent read/create/update/publish/disable,
immutable creator owner, no automatic grants or external sends. CR003 itself does not release
model credentials/provider drafts. A later separate Human approval permits local-model development
in its isolated worktree; it does not expand this Channel checkpoint. Main-directory provider
originals remain unchanged. The latest instruction requests this bounded Channel implementation,
tests and local commit while login/model work proceeds separately.

Read AGENTS, baseline README and task-triggered Product/Domain/Architecture/Access/UI/Frozen
UI/Tech/Dependency/Execution/V1 DoD, CONTEXT and protected historical PROJECT_STATUS,
ADR 0003/0004/0006, V1/S6/S7 plans, CR001/CR003, generic-plugin and model-governance
contracts, formal frontend mappings and current implementation. Apply P0 > P1 > P2 >
code > fixtures > assumptions. No repository skill applies to this backend task.

Start protection matches 41 protected paths, 42 dirty entries, nine archived originals,
five locks and two historical backups. Existing dirty provider/review/spike/status work
remains untouched. Main writer owns shared catalog/migration/main. Model preparation
does not own those files and does not share this worktree. New tests run serially on
the qualified ARM 55433 disposable fixture; original 55432 and old volumes remain intact.

Implemented: independent closed Channel domain/API/service/repository and explicit 0059;
five finite Human rights; immutable owner; exact published versions/current disable;
actor-scoped idempotency/CAS/receipts; atomic identity-only Outbox and fixed local stream;
production exact Channel catalog within the existing Manifest catalog chain. No new
dependency, automatic bootstrap/migration/subscription, sender, UI/Figma change or
runtime qualification. Contract: [notification-channel.v1](../../contracts/notification-channel.v1.md).

The relational source guards are consistency checks, not a claim that an arbitrary
privileged SQL writer is a trusted Runtime event source. Existing task-completed source
reload/occurrence/intent execution remains outside this governance checkpoint.

## Validation and handoff

| Check | Result / evidence |
| --- | --- |
| Channel + Manifest + v5 + Access HTTP regression | PASS, 188 tests, 0 skipped; `channel-regression.xml`, 109.01 s |
| Final HTTP/security after five additional cases | PASS, 45 tests, 0 skipped; `channel-final-security.xml`, 49.39 s; overlaps the previous run |
| Current distinct coverage | 64 Channel tests + 129 related regressions = 193; current per-file results replace prior versions |
| Ruff / strict mypy | PASS; changed production/tests lint, 11 new source/test files strict typecheck |
| Baseline / diff / protection | PASS; baseline validator and whitespace checks; all protected hashes unchanged |
| Independent review | Two read-only reviewers found no confirmed P0/P1/P2; no code or DB changes by reviewers |
| Populated 0059 restore | PASS; five tables exactly match: 2 channels, 7 revisions, 3 publications, 7 receipts, 7 events; backup and new restore DB retained |
| Restored operation | Exact old/new publications and receipt preserved; immutable-history trigger rejects writes; legitimate command succeeds and Outbox sequence advances 7 → 8 |

Security evidence includes independent/no-bootstrap rights, Human/Service/PROD/scope denials,
immutable creator owner, revoked receipt/replay, two real PostgreSQL lock-wait orders for
revoke/command and disable/publish, CAS/concurrent duplicates, forged actor/trace/time/parent/
operation/payload/receipt/publication, and direct closed-configuration/owner mutations.
Matching SQL source writes pass; missing publication receipt/version independently fails
with the exact deferred constraint error. Unknown dependent rollback preserves all five
tables, current-revision FK and history guard. Outbox/Inbox retry, dead/recover and fresh
process receipt/revocation tests use only synthetic local inputs.

Actual production-catalog HTTP confirms Channel Ready while Runtime qualification remains
MissingDependency and freeze rejects `test_ready_required`. This is a fail-closed gate,
not runtime/occurrence/notification execution evidence.

Restore SHA256: `ea5efc565e4be559cb7c74f3b54011b00fdffd343bb0251d3fd556de349ba19f`.
Five-table logical SHA256: `007da3b2dac8e441dee079908d90686cd564da40db1241eba07141606365f377`.
Owned original-resource start/image/running tuple was unchanged by restore.

Files are limited to the Channel module, 0059 runner/repository/migrations, four Channel
suites, explicit Access/main/delivery/catalog integration, versioned contract and task/baseline
records. Protected PROJECT_STATUS, provider drafts, reviews, spikes and lockfiles are excluded.
No unresolved product/permission/architecture conflict remains within this governance scope.
Local checkpoint is the commit containing this record; no push/PR is authorized.
Raw commands/logs/XML/protection/approval evidence remain ignored under
`.local/s6-c5-runtime-20261008/`. No raw secrets or machine-specific paths enter Git.

Stop after the requested governance checkpoint. Next ready is the separately bounded
non-Calendar notification Runtime/occurrence/intent slice, with current Service and
original Task/Instance checks. Full C5/S6/V1, Calendar, real model/SSO, external delivery,
browser/human visual approval and deployment acceptance are not implied.
