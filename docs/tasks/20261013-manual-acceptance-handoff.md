# 2026-10-13 人工验收交接

Status: **PASS_WITH_LIMITATIONS** for this handoff only; V1 has not been accepted.
Branch: `codex/deepseek-connection-20261012`. Source checkpoint before this document:
`78426aa85bf8c55a04eb148acee3dfa094d914ec`. Original handoff `7397adb` is extended here;
this document is the sole changed repository path in the closing task. Product logic,
W04 candidate and running services are preserved. No full-product completion or test-count
completion percentage is claimed.

Sources: AGENTS, canonical README, CONTEXT, historical PROJECT_STATUS, Architecture,
Frozen UI, Execution and V1 DoD baselines, ADR index, the linked owning task/CR records,
public source/locks and retained synthetic evidence. P0 > P1 > P2 > P3 > P4 > P5 applies.
No applicable repository `.agents/skills` catalog was found. Scope is this handoff plus
read-only health/source/cross-impact checks; stop after the local documentation checkpoint.

## 1. 只读部署与健康快照

Latest observed: **2026-10-12 16:45:32 UTC / 2026-10-13 00:45:32 +08:00**.
Strict TLS verification used the existing public CA certificate. No authenticated
credential endpoint, real Key page, Provider, external database or customer API was read/called.

| Surface | Actual observation | Version qualification |
| --- | --- | --- |
| API `https://localhost:19444/health` | 200, `status=ok`, `phase=S0` | Public OpenAPI returns version `0.1.0`, unchanged schema hash `2710ec5a02558b5aa8392e9f4def1e35862c0fe094dbb6af3b7683aa2d035c68`; the existing guarded reveal route is registered. API exposes no build SHA. Four selected on-disk API/key-service files still match `1b16110`; retained activation record is [S6 saved-Key repair](S6-model-key-explicit-reveal-20261012.md). Its process cwd is the isolated source, which now contains undeployed candidates; selected disk fingerprints do not re-attest its complete loaded Python snapshot. |
| Web `https://localhost:19443/` | 200, SPA mount present | Running release base is `web-release-1b16110`. `SavedModelKey.tsx`, `RealModelRegistry.tsx` and `real-model-form.css` byte-match `10b79f2`, confirming the display repair in that release. Do not describe the whole mixed release as a clean current HEAD build. |
| Web→API `https://localhost:19443/api/health` | 200, `status=ok`, `phase=S0` | Existing proxy is healthy; no login, permission, model quality or Provider acceptance is inferred. |

Safe supporting evidence remains outside commits:
`.local/manual-handoff-20261013/final/health.json` and
`.local/manual-handoff-20261013/final/deployment-source-checks.json`.
The original 12:49 UTC snapshots remain historical, not the latest health observation.
The served release's W11 interview hook, W07 user-import code, W08 mapping helper and
navigation still byte-match their `1b16110` versions. The three served W19 production
files also match `1b16110`, not `d746acf`. Web source checks cover ten selected files,
not a whole-release provenance claim. The local source commits below are not automatically
running code. Existing API/Web processes were not stopped or reloaded.

## 2. 已部署与仅本地的区别

| Package | Checkpoint / evidence | State and remaining boundary |
| --- | --- | --- |
| Saved Key / result display | `a8971ba`, `1b16110`; Web display follow-up `10b79f2`; [task](S6-model-key-explicit-reveal-20261012.md) | Local API/Web activation and display follow-up are applied. Automated evidence uses synthetic Keys. Human confirmation of complete real Key display remains pending. |
| W11-a minimal Business chain | `aed3c4e`; next-window correction `19413de`; [task](W11-a-minimal-business-chain-20261012.md) | Local, undeployed. Recorded 27 disposable PG cases, 140 affected Web tests and synthetic browser closure. Production code difference is the interview hook; other changes are test/harness/docs. Synthetic Draft→Proposal→explicit confirm→Revision 2 is not real Provider/model acceptance. |
| W07-a organization/user import | `9cd181d`; CR draft `c2acd6d`; [task](W07-a-organization-import-isolated-20261012.md), [CR](CR-W07-IMPORT-001-real-import-and-menu-impact.md) | Mock/Hybrid closure only, undeployed. Recorded 131 Web files / 1882 tests and lint/type/build. Real import endpoint, source authority, durable receipts and storage are not approved/implemented by that checkpoint. |
| W08 mapping output validation | `69b508c`; `.local/w08-mapping-logic-20261012/evidence.json` and `vitest-report.json` | Two-file local checkpoint, undeployed. 29 targeted synthetic tests, scoped lint, typecheck and build pass; failed transforms cannot save or mark passed. The isolated tree still contains protected W04 dirt, so this is not a clean whole-product release artifact. |
| Provider diagnostic fault characterization | `a712c7d`; [gap record](S6-provider-diagnostic-gap-20261012.md) | Offline tests/proposal only. Recorded 245 cases characterize redacted faults, receipt failure and retained unknown/no resend. No historic supplier root cause established. The diagnostic test was subsequently extended in `7baf9bf`; latest same-file evidence below supersedes its earlier hash. |
| Private Provider observer candidate | `7baf9bf`; [record](S6-provider-private-observer-20261012.md) | Local source, undeployed, **default no-op**. Recorded 332 targeted offline cases including 73 observer cases; closed UUID/stage/class/status/time projection. No production sink, log adapter, retention/export or activation. Current API gains no new stage visibility; the two historic unknowns remain unresolved. |
| W19-a customer wording | `d746acf`; [record](W19-a-customer-copy-20261012.md) | Three production text files plus isolated tests/fixtures/record, undeployed. Recorded 105 affected tests, lint/type/build and 11 synthetic browser checks. Unavailable/denied/error/Mock disclosures remain. This is the first contextual slice, not all-UI/Figma/Human acceptance or implemented missing backends. |
| W22-a dual architecture / offline checker | `78426aa`; [record](W22-a-dual-architecture-static-20261012.md) | Four-file static checker/test/fictional-metadata/record package; 20 offline tests and Ruff/strict mypy pass. **No installable offline bundle or fresh dual-architecture acceptance.** ARM core locks are dev qualification only; DSH is linux-x64; app archives/mirror/admission and fresh installer coverage remain gaps. No image pull/build/load or migration. |
| W04-b seven-menu candidate | No W04-b commit; [proposed CR](CR-W04-b-V1-menu-wiring-20261012.md), [record](W04-b-menu-wiring-20261012.md) | **FAIL: staging approval blocked.** 31 paths remain uncommitted and unstaged. Candidate unit/PG evidence and 13 synthetic browser checks do not constitute final committed same-SHA W04 acceptance or installed account validation. |

