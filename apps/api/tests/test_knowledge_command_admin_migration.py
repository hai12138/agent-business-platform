"""Migration 0100 widens only the command guard budget-owner rule for installation admins."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "migrations/platform"
UP = (ROOT / "0100_knowledge_command_installation_admin.up.sql").read_text(encoding="utf-8")
DOWN = (ROOT / "0100_knowledge_command_installation_admin.down.sql").read_text(encoding="utf-8")
OWNER_RULE = (
    "(b->>'owner_id')::uuid<>NEW.actor_id AND b->>'audience'<>'authorized_knowledge_readers'"
)


def test_up_keeps_the_owner_rule_and_adds_only_an_active_administrator_exception() -> None:
    assert OWNER_RULE in UP
    for clause in (
        "platform_role.platform_role_assignments",
        "a.status='active' AND a.revoked_at IS NULL",
        "p.resource_type='installation_admin' AND p.action='access' AND p.effect='allow'",
        "p.valid_from_version<=s.policy_version",
        "p.valid_until_version IS NULL OR p.valid_until_version>s.policy_version",
    ):
        assert clause in UP
    for kept in (
        "(b->>'generation_id')::uuid<>NEW.generation_id",
        "b->>'configuration_digest'<>g.configuration_digest",
        "clock_timestamp()>=(b->>'expires_at')::timestamptz",
        "knowledge_budget_context",
    ):
        assert kept in UP and kept in DOWN


def test_down_restores_the_owner_only_rule_and_refuses_with_administrator_rows() -> None:
    assert OWNER_RULE + ")" in DOWN
    assert "installation_admin" not in DOWN.split("$function$;")[0].split("AS $function$")[-1]
    assert "administrator-started commands retained" in DOWN
    assert "b.owner_id<>c.actor_id" in DOWN
