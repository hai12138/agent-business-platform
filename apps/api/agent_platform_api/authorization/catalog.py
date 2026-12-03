from dataclasses import dataclass

from .domain import PermissionDomain
from .menus import MENU_ACTIONS


@dataclass(frozen=True, slots=True)
class ActionDefinition:
    domain: PermissionDomain
    resource_type: str
    action: str


_PLATFORM_ACTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("platform_user", ("read", "create", "update")),
    ("identity_provider", ("read", "create", "update")),
    ("identity_binding", ("read", "create", "delete")),
    ("service_identity", ("read", "create", "update")),
    ("service_identity_binding", ("read", "create", "delete")),
    ("organization", ("read", "create", "update")),
    ("organization_unit", ("read", "create", "update", "delete")),
    ("organization_membership", ("read", "create", "update")),
    ("external_organization_binding", ("read", "create")),
    ("platform_role", ("read", "create", "update", "delete")),
    ("business_role", ("read", "create", "update", "delete")),
    ("platform_role_assignment", ("read", "assign", "revoke")),
    ("business_role_assignment", ("read", "assign", "revoke")),
    ("service_role_assignment", ("read", "assign", "revoke")),
    ("permission_policy", ("read", "update")),
)

ADMIN_ACTIONS: tuple[ActionDefinition, ...] = tuple(
    ActionDefinition(PermissionDomain.PLATFORM, resource_type, action)
    for resource_type, actions in _PLATFORM_ACTIONS
    for action in actions
)

MODELING_ACTIONS: tuple[ActionDefinition, ...] = tuple(
    ActionDefinition(PermissionDomain.PLATFORM, "business_definition", action)
    for action in ("read", "create", "update", "propose", "confirm", "bind", "freeze")
)

ACTION_CATALOG: tuple[ActionDefinition, ...] = (
    ADMIN_ACTIONS
    + MODELING_ACTIONS
    + tuple(
        ActionDefinition(PermissionDomain.PLATFORM, resource, action)
        for resource, action in MENU_ACTIONS
    )
    # Human profile PII is independently granted; never extend bootstrap/ADMIN_ACTIONS.
    + tuple(
        ActionDefinition(PermissionDomain.PLATFORM, "platform_user_profile", action)
        for action in ("read", "update")
    )
    + tuple(
        ActionDefinition(PermissionDomain.PLATFORM, resource_type, action)
        for resource_type, actions in (
            ("audit_event", ("read", "export")),
            ("runtime_observation", ("read", "export")),
            ("business_policy_management", ("read", "create", "update", "disable", "enable")),
            ("business_publication", ("read", "test", "publish", "disable")),
            ("agent_definition", ("read", "create", "update", "freeze")),
            ("agent_test_runtime", ("read", "test", "deploy", "disable")),
            ("runtime_test_instance", ("terminate",)),
            (
                "agent_release",
                (
                    "read",
                    "capture",
                    "preflight",
                    "promote",
                    "rollback",
                    "pause",
                    "resume",
                    "disable",
                ),
            ),
            ("conversation_channel_binding", ("read", "create", "update", "verify")),
            ("data_source", ("read", "create", "update", "disable", "discover")),
            ("dataset", ("read", "create", "update", "confirm", "analyze", "sync")),
            (
                "enterprise_capability",
                ("read", "create", "update", "review", "test", "publish", "disable", "deprecate"),
            ),
            ("data_egress_policy", ("read", "update")),
            (
                "model_registry",
                ("read", "create", "update", "disable", "enable", "test_connection"),
            ),
            ("model_credential", ("read", "provision", "use", "revoke")),
            ("model_policy", ("read", "create", "update")),
            ("notification_channel", ("read", "create", "update", "publish", "disable")),
            ("plugin_manifest", ("read", "create", "update", "publish", "disable")),
            ("file", ("read", "create", "disable")),
            (
                "knowledge_asset",
                ("read", "create", "update", "ingest", "disable", "retrieve", "publish"),
            ),
        )
        for action in actions
    )
    + (ActionDefinition(PermissionDomain.PLATFORM, "workflow_deployment", "deploy"),)
    + tuple(
        ActionDefinition(PermissionDomain.BUSINESS, resource_type, action)
        for resource_type, actions in (
            ("enterprise_capability", ("query", "action", "subscribe")),
            ("business_capability", ("query", "action")),
            ("capability_invocation", ("read", "reconcile", "compensate", "receive_event")),
            ("business_resource", ("read", "execute")),
            ("business_attachment", ("read", "attach", "detach")),
            ("plugin_runtime", ("read", "activate", "suspend", "resume", "reconcile")),
            ("notification_intent", ("read",)),
            (
                "human_task",
                (
                    "read",
                    "claim",
                    "complete",
                    "approve",
                    "reject",
                    "return",
                    "submit",
                    "release",
                    "transfer",
                    "delegate",
                    "add_participant",
                    "withdraw",
                    "cancel",
                ),
            ),
        )
        for action in actions
    )
)


def is_known_action(domain: PermissionDomain, resource_type: str, action: str) -> bool:
    return ActionDefinition(domain, resource_type, action) in ACTION_CATALOG
