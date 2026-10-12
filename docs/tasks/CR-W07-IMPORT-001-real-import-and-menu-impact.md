# CR-W07-IMPORT-001 — real organization import contract and menu impact

Status: **PROPOSED / NOT APPROVED**. Analysis only after W07-a checkpoint `9cd181d` on
`codex/deepseek-connection-20261012`. This document grants no endpoint, schema, role,
permission, account, migration, deployment, or real-source operation. The proposed API
shapes below are review material, not callable contracts. Stop before implementation.

## Authority, outcome and conflict

P0 keeps a Platform User's durable ID separate from login identifiers and contact fields,
and keeps membership separate from permission (`docs/baseline/DOMAIN_MODEL.md:10-29`;
`docs/baseline/PRODUCT_BASELINE.md:29-34`). The Control Plane owns identity and
organization; platform writes and Outbox facts share a transaction
(`docs/baseline/ARCHITECTURE_BASELINE.md:32-39,75-89`). P1 O03 requires import preview,
employee-ID priority, application of valid rows only, retained row errors and no automatic
role grant; O16 requires source-qualified IDs, field authority and conflict hold
(`docs/frontend/F9-CONFORMANCE-AUDIT.md:2637-2677`). P0 requires itemized batch results,
revision conflicts, visible source authority and disabling externally deleted records
without erasing history (`docs/baseline/FROZEN_UI_RULES.md:49-64`). The maintained map
records O03/O16 as Mock/Hybrid with API-only capability missing
(`docs/frontend/FIGMA_IMPLEMENTATION_MAP.md:258-265`;
`docs/frontend/BACKEND_CONTRACT_GAPS.md:14-16,33-34`). W07-a closes only that isolated
preview path (`docs/tasks/W07-a-organization-import-isolated-20261012.md:13-58`).

**Desired outcome:** authorized Human operators can parse a bounded file, review stable-ID
matches and authoritative field differences, explicitly confirm valid rows, then retrieve
durable per-row results across retries. No login binding, role assignment, real identity
source synchronization or production data operation follows from this CR.

**CONFLICT REPORT — W04 navigation dependency.** Approved V1 menu-level permission and
finite installation-admin authority (`docs/tasks/CR-S6-V1-MENU-ADMIN-001.md:3-25`;
`docs/baseline/ACCESS_CONTROL_BASELINE.md:3-25`) coexist with F9 O10's recursive menu
visibility/page/action matrix (`docs/frontend/F9-CONFORMANCE-AUDIT.md:2684-2703`).
Current code defines eight fixed links and requires all eight in a nonempty navigation
observation (`apps/web/src/ui/navigation.ts:1-10`;
`apps/web/src/ui/product-policy.ts:20-25,33-50`), while only `menu_models/access`
has a finite menu-to-operations map (`apps/api/agent_platform_api/authorization/menus.py:16-25`).
The seven other groups have neither approved operation membership nor a restricted-user
navigation rule (`docs/tasks/W04-a-menu-api-consistency-20261012.md:61-81`). Showing all
links, hiding a group, or granting its operations based on an inferred label would decide
new permission semantics. This dependent change remains stopped; import contract review
can proceed independently, with no menu-derived import entitlement.

## Minimum proposed real-import contract — requires approval

The following is a small candidate surface, not an amendment to existing `/v1` contracts.
Reuse the current Human bearer/Platform-ID boundary (`contracts/access-control.v1.md:26-38`)
and existing source-qualified Organization/Unit and Platform User entities
(`docs/tasks/S1-01-platform-user-identity-binding.md:9-17`;
`docs/tasks/S1-02-organization-membership.md:9-16`).

