# DSH finite receipt diagnostics

Task: S6-DSH-FINITE-DIAGNOSTICS-01. Base `e6258d4`; frontend checkpoint
`4dd8cf9` is independent. Branch `codex/deepseek-connection-20261012`.
Codex owns frontend, backend, review and local release. The Human authorized real
interface debugging and standing minimum local deployment/API restart after checks.

## Scope and stop condition

Preserve pinned DSH and the approved `business-analyst-core.v2` contract. Change only
`provider_execution/observer.py`, `provider_execution/dsh_offline.py`, their targeted
tests and task/status documentation. No public DTO, schema, migration, account,
permission, quota, model parameter or retry change. Preserve all 31 W04 and 66 main
protected paths. Do not read credentials, raw request/response bodies or reasoning.
Existing unknown receipts are immutable and must not be replayed or relabeled.

The two recent real calls are complete unknown, not in flight. HTTP 200 and received
bytes do not establish valid Analyst output. Existing evidence loses the DSH subtype
before the generic boundary rejection; it cannot establish the historical cause.
Stop speculative repeated paid tests. Add finite evidence before a separate fresh,
explicitly authorized invocation through the authenticated page. No forged Subject,
replaced verifier or direct Service bypass is an acceptable real acceptance entry.

## Implementation and evidence

A synthetic complete receipt with invalid content originally produced only the broad
dispatch failure. The new regression failed before implementation. An opt-in private
receipt event now preserves closed enums for error stage/code, transport, content,
usage, finish reason and cleanup, plus bounded HTTP status and 0/1 dispatch count.
A separate boundary event preserves only an approved boundary code. Unknown values,
arbitrary text, exception messages, output/context and token details are omitted.
The existing bounded private sink remains in use. No receipt data is added to public
responses or database records.

Observation is non-fatal, including a broken sink. Original classified failure,
unknown outcome, one-send behavior, claim/completion and cleanup refusal are retained.
An independent read-only review found no blocking code issue and requested explicit
successful DSH receipt coverage in addition to the rejection/cleanup/privacy cases.
The root's four targeted suites pass under OS network denial; the implementation
author also ran the wider observer/DSH regression set and strict static checks.
The requested successful-receipt cases now pass with a normal or failing sink: passed
completion, one send/claim/completion, receipt → response-validated → committed, and
no boundary rejection. Re-reading or duplicate acceptance causes no further event or
send. The cleanup/receipt file passes all 21 cases under OS network denial; strict
mypy, ruff and diff checks pass.

## Minimal local load and rollback

Create an isolated candidate from the accepted `1a1ccc6` release, overlay only the two
production Python files, and verify all original file hashes. Combine with the two
Web files from `4dd8cf9`; perform one API restart after confirming no unfinished claim.
Keep the original candidate, DSH bundle, opaque launch configuration and activation
bytes unchanged. The new implementation SHA must be separate from the original
activation approval source `1a1ccc6`; the existing gate still validates the latter.
The existing real window expires at **2026-10-14 16:38:59 Asia/Shanghai** and is not
renewed by deployment or the browser permission repair. If checks fail, restore only
these Web bytes and the original compatible API, without changing retained records.

Verify health, served modules, unchanged finite database hashes/counts, all protected
paths and unchanged activation. Real debugging must use the authenticated platform
page and a fresh fictitious test Business, never an old unknown Turn. A new unknown
stops the experiment; inspect only the new finite diagnostic events before deciding
another change. Permission to debug is not evidence of a successful core workflow.

## Status

Implementation, offline checks and minimum local deployment: **PASS_WITH_LIMITATIONS**.
API sources `39836ab` were loaded at 16:34:02 with the Web feedback repair; new API
PID 8795, no model request, migration, quota/window or retained-state change.
See [the page/load evidence](S6-analyst-read-feedback-20261014.md). Real core acceptance and
customer delivery: not passed. This diagnostic change does not itself repair or prove
Proposal → explicit confirmation → persisted Draft → restart readback.
