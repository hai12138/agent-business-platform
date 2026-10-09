# S6 — approved independent local TEST administrator role

Status: **PASS_WITH_LIMITATIONS** — fixed operator helper delivered; actual Human
submission/readback remains separate from synthetic validation.

## Authority and entry

Human `Sentinel_d8469f65fbcc81919901699bedb9304e` explicitly answered yes at
2026-10-09 10:27 UTC to `Sentinel_4078487108f08191b2ad5f08b63e1c29`: only
local-access-admin, current local TEST Platform permissions, covering new resources
and model credential management; no tester expansion, PROD publication or actual fees.
The coordinator explicitly authorized an independent role/reviewable helper and standard
management API submission, without repeated approval for this same scope.

Entry `136e015`, branch `codex/s6-c5-runtime-20261008`. Sources: AGENTS, baseline README,
Access/Architecture/UI/Frozen UI/Execution, CONTEXT/protected PROJECT_STATUS, ADR0003,
access-control, model-credentials/model-governance, capability-management, business-publication,
Agent runtime, notification-channel and generic-plugin contracts; role O10 mapping and
current catalog.py. P0 > P1 > P2 > P3 > P4 > P5 and explicit-path local checkpoints apply.
The preceding role-environment/model-diagnostic repair is independently committed at
`136e015d996d79214db764bb58bd4ee79a89211b`.

## Fixed policy plan

Create only `local-platform-test-admin-20261009`, with **111 policies / 30 resource types**,
all Platform / ALLOW / all / TEST / no Business IDs or resource IDs. Assign only the exact
approved Human from the operator link. The 46 existing administration actions are included;
the other 65 include content, testing, publication and deployment permissions, not just CRUD.
The following table is the complete fixed plan. Its source JSON is static operator configuration;
the live catalog validates membership but cannot append new action/type grants.

| Resource | Explicit actions |
| --- | --- |
| platform_user | read, create, update |
| identity_provider | read, create, update |
| identity_binding | read, create, delete |
| service_identity | read, create, update |
| service_identity_binding | read, create, delete |
| organization | read, create, update |
| organization_unit | read, create, update, delete |
| organization_membership | read, create, update |
| external_organization_binding | read, create |
| platform_role | read, create, update, delete |
| business_role | read, create, update, delete |
| platform_role_assignment | read, assign, revoke |
| business_role_assignment | read, assign, revoke |
| service_role_assignment | read, assign, revoke |
| permission_policy | read, update |
| business_definition | read, create, update, propose, confirm, bind, freeze |
| business_publication | read, test, publish, disable |
| agent_definition | read, create, update, freeze |
| agent_test_runtime | read, test, deploy, disable |
| data_source | read, create, update, disable, discover |
| enterprise_capability | read, create, update, review, test, publish, disable, deprecate |
| data_egress_policy | read, update |
| model_registry | read, create, update, disable, test_connection |
| model_credential | read, provision, use, revoke |
| model_policy | read, create, update |
| notification_channel | read, create, update, publish, disable |
| plugin_manifest | read, create, update, publish, disable |
| file | read, create, disable |
| knowledge_asset | read, create, update, ingest, disable |
| workflow_deployment | deploy |

`all` covers existing and later IDs for these resource types in TEST. It does not infer
future action/type, Business or PROD authority. Existing shared product role, tester,
bootstrap role, exact old-model helper and all existing DENY rules remain intact.
The retired Registry stays disabled; the replacement Registry is covered by the new
TEST scope after actual successful submission, without recurring per-model grants.

## Sensitive permissions and retained gates

The review explicitly names TEST Business test/publish, Agent test/deploy, workflow deploy,
capability test/publish, data-source discover and model test_connection. These are permissions
for commands with potential TEST runtime/network effects; they are not merely metadata reads.
File/read includes original content; file/create saves bytes. Model provision needs explicit
use as well as read/provision, but ALL still cannot bypass current Human credential ownership,
revision, generation, disabled model, TEST environment or current denial.

The helper itself invokes only current session/catalog and public role/policy/assignment APIs.
It never calls test, deploy, discovery, credential, Provider or notification endpoints. Granting
these permissions does not approve prices, budget, prompt/probe content, destination, network
permit, execution admission or actual paid dispatch. Those existing independent gates remain.
Channel/Manifest publish preserves TEST metadata; it does not send/activate. Knowledge ingest
currently creates a blocked processing intent, not a RAGFlow/Embedding execution. No audit/export
permission exists in the current Platform catalog; Business calls/approval/plugin-runtime and
notification-intent authority remain excluded. Catalog availability does not imply a complete UI
or real integration for every action.