| Step | Candidate route and minimum request | Minimum response and rejection behavior |
| --- | --- | --- |
| Dry-run | `POST /v1/organizations/{organization_id}/imports/previews` with `kind` (units or users), `source`, bounded CSV/XLSX content, explicit column map, proposed field mapping and caller batch key | Opaque `preview_id`, input digest, expiry, captured target revisions, server-validated source/field authority, count and ordered rows `{physical_row, source_external_id, proposed_action, platform_id?, differences, error_codes}`. Parse/file errors reject the request; row errors remain itemized and excluded from apply. Persisting a preview does not mutate users or organizations. |
| Explicit confirm | `POST /v1/organizations/{organization_id}/imports/previews/{preview_id}/confirm` with preview digest and batch key after the Human reviews the exact preview | Server rechecks actor, source scope, current target facts, field authority, hierarchy, revision and permissions within the write boundary. Changed preview/input or stale facts conflict; expired unconfirmed preview requires a new dry-run. Accepted rows apply with per-row atomicity; rejected rows stay visible. Return a durable `result_id` and itemized receipt, never an assumed success. |
| Result read | `GET /v1/organizations/{organization_id}/imports/results/{result_id}` | Authorized, source-scoped receipt with batch status and each physical row's applied/rejected/skipped decision, code, affected stable IDs, applicable before/after revision and correlation. Redact contact values and internal policy detail. A repeat confirm with the same key/digest returns the same receipt after fresh read authorization; same key with different digest conflicts. |

**Frozen constraints, not optional policy:** generated Platform IDs persist across imports;
`(provider, issuer, subject)` is only a login binding, never an employee import key
(`docs/baseline/DOMAIN_MODEL.md:10-18`; `migrations/platform/0001_identity.up.sql:3-37`).
External organization IDs are source qualified; unit codes are unique within the
organization; hierarchy cycles, disabled membership targets and duplicate active primary
memberships fail (`migrations/platform/0002_organization.up.sql:12-29,34-69,71-139`).
No phone/email/name-only merge, identity binding, role grant or Business action. Explicit
external deletion may disable an authorized target while retaining history; mere absence
from one file is not proof of deletion (`docs/baseline/FROZEN_UI_RULES.md:63-64`;
`apps/web/src/features/OrganizationImport.tsx:14-15`). O03 valid-row partial application
rules out silent batch-wide loss of valid rows; each accepted user+profile+membership or
unit+binding+metadata effect must be atomic with its Outbox facts. A failed row cannot leave
a half-created actor, membership or binding. Invalid parent/cycle rows also block their
dependent children. The source remains an import input, not a new authentication authority.

### Decision table for contract review

