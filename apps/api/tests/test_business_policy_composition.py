"""Real application composition; synthetic authentication, only owned disposable PG."""
import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_http import ROOT
from test_business_policy_http_security import error
from test_business_policy_http_writes import post
from test_security_directory_http import response

from agent_platform_api import main
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.service import AuthorizationService

pytestmark = pytest.mark.integration


def formal_app(f, monkeypatch, *, factory="direct", enabled=True):
    owned_dsn = f.pg.dsn
    with monkeypatch.context() as environment:
        environment.setenv("PLATFORM_DATABASE_URL", owned_dsn)
        monkeypatch.setattr(main, "read_bootstrap_configuration_from_environment", lambda: None)
        if factory == "production":
            monkeypatch.setattr(main, "build_access_application_from_environment", lambda: f.access)
            return main.create_production_app(business_policy_management_enabled=enabled)
        if factory == "development":
            f.access.authorization = AuthorizationService(CasbinAuthorizationEngine(),
                platform_access_mode=PlatformAccessMode.DEVELOPMENT)
            monkeypatch.setattr(main, "build_development_access_application_from_environment",
                                lambda: f.access)
            return main.create_development_app(development_platform_access=True,
                business_policy_management_enabled=enabled)
        return main.create_app(access_application=f.access,
            business_policy_management_enabled=enabled)


@pytest.mark.parametrize("factory", ["direct", "production", "development"])
def test_formal_factories_require_explicit_policy_authority(secured_policy, monkeypatch, factory):  # noqa: F811
    f = secured_policy
    app = formal_app(f, monkeypatch, factory=factory)
    assert app.state.business_policy_application.access is app.state.business_policy_reads.access
    assert app.state.business_policy_application.access is f.access
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    before = facts(f)
    error(post(app, ROOT, body, "admin"), 403, "policy_access_denied")
    assert facts(f) == before  # Installation/development authority never adds policy grants.
    result = post(app, ROOT, body)
    assert result[0] == 201 and result[1]["enabled"] is False
    target = ROOT + "/" + result[1]["policy_id"]
    for path in (ROOT, target, target + "/versions", target + "/versions/1", target + "/impact",
                 ROOT + "/commands/" + body["idempotency_key"]):
        assert response(app, path, token="writer")[0] == 200
    schema = app.openapi()["paths"]
    prefix = "/v1/businesses/{business_id}/permission-policies"
    assert sum(len(set(methods) & {"get", "post"}) for path, methods in schema.items()
               if path.startswith(prefix)) == 10
    assert schema[prefix]["post"]["security"]


@pytest.mark.parametrize("factory", ["direct", "production", "development"])
def test_default_off_installs_no_management_or_mutation(secured_policy, monkeypatch, factory):  # noqa: F811
    f = secured_policy
    # Helpers pass False here; factory signature separately proves omission stays False.
    import inspect
    for build in (main.create_app, main.create_production_app, main.create_development_app):
        parameter = inspect.signature(build).parameters["business_policy_management_enabled"]
        assert parameter.default is False
    app = formal_app(f, monkeypatch, factory=factory, enabled=False)
    before = facts(f)
    assert not hasattr(app.state, "business_policy_application")
    assert not hasattr(app.state, "business_policy_reads")
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    error(post(app, ROOT, body), 404, "policy_not_found")
    assert not any("permission-policies" in path for path in app.openapi()["paths"])
    assert facts(f) == before


@pytest.mark.parametrize("bad", ["no-access", "no-dsn", "repository", "directory", "prod", "flag"])
def test_mismatched_graph_rejected_before_composition(secured_policy, monkeypatch, bad):  # noqa: F811
    f = secured_policy
    before, owned_dsn = facts(f), f.pg.dsn
    with monkeypatch.context() as environment:
        environment.setenv("PLATFORM_DATABASE_URL", owned_dsn)
        access, flag = f.access, True
        if bad == "no-access":
            access = None
        elif bad == "no-dsn":
            environment.delenv("PLATFORM_DATABASE_URL")
        elif bad in ("repository", "directory"):
            environment.setattr(getattr(f.access, bad), "_dsn",
                                "synthetic-mismatch-never-connected")
        elif bad == "prod":
            environment.setattr(f.access, "environment", "PROD")
        else:
            flag = "true"
        with pytest.raises(ValueError, match="[Pp]olicy management"):
            main.create_app(access_application=access, business_policy_management_enabled=flag)
    assert facts(f) == before
