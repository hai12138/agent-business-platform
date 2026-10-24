# CR-K01-BPP-001 — 独立业务权限策略最小闭环

状态：**APPROVED A–F；P1–P4/A0–A9/B0/B1已合入各自批准范围，最新检查点0dae46b；目标启用未完成**。
产品/权限/版本/撤权决定保持原样；剩余工作按[已批准三批收敛CR](CR-K01-BPP-CONVERGE-001-20261024.md)组织。
当前仅授权收敛文档及索引合入，不开始第一批或K02；最新进度统一见[任务索引](K01-BPP-IMPLEMENTATION-CARDS-20261023.md)。
以下起草期代码缺口、P1–P4审批和停止文字均为历史，不覆盖当前进度或重新授权；A–F规则及验收门继续有效。
原设计基点 release/v1 `8f370f7`；前置P0文档已由原gate PASS合入 `4f03ec3`。
Human原文：“批准 CR-K01-BPP-001 的 A–F 推荐方案，先完成 P1–P4，固化合同、权限和页面边界，
验证通过后按门禁合入 release/v1。保护已有未提交文件，先不开始后续实现卡和 K02。”
下述推荐值已批准为规则；历史开工边界见上述说明，目标数据库/账户/服务操作不随代码批准获得授权。
配套：[任务卡](K01-BPP-IMPLEMENTATION-CARDS-20261023.md)、[原设计](K01-BUSINESS-PERMISSION-DESIGN-20261023.md)。

## 1. 原CR起草时的规则与缺口

权威依据：[Domain](../baseline/DOMAIN_MODEL.md)的 Business Permission Policy/Runtime Permission、
[Access](../baseline/ACCESS_CONTROL_BASELINE.md)的当前事实/默认拒绝/数据范围、
[Architecture](../baseline/ARCHITECTURE_BASELINE.md)的版本冻结/运行授权/事务，及 ADR
[0004](../adr/0004-authorization.md)、[0005](../adr/0005-postgresql-ownership.md)、
[0006](../adr/0006-versioning-and-dependency-snapshot.md)、[0007](../adr/0007-business-capability-contract.md)。
[Product](../baseline/PRODUCT_BASELINE.md)规定动态业务不是采购模板；Agent Builder不编辑业务权限。
[Blueprint v4](../../contracts/business-modeling.v4.md)区分内嵌授权要求与旧精确策略引用。
[publication v1](../../contracts/business-publication.v1.md)当前明确只支持显式v4要求；
[dispatch admission](../../contracts/runtime-dispatch-admission.v1.md)已要求入队与副作用前重新核验。
现有 `business/readiness.py` 能发现策略引用，但无本类权威目录；只补搜索不能闭合发布/运行链路。
本CR的独立定义来源及消费边界已获批；按P1–P4同步权威文档，当前代码仍未实现该扩展。

## 2. 已批准决定与推荐值

| 决定 | 推荐批准的精确边界 |
| --- | --- |
| A 范围 | Business所属独立策略定义；首批TEST、当前Human、已有Query/Action及S3动作；无新引擎 |
| B 管理 | 按Business显式授予独立read/create/update/disable/enable；不由业务创建权或超级管理员名称推导 |
| C 版本 | 稳定ID+不可变正整数定义版本；新绑定限当前有效版，已有冻结引用可读取精确旧版；无自动升级 |
| D 撤权 | 入口、入队及副作用前取当前权威；按同一安全事务排序；在途效果不承诺撤回，未知不重发 |
| E 最小页面 | 原B03依赖区内受权管理弹窗与显式选版/提案确认；不新增全局策略中心或Agent编辑权限 |
| F 兼容/验收 | additive存储、原数据不迁移；覆盖下述采购示例及负例；实际迁移/授予账户权限/启用另过操作门 |

替代方案：仅使用现有v4要求可继续已有路径，但旧策略引用仍缺依赖；直接复用实时授权行不采用，
因为授权要求精确Frozen版本而建模尚未冻结，且实时撤权不能重写冻结定义。A–F已成套批准。
文档合入、客观门禁通过、方案批准、实施开工、目标环境操作是不同授权，不相互替代。

## 3. 首批定义、适用位置与明确排除

