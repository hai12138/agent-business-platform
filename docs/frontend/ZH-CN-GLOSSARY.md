# 中文界面术语表

状态：**已批准，2026-10-16**。Human 明确回复 `批准 DEMO-0 按推荐`，采用
[DEMO-PREP §2](../tasks/DEMO-PREP-20261020.md#2-术语表demo-0需你批准) 的完整推荐表。
本表是 DEMO-1 至 DEMO-7 中文化的用语依据；批准与执行队列见
[RELEASE-V1-AUTOPILOT](../tasks/RELEASE-V1-AUTOPILOT.md)。

本表规定用户可见文字的中文写法。领域含义仍以 [CONTEXT](../../CONTEXT.md) 和
[Domain Model](../baseline/DOMAIN_MODEL.md) 为准；结构、入口和动作继续遵守
[UI Baseline](../baseline/UI_BASELINE.md) 与 [Frozen UI Rules](../baseline/FROZEN_UI_RULES.md)。

## 术语

| 英文 | 中文 | 说明 |
| --- | --- | --- |
| Agent | 智能体 | 品牌名 "Agent业务产出平台" 不改 |
| Agent Version | 智能体版本 | |
| Business | 业务 | |
| Business Instance | 业务实例 | |
| Blueprint | 业务蓝图 | |
| Published Business Capability | 已发布业务能力 | |
| Enterprise Capability | 企业能力 | |
| Capability | 能力 | |
| Query / Action（能力类型） | 查询 / 操作 | |
| Analyst | 业务分析助手 | |
| Designer | 业务设计器 | |
| Workflow | 流程 | |
| Role | 角色 | |
| Permission | 权限 | |
| Deployment | 部署 | |
| TEST / PROD | 测试环境 / 生产环境 | 界面显示中文；接口值不变 |
| Human / Human User | 人员 | |
| Platform User | 平台用户 | |
| My Work | 我的工作 | |
| Extra Knowledge | 补充知识 | |
| Record | 记录 | |
| Channel | 渠道 | |
| API Key | API 密钥 | |
| FAQ | 常见问题 | |
| Draft / Frozen / Published | 草稿 / 已冻结 / 已发布 | |

## 保留英文

保留英文的只有：品牌名、模型和厂商的产品名（如 DeepSeek）、BPMN、API、ID、版本号、错误码本身。

## 应用规则

沿用 [DEMO-PREP §3](../tasks/DEMO-PREP-20261020.md#3-任务卡) 的中文化规则：

- 修改用户可见的 JSX 文本、`placeholder`、`aria-label`、`title`、按钮、提示与状态显示映射。
  变量名、接口字段、路由、枚举值、CSS 类名和测试 id 保持原值。
- 原始错误码配中文说明，显示为“中文说明（错误码：xxx）”；没有现成说明时使用通用中文说明并保留错误码。
- 对应测试断言随显示文字同步，保留断言和匹配强度。
- Keycloak 主题按原任务边界另由 Human 决定；本表不改变该边界。

翻译继续保留领域区别：企业能力与已发布业务能力、角色与权限、人员与平台用户及服务身份、
已冻结与已发布都不能混用。已冻结本身不代表发布或执行资格；测试环境也不代表生产环境。
全局与智能体范围的“我的工作”仍投影同一组运行时任务和业务实例事实。
