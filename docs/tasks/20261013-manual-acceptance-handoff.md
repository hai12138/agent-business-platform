# 2026-10-13 人工验收交接

Status: **PASS_WITH_LIMITATIONS** for this handoff only; V1 has not been accepted.
Branch: `codex/deepseek-connection-20261012`. Source checkpoint before this document:
`69b508cfdaf177aea199ee25e296b288e50e5824`. This document is the sole new repository path
in the closing task. Product logic, W04 candidate and running services are preserved.

## 1. 只读部署与健康快照

Observed: **2026-10-12 12:49:18 UTC / 2026-10-12 20:49:18 +08:00**.
Strict TLS verification used the existing public CA certificate. No authenticated
credential endpoint, real Key page, Provider, external database or customer API was read/called.

| Surface | Actual observation | Version qualification |
| --- | --- | --- |
| API `https://localhost:19444/health` | 200, `status=ok`, `phase=S0` | Public OpenAPI returns version `0.1.0`; the existing guarded reveal route is registered. The API does not expose a build SHA. Four current on-disk API/key-service files match `1b16110`; retained activation record is [S6 saved-Key repair](S6-model-key-explicit-reveal-20261012.md). This is not a fresh proof of the complete loaded Python snapshot. |
| Web `https://localhost:19443/` | 200, SPA mount present | Running release base is `web-release-1b16110`. `SavedModelKey.tsx`, `RealModelRegistry.tsx` and `real-model-form.css` byte-match `10b79f2`, confirming the display repair in that release. Do not describe the whole mixed release as a clean current HEAD build. |
| Web→API `https://localhost:19443/api/health` | 200, `status=ok`, `phase=S0` | Existing proxy is healthy; no login, permission, model quality or Provider acceptance is inferred. |

Safe supporting evidence remains outside commits:
`.local/manual-handoff-20261013/health.json` and
`.local/manual-handoff-20261013/deployment-source-checks.json`.
The served release's W11 interview hook, W07 user-import code, W08 mapping helper and
navigation still byte-match their `1b16110` versions. The local source commits below
are not automatically running code. Existing API/Web processes were not stopped or reloaded.

## 2. 已部署与仅本地的区别

| Package | Checkpoint / evidence | State and remaining boundary |
| --- | --- | --- |
| Saved Key / result display | `a8971ba`, `1b16110`; Web display follow-up `10b79f2`; [task](S6-model-key-explicit-reveal-20261012.md) | Local API/Web activation and display follow-up are applied. Automated evidence uses synthetic Keys. Human confirmation of complete real Key display remains pending. |
| W11-a minimal Business chain | `aed3c4e`; next-window correction `19413de`; [task](W11-a-minimal-business-chain-20261012.md) | Local, undeployed. Recorded 27 disposable PG cases, 140 affected Web tests and synthetic browser closure. Production code difference is the interview hook; other changes are test/harness/docs. Synthetic Draft→Proposal→explicit confirm→Revision 2 is not real Provider/model acceptance. |
| W07-a organization/user import | `9cd181d`; CR draft `c2acd6d`; [task](W07-a-organization-import-isolated-20261012.md), [CR](CR-W07-IMPORT-001-real-import-and-menu-impact.md) | Mock/Hybrid closure only, undeployed. Recorded 131 Web files / 1882 tests and lint/type/build. Real import endpoint, source authority, durable receipts and storage are not approved/implemented by that checkpoint. |
| W08 mapping output validation | `69b508c`; `.local/w08-mapping-logic-20261012/evidence.json` and `vitest-report.json` | Two-file local checkpoint, undeployed. 29 targeted synthetic tests, scoped lint, typecheck and build pass; failed transforms cannot save or mark passed. The isolated tree still contains protected W04 dirt, so this is not a clean whole-product release artifact. |
| W04-b seven-menu candidate | No W04-b commit; [proposed CR](CR-W04-b-V1-menu-wiring-20261012.md), [record](W04-b-menu-wiring-20261012.md) | **FAIL: staging approval blocked.** 31 paths remain uncommitted and unstaged. Candidate unit/PG evidence and 13 synthetic browser checks do not constitute final committed same-SHA W04 acceptance or installed account validation. |