| Topic | Existing fact | Bounded recommendation / decision still needed |
| --- | --- | --- |
| Identity PK and matching | Stable Platform IDs and separate IdP binding are frozen; DB has no source-qualified employee binding (`docs/baseline/DOMAIN_MODEL.md:10-29`; `migrations/platform/0001_identity.up.sql:3-37`). | Add a platform-owned `(source, external_employee_id)` to Platform User binding with uniqueness and conflict hold. Decide whether the same employee in multiple sources may map to one existing Platform User **only by explicit reviewed link**; never merge by contact fields. |
| Hierarchy | One-organization unit code uniqueness, same-organization parent FK and cycle trigger exist (`migrations/platform/0002_organization.up.sql:12-69`). | Resolve parents first from source-qualified bindings or reviewed stable IDs. Missing/disabled/cross-organization parent and cycles reject dependent rows; lock or revalidate the path at confirm. |
| Operation permission | Current Human/verified binding, exact target, DENY and current facts govern; menu/admin exception is finite (`contracts/access-control.v1.md:5-12,26-70`; `docs/baseline/ACCESS_CONTROL_BASELINE.md:62-104`). | Review an import-specific finite authorization rule against existing `platform_user`, profile, organization/unit, membership and external-binding actions. Do not infer a grant from UI access or append import to `installation_admin`/`menu_security` by accident. Decide preview, confirm and result-read scopes independently; reauthorize confirm and read. |
| Source authority | O16 shows per-field source authority and conflict hold; no persisted real owner rule is specified (`docs/frontend/F9-CONFORMANCE-AUDIT.md:2659-2677`; `docs/frontend/BACKEND_CONTRACT_GAPS.md:33`). | Persist reviewed source/field ownership and use exact target revisions. Decide allowed fields and multi-source precedence before allowing updates or disables. Null/empty is not an implicit delete. |
| Partial success and transaction | O03 calls for valid rows only; batch results are itemized; state change and Outbox are atomic (`docs/frontend/F9-CONFORMANCE-AUDIT.md:2641-2649`; `docs/baseline/FROZEN_UI_RULES.md:49-54`; `docs/baseline/ARCHITECTURE_BASELINE.md:75-89`). | Fatal parse/size/schema errors reject the dry-run; invalid/conflicting rows remain rejected. Confirm each independent valid row in one transaction with its linked records/receipt/Outbox, retaining success of other rows. Decide how serial dependencies are grouped and reported; whole-batch all-or-nothing would need a separate P1 exception. |
| Row receipt | Current individual routes do not issue import receipts (`apps/api/agent_platform_api/organization/api.py:119-287`; `apps/api/agent_platform_api/identity/api.py:116-130`). | Retain physical row, source key, action, outcome code, stable IDs and revisions; no raw file or secret in receipt. Define retention and redaction/access period. |
| Cross-batch idempotency | External Org/Unit binding is unique by `(source,external_id)` across both target types, but no employee key/batch ledger exists (`migrations/platform/0002_organization.up.sql:128-139`). | Separate entity matching from command deduplication. Persist org/source/kind/batch-key + canonical input digest and one result receipt; concurrent repeats return or resume the same result, changed payload conflicts. A pending batch and each committed row receipt must survive process failure. Choose key namespace, actor treatment and retention. Changed authoritative fields in a later distinct batch are revision-checked updates, not duplicate creates. |
| Preview expiry / repeated confirm | No backend preview store exists (GAP-007/024 above). | Persist immutable preview digest/read-set with an expiry; reject expired unconfirmed previews and stale revisions, but keep confirmed receipts queryable under current authorization. Choose lifetime and cancellation/cleanup policy; a stateless preview alone does not provide a durable receipt. |
| Data limits and parser | Frontend Mock reader caps 1 MiB, 50 columns and 500 rows; it is P3, not a real API limit (`apps/web/src/data/import-table.ts:4-12`). | Candidate real cap: no higher than those bounds until capacity/security testing; define byte encoding, CSV/XLSX constraints, physical row numbering and request-body enforcement. Decide numeric limits in the public contract after measured tests. |

## Implementation impact if approved

- **Routes and contract:** add a versioned import contract, request/response validation and OpenAPI
  security to the identity/organization route family. Existing per-item routes stay compatible
  (`apps/api/agent_platform_api/identity/api.py:116-130`;
  `apps/api/agent_platform_api/organization/api.py:119-287`;
  `apps/api/agent_platform_api/main.py:187-218,516-574`).
- **Service and authorization:** create one orchestration service and PostgreSQL transaction
  seam across Identity, Organization, profile and import ledger; the current
  `OrganizationService` methods write one item at a time
  (`apps/api/agent_platform_api/organization/service.py:23-79,138-181,189-216`).
  Register exact protected routes/current-target checks in the middleware, which currently
  maps only per-item operations (`apps/api/agent_platform_api/authorization/http.py:824-923`).
  Extend finite action/menu catalogs only under a separate approved permission decision.
- **Schema and migration:** add platform-owned employee source binding, field-authority and
  immutable preview/batch/item receipts, with uniqueness, revision/expiry, security-latch and
  Outbox behavior. Existing `human_profiles` is only contact metadata with revision, not an
  employee binding (`migrations/platform/0065_human_profile_metadata_revision.up.sql:12-26`).
  Existing Organization bindings cover Organization/Unit only; existing Outbox triggers cover
  existing facts but not new ledger tables (`migrations/platform/0002_organization.up.sql:128-139`;
  `migrations/platform/0019_identity_organization_outbox.up.sql:1-58`). **Zero migration is not
  sufficient** for durable employee matching, source authority, preview and replay receipts.
  Migration is additive in the platform DB only; no Keycloak/Flowable private-table access.
