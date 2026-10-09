# CR-S6-UI-READ-001 — bounded security directory reads

Status: **PROPOSED — NOT APPROVED, NOT IMPLEMENTED**. Prepared after the real-product
repair and `5aad414` review. This proposal is not an execution grant. P1–P4 and the
separately proposed P5 Plugin read policy remain independent approval requests.

## Decision and evidence

Recommend approving **A1 only** as the smallest next useful public-contract increment:
read existing Identity Providers and Human Identity Bindings through bounded, authorized
GETs, then replace the temporary status pages for those two existing navigation entries.
A2 (Organization root directory and Unit children) is independently selectable.

P0: `docs/baseline/EXECUTION_PROTOCOL.md` requires approval before changing public
contracts; `ACCESS_CONTROL_BASELINE.md` retains stable Human identity, current-source
trust, scoped authorization and last-admin protections. P1: formal mapping O11/O17 at
`docs/frontend/FIGMA_IMPLEMENTATION_MAP.md` describes existing identity mapping and
conflict presentation; O01 covers organization/security. No Figma-file change is proposed.
P2: `contracts/access-control.v1.md` already permits filtered collection admission with
per-resource decisions; users and Service Identity binding reads exist, but the Human
binding directory and provider directory do not. P3: `identity/api.py` provides provider
registration and Human bind/unbind commands, but no GET for either directory;
`organization/api.py` provides unit path/ancestor/descendant and per-user membership GETs,
but no Organization directory or Organization-root Unit directory. The corresponding
`read` actions already exist in `authorization/catalog.py`. No new authority is inferred.

## Exact proposed difference

All routes below are **proposed**, not currently callable contracts. Keep existing
commands, response DTOs, IDs and history unchanged; wrap existing DTOs in a new closed
`{items, next_offset}` page. Accept only single-valued `limit` (1–100, default 50) and
`offset` (0–10000, default 0), with stable ID ordering and no unfiltered total.
Unknown/repeated query parameters reject. A page scans at most `limit` source records;
the next offset describes the source window, so a filtered empty page is not end-of-data.

| Option | New GET | Response rows | Required existing authority |
| --- | --- | --- | --- |
| A1 | `/v1/identity-providers` | existing IdentityProviderResponse | current Platform `identity_provider/read`; filtered query admission plus per-provider decision |
| A1 | `/v1/platform-users/{user_id}/identity-bindings` | existing IdentityBindingResponse | current Human target's `platform_user/read`, then filtered `identity_binding/read` admission and per-binding decision |
| A2 | `/v1/organizations` | existing OrganizationResponse | filtered `organization/read` admission plus per-Organization decision |
| A2 | `/v1/organizations/{organization_id}/units` | existing OrganizationUnitResponse for root units only | parent `organization/read`, then filtered `organization_unit/read` admission and per-Unit decision |

Parent-bound queries resolve the real typed parent first; Human bindings must belong to
that Human and Units to that Organization. No parent ID replaces a binding/Unit ID in
per-record authorization. No caller owner, org, role or environment facts are accepted.
Use the already configured environment, current policy snapshot, subject and resource
facts inside the existing application transaction. Global DENY, revoked roles, disabled
subjects and incomplete facts continue to deny. Parent permission is not a child grant.
No aggregate name, issuer, binding subject, hierarchy or count may leak from rejected rows.

The server uses only platform-owned repositories. Provider issuer and binding subject are
existing identity metadata exposed only after those read decisions; no password, token,
credential reference value, raw claim bundle or external provider-admin call is added.
Binding inspection does not create a trust relationship or merge users. Service Identity
routes remain separate. Last-administrator mutation rules remain unchanged.

## UI and scope

A1 reuses the existing provider list and Human mapping regions. The mapping page chooses
one already-readable stable Platform User and reads that parent's binding window; it does
not pretend to have a global mapping directory or total. Readonly ID/status/timestamps are
the available Human facts: names, phone numbers, profile editing and user import are not
invented. Bind/unbind and provider registration remain existing commands with their own
authority, outside this first readonly implementation. Ambiguous identity state stays
explicit and offers no unverified merge. A2 would independently provide the existing org
tree's authorized roots and use the existing bounded-by-parent hierarchy APIs as applicable.
No partial tree is labelled complete; missing ancestors/rows remain unknown.

No new package, engine, permission action, automatic grant, bootstrap expansion, model
call, notification or deployment is requested. Existing tables/indices should suffice;
**no schema migration is approved by this CR**. If adequate bounded query performance
requires an index/migration, report that precise difference before implementation.

## Validation, compatibility and rollback

After explicit option approval, update the access contract's route/target rules and
the existing frontend mapping with implementation evidence; leave prior visual evidence
historical. New test coverage must prove 401/403, Human/Service separation, cross-parent
rejection, per-row scope/DENY, revoke during concurrent reads, stable sparse pagination,
closed query input, no private values, and no state mutation/grant from GET. Test the
actual production application composition against an isolated named database, then
frontend loading/error/empty/partial states and session replacement. Run protected hashes,
baseline checks, relevant Python/HTTP/PG tests, Web tests/typecheck/lint/build. Human
authenticated/visual acceptance remains separate and requires approved read grants.

Existing clients and mutations retain their routes/DTOs. Rollout adds only the approved
GETs and typed frontend clients. Operational rollback removes their routing/composition
and restores visible unavailable states, retaining all data/history/permissions. No
database down, backfill, private database preview endpoint or old-volume operation.

## Other confirmed gaps, separately scoped

| Capability | Existing evidence | Minimum additional decision before implementation |
| --- | --- | --- |
| Audit directory | platform `decision_audit` and private repository reader exist; no public audit GET or catalog action | Separate readonly authorization-audit contract and independent `audit/read` action; approve exact fields/filtering/environment attribution. Audit export requires its own action, data selection, retention and delivery contract. Existing admin grants include neither. |
| Asset/Lineage and impact | exact dependencies exist in owning domains; no public cross-resource graph/aggregate | Define supported resource/version kinds, authoritative edges and per-node authorization; no delete/deprecate decision from incomplete results. |
| Global Trace/alerts | per-Instance timeline/diagnostics exist | Define authorized cross-Instance index, bounded filters and evidence projection; alerts require their own semantics. |
| PROD release/rollback and channels | TEST Workflow deployment, Agent entry and local Notification Channel are distinct existing contracts | Define PROD transition/evidence/rollback policy and exact channel meaning; do not alias the preview release model or local notification intents. |
| Global regression and Entitlement | parent-scoped tests and model/access policies exist | Define supported aggregation/execution targets and authority; retain separate entitlement, permission and quota semantics. |

These are future scoped CR candidates, not options bundled into A1/A2. The existing status
pages are explicit unfinished product work, not acceptance. Missing real-mode wiring to an
already approved API should continue as implementation; a missing grant requires a grant
decision, not a new endpoint; candidate engine qualification requires its existing hard gate.

Stop condition: finish the approved synchronous-error correction and submit this proposal;
do not add any proposed route, action or migration before explicit option approval.
