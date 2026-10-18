# DEMO-6H 中文化收尾与 DEMO-9R 队列插入

日期：2026-10-18。TASK: DEMO-6H。STATUS: PASS_WITH_LIMITATIONS。
基点：release/v1 `de7692c`；任务分支：`codex/demo-zh-final-20261018`。

## 授权与范围

Human 要求连续开工到 DEMO-9R，并在 DEMO-8 前按顺序插入两张自动卡，插入随本卡提交。
本卡完成中文显示修正和数据字符串防回退；下一卡是私有脚本修复，不合入 Git、不走闸门。
不启动 DEMO-8、DEMO-11 或发布主线，不改变现有完成标记的含义。

依据：[AUTOPILOT §1A](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)、
[中文术语表](../frontend/ZH-CN-GLOSSARY.md)、[DEMO-PREP](DEMO-PREP-20261020.md)、
[执行协议](../baseline/EXECUTION_PROTOCOL.md)。开始前已读取 AGENTS、baseline README、CONTEXT、
PROJECT_STATUS、相关产品/领域/UI/Frozen/V1DoD 来源及当前代码，应用 P0 > P1 > P2 > P3 > P4 > P5。

## DEMO-6H 实施

- `data/real-requirements.ts`：仅把“知识需求需要已验证的 Human 会话”改为“知识需求需要已验证的人员会话”。
- `ui/zh-cn-regression.test.ts`：保留现有 TSX 扫描，新增递归扫描 `data/` 中非测试 `.ts` 文件的含中文字符串。
  使用已有 TypeScript AST 和 Vite raw glob；普通字符串、无插值模板及含中文模板的各静态段复用同一术语检查。
  动态表达式不执行，字符串转义按 AST 解码；注释不当作字符串，纯协议字面量不纳入含中文范围。
- 不增加任何术语、文件或文本豁免；现有精确品牌及语法明确技术标识规则保持不变。
- `data/real-requirements.test.ts`：在既有服务身份拒绝测试中增加精确中文消息匹配，保留 permission 错误码和不请求业务的断言。
- 原 TSX 四组测试保留；新增三组覆盖全部词表的混合中文负例、模板后段/转义/行号、技术文本边界和真实数据源码。
  预扫描 107 个非测试 data TS 文件，仅命中本次修复的一处 Human 文案。
- 其它生产数据文件没有扫描残留，未扩大生产修改范围。

权限判断、请求、错误码、原始枚举、动态用户内容、持久化快照、依赖、契约、页面结构和样式保持不变。

## DEMO-9R 已批准的后续卡

先读私有环境事实。仅修改私有演示脚本，保持既有运行和回退约束：

1. 控制命令 PATH 加入当前用户 Docker 所在目录，服务子进程继续使用既定干净环境。
2. 识别旧 API 的 launcher 目录工作路径和相对脚本参数；从 launcher/prepared 读取代码来源，保留启动证据核对。
   进程实际工作目录与代码来源须区分，更新 launcher 后仍能按已捕获身份停止旧进程；新启动方式保持不变。
3. 仅旧 Web 镜像目录允许其已知旧 Node 可执行文件；新启动 Web 仍使用既定本地 Node。
4. status 读取 19443 实际提供的证书到期日；过期时明确提示通过 web-release/web-rollback 使用当前证书重启。
5. Web 健康同时检查首页、Vite 客户端及源码入口；后两者必须 HTTP 200 且为 JavaScript 内容类型。
   任一失败按切换失败处理并走既有回退；不修改 Vite 的文件访问限制或依赖链接。
6. bash 语法检查后，仅在沙箱外运行一次 status；Human 已明确授权这一条只读提权命令。
   不执行其它子命令、续签、重启、切换、登录或真实模型调用。将 status 原样输出写私有交接，完成创建 done/DEMO-9R。

历史环境事实与 Human 本次 10-18 运行观测不同时，以最新观测指导兼容修复；不把磁盘证书日期冒充进程实际提供的证书。
预期 status 能识别所有运行容器、原 API 与旧 Web，并准确报告 Web 过期；过期本身不应被伪装为健康通过。

## 验证与交接边界

先新增测试、后修改显示文字：两项测试准确见红，分别定位 data 扫描残留与服务身份拒绝文案；修复后应全绿。
卡内执行相关 Vitest、完整 eslint/tsc/Vitest/build、正确后端导入和 ruff/mypy 前后比较、baseline 与 diff 检查；
原 gate 在沙箱外检查并仅在 PASS 后合入。具体测试计数、检查点和合入提交记私有交接。

本卡不证明浏览器视觉、真实集成或演示环境切换通过；原后端基线失败保持单独列示。
无未解决来源冲突。当前保护内容与其它旧工作树保持隔离；只暂存本卡五个明确文件。
本卡 PASS 合入后执行 DEMO-9R，达到指定终点即停止。
