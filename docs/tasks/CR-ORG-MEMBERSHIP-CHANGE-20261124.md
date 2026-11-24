# CR-ORG-MEMBERSHIP-CHANGE-001（2026-11-24）

状态：**已获用户批准**（2026-11-24：“要支持移除和变更组织”）。

## 背景

组织归属目前只有新增（`POST /v1/organization-memberships`）与读取，不能移除、调整部门或更换主归属。
数据表 `platform_organization.organization_memberships` 已支持 `status=inactive` 与 `effective_to`，
唯一索引保证每人至多一个有效主归属、同一部门至多一条有效归属；无需迁移。

## 决定

新增三个写接口（均为 Human 管理操作，不硬删除，历史归属保留为 `inactive`）：

1. `POST /v1/organization-memberships/{membership_id}/end`，请求体 `{}`：
   结束一条有效归属（`status=inactive`，`effective_to=now`）。已结束返回 409 `membership_not_active`。
   结束主归属后此人暂无主归属（允许）。
   权限：`update organization_membership`（目标为该归属）。
2. `POST /v1/organization-memberships/{membership_id}/transfer`，请求体 `{organization_unit_id}`：
   同一事务内结束原归属并在目标部门新建有效归属，沿用原 `membership_type` 与 `is_primary`。
   目标与原部门相同、目标未启用、已是目标部门有效成员均为 409。
   权限：`update organization_membership`（原归属）+ `create organization_membership`（目标部门）。
3. `POST /v1/organization-memberships/{membership_id}/primary`，请求体
   `{replaces_primary_membership_id: uuid|null}`：同一事务内取消当前主归属并把该归属设为主归属。
   `replaces_primary_membership_id` 必须等于此人当前有效主归属（无主归属时为 null），否则 409
   `primary_membership_changed`；目标已是主归属或未生效为 409。
   权限：`update organization_membership`（目标归属）+（如有）`update organization_membership`（被替换的主归属）。

均返回更新后的归属（transfer 返回新归属），写入沿用现有事实外发（`platform_fact.capture`）。
契约记录见 `contracts/platform-accounts.v1.md`“组织归属写入”一节。

## 界面

用户详情“组织归属”与组织架构成员列表中，对有效归属提供“设为主归属”“调整部门”“移除”，
移除与调整需确认；已结束的归属只读显示。
