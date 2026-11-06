# Resource governance read projection v1

Authorized by current-local plan L07 (2026-11-06). No new schema, registry identity,
permission engine, dependency service, mutation, model request or external dispatch.
The owning resources remain authoritative. Formal I15 layout and existing menu tabs apply.

## Routes and authority

Authenticated GET `/v1/resources/catalog` accepts literal `query` (0–160 characters),
`kind`, exact `state`, `owner_id`, `history` (default false), `policies`, `offset` (0–10000),
`limit` (1–100, default 25). The stable current observation order is kind, UUID, version.
Filtering and visible totals precede pagination. Next offset is null on the last page.
No result is distinct from a failed query. This is a fresh observation, not historical MVCC:
refresh or concurrent edits can move rows between pages.

GET `/v1/resources/graph/{kind}/{uuid}?version={exact}` returns selected resource,
visible versions, direct dependencies, direct dependents, transitive reverse impact and
recorded edges. Omitted version selects the current head. Unknown or unreadable selection
returns the same 404. Traversal deduplicates cycles; hidden nodes never act as a visible bridge.
No hidden identity, count or path is returned. `scope=authorized_resources` and
`mutation_authorized=false` explicitly rule out treating zero visible references as deletion
approval. Refresh re-reads current authority and resource state.

Every node checks its owning resource's existing read action before counting/returning it.
Business policy reads use the parent Business's `business_policy_management/read`; workflow
deployment metadata uses its parent Business definition read. Other kinds retain the owning
resource permission. No directory permission implicitly grants resource reads. Both edge
endpoints must be visible. Original editors enforce their own mutation permissions.
Responses including errors use the existing no-store middleware.

## Owning sources and versions

- Business drafts/frozen versions, persisted exact dependency edges; workflow definitions remain
  Business-owned and are not invented as enterprise assets.
- Agent drafts/versions and exact assembled publication-to-Business-version references; extra
  knowledge and model policy references remain exact.
- Enterprise capability versions and source identity; sources retain their current mutable head.
- Knowledge revisions, the owning unified publication projection (legacy, live and normal rc2
  execution), file references and model pins; the owning ambiguity rules remain unchanged.
- Model registry/policy revisions, model bindings and parent-policy references.
- Independent Business policy versions and role dependencies.
- Existing egress policies, roles, Service identities, plugin manifests, notification channels,
  release deployments, channel routing and workflow deployments.

Business/Agent draft versions use `draft:<revision>`; frozen versions use revision text.
Role and Service metadata currently have no historical content store: graph targets explicitly
say `current`, while edge paths retain the originally recorded timestamp pin. The projection
never fabricates their historical names. Source/egress current-head references likewise do not
assert old content still applies. Exact missing resource versions are not replaced by latest.

The projection only reads allowlisted metadata/reference fields, never file contents, model
instructions/prompts, connection payloads or credentials. Each underlying collection is bounded
at 10000 rows; exceeding capacity returns 503, never a falsely complete truncated graph.
This bounded implementation is intended for the current local installation. It does not include
runtime task/instance lineage, test-case dependencies, credential values or external-system objects.

## UI and related audit

Global search and existing resource tabs share the same real catalog; selected resources open
exact-version reference detail and their owning page. Business/Agent detail provides a resource
reference link. Direct/reverse/transitive lists scroll inside bounded panels and dialogs.
Policy aggregation links existing role/model/Business/source editors; it never creates parallel
rules. Mutable metadata without an owner explicitly says unrecorded rather than inventing one.

Source operation history links L02 audit with the source UUID. The existing audit projection now
also includes retained integration/capability outbox metadata; audit read/export authority remains
independent. No lifecycle command is offered by the graph or impact dialog.
