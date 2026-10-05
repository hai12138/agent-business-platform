# Contextual Attachments v1 — Conversation slice

Authority: explicit C4 continuation and delegated ordinary technical scope recorded in
`docs/tasks/S6-contextual-attachments.md`. The independent Instance extension was approved on 2026-10-05;
its bounded semantics follow below. File, private Conversation reference and Knowledge remain separate.

An attachment pins a stored Conversation, owner, exact Agent Version/hash and immutable
File ID/SHA-256. No default Business, Instance or model input is inferred. Current enabled
Human owner/Agent entry and independent File read intersect on every read, download,
write and receipt lookup. File must be enabled TEST content. Mutations also require active
Conversation and its expected revision. No new grant or administrator/Service exception.

| Method/path suffix under `/v1/conversations/{conversation}` | Input/result |
| --- | --- |
| GET `/attachments` | limit 1..100, offset >=0; authorized items and sparse next_offset, no total |
| POST `/attachments` | `{file_id,purpose,expected_conversation_revision,idempotency_key}` → receipt |
| GET `/attachments/{id}` | Current authorized association and retained removal state |
| GET `/attachments/{id}/content` | Same intersection plus attached state; exact bytes, attachment/octet-stream, no-store/nosniff |
| POST `/attachments/{id}/remove` | `{expected_revision,expected_conversation_revision,idempotency_key}` → receipt |
| GET `/attachment-receipts/{key}?operation=attach|remove` | Original actor/context/operation/key plus current source authority |

Closed bodies/query keys; no actor, grant, digest, environment or Business/Instance nomination.
Purpose is 1..500 characters. At most 100 retained File associations per Conversation in
this finite profile. Same File/purpose in that context returns its existing identity; a
new command may create a distinct receipt, never duplicate bytes or a second association.
Changed purpose for the same File or reattachment of a removed association conflicts;
removed history is terminal in this slice. Separate Conversations may explicitly reference
the same independently authorized File without sharing their attachment identities.

Receipts identify key/operation/context/attachment/accepted_revision/event/time. Same
actor/context/operation/key with changed request digest is 409. Current source denial
still denies replay/lookup. Receipt acceptance is historical: callers reread the attachment
for its current attached/removed state. Missing receipt is 404, source/state/revision
conflict 409, capacity 413, redacted malformed input 422, unconfigured service 503.
Unknown writes require explicit receipt lookup; no automatic retry or compensation.

0056 adds immutable associations, one immutable terminal removal, scoped receipts and
separate identity-only `attachment.v1` Outbox. Existing File/content Outbox consumers are
unchanged; no attachment dispatcher/provider is registered. The existing platform security
transaction atomically encloses association/removal, receipt and event. PostgreSQL guards
source owner/version/hash and File identity/digest; history updates/deletes reject. The
fixture migration is explicit, isolated, restrictive and transactional. No startup migration.
Operational rollback disables the new surface and retains all data; do not run fixture down
against live databases. Existing Instance/Turn/Business records and exact versions are not
modified. No knowledge ingestion, routing worker, model send or external egress is triggered.

Upload uses existing `/v1/files`, independent file/create and the finite TXT/Markdown
profile. It does not associate automatically. An upload accepted after context revocation
may leave an authorized unlinked File; subsequent association rechecks context and denies.
Cancellation never deletes that File. Browser recovery retains only actor/context/revision/
File/command identifiers per tab, never original bytes, purpose, bearer or message text.
Navigation cannot retarget an unknown or accepted upload; current receipt and explicit
confirmation are required to associate its original context. Lost local correlation is
not cross-device recovery. Content formats, SSO, engine/model and human visual gates remain.

## Approved C4B Instance slice

Authority: explicit user approval 2026-10-05 02:08:18 UTC, recorded in
`docs/tasks/S6-instance-attachments.md`. Routes mirror the table above under
`/v1/business-instances/{instance}` with `expected_instance_revision` replacing
`expected_conversation_revision`. Record fields replace Conversation/Agent/owner with
`instance_id`, `business_id`, `business_version_id`, `business_hash`, `creator_id`.
Receipt identifies `instance_id`; otherwise finite formats and original-byte behavior match.

Each call requires a current enabled Human, existing Instance read, and independent Business
`business_attachment/read`. Writes additionally require attach or detach respectively.
All grants use the stored Instance ID, exact Business/version and TEST. `self_owned` is the
stored Instance applicant as typed Human, never File owner or attachment creator. Explicit
resource scopes contain Instance IDs. Instance has no authoritative organization fields;
organization scopes fail closed, with no membership/File-derived ownership inference.
Every referenced File independently requires current File/read and enabled TEST state.
Only the association's original creator can detach, in addition to all current grants.

Only nonterminal stored instances accept mutations at the exact expected Instance revision.
Completed/cancelled instances permit authorized historical reads/downloads/receipt lookups,
not writes or replayed POSTs. Receipts also recheck the original attach/detach permission.
Cross-user reads need the full intersection; receipt keys remain actor-private. Same File
and purpose deduplicate to one Instance association without transferring creator identity.
Cross-user duplicate association may receive its own actor-scoped receipt. Removed association
cannot be reattached. Maximum 100 retained associations per Instance; inaccessible rows are
omitted without global counts. Reads of removal history still require current source authority.

0057 is additive and separate from Conversation storage. PostgreSQL pins stored Instance,
Business/version/hash and immutable File identity; association/removal/receipt/identity-only
Outbox commit atomically with the platform security transaction. No Runtime or Task revision,
Business status, stored snapshot, File content or Conversation reference is rewritten. No model,
knowledge ingestion or engine operation. Rollback disables new surfaces while retaining facts;
restrictive fixture down is only for an owned isolated database. Shared Web/H5 recovery keeps
actor/Instance/command IDs only and never retargets uploads during navigation.
