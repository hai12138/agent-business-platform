# DEMO-8 工作台底部滚动修复

TASK: DEMO-8。STATUS: FAIL（代码检查通过；浏览器滚动验证待临时静态服务授权，尚未完成验收）。
基点：release/v1 `72b8302`；任务分支：`codex/demo-dashboard-scroll-20261018`。

## 依据和范围

Human提供了/dashboard截图并报告底部内容截断、整页无法继续向下滚动。
执行依据为[DEMO-PREP](DEMO-PREP-20261020.md)的DEMO-8、[自动队列](RELEASE-V1-AUTOPILOT.md)、
[UI基线](../baseline/UI_BASELINE.md)、[冻结规则](../baseline/FROZEN_UI_RULES.md)和
[D01映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md#10-工作台)。
遵循P0>P1>P2>P3>P4>P5；保护现有工作，不修改Figma、导航、产品规则或数据语义。

## 原因及改动

底部三张卡原来固定190px高，并把超出的内容放进各自的滚动区。
真实页的说明、空状态图标、标题与正文总高度超过该固定高度；整页的滚动高度只计入190px卡片，
因此整页滚到底仍不能显示卡片内部的全部文字。

仅调整dashboard.css的底部卡片规则：保留190px最小高度，内容较多时自然增高并随整页滚动。
三列结构、移动端单列断点、主区域462px、顶部导航及待办列表自身的滚动保持不变。
没有修改全局body高度/滚动，也没有删除其它页面的底栏样式。

## 验证方法和证据边界

新增离线fixture生成器使用真实AppShell和RealDashboardView、当前CSS及虚构数据，覆盖空状态、
三条较长需求、读取拒绝和读取失败。SSR不执行组件effects，不读取.env或启动Vite监听；生成HTML
内嵌样式与图片，CSP禁止脚本、网络连接和表单提交，不需要登录或真实API。

生成命令：`node tools/frontend-demo8-fixtures.mjs before`（修复前）或`after`（修复后）。
输出为忽略目录`.local/demo8-layout/<label>/`；只读静态服务须绑定独立loopback端口，验证后停止。
在1728×1000、1440×900、1280×720、390×844下检查卡片正文边界、文档滚动范围，实际使用滚轮和
键盘到达最后一段文字，截取视口截图；不能用fullPage截图代替“能够滚到”的证据。

保留既有测试断言，完整Web lint/typecheck/2655项Vitest/build及baseline通过；正确后端import，
ruff9/mypy53前后全文一致。独立只读审查确认fixture/CSS范围与最小修复，没有阻塞发现。
修复前后HTML均已生成；浏览器拒绝file协议，沙箱拒绝loopback监听，尚未取得实际浏览器红绿证据。
已请求临时独立端口的静态服务授权；获准后再按上述尺寸实际滚动，不绕过浏览器协议限制。
具体检查点与闸门结果保存在私有DEMO-8交接，不提交生成证据。

本卡不改变正在运行的旧Web，不执行demo.sh、服务切换、续签或真实业务调用。
Human仍需在后续彩排中确认已加载新代码的真实页面；隔离布局证据不等于真实登录链路或全部H5页面验收。
仅完成DEMO-8，交接后停止，不开始其它卡。
