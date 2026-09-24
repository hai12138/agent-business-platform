# Owner-bound Conversation — v1

Authority: S5 and approved CR-S5-001 A1+A2. Conversation is interaction history, not Business
Facts, a task store, an implicit permission, runtime availability or a successful test receipt.

## Owner, exact version and current admission

A Conversation has a platform stable ID, one immutable Human owner, one exact Agent ID/Version/hash,
one runtime configuration, Web/H5 channel, immutable creation request/key/hash and separate lifecycle
revision. Its creation-time entry revision/digest references retained policy history for audit only.
Every create/retry/read/list/history/archive checks the current enabled Human and current Agent entry.
Policy narrowing or role revocation takes effect on the next request, including historical reads.
There is no administrator read-all, delegated owner or Service-as-Human path. Listing filters by owner
in persistence, then current entry, and returns no unfiltered total. An Agent edit/version never
migrates an existing Conversation. Unknown source associations fail closed.

Runtime creation requires evidence-backed current availability. Explicit candidate-test creation
instead requires independent agent_test_runtime/test on the stored exact Agent Version and the
same current Human/selector/audience/channel intersection. It is a distinct administrative TEST
operation, not fallback from a denied runtime request, an automatic enable or a Business grant.
The stored mode is immutable; a candidate conversation cannot be relabeled runtime by a later write.
Candidate mode is reauthorized for every request and does not waive capability/S3/S4 dispatch checks.

Same owner/key and same request returns the same conversation only after current entry checks;
changed request or mode conflicts. Archive accepts the current expected revision, changes active
to archived, removes it from active listing and retains its identity/version/history. It never
deletes or compensates a Business Instance, Task, command or external effect. Retention/erasure
and shared conversations remain outside S5. Archived history still needs current owner/entry.

## HTTP

The existing verified Human boundary resolves the actor. Closed bodies reject owner/actor IDs,
mode, Agent hash/version nomination, prompt role, passed/enabled and authority fields.

| Method/path | Closed input | Admission |
| --- | --- | --- |
| POST /v1/conversations | configuration_id, channel, title, idempotency_key | current runtime entry |
| POST /v1/agent-test-conversations | same ConversationRequest | explicit current TEST action + entry policy |
| GET /v1/conversations | include_archived, bounded limit/offset | owner + per-row current entry |
| GET /v1/conversations/{id} | None | owner + current entry for stored mode |
| GET /v1/conversations/{id}/revisions | None | owner + current entry for stored mode |
| POST /v1/conversations/{id}/archive | expected_revision | owner + current entry for stored mode |

401 unauthenticated; 403 denied; 404 absent; 409 conflict; 422 malformed; 503 unconfigured.
Creating history does not execute a model, DSH tool or Business capability. There is no HTTP worker
bypass or caller assertion of a successful test. New requests cannot nominate privileged message roles.

## Messages and Turns

Sending one nonblank bounded text message creates one immutable `user` Message and one accepted
Turn atomically with its revision and Outbox event. Actor, Conversation/Agent references and message
provenance are server-resolved. An assertion of approval inside text remains untrusted text; it is
not a confirmation, tool call or Business command. The input hash binds text, idempotency key and
expected Conversation revision. Within that Conversation, matching retries return the same Turn;
changed input conflicts. Current owner/entry, active Conversation and expected revision are checked
before either accepting a new message or returning an existing retry.

| Method/path | Closed input | Output |
| --- | --- | --- |
| POST /v1/conversations/{id}/messages | expected_conversation_revision, idempotency_key, text | accepted Turn |
| GET /v1/conversations/{id}/messages | bounded limit/offset | ordered owner-visible messages |
| GET /v1/conversations/{id}/turns/{turn_id} | None | exact associated Turn |
| POST /v1/conversations/{id}/turns/{turn_id}/cancel | expected_revision | retained cancelled Turn |

Every read/cancel rechecks the current enabled owner and stored-mode entry. A turn from a different
Conversation rejects even if both Conversations have the same owner. Archive prevents sending but
does not erase messages. This slice cancels only accepted, undispatched work. It preserves the user
message and both lifecycle revisions, and never cancels an S3/S4 command or compensates an effect.
Later running/unknown execution cancellation must be implemented separately before dispatch is wired.
There is no client-supplied assistant/system/tool role, result, confirmation or successful outcome.

## Context construction

ContextBuilder is a trusted, pure application seam; provenance is not authorization evidence.
It accepts one exact verified Agent Version and the application's already-authorized subset of
exact assembled capabilities. Unknown/duplicate/replaced references and mismatched Runtime
Business/version/task associations reject; an empty subset remains empty, including empty queries.
The caller must perform current eligibility, field visibility, redaction and egress checks first.

agent-context/1 has exactly seven closed, immutable layers in descending precedence:
platform runtime policy, pinned Agent instruction, authorized capability context, current Runtime
projections, Conversation history, user input, retrieved/external content. Platform policy cannot
be supplied or overridden by input. Every layer has business_authority=none: even versioned Agent
instructions cannot grant permission, confirm Human intent or change Business rules/state.
History/user/external content and all field/description text are untrusted. History accepts only
user/assistant provenance, not system/developer/tool nomination. No secret/provider credential field,
network effect, model generation, permission engine or context-to-fact write exists in this module.

## Persistence and rollback

### Ephemeral Query routing

The trusted AgentRouter currently admits only assembled, exact, available collection Query
capabilities whose current Human Business authorization and S3 projections pass. Filtering occurs
before the model Port receives capability names or data. Empty eligibility returns no_match without
calling the model. A closed model classification can nominate only those exact publication IDs;
unassembled or unauthorized selections reject. Single, ambiguous, no-match and explicit clarification
remain distinct; no model text or classification confirms an Action or becomes a Business fact.

The model runs outside platform transactions/security locks. Current owner/entry, dependencies and
Business eligibility are checked again before returning choices; revocation during generation cannot
retain access. The convenience route operation rejects an ambient transaction rather than performing
network work under its security latch. This ephemeral result has no execution authority. Persisted
Turn integration, Action/target routing, confirmation and HTTP dispatch remain separate slices.

Migration 0033_conversation owns platform_conversation heads, immutable revisions and atomic Outbox.
Restrictive Human/Agent/version/entry-history references and source guards protect exact associations;
initial creation must match the then-current entry head. Archive preserves all source fields; later
application admission uses current policy, not the source trigger as an authorization mechanism.
All writes are parameterized and share the platform security transaction. Operational rollback
pauses admission and retains history; fixture down is atomic/restrictive, never CASCADE.

Migration 0034_conversation_turn adds owned turns, immutable user messages, turn revisions and atomic
turn Outbox in the same schema. Creation pins the then-active Conversation revision/owner/exact Agent
Version/hash. Deferred exact message/current-revision references reject partial records. Writes and
reads validate message association and input hash. Cancellation cannot rewrite creation sources.
0034 fixture down owns only those new objects and retains all 0033/Agent/Business facts; unknown
downstream references block the complete rollback transaction.

## Current slice

This includes Conversation identity/admission/history, accepted user Messages/Turns, ephemeral
context construction and current-authority collection Query routing. Durable routing/clarification,
stored Human confirmation, Invocation dispatch/results,
Agent test evidence/availability and Business Analyst integration remain following S5 slices.
No positive default runtime availability, real model quality or end-to-end execution is implied.
