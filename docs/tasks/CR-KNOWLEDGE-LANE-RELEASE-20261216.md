# CR-KNOWLEDGE-LANE-RELEASE：终止或结果未知的知识处理释放知识引擎通道（变更请求，已批准）

依据：用户 2026-12-16 关于终止处理的决定：“终止就不再处理了”；以及同日报告“上传文档一直处理中，进度百分比一直没有显示”。
Human-approved 2026-12-16。本文只写相对路径。

## 问题

- 知识引擎只有一条处理通道（每个引擎同一时刻只有一个 running/waiting_engine/unknown 命令）。
  `content/execution_worker.py::NormalKnowledgeWorker.tick` 把 `unknown` 命令视为占用通道，直到显式核对；界面没有核对入口。
- 一条嵌入结果未知（`embedding_outcome_unknown`）的命令因此永久占住通道，之后所有上传都停在 `queued`。
- 原“终止”只把自动处理记录标为失败，不释放命令，无法解开通道。

## 变更

- **放弃记录（迁移 0165）**：不可变表 `platform_content.abandoned_knowledge_command`。`command_guard` 以锚定替换的方式放行一种情况：
  已记录为放弃的命令，即使存在未决的派发，也可以转为 `failed`。其他命令的保护不变；派发事实与用量记录不改动。
  Python `execution_repository.transition` 采用相同的豁免。down 迁移恢复原保护。
- **仅限自动处理拥有的命令**：`content/autopilot.py::KnowledgeAutopilot._release` 先记录放弃，再以原因代码标为失败。
  - 终止：同时释放该次处理的命令（`stopped_by_user`）。
  - 结果未知：自动处理记录标为失败（沿用命令的诊断代码），并释放命令。
  - 已失败或已终止的处理，其仍未结束的命令（queued/running/waiting_engine/unknown）一律释放，永不再执行。
  - 新的处理替换失败的处理时，先释放旧命令。
- **界面**：`queued` 显示“排队中”，通道被其他文档占用时显示“等待前一个文档处理完成”；百分比仅在引擎报告时显示；
  `embedding_outcome_unknown` 显示“向量化结果未确认（模型服务超时或连接中断），请点“重新处理””。
- 手动与实时路径语义不变。

## 已知限制

- 被释放的命令在引擎侧可能仍会完成，其结果永不发布。
