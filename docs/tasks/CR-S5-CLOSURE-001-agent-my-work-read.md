# CR-S5-CLOSURE-001 — exact Agent-scoped shared My Work read

Status: APPROVED A — direct user approval on 2026-10-04 for CP3 implementation,
authentication routing, tests and a scoped local commit in this repository.
Model adaptation and model tests are paused; this approval does not reopen them.

## Verified gap

`RealUserRuntime.tsx` currently accepts a caller Business filter or displays an
unconnected-Agent warning. `AgentEntryDiscovery` returns current ordinary entry
and publication labels, not authoritative Business/version scope. Existing runtime
task/instance reads accept a Business filter, not an exact Agent configuration.
The administrative Agent/publication readers cannot be repurposed as ordinary-user
authority. A frontend-only scope filter would not establish the required boundary.

CR-S5-RMD-001/002 approve discovery, recovery and administration surfaces, but do
not list an Agent-scoped My Work endpoint. No source or permission semantics may
be silently expanded to close this gap.

## A — one bounded read surface (recommended)

GET `/v1/agent-runtime-configurations/{configuration_id}/my-work`

- Query: required `channel=web|h5`, required `kind=tasks|instances`, optional UUID
  `after_id`. Fixed underlying page size 100, matching shared Runtime readers.
- Closed response: current configuration ID/revision, exact Agent ID/version/hash,
  and a discriminated tasks/instances page containing the unchanged `TaskPage` or
  `InstancePage` DTO. Preserve the underlying next cursor; no inaccessible totals.
- Require current enabled Human, ordinary runtime entry/audience/channel/availability
  through `AgentEntryService.require_entry`, never candidate TEST entry or authoring
  permission. Re-resolve exact selected publications/dependencies against the
  immutable Agent version; mismatch/unavailable source fails closed.
- Derive a set of exact `(business_id, business_version_id)` pairs from those
  selected publications. Reuse `RuntimeQueries.my_work/instances` and their current
  per-row Task/Instance read authorization, then intersect on the server with that
  exact set. Keep original IDs, states, histories and Runtime command interfaces.
- Agent scope grants no capability, Task or Instance permission. Empty assembly
  returns empty items. Completed tasks remain readable when shared authority allows.
  Sparse/empty underlying pages may have a next cursor; do not infer exhaustion.
- GET performs no model call, dispatch, Task mutation or availability change. Existing
  authorization auditing remains. Missing composition 503, current denial 403,
  invalid/stale sources fail closed under existing error mapping.

The existing Agent My Work UI selects an exact available configuration from ordinary
discovery, invokes this route and renders shared Runtime components. Global My Work
remains global. Switching exact Agent/version clears prior reads; every Task Action
still uses its original independent current authorization.

## Scope, compatibility and validation

Owning S5 contract/OpenAPI, service/read adapter, frontend mapping and tests only.
No new permission/action/grant, schema/migration, stored state, dependency, Figma edit,
DSH Core change or PROD/S6 scope. Existing routes and DTOs retain their meaning.

Real PostgreSQL/public HTTP tests: same original Task/Instance as global reads;
exclude foreign Business and other version of same Business; multi-Business union;
wrong/disabled Human, entry/channel/availability and read-permission revocation;
changed source/hash; sparse pagination; empty assembly; no execution side effects.
Client/browser: explicit exact entry selection, cross-entry state isolation, same
task IDs/history/receipt and no preview/caller Business filter authority.

Rollback: remove the additive route/UI connection, retain all facts and existing
global My Work behavior. No data rollback or privilege migration is necessary.

Alternative B: retain the explicit unconnected-Agent message and global My Work link.
This avoids adding the route but leaves CP3 and Gate A incomplete; it is not acceptance.

Decision: A approved within the above boundaries. CP3 completion does not establish
overall S5 acceptance or pass Gate A/B; their independent evidence remains required.
