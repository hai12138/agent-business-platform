"""Route→Operation mapping and credential privacy for platform account routes."""

from uuid import uuid4

from agent_platform_api.authorization.http import _credential_path, _route

USER = str(uuid4())


def test_people_post_maps_create_platform_user():
    route = _route("POST", "/v1/people", b"{}")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == (
        "create",
        "platform_user",
    )
    assert route.operation.resource_id is None


def test_account_get_maps_read_platform_user():
    route = _route("GET", f"/v1/platform-users/{USER}/account", b"")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == ("read", "platform_user")
    assert str(route.operation.resource_id) == USER


def test_password_put_maps_update_platform_user():
    route = _route("PUT", f"/v1/platform-users/{USER}/account/password", b"{}")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == (
        "update",
        "platform_user",
    )
    assert str(route.operation.resource_id) == USER
    assert route.operation.administrative_lifecycle is False


def test_status_put_maps_administrative_lifecycle_update():
    route = _route("PUT", f"/v1/platform-users/{USER}/account/status", b"{}")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == (
        "update",
        "platform_user",
    )
    assert route.operation.administrative_lifecycle is True


def test_link_post_maps_targeted_create_identity_binding():
    route = _route("POST", f"/v1/platform-users/{USER}/account/link", b"{}")
    assert route.operation is not None
    assert (route.operation.action, route.operation.resource_type) == (
        "create",
        "identity_binding",
    )
    assert route.operation.target_resource_type == "platform_user"
    assert str(route.operation.target_resource_id) == USER


def test_people_get_is_authenticated_collection():
    # Same admission shape as GET /v1/platform-users: authenticated, per-row checks inside.
    route = _route("GET", "/v1/people", b"")
    assert route.operation is None


def test_unknown_account_methods_and_paths_denied():
    for method, path in (
        ("DELETE", f"/v1/platform-users/{USER}/account"),
        ("GET", f"/v1/platform-users/{USER}/account/password"),
        ("PUT", f"/v1/platform-users/{USER}/account/link"),
        ("POST", f"/v1/platform-users/{USER}/account/status"),
        ("PUT", "/v1/people"),
        ("DELETE", "/v1/people"),
    ):
        route = _route(method, path, b"{}")
        assert route.operation is None or (route.operation.action == "unknown"), (
            method,
            path,
            route.operation,
        )


def test_credential_private_paths():
    assert _credential_path("/v1/people") is True
    assert _credential_path(f"/v1/platform-users/{USER}/account/password") is True
    assert _credential_path(f"/v1/platform-users/{USER}/account/status") is False
    assert _credential_path(f"/v1/platform-users/{USER}/account/link") is False
    assert _credential_path(f"/v1/platform-users/{USER}/account") is False
    assert _credential_path("/v1/people/extra") is False


def test_people_department_params_are_forwarded_and_conflict_is_422():
    from uuid import uuid4

    from agent_platform_api.accounts.api import list_people
    from agent_platform_api.accounts.errors import AccountValidationError
    from agent_platform_api.accounts.service import PeoplePage

    calls = []

    class Service:
        def people(self, *args):
            calls.append(args)
            if args[5] is True and args[4] is not None:
                raise AccountValidationError("people_filter_conflict")
            return PeoplePage(items=(), total=0, limit=args[2], offset=args[3])

    unit = uuid4()
    page = list_people(Service(), "", None, 20, 5, unit, False, False)
    assert calls[-1] == ("", None, 20, 5, unit, False, False, None) and page.total == 0
    default = list_people(Service(), "", None, 20, 0, None, True, True)
    assert calls[-1][4:] == (None, True, True, None) and default.total == 0
    conflict = list_people(Service(), "", None, 20, 0, unit, True, True)
    assert conflict.status_code == 422


def test_people_organization_param_is_forwarded():
    from uuid import uuid4

    from agent_platform_api.accounts.api import list_people
    from agent_platform_api.accounts.service import PeoplePage

    calls = []

    class Service:
        def people(self, *args):
            calls.append(args)
            return PeoplePage(items=(), total=0, limit=args[2], offset=args[3])

    org = uuid4()
    list_people(Service(), "", None, 20, 0, None, True, False, org)
    assert calls[-1] == ("", None, 20, 0, None, True, False, org)
