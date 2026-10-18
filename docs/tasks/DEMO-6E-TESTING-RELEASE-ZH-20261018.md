# DEMO-6E — 测试与发布部署中文显示

TASK：DEMO-6E；STATUS：PASS_WITH_LIMITATIONS；分支 codex/demo-testing-release-zh-20261018。
基点 release/v1 @ 3dff207。依据 [拆卡 E](DEMO-6-ADMIN-ZH-SPLIT-20261018.md)、
[连续模式](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)及[术语表](../frontend/ZH-CN-GLOSSARY.md)。
提交与原闸门结果记私有交接。

## 来源与范围

已读 AGENTS、README、CONTEXT、PROJECT_STATUS、产品/领域/架构/权限/UI/执行/V1 DoD 基线、
交接第 4 节与开发经验；F9 T01–T06/P01–P17、current map/final acceptance；
S7-release-channel-design、S6-S7 记录、agent-runtime-test.v1、workflow-runtime.v1、
notification-channel.v1、model-governance.v1。S7 设计仍待契约决定，不能据预览实现真实生产发布。
冻结 29 路径，实际改动 25；其他候选只读回归。主仓既有脏路径、W04、旧镜像、其他工作树、
依赖链接和私有证据保持保护。

## 实施规则

七个测试/发布界面固定说明采用中文，环境、渠道、依赖分类、测试步骤/结果、模型用途/位置
和结构状态做有限末端映射。未知值与原型属性名原样；错误仅解释完整纯码并留码。
三组环境和一组权限结果选项显式保存原 value；原色调使用原状态或原判断。
上传/用户名称、输入/预期/实际结果、业务状态、ID、版本、JSON、权限键和自动部署名称不变。
快照 capture/read 逐字保持，比较摘要只投影显示状态；不可变分类、模型策略 JSON 与比较判断不变。
测试步骤 name/result、模拟环境存储值保留；新执行的固定诊断和说明改中文，既有证据不重写。
确认、独立 release.publish、同版本回归/关键失败、CAS、原子确认回执、旧实例与当前路由边界保持；
不推断预算上限、统计分母或生产就绪。operations 的任务办理与补录段逐字保持。
没有修改契约、权限、依赖、布局/CSS、路由或新增操作；没有实施 S7 的真实发布方案。

## 验证与限制

新增 helper 在缺少模块时失败；数据 7 项、UI 6 项预期失败，实施后定向 60 项通过。
测试夹具补齐 effect 捕获、采用现存渠道及去除无用赋值；旧断言保留，中文错误断言精确同步。
全 Web eslint、tsc、Vitest（175 文件 / 2634 项）、build 通过；4 个浏览器脚本语法、baseline/diff 通过。
后端当前导入已核实；ruff 9 条、mypy 53 条完整前后输出相同。
七 UI 与七数据文件的 409 个条件、313 处受保护属性、19 个调用一致；四组显式选项原值、
只读显示值和相同颜色的结构状态末端转换单独复核。完整差异由执行者复核，无来源冲突。
未运行浏览器、服务、登录、模型或真实发布，不代表 Human 视觉或真实集成验收。
frontend-qa 的旧测试/晋级流程与现有入口不一致，只做语法回归，未恢复历史入口；现有构建体积提示保留。
NEXT READY：原闸门 PASS 合入后 DEMO-6F；到 DEMO-10 合入后停止。
