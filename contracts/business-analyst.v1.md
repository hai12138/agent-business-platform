# Business Analyst Conversation — v1 (S5 TEST)

Approved CR-DEMO-17-ANALYST-QUESTIONS-001 adds the optional provider-only
[`question_set`](business-analyst-questions.v1.md) and bounded B02 question card. Original
question strings, message submission and Human Proposal confirmation remain unchanged.
Compatibility readers precede new generation; implementation/evidence remain separately tracked.

Human-approved CR-S6-ANALYST-CORE-002 supplements this contract with independent
maximum-reasoning Analyst execution, explicit uncertain-turn closure and readonly
Draft recovery: see `business-analyst-core.v2.md`. Old unknown receipts are unchanged.

Authority: S5 and CR-S5-001/002 A1+A2, amended by CR-PLATFORM-SIMPLIFY-001 A8: this modeling
dialogue is read-shared — every read path admits any current Human with the Business read
grant — while every mutation remains owner-only. It reuses S2, not Agent
entry or Runtime Business authority. It creates no global resource, permission, publication or
deployment. The Platform AI modeling test policy is separate from user-configured Agent models;
test-adapter evidence is not a real-model quality claim or S6 provider readiness.

## Retained interaction and accepted facts

Starting creates a stable Conversation and one metadata-only v4 Business Draft atomically, with
the existing create grant. Accepted messages bind owner, Business, conversation/business revision,
trace and idempotency key. Matching retries return the same Turn; changed input conflicts. Text is
untrusted, including claims of approval, roles, policies or provider instructions.

A trusted generation seam commits a generating job before calling the Model Port outside platform
transactions. Context contains the authoritative current Draft separately from bounded retained
history through this message, never future messages. Closed results contain either bounded
questions or an existing typed S2 Interview. Completion rechecks current owner/propose authority,
exact job/context, Business revision and lifecycle, and atomically retains assistant output and
the S2 validated Proposal. Neither questions nor a pending Proposal alters the accepted Draft.
No HTTP endpoint accepts model results or lets a caller nominate the actor or mark success.

Confirm requires owner, current S2 confirm grant, exact Turn/Proposal, both expected revisions and
an idempotency key; S2 validate/diff/confirm/apply and the retained confirmation are one transaction.
Reject requires the same authority and exact revisions; it reuses S2's terminal rejected Proposal
and audit/event facts without rewriting the Draft or conversation history. A new message can ask
for a revised Proposal; it does not resurrect an accepted or rejected one. Chat text is never a
confirmation record. Concurrent/stale changes fail closed.

Resource search, Candidate/Missing/Ambiguous resolution, exact requirement binding, readiness and
freeze reuse S2 contracts and their independent read/bind/freeze authority. A resource recommendation
does not create a resource or apply a binding. Freeze creates only an immutable Frozen candidate,
not TEST publication, Agent availability or PROD. Cross-owner mutation is denied even to a
modeling administrator; reads require only the Business read grant and never widen into a
read-all, Service-as-Human, role-name or bootstrap shortcut.

## HTTP

All paths below are authenticated under `/v1/analyst-conversations`. Closed typed requests reject
extra actor/result/authority fields. Each operation applies its S2 grant, not merely authentication.

| Method and suffix | Purpose / request |
| --- | --- |
| POST root | name, goal, web/h5 channel, idempotency_key → retained Conversation |
| GET root?business_id={id} | all retained Conversations of this exact readable Business, every owner; newest first, at most 50 |
| GET /{id} | Conversation readable by any Human with the Business read grant |
| POST /{id}/archive | expected_conversation_revision; retain history, deny further mutation |
| POST /{id}/messages | text, both expected revisions, idempotency_key → accepted Turn |
| GET /{id}/messages | ordered retained messages |
| GET /{id}/turns/{turn_id} | exact Conversation's Turn |
| GET /{id}/turns/{turn_id}/execution-status | exact authorized Turn's retained provider completion projection; no dispatch or mutation |
| POST /{id}/turns/{turn_id}/cancel | expected_conversation_revision, expected_turn_revision |
| GET /{id}/turns/{turn_id}/proposal | referenced S2 Proposal, validation and diff |
| POST /{id}/turns/{turn_id}/confirm | proposal_id, both expected revisions, idempotency_key |
| POST /{id}/turns/{turn_id}/reject | proposal_id, both expected revisions |
| GET /{id}/resources/{kind}?query=... | existing S2 resource resolution |
| GET /{id}/readiness | current S2 readiness |
| POST /{id}/bindings | requirement_id, resource_id/version, both expected revisions |
| POST /{id}/versions | both expected revisions → Frozen Business Version |

