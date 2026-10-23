# CR-BC-B04 — 业务建模资源目录语义扩展

状态：**第一批 APPROVED；已实施并最小本地启用，PASS_WITH_LIMITATIONS**。原提案 2026-10-15，Human 批准 2026-10-23。
批准原话：“批准 K01 第一批完整闭环方案，先补齐 CR-BC-B04 和拆卡，再按依赖开始实现模型、
出域策略目录及最小页面绑定入口，验证通过后合入 release/v1。保护已有未提交文件，业务权限策略另做设计，不开始 K02。”
来源：[后端链路审核 B04](../reviews/backend-closure-3add19e-20261015/REPORT.md)、
[原审核任务](BACKEND-CLOSURE-20261015.md)、[K01 拆卡与证据](K01-RESOURCE-CATALOG-20261023.md)。
原未批准的全种类提案只在本页“后续范围”保留，不能因第一批批准一并实施。

## 当前规则、问题与选择

`contracts/business-modeling.v1.md` 原生产目录段仅允许 Role/Service，之后已批准的 Channel/Plugin
包装目录和条件启用的 Capability 各有独立门。`persistence/business_resources.py` 仍只查 Role/Service；
`business/readiness.py` 已能发现 Model/Egress 等精确依赖，生产却不能解析，导致必需资源一直缺失。
现有 `model_governance` 和 `platform_egress` 已有 revision 与治理读取，第一批直接复用。
Egress 已有 environment/enabled/scope；原提案“是否需要这些字段待确认”已由代码/合同核实，不新增字段。

已选方案：先把模型和出域策略接到真实目录，并在原业务设计器完成明确选择、确认、就绪与冻结验证。
未选：禁止 AI 产生这些需求会削减产品；生产注入合成目录不能作为真实接入证据。
这里“真实目录”指平台权威记录，不等于真实供应商调用或外部系统验收。

## 第一批批准的精确语义

| 种类 | 来源与版本 | 当前可绑定条件 | 最小返回 |
| --- | --- | --- | --- |
| Model | Model Registry；规范正十进制 current revision；selected_revision 必须等于当前 revision | 当前 Human 的 model_registry/read 允许、TEST、未 disabled、精确修订相等 | 原 RegistryResource 的 id/kind/name/version/usable；不复制模型配置 |
| Data Egress Policy | platform_egress.policies；规范正十进制 current revision | 当前 Human 的 data_egress_policy/read 允许、TEST、enabled；platform 或 business 且 business_id 等于当前业务 | 原 RegistryResource；name 固定为“出域策略 ”加完整 ID，不新增持久名称 |

- deployment 范围策略不进入建模目录。业务上下文来自已经授权的 Business 路径或所属 Analyst Conversation，
  不能从客户端提供的 actor/owner/scope 推断；缺失、错业务或无身份上下文时关闭新增解析。
- 当前实现没有 Egress 独立历史读取口；只解析当前精确修订，不把 Outbox 当历史目录拼装。
  Model 虽有历史读取，本批搜索/新绑定/当前就绪/冻结同样只接受 current revision；不自动选择最新替换旧绑定。
- Egress 的 allow/deny 均是可引用的治理记录；“可绑定”不判定目标/分类出域许可。
  真实调用仍由原 EgressService/Analyst 门按全部适用当前策略计算，不能只执行被绑定的一条。
- Model 可绑定不证明供应商验证、Key、所有权、调用准入、网络或预算。保留 legacy metadata 的
  runtime_eligible/effective=False；不得由目录投影制造真实执行资格，不修改 K00 profile。
- 新目录只读治理记录，正常权限审计及原显式业务绑定/冻结写入保持；不创建/更新/启用全局资源，不解析秘密。
  输出不含 endpoint、credential_reference、密钥、操作员配置或策略正文，既有 RegistryResource 结构不扩展。

## 授权、版本与完整链路

业务操作权限和目标资源 read 授权均须通过；搜索过滤并不代替绑定、readiness、freeze 的重新核验。
沿用中央授权服务，包括已批准的菜单授权与显式本地开发模式；不新增 grant、角色、权限动作或旁路。
默认 enforced 模式的拒绝/撤权/资源范围负例必须实际覆盖，不能只在宽松开发模式验收。
无权候选不返回名称/ID/隐藏数量；失败不泄露内部配置。基础设施异常不得伪装为空目录或合成成功。
两个入口共用请求限定的业务解析边界；不把当前业务存进共享单例，不缓存身份或授权结果跨请求复用。