The W04 browser evidence identifies base HEAD `c2acd6d` and candidate fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89`.
All 31 protected candidate hashes matched before and after W08 and this closing check.
The Git index was empty at entry and after W08. Only this handoff document may be staged.

## 3. 明日第一步：由 Key Owner 人工检查，仅报告状态

Use the existing HTTPS UI and existing authorized Human owner; no new account/grant is
needed for the observation. Open the existing model editor manually. Verify the saved-Key
area appears, shows a clear loading/error/denied/unavailable state, and—if owner-authorized—
shows the complete current value with wrapping. Compare privately on the user's own screen.
The separate replacement input should remain blank. Close and reopen to check the display
again; closing must not revoke the saved credential.

Report only text states, such as `可见 / 加载失败 / 403 / 功能未启用`, whether reopening works,
and whether the replacement input stays blank. **Do not screenshot, record, copy into chat,
logs or evidence, or share the Key value.** The assistant does not open that real Key page.
Do not click connection test, generate, save a replacement, revoke, or retry unknown as part
of this display-only check. A nonowner denial is an expected boundary, not an implicit admin bypass.

## 4. W04 需要直接批准的准确候选范围

Automatic review rejected the original 31-path `git add`: the originating task forbade
W04 permission-semantic changes, and coordinator-relayed approval was not recognized as
trusted Human authorization. The rejection remains in force; it has not been retried or
bypassed through another checkout/branch/staging method.

A direct Human decision must identify [CR-W04-b](CR-W04-b-V1-menu-wiring-20261012.md)
and the unchanged fingerprint above, covering: seven finite Platform menu→route→existing-
action mappings, restricted navigation and direct-route gate, all eight current admin menu
projections, server-catalog-backed menu choices and the corresponding contract/baseline/F9
observation update. Preserve explicit DENY, owner, identity, environment/installation,
Business/Version and current data facts, privileged-admin escalation protection and the
listed unmapped actions. This candidate approval would permit scoped local checkpoint and
isolated validation; it would not grant real roles, create admin, apply migration, deploy,
restart, dispatch Provider/channel, spend, push or merge.

Exact original tool request/command/31 paths and rejection text:
`.local/w04b-readonly-evidence/approval-request.json`.
The async approval-question tool returned only `accepted: true`; **no public elicitation ID
or URL was returned**. Do not generate a guessed approval link or treat silence/tomorrow
as approval. The exact paths are listed in the appendix.

## 5. W07 产品/真实来源裁决的最少问题

1. 哪个真实来源对组织/员工标识负责？标识在哪个来源实例、组织/企业范围内唯一，是否会被复用？平台主键保持独立。
2. 哪些字段由该来源维护，哪些由平台维护，尤其是成员关系和启停状态？未知权威时保持冲突，不以用户填入的来源名称证明所有权。
3. 如何由授权负责人确认已有手工记录或跨来源同一人的关联，以及明确外部删除的效力？不按手机号/邮箱/名称自动合并，不因文件缺行自动停用。

These are customer identity facts. JSON field naming, parser structure, immutable digest,
row receipts and bounded technical defaults are engineering design. O03's valid-row policy
already applies. Per-independent-row atomic commits versus a confirm transaction with row
savepoints is an internal CR choice under that rule; one invalid preview row must not silently
invalidate every valid row. Full real import needs approved source/field authority and an
additive platform-owned ledger/binding design. No new migration or real import starts from
this handoff. Independent analysis plan:
`.local/w04b-readonly-evidence/w07-independent-implementation-plan.md`.

## 6. W11 部署前必须审查

Review the exact `aed3c4e` production hook difference and compatible deployed API before any
load; `19413de` is documentation only. A future reviewed artifact must exclude all 31 blocked
W04 candidate paths and unrelated root protected work. Do not load this dirty worktree as
an implicitly approved complete release. W11 introduces no production API/schema/permission
change; determine whether a separately approved Web-only load is sufficient. No current
restart, migration or service switch is authorized by this document.

Retain synthetic late-response isolation, one accepted Turn, no automatic resend, typed
Proposal review, explicit Human confirmation, revision-bound persistence and MissingDependency
facts for unresolved Role/Capability. Supplier output quality, real model generation and
Human visual acceptance remain separate. Review source diff, exact artifact, focused evidence,
load/rollback boundary and required approval before proceeding.

## 7. 真实 LLM 和绝对时间边界

Historical real-call handoff: **1 successful, 2 unknown**. This closing task did not query real
model credentials or call receipts. Unknown remains uncertain/reserved; do not retry it or
infer that no request was written. Inspect the original retained status under separate
read authority; never convert unknown into a released call allowance or successful generation.

Original policy expires **2026-10-12 14:06 UTC = 2026-10-12 22:06 +08:00**.
At the health observation **2026-10-12 12:49 UTC / 20:49 +08:00 it had not expired**.
The earlier wording “already expired” at 12:38 UTC was incorrect and is superseded here.
Tonight, no remaining attempts are used and no policy/budget is renewed. On **2026-10-13**
the old window is expired; any real connection/generation requires a newly explicit finite
window, model/revision, allowed operation count and total fee/budget boundary plus actual
current admission. Do not invent prices, reuse old ceilings as new authorization, auto-renew,
or send a sensitive request simply because the user said “tomorrow”.

## 8. 收尾与停止

Read-only listener check found no listener on task-owned browser `19274` or disposable PG
`55432`. The W04 tmpfs PG was stopped/auto-removed; its browser/Vite profile/server closed.
The W11 task records its temporary server closure; it was not restarted here. Existing
production and shared processes were preserved. Health is a limited process/proxy observation,
not authenticated account, Key, model, Provider, real import or whole-V1 acceptance.

Minimum next action on 2026-10-13: Human owner checks saved-Key display and reports only state;
then make the bounded W04/source decisions and review W11 deployment. Actual calls wait for
new finite authorization. No automation, automatic approval, notification/send or further
implementation phase is created by this handoff.

## Appendix — exact frozen W04 31-path approval scope

- `apps/api/agent_platform_api/authorization/menus.py`
- `apps/api/tests/test_access_http.py`
- `apps/api/tests/test_agent_assembly_http.py`
- `apps/api/tests/test_agent_runtime_evidence.py`
- `apps/api/tests/test_business_http.py`
- `apps/api/tests/test_channel_http.py`
- `apps/api/tests/test_menu_authorization.py`
- `apps/api/tests/test_plugin_http.py`
- `apps/web/src/App.real-capabilities.test.tsx`
- `apps/web/src/App.tsx`
- `apps/web/src/data/role-policy-editor.test.ts`
- `apps/web/src/data/role-policy-editor.ts`
- `apps/web/src/features/GranularRolePolicyEditor.tsx`
- `apps/web/src/ui/AppShell.tsx`
- `apps/web/src/ui/access.ts`
- `apps/web/src/ui/navigation.ts`
- `apps/web/src/ui/product-policy.test.ts`
- `apps/web/src/ui/product-policy.ts`
- `apps/web/src/ui/AppShell.menu.test.tsx`
- `apps/web/src/ui/MenuRouteGate.test.tsx`
- `apps/web/src/ui/MenuRouteGate.tsx`
- `apps/web/src/ui/access-menu.test.ts`
- `apps/web/tests/w04b-menu-fixture.tsx`
- `contracts/access-control.v1.md`
- `docs/baseline/ACCESS_CONTROL_BASELINE.md`
- `docs/baseline/README.md`
- `docs/baseline/UI_BASELINE.md`
- `docs/tasks/W04-a-menu-api-consistency-20261012.md`
- `docs/tasks/CR-W04-b-V1-menu-wiring-20261012.md`
- `docs/tasks/W04-b-menu-wiring-20261012.md`
- `tools/frontend-w04b-menu-browser.cjs`
