# Explicit task knowledge reads v1

Authority: approved ordered current-local completion plan, L04. This additive surface uses the
existing immutable Business Blueprint requirements and Human-confirmed ResourceBindings. No new
Blueprint field, automatic binding, Business rule, task action or permission grant is introduced.

- `GET /v1/human-tasks/{task_id}/knowledge` returns the exact instance Business Version, task revision,
  node and its confirmed knowledge requirements, plus canonical configuration digest.
- `POST .../knowledge/reads` accepts `expected_task_revision`, `configuration_digest` and a UUID
  `idempotency_key`. It explicitly reads the bound published original sources and atomically records
  an immutable read receipt and Outbox event. It does not change task/instance/flow state, call a model,
  retrieve from the engine, confirm a workflow result or assert that the Human understood the text.
- `GET .../knowledge/receipts/{key}` returns the original actor's receipt after current authorization
  and exact source checks. Task revision may have advanced; immutable version/node/bindings and
  originals must still match. Recovery never repeats a POST or records another read event.

All routes require current Human task-read authority and current read access to every knowledge/File
reference; publication origin checks preserve legacy versus normal source eligibility. Every required
binding must be confirmed and its requirement description covered by the exact knowledge publication.
No implicit model inference supplies missing knowledge or coverage. Reading a page performs only GETs;
the Human explicitly starts the recorded read. A receipt does not gate task completion.

Evidence contains actor/trace/request IDs, timestamp, frozen Business/version/node/requirement
references and complete original text projections with File/source/extraction hashes and positions.
Limits: 100 source projections and 262,144 UTF-8 bytes. Original and projection hashes are distinct
for PDF/DOCX/HTML; no truncated excerpt is presented as complete. Empty/unavailable/oversized originals
fail without a read record. Responses use `Cache-Control: no-store`.

The browser stores only original request metadata, never source text, in session storage. After an
unknown response it locks new reads and offers exact GET recovery. A missing receipt remains unknown;
identity changes hide old content. Known rejected initial writes may clear the local pending request.
Restoring an accepted receipt on refresh does not create another read.

Additive storage: `migrations/proposals/task_knowledge_reads.up.sql` creates one append-only table
in `platform_runtime`, referencing existing tasks, users and content Outbox events. The insert guard
matches exact current task/instance/version/node/revision. The down script refuses retained evidence.
Current-local deployment uses a full backup, rollback-only validation and unchanged prior-table
content checks; no formal migration number is claimed until the later installation consolidation.
