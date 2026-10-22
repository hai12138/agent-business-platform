# DEMO-18 — 业务设计器角色泳道投影

TASK: DEMO-18；STATUS: 18A 实施中，18B 待 18A 合入。
Human 2026-10-22 批准方案 A：仅前端只读投影；先于 DEMO-17 剩余卡实施；无角色节点归「平台」泳道。
基点 `release/v1` @ `f30f366`，任务分支 `codex/demo-role-lanes-20261022`。

## 原因与依据

正式稿 [B03 业务设计器 · 9:10](https://www.figma.com/design/P3nNWP4bZcvk4AezStR52E?node-id=9-10)
的「角色泳道」按角色分泳道并显示分支、条件与异常路径。F9-CONFORMANCE-AUDIT B03 记录
「workflow/role/capability/data projections not equivalent」，状态 FOUND_NOT_FIXED。
现状：真实业务没有泳道投影，回退为竖排节点列表；演示业务依赖手抄坐标 fixture，
保存 BPMN 后的投影不含泳道。

## 边界

- 输入只读已保存 `bpmn_xml` 与节点角色绑定；不写回 BPMN、不新增 laneSet，不改合同、提案、权限或后端。
- 泳道顺序：已绑定角色（首次出现序）→「待确认角色」（无角色或未确认的人工步骤）→「平台」。
  开始、网关与事件跟随相邻步骤泳道，边界事件附着宿主。角色 ID 不进入显示，未读取到名称时显示「已绑定角色」。
- 流程名称原样作为连线标签，不据此推断失败语义；只有回边与边界事件出边使用虚线
  （错误边界红色、定时边界琥珀色）。
- 无法读取为单一流程或无节点时不产生投影，调用方保留原回退显示。

## DEMO-18A

`data/bpmn-layout.ts` 导出原有的单流程读取与分层排序，供投影共用；`withBpmnDiagram` 行为不变，
原 bpmn-layout/business 测试全部保留通过。新增 `data/business-lanes.ts` 的 `projectRoleLanes`
及 9 项测试：采购样例五泳道与节点归属、跨泳道交接同列、条件标签、连线正交且不穿过其他节点、
终点落在目标边上、待确认与平台分离、全平台、角色 ID 不外露、回环虚线、定时/错误边界、
非法与多流程输入、确定性及输入不变。5 项人工变异（列推进、回边虚线、避让、未确认、ID 外露）均被测试捕获。
本卡不接入页面；隔离静态渲染对照截图保存在私有交接，不代表 Human 视觉验收。

## DEMO-18B（待办）

真实业务 `project()` 与演示保存路径接入投影；保留手抄 fixture 及原回退；原 Web 全量检查、
隔离浏览器 1448×1086 对照 B03；Human 视觉确认独立。
