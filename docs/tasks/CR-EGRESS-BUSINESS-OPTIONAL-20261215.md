# CR-EGRESS-BUSINESS-OPTIONAL：业务分析的外发决定以平台规则为底，业务规则存在时才进一步收紧（变更请求，已批准）

依据：用户 2026-12-15：同一业务换用第二个模型（例如先用本地模型、再选 DeepSeek）被拒绝，日志为 `provider_egress_denied`。原因见下。
用户回复“确认”，同意按“低层级只能收紧；没有业务规则就继承平台规则”处理。本文只写相对路径。

## 1. 原因（已核实）

- `capability/egress.py::decide_analyst_egress` 要求平台与业务两个层级各有一条放行规则，并且**每一条**适用规则都必须覆盖目标地址与分类。
- `tools/local_runtime/egress_approval.py::selected` 在每次显式调用时为“当前模型的目的地 × 当前业务”写一条自动规则
  （id = `uuid5(NAMESPACE_URL, "s6-dsh-core:<目的地>:<业务>")`，只放行公开数据、只含这一个目的地）。第二个模型的目的地不在第一条规则里，于是被拒绝；
  另外 `selected` 还会因这条规则的修订号变化（有人在界面或接口里保存过）而直接拒绝。
- 这与基线“Lower scopes may only tighten”（`docs/baseline/ARCHITECTURE_BASELINE.md` 数据外发一节）不符：业务规则缺失本应继承平台规则，而不是“缺失即拒绝”。

## 2. 变更

1. `decide_analyst_egress(..., business_optional=True)`（业务分析调用使用）：平台放行规则仍为必须；业务范围的规则只在存在时适用，仍然逐条收紧，
   显式拒绝仍然优先。去掉的只是“业务范围必须有放行规则”这一条。其他调用方（智能体会话字段外发等）不传该参数，行为不变。
2. 自动生成的业务规则不再算规则：只忽略同时满足 id 等于上述派生值、修订号 1、范围业务、TEST、放行、启用、分类仅 `Public`、目的地仅这一个 的规则
   （`is_auto_business_policy`）。被编辑过的（修订号大于 1 或内容有变）视为用户自己的规则，继续适用。忽略发生在 `decide_analyst_egress` 内部这一处，
   预检、运行和所有分析路径共用。不做数据迁移，也不删除已有规则。
3. `egress_approval.selected` 保留“必须是人、且对该业务有 propose 授权、所选模型允许业务分析”的检查，不再自动创建业务规则，
   也去掉随修订号变化的 `business_policy_changed` 拒绝。
4. 运行期与部署期的外发决定（`decide`、`decide_test`）不变；平台规则必须存在这一点不变。

5. **数据库守卫（迁移 0161）**：`platform_provider_execution.source_guard()` 在写入业务分析调用凭据（claim）时同样要求业务范围必须有放行规则，
   并逐条核对适用规则；只改应用层会在写入时被数据库拒绝。0161 改写现网函数：业务分析调用只要求平台放行规则；业务规则存在时仍逐条收紧；
   未被改动的自动规则同样被忽略（`is_auto_business_policy`，id 的 uuid5 在 SQL 里用纯 SQL 的 SHA-1 计算，不依赖扩展）。
   凭据里的 `egress_revisions` 证据与适用规则集合必须一致，应用层与守卫使用同一排除规则。下行迁移还原两处改动并删除三个函数。

## 3. 与基线的关系

`docs/baseline/ARCHITECTURE_BASELINE.md` 中“Business egress still gate every new call”仍然成立：业务外发规则**存在时**依旧对每次新调用生效（只能收紧、拒绝优先）；
本变更只是不再把“没有业务规则”当成拒绝。基线文本无需修改。

## 4. 验证

`apps/api/tests/test_analyst_egress_optional.py`（无业务规则经平台放行；显式业务规则收紧；拒绝优先；mimo 的自动规则不再挡 DeepSeek；
编辑过的自动规则继续适用；其他 id 的规则不会被当成自动规则；其他调用方仍要求业务规则）、`tools/local_runtime/test_egress_approval.py`（`selected` 不再写规则、仍检查人与授权）、`apps/api/tests/test_auto_business_policy_sql.py`（SQL 的 SHA-1 / uuid5 与 Python 一致，SQL 与 Python 对“自动规则”的判断一致）。迁移链在全新数据库上完整应用通过（176 步）。
