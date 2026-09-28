# Business Analyst Conversation — v1 (S5 TEST)

Authority: S5 and CR-S5-001/002 A1+A2. This owner-only modeling dialogue reuses S2, not Agent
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
not TEST publication, Agent availability or PROD. Cross-owner access is denied even to a modeling
administrator; no read-all, Service-as-Human, role-name or bootstrap shortcut is introduced.

## HTTP

All paths below are authenticated under `/v1/analyst-conversations`. Closed typed requests reject
extra actor/result/authority fields. Each operation applies its S2 grant, not merely authentication.

| Method and suffix | Purpose / request |
| --- | --- |
| POST root | name, goal, web/h5 channel, idempotency_key → retained Conversation |
| GET /{id} | current owner-visible Conversation |
| POST /{id}/messages | text, both expected revisions, idempotency_key → accepted Turn |
| GET /{id}/messages | ordered retained messages |
| GET /{id}/turns/{turn_id} | exact Conversation's Turn |
| GET /{id}/turns/{turn_id}/proposal | referenced S2 Proposal, validation and diff |
| POST /{id}/turns/{turn_id}/confirm | proposal_id, both expected revisions, idempotency_key |
| POST /{id}/turns/{turn_id}/reject | proposal_id, both expected revisions |
| GET /{id}/resources/{kind}?query=... | existing S2 resource resolution |
| GET /{id}/readiness | current S2 readiness |
| POST /{id}/bindings | requirement_id, resource_id/version, both expected revisions |
| POST /{id}/versions | both expected revisions → Frozen Business Version |

Message history queries are currently unpaginated; only generation context is bounded to the
latest 100 retained messages through the accepted input. The existing S2 error mapping is retained:
stale revision/conflicting state denies; rejected or
otherwise closed proposals cannot be confirmed. Missing configured services fail closed, not into
a mock. UI/worker composition, model-fault/cancel recovery and whole-Epic browser/E2E evidence are
recorded separately; the presence of these routes is not full S5 acceptance.

## Persistence and rollback

Migration 0035 adds owned Analyst heads, Turns, revisions, messages, confirmations and Outbox under
platform_business. Stable Human and Business foreign keys, immutable source associations, exact
deferred Turn/message links and event guards preserve cause/history. All mutation events commit
atomically. SQL is parameterized; no engine-private schema, credential or model token is stored.

Operational rollback stops admission and retains all modeling and historical facts. Down is only
for isolated disposable fixtures; it owns only the new tables/functions and never uses CASCADE.
An unknown downstream reference blocks rollback atomically; existing S2 Drafts, proposals, versions
and audit facts are not removed. Migration up/down/up and tamper/atomicity evidence belongs in the
active S5 task record.
