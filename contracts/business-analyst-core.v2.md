# Business Analyst core execution supplement

Approved CR-DEMO-17-ANALYST-QUESTIONS-001 supplements provider questions and permits
modeling-guidance /3 under the compatibility-first sequence in
[`business-analyst-questions.v1.md`](business-analyst-questions.v1.md). Old /1 and /2 contexts
and hashes remain valid; the /2 implementation described below is not silently enabled as /3.

The separately approved F10B guidance follow-up adds `analyst-modeling-guidance/4` readers
before selecting its writer. It restates the already implemented phase-required rules; no
new runtime semantics, question schema, SQL guard or execution authority is introduced.
Absent guidance and /1, /2, /3 contexts retain their original rule text, canonical bytes,
hashes, claims and receipts. Unknown versions and tampered evidence remain rejected.

The work-order modeling repair adds `analyst-modeling-guidance/5` readers and selects it
as the writer. /5 adds three statements already enforced by proposal normalization:
transfer, delegate, withdraw and cancel stay actions on the current human task; a role
handler with no named Human is a claimable pool; a role question does not name a role
that is not an option. /1–/4 bodies, hashes and receipts stay unchanged.

The Human-approved 2026-11-20 repairability follow-up adds `analyst-modeling-guidance/6`
readers and selects it as the writer. /6 appends one statement already enforced by
Blueprint validation: each field id appears at most once across ui_fields. /1–/5 bodies,
hashes and receipts stay unchanged. Separately, a platform-rejected proposal Turn may now
queue exactly one automatic repair Turn whose stored request text is the same
"按以上问题修正后重新生成" the Human was asked to send; it owns its own trusted admission,
metered claim and receipt. Content rejections (`analyst_output_invalid_json`,
`analyst_output_schema`) and platform validation failures are repaired the same way; only
`analyst_output_truncated` and a repair Turn itself never queue another. Before queueing, the owner's
current `business_definition` propose authority is checked with the same decision a Human send uses;
a denied owner gets no repair. A repair Turn that cannot be admitted is cancelled through the owner
cancellation path so the conversation is not left with an open Turn; the original failure is kept.
(Human-approved 2026-11-20.)

The Human-approved 2026-11-20 parameterized-action follow-up adds
`analyst-modeling-guidance/7` readers and selects it as the writer. /7 appends one
statement already enforced by Blueprint validation: transfer, delegate and
add_participant actions must declare an explicit target_scope naming the roles that
may receive the task. /1–/6 bodies, hashes and receipts stay unchanged.

Authority: Human-approved CR-S6-ANALYST-CORE-002 (2026-10-14). Retain existing
Conversation/Proposal/confirmation/Draft boundaries. This is not live activation.

## Independent Analyst execution

Model strategy/consumption limits govern published Agent applications. Trusted
Analyst admission uses optional `configuration.execution_profile=business-analyst-max/1`;
None is excluded from historical/default dumps. Only Analyst/platform-modeling may
use it. CR-S6-AGENT-INTENT-REAL-001 adds a second, separately profiled consumer,
`agent-intent-classification/1` (agent_runtime/intent_classification only; see
`agent-runtime-test.v2.md`); neither profile may admit the other's pool or task. Probe/Agent behavior and old claims remain compatible. Keep exact selected
model and persistent credential; no implicit supplier/model swap or reasoning downgrade.

Pinned DSH supports thinking enabled/reasoning max. Profile requests and host checks
those exact values. Offline wire evidence does not prove supplier execution. Reasoning
text is never retained, logged or shown. Reasoning tokens are a subset of completion
tokens, not an additional charge. No tools, automatic retry or global resource creation.

No aggregate/per-call financial quota rejects Analyst requests. Usage and price-based
metering remain truthful; unknown stays unknown. Positive ledger reservation represents
estimated maximum technical use, not spendable user credit. Keep association/numeric
representation invariants; do not fabricate missing usage/tariffs. Real dispatch still
requires a valid separately approved activation and explicit Human action.

Technical resource profile: total 600 seconds, idle 120 seconds, output 65536 tokens,
context 128 KiB, final content 256 KiB, SSE wire 16 MiB. These bound resource use, not
spending. Do not silently reduce them by Agent policy or probe call settings.
Approved [CR-DEMO-19-ANALYST-OUTPUT-001](../docs/tasks/CR-DEMO-19-ANALYST-OUTPUT-001.md)
raised output from the initial 32768 for new admissions only; stored 32768 admissions
stay readable and verifiable. A complete, metered DSH receipt with `finish_reason`
`max_tokens`, reported in-bound usage, one dispatch and invalid content is a platform
`content_rejected`/`truncated` verdict that fails the Turn as `analyst_output_truncated`
without model text. Every other incomplete, unproven or unreported case stays unknown.
Keep saved probe defaults unchanged. Optional qualification `analyst_execution_profile`
reports the effective profile; old servers must not be advertised as maximum reasoning.

## Streaming and authority

Host alone retains the real Key, DNS/IP/TLS and final pre-send checks. Internal pull
stream sends bounded chunks to DSH as they arrive, preserving its idle progress.
At most one POST and one outstanding read; no native network fallback. A serialized
monitor rechecks current authority every second during execution. Chunk processing
uses a cheap cancellation/deadline signal; revocation/error closes I/O. Dispatch and
result application still require full current checks. No cached decision authorizes
another action. Finite read-count/byte/timing diagnostics exclude bodies/secrets.
HTTP 200/DONE never prove valid finish, content or usage by themselves.

## Context and proposals

