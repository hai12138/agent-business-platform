# C5 — authoritative Manifest references in Business modeling

TASK: continue an independently authorized product path while Calendar qualification
remains incomplete. STATUS: **PASS_WITH_LIMITATIONS**. Branch
`codex/s6-c5-runtime-20261008`, starting HEAD `fd28140`.

Applied AGENTS, P0 source ordering, Architecture/Domain/Dependency/Execution baselines,
V1/S6/S7 plan, approved CR001 A1–A3 and `generic-plugin-runtime.v1` /
`business-modeling.v5`. Ordinary implementation within that scope is already authorized.
The protected original 41/42/9/5/2 groups are unchanged. This change owns no UI, new
permission, schema, dependency, engine or channel operation.

Previously, even an actual published Manifest could not resolve through the production
Business resource catalog. The new `PluginModelingResourceCatalog` wraps the existing
catalog after capability composition. It reads immutable published revisions from 0058,
rechecking current Human `plugin_manifest/read`, disabled state and exact canonical
version. Search is bounded to 100 published candidates, requires collection read and
checks each item. A resource-scoped grant permits exact lookup without enumeration.
Unpublished drafts never replace published names or configuration digests. Other kinds
retain the base catalog's exact-version lookup, including historical versions.

`RegistryResource` is authoritative metadata with `published=True` and current `usable`,
but `validity_verified/access_verified=False`. This is not a Calendar/runtime issuer.
Current revoke denies future resolution; current disable preserves immutable identity
but blocks binding. Missing context or Service Identity cannot act as a Human reader.
The existing `platform_connection` security latch remains the transaction boundary.

Changed files: `plugins/modeling_catalog.py`, `persistence/plugin_repository.py`, five
lines of production `main.py`, and `test_plugin_modeling_catalog.py`. Existing contracts,
wire types, v1–v4 hashes and all v5 execution/freeze guards are unchanged.

## Actual validation

Seven new PostgreSQL cases cover exact publication/draft rejection, canonical versions,
immutable old content after draft changes, repository restart, disable, missing context,
Service rejection, current revoke, resource scope, other-kind version delegation and
production `create_app` HTTP composition. The HTTP case creates a Business, finds the
real Manifest, confirms its v5 proposal and reads the exact manifest readiness fact.
The unresolved channel remains MissingDependency; freeze specifically returns
`422 {"code":"test_ready_required"}`. Revoking Manifest read then makes that same
dependency missing without deleting Business history.

Affected Manifest/HTTP/security-race/source-forgery/v5 regression: **108 PASS**, zero
failures/errors/skips, 44.758 seconds pytest. Evidence under ignored
`.local/s6-c5-runtime-20261008/`: `plugin-catalog-regression.xml` and log/result.
The strengthened exact freeze-error assertion was subsequently rerun separately.
Initial new-test expectations incorrectly used 200 for proposal creation and were fixed
to the existing 201 contract; no product assertion was weakened. Focused strict mypy,
Ruff, workflow boundary, baseline and protection checks passed.
Independent read-only review found no confirmed P0/P1/P2.

0058 migration/restrictive rollback is exercised by the reused fixtures, as are existing
receipt/Outbox recovery and deterministic revocation races. No new migration or persisted
shape changed, so no new backup/restore claim is needed; previous five-table evidence
remains. Full unrelated API/frontend/browser/visual/real engine/SSO/model/channel tests
were not rerun for this read-only catalog change; no such acceptance is claimed.

## Exact notification integration blocker

The proposed non-Calendar trusted event → occurrence → notification slice is within
approved A1–A3, but positive activation needs real exact dependencies. Current platform
catalog has ROLE/SERVICE and now Manifest metadata; it has **no authoritative Channel
registry**. Service versions are real identity `updated_at` snapshots. Agent `web/h5`
entry strings are not Channel resources. A static fixture or invented local channel
would not close that gap. A blocked intent cannot retroactively make an unresolved
channel Test Ready or fabricate an already activated Frozen version.

The existing workflow Outbox is suitable: reload `task.completed` by ID and join its
stored outbox/event/succeeded task command/Task/Instance/deployment, verifying business,
version, source actor, node, command, outcome and causal `task.action_executed`. Reuse
the delivery transaction/security latch, explicit Service identity/current authority and
versioned future-only subscription. Notification reads must intersect notification,
Instance and Task reads. These are identified seams, not implemented occurrences.

Next bounded implementation needs a real Channel source and its approved ownership /
current availability semantics. A technical adapter to an established source needs no
repeat technical approval. New Channel management permissions/owner rules, or allowing
missing channels through readiness, are exact product/authority changes requiring their
own scoped decision. No such permission or exception is assumed here. No 0059,
activation, occurrence/SLA/notification endpoint or sender was installed.
The concrete five-action/owner proposal, compatibility, validation and rollback are in
[CR-S6-C5-003](CR-S6-C5-003-channel-reference-governance.md); it is not implemented.

Rollback removes this catalog wrapper and retains all existing journal/version facts.
Full Calendar/C5/S6 remain incomplete; S7 and Gate A/B are unchanged. Next ready is the
specific Channel/source decision plus remaining Calendar artifact gates described in
[ARM admission](S6-calendar-admission-20261008.md), not another approval of A1–A3.