每个定义版本只表达一个操作的约束：`business_capability/query` 或 `business_capability/action`，
1..100个唯一现有Business Role精确引用、一个现有V1 Data Scope及其规范资源列表；无授予用户或allow/deny字段。
Action另有 `workflow_operation`：start或批准时现有 `TaskActionName` 封闭集合；新增动作不能自动继承本CR。
映射限现有 instances/instance/task/start/task_action，任务映射须精确指向已建模节点/动作；不接受任意SQL/脚本。
组织/本人范围只能用原服务提供的真实事实；集合缺所有权事实时不能用self_owned“查出所有人的记录”。
首批接到v4/v5 capability的既有 `authorization` 精确引用分支；与内嵌 `authorization_requirement` 恰有其一。
v1–v3未迁移、其运行资格不因本CR自动开放。定义不复制成内嵌requirement，不替换或修改任何旧引用含义。
同一Business内可复用策略；多个独立capability分别绑定，不允许跨Business借用策略。
`requirements`中的策略绑定可做元数据依赖，但不会自动填充capability.authorization或自动授予动作。
顶层permission_policies与WorkflowNode.permission_policy的通用运行规则不是首批消费位置：不得仅因“找到ID”
就宣布其可执行；新创作只开放上述capability分支，其他消费位置维持关闭，并在测试就绪/发布时明确阻断。
金额门槛、流程条件、字段阶段必填仍属原业务规则/运行定义；不带入K02，不修改现有S3字段规则。
无PROD、Service策略管理/代办人工任务、任意条件语言、角色创建、真实供应商调用、全局模板或K05装配改造。

## 4. 管理权限与运行权限分开

建议新增有限Platform控制面资源 `business_policy_management`，动作read/create/update/disable/enable；
授权目标是已存在Business的稳定ID（该业务的策略管理集合），不是尚不存在的策略ID或未来Frozen版本ID。
首批此资源的授予范围限explicit_resources，列出获准管理的Business ID；策略详情从服务端反查所属Business，
再核对URL父业务与授权目标一致。错误父业务、跨业务、缺身份和Service一律拒绝。
复用中央权限服务，不改S1现有Business-domain必须指定Business/Version的校验；不造临时Frozen UUID。
列表/详情需独立read及原business_definition/read；创建/修订/启停还需对应独立动作与原business_definition/update。
原业务read/update本身不包含新动作。新动作不追加到ADMIN_ACTIONS/bootstrap或旧菜单/开发模式的自动许可集合。
这五项独立动作也不继承installation_admin/access的通用许可；这是对原安装管理及开发模式规则的有限例外，其他资源不变。
初始无任何账户获得新权限；由现有已授权安全管理员显式配置该有限动作，实际账户授予不在代码批准内。
定义角色依赖另查现有Role读取权限/当前资格；绑定走原bind或capability提案propose/confirm，不能绕过Human确认。
管理同一业务所有策略是首批粒度；单策略委派、Service管理和新的管理员保全规则不在本批。
运行用户不需要策略管理read：可信服务读取固定定义并检查当前状态；不能要求员工取得控制面权限才能办业务。
运行最终许可=当前有效身份+精确Business/Version live grant+当前角色分配+固定定义范围+原S3/S4判断。
实际任务参与关系、可用动作、数据范围、机器授权与出域检查照旧；管理策略、绑定、冻结均不生成执行grant。

## 5. 版本、启停和引用完整性

建议稳定头记录保存ID、Business ID、当前定义版本、enabled与独立etag；定义版本不可变且唯一。
创建提交规范定义v1，默认disabled；独立enable才进入候选。update产生新版本并推进头etag，保持启停状态，
不影响冻结引用的旧定义内容；启用状态的策略修订后，新草稿只能显式选当前版，不自动改旧草稿绑定。
搜索/新绑定/当前草稿就绪/冻结需当前版、enabled、当前目标read及角色依赖有效；旧草稿需重选并确认才升级。
冻结固定策略ID/定义版、该版角色等传递依赖与原hash；禁止借“头版本变了”重算旧快照或让历史绑定随之漂移。
运行读取冻结的精确旧版及当前enabled、角色/分配和live grant；仅发布新定义版不使旧运行实例自动换规则。
disable针对稳定策略ID，阻止所有版本的后续准入；enable恢复该ID的当前可用性，可能重新允许旧版本继续检查，
必须显示受影响的冻结/发布引用并显式确认，但绝不重放已失败/未知命令。无硬删除、无旧版就地修改。
写入要求expected_etag及actor-bound幂等键；同键同请求返回原回执仍须当前授权，变更请求内容拒绝。
并发失败不产生半份定义、审计、事件；未知响应只能查回执/读当前状态核对，不自动换键重发。

