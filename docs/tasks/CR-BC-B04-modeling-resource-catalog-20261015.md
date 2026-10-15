# CR-BC-B04 — 业务建模资源目录语义扩展

状态：**PROPOSED；未实施**。2026-10-15。来源：
[后端链路审核 B04](../reviews/backend-closure-3add19e-20261015/REPORT.md)、
[BACKEND-CLOSURE-20261015](BACKEND-CLOSURE-20261015.md)。
本文只是提案，不授权修改契约、代码、权限或迁移。

## 请求的决定与现行来源

`contracts/business-modeling.v1.md:30–32` 规定：生产只从平台表解析 Business Role 与
Service Identity，“其他注册表保持不可用”。`persistence/business_resources.py:11–16` 照此只查两张表；
Channel/Plugin 由包装目录补充（`main.py:360–366`），Capability 仅在
`PLATFORM_CAPABILITY_RUNTIME=enabled` 时可解析。`business/readiness.py:60–132` 会从 Blueprint 中
产生 Model、Knowledge、Data Source、Credential、Business Permission Policy、Data Egress Policy
依赖；这些依赖在生产中永远 `MissingDependency`，于是任何含此类需求的业务都无法 Test Ready / 冻结。

请求批准：按种类逐项定义“存在、精确版本、可用”的目录语义，并接入已有平台注册表。

## 原因与业务结果

“描述业务 → AI 生成 → 确认 → 冻结 → TEST”主链路中，生成的 Blueprint 合理地引用模型、
数据源、权限/出域策略。目录不可解析，用户只能删掉这些需求才能冻结，违背产品基线
“依赖显式、可追溯”的要求。

## 影响

- 契约：`business-modeling.v1.md` 资源解析段；各注册表契约只增加“被建模目录只读引用”的说明。
- 领域：`RegistryResource(id, kind, name, version, usable)` 结构不变；每个种类需要固定语义（见下）。
- 权限：目录搜索当前不按目标注册表的读取权限过滤。扩展后，建模者可能通过搜索看到无权读取的模型/
  策略名称。必须与当前主体对目标注册表的 read 授权取交集，或只返回 ID+可用性而不返回名称。
- 数据：只读既有表，不新增迁移。Frozen 版本已固定的依赖 ID/版本不回填、不重算。
- 运维：Data Source/Credential 依赖能力运行时组装（B07）；未组装时保持不可用并如实显示。

## 逐种类语义（推荐方案）

| 种类 | 来源 | 精确版本 | usable 判定（全部为当前事实） |
| --- | --- | --- | --- |
| Model | `model_governance` 记录 | `revision` | 当前 selected revision、未 disabled、TEST；**不代表**已验证或可执行（`runtime_eligible` 固定为 False） |
| Data Egress Policy | `platform_egress.policies` | `revision` | 当前 revision 存在；是否需要环境/停用字段待确认 |
| Business Permission Policy | **待决定** | **待决定** | 现有 `authorization.PermissionPolicy` 是授权行，无版本字段，不能直接当作可冻结资源；需先定义注册表与版本身份 |
| Data Source | 能力运行时 source registry | source revision | 能力运行时已组装、来源已启用；未组装即不可用 |
| Credential | 集成凭据引用元数据 | 引用 ID+环境 | 仅元数据存在且 TEST；绝不解析或返回密钥 |
| Knowledge | — | — | **继续不可用**，等待 B06 知识引擎准入；仅绑定不证明覆盖/有效/可访问 |

## 备选方案

1. **推荐：** 先接 Model 与 Egress（已有带 revision 的注册表）；Business Permission Policy 先决定
   资源模型（独立版本化注册表，或改为直接引用 Business Role + 动作）；Data Source/Credential 跟随
   B07，Knowledge 跟随 B06；每项都加读取授权交集。
2. 保持现状，在 AI 生成和确认阶段禁止生成上述需求种类。可以更快冻结，但削减产品范围，不推荐。
3. 本地验收使用合成目录。违反“合成证据单独标注”，不能作为验收，不推荐。

## 兼容、验证与回退

- 兼容：已冻结版本不变；已有草稿中的未解析绑定会变为可解析，但仍须 Human 确认绑定，名称匹配不算确认。
- 验证：每种类的存在/版本不符/停用/跨环境/无读取权限负例；Test Ready 与冻结往返；
  PG 集成；Frozen 哈希不变；搜索不泄露无权名称。
- 回退：移除新增目录适配器即恢复“不可用”；已冻结版本保留其固定依赖，不受影响。
- 批准后需更新：`business-modeling.v1.md`、`ARCHITECTURE_BASELINE.md` 资源解析段、相应测试与矩阵。
