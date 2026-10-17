# DEMO-6 — 管理端与剩余文案中文化拆卡记录

TASK：DEMO-6；STATUS：PASS_WITH_LIMITATIONS；分支：codex/demo-admin-zh-split-20261018。
盘点基点 release/v1 @ f361a05（DEMO-5C 已合入）。本卡只规划，不实施中文化。
依据 [连续模式与粒度规则](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md#3-任务卡)、
[中文术语表](../frontend/ZH-CN-GLOSSARY.md)。母卡合入只表示规划完成，实施依次 6A → 6G。
候选覆盖生产、测试、helper、关联浏览器脚本和每卡记录；已中文部分只回归，不凑修改数量。
每卡开工前须重核最新 release/v1，写精确 allowed 后冻结；余量不代表冻结后可扩清单。

| 子卡 | 范围 | 候选 | 预留 | 总预算 |
| --- | --- | ---: | ---: | ---: |
| DEMO-6A | 目录、资料与身份 | 21 | 2 | 23 |
| DEMO-6B | 角色、权限与本地授权复核 | 26 | 2 | 28 |
| DEMO-6C | 用户、组织与角色导入 | 18 | 2 | 20 |
| DEMO-6D | 仪表盘与治理 | 16 | 2 | 18 |
| DEMO-6E | 测试工作台与发布部署 | 29 | 1 | 30 |
| DEMO-6F | 管理运行、诊断与审计 | 12 | 2 | 14 |
| DEMO-6G | 通用目录与剩余种子显示 | 21 | 2 | 23 |

新增候选：A 的 admin-display.ts/.test.ts、SecurityDisplay.test.tsx；B 的 RoleDisplay.test.tsx；
C 的 ImportDisplay.test.tsx；D 的 DashboardGovernanceDisplay.test.tsx；E 的 release-display.ts/.test.ts
与 ReleaseDisplay.test.tsx；F 的 RuntimeManagementDisplay.test.tsx；G 的 CatalogDisplay.test.tsx、
admin-fixtures-display.test.ts；七份任务记录均新增。admin-display 后卡复用，不重复新建。

## DEMO-6A 目录、资料与身份

RealSecurityDirectories/MetadataEditors、预览 Security、资料及 API 操作固定文案；admin.ts 仅可信身份段，http.ts 仅人员响应说明。保留授权结果分页、主体/父子关系、独立资料 read/update、遮蔽摘要、CAS、generation 与未知提交锁。membership_type 是开放业务字符串，姓名、issuer/subject/code/profile 原值不译。

必读：access-control.v1 身份/目录/资料，S1-01/S1-02，S6-security-directory-authorized-pagination、S6-security-metadata-revisions 及两 UI 记录；CR-S6-HUMAN-PROFILE-001 提案须连同后续已授权实施读取。旧稀疏源分页已被授权结果序列分页替代。

```text
apps/web/src/features/RealSecurityDirectories.tsx
apps/web/src/features/RealSecurityMetadataEditors.tsx
apps/web/src/features/Security.tsx
apps/web/src/features/UserProfileEditor.tsx
apps/web/src/features/ApiOperations.tsx
apps/web/src/data/user-profile.ts
apps/web/src/data/admin.ts
apps/web/src/data/http.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/RealSecurityDirectories.test.tsx
apps/web/src/features/RealSecurityMetadataEditors.test.tsx
apps/web/src/features/SecurityDisplay.test.tsx
apps/web/src/data/f9-profile-import.test.ts
apps/web/src/data/f9-security.test.ts
apps/web/src/data/http.test.ts
apps/web/src/data/admin-display.test.ts
tools/security-directory-browser.cjs
tools/security-metadata-browser.cjs
tools/frontend-f9-security-overview.cjs
tools/frontend-qa.cjs
docs/tasks/DEMO-6A-SECURITY-DIRECTORY-ZH-20261018.md
```

## DEMO-6B 角色、权限与本地授权复核

角色/权限/成员与本地授权复核固定文字；SecurityActions 只做角色成员段。六种 scope、ALLOW/DENY、环境与权限标识末端显示，输入值不变；完整替换、DENY 优先、最后管理员和当前主体校验保持。111 条/30 类与产品 25 条策略不变，local-test-admin-plan.json 不在候选内，不执行授权。

必读：Access Control baseline、access-control.v1、role-catalog.v1、platform-development-access.v1；CR-S6-V1-MENU-ADMIN-001、S6-security-granular-role-editor、S6-approved-product-test-access、S6-local-test-admin-access、S6 role/environment 记录。

```text
apps/web/src/features/RealRoleViews.tsx
apps/web/src/features/GranularRolePolicyEditor.tsx
apps/web/src/features/RoleEditor.tsx
apps/web/src/features/RoleDisableImpact.tsx
apps/web/src/features/SecurityActions.tsx
apps/web/src/features/LocalProductTestAccessReview.tsx
apps/web/src/features/LocalTestAdminAccessReview.tsx
apps/web/src/data/role-administration.ts
apps/web/src/data/role-policy-editor.ts
apps/web/src/data/control-plane.ts
apps/web/src/data/local-product-grants.ts
apps/web/src/data/local-test-admin-grants.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/RealRoleViews.test.ts
apps/web/src/features/LocalProductTestAccessReview.test.tsx
apps/web/src/features/LocalTestAdminAccessReview.test.tsx
apps/web/src/features/RoleDisplay.test.tsx
apps/web/src/data/role-administration.test.ts
apps/web/src/data/role-policy-editor.test.ts
apps/web/src/data/local-product-grants.test.ts
apps/web/src/data/local-test-admin-grants.test.ts
apps/web/src/data/f9-security.test.ts
apps/web/src/data/admin-display.test.ts
tools/security-granular-browser.cjs
tools/frontend-qa.cjs
docs/tasks/DEMO-6B-ROLES-PERMISSIONS-ZH-20261018.md
```

## DEMO-6C 用户、组织与角色导入

三种导入固定文案、有限差异字段显示；admin.ts 只做导入段。CSV/XLSX 列名、上传内容、外部来源、upsert/deleted、enabled/disabled 原值不译；部分有效行应用、字段维护权、稳定 ID、明确删除才停用、无自动角色/身份绑定保持。真实导入 CR 仍是提案，不据此新增 API。

必读：F9 O03/O16/O19；W07-a-organization-import-isolated、CR-W07-IMPORT-001-real-import-and-menu-impact（仍为提案）、S1 身份/组织与角色契约。

```text
apps/web/src/features/UserImport.tsx
apps/web/src/features/OrganizationImport.tsx
apps/web/src/features/RoleImport.tsx
apps/web/src/data/admin.ts
apps/web/src/data/organization-import.ts
apps/web/src/data/role-import.ts
apps/web/src/data/security-config.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/ImportDisplay.test.tsx
apps/web/src/data/f9-profile-import.test.ts
apps/web/src/data/import-closure.test.ts
apps/web/src/data/organization-sync.test.ts
apps/web/src/data/role-import.test.ts
apps/web/src/data/user-import-authority.test.ts
apps/web/src/data/admin-display.test.ts
tools/frontend-f9-imports.cjs
tools/frontend-f9-xlsx.cjs
docs/tasks/DEMO-6C-IMPORT-ZH-20261018.md
```

## DEMO-6D 仪表盘与治理

仪表盘与治理固定说明、状态和错误；system-admin.ts 仅治理显示。governanceDomains 等已有持久化选项先显式保留原 value，再译标签。partial/unavailable 如实显示；许可、权限、配额分别保留，绿标不产生执行资格。

必读：F9 仪表盘/治理映射，Product/Architecture/V1 DoD，model-governance.v1 及已批准模型元数据边界。

```text
apps/web/src/features/Dashboard.tsx
apps/web/src/features/RealDashboard.tsx
apps/web/src/features/Governance.tsx
apps/web/src/data/dashboard.ts
apps/web/src/data/real-dashboard.ts
apps/web/src/data/system-admin.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/RealDashboard.test.tsx
apps/web/src/features/DashboardGovernanceDisplay.test.tsx
apps/web/src/data/dashboard.test.ts
apps/web/src/data/real-dashboard.test.ts
apps/web/src/data/f9-system.test.ts
apps/web/src/data/system.test.ts
apps/web/src/data/admin-display.test.ts
tools/frontend-f9-dashboard.cjs
docs/tasks/DEMO-6D-DASHBOARD-GOVERNANCE-ZH-20261018.md
```

## DEMO-6E 测试工作台与发布部署

七个测试/发布组件与对应数据固定文案，新增独立 release-display；operations.ts 仅测试部署说明，release-authorization.ts 仅预览授权说明。category/JSON/hash/不可变快照和 PASS/DENY/ALLOW/BLOCKED/TEST 原值保持，比较结果末端映射；Token 与货币区分。S7 未实现，不新增真实生产、渠道、回滚或权限。

必读：F9 P/R 系列，S7-release-channel-design、S6-S7-implementation；agent-runtime-test.v1、workflow-runtime.v1、notification-channel.v1、model-governance.v1。设计材料不构成真实生产批准。

```text
apps/web/src/features/ReleaseWorkspace.tsx
apps/web/src/features/ReleaseCandidate.tsx
apps/web/src/features/ReleaseOverview.tsx
apps/web/src/features/ReleasePreflightChecks.tsx
apps/web/src/features/ReleaseResults.tsx
apps/web/src/features/DeploymentPolicyEditor.tsx
apps/web/src/features/TestingWorkspace.tsx
apps/web/src/data/release.ts
apps/web/src/data/release-snapshot.ts
apps/web/src/data/release-overview.ts
apps/web/src/data/deployment-policy.ts
apps/web/src/data/testing-workspace.ts
apps/web/src/data/operations.ts
apps/web/src/data/release-authorization.ts
apps/web/src/data/release-display.ts
apps/web/src/data/release-display.test.ts
apps/web/src/features/ReleaseDisplay.test.tsx
apps/web/src/data/release-overview.test.ts
apps/web/src/data/release-conformance.test.ts
apps/web/src/data/testing-workspace.test.ts
apps/web/src/data/f9-release.test.ts
apps/web/src/data/f9-release-results.test.ts
apps/web/src/data/release-publication.test.ts
apps/web/src/data/operations.test.ts
tools/frontend-f9-resources.cjs
tools/frontend-f9-resource-boards.cjs
tools/frontend-f9-resource-final.cjs
tools/frontend-qa.cjs
docs/tasks/DEMO-6E-TESTING-RELEASE-ZH-20261018.md
```

## DEMO-6F 管理运行、诊断与审计

运行详情、技术跟踪、回调与审计固定说明；SecurityActions 仅审计段。原 trace/request/event/idempotency 标识、JSON、callback 序号与事件事实保持；业务时间线、技术跟踪和审计不合并。管理查看不授予办理权，技术成功不推断业务成功，未知结果不重发。

必读：workflow-runtime.v1、runtime-dispatch-admission.v1、S3/S4 Runtime 与回调契约、F9 运行/技术链/审计映射；全局 Audit/Trace 未完成边界保持。

```text
apps/web/src/features/Operations.tsx
apps/web/src/features/RuntimeDetail.tsx
apps/web/src/features/RuntimeTracePanel.tsx
apps/web/src/features/RuntimeCallback.tsx
apps/web/src/features/SecurityActions.tsx
apps/web/src/data/runtime.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/RuntimeManagementDisplay.test.tsx
apps/web/src/data/f9-runtime.test.ts
apps/web/src/data/runtime-evidence.test.ts
apps/web/src/data/admin-display.test.ts
docs/tasks/DEMO-6F-RUNTIME-AUDIT-ZH-20261018.md
```

## DEMO-6G 通用目录与剩余种子显示

Catalog/config、System 剩余登录说明、publication/service 固定诊断及全部剩余 fixture 固定文字。前卡 fixture 段不重写；不译用户内容、产品名、Schema/SQL/URI/凭据引用或冻结快照。Catalog 状态和字段按模块/字段限定末端映射，option 必须显式保留原值；保存/修订/发布判断仍用原枚举。frontend-f9-shared 的精确目录标题定位同步纳入。

必读：F9 通用目录/登录及各模块映射、业务发布和冻结状态契约；当前 public service 与已有发布测试。

```text
apps/web/src/features/Catalog.tsx
apps/web/src/features/catalog-config.ts
apps/web/src/features/System.tsx
apps/web/src/data/publication.ts
apps/web/src/data/service.ts
apps/web/src/data/fixtures.ts
apps/web/src/data/runtime-fixtures.ts
apps/web/src/data/resource-fixtures.ts
apps/web/src/data/shared-fixtures.ts
apps/web/src/data/runtime-trace-fixtures.ts
apps/web/src/data/admin-display.ts
apps/web/src/features/CatalogDisplay.test.tsx
apps/web/src/data/admin-fixtures-display.test.ts
apps/web/src/data/publication.test.ts
apps/web/src/data/service.test.ts
apps/web/src/data/mock-publication.test.ts
apps/web/src/data/release-overview.test.ts
apps/web/src/data/admin-display.test.ts
tools/frontend-qa.cjs
tools/frontend-f9-shared.cjs
docs/tasks/DEMO-6G-CATALOG-FIXTURES-ZH-20261018.md
```

## 共同来源、保护与验证

沿用 AGENTS 的 P0 > P1 > P2 > P3 > P4 > P5、baseline README、CONTEXT、PROJECT_STATUS、
Product/Domain/Architecture/Access Control/UI/Frozen UI/Execution/V1 DoD、交接第 4 节、开发经验、
Figma 实施映射和 F9 审计。上文契约在 contracts/，任务记录在 docs/tasks/；按实际文件完整名称重读。
只改固定显示、有限末端映射和对应精确断言；原字段、路由、枚举、版本/hash、用户数据、权限标识保持。
映射须 own-property 未知回退；颜色保留原计算链。纯错误码加中文说明并保留原码，任意原错误句遵循原脱敏边界。
不改契约/基线/迁移/依赖/Figma/权限/CSS/布局/testid/入口/动作，不启动服务、读秘密、登录或执行真实调用。
保护主仓库既有未跟踪、W04、旧 Web 镜像、其他工作树和 node_modules 链接，私有证据不提交。

关联断言已查：6A f9-security 的 Human 错误、目录/资料创建和状态回执定位、frontend-qa 的 API 字段；
6B frontend-qa 的成员 Platform User 输入定位同步；
6E release-conformance 的 ceiling/Token/max_timeout 错误保持精度，快照 category 原值断言不改；
6G service 的 Ready 拒绝、release-overview 的 Web 门户标签及 frontend-f9-shared 的目录标题同步。
导入浏览器的 CSV 列名和 selectOption/inputValue 原值保持。目录 membership_type 等开放字符串不当作平台枚举。
frontend-qa 有旧 API 操作入口、成员操作和 API-only 文案漂移，ApiOperations 现无装配调用点；
只同步本卡文字，不恢复旧入口或改变产品来适配历史脚本。实际浏览器未跑须明确报告。

实施先补必要失败回归，再验证 eslint、tsc、Vitest、Vite build 全套、受影响脚本语法、baseline/diff；
正确 PYTHONPATH 导入当前工作树，ruff/mypy 完整前后比较；独立审查、显式暂存和完整差异核对后本地提交。
原闸门提权跑全量 pytest，PASS 才由原 merge 合入；第三次 FAIL 或 NEEDS_DECISION 停止，不自批或改 gate。
本规划卡另核对路径、新建标记、计数、重复、链接和原队列保留；验证证据与提交/闸门见私有交接。
文档卡原闸门不跑 Web，不能将跳过描述为通过；本卡 Web 单独验证。
所有子卡完成前不宣称管理端整体完成；6G 剩余种子显示也不提前计为已完成。
NEXT READY：本规划原闸门 PASS 合入后 DEMO-6A；连续目标仍为 DEMO-10 合入后停止。
