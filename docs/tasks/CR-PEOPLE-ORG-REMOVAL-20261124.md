# CR-PEOPLE-ORG-REMOVAL-001（2026-11-24）

状态：**已获用户批准**（2026-11-24：“人员和组织架构都添加删除的功能”；人员选“逻辑删除”，组织选“空的删除，其余归档”）。

## 人员：逻辑删除

- 平台用户状态新增 `deleted`（迁移：`platform_identity.platform_users.status` 检查约束加入 `deleted`）。
  `deleted` 与 `disabled` 一样不是有效主体（不能登录、不能通过任何授权），且不可恢复（本 CR 不提供恢复）。
- `DELETE /v1/platform-users/{id}` → 200 `{status:"deleted", keycloak_synced, ended_memberships, revoked_business_roles, revoked_platform_roles}`。
  同一平台事务内：状态改为 `deleted`；结束全部有效组织归属（`inactive`，`effective_to=now`）；撤销全部有效业务角色与平台角色分配。
  事务提交后停用该人员的 Keycloak 账号（不删除账号，保留审计；失败时 `keycloak_synced=false`）。身份绑定保留为历史。
- 拒绝条件（409）：删除自己 `cannot_delete_self`；是最后一个有效安装超级管理员 `last_installation_admin`；
  仍有未完成待办（作为处理人或候选人参与的未结束任务）`person_has_open_tasks`（附数量，提示先转交）；已删除 `person_already_deleted`；
  仅限人员（Human）主体，服务身份不适用。
- 权限：与停用相同，`update platform_user`（`administrative_lifecycle=True`）。归属结束与角色撤销是删除的后果，不再单独要求撤销权限。
- 可见性：人员目录（`GET /v1/people`）默认不返回 `deleted`；状态筛选可选“已删除”查看。各类选择器（组织成员、分配组织、批量赋角色）排除已删除人员。
  历史记录中的人员名称照常显示，并标注“（已删除）”。

## 组织与部门：空的删除，其余归档

- `POST /v1/organization-units/{id}/remove` → 200 `{outcome:"deleted"|"archived"}`：
  - 有未归档的下级部门或有效成员：409（`unit_has_children` / `unit_has_active_members`），提示先处理；
  - 否则若从未有过成员、外部绑定且没有（已归档的）下级：硬删除（沿用现有删除规则）；
  - 否则改为 `archived`（历史归属与绑定保留）。
  权限：`delete organization_unit`。
- `POST /v1/organizations/{id}/remove` → 200 `{outcome:"deleted"|"archived"}`：有未归档部门时 409 `organization_has_units`；
  没有任何部门、成员和外部绑定时硬删除，否则归档。权限：`update organization`（组织目录无 `delete` 动作）。
- 已归档的组织与部门默认不在组织树和选择器中显示；组织树提供“显示已归档”开关以只读查看。归档的部门不能再新增成员（现有数据库约束已保证）。
- 现有 `DELETE /v1/organization-units/{id}` 保持不变。

契约记录：`contracts/platform-accounts.v1.md`（人员删除、组织/部门移除两节）。