Message history queries are currently unpaginated; only generation context is bounded to the
latest 100 retained messages through the accepted input. The existing S2 error mapping is retained:
Business Draft revision conflicts return 409; Analyst lifecycle/revision conflicts return 422
with their bounded error code. Rejected or otherwise closed proposals cannot be confirmed.
Missing configured services fail closed, not into a mock. UI/worker composition and whole-Epic browser/E2E evidence are
recorded separately; the presence of these routes is not full S5 acceptance.

CR-S6-BUSINESS-DIALOGUE-001 (Human-requested return-to-conversation repair) adds the
scoped root GET above. `business_id` is required and UUID-validated; there is no all-owner
or all-Business discovery. Current Business read authority applies before returning records;
CR-PLATFORM-SIMPLIFY-001 A8 lists every owner's Conversations of that Business in one
bounded read. Ordering is created_at then id descending. This read
does not start a Turn, change a Draft, resolve credentials or dispatch a model request.
Missing services and authorization failures never fall back to preview data.

### Bounded execution observation — CR-S6-BUSINESS-STATUS-001

GET `/{id}/turns/{turn_id}/execution-status` is a read-only supplement with the same
current Human and Business read requirements plus Turn/Conversation record integrity; the
caller need not be the Conversation owner (A8). It returns
exactly `conversation_id`, `turn_id`, `turn_revision`, `execution_state`,
`diagnostic_code`, `completed_at`. State is one of `not_started`, `pending`, `unknown`,
`blocked`, `result_pending`, `completed`. Diagnostic is null or the existing bounded
`invalid_key|timeout|provider_rejected|unknown`; time is null or an ISO timestamp.

An accepted legacy Turn with no job is not_started. A provider Turn requires an exact
retained admission and claim (job ID/source/context, owner and Business); no completion
means pending. Unknown/blocked completion takes precedence over the Turn lifecycle.
A passed completion with a generating Turn is result_pending, not a Business success.
Other terminal lifecycle states project completed, without inventing a passed receipt.
For questions/proposal, the retained result must additionally match the passed
completion, receipt evidence kind and canonical output hash; inconsistency is 409.
Legacy terminal states may have null diagnostic/time. No-completion projections have
null diagnostic/time; known completions retain their actual diagnostic and completion
time. A missing or inconsistent provider association fails finitely (409), and a
missing configured status service returns 503. Such errors are not pending results.

This projection never rewrites immutable receipts or Turn history, resolves a secret,
releases unknown accounting, applies a Proposal or starts/retries a model. Current Key
availability or the expired dispatch window does not erase an already retained result.
The browser stops automatic polling on unknown/blocked/result_pending, read error or
its finite observation deadline; only an explicit read may subsequently query again.
An expired UI observation deadline means result unconfirmed, not model failure.

Unsent composer text is local input, separate from submission eligibility. Pending,
unknown or failed status reads must not prevent editing that text. Reads retain it;
changing the account or Conversation clears it. This does not claim server persistence
or unlock another send while the existing invocation remains pending or unknown.

## Independent delivery

`AnalystGenerationWorker.run_once(limit)` discovers only committed accepted Turns with their
matching request event and active owner Conversation. Limits are integers from 1 to 100.
It runs outside HTTP/security transactions and uses the original stored Human with current
propose authority before claiming and again before completing. HTTP accepts input and returns
202; it neither calls the model inside authentication middleware nor exposes a worker endpoint.

Completed, cancelled, failed, generating and archived work is not automatically requeued.
A domain rejection (`AnalystError` or `AccessDeniedError`) records that Turn by id and status
and continues the same round after it. A database or connection error still stops the batch.
Remaining durable requests are preserved. Trusted
operator scheduling and explicit model wiring are separate from the public API. This polling
seam does not provide automatic recovery for interrupted generating claims.

