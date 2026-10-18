# DEMO-6D — 工作台与策略治理中文显示

TASK：DEMO-6D；STATUS：PASS_WITH_LIMITATIONS；分支 codex/demo-dashboard-governance-zh-20261018。
基点 release/v1 @ 7b77fa3。依据 [拆卡 D](DEMO-6-ADMIN-ZH-SPLIT-20261018.md)、
[连续模式](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)和[术语表](../frontend/ZH-CN-GLOSSARY.md)。
提交及原闸门结果记私有交接。

## 来源与范围

已读 AGENTS、README、CONTEXT、PROJECT_STATUS、产品/领域/架构/权限/UI/执行/V1 DoD 基线、
交接第 4 节、开发经验；F9 D01/M03/M20/current mapping、F9-BLOCK-01 与 correction，
model-governance.v1、已批准 CR-S6-001 A1+A2+A3、S6-S7 的 S6.1 实施及模型配置闭环记录。
D01 仅以实际事实替代未定义百分比；M20 仍为结构预览。模型元数据批准不授予治理执行。
开卡前候选补充导航脚本，冻结 17 路径；保留英文负断言并增加准确中文分支。
主仓脏路径、W04、旧镜像、其他工作树、依赖链接和私有证据保持保护。

## 实施边界

工作台与治理固定文字中文化；任务六状态有限显示，原值决定颜色；最近变更状态采用既有映射。
仅 channel_fallback 的“认证 H5”显示为“认证移动端”，option 显式保留原值。
策略六域存储选项、原字段/请求/修订/用户内容、非生效草稿、当前权限、CAS 和审计不变。
真实工作台仍按授权窗口展示；任务归属、已完成排除、分页、未知统计、会话隔离和脱敏错误保持。
没有修改契约、依赖、权限、布局/CSS、路由或新增动作，也没有执行真实模型/治理操作。

## 验证与限制

定向回归先 17 项失败，实施后 62 项通过；原断言保留。
全 Web eslint、tsc、Vitest（173 文件 / 2618 项）、build 通过；两个脚本语法、baseline/diff 通过。
后端当前导入已核对；ruff 9 条和 mypy 53 条完整输出前后相同。
三 UI 的 37 个条件、178 处受保护属性及 4 个服务调用一致；新增 option 原 value 和任务
Status 到相同颜色 Badge 的末端转换单独复核。完整差异由执行者复核。
没有新来源冲突。未运行浏览器、服务、登录或真实集成，未取得 Human 视觉验收；现有构建体积提示保留。
NEXT READY：原闸门 PASS 合入后 DEMO-6E；连续到 DEMO-10 合入后停止。
