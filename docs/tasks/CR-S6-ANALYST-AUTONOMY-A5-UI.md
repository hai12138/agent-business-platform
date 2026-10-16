# CR-S6-ANALYST-AUTONOMY-A5-UI — Frozen UI Rules extension for A5 (TEST)

Status: **PROPOSED; not approved; not implemented.** Drafted 2026-10-16 at the Human
owner's request, after A5 of
[`CR-S6-ANALYST-AUTONOMY-001`](CR-S6-ANALYST-AUTONOMY-001.md) stopped on
`docs/baseline/FROZEN_UI_RULES.md` "Formal action discipline": every primary CTA needs a
formal board/spec or P0 rule, and no board defines the two A5 actions. This CR asks only
for that P0 rule extension. It does not edit Figma and does not authorize code until
approved.

## Problem

After A1–A4b a sound Draft can be frozen from the Analyst/Designer page, but two steps of
the TEST chain still need out-of-band API calls:

1. **TEST workflow deployment.** `POST /v1/workflow-deployments` (`DeployRequest`
   `{business_id, version_id, idempotency_key}`, 202 + `CommandView`; platform action
   `workflow_deployment:deploy`) exists. The Web reads deployments (`/workflow-deployments`
   list in `RealRuntimeTest`, `RealBusinessPublication`), but nothing creates one. The
   Release workspace's `创建 TEST 部署` (P17) deploys an **Agent Version**, a different object.
2. **Business Role capability grants.** `PUT /v1/access/role-policies/{role_kind}/{role_id}`
   accepts `role_kind=business` and the catalog lists BUSINESS-domain
   `business_capability:{query,action}`, but every Web editor
   (`role-policy-editor.ts`, `role-administration.ts`) calls it with `'platform'` only.

## Current sources

- P0: `FROZEN_UI_RULES.md` invariants 5 (Role and policy separation), 11 (Authorization
  boundaries), 13 (Immutable release chain); Command and evidence rules; Formal action
  discipline; precedent CR-S2-001 A1+A2 (`冻结用于测试` inside the existing Designer
  version/readiness context).
- P1: O02/O04 (`/security/business-roles`) define the global Business Role catalog and
  additive assignment; no board defines Business Permission Policy editing or a Designer
  workflow-deploy action. P17/P02 cover Agent release only.
- P2: `runtime/api.py` deploy/read routes; `authorization/api.py` role-policy routes;
  `authorization/catalog.py` BUSINESS actions; `contracts/business-modeling.v2.md`
  executable-check route.

## Options

**U1 — Designer `部署到 TEST` beside the existing Frozen result (recommended).** In the
existing Business Designer version/readiness context, where CR-S2-001 already shows the
Frozen result, add one secondary action `部署到 TEST` for the exact Frozen version. When the
current Draft revision equals that Frozen revision, show the read-only `executable-check`
result (`可部署` / the reported problem); otherwise show only that deploy-time compile of
the Frozen version decides. On click: one `POST /v1/workflow-deployments` with a
retained idempotency key, then show the returned command/deployment ID and readback state
(pending / ready / failed) using existing Alert/Status components. Unknown or timeout
becomes Pending Verification with read-only recovery; no automatic re-POST. The action is
shown only with `workflow_deployment:deploy`, and the server still decides. Wording must
not say 发布 or imply Agent publication, PROD or Production Ready.

**U2 — Business Permission Policy section inside the existing Business Role detail.** In
`/security/business-roles` role detail (O02 composition), add a section `业务权限策略`
listing that Role's BUSINESS-domain policies (read via `role_kind=business`) with an
editor limited to catalog BUSINESS actions (initially `business_capability:query/action`,
scoped to an exact Business/capability where the API requires it). Save is one
revision-checked PUT (`expected_version`); conflict keeps the draft and shows base/latest;
results list per-rule outcomes. No implicit grant from Role name, membership, Platform Role
or administrator status; no new sidebar entry or route.

**U3 — Defer UI; keep the API-only steps documented** for TEST runs. No UI change.

Recommendation: U1 + U2 for UI-only TEST operation; U3 if the milestone only needs Analyst
autonomy evidence (the Wave-1 protocol already deploys through the API).

## Impact

- UI: two in-context controls, no new page, route, sidebar or Figma edit. F9 anti-drift
  guard and browser checks extended for both controls (permission shown/hidden, denial,
  conflict, unknown).
- API/contracts: none new; uses existing deploy, executable-check and role-policy routes.
- Permissions: none new; `workflow_deployment:deploy` and the existing role-policy write
  authority stay server-enforced. A hidden control is never authorization.
- Data/migration: none. Dependencies: none.

## Compatibility and rollback

Frozen versions, deployments and policies are unchanged by reading. Rolling back removes
the two controls; created deployments and saved policy revisions remain as facts.

## Validation (after approval)

Web unit/contract tests for both repositories; focused browser run: deploy a Frozen TEST
version and read it back; save a `business_capability` grant with a version conflict and
an authorization denial; `tools/frontend-f9-antidrift.mjs`; `python tools/validate_baseline.py`
for the `FROZEN_UI_RULES.md` / `UI_BASELINE.md` addition.

## After approval

Add the approved P0 paragraph to `docs/baseline/FROZEN_UI_RULES.md` (pattern of CR-S2-001)
and the owning `UI_BASELINE.md` note, then implement on `codex/analyst-autonomy-20261016`.