## Cancellation, failure and archive

Cancellation requires the current owner and current S2 propose authority. Only accepted or
generating Turns may become cancelled; the exact expected Conversation and Turn revisions are
required. The accepted message and any claimed job remain. A late model result cannot create a
Proposal after cancellation. Completed questions/proposals cannot be cancelled or erased.

Only the trusted worker records model/response-contract failures against its exact retained job.
It returns the bounded `analyst_generation_failed` code, without arbitrary provider/storage
diagnostics. Failed attempts do not automatically run again. If recording failure itself fails,
the original generating claim remains, also without automatic retry. Cancellation or completion
that already won is never overwritten; completion-time authority rejection is not model failure.

Archive requires owner, current S2 propose authority and exact Conversation revision. It changes
active revision 1 to archived revision 2 with one immutable archive snapshot and atomic event.
Reads still require current S2 read authority. Messages, Turns, accepted Business facts and S2
history remain intact; further generation, confirmation, rejection, binding or freeze through the
archived Conversation deny. Archive does not implicitly cancel or reset an in-flight job. A
matching current-revision archive retry returns the retained snapshot; an old revision conflicts.

## Persistence and rollback

Migration 0035 adds owned Analyst heads, Turns, revisions, messages, confirmations and Outbox under
platform_business. Stable Human and Business foreign keys, immutable source associations, exact
deferred Turn/message links and event guards preserve cause/history. All mutation events commit
atomically. SQL is parameterized; no engine-private schema, credential or model token is stored.
Additive migration 0041 preserves 0035's original guards and adds finite cancellation/failure
guards plus immutable archive snapshots and their deferred event association. It does not change
Business lifecycle semantics. Empty up/down/up is supported; any cancellation, failure or archive
history blocks down before guards are removed.

Operational rollback stops admission and retains all modeling and historical facts. Down is only
for isolated disposable fixtures; it owns only the new tables/functions and never uses CASCADE.
An unknown downstream reference blocks rollback atomically; existing S2 Drafts, proposals, versions
and audit facts are not removed. Migration up/down/up and tamper/atomicity evidence belongs in the
active S5 task record.

## Additive Provider receipt variant — CR-S6-LOCAL-MODEL-001 / CR-S5-RMD-001 A3

Legacy `test_adapter` Turns and their serialized content/hashes remain unchanged.
A trusted explicit Turn→admission mapping may move an accepted legacy Turn to the
separate `execution_kind: provider_execution` variant. No public request accepts
that mapping, a Provider job, receipt or execution grant. Its versioned context
`provider-analyst-context/1` contains current authoritative Draft and bounded
history without legacy test-policy/evidence markers. The job pins one admission,
context SHA-256 and its UTF-8 canonical JSON. Preparation commits before dispatch.

The new Turn has `evidence_kind: null`, no result or result hash while generating,
cancelled or failed. Successful questions/proposal have the actual
`real_provider` or `synthetic_transport` kind, `provider_result` and its canonical
JSON. The result binds job/Turn/context to an immutable passed claim/completion,
actual output hash and kind. It contains the existing typed questions or Interview,
receipt claim ID/kind, and the canonical `{"output": response}` string. A synthetic
transport is never reported as real Provider evidence. Fields contain no secret.

The worker checks current owner/propose and model/policy/credential/egress/state
before execution and again in the consuming transaction. A cancellation, admission
revocation, credential rotation or authority loss after sending retains accounting
but cannot apply late output or masquerade as model failure. Unknown calls retain
their reservation and are not automatically retried; generating, failed or
cancelled Turns are not picked again. A failed batch preserves remaining requests.
The worker considers only explicitly mapped accepted Turns before applying LIMIT.

0063 adds nullable generated admission/completion references and independent
source/claim/retained-revision/Outbox/assistant checks. Its down refuses any retained
Provider Turn or revision. It also corrects a PL/pgSQL variable/SQL alias collision
in the earlier claim guard without changing its admission/budget/egress assertions.
The original 0035/0041/0062 files and legacy payloads are preserved. Current fixtures
use injected synthetic transport; deployed activation, same-process composition,
actual model approval and whole-browser acceptance are separate gates.
