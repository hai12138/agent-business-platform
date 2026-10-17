# DEMO-6A — 目录、资料与身份中文显示

TASK：DEMO-6A；STATUS：PASS_WITH_LIMITATIONS；分支 codex/demo-security-identity-zh-20261018。
基点 release/v1 @ b244d77。依据 [拆卡 A](DEMO-6-ADMIN-ZH-SPLIT-20261018.md)、
[连续模式](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)、[术语表](../frontend/ZH-CN-GLOSSARY.md)。

## 来源与范围

已读 AGENTS/基线 README/CONTEXT/PROJECT_STATUS、Product/Domain/Architecture/Access Control/UI/
Frozen UI/Execution/V1 DoD，交接第 4 节、开发经验与 Figma O01/O05/O06/O08/O11 映射；
access-control.v1、S1-01/S1-02、S6-security-directory-read/ui/authorized-pagination、
S6-security-metadata-revisions/ui、CR-S6-HUMAN-PROFILE-001 的后续授权说明。
授权结果分页取代历史稀疏源窗口；独立人员资料接口已实现，旧提案不推翻后续授权。

冻结 21 个候选路径，包含五个 UI、三个数据文件、共享显示 helper 与七个测试、
四个关联浏览器脚本及本记录。已有中文且无定位依赖的候选只回归，不制造修改。
主仓既有未跟踪、W04、旧 Web 镜像、其他工作树及依赖链接保留，私有证据不提交。

## 实施边界

真实目录/资料和预览身份说明采用人员、平台用户、身份绑定、身份提供方等中文；
状态回执与选项仅显示翻译，原请求值/ID/issuer/subject/code/任意姓名保持。
成员关系类型 membership_type 是开放字符串，employee 等原值保留。
admin-display 使用有限表与 own-property 未知回退；颜色保持原 Status 的计算链。
纯错误码（包括预览原有 String(Error/DataError) 的完整纯码形式）补中文说明并保留原码；
任意原错误句不改写。资料编辑 message(reason) 的丢弃正文与隐私掩码原样保留。

数据层仅替换三条身份诊断，导入与角色段留后卡。原授权结果分页、父子独立读取、
bodyless 人员创建、资料 read/update、无资料不影响身份、CAS、当前会话、单飞与未知结果锁均保持。
预览 API 操作值、JSON 和各请求参数保持；未新增 API 接线或权限。
脚本仅同步精确中文定位，selectOption/inputValue/请求断言仍用原值。

## 验证与限制

新增显示/原值与错误边界回归先失败后通过；保留原授权、CAS、隐私、未知锁和原断言。
整卡 eslint、tsc、Vitest（170 文件 / 2548 项）、Vite build、四脚本语法与 baseline/diff 通过。
后端正确 PYTHONPATH 导入当前树，ruff 9 条和 mypy 53 条完整前后输出一致。
独立交叉审查通过；五 UI 的 160 个条件、347 处受保护属性、38 个数据/API 调用一致，
局部状态显示 wrapper 单独复核。首次本地 lint 的新增测试 prefer-const 已修复，完整重跑通过。
原闸门结果和提交写入私有交接。

未启动服务、真实 API、浏览器或模型调用，未登录或部署；不代表 Human 视觉/真实集成验收。
frontend-qa 的旧 API/成员入口与 API-only 说明存在历史漂移，ApiOperations 当前无装配调用点；
只同步文字，不为历史脚本恢复入口或改变产品。脚本语法通过不代表浏览器通过。
没有契约、基线、权限、依赖、迁移、Figma、布局/CSS、路由或 test id 改动。无来源冲突。
NEXT READY：原闸门 PASS 合入后 DEMO-6B，持续到 DEMO-10 合入后停止。