## Operation, failure and user entry

Open `/security/platform-roles?approvedTestAdminAccess=<approved-Human-UUID>` at the existing
local acceptance HTTPS origin. The user-facing exact link remains in handoff and ignored
operator evidence, not as an identity in source. This is a DEV-only operator view in the existing
authenticated role page; the local origin, configured trusted issuer/client and API-mode gate
match the previous helpers. Conflicting helper parameters do not open multiple grant dialogs.

Opening is read-only. The current verified Human must match the exact approved link identity.
Compare the account, TEST scope and complete 30-row/111-action list, then submit once. This is
the already approved operation, not another scope approval. The app uses its own memory-only
bearer; neither an agent nor a script reads or exports it. Real Key entry happens separately
in the trusted new-model form after the grant's receipt, by the Human only.

The operation binds the reviewed session generation/lifecycle, rechecks catalog and duplicate
code, creates a new role, verifies empty policies/members, replaces policies using the current
global version, rereads all 111 exact rules, assigns only the approved Human, and rereads sole
membership, active role and policies/version. It never adopts an existing or partial role.
Synchronous one-attempt locks and blocked close/Escape during submission prevent duplicate
writes. Every async step rechecks lifecycle/session. Unknown or mismatched writes stop without
retry, cleanup, overwrite or success; partial public-request records remain for inspection.
The multi-request sequence is not an atomic aggregate transaction.

A successful receipt reports exact role/assignment/policy version and count, not general
ALLOW, execution readiness or a successful model call. Existing target/state/owner/DENY gates
can still reject a command. Reopening a completed/partial same-code operation stops for
readback rather than applying it twice. Rollback, if independently requested, must verify this
new code, 111 exact TEST policies and sole nominated member before revoking only its recorded
assignment, then disabling that new role. Retain histories and all original roles/members.

## Validation and limits

- **1359 Web tests / 115 files PASS**, including 32 new helper tests (34 focused with
  the existing real-role initial-render tests). TypeScript nonincremental, scoped ESLint
  and production Vite build PASS; existing chunk-size advisory only.
- **7 isolated PostgreSQL/ASGI/authorization tests PASS**: two new fixed-plan tests plus
  five exact-model regressions. The 111 fixed pairs exactly match the current Platform
  catalog; all TEST/new-ID grants work in the policy engine; PROD/Business/future actions,
  future types and explicit DENY reject. Original policies/shared memberships and tester
  decisions remain unchanged. A model created after grant installation accepts synthetic
  credential provision without another model grant; foreign Human ownership and revoked
  assignment deny. Even a synthetic tester given identical ALL policies cannot read the
  admin's credential. That test-only assignment is revoked. No Provider/transport is
  configured; connection-test table remains empty. No real credential material is used.
- Initial new test expected credential POST 200; the contract returns 201 on creation.
  Corrected to the exact documented status; the earlier failure log remains ignored.
- Anonymous certificate-verified module checks at **10:37:56 UTC** return 200 with all
  new entry/helper/repair markers from the running acceptance instance. No auth/cookie read.

- Actual isolated Mac Chrome **154.0.8037.99**, four scenarios PASS at **10:37:08 UTC**:
  30 rows/111 fixed policies, read-only inspection, 760x600 scrolling/action reachability,
  one role POST/policy PUT/member POST, busy duplicate/close/Escape protection, missing
  catalog and foreign Human zero-write rejection. Injected final 110-rule readback refuses
  success and retry. Only synthetic loopback requests and temporary profiles; source
  hashes and ignored screenshots retained, browser/services closed.
- Independent review and executed source VM report no confirmed P0/P1/P2. Mechanical
  catalog comparison has no missing/duplicate/unexpected pair. Future catalog additions,
  cancellation, session change, uncertain write and policy/member drift remain fail-closed.
- Baseline, diff, Ruff and protection validation PASS: 41 protected paths, 42 original
  dirty snapshots, 9 archives, 5 locks and 2 backups unchanged; all evidence stays ignored.

Full granular role editing remains a separately reported gap: the existing matrix edits only
finite security actions with all plus one stored environment. SELF/explicit/multiple-environment
rules remain inspectable but read-only; no rule is flattened. This grant helper is not a general
scope/environment/effect editor. No contract, baseline permission, migration, dependency,
production setting, existing real role/member or old volume is modified; no push or PR.
Next ready: Human submission/readback and new-model Key entry. Paid connection/runtime actions,
complete granular editing and broader V1 product gates are not completed by this delivery.