Use current Draft and dialogue plus optional explicitly non-authoritative
`pending_proposal` reference/interview for the same Business/base revision. Existing
provider context /1 gains this optional field; exclude None to preserve old hashes.
All new context participates in canonical hashing. Stale/confirmed/rejected proposals
never replace current Draft. Keep stable IDs and current BPMN/workflow/data/UI
contracts, with no parallel workflow language. Concise guidance distinguishes questions,
proposals and accepted facts. Full Python/domain validation remains mandatory even
when schema annotations sent to the model are reduced; no hard-coded test Business.
If valid provider JSON is rejected by the exact `invalid_proposal` domain validation,
end that Turn as failed before persisting any Proposal. Retain the passed transport
receipt and its metering, leave Draft unchanged, and permit a later explicit Human
message. This does not relabel database, authority, revision or unknown failures.

## Modeling assistance and structured Turn failure (CR-S6-ANALYST-AUTONOMY-001)

Provider context /1 gains two optional, None-excluded fields that participate in the
canonical hash: `role_catalog` (≤100 `{resource_id,version,name}` Business Roles the
same search already exposes; sorted by id; no members, policies or grants) and
`modeling_guidance:{version:"analyst-modeling-guidance/1"|"analyst-modeling-guidance/2",rules}` (platform rule text
describing the compile-time BPMN/runtime constraints); new Turns record /2 (CR-S6-ANALYST-AUTONOMY-002); /1 remains valid for existing Turns. Neither field is authority: the
model still proposes, Python/domain validation still decides, and Roles absent from the
catalog must become questions rather than invented IDs.

Before typed validation the platform applies only deterministic, idempotent shape
normalization to `set_runtime_definition.human_tasks` (null user list, redundant
applicant flag, Role-scoped designation without users → `pool`, missing default
completion, `confirmation`, outcome = action name, actor/assignment agreement, pool
`claim`). It never adds a Role, user, field or action that the output did not reference.

Completed model text that is not JSON or fails `AnalystResponse` becomes the validator
outcome `{kind:"content_rejected",code:"invalid_json"|"schema",problems}`. Problems are
≤20 `{path,type,message}`: sanitized structural path, Pydantic error type and platform
template text; input values, union tags and unparsed values are never echoed. The DSH
content state remains `analyst_valid` and the receipt `passed`, so the metered call is
not reclassified as unknown. The Turn ends `failed` with
`failure:{code:"analyst_output_invalid_json"|"analyst_output_schema",problems}`.

Every non-revision `ModelingError` raised by propose (including `invalid_proposal`,
`proposal_not_executable`, `proposal_has_no_changes`, `proposal_cannot_confirm_binding`)
likewise ends the Turn `failed` with `failure:{code,problems}`, no Proposal and an
unchanged Draft. `RevisionConflict`, authority, database and unknown completions keep
their existing behavior. A failed Turn with `failure` also appends one assistant
message containing only the code and problems plus an instruction to reply, so the next
explicit Human message carries it in `conversation_history`. There is still exactly one
provider call per Human message and no automatic retry.

Persistence requires additive migration `0074` (amendment A4-M): the database admits
exactly one object-valued `failure` on a provider Turn's single `generating` -> `failed`
transition, with every other field unchanged, and one assistant message on such a Turn.
Failed Turns without `failure` still refuse assistant messages.

## Explicit uncertain-turn closure and read recovery

Reuse owner/revision-checked turn cancel for accepted/generating Turns. A known unknown
completion remains immutable when its generating Turn is cancelled. The page offers
`结束本轮，保留记录` with explicit confirmation; it does not refund or retry. Fresh
readback of that exact cancelled Turn permits a new explicit message/new Turn. Lost
cancel response allows read recovery only. Pending/result_pending cannot use this
shortcut; old claims cannot be reinvoked. Server send refuses new messages while an
accepted/generating Turn is open, after checking exact stored idempotent replay.

New worker failures whose exact claim already has an unknown completion retain the
generating lifecycle until explicit cancellation; a completed unknown must not be
folded into a generic failed Turn. Historical failed Turns remain terminal and immutable.
For an old failed Turn with an exact completed unknown receipt, the page offers an
explicit `保留记录，开始新一轮` confirmation, followed by fresh Turn/status reads. It
does not POST cancellation or rewrite that terminal row; only a later Human message
creates a new Turn. Pending/result_pending/blocked receipts cannot use this exception.

Manual read recovery reloads matching Turn/history/Proposal/current Draft. A committed
confirmation followed by GET failure recovers the stored revision without another
confirmation/model call. Scope changes discard late UI responses. No cancelled result
creates a late Proposal; unknown accounting remains visible after closure.
If Proposal is confirmed, its matching Draft must have revision greater than the
Proposal base revision before a confirmation recovery lock is cleared. A raced old
Draft read remains a read conflict, never evidence that the confirmed change is visible.

Historical context canonical strings retain their 1,048,576-character contract ceiling;
new profile input additionally enforces 128 KiB UTF-8. Output canonical allows 327,680
characters, provider-result canonical 2,097,152, accounting for JSON escaping and
envelopes while preserving the 256 KiB raw final-content transport limit.

## Evidence and rollback

Offline acceptance includes real pinned DSH/synthetic transport, full workflow/data/UI
Proposal, explicit accept/reject, conflict/idempotency, unknown/new-turn isolation,
readonly recovery and isolated PostgreSQL stop/start readback. Real model semantics
and production deployment remain unproven. Future rollback selects the prior artifact
with new dispatch closed, preserving history; evaluate new optional payload fields.
