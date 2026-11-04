# Current-local L03: model policy execution

Status: PASS_WITH_LIMITATIONS for the current-local configured Agent path. Human visual review passed on 2026-11-04. Authority: approved ordered current-local plan L03; preceding checkpoint
`e3cf757` completes L02. No additional gate/CR approval is required for this local implementation.

## Intended implementation and acceptance

1. Resolve explicit policy/model revisions, inherited ceilings and current disable facts. Preserve
   legacy metadata flags and frozen Agent references. Saving a draft does not select or publish it.
2. Enforce concurrency, rate and budget ceilings when reserving the existing durable provider claim;
   retain accounting after unknown results and process restart. Show exact routes and call receipts.
3. Replace a fixed single-policy startup mapping with an explicit model-runtime composition that
   resolves the policy selected by the Agent. Keep current credential, connection proof and tariff
   sources. No fallback/retry after an uncertain paid request.
4. Connect the locally verified LiteLLM adapter, preserving the direct-provider rollback path and
   exact artifact identity. Report protocol/synthetic and actual provider evidence separately.

The existing local environment, approved source worktree and candidate/Web copies remain the targets.
Protected 20 test modifications and node_modules remain untouched. No old Analyst turn, original
work order, publication, dependency-gate fact or existing provider receipt is rewritten. No actual
PROD operation, external message, new stack, push or release/v1 merge. Necessary additive storage
will be backed up and verified before loading; no reset/drop fixture targets manual.

## Findings and validation plan

The current UI saves exact references, but runtime composition uses one startup-bound Agent policy.
Provider service rejects concurrency/rate/token/money limits it cannot enforce. Existing ledger claims
already retain exact policy/model/credential, reservation, completion, token and money facts; use those
instead of a second accounting source. Selected historical policies need current disable checks and
their immutable revisions, rather than implicit replacement by the current revision.

Validate exact selection, inheritance, stale model/disabled references, shared parent ceilings,
concurrent reservation, UTC rate/day/month boundaries, unknown retention and at-most-one dispatch.
Use existing local database with additive test records or rollback transactions. Run affected Python
and Web checks, load explicit reviewed files, and exercise policy selection/readback through the
current browser. Paid calls stay within a concrete existing allowance; no new fee is implied by
opening or saving configuration. Real supplier validation remains pending until actually executed.

## Current-local implementation and evidence

Exact policy resolution, inherited/current-disable checks and durable ledger quota reservation are
implemented. The additive source-guard SQL retains installed protocol extensions; current database
backup, transactional up twice/down/rollback, actual installation and retained-table comparison passed.
No new table was created. Before policy/draft edits, 144 retained table fingerprints and all 92
provider claims were unchanged. Current API/Web loading preserves the existing credential server and
its two Business-policy flags; API, Web and identity health checks returned 200.

The old shared policy belongs to another Agent. Preserve its original explicit static binding for
old versions; a new owned policy is selected by the current Agent through the normal browser page.
Policy `cdf3fe11-c15c-4e8c-abbb-191ec4f6b0f9` r1 has zero money ceilings. A real-current preflight
inserts its admission in a rollback transaction, verifies `policy_limit_daily_money`, then verifies
the admission was rolled back. This produces no provider claim or paid request.

Policy r2 carries the approved CNY6.33 day/month ceiling and 256 output limit. Agent
`14f13701-c336-4728-a5a6-ced0bbbd9d1d` r8 `eec77fc8-af15-437f-b531-e6cf076ab8ef`
was frozen in the browser. It matches r6 exactly except for the model-policy reference. All seven
r26 capabilities, knowledge r3, instructions and declared Web/H5 channels are unchanged. Entry
`77b0d089-4fa0-4a12-93b2-be5738f14036` r1 uses existing A/B only. The source-reader role retains
eight rules and both members; only its two Agent test resource lists append r8. Denied C is unchanged.

The pinned LiteLLM 1.106.6 SDK worker is a component of the current local environment, without a new
listener or independent TEST installation. It uses the actual platform provider codec and ledger.
Six real SDK exchanges with synthetic upstream responses passed: valid usage, missing usage, zero
usage, wrong model, contradictory cache counters and HTTP429. Each emitted one proposed request;
none contacted a supplier. Missing or rewritten evidence cannot become a successful completion.
Targeted Python checks passed 140 cases before four additional pipe/deadline cases; all 23 gateway
cases then passed. Focused strict mypy and Ruff passed. Existing invalid-fixture serializer warnings
remain. Web typecheck/lint/build and 110 targeted tests passed before this gateway-only increment.

