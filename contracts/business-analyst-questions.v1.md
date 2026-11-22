# Business Analyst question set — v1

Authority: Human-approved CR-DEMO-17-ANALYST-QUESTIONS-001, 2026-10-21.
This supplements `business-analyst.v1.md` and `business-analyst-core.v2.md`; implementation
and evidence are tracked separately. It does not change DSH tools, execution or permissions.

## Closed optional provider result

The existing provider Questions response retains `kind:"questions"` and `questions:string[]`.
Only this response may additionally contain `question_set`; no new Turn top-level field,
message-request field, endpoint, table or result kind is introduced. Legacy test_adapter
results remain unchanged. Provider fixtures use explicit synthetic_transport evidence.

The platform-owned structure is:

```text
question_set: {
  schema_version: "analyst-question-set/1",
  items: [{id, question, options: [{id, label, description?}]}]
}
```

- items contains 1–12 questions; each question is nonblank and at most 1000 characters.
  Its question texts must exactly equal questions in length, order and content.
- Question IDs are nonblank strings of 1–64 characters, unique within the set. Option IDs
  have the same bounds and are unique within their question. They confer no authority.
- Each options array contains 2–5 suggestions or is empty for a free-response question.
  Labels are nonblank, 1–160 characters and unique within the question; optional description
  is a string of at most 500 characters. Duplicate IDs/labels and unknown fields are rejected.
- The platform always permits a custom answer. No provider field selects an answer, disables
  custom input or creates an approval. This version adds no multi-select or conditional branching.
- When absent, question_set is omitted from serialization; old canonical strings and hashes
  remain byte-identical. A present set participates in the complete output/result canonical
  representation and receipt validation, including its options. It cannot be a UI-only overlay.
- Existing Turn.questions and assistant-message text remain the original string projection
  and newline join. Neither questions nor answers apply a Proposal or modify an accepted Draft.

Invalid new output follows existing bounded structural failure handling, never silent repair,
discarded option fields, automatic retry or conversion of invalid evidence to successful legacy data.

## Reading before writing

Readers first accept both the old response and the new provider structure, plus modeling-guidance
versions /1, /2 and /3. The current /2 writer and old generation schema remain selected until the
separate generation step. Merely adding a reader must not widen the automatically generated
AnalystResponse schema or permit new outputs through AnalystOutcome prematurely.

New generation records `analyst-modeling-guidance/3` and uses the approved provider question schema
within the existing single dispatch. Old versions remain readable. Missing suggestions may use
free response; legacy questions remain readable without fabricating options. No extra call creates
options, and no native DSH ask_user_question or suspended tool lifecycle is enabled.

Before live persistence of either /3 context or question_set, verify an exact compatible rollback
artifact across API, worker/validator and Web readers. That artifact must retain old generation
behavior while reading both formats. Once new data exists, rollback disables both /3 and new-schema
generation using that compatible artifact; it never rewrites history or loads an incompatible parser.

The existing SQL guards are unchanged. Complete generation, retained result/history, receipt,
Outbox and fresh-process/database-restart readback must pass against disposable PostgreSQL.
A skipped integration test is not evidence. If any migration or guard change is necessary, stop;
this approval includes none. No live database migration or real model request is implied.

## F10B guidance follow-up

The approved F10B follow-up first adds /4 context readers, then separately selects the
`analyst-modeling-guidance/4` writer. The work-order modeling repair then adds /5 readers
and selects the /5 writer for the action-versus-route and role-pool statements. The /3
generation description above records the
preceding question-set rollout; `analyst-question-set/1` and its output schema are unchanged.
Only one rule changes: required fields editable by any human task may be absent at start;
start requires the other required fields. After merging stored and submitted values,
submit/approve/complete require this task's required editable fields; reject/return retain
only start-required fields, and claim imposes no required-field check. Optional fields and
existing type, range, source and node-editability validation remain unchanged.
These are projections of the runtime rules, never model-granted authority. Readers preserve
absent guidance and original /1–/3 bodies, canonical evidence, claims and receipts without
rewriting history. A rollback must retain /4 read support while disabling /4 generation;
the same disposable PostgreSQL and fixed-DSH validation gates above still apply.

The Human-approved 2026-11-20 repairability follow-up adds `analyst-modeling-guidance/6`
readers and selects the /6 writer: each field id appears at most once across `ui_fields`, a rule
Blueprint validation already enforces. The Human-approved 2026-11-20 parameterized-action
follow-up then adds /7 readers and selects the /7 writer: `target_scope` is required for the
transfer, delegate and add_participant task actions, again a projection of existing Blueprint
validation. Both leave `analyst-question-set/1`, its output schema and the /1–/5 bodies, hashes
and receipts unchanged; readers preserve absent guidance and earlier versions without rewriting
history, and a rollback retains /6 and /7 read support while disabling their generation.

## B02 question interaction and answer message

The existing conversation column shows one question at a time, its number/total and answered count.
Suggestions are single-choice with no preselection; the final choice is editable custom input.
Empty options and legacy questions offer free input. Previous/next navigation preserves all local
answers and makes no request. A final summary permits revisiting any answer before one explicit submit.

Submit serializes the source question Turn reference, original question numbers and actual Human
answers in order into one existing message. The retained question history supplies full question
texts; repeating 12 maximum-length question texts must not consume the answer's 8000-character budget.
UI review still shows full questions. Count characters consistently with server validation, including
Unicode; reject unanswered, blank custom or oversized answers without truncation. A selected answer
uses its label, not only an opaque option ID; suggestion descriptions are display-only.

Use the original owner/revision/idempotency/message/invocation checks and send lock. Question-card
Enter edits text without submitting the set; ordinary composer Enter keeps its existing behavior.
The ordinary composer remains available under its existing rules; its unsent text is not cleared
or implicitly appended by question-card submission. Neither submission confirms a Business Proposal.

Answers live in parent-owned memory scoped to identity, conversation, source Turn ID and revision,
not only in a child mounted while current Turn.status is questions. Same-Human renewal and read-only
status reload preserve them; identity/conversation changes clear them and late responses are isolated.
No browser storage or preservation across document reload/close is promised. Authentication loss
keeps ordinary answer text available for handling while original protected-operation gates apply.

Distinguish a confirmed accepted message from complete UI success: acceptance makes the old set
non-submittable even if later history read fails. Uncertain acceptance preserves answers for inspection
and retains the original unknown-write lock until exact readback. Only a current successful callback
or confirmed readback ends local answering; next-model success is not required. An unknown invocation
still blocks replay. Free-text acceptance also retires the old set; old history cannot reopen it.
