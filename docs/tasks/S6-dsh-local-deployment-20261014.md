# S6 DSH local deployment

Status: PASS_WITH_LIMITATIONS for the bounded local deployment and one real connection.
Business generation and durable Draft acceptance remain pending.
Base/source checkpoint: `5afde05b0140301b0d037425df5b8a53e1880fd1`.
Branch: `codex/deepseek-connection-20261012`. Sole coordinating writer: Codex.

## Authorization and scope

On 2026-10-14 the Human approved the reviewed minimal candidate and explicitly
requested local redeployment and restart. The approval includes one connection
test costing at most CNY 2.11, within 60 minutes after verification, performed only
by the Human clicking the page. It does not open Business generation, replenish
quota, release historical unknown reservations, or authorize an agent model call.

Start gate: AGENTS, baseline README, CONTEXT, project status, preceding page-connection
record, Execution Protocol, V1 DoD, temporary development-access exception and DSH
host contract. Source-of-Truth order and explicit approved exceptions apply.
Main 66 protected paths and W04 31 candidates matched their recorded hashes and
remained unstaged. No product source changes, migration, role grants or dependency
updates are included in this deployment record.

## Loaded scope

The API runs the reviewed candidate assembled from `469a34c` plus 22 exact runtime
overlays and the pinned DSH bundle. It selects DSH and the already approved local
development permission mode explicitly. One Web component is loaded by the existing
Vite process. Frozen W04 dirty changes are excluded. No other worker is launched.

Ignored operational materials are retained under
`.local/dsh-page-connection-20261013/deployment-20261014/`: preparation, read-only
metadata queries, startup/switch/final-window scripts, tests, manifests and receipts.
The scoped Python files are `readiness.py`, `prepare.py`, `window_guard.py`,
`serve-local.py`, `switch-local.py`, `finalize-window.py`, `test_window_guard.py`
and `test_switch_local.py`. No other operational source is modified.
The old release and Web component remain available for rollback.
The final ignored deployment manifest SHA-256 is
`5095cb8b2e5c1612c9a5039e48db356f4284bf25da1f99f9bece9dfabb418a1e`.

The previous guard counted every historical connection in the parent budget. A new
private guard retains that parent budget and freezes the read-only connection count
as `connection_baseline`. This window permits at most one additional admission.
Restarting with the same scope cannot reset the count. Count rollback, scope mutation,
expiry or owner/model/generation mismatch closes the window. Business IDs stay empty.
The original aggregate capacity and current authority checks remain in place.

## Budget and price evidence

Read-only PostgreSQL queries found one admission reserving 211 minor units in the
existing 2,000-unit/four-attempt parent budget. Allocatable balance remains 1,789
units and aggregate capacity three attempts; this window allows only one of them.
The admission, claim and completion counts remained unchanged through deployment.
Historical unknown records remain completed unknowns, with their allocation intact.
These are platform ledger figures, not a claim about the supplier account balance.

The initial automatic approval review refused window creation because the old price
had expired. No rejected action was executed. The official public CNY price page was
then retrieved at 2026-10-14 08:59:49 Asia/Shanghai with HTTP 200 and SHA-256
`5a7b1832592387340f2fc456399b34b89b05f3fa167c2e35909e2fa4afe021e3`.
The preparation now verifies this evidence and its freshness before creating the
window. The published peak/cache-miss ceilings are CNY 2 per million input tokens
and CNY 8 per million output tokens for deepseek-flash; the approved ceiling remains
CNY 2.11. [Official prices](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/).

## Deployment verification

The first switch started the candidate API, but its immediate compiled-Web marker
assertion failed. It automatically restored the old API and Web. That failure did
not produce a model request. Verification was strengthened to poll the asynchronously
invalidated Vite module and require its served raw source to match the candidate
hash exactly, alongside the original markers. Owned child cleanup now also covers a
process that has not yet bound its port; Web restoration is independent of API rollback.