显式确认仍使用原 requirement_id/resource_id/version/expected_revision 和业务权限；名字相同不算绑定。
旧绑定版本不符、目标停用、环境/范围不符或撤权时不能使当前草稿 Test Ready；缺依赖不能删需求绕过。
已有冻结内容、依赖和完整性哈希不回填、不升级、不重算；后续执行仍受当前权限/资源状态控制。
精确版本的重复冻结沿用原幂等规则；失败事务不能留下绑定修订、冻结或成功事件。

## 最小 UI 批准范围

在 B03 原业务设计器的依赖检查区域列出已确认的 Model/Egress 需求和现有绑定 ID/修订。
只为这两种需求增加“选择已有资源”：原组件组成搜索/单选/明确确认弹窗；无默认选择、自动绑定或创建资源。
使用原资源查询和绑定端点，返回更新后重读草稿及 readiness；不以客户端计算宣布 Ready。
只读、未确认需求、缺权限、无候选、资源变化和过期草稿必须有明确状态；版本变化提示重新读取/选择。
请求中的身份、业务、需求或草稿修订改变后，旧响应不能覆盖新上下文或触发错误绑定；同身份续期保留未提交选择。
复用原未知写入处理，未知不当失败自动重发。刷新不是再次绑定；取消不改草稿。
不新增路由/菜单、编辑 Figma、重排 B02/B03、改角色/能力/知识入口，或带入 K03 的部署/权限编辑 UI。

## 后续范围（本次不批准实施）

- Business Permission Policy：独立设计。现有实时授权行无独立资源版本，不能充当冻结依赖，不能复用 Model Policy。
  推荐 Business-scoped 版本化定义，与实时 grant 分离；现有 v4 授权要求保持，不能替代历史 policy 引用。
  设计须另列合同、迁移、创建/修订权限、兼容与回退选项，待批准；本轮不实现或自动迁移。
- Data Source/Credential：随 K06 决定来源版本、运行装配、凭据元数据身份及安全交付；不枚举环境变量/解析密钥冒充目录。
- Knowledge：待知识引擎准入与有效性/覆盖/访问证据；Model Policy/成品 Agent 配置不塞进 business_permission_policy。
- Role/Service/Plugin/Channel/Capability 原有行为及独立资格门保留并回归。本次不开放能力运行组件。

## 影响、验证与回退

本批没有 schema/迁移/新依赖/引擎或权限模型变化；治理表只读，Blueprint/RegistryResource/HTTP DTO不扩展。
更新 business-modeling、model-governance、capability-management 合同，Architecture/UI/Frozen UI owning 基线；
最终补 B03 映射、任务队列与证据，不修改 V1 DoD。ADR0004/0005/0006 继续适用，无新技术决定。

验证：两种目录存在/不存在/精确版本/停用/跨环境/跨业务/无读取权限，Model 历史非当前拒绝，Egress deployment 拒绝；
普通业务与 Analyst 搜索/绑定/readiness/freeze 一致；角色/插件等 wrapper 不丢版本读取；撤权/更新竞态；
真实一次性 PG、HTTP/进程重启、原修订与冻结哈希/事件不变；生产 App 浏览器绑定、未知/409/续期/身份/窄屏/键盘。
测试无 supplier IO 或秘密读取；原基线、断言和数据库校验不放宽。所有后端/Web 闸门及生成制品来源仍须通过。

验证后最小本地启用遵守现有 Execution 授权：精确制品与兼容回退、在途检查、当前权限、数据保留和健康核对。
回退停用新增入口/目录或恢复兼容包，已有版本和绑定记录保留；草稿可能重新缺依赖，不承诺旧包仍能冻结/执行新绑定。
不得恢复旧数据库快照、清理历史或退回不兼容 K00 新题组/65536 的制品。没有真实调用/PROD/全平台装配授权。

## 第一批交付检查点（2026-10-23）

K01-P/A/B/C/D/Q/R的已批准第一批范围完成；运行来源 `eed082e`，API/Web精确匹配且健康。
真实PG/重启、生产App封闭浏览器、全Web3467项、候选与兼容回退离线检查通过；原gate无新增失败。
权限/数据库校验未放宽，91张相关表启用前后摘要一致，原未提交文件保留；未新增真实供应商调用。
完整卡号、合入提交、证据层次与局限见[K01记录](K01-RESOURCE-CATALOG-20261023.md)。
业务权限策略仅有[PROPOSED设计稿](K01-BUSINESS-PERMISSION-DESIGN-20261023.md)，其余后续范围未获本批实施授权。
Human视觉、有预算真实调用及整体V1验收仍独立；第一批交付不表示整个原B04所有资源种类闭环。
