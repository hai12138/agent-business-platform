# W04-a — existing V1 menu/API authority slice

Status: PASS_WITH_LIMITATIONS for the finite implemented model-menu and
installation-admin rules. Start HEAD `19413de` on
`codex/deepseek-connection-20261012`; sole writer in the isolated worktree.
No real account, grant, credential, service, migration or deployment was changed.

## Authority and scope

AGENTS, the canonical baseline order, `ACCESS_CONTROL_BASELINE.md`,
`contracts/access-control.v1.md`, approved `CR-S6-V1-MENU-ADMIN-001`, ADR 0004,
the F9 navigation/role mapping, execution protocol and V1 DoD govern this
bounded check. The approved server catalog currently implements only
`menu_models/access` for its enumerated TEST model actions and the reserved
Human `installation_admin/access` for finite known actions. Legacy exact
action grants remain compatible. DENY, owner, current facts and environment
are independent checks. This task does not extend that catalog or infer new
permissions from a route label.

## Menu → page → representative API matrix

| Primary menu and page | Representative existing API family | Current authority and objective gap |
| --- | --- | --- |
| 工作台 `/dashboard` | authorized Business/Agent/runtime read windows | No separate dashboard menu capability; each read is scoped independently. |
| 业务中心 `/businesses`, `/businesses/new` | `/v1/businesses`, `/v1/analyst-conversations` | `business_definition` exact actions and owner checks; no Business-menu capability. |
| Agent中心 `/agents` | `/v1/agents` | `agent_definition` exact actions; no Agent-menu capability. |
| 资源中心 `/resources/knowledge` and child routes | `/v1/knowledge-assets`, `/v1/data-sources`, `/v1/enterprise-capabilities`, `/v1/plugin-manifests` | Different exact resource actions; no single Resource-menu capability. |
| 测试评估 `/testing` | `/v1/capability-tests`, Agent/runtime test routes where available | Independent test authority; no Testing-menu capability. Some page modes remain preview. |
| 发布与运行 `/releases`, `/runtime` | `/v1/workflow-deployments`, `/v1/business-instances`, `/v1/human-tasks` | Deployment, runtime and task rules remain separate; no Release-menu capability. |
| 组织与安全 `/security/users` and role pages | `/v1/platform-users`, `/v1/platform-roles`, `/v1/access/role-policies` | Exact access-administration rules plus privileged escalation guard; no Security-menu capability. |
| 系统设置 `/settings/models`, `/settings/model-policy` | `/v1/model-registry`, `/v1/model-policies`, model credential/test routes | Frozen `menu_models/access` maps finite TEST model actions; legacy exact grants and installation admin remain valid. `/settings/policy` is outside that finite mapping. |

The eight links above come from `apps/web/src/ui/navigation.ts` and
`product-policy.ts`. `VerifiedIdentityGate` checks current Human login before
real route dispatch; `AppShell` presently renders all eight links. It does not
turn the sidebar into a server-side permission decision. The model API still
rechecks current permissions on direct requests.

## Verification and code difference

Only test code changed. A menu-engine test now covers union of two current
Platform Roles, removal of the granting role and cross-role explicit DENY.
An isolated PostgreSQL/HTTP test creates a synthetic model under fixture
authority, removes exact grants, and verifies: anonymous model detail 401;
authenticated no-menu detail 403 and list 200 with no rows; second-role menu
grant permits the existing detail; removing that grant immediately returns
detail 403 and an empty list; an explicitly granted installation-admin
capability permits the known detail. The test never creates a default `admin`
account or changes an installed role.

The initial assertion expected a forbidden collection query to return 403.
Existing read filtering correctly returns 200 with zero visible rows, while
the exact unauthorized model detail returns 403. The test now asserts that
contracted behavior. No product code was changed to force a different status.

Validation: 97 unit checks pass across menu authorization, synthetic default
admin and authorization decisions; the new direct-HTTP test passes in the
dedicated disposable PostgreSQL fixture. Scoped Ruff check/format pass. This
is not real-account or whole-system V1 acceptance.

## CONFLICT REPORT — per-user navigation

References: approved `CR-S6-V1-MENU-ADMIN-001` and
`ACCESS_CONTROL_BASELINE.md` define V1 menu-level access but enumerate only
the model-menu mapping; `contracts/access-control.v1.md` makes its server
semantics finite. The formal F9 O10 audit expects recursive menu visibility,
page/action permissions, while `apps/web/src/ui/product-policy.ts` currently
requires exactly eight primary destinations for any nonempty navigation
observation and `AppShell.tsx` renders all eight. There is no accepted
menu→backend-action map for the other seven groups, nor an approved rule for
how the eight-destination visual guard applies to a restricted user.

Affected behavior: hiding/denying all seven remaining groups or changing the
shared eight-link observation would choose new authority and change a frozen
navigation check. Showing every group without a permission-aware state does
not satisfy a restricted user's menu experience. Server resource checks still
protect direct operations, but UI visibility is unresolved. Risk: silently
invented group grants could widen access; silently changing the F9 guard could
mask a navigation regression. Stop this dependent UI/catalog change pending an
approved finite map and per-user navigation rule. No interpretation was
implemented in this package.

## Next ready

W07-a may use the verified exact-action APIs and current Human identity seam
only after its own task scope is confirmed. If it relies on restricted-user
menu visibility, it first needs the approved mapping for the affected menu,
the corresponding F9 observation update, and isolated UI + direct-API tests.
Keep real account/role acceptance and any deployment behind separate approval;
no Mock pass substitutes for them.
