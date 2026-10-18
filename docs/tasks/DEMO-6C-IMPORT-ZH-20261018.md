# DEMO-6C — 导入预览与诊断中文显示

TASK：DEMO-6C；STATUS：PASS_WITH_LIMITATIONS；分支 codex/demo-import-zh-20261018。
基点 release/v1 @ da89ede。依据 [拆卡 C](DEMO-6-ADMIN-ZH-SPLIT-20261018.md)、
[连续模式](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)和[术语表](../frontend/ZH-CN-GLOSSARY.md)。
提交与原闸门结果记私有交接。

## 来源与范围

已读 AGENTS、基线 README、CONTEXT、PROJECT_STATUS、Product/Domain/Architecture/Access/UI/
Frozen UI/Execution/V1 DoD、交接第 4 节、开发经验；Figma O03/O16/O19/current map、
W07-a、CR-W07-IMPORT-001、S1-01/02 与 access-control/role-catalog 契约。
真实导入 CR 仍未批准；本卡不实施真实导入。
冻结 18 路径，实际改动 15；import-closure 与两个浏览器脚本只读回归。
主仓既有脏路径、W04、旧镜像、其他工作树、依赖链接及私有证据保持保护。

## 显示与事实边界

三种导入界面的固定说明采用中文。用户/组织差异字段按上下文有限映射；角色导入仅映射
合法 enabled/disabled，非法生命周期原样显示。原型属性名与未知值原样回退。
字段权威诊断只翻译字段标签，before/after/authority/source 保持原文；纯错误码在显示
末端增加中文解释并保留码，任意错误句保持。文件名、上传表头、CSV 字段、角色内容、
请求状态、稳定 ID、修订、确认、role.manage、部分有效行与原子写入不变。
未改变契约、权限、依赖、布局/CSS、路由、测试标识或新增操作。

## 验证与限制

helper 6 项失败后 21 项通过；数据诊断两组共 14 项预期失败后 29 项通过；
UI 4 项预期失败后 5 项通过。UI 测试修正模拟主体的原授权元数据与四列 CSV 精确表头，
并断言确认后按钮可用；未改变生产授权条件。
整卡 eslint、tsc、Vitest（172 文件 / 2605 项）、build、两脚本语法、baseline/diff 通过。
当前后端导入路径确认；ruff 9 条、mypy 53 条完整输出前后一致。
三 UI 的 25 个条件、94 处受保护属性、10 个导入调用与基点一致；完整差异由执行者复核。
并行助手受额度限制，剩余实现与复核由执行者接手，无独立审查完成声明。
未发现来源冲突。没有运行浏览器、服务、登录、真实 API 或模型；不代表视觉或真实集成验收。
历史 XLSX 脚本对象断言未含 lineNumbers/rowErrors，保留并记录，不在文字卡改变旧流程。
NEXT READY：原闸门 PASS 合入后 DEMO-6D；到 DEMO-10 合入后停止。