Counts in this inventory describe each package's recorded validation and may overlap.
They are not summed, translated to a product completion rate, or treated as real integration.
Documentation checkpoints `19413de`, `c2acd6d` and `7397adb` change records, not live behavior.

The W04 browser evidence identifies base HEAD `c2acd6d` and candidate fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89`.
All 31 protected candidate hashes still match after W08, diagnosis, W19, W22 and this
closing check. The Git index is empty at entry; only this handoff document may be staged.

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
At the original health observation **2026-10-12 12:49 UTC / 20:49 +08:00 it had not expired**;
the earlier wording “already expired” at 12:38 UTC was incorrect. At the latest closing
observation **16:45 UTC / 2026-10-13 00:45 +08:00 it is expired**.
No remaining attempts are used and no policy/budget is renewed. Any real connection/generation
on **2026-10-13** requires a newly explicit finite
window, model/revision, allowed operation count and total fee/budget boundary plus actual
current admission. Do not invent prices, reuse old ceilings as new authorization, auto-renew,
or send a sensitive request simply because the user said “tomorrow”.

## 8. 后续包的交叉影响核对

- Reused the tested file hashes: `7baf9bf` observer/diagnostic code and tests, `d746acf`
  copy/fixtures and `78426aa` checker/fixtures are unchanged. `a712c7d` diagnostic tests
  deliberately have the later `7baf9bf` extension and its targeted regression evidence;
  they are not falsely described as still byte-identical to the earlier checkpoint.
- Both production execution constructors omit `observer`; its constructor defaults to
  None, returns before sampling the observer clock, and has no logging/file sink. Event
  fields are only claim/admission/trace UUIDs, closed stage/class, bounded elapsed time and
  optional numeric status. No raw exception, Key/input/header/body enters that projection.
  Existing synthetic privacy/sink-failure evidence is reused; no live log/secret is read.
  A future trusted callback/log adapter and retention/access still need separate review.
- W19's complete release-page context remains: “生产版本发布、回滚和完整渠道管理尚未开放。
  您可以查看测试环境中的业务实例和 Agent；本页暂无发布统计。” The related-page next step
  does not hide this amber gap. Unsupported backends and Human visual approval remain open.
- W22's `example.invalid` fixture and W19 fixture have no references in production Web/API,
  services, infra or existing Web build configuration. No release manifest/image/installer
  is modified. Static hashes are metadata only, not real archive bytes or runtime acceptance.
- No cross-impact defect requiring code repair was found. Full Web/API/DB/browser suites
  and large builds were not repeated for this document-only package. Reuse is limited to
  unchanged tested paths; it is not a combined clean-artifact or current live E2E claim.

W22 records **64 registered migrations versus 68 present files**, highest 0072; existing
hashes match, but 0069–0072 are unregistered. Missing numbers are not an inferred apply
order. Fresh installer scope/order, ARM DSH or reviewed foreign-service execution, app
archives, private mirrors and candidate admission need owning decisions before packaging.

## 9. 收尾、人工门槛与停止

Latest read-only listener check found none on task test ports **19270–19279** (including
W04 19274 / W19 19276) or disposable PG **55432**. Retained W04/W11/W19 records report
their browser/server/disposable DB closure; no temporary process was started in this
closing task. Existing API/Web listeners remain; shared processes were preserved.
The closing tools are complete, no background task/automation is created, and no service
is stopped or reloaded. Evidence: `.local/manual-handoff-20261013/final/activity-check.json`.
This is task-port/record evidence, not an inventory of unrelated machine activity. Health
does not prove authenticated accounts, Key visibility, models, Provider, real import or V1.

Minimum next action for the planned **2026-10-13 Human session**: existing Key owner checks
saved-Key display and reports only state as section 3 describes. Review candidate diffs and
approve exact clean artifacts/load/rollback separately before expecting W11/W07/W08/W19
candidate behavior in the installed UI. W04 remains frozen pending trusted direct approval;
real organization import needs the source/field/identity decisions and approved ledger
contract. Provider diagnostics need a safe reviewed sink plus separate load/enable;
supplier calls need new finite authorization. W22 installation needs separate per-target
artifact/mirror/installer/resource/security and native-machine acceptance scope. No grants,
private master, migration, external call, deployment or budget is authorized by this handoff.
Stop here at these Human/security gates; do not start another feature or deploy candidates.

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