## 6. 撤权生效点与在途命令

撤权包括定义disable、live grant撤销/新增DENY、角色/分配或主体失效；角色/组织事实沿用既有规则。
下表是已批准的设计/验收保证，尚未实现；不能用“界面按钮消失”替代，也不承诺跨外部系统原子回滚。

| 时点 | 必须发生的事 |
| --- | --- |
| 读取/创建/修订/绑定/冻结入口 | 每次取当前授权及定义状态；拒绝不得部分修改业务或策略 |
| Query读取 | 在原共享安全事务内核验后读取；撤权若先提交则拒绝，已合法读出的数据不能追回 |
| 确认并入队 | 原事务原子写intent、S3命令、admission绑定和Outbox；此时通过不保证稍后执行仍有权 |
| pending转dispatching | 用原已存主体/业务/版本/映射重新核验；不能接受客户端角色或只信入队快照 |
| 副作用前最终检查 | 复用现有安全锁/事务，定义启停与授权变更参与相同排序；未获许可不得调用引擎 |
| 撤权先取得锁并提交 | 后续最终检查拒绝，已排队命令按原拒绝回执终结，不新增自动重试 |
| 执行先取得锁并通过最终检查 | 该次调用可完成；撤权等待原临界区结束，生效时间按实际提交记录，不按点击时间宣称 |
| 请求已发出/超时/进程崩溃 | 保留dispatching/unknown及幂等关联；观察/对账不重复副作用，不将未知记成失败可重试 |
| 恢复/后续节点 | 每个新动作重新核验；仅记录已发生效果与“新执行动作”分开，后者仍须当前许可 |

不可更改原dispatching先持久化、单次发出及只读恢复规则；不在入队事务里发远程请求。
定义修订/启停与现有安全状态锁按固定顺序进入；没有原锁覆盖的授权变化路径必须先补审查与并发测试，不能省略。
审计需保留主体、业务/版本、策略ID/定义版/头etag、当时权限版本、命令/trace与拒绝码；不在公共错误泄露策略正文。
恢复时不得让未安装新解析/准入组件的worker处理新策略引用，默认拒绝；旧无关命令保持原行为。

## 7. 具体路径：采购申请→审批→查询（虚构，验收示例）

此例用于定向回归，不替代[V1 DoD](../baseline/V1_DOD.md)要求由Human提供的真实业务和第三陌生业务。
验收前按现有角色机制在一次性环境准备“申请人”“审批人”；甲/乙/丙均为虚构Human，不在产品中写死名称或身份。
业务P采用现有平台自有字段和一个明确审批节点；不涉及外部采购系统、金额路由、通知或阶段必填扩展。

| 步骤 | 操作与可核验证据 |
| --- | --- |
| 1 准备 | 有P范围管理权的人员创建并显式启用三份定义：申请人/start/all、审批人/approve/self_owned、申请人/query/self_owned；all仍受精确业务/版本/能力限制 |
| 2 建模 | 人工确认动态建模提案；三个capability分别映射start、该审批节点task_action/approve、instance Query，并引用对应定义精确版本；审批节点和参与者按原S3确认 |
| 3 冻结 | 复用原capability提案确认流程；当前策略/角色/引用检查通过后冻结V1；每个定义/角色版本与hash可读回；缺任一策略拒绝冻结 |
| 4 实际授权 | 安全管理员在一次性环境显式配置V1的capability grant及独立S3发起/任务/读取权限；先证明“只有定义没有grant”拒绝，再授予；不自动给建模者执行权 |
| 5 TEST闭环 | 依原候选测试边界，甲明确确认start一次，产生真实引擎实例和乙的任务；乙作为唯一当前原参与者明确approve一次，原命令成功且结果可观察；甲查本人该实例 |
| 6 发布/Agent消费 | 匹配的成功证据经独立授权记录/发布；复用已有Agent入口/确认/运行消费测试验证策略分支，不新调用模型；合成意图须如实标记，不能当真实供应商验收 |
| 7 越权 | 丙即使能看到页面也不能发起/审批/读甲的实例；有grant却角色/范围不符也拒绝；策略管理员不自动能审批；不返回其他人行数据 |
| 8 撤权竞态 | 另建虚构实例，乙审批已入队但未最终准入时撤销grant或disable策略：引擎调用0次、拒绝回执1份；反向锁顺序验证已准入调用最多1次并保留结果 |
| 9 未知/版本 | 注入超时后仅对账不重发；创建策略v2后V1仍固定v1，甲乙的新草稿需明确重选；数据库/进程重启后引用/回执/hash一致 |

