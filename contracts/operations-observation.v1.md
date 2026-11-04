# Operations observation v1

Authorized by the current-local L02 plan (2026-11-04). This is a read projection over existing
platform facts, not a new source of business state. No migration or event rewrite.

## Authority and routes

The installation's authenticated environment owns the directory. Platform actions `audit_event/read`
and `audit_event/export`, and `runtime_observation/read` and `runtime_observation/export` are separate
catalog entries; bootstrap/ADMIN_ACTIONS stay unchanged. Existing explicit deny and installation-admin
semantics apply. These global metadata permissions do not grant instance/task operations or conversation
content reads. Object links continue through their normal detail authorization.

- GET `/v1/operations/summary`: runtime observation read; current environment totals for instances,
  active instances/tasks, failed or unknown commands, intervention instances, active release deployments,
  bound channels and distinct Agents with active releases. These are facts, not overall health or proof
  that every release dependency remains usable.
- GET `/v1/operations/audit`: audit read; permission decisions and retained identity, role, business,
  Agent, release and workflow events.
- GET `/v1/operations/runtime`: runtime observation read; current commands/instances/tasks, recorded Agent invocations and immutable
  workflow events. Retained action execution links associate commands with exact Agent Versions. Missing associations stay null.
- POST `/v1/operations/{audit|runtime}/export`: the matching read **and** export actions, body
  `{query: ObservationQuery, expected_digest: sha256}`. Exports only the displayed page as UTF-8 BOM CSV.

All responses, including errors, use no-store. The read model includes IDs, source, event/command action,
result, timestamp, recorded actor, resource type, error code and correlation IDs. It excludes raw facts,
fields, model prompts, conversation text, keys and contact data. Identity/role/design audit events without
an environment are installation facts; runtime schema v1 remains TEST-only.

## Query and consistency

Filters: source, exceptions-only, literal substring `query` (maximum 160 characters), exact outcome, business/instance/actor
UUID, trace string, aware from_time/as_of; limit 1–200 (50 default). Server ordering is descending
`(occurred_at, source, id)`. The opaque cursor contains that tuple and requires the original as_of.
`total` counts the entire filtered set through as_of, not only the current page or the remaining cursor.
No query interpolation, arbitrary SQL, raw payload search or unlimited export.

Response: items, total, as_of, next_cursor and SHA-256 digest of the canonical page with its digest field normalized to an empty string.
Immutable events page consistently for a fixed upper time bound. Current-state rows may change between
reads and move out of the bound; this is a current observation, not an MVCC snapshot or historical state
reconstruction. Export rereads the query and rejects with 409 if its digest differs, rather than exporting
a changed page. Refresh starts a new observation. 422 identifies invalid filters/cursor; unavailable data
is an error and never a zero/empty success. Read or export rejection does not invoke runtime commands.

## UI and compatibility

Existing audit and execution-chain routes replace their unavailable states with bounded filters, table,
pagination, read-only detail and download. Current source selection distinguishes instances, tasks and
commands from historical events. Business/Agent/instance/command/trace links use actual stored IDs.
The homepage uses real environment counts; directory windows retain their existing explicit 100-row labels.
Loading, no matches, denied/error and export conflict remain distinct. No new menu, dependency, grant,
model request, task transition or modification to retained publications is required.
