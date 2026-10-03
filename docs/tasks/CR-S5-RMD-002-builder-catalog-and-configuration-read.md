# CR-S5-RMD-002 — Builder discovery and refresh-safe configuration lookup

Status: APPROVED A — explicit user decision 2026-10-03. CR-S5-RMD-001 A1+A2+A3 remains approved.

## Verified gap and outcome

Formal A03 `28:343` / A05 `121:511` select whole published Business versions and their published
Business Capabilities. `agent/publication_api.py` exposes GET by publication/candidate ID, but no
directory. `HttpRepository.integrations` lists Enterprise Capabilities, not Business Publications;
it is not an interchangeable source. `AgentConfiguration.publication_ids` requires the latter.
No valid ID list can be discovered by a new Agent without an operator hand-entering IDs or preview
facts. Neither workaround satisfies the formal Builder. CP0 A1 omitted this authoring lookup.

`agent/entry_api.py` exposes PUT configuration by exact Agent/version and GET by configuration ID;
after a fresh navigation an administration client knows the former pair, not necessarily the ID.
The repository already supports `find(version_id)`. An additive read avoids local-storage state
as the configuration authority and does not mutate configuration.

## Recommended A — two additive reads, no new semantic capability

1. GET `/v1/business-capability-publications?limit=1..100&offset>=0` with optional exact
   `business_id` / `business_version_id` filters. Stable bounded underlying-page ordering;
   per-row current enabled Human and existing `business_publication/read` checks. Return a closed
   item containing existing `TestPublication`, existing `PublicationCandidate`, and the authorized
   frozen Business's public name/purpose (existing Business read admission), exact version/hash.
   Ineligible rows are omitted, no inaccessible totals. Disabled publications can be returned as
   explicitly disabled administrative facts; only enabled/exact available rows are selectable.
   Runtime dependencies and current authority are independently rechecked at freeze/test/execute.
   No permission policies, private model context, external credentials, automatic publication,
   grant or TEST success. Grouping in the client uses exact Business/version, not name.
2. GET `/v1/agents/{agent_id}/versions/{version_id}/runtime-configuration` returns the existing
   `AgentRuntimeConfiguration` or a closed explicit absent result. Current independent
   `agent_test_runtime/read` and exact Agent/version pair checks. No automatic configure/test/deploy.
   Existing PUT and GET-by-ID remain unchanged.

Scope: S5 authoring/read adapters, owning versioned contracts/OpenAPI/mapping/tests only. No schema,
migration, dependency, new permission/action catalog, Business definition or Figma change. Existing
versions, instances and configuration histories retain their IDs/hashes and behavior.

Alternative B: operator supplies known publication/configuration IDs out of band. This permits
limited existing-API diagnostics but does not close A03/A05 product acceptance; not recommended.

## Validation, rollout and rollback

Public Service/Repository and HTTP tests: exact source/version grouping; bounds/filter validation;
enabled/disabled/wrong Human, revoked permissions, cross-business filtering/no inaccessible totals;
no read side effects; no Enterprise/Mock fallback; configuration absence and pair mismatch;
browser visible selection/cancel/apply and fresh navigation restore, S1–S5 regressions.
Real DB checks wait for the task-owned isolated Linux namespace. Transport doubles are labelled,
not accepted as API/engine proof. Add routes only after approval; rollback removes the additive
read routes while retaining all records. Update S5 contract docs, frontend mapping and remediation
matrix separately; protected audit records/evidence remain unchanged.

Decision: A approved. Implementation and validation are tracked independently of this approval.