- **UI and mapping:** connect the existing O03/O16 mapping, review and result screens through
  an API repository after approval; preserve API-mode fail-closed behavior until then
  (`apps/web/src/data/admin.ts:36`;
  `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md:258-265`). No new route or Figma board.
- **Operations:** no new dependency is proposed. Bound upload memory, reject hostile file
  structures, avoid logging file/PII, scope receipt reads, and separate actual source-adapter
  admission from local file import. This CR does not approve a real source connector.

## Seven-menu compatibility assessment (no mapping adopted)

`menu_verdict` already composes current Platform Role policies, an explicit DENY, a finite
menu-to-exact-operation allow and legacy exact grants after action/fact validation
(`apps/api/agent_platform_api/authorization/menus.py:39-74`). This is a feasible **adapter
mechanism** for approved additional groups. It is not evidence that all current operations
under a page belong to that menu; the action catalog separates Platform and Business
operations (`apps/api/agent_platform_api/authorization/catalog.py:14-36,43-110`).

| Unmapped primary group | Candidate page/API family from W04-a | Decision needed before mapping |
| --- | --- | --- |
| 工作台 | Dashboard with Business/Agent/runtime reads | Which independently scoped reads create visibility; no blanket aggregation grant. |
| 业务中心 | Business definitions / analyst conversations | Exact modeled operations, owner and confirm/freeze boundary. |
| Agent中心 | Agent definitions | Finite Agent actions without Business Definition edit. |
| 资源中心 | Knowledge, data source, capability, plugin | Per-resource finite membership; keep provider/capability admission separate. |
| 测试评估 | Capability/Agent/runtime tests | Finite TEST actions and current test gates. |
| 发布与运行 | Workflow deployment, instances, Human Tasks | Separate publication, runtime and Business task authority; a Platform menu must not grant Human Task action. |
| 组织与安全 | User, organization, role and policy pages | Separate profile PII, identity binding, role/policy privilege and import; no menu blanket security grant. |

The families above trace `docs/tasks/W04-a-menu-api-consistency-20261012.md:20-37` and
`apps/web/src/ui/navigation.ts:1-10`; **none is a proposed operation grant**. A compatible
resolution would enumerate each finite menu/action pair, retain legacy exact grants and
DENY/owner/scope checks, and define a server-derived per-user ordered navigation subset
while preserving the eight formal destinations for fully authorized admins. The existing
eight-link assertion and F9 O10 visibility expectation require an approved navigation
rule and corresponding audit update before UI changes. Merely unioning any existing
resource/action ALLOW to show an entire group does not establish page/action authority.

## Validation, rollout, rollback and approval stop

If approved, update the owning P0 access/UI/domain/architecture records as needed, the
new `/v1` contract/OpenAPI, F9 mapping and GAP-007/024, migration record and targeted
tests in the same change. Test physical bad-row locations, null/type/duplicate/source
collisions, missing parents/cycles, cross-batch replay and changed digest, stale/expired
preview, revoked permission before confirm/read, DENY, item atomicity/Outbox, concurrency
and partial failure in a disposable PostgreSQL database; run lint/type/test/build and
browser review. Roll out additively with old routes intact and new import entry fail-closed
until schema and contract are loaded together. Roll back by disabling new import entry
and loading compatible code; retain receipts, bindings and history, never silently delete
applied rows or run a destructive down migration.

**Approval needed before code:** identity-source binding/authority precedence, exact import
permission and seven-menu maps/navigation rule, ledger/expiry/retention/data cap, and the
additive migration/contract scope. This draft is the stop point; no customer import or
real identity-source integration has been verified.