The second bounded switch passed. API, Web and Web-to-API health checks returned 200.
An anonymous credential-status GET remained 401. Startup selected
`platform-dsh-model/1`, generated valid offer metadata for model revision 10, retained
one connection allowance and started no probe thread. The served Web source SHA-256 is
`132348514a0bef52bd3776ba6f57265f6da67726a6333cdd0999b877f02ca0ad`.

Twenty-five additional offline tests passed under the OS network-denial boundary:
22 guard cases and three switch cases. The source candidate retains its previous
448 Python and 53 frontend checks. This turn did not rerun those unchanged suites.
Deployment scripts received independent read-only review after the cleanup correction.

The in-app browser could not open the local HTTPS page because its certificate was
not trusted. No certificate warning was bypassed. Authenticated browser/button visual
acceptance remains pending; use the user's existing local-platform browser. No Key,
token, password, sensitive environment value or original request body was displayed.

## Window and rollback

The final activation receipt records the exact 60-minute start/end, single remaining
attempt and CNY 2.11 limit. It is created only after successful loading and unchanged
read-only accounting. Expiry closes the window; it is not renewed automatically.
Activation was completed once at 2026-10-14 09:07:49 Asia/Shanghai; expiry is
2026-10-14 10:07:49 Asia/Shanghai. The final API PID is 64328, Web PID 23072 is retained.
The Human should refresh the page to obtain the final policy's current offer before
clicking; a stale pre-activation offer is rejected without a provider call.
Only the Human clicks. Unknown never qualifies success and never triggers an automatic
retry; lost confirmation requires read-only reconciliation, not another POST.

Rollback restores the saved Web component and starts the unchanged prior API release
without a model policy, DSH or development-access selection. It preserves all data,
historical allocations and completion evidence. No reset, clean, blanket staging or
whole development-tree deployment is permitted.

## Human test reconciliation

The Human reported the page message "test passed; runtime configuration or quota
not satisfied". Read-only PostgreSQL reconciliation at 2026-10-14 09:21:46
Asia/Shanghai confirms that the current revision-10 test started at 09:18:00 and
completed at 09:18:05 with `passed / real_provider`, one attempt, eight input tokens
and one output token. Admission, test, claim and completion associations match;
the admitted policy hash still matches the current policy. The persisted completion
is passed with no diagnostic error and a platform charge of one minor unit.
This is platform accounting evidence, not an exact supplier invoice.

The parent budget now has two admissions, two claims and two completions. Aggregate
allocation is 422 of 2,000 minor units, leaving 1,578 units and two of four attempts.
The new connection allowance is consumed (one since its frozen baseline). No old
unknown or successful allocation was released. This review sent no request, changed
no runtime setting and did not restart or renew the window.

Non-sensitive evidence is retained in the ignored deployment directory as
`user-test-reconciliation.json`, SHA-256
`4779f387dfae5e10d9d869f06d918dc161894b7008a17745652f75d1629cddd7`.
The first read-only query used a nonexistent diagnostic column; the corrected query
selects that finite field from completion payload as defined by the repository.
Neither query reads a request body, output content or credential material.

The current blocker is explicit Business closure: `allow_analyst=false` returns
ineligible before capacity evaluation, and the scope's empty Business list independently
keeps it closed. The frontend merges all passed-but-ineligible cases into the quoted
generic message, so that message cannot establish insufficient funds or failed model
connectivity. It needs a precise reason when the next bounded contract is implemented.

Opening Business approval by merely changing a flag would also change the full policy
hash compared by qualification; renewing it does not renew the old admission's expiry.
The next minimum contract must preserve the verified connection fact separately from
new Business-call authorization, enforce current model/revision/generation/price/egress/
budget checks, and avoid rewriting the old admission or requiring an automatic repeat
connection call. No such contract change or Business activation is included here.

Development: complete for this candidate. Offline tests: passed. Local deployment:
loaded and restarted. Real connection: passed once. Real Business/Draft closure:
not passed. Customer delivery: not passed.
Next ready: the bounded offline qualification/Business-call contract correction, then
separate single-Business paid authorization and Proposal → Human confirmation → Draft
readback/restart acceptance. Do not repeat connection testing to work around qualification.