Browser policy read, deliberate lost GET, original read recovery and 390px no-horizontal-overflow
checks passed. The Human approved all four actual desktop/390px policy-history and query-recovery screenshots
on 2026-11-04. A candidate read assertion ran before the asynchronous promotion response
settled; a subsequent read confirmed the original promotion receipt/deployment, with no repeated POST.

The first approved real query passed through `litellm-deepseek-agent-intent` /
`litellm-1.106.6-platform-pipe/1`: claim `c6e049d2-78a5-4c1b-9330-8710f80e67f6`, result
`44477f65-4048-48a6-ac39-aa452f711e6e`. It returned four A-owned completed r26 instances.
Provider claim `d7ddfb78-c9be-4c7b-8a83-76a507c84b35` records 594 input / 49 output tokens,
CNY0.01, with a CNY2.10 reservation. Current tariff was reread before dispatch and remains within
the approved CNY2.11 maximum. This is a genuine supplier result, not the prior synthetic qualification.

Administrator enabled r8 using A's retained result. All 12 release preflight checks passed; candidate
`598e6caf-9573-4e9d-91b6-468c7df9d77b` became active deployment
`1daa7875-7cfd-4378-832b-b07b74e07f06`. Existing Web channel now routes new conversations to r8;
old r5 deployment/conversations and H5 r6 remain. All three approved calls passed; details and
verbatim inputs are in [the paid execution record](LOCAL-SYSTEM-L03-PAID-EXECUTION-20261104.md).
The batch is exhausted: three claims, CNY0.03 total, no further call authorized by this batch.


## Same-request recovery repair and final checks

The third interaction response was deliberately lost once. `重新读取回复` recovered that exact
turn without another provider claim. Its subsequent query completed, but the page lost the query
response and offered no read-only recovery button. The conversation now exposes `重新读取本轮记录`
after a read error. The same invocation `48935219-4d50-46c0-9078-0035c176e521` and result
`2d107975-e956-4d8a-9c08-2549ad5b9333` recovered all four original rows; no new message/query was
submitted. The first recovery needed about 12.7 seconds, close to the 15-second browser deadline.
Query recovery now reads invocation and receipt together under one current-authority check. Retained
summary rows already present in the freshly authorized page avoid unrelated detail/task reads;
missing rows still require the original permission read. Same-path recovery then measured 7.038
seconds. These are single local observations, not a performance guarantee. No permission was added.

The execution projection also represents a configured-but-unbound model scope as unavailable instead
of losing the whole usage panel. Tests retain denied/revoked cases, immutable receipts and one-dispatch
assertions. Final selected API run: 146 passed, followed by two additional combined-recovery cases
and a 25-case affected rerun. Web: 180 selected tests, lint, typecheck/build passed. Focused strict
mypy (imports silent) passed 8 source/test files and 3 recovery files; the first broader traversal
found 11 existing annotation errors in batch isolation/content/business/publication modules, recorded
for L09 rather than reported as a whole-repository typecheck pass. New test typing errors were fixed.
Ruff passed. Existing invalid-fixture Pydantic warnings and the >500 kB build warning remain.

The current API/Web loaded the reviewed sources, original closed-environment launcher and credential
forwarding. Final reload checks: three health endpoints 200, zero supplier calls during reload,
retained unknown outcomes unchanged. Worker source differs from the paid-call copy only by a Ruff
boundary annotation; exact updated source and component pin are loaded. Twenty protected file hashes
remain unchanged. Final ledger read: three successful provider claims, total CNY0.03, one invocation
for the original third query. Screenshots cover actual policy/cost history and desktop/390px recovery;
Human visual approval was explicitly received for these four screenshots. No horizontal document overflow at 390px.

## Scope limits and next ready

Actual SDK/provider evidence covers the current TEST Agent fast/intent route with the configured
DeepSeek model. Other suppliers, model fallback, streaming, reasoning/vision/reranker routes and
Analyst calls are not claimed exercised or generally composed. Parent/child aggregate ceilings share
the durable ledger; token reservation remains conservative full-context-plus-output. Old bindings
remain compatible. Metadata configuration and actual execution readiness remain separate.

No full-repository/owned destructive integration suite, paused DSH suite, PROD, external delivery,
backup restore or historical S rerun was performed in L03. Backup archive inspection and transactional
SQL reversal passed; installation/recovery reconciliation belongs to L11. Dependency/security findings
remain OPEN. No merge into release/v1, push or PR. Next ready: L04 normal knowledge source processing,
online retrieval and explicit node evidence; preserve the existing knowledge publication and calls.