乙的self_owned取当前原任务参与者事实，不取申请人/会话owner；多人或未知owner时拒绝该范围。
Flowable真实一次性TEST验收与合成Provider/browser证据分开；引擎不可用则标缺口，不能把完整执行链记PASS。
只做策略目录仍会停在步骤4–6；只保留现有v4要求可继续旧链，但本例独立策略引用的冻结/发布链仍不成立。

## 8. 合同、存储、页面与交付影响

P2已固化[管理合同](../../contracts/business-permission-policy.v1.md)：闭合DTO、父业务、分页、精确版读回、etag/幂等回执。
合同API位于 `/v1/businesses/{business_id}/permission-policies`，GET列表/详情/版本/影响/回执，POST创建/修订/enable/disable。
合同尚未实现；不接受actor/role/current事实字段，不暴露原始S1策略编辑或任意JSON授权。
存储归平台新owned schema `platform_business_policy`：头、不可变版本、角色依赖、命令回执、审计/Outbox；
增加Business归属/版本唯一/引用完整性/禁止历史更新删除守卫。迁移编号按当时发布线分配，不改旧迁移或弱化原守卫。
全链路包含创建/修订与audit/Outbox同事务、已批准Outbox投递去重，不新增自动订阅/外部通知。
只请求现有B03依赖区域的局部P0例外：管理列表、只读版本详情、创建/修订表单、启停影响确认、capability选版提案。
管理表单必须区别“保存策略定义”“启用”“提交绑定提案”“确认提案”；未知保持写锁，409重读，同身份续期保留输入。
新kind需求绑定与capability引用显示清楚，不能把“绑定了需求”显示为“执行权限已配置”。
不新增导航/Figma写入/全局Policy Center，不改Agent Builder，真实执行授权编辑仍走现有独立边界。
批准后同步Domain/Access/Architecture/UI/FrozenUI、相关business-modeling/publication/dispatch/Agent消费合同与B03映射；
ADR0004/5/6/7继续适用；无新依赖/引擎，无技术ADR伪造。若发现需要新schema_version或新机器动作，另提修订。

## 9. 验证、启用、回退与审批边界

必验：默认enforced管理/执行矩阵、跨业务/角色域/环境/旧版/缺事实拒绝；真实PG约束与两种撤权锁顺序；
入队/最终准入/超时/重启单次性；新旧定义/绑定/发布hash；v4内嵌分支、K00/K01既有功能与原门禁无新增失败。
需有真实自有PG和Flowable隔离实例证据、生产App浏览器/窄屏/键盘/未知回执；自动化不代替Human视觉。
默认不启用，先完成迁移与writer/reader/worker兼容检查；操作卡须列目标、备份、在途、精确制品和回退方案。
目标库迁移、给真实账户新增grant、服务启用分别需明确授权；一次性测试中的合成授权不等于实际账户授权。
一旦有新策略/绑定落地，不可用当前K01旧包作运行回退：它不能执行新引用。须准备兼容reader/guard回退包，
关闭新创作并暂停受影响的新执行，保留旧记录/审计/回执；不删除schema、不恢复旧库、不把引用改成v4要求。
审批记录：Human已批准A–F，仅授权P1–P4文档、验证及原门禁合入；不授予NEEDS_DECISION自审/--confirm例外。
P1经独立审查及Human确认，原gate合入 `080ac7c`；Human授权继续P2–P4，验证且独立审查通过后按原gate合入。
P2 `da555b0` 独立复审通过后原gate合入 `1df915b`；P3 `9eb8c83` 独立审查通过后原gate合入 `7b642a0`。
P4已固化UI/FrozenUI/B03映射及文档状态；本卡合入须原门禁及独立审查明确放行，以实际merge记录为准。
P1–P4均为规则/合同/页面边界文档，不是新增策略功能实现或启用；A0及后续/目标操作未开工，不开始K02。
