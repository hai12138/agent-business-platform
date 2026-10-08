# S6 non-Calendar notification Runtime — 2026-10-08

Status: IN_PROGRESS. Entry: `86f33a6499454c6ba77c57e13ee835367e6a7b60`.
Branch: `codex/s6-c5-runtime-20261008`. Sole main-worktree writer; model development
remains in its separately owned worktree, with shared changes integrated serially later.

Authority: approved CR-S6-C5-001 A1–A3 and CR-S6-C5-003, followed by the explicit
instruction to continue non-Calendar activation, trusted task events, occurrence and
local notification intents. This is ordinary implementation within those approvals,
not Calendar promotion, external delivery or a permission expansion.

Start gate: read AGENTS/baseline README, CONTEXT, protected historical PROJECT_STATUS,
active C5/Channel records, CR001/003, Product/Domain/Architecture/Access/Tech/Dependency/
Execution/V1 DoD, accepted ADR 0001/0003/0004/0005/0006 and V1/S6/S7 plans; inspected
branch/status/log. P0 > P1 > P2 > code > fixtures > assumptions. The 41 protected paths,
42 dirty entries, nine archives, five locks and two historical backups still match.
No browser/CUA, model/provider edits, new dependencies, external sends, old volumes,
push or PR. Read-only reviewers do not edit or run shared database fixtures.

## Precise gates and bounded support

The existing mandatory exact-reference and design gates remain. The global v5
`plugin_runtime/qualification` fact may become Ready only through an installed,
finite, real repository-backed qualifier. Default/missing qualification stays denied.
The compiler, deployment acceptance, start and dispatch must use the same profile and
current exact dependencies; frozen readiness alone never grants execution.

First profile: nonempty notification bindings, TEST, timer semantics none, exact published
Manifest, exact enabled Service version, published local-intent Channel and Human Task
node. Parameters are exactly `event=task.completed` and
`recipient=applicant|completing_actor`, and must satisfy the declared Manifest schema.
Only exact declared Service/Channel dependencies are supported. Calendar, SLA, scheduled
or event-triggered starts, capability nodes, legacy operating plugin/SLA/notification
execution and unsupported parameters/dependencies reject explicitly. Ordinary manual
start and existing Human workflow behavior remain under their original authority.
No application scheduler, timer/calendar engine, message template or sender is introduced.

`task.completed` denotes terminal task execution, including declared negative outcomes;
it does not imply Business success. The consumer reloads Outbox/event, succeeded task
command, causal action event, terminal Task, original Instance, exact deployment and
Frozen version; supplied payload or event name alone is never trusted.

Worker authority is current Service `plugin_runtime/reconcile` plus original Instance
read. Service never receives Human Task authority or Human Manifest/Channel management
rights. Recipient eligibility and public projections separately intersect current Human
Instance and Task read; denied recipients produce only bounded local blocked intent.
Activation pins configuration and dependencies and applies only to later source facts.
Consumer identity is scoped to its explicitly configured Service and handles all matching
activations/bindings atomically, avoiding cross-subscription Inbox loss. Semantic uniqueness
includes binding, deployment/version, command and terminal Task, not event UUID alone.

## Acceptance and stopping condition

Implement activation/read, immutable source-linked occurrence and local queued/blocked
intent, explicit Outbox/Inbox consumption and current-authority projections. Validate two
materially different configurations with real fixed Flowable/PG/HTTP, relevant regressions,
source forgery, concurrency/revocation/disable, idempotency/restart/late delivery, atomicity,
restrictive migration and populated backup/restore. Update versioned contracts and applicable
typed clients; inspect explicit staged paths/full diff and create local checkpoint(s).

Stop at this bounded result or a specific unresolved authority/architecture/hard-gate issue.
Calendar/SLA/schedule, Agent/Conversation plugin dependency admission, real SSO/model,
external notification, Web/H5/human visual and full C5/S6/V1 acceptance remain separate.
Validation results and local checkpoint will be recorded before handoff.

## Finite qualification checkpoint before serial model integration

Implemented the optional repository-backed finite qualification port, preserving default
v5 refusal. Readiness intersects all original exact-reference/design gates; compiler and
command admission recheck current dependencies, including receipt replay. Missing activation
admission still refuses v5 start and dispatch. Production composition is intentionally not
installed at this checkpoint: this is a tested admission foundation, not completed Runtime.
Calendar/SLA/event-start/schedule/capability/legacy execution remain explicitly unqualified.

Validation: 93 tests passed with no skips (24 new qualification tests and 69 relevant v5,
catalog, compiler/dispatch/HTTP/PG regressions); strict mypy passed for 11 files; focused ruff
and baseline validator passed. Actual PG publications and current disable/version checks are
covered. The positive readiness test uses synthetic role metadata and is labelled synthetic;
this checkpoint does not claim real Flowable execution or Business running acceptance.
Independent review found a bare ValueError -> HTTP 500 on revoked deployment qualification;
fixed to DeploymentNotReady and covered by actual HTTP 422 tests, including same-key replay.
Protected 41 paths/42 dirty entries/nine archives/five locks/two backups still match.

The latest explicit instruction prioritizes integrating model commits b9669bc/8d6b5d1 at this
safe checkpoint. Their paths do not overlap this checkpoint. Sole-writer serial integration
now follows; no other writer edits shared files. The uncommitted 0060 Runtime journal/DTO
migration drafts remain unapplied and are excluded from this checkpoint. Their initial two
SQL NULL findings are fixed locally but still require real source/atomicity validation.
Activation/consumer/occurrence/intents, real Flowable pair and populated restore remain open;
resume after the model shared integration. No overall C5/S6 completion is claimed.
