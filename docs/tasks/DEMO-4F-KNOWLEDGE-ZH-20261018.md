# DEMO-4F — 知识与内容中文化

TASK：DEMO-4F；STATUS：PASS_WITH_LIMITATIONS。
分支：`codex/demo-knowledge-zh-20261018`；基点：`release/v1` @ `892aaa7`。
依据：[连续模式](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md)、
[DEMO-4F 拆卡](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4f-知识与内容)、[术语表](../frontend/ZH-CN-GLOSSARY.md)。
Human 已授权连续至 DEMO-10 与必要本地 Git 提权。

## 来源、范围与规则

按 AGENTS 来源顺序沿用已读未变的 canonical README、CONTEXT、PROJECT_STATUS、
Product/Domain/UI/Frozen UI/Execution/V1 DoD、执行交接和开发经验。
本卡读取 content-lifecycle.v1、content-processing.v1、content-processing-http.v1、knowledge-engine.v1，
CR-S6-002 顶部 override、S6-content-platform-wiring、S6-content-processing-http-20261010、
Dependency Baseline 与 Figma 知识页映射。编辑前冻结 20 个精确路径，保护主 checkout、W04、旧 Web 镜像、其他工作树和依赖链接。

知识/来源/检索预览与真实内容页只改固定说明和末端状态/错误显示。FAQ 选项继续提交 FAQ，
来源类型继续提交 faq；用户名称、内容换行、URL、查询、MIME、版本、摘要、来源身份和修订不变。
六种内容回执操作仅映射显示，原操作、幂等键、存储关联、授权和恢复策略保持。
处理回执七态原含义、单飞、身份/目标隔离、未知命令锁与原生弹窗锁保持。
知识需求仍由业务分析产生；来源关联、索引或命中不代表验证、发布或运行资格。
RAGFlow 未准入，真实解析、向量化、检索和发布继续禁用；不恢复已暂停的本地引擎。
catalog-config 仅知识/需求，resources 仅知识说明。无契约、基线、迁移、依赖、权限、Figma、
CSS、布局、路由、测试 ID、入口或动作变更。

## 验证与交接

目标回归先红后绿；全量 Web ESLint、tsc、Vitest（158 文件、2418 测试）和 Vite build 通过。
四份脚本语法、baseline validator、diff 检查通过；正确 PYTHONPATH 导入当前工作树，
ruff 既有 9 条、mypy 既有 53 条，前后完整输出逐字一致。独立审查通过；
问题/答案标签重叠已改为精确问题框定位。浏览器脚本仅同步术语和回执显示；frontend-qa 旧来源流程、S6 脚本的旧“草稿修订”
定位均为既有漂移，未顺带修改，未声称实际浏览器通过。
无真实浏览器、人工视觉或真实集成验证；无部署、服务操作、登录、秘密读取或真实模型/引擎调用。
无来源冲突。NEXT READY：原闸门 PASS 合入后，执行 DEMO-5 拆卡文档，按连续授权推进至 DEMO-10。
提交、原闸门完整 pytest 与合入结果见私有交接记录；构建有既有大包提示。
