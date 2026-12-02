from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class EnterpriseActionMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0101_enterprise_action_evidence.up.sql")

    def down(self) -> None:
        """Disposable fixture only; retained enterprise Action evidence blocks this down."""
        self._execute("0101_enterprise_action_evidence.down.sql")

    def up_offers(self) -> None:
        self._execute("0102_enterprise_action_offers.up.sql")

    def down_offers(self) -> None:
        """Disposable fixture only; retained enterprise Action offers block this down."""
        self._execute("0102_enterprise_action_offers.down.sql")

    def up_person_removal(self) -> None:
        self._execute("0103_person_org_removal.up.sql")

    def down_person_removal(self) -> None:
        """Disposable fixture only; retained deleted people block this down."""
        self._execute("0103_person_org_removal.down.sql")

    def up_node_notifications(self) -> None:
        self._execute("0104_node_notifications.up.sql")

    def down_node_notifications(self) -> None:
        """Disposable fixture only; retained notifications block this down."""
        self._execute("0104_node_notifications.down.sql")

    def up_remove_model_limits(self) -> None:
        self._execute("0105_remove_model_limits.up.sql")

    def down_remove_model_limits(self) -> None:
        """Disposable fixture only; retained uncapped admissions block this down."""
        self._execute("0105_remove_model_limits.down.sql")

    def up_unit_leader(self) -> None:
        self._execute("0106_unit_leader.up.sql")

    def down_unit_leader(self) -> None:
        self._execute("0106_unit_leader.down.sql")

    def up_super_admin(self) -> None:
        self._execute("0107_super_admin.up.sql")

    def down_super_admin(self) -> None:
        """Fixture only: drops the super administrator table."""
        self._execute("0107_super_admin.down.sql")

    def up_subject_policies(self) -> None:
        self._execute("0108_business_subject_policies.up.sql")

    def down_subject_policies(self) -> None:
        """Refused while subject policies or dependencies exist."""
        self._execute("0108_business_subject_policies.down.sql")

    def up_policy_subjects(self) -> None:
        self._execute("0109_policy_subjects_without_roles.up.sql")

    def down_policy_subjects(self) -> None:
        """Refused while subject-only policy versions exist."""
        self._execute("0109_policy_subjects_without_roles.down.sql")

    def up_resource_tenants(self) -> None:
        self._execute("0110_resource_tenants.up.sql")

    def down_resource_tenants(self) -> None:
        self._execute("0110_resource_tenants.down.sql")

    def up_resource_tenant_defaults(self) -> None:
        self._execute("0111_resource_tenant_defaults.up.sql")

    def down_resource_tenant_defaults(self) -> None:
        self._execute("0111_resource_tenant_defaults.down.sql")

    def up_session_analytics_calls(self) -> None:
        self._execute("0112_session_analytics_calls.up.sql")

    def down_session_analytics_calls(self) -> None:
        """Disposable fixture only; retained process-analytics calls block this down."""
        self._execute("0112_session_analytics_calls.down.sql")

    def up_process_analytics_models(self) -> None:
        self._execute("0113_process_analytics_models.up.sql")

    def down_process_analytics_models(self) -> None:
        """Disposable fixture only; retained analytics models block this down."""
        self._execute("0113_process_analytics_models.down.sql")

    def up_analytics_model_execution(self) -> None:
        self._execute("0114_analytics_model_execution.up.sql")

    def down_analytics_model_execution(self) -> None:
        """Disposable fixture only; retained analytics model calls block this down."""
        self._execute("0114_analytics_model_execution.down.sql")

    def up_analytics_model_draft_requests(self) -> None:
        self._execute("0115_analytics_model_draft_requests.up.sql")

    def down_analytics_model_draft_requests(self) -> None:
        """Disposable fixture only; retained draft requests block this down."""
        self._execute("0115_analytics_model_draft_requests.down.sql")

    def up_analytics_draft_diagnostics(self) -> None:
        self._execute("0116_analytics_draft_diagnostics.up.sql")

    def down_analytics_draft_diagnostics(self) -> None:
        """Disposable fixture only; the diagnostic columns are dropped."""
        self._execute("0116_analytics_draft_diagnostics.down.sql")

    def up_browser_steps(self) -> None:
        self._execute("0117_browser_steps.up.sql")

    def down_browser_steps(self) -> None:
        """Disposable fixture only; retained browser steps block this down."""
        self._execute("0117_browser_steps.down.sql")

    def up_browser_site_accounts_actions(self) -> None:
        self._execute("0118_browser_site_accounts_actions.up.sql")

    def down_browser_site_accounts_actions(self) -> None:
        """Disposable fixture only; retained accounts and pending actions block this down."""
        self._execute("0118_browser_site_accounts_actions.down.sql")

    def up_browser_session_calls(self) -> None:
        self._execute("0119_browser_session_calls.up.sql")

    def down_browser_session_calls(self) -> None:
        """Disposable fixture only; retained browser calls block this down."""
        self._execute("0119_browser_session_calls.down.sql")

    def up_browser_takeover(self) -> None:
        self._execute("0120_browser_takeover.up.sql")

    def down_browser_takeover(self) -> None:
        """Disposable fixture only; retained takeovers block this down."""
        self._execute("0120_browser_takeover.down.sql")

    def up_browser_task_grant(self) -> None:
        self._execute("0121_browser_task_grant.up.sql")

    def down_browser_task_grant(self) -> None:
        """Disposable fixture only; retained task grants block this down."""
        self._execute("0121_browser_task_grant.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass('platform_agent.enterprise_action_executions') IS NOT NULL"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
